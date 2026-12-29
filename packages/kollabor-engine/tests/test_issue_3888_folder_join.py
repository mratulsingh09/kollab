"""One-click enrollment from a sibling chat uses the folder's relay owner."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from test_issue_1844_computer_network import ACTION, CODE, NO_NETWORK, OURS, THEIRS, _home, _networked, _row

from kollabor.state.handlers import register_state_handlers
from kollabor.state.local import LocalStateService
from kollabor.state.remote import RemoteStateService
from kollabor_rpc import RpcServer
from kollabor_rpc.models import RpcRequest
from plugins.hub.messenger import AgentMessenger
from plugins.hub.plugin import HubPlugin

pytest_plugins = ("test_issue_1844_computer_network",)


class _Rig:
    def __init__(self):
        self.enroll_gate = asyncio.Event()
        self.daemon = HubPlugin.__new__(HubPlugin)
        self.daemon._cli_args = SimpleNamespace(attach=False)
        self.daemon._identity = SimpleNamespace(agent_id="agent-1")
        self.daemon._rpc_server = object()
        self.daemon._relay_commands = SimpleNamespace()

        async def enroll(domain, code, on_submitted=None):
            on_submitted()
            await self.enroll_gate.wait()
            return {"status": "approved"}

        self.daemon._relay_agent = SimpleNamespace(enroll_device=enroll)
        bus = SimpleNamespace(get_service=lambda name: self.daemon if name == "hub_plugin" else None)
        server = RpcServer()
        register_state_handlers(server, LocalStateService(None, None, event_bus=bus))

        async def call(method, params=None, *, timeout=None):
            reply = await server.handle_request(RpcRequest(request_id="r", method=method, params=params or {}))
            assert reply.is_success
            return reply.result

        self.remote = RemoteStateService(SimpleNamespace(call=call))



@pytest.mark.asyncio
async def test_sibling_click_enrolls_at_relay_owner(client, folder, monkeypatch):
    home = _home(folder)
    home.state.hub_connect_snapshot.return_value = {
        "domain": "kollabor.ai", "requests": [_row(THEIRS, "other"), _row(OURS, "ours")],
    }
    owner = _Rig()
    sibling = _Rig()
    sibling.daemon._relay_commands = None
    sibling.daemon._connect_owner_socket = lambda: "owner"
    owner.daemon._connect_owner_socket = lambda: ""
    sibling.daemon._relay_agent.enroll_device = AsyncMock(return_value={"error": "timeout"})

    async def proxy(path, op, args=None, **kwargs):
        return await owner.daemon._handle_connect_proxy(op, args or {})

    monkeypatch.setattr(AgentMessenger, "request_connect_proxy", staticmethod(proxy))
    owner_session = folder("owner", "/joining", NO_NETWORK)
    selected = folder("sess_new", "/joining", NO_NETWORK)
    selected.state.hub_enroll = sibling.remote.hub_enroll
    selected.state.hub_enroll_status = sibling.remote.hub_enroll_status
    original_decide = home.state.hub_connect_decide

    async def accept(*args):
        await original_decide(*args)
        owner.enroll_gate.set()
        await asyncio.sleep(0)
        owner_session.holder["panel"] = _networked("home-net")
        selected.holder["panel"] = _networked("home-net")
        return ""

    home.state.hub_connect_decide = AsyncMock(side_effect=accept)
    response = await client.post(ACTION, json={})
    assert response.status_code == 200
    assert response.json()["ok"] is True
    home.state.hub_connect_decide.assert_awaited_once_with("ours", "accept")
    sibling.daemon._relay_agent.enroll_device.assert_not_awaited()
    assert (await selected.state.get_panel("connect", {})) == (await owner_session.state.get_panel("connect", {}))
    assert CODE not in response.text
