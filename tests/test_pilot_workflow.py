import json
import os
import pytest
import tools


def _launched_events():
    return [{"id": "e1", "type": "session.execution.succeeded", "created": 1, "data": {"sessionID": "ses_x"}}]


def test_happy_path_launched(monkeypatch):
    monkeypatch.setattr(tools, "list_sessions", lambda *a, **k: json.dumps({
        "status": "ok", "sessions": [{"id": "ses_x", "agent": "myagent"}]}))
    monkeypatch.setattr(tools, "subscribe_events", lambda *a, **k: json.dumps({
        "status": "ok", "count": 1, "events": _launched_events(), "truncated": False}))
    out = json.loads(tools.pilot_workflow({"workflow_name": "x", "agent_name": "myagent"}))
    assert out["status"] == "launched"
    assert out["session_id"] == "ses_x"
    assert out["terminal_events"]


def test_error_when_no_session_found(monkeypatch):
    monkeypatch.setattr(tools, "list_sessions", lambda *a, **k: json.dumps({
        "status": "ok", "sessions": []}))
    out = json.loads(tools.pilot_workflow({"workflow_name": "x", "agent_name": "nope"}))
    assert out["status"] == "error"


def test_stuck_with_delegate(monkeypatch):
    monkeypatch.setattr(tools, "subscribe_events", lambda *a, **k: json.dumps({
        "status": "ok", "count": 0, "events": [], "truncated": False}))
    calls = []
    def fake_launch(params=None, **kwargs):
        calls.append(params)
        return json.dumps({"status": "ok", "agent_name": params["agent_name"], "session_id": "new_1"})
    monkeypatch.setattr(tools, "launch_session", fake_launch)
    out = json.loads(tools.pilot_workflow({
        "workflow_name": "pilot-x", "session_id": "ses_y", "delegate_on_stuck": True}))
    assert out["status"] == "stuck"
    assert out["delegated"] is True
    assert out["new_session"]["session_id"] == "new_1"
    assert len(calls) == 1
    args = calls[0]["agent_args"]
    assert args[0] == "--prompt"
    assert "/" not in args[1].split()[0] or not args[1].startswith("/")
    assert not any(a.startswith("/") for a in args[1:])


def test_stuck_no_delegate(monkeypatch):
    monkeypatch.setattr(tools, "subscribe_events", lambda *a, **k: json.dumps({
        "status": "ok", "count": 0, "events": [], "truncated": False}))
    calls = []
    monkeypatch.setattr(tools, "launch_session", lambda *a, **k: (calls.append(a) or json.dumps({"status": "ok"})))
    out = json.loads(tools.pilot_workflow({"workflow_name": "x", "session_id": "ses_y", "delegate_on_stuck": False}))
    assert out["status"] == "stuck"
    assert out["delegated"] is False
    assert calls == []


def test_max_wait_clamped(monkeypatch):
    captured = {}
    def fake_sub(params=None, **kwargs):
        captured.update(params or {})
        return json.dumps({"status": "ok", "count": 1, "events": _launched_events()})
    monkeypatch.setattr(tools, "subscribe_events", fake_sub)
    out = json.loads(tools.pilot_workflow({"workflow_name": "x", "session_id": "ses_z", "max_wait_seconds": 9999}))
    assert captured["max_wait_seconds"] == 60.0
    assert out["status"] == "launched"


@pytest.mark.skipif(os.environ.get("HERMES_PILOT_SMOKE") != "1", reason="live smoke opt-in (HERMES_PILOT_SMOKE=1)")
def test_live_smoke():
    out = json.loads(tools.launch_session({"agent_name": "smoke-pilot", "agent_args": ["--prompt", "Run smoke"]}))
    assert out["status"] in ("ok", "error")
