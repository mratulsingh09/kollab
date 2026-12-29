"""Only the selected assistant-ui bundle is served by the Web UI."""

import pytest
from fastapi.testclient import TestClient
from kollabor_webui import server


@pytest.fixture
def bundles(monkeypatch, tmp_path):
    monkeypatch.delenv("KOLLAB_FRONTEND_DIST", raising=False)
    source = tmp_path / "source"
    packaged = tmp_path / "packaged"
    monkeypatch.setattr(server, "SOURCE_ASSISTANT_STATIC_DIR", source)
    monkeypatch.setattr(server, "ASSISTANT_STATIC_DIR", packaged)
    return source, packaged


def client():
    return TestClient(
        server.create_app(), base_url="http://127.0.0.1", client=("127.0.0.1", 12345)
    )


@pytest.mark.parametrize("path", ["/", "/app.js", "/assets/missing.js", "/conversation/123"])
def test_missing_bundle_is_explicitly_unavailable(bundles, path):
    with client() as web:
        response = web.get(path)
    assert response.status_code == 503
    assert response.json() == {"detail": "Web UI is unavailable"}


@pytest.mark.parametrize("selection", ["source", "packaged", "explicit"])
def test_selected_bundle_serves_assets_and_spa(bundles, monkeypatch, tmp_path, selection):
    source, packaged = bundles
    root = {"source": source, "packaged": packaged, "explicit": tmp_path / "selected"}[selection]
    root.mkdir()
    (root / "index.html").write_text("current frontend")
    (root / "app.js").write_text("current script")
    if selection == "explicit":
        monkeypatch.setenv("KOLLAB_FRONTEND_DIST", str(root))
    with client() as web:
        assert web.get("/").text == "current frontend"
        assert web.get("/app.js").text == "current script"
        assert web.get("/conversation/123").text == "current frontend"
