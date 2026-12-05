import json
import subprocess
import sys
from pathlib import Path
import pytest

PLUGIN_DIR = Path.home() / ".hermes" / "plugins" / "hermes-opencode-bridge"
sys.path.insert(0, str(PLUGIN_DIR))

import tools  # noqa: E402

_UNSET = object()


class FakeProcess:
    def __init__(self, stdout="", stderr="", returncode=0):
        self.stdout = stdout
        self.stderr = stderr
        self.returncode = returncode


def _fake_run_factory(ws_id="ws1", tab_id="tab1", pane_id="pane1", session_id="sess1",
                      rc_agent=0, agent_stderr="", start_session=None,
                      get_session=_UNSET, root_pane_missing=False, panes_empty=False,
                      interactive_ready=True, rc_prompt=0, prompt_stderr=""):
    """Fake herdr CLI returning 0.9.5 RPC envelopes: {"id":"cli:<cmd>","result":{...},"type":...}.

    Resource ids live inside result.* — never at the top level.
    """
    def fake_run(argv, **kwargs):
        step = argv[1] if len(argv) > 1 else ""
        sub = argv[2] if len(argv) > 2 else ""
        if step == "workspace":
            result = {
                "workspace": {"workspace_id": ws_id},
                "tab": {"tab_id": tab_id},
            }
            if not root_pane_missing:
                result["root_pane"] = {"pane_id": pane_id}
            return FakeProcess(stdout=json.dumps({"id": "cli:workspace:create", "result": result,
                                                  "type": "workspace_created"}), returncode=0)
        if step == "pane":
            panes = [] if panes_empty else [{"pane_id": pane_id}]
            return FakeProcess(stdout=json.dumps({"id": "cli:pane:list",
                                                  "result": {"panes": panes}, "type": "pane_list"}),
                               returncode=0)
        if step == "agent" and sub == "start":
            return FakeProcess(stdout=json.dumps({
                "id": "cli:agent:start",
                "result": {"agent": {"name": argv[3], "pane_id": pane_id,
                                     "interactive_ready": interactive_ready,
                                     "agent_status": "running",
                                     "agent_session": start_session}},
                "type": "agent_started"}),
                stderr=agent_stderr, returncode=rc_agent)
        if step == "agent" and sub == "prompt":
            return FakeProcess(stdout=json.dumps({"id": "cli:agent:prompt",
                                                  "result": {"type": "ok"},
                                                  "type": "prompt_submitted"}),
                               stderr=prompt_stderr, returncode=rc_prompt)
        if step == "agent" and sub == "get":
            sess = {"value": session_id} if get_session is _UNSET else get_session
            return FakeProcess(stdout=json.dumps({
                "id": "cli:agent:get",
                "result": {"agent": {"name": argv[3], "interactive_ready": True,
                                     "agent_session": sess}},
                "type": "agent_updated"}), returncode=0)
        raise AssertionError(f"unexpected argv {argv}")
    return fake_run


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setenv("HERDR_ENV", "1")
    monkeypatch.setattr(tools.shutil, "which", lambda name: "/usr/bin/herdr")


def test_happy_path(monkeypatch):
    calls = []
    def fake_run(argv, **kwargs):
        calls.append(argv)
        return _fake_run_factory()(argv, **kwargs)
    monkeypatch.setattr(tools.subprocess, "run", fake_run)
    out = json.loads(tools.launch_session({"agent_name": "myagent", "initial_prompt": "do the thing"}))
    assert out["status"] == "ok"
    assert out["agent_name"] == "myagent"
    assert out["workspace_id"] == "ws1"
    assert out["tab_id"] == "tab1"
    assert out["pane_id"] == "pane1"
    assert out["session_id"] == "sess1"  # polled from agent get after prompt delivery
    assert out["session_pending"] is False
    # the prompt goes through `herdr agent prompt` — NEVER via agent start args
    prompts = [a for a in calls if a[1:3] == ["agent", "prompt"]]
    assert prompts and prompts[0][3] == "myagent" and prompts[0][4] == "do the thing"
    starts = [a for a in calls if a[1:3] == ["agent", "start"]]
    assert starts and not any("--prompt" in a for a in starts)
    # regression: the separate `tab create` step is gone (fresh workspace has 1 tab + 1 pane)
    assert not any(argv[1:3] == ["tab", "create"] for argv in calls)
    # regression: no top-level "cli:*" envelope id may leak back into any CLI call
    assert not any(any(str(a).startswith("cli:") for a in argv[1:]) for argv in calls)


def test_bare_launch_does_not_poll(monkeypatch):
    """No initial_prompt → no session exists yet; return immediately with pending + note."""
    calls = []
    def fake_run(argv, **kwargs):
        calls.append(argv)
        return _fake_run_factory()(argv, **kwargs)
    monkeypatch.setattr(tools.subprocess, "run", fake_run)
    out = json.loads(tools.launch_session({"agent_name": "a"}))
    assert out["status"] == "ok"
    assert out["session_id"] is None
    assert out["session_pending"] is True
    assert "note" in out  # bare-TUI guidance for the caller
    assert not any(a[1:3] == ["agent", "get"] for a in calls)  # no pointless polling


def test_initial_prompt_must_be_string(monkeypatch):
    out = json.loads(tools.launch_session({"agent_name": "a", "initial_prompt": 42}))
    assert out["status"] == "error"
    assert "initial_prompt" in out["detail"]


def test_cwd_passed_to_workspace_create(monkeypatch, tmp_path):
    calls = []
    def fake_run(argv, **kwargs):
        calls.append(argv)
        return _fake_run_factory()(argv, **kwargs)
    monkeypatch.setattr(tools.subprocess, "run", fake_run)
    out = json.loads(tools.launch_session({"agent_name": "a", "cwd": str(tmp_path)}))
    assert out["status"] == "ok"
    ws_calls = [a for a in calls if a[1] == "workspace"]
    assert ws_calls and "--cwd" in ws_calls[0]
    assert ws_calls[0][ws_calls[0].index("--cwd") + 1] == str(tmp_path)


def test_invalid_cwd_rejected(monkeypatch):
    out = json.loads(tools.launch_session({"agent_name": "a", "cwd": "/nonexistent-dir-xyz"}))
    assert out["status"] == "error"
    assert "cwd" in out["detail"]


def test_initial_prompt_delivery_failure(monkeypatch):
    monkeypatch.setattr(tools.subprocess, "run",
                        _fake_run_factory(rc_prompt=1, prompt_stderr="pane gone"))
    out = json.loads(tools.launch_session({"agent_name": "a", "initial_prompt": "x"}))
    assert out["status"] == "error"
    assert "initial prompt" in out["detail"].lower()
    assert out.get("workspace_id") == "ws1"  # cleanup hint so no workspace is orphaned


def test_session_pending_after_prompt(monkeypatch):
    """Prompt delivered but agent_session stays null within the window → pending + re-poll note."""
    monkeypatch.setattr(tools.subprocess, "run",
                        _fake_run_factory(get_session=None))
    out = json.loads(tools.launch_session({"agent_name": "a", "initial_prompt": "x",
                                           "readiness_timeout": 1000}))
    assert out["status"] == "ok"
    assert out["session_id"] is None
    assert out["session_pending"] is True
    assert "re-poll" in out.get("note", "")


def test_readiness_wait(monkeypatch):
    """Start envelope without interactive_ready → confirmed via agent get before proceeding."""
    monkeypatch.setattr(tools.subprocess, "run",
                        _fake_run_factory(interactive_ready=False))
    out = json.loads(tools.launch_session({"agent_name": "a", "readiness_timeout": 5000}))
    assert out["status"] == "ok"
    assert out["interactive_ready"] is True
    assert out["session_id"] == "sess1"  # from the confirming agent get


def test_pane_list_fallback(monkeypatch):
    """No root_pane in the create envelope → pane list → result.panes[0].pane_id."""
    captured = {}
    def fake_run(argv, **kwargs):
        if argv[1] == "agent" and argv[2] == "start":
            captured["argv"] = argv
        return _fake_run_factory(pane_id="pane9", root_pane_missing=True)(argv, **kwargs)
    monkeypatch.setattr(tools.subprocess, "run", fake_run)
    out = json.loads(tools.launch_session({"agent_name": "a"}))
    assert out["status"] == "ok"
    assert out["pane_id"] == "pane9"
    assert captured["argv"][captured["argv"].index("--pane") + 1] == "pane9"


def test_no_pane_available(monkeypatch):
    monkeypatch.setattr(tools.subprocess, "run",
                        _fake_run_factory(root_pane_missing=True, panes_empty=True))
    out = json.loads(tools.launch_session({"agent_name": "a"}))
    assert out["status"] == "error"
    assert "no pane" in out["detail"].lower()
    assert out.get("workspace_id") == "ws1"  # cleanup hint for the caller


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
    assert out.get("exit_code") == 2 or "boom" in out["detail"]
    assert out.get("workspace_id") == "ws1"  # cleanup hint so no workspace is orphaned


def test_timeout(monkeypatch):
    def fake_run(argv, **kwargs):
        if argv[1] == "agent" and argv[2] == "start":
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


def test_workspace_envelope_without_result(monkeypatch):
    def fake_run(argv, **kwargs):
        if argv[1] == "workspace":
            return FakeProcess(stdout=json.dumps({"id": "cli:workspace:create", "type": "x"}), returncode=0)
        return _fake_run_factory()(argv, **kwargs)
    monkeypatch.setattr(tools.subprocess, "run", fake_run)
    out = json.loads(tools.launch_session({"agent_name": "a"}))
    assert out["status"] == "error"
    assert "result" in out["detail"] or "workspace" in out["detail"].lower()


def test_model_effort_passed_through(monkeypatch):
    captured = {}
    def fake_run(argv, **kwargs):
        if argv[1] == "agent" and argv[2] == "start":
            captured["argv"] = argv
        return _fake_run_factory()(argv, **kwargs)
    monkeypatch.setattr(tools.subprocess, "run", fake_run)
    tools.launch_session({"agent_name": "a", "model": "gpt-4", "reasoning_effort": "high",
                          "agent_args": ["--foo"]})
    assert "--model" in captured["argv"] and "gpt-4" in captured["argv"]
    assert "--reasoning-effort" in captured["argv"] and "high" in captured["argv"]
    assert captured["argv"][-1] == "--foo"


def test_reachability_flow(monkeypatch):
    monkeypatch.setattr(tools.subprocess, "run", _fake_run_factory(session_id="sess1"))
    monkeypatch.setattr(tools, "list_sessions", lambda *a, **k: json.dumps({"status": "ok", "sessions": [{"id": "sess1"}]}))
    out = json.loads(tools.launch_session({"agent_name": "a", "initial_prompt": "go"}))
    assert out["status"] == "ok"
    related = json.loads(tools.list_sessions())
    assert any(s.get("id") == out.get("session_id", out.get("agent_id")) for s in related["sessions"])


def test_live_smoke():
    import os, shutil
    if os.environ.get("HERMES_HERDR_SMOKE") != "1":
        pytest.skip("HERMES_HERDR_SMOKE not set — opt-in live smoke")
    if shutil.which("herdr") is None or os.environ.get("HERDR_ENV") != "1":
        pytest.skip("herdr unavailable — cannot run live smoke")
    workspace_id = None
    try:
        out = json.loads(tools.launch_session({"agent_name": "hermes-smoke",
                                               "initial_prompt": "Reply with OK.",
                                               "readiness_timeout": 15000}))
        assert out["status"] == "ok", out
        workspace_id = out.get("workspace_id")
        listed = json.loads(tools.list_sessions())
        assert listed.get("status") == "ok", listed
        assert out.get("session_id") or out.get("session_pending")  # session id or explicit pending
    finally:
        # `herdr agent terminate` does not exist — close the workspace instead
        if workspace_id:
            subprocess.run(["herdr", "workspace", "close", workspace_id],
                           capture_output=True, text=True, timeout=30)
