"""Folder joins serialize sibling clicks and do not retry lost receipts."""

import asyncio
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from kollabor_engine.routes import panels

from plugins.hub.messenger import AgentMessenger
from plugins.hub.plugin import HubPlugin


@pytest.mark.asyncio
async def test_sibling_clicks_share_one_folder_guard(tmp_path, monkeypatch):
    entered = asyncio.Event()
    release = asyncio.Event()
    join = AsyncMock()

    async def wait_for_join(*args):
        entered.set()
        await release.wait()
        return {"ok": True}

    join.side_effect = wait_for_join
    monkeypatch.setattr(panels, "_join_computer_network", join)
    first = SimpleNamespace(session_id="first", workspace=str(tmp_path))
    second = SimpleNamespace(session_id="second", workspace=str(tmp_path / "."))
    task = asyncio.create_task(panels._use_computer_network(first, "network"))
    await entered.wait()
    try:
        result = await panels._use_computer_network(second, "network")
        assert not result["ok"]
        join.assert_awaited_once()
    finally:
        release.set()
        await task
    assert (await panels._use_computer_network(second, "network"))["ok"]


@pytest.mark.asyncio
async def test_lost_owner_does_not_resubmit_or_guess_receipt(monkeypatch):
    plugin = HubPlugin.__new__(HubPlugin)
    plugin._relay_commands = None
    plugin._relay_agent = SimpleNamespace(owner=SimpleNamespace(owner=lambda: {"pid": -1, "socket_path": "owner"}))
    plugin._cli_args = SimpleNamespace(attach=False)
    proxy = AsyncMock(side_effect=OSError("lost owner"))
    monkeypatch.setattr(AgentMessenger, "request_connect_proxy", proxy)
    with pytest.raises(OSError):
        await plugin._connect_enrollment_status("receipt")
    proxy.assert_awaited_once_with("owner", "enroll_status", {"receipt_id": "receipt"})


@pytest.mark.asyncio
async def test_private_socket_forwards_enrollment_and_receipt(monkeypatch):
    from test_issue_3888_folder_join import _Rig

    from plugins.hub import messenger

    directory = tempfile.TemporaryDirectory(prefix="k3888-")
    monkeypatch.setattr(messenger, "get_socket_dir", lambda: Path(directory.name))
    owner = _Rig()
    sibling = _Rig()
    sibling.daemon._relay_commands = None
    server = messenger.AgentSocketServer(
        "owner", lambda _: None, on_connect_proxy=owner.daemon._handle_connect_proxy
    )
    path = await server.start()
    sibling.daemon._connect_owner_socket = lambda: path
    try:
        sent = await sibling.remote.hub_enroll("example.test", "ABCD-2345")
        assert sent["status"] == "pending"
        assert (await sibling.remote.hub_enroll_status(sent["receipt_id"]))["status"] == "pending"
        owner.enroll_gate.set()
        await owner.daemon._connect_joins[sent["receipt_id"]]
        assert (await sibling.remote.hub_enroll_status(sent["receipt_id"]))["status"] == "approved"
    finally:
        owner.enroll_gate.set()
        await server.stop()
        directory.cleanup()
