import os
import httpx
import pytest
import client


def test_base_url_and_auth(monkeypatch, fixture_service):
    monkeypatch.setattr(client, "_port", lambda: 1234)
    import config as _cfg_mod
    monkeypatch.setattr(client._config, "load_config", lambda path=None: _cfg_mod.ServiceConfig(hostname="127.0.0.1", password="fixture-pw"))
    c = client.build_client()
    assert c.base_url.path.rstrip("/") == "/api"
    assert "127.0.0.1:1234" in str(c.base_url)
    import base64
    hdr = c.auth._auth_header
    assert hdr.startswith("Basic ")
    decoded = base64.b64decode(hdr[6:]).decode()
    assert decoded.split(":", 1)[0] == "opencode"
    assert "fixture-pw" in decoded
    c.close()


@pytest.mark.skipif(os.environ.get("HERMES_OPENCODE_LIVE") != "1", reason="live test opt-in")
def test_live_session_list():
    with client.build_client() as c:
        resp = c.get("/session")
        assert resp.status_code == 200
