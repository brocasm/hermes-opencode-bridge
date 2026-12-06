import json
import pytest
from pydantic import ValidationError
import config


def _state_file(tmp_path, url="http://0.0.0.0:4321", password="state-pw"):
    p = tmp_path / "state-service.json"
    p.write_text(json.dumps({"id": "i1", "version": "2.4.3", "url": url, "pid": 123,
                             "password": password}))
    return p


def test_load_fixture(fixture_service):
    cfg = config.load_config(fixture_service)
    assert cfg.hostname == "127.0.0.1"
    assert cfg.password == "test-pw"
    assert cfg.env == {"X": "y"}


def test_missing_password_raises(tmp_path):
    p = tmp_path / "service.json"
    p.write_text('{"hostname":"127.0.0.1"}')
    with pytest.raises(ValidationError):
        config.load_config(p)


def test_load_state_fixture(tmp_path):
    cfg = config.load_state_config(_state_file(tmp_path))
    assert cfg.url == "http://0.0.0.0:4321"
    assert cfg.password == "state-pw"
    assert cfg.pid == 123
    assert cfg.version == "2.4.3"


def test_resolve_env_port_wins(tmp_path, monkeypatch):
    monkeypatch.setenv("HERMES_OPENCODE_PORT", "9999")
    svc = config.resolve_service(state_path=_state_file(tmp_path),
                                 config_path=tmp_path / "missing.json")
    assert (svc.host, svc.port, svc.source) == ("127.0.0.1", 9999, "env-port")
    assert svc.password == "state-pw"


def test_resolve_invalid_env_port_falls_through(tmp_path, monkeypatch):
    monkeypatch.setenv("HERMES_OPENCODE_PORT", "not-a-port")
    svc = config.resolve_service(state_path=_state_file(tmp_path),
                                 config_path=tmp_path / "missing.json")
    assert svc.source == "state-url"
    assert svc.port == 4321


def test_resolve_state_url_rewrites_wildcard(tmp_path, monkeypatch):
    monkeypatch.delenv("HERMES_OPENCODE_PORT", raising=False)
    svc = config.resolve_service(state_path=_state_file(tmp_path),
                                 config_path=tmp_path / "missing.json")
    assert (svc.host, svc.port, svc.source) == ("127.0.0.1", 4321, "state-url")
    assert svc.password == "state-pw"


def test_resolve_config_fallback_default_port(tmp_path, monkeypatch, fixture_service):
    monkeypatch.delenv("HERMES_OPENCODE_PORT", raising=False)
    svc = config.resolve_service(state_path=tmp_path / "missing.json",
                                 config_path=fixture_service)
    assert (svc.host, svc.port, svc.source) == ("127.0.0.1", 4096, "config-fallback")
    assert svc.password == "test-pw"


def test_resolve_state_password_preferred_without_url(tmp_path, monkeypatch, fixture_service):
    """State file without url → config fallback for host/port, but state password wins."""
    monkeypatch.delenv("HERMES_OPENCODE_PORT", raising=False)
    p = tmp_path / "state-no-url.json"
    p.write_text(json.dumps({"password": "state-pw"}))
    svc = config.resolve_service(state_path=p, config_path=fixture_service)
    assert svc.source == "config-fallback"
    assert svc.password == "state-pw"


def test_resolve_no_source_raises(tmp_path, monkeypatch):
    monkeypatch.delenv("HERMES_OPENCODE_PORT", raising=False)
    with pytest.raises(config.ServiceDiscoveryError):
        config.resolve_service(state_path=tmp_path / "missing.json",
                               config_path=tmp_path / "missing2.json")


def test_launch_mode_default_herdr(monkeypatch):
    monkeypatch.delenv("HERMES_LAUNCH_MODE", raising=False)
    assert config.resolve_launch_mode() == ("herdr", None)
    monkeypatch.setenv("HERMES_LAUNCH_MODE", "")
    assert config.resolve_launch_mode() == ("herdr", None)


def test_launch_mode_api(monkeypatch):
    monkeypatch.setenv("HERMES_LAUNCH_MODE", "api")
    assert config.resolve_launch_mode() == ("api", None)
    monkeypatch.setenv("HERMES_LAUNCH_MODE", " API ")
    assert config.resolve_launch_mode() == ("api", None)
    monkeypatch.setenv("HERMES_LAUNCH_MODE", "herdr")
    assert config.resolve_launch_mode() == ("herdr", None)


def test_resolve_api_agent(monkeypatch):
    monkeypatch.delenv("HERMES_API_AGENT", raising=False)
    assert config.resolve_api_agent() == "build"
    monkeypatch.setenv("HERMES_API_AGENT", "plan")
    assert config.resolve_api_agent() == "plan"
    monkeypatch.setenv("HERMES_API_AGENT", "  ")
    assert config.resolve_api_agent() == "build"


def test_launch_mode_invalid_falls_back_with_note(monkeypatch):
    monkeypatch.setenv("HERMES_LAUNCH_MODE", "banana")
    mode, note = config.resolve_launch_mode()
    assert mode == "herdr"
    assert "banana" in note and "HERMES_LAUNCH_MODE" in note


def test_password_never_in_repr():
    secret = "super-secret-pw"
    svc = config.ResolvedService(host="127.0.0.1", port=1, password=secret, source="test")
    assert secret not in repr(svc)
    cfg = config.ServiceConfig(hostname="h", password=secret)
    assert secret not in repr(cfg)
    st = config.StateServiceConfig(url="http://x", password=secret)
    assert secret not in repr(st)
