import base64
import json
import os
import pytest
import client
import config


def _patch_state(monkeypatch, tmp_path, url="http://0.0.0.0:4321", password="fixture-pw"):
    """Point discovery at a throwaway state file; clear the env knob."""
    monkeypatch.delenv("HERMES_OPENCODE_PORT", raising=False)
    p = tmp_path / "state-service.json"
    p.write_text(json.dumps({"url": url, "password": password}))
    monkeypatch.setattr(config, "STATE_SERVICE_JSON", p)


def test_base_url_and_auth(tmp_path, monkeypatch):
    _patch_state(monkeypatch, tmp_path)
    c = client.build_client()
    try:
        assert c.base_url.path.rstrip("/") == "/api"
        assert "127.0.0.1:4321" in str(c.base_url)  # 0.0.0.0 rewritten
        hdr = c.auth._auth_header
        assert hdr.startswith("Basic ")
        decoded = base64.b64decode(hdr[6:]).decode()
        assert decoded.split(":", 1)[0] == "opencode"
        assert "fixture-pw" in decoded
    finally:
        c.close()


def test_env_port_override(tmp_path, monkeypatch):
    _patch_state(monkeypatch, tmp_path)
    monkeypatch.setenv("HERMES_OPENCODE_PORT", "7777")
    c = client.build_client()
    try:
        assert "127.0.0.1:7777" in str(c.base_url)
    finally:
        c.close()


def test_explicit_port_arg(tmp_path, monkeypatch):
    _patch_state(monkeypatch, tmp_path)
    c = client.build_client(port=8888)
    try:
        assert "127.0.0.1:8888" in str(c.base_url)
    finally:
        c.close()


@pytest.mark.skipif(os.environ.get("HERMES_OPENCODE_LIVE") != "1", reason="live test opt-in")
def test_live_session_list():
    with client.build_client() as c:
        resp = c.get("/session")
        assert resp.status_code == 200
