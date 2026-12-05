import json
import subprocess
import sys
from pathlib import Path
import pytest

PLUGIN_DIR = Path.home() / ".hermes" / "plugins" / "hermes-opencode-bridge"
sys.path.insert(0, str(PLUGIN_DIR))

import tools  # noqa: E402


class FakeProcess:
    def __init__(self, stdout="", stderr="", returncode=0):
        self.stdout = stdout
        self.stderr = stderr
        self.returncode = returncode


def _fake_run_factory(ws_id="ws1", tab_id="tab1", pane_id="pane1", agent_id="sess1",
                      rc_agent=0, agent_stdout=None, agent_stderr=""):
    def fake_run(argv, **kwargs):
        step = argv[1] if len(argv) > 1 else ""
        if step == "workspace":
            return FakeProcess(stdout=json.dumps({"id": ws_id}), returncode=0)
        if step == "tab":
            return FakeProcess(stdout=json.dumps({"id": tab_id}), returncode=0)
        if step == "pane":
            return FakeProcess(stdout=json.dumps([{"id": pane_id}]), returncode=0)
        if step == "agent":
            return FakeProcess(stdout=agent_stdout if agent_stdout is not None else json.dumps({"id": agent_id}),
                               stderr=agent_stderr, returncode=rc_agent)
        raise AssertionError(f"unexpected argv {argv}")
    return fake_run


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setenv("HERDR_ENV", "1")
    monkeypatch.setattr(tools.shutil, "which", lambda name: "/usr/bin/herdr")


def test_happy_path(monkeypatch):
    monkeypatch.setattr(tools.subprocess, "run", _fake_run_factory())
    out = json.loads(tools.launch_session({"agent_name": "myagent"}))
    assert out["status"] == "ok"
    assert out["agent_name"] == "myagent"
    assert out["workspace_id"] == "ws1"
    assert out["tab_id"] == "tab1"
    assert out["pane_id"] == "pane1"


def test_herdr_missing(monkeypatch):
    monkeypatch.setattr(tools.shutil, "which", lambda name: None)
    out = json.loads(tools.launch_session({"agent_name": "a"}))
    assert out["status"] == "error"
    assert "herdr" in out["detail"].lower()


def test_herdr_env_missing(monkeypatch):
    monkeypatch.delenv("HERDR_ENV", raising=False)
    out = json.loads(tools.launch_session({"agent_name": "a"}))
    assert out["status"] == "error"
    assert "HERDR_ENV" in out["detail"]


def test_nonzero_agent_exit(monkeypatch):
    monkeypatch.setattr(tools.subprocess, "run", _fake_run_factory(rc_agent=2, agent_stderr="boom"))
    out = json.loads(tools.launch_session({"agent_name": "a"}))
    assert out["status"] == "error"
    assert "exit_code" in out or "boom" in out["detail"]


def test_timeout(monkeypatch):
    def fake_run(argv, **kwargs):
        if argv[1] == "agent":
            raise subprocess.TimeoutExpired(cmd=argv, timeout=1)
        return _fake_run_factory()(argv, **kwargs)
    monkeypatch.setattr(tools.subprocess, "run", fake_run)
    out = json.loads(tools.launch_session({"agent_name": "a"}))
    assert out["status"] == "error"
    assert "timed out" in out["detail"].lower() or "timeout" in out["detail"].lower()


def test_bad_agent_name(monkeypatch):
    out = json.loads(tools.launch_session({"agent_name": "bad name!"}))
    assert out["status"] == "error"


def test_non_list_agent_args(monkeypatch):
    out = json.loads(tools.launch_session({"agent_name": "a", "agent_args": "--flag"}))
    assert out["status"] == "error"


def test_workspace_json_parse_failure(monkeypatch):
    def fake_run(argv, **kwargs):
        if argv[1] == "workspace":
            return FakeProcess(stdout="not json", returncode=0)
        return _fake_run_factory()(argv, **kwargs)
    monkeypatch.setattr(tools.subprocess, "run", fake_run)
    out = json.loads(tools.launch_session({"agent_name": "a"}))
    assert out["status"] == "error"


def test_model_effort_passed_through(monkeypatch):
    captured = {}
    def fake_run(argv, **kwargs):
        if argv[1] == "agent":
            captured["argv"] = argv
            return FakeProcess(stdout=json.dumps({"id": "s1"}), returncode=0)
        return _fake_run_factory()(argv, **kwargs)
    monkeypatch.setattr(tools.subprocess, "run", fake_run)
    tools.launch_session({"agent_name": "a", "model": "gpt-4", "reasoning_effort": "high", "agent_args": ["--foo"]})
    assert "--model" in captured["argv"] and "gpt-4" in captured["argv"]
    assert "--reasoning-effort" in captured["argv"] and "high" in captured["argv"]
    assert captured["argv"][-1] == "--foo"


def test_reachability_flow(monkeypatch):
    monkeypatch.setattr(tools.subprocess, "run", _fake_run_factory(agent_id="sess1"))
    monkeypatch.setattr(tools, "list_sessions", lambda *a, **k: json.dumps({"status": "ok", "sessions": [{"id": "sess1"}]}))
    out = json.loads(tools.launch_session({"agent_name": "a"}))
    assert out["status"] == "ok"
    related = json.loads(tools.list_sessions())
    assert any(s.get("id") == out.get("session_id", out.get("agent_id")) for s in related["sessions"])


def test_live_smoke():
    import os, shutil
    if os.environ.get("HERMES_HERDR_SMOKE") != "1":
        pytest.skip("HERMES_HERDR_SMOKE not set — opt-in live smoke")
    if shutil.which("herdr") is None or os.environ.get("HERDR_ENV") != "1":
        pytest.skip("herdr unavailable — cannot run live smoke")
    out = json.loads(tools.launch_session({"agent_name": "hermes-smoke", "readiness_timeout": 15000}))
    assert out["status"] == "ok", out
    listed = json.loads(tools.list_sessions())
    assert listed.get("status") == "ok", listed
    ids = [s.get("id") for s in listed.get("sessions", [])]
    assert out.get("session_id") or out.get("agent_id")  # live session id returned
