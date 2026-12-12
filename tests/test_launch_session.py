import json
import subprocess
import sys
from pathlib import Path
import pytest

# Plugin source lives in the repo (plugin/) and is the source of truth; the
# installed copy under ~/.hermes/plugins is a deployment of it. Import
# repo-first so tests always exercise the committed code.
REPO_PLUGIN_DIR = Path(__file__).resolve().parents[1] / "plugin"
INSTALLED_PLUGIN_DIR = Path.home() / ".hermes" / "plugins" / "hermes-opencode-bridge"
PLUGIN_DIR = REPO_PLUGIN_DIR if REPO_PLUGIN_DIR.is_dir() else INSTALLED_PLUGIN_DIR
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
                      interactive_ready=True, rc_prompt=0, prompt_stderr="",
                      get_status="done", bridge_ws_exists=True):
    """Fake herdr CLI returning 0.9.5 RPC envelopes: {"id":"cli:<cmd>","result":{...},"type":...}.

    Resource ids live inside result.* — never at the top level. Models the
    bridge topology: one shared workspace (label "hermes-bridge") holding one
    named tab per agent. ``bridge_ws_exists`` toggles whether the ensure
    step finds the workspace already created.
    """
    def fake_run(argv, **kwargs):
        step = argv[1] if len(argv) > 1 else ""
        sub = argv[2] if len(argv) > 2 else ""
        if step == "workspace" and sub == "list":
            workspaces = ([{"workspace_id": ws_id, "label": "hermes-bridge"}]
                          if bridge_ws_exists else [])
            return FakeProcess(stdout=json.dumps({"id": "cli:workspace:list",
                                                  "result": {"workspaces": workspaces},
                                                  "type": "workspace_list"}), returncode=0)
        if step == "workspace" and sub == "create":
            result = {
                "workspace": {"workspace_id": ws_id},
                "tab": {"tab_id": tab_id},
            }
            if not root_pane_missing:
                result["root_pane"] = {"pane_id": pane_id}
            return FakeProcess(stdout=json.dumps({"id": "cli:workspace:create", "result": result,
                                                  "type": "workspace_created"}), returncode=0)
        if step == "tab" and sub == "create":
            result = {"tab": {"tab_id": tab_id}}
            if not root_pane_missing:
                result["root_pane"] = {"pane_id": pane_id}
            return FakeProcess(stdout=json.dumps({"id": "cli:tab:create", "result": result,
                                                  "type": "tab_created"}), returncode=0)
        if step == "tab" and sub == "list":
            return FakeProcess(stdout=json.dumps({"id": "cli:tab:list",
                                                  "result": {"tabs": []},
                                                  "type": "tab_list"}), returncode=0)
        if step == "tab" and sub == "close":
            return FakeProcess(stdout=json.dumps({"id": "cli:tab:close",
                                                  "result": {"type": "ok"},
                                                  "type": "tab_closed"}),
                               returncode=0)
        if step == "pane":
            panes = [] if panes_empty else [{"pane_id": pane_id, "tab_id": tab_id}]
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
        if step == "agent" and sub == "list":
            # reachability probe (issue #3): herdr server answers agent list
            return FakeProcess(stdout=json.dumps({"id": "cli:agent:list",
                                                  "result": {"agents": []},
                                                  "type": "agent_list"}),
                               returncode=0)
        if step == "agent" and sub == "wait":
            return FakeProcess(stdout=json.dumps({"id": "cli:agent:wait",
                                                  "result": {"type": "ok"},
                                                  "type": "agent_wait"}),
                               returncode=0)
        if step == "workspace" and sub == "close":
            return FakeProcess(stdout=json.dumps({"id": "cli:workspace:close",
                                                  "result": {"type": "ok"},
                                                  "type": "workspace_closed"}),
                               returncode=0)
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
                                     "agent_status": get_status,
                                     "agent_session": sess}},
                "type": "agent_updated"}), returncode=0)
        raise AssertionError(f"unexpected argv {argv}")
    return fake_run


# Every launch test runs in a NON-herdr context by default (issue #3): the
# HERDR_ENV hard guard is gone — the fake CLI answers the `herdr agent list`
# reachability probe (see _fake_run_factory), so launch proceeds without the env.
@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.delenv("HERDR_ENV", raising=False)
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
    # bridge topology: shared workspace reused, agent gets its own named tab
    assert out["bridge_workspace"] is True
    tab_creates = [a for a in calls if a[1:3] == ["tab", "create"]]
    assert tab_creates, calls
    assert tab_creates[0][tab_creates[0].index("--label") + 1] == "myagent"
    assert tab_creates[0][tab_creates[0].index("--workspace") + 1] == "ws1"
    # regression: the shared bridge workspace is never created per-agent nor closed
    assert not any(a[1:3] == ["workspace", "create"] for a in calls)
    assert not any(a[1:3] == ["workspace", "close"] for a in calls)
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


def test_cwd_passed_to_tab_create(monkeypatch, tmp_path):
    calls = []
    def fake_run(argv, **kwargs):
        calls.append(argv)
        return _fake_run_factory()(argv, **kwargs)
    monkeypatch.setattr(tools.subprocess, "run", fake_run)
    out = json.loads(tools.launch_session({"agent_name": "a", "cwd": str(tmp_path)}))
    assert out["status"] == "ok"
    tab_calls = [a for a in calls if a[1:3] == ["tab", "create"]]
    assert tab_calls and "--cwd" in tab_calls[0]
    assert tab_calls[0][tab_calls[0].index("--cwd") + 1] == str(tmp_path)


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


def test_launch_succeeds_without_herdr_env(monkeypatch):
    """Issue #3: no HERDR_ENV → probe `herdr agent list` → launch proceeds."""
    monkeypatch.delenv("HERDR_ENV", raising=False)
    monkeypatch.setattr(tools.subprocess, "run", _fake_run_factory())
    out = json.loads(tools.launch_session({"agent_name": "a", "initial_prompt": "go"}))
    assert out["status"] == "ok"
    assert out["session_id"] == "sess1"


def test_herdr_server_unreachable(monkeypatch):
    """Probe failure → `herdr server not reachable (tried: herdr agent list)` (issue #3)."""
    monkeypatch.delenv("HERDR_ENV", raising=False)
    def fake_run(argv, **kwargs):
        if argv[1:3] == ["agent", "list"]:
            return FakeProcess(stderr="connection refused", returncode=1)
        return _fake_run_factory()(argv, **kwargs)
    monkeypatch.setattr(tools.subprocess, "run", fake_run)
    out = json.loads(tools.launch_session({"agent_name": "a"}))
    assert out["status"] == "error"
    assert "herdr server not reachable" in out["detail"]
    assert "tried: herdr agent list" in out["detail"]


def test_herdr_env_fast_path_skips_probe(monkeypatch):
    """HERDR_ENV=1 → reachability probe subprocess skipped (fast-path, issue #3).

    `_herdr_reachable()` is still *called*, but with HERDR_ENV=1 it must
    return via the fast-path without running `herdr agent list`. Verified
    by forbidding `agent list` in the fake CLI while the GC is neutralised
    (the GC would otherwise legitimately enumerate agents).
    """
    monkeypatch.setenv("HERDR_ENV", "1")
    monkeypatch.setattr(tools, "_gc_idle_bridge_tabs", lambda *a, **k: [])
    def fake_run(argv, **kwargs):
        assert argv[1:3] != ["agent", "list"], "probe ran despite HERDR_ENV=1"
        return _fake_run_factory()(argv, **kwargs)
    monkeypatch.setattr(tools.subprocess, "run", fake_run)
    out = json.loads(tools.launch_session({"agent_name": "a", "initial_prompt": "go"}))
    assert out["status"] == "ok", out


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
    if shutil.which("herdr") is None:
        pytest.skip("herdr unavailable — cannot run live smoke")
    reachable, _ = tools._herdr_reachable()
    if not reachable:
        pytest.skip("herdr server not reachable — cannot run live smoke")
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


# ---------------------------------------------------------------------------
# watch_session (issue #3): arm a token-free wake waiter.
# Default = OpenCode-native (plugin/watcher.py SSE + API fallback);
# herdr only via explicit watch_mode="herdr" (legacy agent-wait waiter).
# ---------------------------------------------------------------------------


class _FakePopen:
    """Minimal Popen stand-in: supports the context-manager protocol so the
    real ``subprocess.run`` (used by the ``agent list`` probe) keeps working
    while ``watch_session``'s arm is captured."""
    def __init__(self, pid=424242, *args, **kwargs):
        self.pid = pid
        self.args = args[0] if args else kwargs.get("args", [])
        self.returncode = 0

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def communicate(self, input=None, timeout=None):
        return "", ""

    def wait(self, timeout=None):
        return 0

    def poll(self):
        return 0


def _capture_popen(monkeypatch):
    captured = {}

    def fake_popen(argv, **kwargs):
        captured["argv"] = argv
        captured["kwargs"] = kwargs
        return _FakePopen()

    monkeypatch.setattr(tools.subprocess, "Popen", fake_popen)
    return captured


def test_watch_session_arms_opencode_waiter_by_default(monkeypatch):
    """Default watch_mode is opencode: the tool returns the gateway-runnable
    `python <plugin>/tools.py watch` command and spawns NOTHING (pid None,
    AF-4 / Pitfall 3) — no herdr involved anywhere."""
    captured = _capture_popen(monkeypatch)
    # IN-05: explicit session_id gets a best-effort existence probe; an
    # inconclusive probe (transient/unreachable) must fail-open and arm.
    monkeypatch.setattr(tools, "_probe_session_exists", lambda sid: "inconclusive")
    out = json.loads(tools.watch_session({"session_id": "ses_abc123"}))
    assert out["status"] == "armed", out
    assert out["watch_mode"] == "opencode"
    assert out["session_id"] == "ses_abc123"
    assert out["handle"] == "watch-ses_abc123"
    assert out["pid"] is None
    assert "notify_on_complete" in out["wake_requires"]
    assert out["until"] == ["done", "blocked"]
    argv = out["command"]
    assert argv[1].endswith("tools.py") and argv[2] == "watch"
    assert "--session-id" in argv and argv[argv.index("--session-id") + 1] == "ses_abc123"
    assert "--until" in argv and argv[argv.index("--until") + 1] == "done,blocked"
    assert "--timeout-ms" in argv and argv[argv.index("--timeout-ms") + 1] == "1800000"
    assert "herdr" not in argv
    # opencode mode spawns no duplicate detached waiter: the gateway-run
    # command is the single wake-capable runtime.
    assert "argv" not in captured


def test_watch_session_agent_name_resolved_via_opencode_list(monkeypatch):
    """agent_name → session_id via the OpenCode session list first
    (herdr-agnostic); herdr is not consulted when the list matches."""
    captured = _capture_popen(monkeypatch)
    def fake_list(params=None, **kw):
        return json.dumps({"status": "ok", "sessions": [
            {"agent": "other", "id": "ses_other"},
            {"agent": "a", "id": "ses_match"}]})
    monkeypatch.setattr(tools, "list_sessions", fake_list)
    out = json.loads(tools.watch_session({"agent_name": "a", "until": ["blocked"],
                                          "timeout_ms": 5000}))
    assert out["status"] == "armed", out
    assert out["session_id"] == "ses_match"
    assert out["pid"] is None
    argv = out["command"]
    assert argv[argv.index("--session-id") + 1] == "ses_match"
    assert argv[argv.index("--until") + 1] == "blocked"
    assert argv[argv.index("--timeout-ms") + 1] == "5000"
    assert "herdr" not in argv
    assert "argv" not in captured  # opencode mode spawns nothing


def test_watch_session_herdr_mode_repeat_until(monkeypatch):
    """Explicit watch_mode='herdr' keeps the legacy waiter: `--until` takes
    ONE status per flag and must be REPEATED per state."""
    captured = _capture_popen(monkeypatch)
    out = json.loads(tools.watch_session({"agent_name": "myagent", "watch_mode": "herdr"}))
    assert out["status"] == "armed", out
    assert out["watch_mode"] == "herdr"
    argv = captured["argv"]
    assert argv[:4] == ["herdr", "agent", "wait", "myagent"]
    assert argv[4:8] == ["--until", "done", "--until", "blocked"]
    assert "--timeout" in argv and argv[argv.index("--timeout") + 1] == "1800000"


def test_watch_session_herdr_mode_custom_until(monkeypatch):
    captured = _capture_popen(monkeypatch)
    out = json.loads(tools.watch_session({"agent_name": "a", "watch_mode": "herdr",
                                          "until": ["blocked"], "timeout_ms": 5000}))
    assert out["status"] == "armed"
    argv = captured["argv"]
    assert argv[4:6] == ["--until", "blocked"]
    assert not any(a == "done" for a in argv)
    assert argv[argv.index("--timeout") + 1] == "5000"


def test_watch_session_herdr_mode_requires_agent_name(monkeypatch):
    _capture_popen(monkeypatch)
    out = json.loads(tools.watch_session({"session_id": "ses_x", "watch_mode": "herdr"}))
    assert out["status"] == "error"
    assert "agent_name" in out["detail"]


def test_watch_session_invalid_watch_mode(monkeypatch):
    _capture_popen(monkeypatch)
    out = json.loads(tools.watch_session({"session_id": "ses_x", "watch_mode": "magic"}))
    assert out["status"] == "error"
    assert "watch_mode" in out["detail"]


def test_watch_session_invalid_until_rejected(monkeypatch):
    _capture_popen(monkeypatch)
    out = json.loads(tools.watch_session({"agent_name": "a", "until": ["sleeping"]}))
    assert out["status"] == "error"
    assert "sleeping" in out["detail"]
    for bad in ([], 42, ["done", 3]):
        out = json.loads(tools.watch_session({"agent_name": "a", "until": bad}))
        assert out["status"] == "error"
    # plain string is coerced to a single-status list (convenience)
    # IN-05: explicit session_id probe is inconclusive here (no API mock) -> fail-open arm.
    monkeypatch.setattr(tools, "_probe_session_exists", lambda sid: "inconclusive")
    out = json.loads(tools.watch_session({"session_id": "ses_x", "until": "done"}))
    assert out["status"] == "armed" and out["until"] == ["done"]


def test_watch_session_requires_agent_or_session(monkeypatch):
    out = json.loads(tools.watch_session({}))
    assert out["status"] == "error"
    assert "agent_name" in out["detail"] or "session_id" in out["detail"]


def test_watch_session_herdr_unreachable(monkeypatch):
    """watch_mode='herdr' still probes herdr reachability first."""
    def fake_run(argv, **kwargs):
        return FakeProcess(stderr="connection refused", returncode=1)
    monkeypatch.setattr(tools.subprocess, "run", fake_run)
    out = json.loads(tools.watch_session({"agent_name": "a", "watch_mode": "herdr"}))
    assert out["status"] == "error"
    assert "not reachable" in out["detail"]


def test_watch_session_herdr_missing(monkeypatch):
    monkeypatch.setattr(tools.shutil, "which", lambda name: None)
    out = json.loads(tools.watch_session({"agent_name": "a", "watch_mode": "herdr"}))
    assert out["status"] == "error"
    assert "herdr" in out["detail"].lower()


def test_watch_session_workspace_id_guidance(monkeypatch):
    """Issue #2 residual: a herdr workspace id (w14) passed as session_id must
    produce guidance to use agent_name / a ses_... id, not a bare 'not found'."""
    _capture_popen(monkeypatch)
    out = json.loads(tools.watch_session({"session_id": "w14"}))
    assert out["status"] == "error"
    assert "agent_name" in out["detail"]
    assert "ses_" in out["detail"]


def test_watch_session_agent_name_unresolved(monkeypatch):
    """agent_name unknown to both the OpenCode list and herdr → actionable
    error (no waiter armed on an unresolvable target)."""
    captured = _capture_popen(monkeypatch)
    def fake_list(params=None, **kw):
        return json.dumps({"status": "ok", "sessions": []})
    monkeypatch.setattr(tools, "list_sessions", fake_list)
    def fake_run(argv, **kwargs):
        return FakeProcess(stdout=json.dumps({"id": "cli:agent:list",
                                               "result": {"agents": []},
                                               "type": "agent_list"}), returncode=0)
    monkeypatch.setattr(tools.subprocess, "run", fake_run)
    out = json.loads(tools.watch_session({"agent_name": "ghost"}))
    assert out["status"] == "error"
    assert "ghost" in out["detail"]
    assert "argv" not in captured


# ---------------------------------------------------------------------------
# close_session + idle-tab GC: bridge tabs lifecycle (shared workspace)
# ---------------------------------------------------------------------------


def _fake_run_with_tabs(tabs, agents):
    def fake_run(argv, **kwargs):
        step = argv[1] if len(argv) > 1 else ""
        sub = argv[2] if len(argv) > 2 else ""
        if argv[1:3] == ["workspace", "list"]:
            return FakeProcess(stdout=json.dumps({
                "id": "cli:workspace:list",
                "result": {"workspaces": [{"workspace_id": "wsB", "label": "hermes-bridge"}]},
                "type": "workspace_list"}), returncode=0)
        if argv[1:3] == ["tab", "list"]:
            return FakeProcess(stdout=json.dumps({
                "id": "cli:tab:list", "result": {"tabs": tabs},
                "type": "tab_list"}), returncode=0)
        if argv[1:3] == ["agent", "list"]:
            return FakeProcess(stdout=json.dumps({
                "id": "cli:agent:list", "result": {"agents": agents},
                "type": "agent_list"}), returncode=0)
        if argv[1:3] == ["tab", "close"]:
            return FakeProcess(stdout=json.dumps({
                "id": "cli:tab:close", "result": {"type": "ok"},
                "type": "tab_closed"}), returncode=0)
        return _fake_run_factory()(argv, **kwargs)
    return fake_run


def test_close_session_closes_named_tab(monkeypatch):
    calls = []
    base = _fake_run_with_tabs(
        tabs=[{"tab_id": "wsB:t1", "label": "myagent"},
              {"tab_id": "wsB:t2", "label": "other"}],
        agents=[{"name": "myagent", "agent_status": "done",
                 "agent_session": {"value": "ses_x"}}])
    def fake_run(argv, **kwargs):
        calls.append(argv)
        return base(argv, **kwargs)
    monkeypatch.setattr(tools.subprocess, "run", fake_run)
    monkeypatch.setattr(tools, "_gc_idle_bridge_tabs", lambda *a, **k: [])
    out = json.loads(tools.close_session({"agent_name": "myagent"}))
    assert out["status"] == "ok" and out["closed"] is True, out
    assert out["tab_id"] == "wsB:t1"
    closes = [a for a in calls if a[1:3] == ["tab", "close"]]
    assert closes and closes[0][3] == "wsB:t1"
    assert not any(a[1:3] == ["workspace", "close"] for a in calls)


def test_close_session_no_matching_tab(monkeypatch):
    monkeypatch.setattr(tools.subprocess, "run", _fake_run_with_tabs(
        tabs=[{"tab_id": "wsB:t1", "label": "someone-else"}], agents=[]))
    monkeypatch.setattr(tools, "_gc_idle_bridge_tabs", lambda *a, **k: [])
    out = json.loads(tools.close_session({"agent_name": "ghost"}))
    assert out["status"] == "ok" and out["closed"] is False, out


def test_gc_closes_long_idle_tab_keeps_working(monkeypatch):
    import time as _time
    now_ms = int(_time.time() * 1000)
    old = now_ms - 25 * 60 * 60 * 1000   # > 24h since last update
    recent = now_ms - 60 * 1000
    tabs = [{"tab_id": "wsB:t1", "label": "stale-agent"},
            {"tab_id": "wsB:t2", "label": "busy-agent"},
            {"tab_id": "wsB:t3", "label": "fresh-agent"}]
    agents = [
        {"name": "stale-agent", "agent_status": "idle",
         "agent_session": {"value": "ses_stale"}},
        {"name": "busy-agent", "agent_status": "working",
         "agent_session": {"value": "ses_busy"}},
        {"name": "fresh-agent", "agent_status": "done",
         "agent_session": {"value": "ses_fresh"}},
    ]
    sessions = {
        "ses_stale": {"id": "ses_stale", "time": {"created": old - 1000, "updated": old, "busy": old - 500, "idle": old}},
        "ses_busy": {"id": "ses_busy", "time": {"created": old, "updated": recent, "busy": recent}},
        "ses_fresh": {"id": "ses_fresh", "time": {"created": recent - 1000, "updated": recent, "busy": recent - 500, "idle": recent}},
    }
    monkeypatch.setattr(tools.subprocess, "run", _fake_run_with_tabs(tabs, agents))
    monkeypatch.setattr(tools, "_get_session", lambda sid: sessions.get(sid))
    closed = tools._gc_idle_bridge_tabs()
    assert closed == ["wsB:t1"], closed


# ---------------------------------------------------------------------------
# oneshot_session: launch → blocking wait → read answer → close tab
# ---------------------------------------------------------------------------


def _fake_messages(*texts):
    return [{"type": "assistant", "finish": "stop",
             "content": [{"type": "text", "text": t} for t in texts]}]


def test_extract_final_text_variants():
    assert tools._extract_final_text(_fake_messages("hello")) == "hello"
    assert tools._extract_final_text(_fake_messages("a", "b")) == "a\nb"
    # reasoning/tool-only message → skipped, earlier text wins
    msgs = _fake_messages("answer") + [
        {"type": "assistant", "finish": "tool-calls",
         "content": [{"type": "reasoning", "text": "thinking"},
                     {"type": "text", "text": "intermediate"}]}]
    assert tools._extract_final_text(msgs) == "intermediate"
    assert tools._extract_final_text([]) is None
    assert tools._extract_final_text([{"type": "user", "content": []}]) is None
    assert tools._extract_final_text("not-a-list") is None
    # unfinished assistant message (still generating) → no result yet
    assert tools._extract_final_text(
        [{"type": "assistant", "finish": None,
          "content": [{"type": "text", "text": "partial"}]}]) is None


def test_oneshot_ok_extracts_result_and_closes(monkeypatch):
    calls = []

    def fake_run(argv, **kwargs):
        calls.append(argv)
        return _fake_run_factory()(argv, **kwargs)

    monkeypatch.setattr(tools.subprocess, "run", fake_run)
    monkeypatch.setattr(tools, "_last_assistant_text",
                        lambda sid: "the answer is 42")
    out = json.loads(tools.oneshot_session({"prompt": "what is the answer?",
                                            "agent_name": "os1"}))
    assert out["status"] == "ok", out
    assert out["result"] == "the answer is 42"
    assert out["agent_name"] == "os1" and out["session_id"] == "sess1"
    assert out["workspace_id"] == "ws1" and out["agent_status"] == "done"
    assert out["tab_closed"] is True and out["workspace_closed"] is True  # alias kept
    waits = [a for a in calls if a[1:3] == ["agent", "wait"]]
    assert waits and waits[0][:4] == ["herdr", "agent", "wait", "os1"]
    assert waits[0][4:8] == ["--until", "done", "--until", "blocked"]  # repeat-flag syntax
    closes = [a for a in calls if a[1:3] == ["tab", "close"]]
    assert closes and closes[0][3] == "tab1"
    # regression: the shared bridge workspace is NEVER closed
    assert not any(a[1:3] == ["workspace", "close"] for a in calls)


def test_oneshot_blocked_returns_pending_forms(monkeypatch):
    monkeypatch.setattr(tools.subprocess, "run", _fake_run_factory(get_status="blocked"))
    monkeypatch.setattr(tools, "_last_assistant_text",
                        lambda sid: (_ for _ in ()).throw(AssertionError("must not read result on blocked")))
    monkeypatch.setattr(tools, "list_pending_forms",
                        lambda p: json.dumps({"status": "ok", "count": 1,
                                              "forms": [{"id": "f1", "session_id": "sess1"}]}))
    out = json.loads(tools.oneshot_session({"prompt": "x", "agent_name": "os2"}))
    assert out["status"] == "blocked", out
    assert out["result"] is None
    assert out["pending_forms"] and out["pending_forms"][0]["id"] == "f1"
    assert out["tab_closed"] is True and out["workspace_closed"] is True


def test_oneshot_timeout_leaves_workspace(monkeypatch):
    calls = []

    def fake_run(argv, **kwargs):
        calls.append(argv)
        if argv[1:3] == ["agent", "wait"]:
            raise subprocess.TimeoutExpired(cmd=argv, timeout=1)
        return _fake_run_factory()(argv, **kwargs)

    monkeypatch.setattr(tools.subprocess, "run", fake_run)
    out = json.loads(tools.oneshot_session({"prompt": "x", "agent_name": "os3",
                                            "timeout_ms": 1000}))
    assert out["status"] == "timeout", out
    assert out["tab_closed"] is False and out["workspace_closed"] is False
    assert "inspect" in out["detail"] or "left open" in out["detail"]
    assert not any(a[1:3] == ["tab", "close"] for a in calls)
    assert not any(a[1:3] == ["workspace", "close"] for a in calls)


def test_oneshot_keep_workspace(monkeypatch):
    calls = []

    def fake_run(argv, **kwargs):
        calls.append(argv)
        return _fake_run_factory()(argv, **kwargs)

    monkeypatch.setattr(tools.subprocess, "run", fake_run)
    monkeypatch.setattr(tools, "_last_assistant_text", lambda sid: "r")
    out = json.loads(tools.oneshot_session({"prompt": "x", "agent_name": "os4",
                                            "keep_workspace": True}))
    assert out["status"] == "ok" and out["tab_closed"] is False and out["workspace_closed"] is False
    assert not any(a[1:3] == ["tab", "close"] for a in calls)
    assert not any(a[1:3] == ["workspace", "close"] for a in calls)


def test_oneshot_validation(monkeypatch):
    assert json.loads(tools.oneshot_session({}))["status"] == "error"  # prompt required
    assert json.loads(tools.oneshot_session({"prompt": 42}))["status"] == "error"
    assert json.loads(tools.oneshot_session({"prompt": "x",
                                             "agent_name": "Bad Name!"}))["status"] == "error"
    assert json.loads(tools.oneshot_session({"prompt": "x",
                                             "agent_args": "--flag"}))["status"] == "error"


def test_oneshot_auto_name(monkeypatch):
    monkeypatch.setattr(tools.subprocess, "run", _fake_run_factory())
    monkeypatch.setattr(tools, "_last_assistant_text", lambda sid: "r")
    out = json.loads(tools.oneshot_session({"prompt": "x"}))
    assert out["status"] == "ok", out
    assert out["agent_name"].startswith("oneshot-")


def test_oneshot_launch_failure_passthrough(monkeypatch):
    monkeypatch.setattr(tools.subprocess, "run", _fake_run_factory(rc_agent=2))
    out = json.loads(tools.oneshot_session({"prompt": "x", "agent_name": "os5"}))
    assert out["status"] == "error"
    assert out.get("workspace_id") == "ws1"  # orphan cleanup hint preserved verbatim


def test_oneshot_wait_error_closes_tab(monkeypatch):
    def fake_run(argv, **kwargs):
        if argv[1:3] == ["agent", "wait"]:
            return FakeProcess(stderr="socket died", returncode=3)
        return _fake_run_factory()(argv, **kwargs)

    monkeypatch.setattr(tools.subprocess, "run", fake_run)
    out = json.loads(tools.oneshot_session({"prompt": "x", "agent_name": "os6"}))
    assert out["status"] == "error", out
    assert "exit 3" in out["detail"] and "socket died" in out["detail"]
    assert out["tab_closed"] is True and out["workspace_closed"] is True


def test_oneshot_live_smoke():
    """Opt-in: full lifecycle against the real herdr/server. HERMES_ONESHOT_SMOKE=1."""
    import os, shutil
    if os.environ.get("HERMES_ONESHOT_SMOKE") != "1":
        pytest.skip("HERMES_ONESHOT_SMOKE not set — opt-in live smoke")
    if shutil.which("herdr") is None:
        pytest.skip("herdr unavailable — cannot run live smoke")
    reachable, _ = tools._herdr_reachable()
    if not reachable:
        pytest.skip("herdr server not reachable — cannot run live smoke")
    out = json.loads(tools.oneshot_session(
        {"prompt": "Reply with exactly: ONESHOT-OK", "agent_name": "hermes-oneshot",
         "timeout_ms": 300000}))
    assert out["status"] == "ok", out
    assert "ONESHOT-OK" in (out.get("result") or "")
    assert out["workspace_closed"] is True


# ---------------------------------------------------------------------------
# launch mode api (issue #4): REST-native launch, no herdr involvement
# ---------------------------------------------------------------------------


class _FakeResp:
    def __init__(self, body, status=200):
        self._body = body
        self.status_code = status

    def raise_for_status(self):
        if self.status_code >= 400:
            import httpx
            raise httpx.HTTPStatusError(
                "err", request=httpx.Request("POST", "/"),
                response=httpx.Response(self.status_code, text="bad"))

    def json(self):
        return self._body


def _fake_api_client(monkeypatch, session_get=None, post_status=200):
    """Fake OpenCode HTTP client for api-mode tests; records every call.

    session_get: callable() -> dict for GET /session/{id} (oneshot poll),
    or a fixed dict. Defaults to a finished session (busy+idle).
    """
    calls = []

    class FakeClient:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def post(self, path, json=None):
            calls.append({"method": "POST", "path": path, "json": json})
            if path == "/session":
                return _FakeResp({"data": {"id": "ses_api1"}}, status=post_status)
            return _FakeResp({"data": {}}, status=post_status)

        def get(self, path):
            calls.append({"method": "GET", "path": path})
            if session_get is None:
                body = {"data": {"id": "ses_api1",
                                 "time": {"created": 100, "busy": 200, "idle": 300}}}
            elif callable(session_get):
                body = {"data": session_get()}
            else:
                body = {"data": session_get}
            return _FakeResp(body)

    monkeypatch.setattr(tools._client, "build_client", lambda *a, **kw: FakeClient())
    return calls


def _forbid_herdr(monkeypatch):
    def boom(argv, **kwargs):
        raise AssertionError(f"herdr CLI must not be called in api mode: {argv}")

    monkeypatch.setattr(tools.subprocess, "run", boom)


def test_api_launch_contract(monkeypatch):
    """HERMES_LAUNCH_MODE=api → POST /session + /prompt, same JSON contract,
    zero herdr calls (exercise the full launch, not just the helper)."""
    monkeypatch.setenv("HERMES_LAUNCH_MODE", "api")
    _forbid_herdr(monkeypatch)
    calls = _fake_api_client(monkeypatch)
    out = json.loads(tools.launch_session(
        {"agent_name": "apiagent", "initial_prompt": "hello task",
         "model": "omniroute/combo-free-distrib"}))
    assert out["status"] == "ok", out
    assert out["launch_mode"] == "api"
    assert out["session_id"] == "ses_api1" and out["agent_id"] == "ses_api1"
    assert out["workspace_id"] is None and out["tab_id"] is None and out["pane_id"] is None
    assert out["session_pending"] is False and out["interactive_ready"] is True
    posts = [c for c in calls if c["method"] == "POST"]
    assert posts[0]["path"] == "/session"
    # agent is the resolved OpenCode agent (default build), NOT the bridge
    # label "apiagent" (unknown agents fail at first prompt — verified live)
    assert posts[0]["json"] == {"agent": "build",
                                "model": {"id": "combo-free-distrib",
                                          "providerID": "omniroute"}}
    assert out["api_agent"] == "build" and "api agent 'build'" in out.get("note", "")
    assert posts[1]["path"] == "/session/ses_api1/prompt"
    assert posts[1]["json"] == {"text": "hello task"}


def test_api_launch_bare_and_model_only(monkeypatch):
    """No prompt → idle session; bare model id (no provider) maps to id-only."""
    monkeypatch.setenv("HERMES_LAUNCH_MODE", "api")
    _forbid_herdr(monkeypatch)
    calls = _fake_api_client(monkeypatch)
    out = json.loads(tools.launch_session({"agent_name": "a", "model": "gpt-4"}))
    assert out["status"] == "ok" and out["agent_status"] == "idle", out
    assert calls[0]["json"] == {"agent": "build", "model": {"id": "gpt-4"}}
    assert not any(c["path"].endswith("/prompt") for c in calls)


def test_api_launch_ignored_params_noted(monkeypatch, tmp_path):
    """cwd/agent_args/reasoning_effort are ignored in api mode — but noted,
    never silently dropped (issue #4 contract)."""
    monkeypatch.setenv("HERMES_LAUNCH_MODE", "api")
    _forbid_herdr(monkeypatch)
    _fake_api_client(monkeypatch)
    out = json.loads(tools.launch_session(
        {"agent_name": "a", "cwd": str(tmp_path),
         "agent_args": ["--foo"], "reasoning_effort": "high"}))
    assert out["status"] == "ok", out
    note = out.get("note", "")
    assert "cwd ignored" in note
    assert "agent_args" in note and "reasoning_effort" in note


def test_api_launch_http_error(monkeypatch):
    monkeypatch.setenv("HERMES_LAUNCH_MODE", "api")
    _forbid_herdr(monkeypatch)
    _fake_api_client(monkeypatch, post_status=500)
    out = json.loads(tools.launch_session({"agent_name": "a"}))
    assert out["status"] == "error" and out["launch_mode"] == "api"
    assert "500" in out["detail"]


def test_api_launch_mode_invalid_falls_back_herdr(monkeypatch):
    """Invalid HERMES_LAUNCH_MODE → herdr default + note (never a crash)."""
    monkeypatch.setenv("HERMES_LAUNCH_MODE", "carrier-pigeon")
    monkeypatch.setattr(tools.subprocess, "run", _fake_run_factory())
    out = json.loads(tools.launch_session({"agent_name": "a", "initial_prompt": "go"}))
    assert out["status"] == "ok" and out["launch_mode"] == "herdr", out
    assert "HERMES_LAUNCH_MODE" in out.get("note", "")


def test_api_oneshot_done_extracts_result(monkeypatch):
    """Oneshot in api mode: poll session (idle set) → done → answer extracted,
    no herdr wait/close calls."""
    monkeypatch.setenv("HERMES_LAUNCH_MODE", "api")
    _forbid_herdr(monkeypatch)
    polls = {"n": 0}

    def session_get():
        polls["n"] += 1
        if polls["n"] < 2:  # first poll: still busy
            return {"id": "ses_api1", "time": {"created": 100, "busy": 200}}
        return {"id": "ses_api1", "time": {"created": 100, "busy": 200, "idle": 300}}

    _fake_api_client(monkeypatch, session_get=session_get)
    monkeypatch.setattr(tools.time, "sleep", lambda s: None)  # no real waiting
    monkeypatch.setattr(tools, "_last_assistant_text", lambda sid: "api answer")
    out = json.loads(tools.oneshot_session({"prompt": "q", "agent_name": "osapi1",
                                            "timeout_ms": 60000}))
    assert out["status"] == "ok", out
    assert out["result"] == "api answer"
    assert out["launch_mode"] == "api" and out["agent_status"] == "done"
    assert out["workspace_id"] is None and out["workspace_closed"] is False


def test_api_oneshot_blocked_returns_pending_forms(monkeypatch):
    monkeypatch.setenv("HERMES_LAUNCH_MODE", "api")
    _forbid_herdr(monkeypatch)
    _fake_api_client(monkeypatch, session_get={"id": "ses_api1",
                                                "time": {"created": 100, "busy": 200}})
    monkeypatch.setattr(tools.time, "sleep", lambda s: None)
    monkeypatch.setattr(tools, "_last_assistant_text",
                        lambda sid: (_ for _ in ()).throw(AssertionError("must not read result on blocked")))
    monkeypatch.setattr(tools, "list_pending_forms",
                        lambda p: json.dumps({"status": "ok", "count": 1,
                                              "forms": [{"id": "f9", "session_id": "ses_api1"}]}))
    out = json.loads(tools.oneshot_session({"prompt": "x", "agent_name": "osapi2",
                                            "timeout_ms": 60000}))
    assert out["status"] == "blocked", out
    assert out["result"] is None
    assert out["pending_forms"] and out["pending_forms"][0]["id"] == "f9"


def test_api_oneshot_timeout(monkeypatch):
    monkeypatch.setenv("HERMES_LAUNCH_MODE", "api")
    _forbid_herdr(monkeypatch)
    _fake_api_client(monkeypatch, session_get={"id": "ses_api1",
                                                "time": {"created": 100, "busy": 200}})
    monkeypatch.setattr(tools.time, "sleep", lambda s: None)
    # freeze the clock: deadline never reached by the loop guard itself →
    # instead bound via a tiny budget and count polls through sleep calls
    sleeps = {"n": 0}
    monkeypatch.setattr(tools.time, "sleep", lambda s: sleeps.__setitem__("n", sleeps["n"] + 1))
    out = json.loads(tools.oneshot_session({"prompt": "x", "agent_name": "osapi3",
                                            "timeout_ms": 1000}))
    assert out["status"] == "timeout", out
    assert "api mode" in out["detail"]
    assert out["workspace_closed"] is False


def test_herdr_mode_unchanged_by_default(monkeypatch):
    """Regression: with no HERMES_LAUNCH_MODE, launch is herdr (workspace ws1)."""
    monkeypatch.delenv("HERMES_LAUNCH_MODE", raising=False)
    monkeypatch.setattr(tools.subprocess, "run", _fake_run_factory())
    out = json.loads(tools.launch_session({"agent_name": "a", "initial_prompt": "go"}))
    assert out["status"] == "ok" and out["launch_mode"] == "herdr"
    assert out["workspace_id"] == "ws1"


def test_api_live_smoke(monkeypatch):
    """Opt-in: REAL api-mode round-trip (POST /session + /prompt + poll).
    HERMES_API_SMOKE=1; herdr is never touched (works with herdr off PATH)."""
    import os
    if os.environ.get("HERMES_API_SMOKE") != "1":
        pytest.skip("HERMES_API_SMOKE not set — opt-in live smoke")
    monkeypatch.setenv("HERMES_LAUNCH_MODE", "api")
    launched = json.loads(tools.launch_session(
        {"agent_name": "hermes-api-smoke",
         "initial_prompt": "Reply with exactly: API-SMOKE-OK",
         "model": "omniroute/combo-free-distrib"}))
    assert launched["status"] == "ok" and launched["launch_mode"] == "api", launched
    assert launched["session_id"] and launched["session_id"].startswith("ses_")
    assert launched["workspace_id"] is None
    # poll until the session stops being busy (same signals oneshot api uses)
    import time as _time
    deadline = _time.time() + 180
    while _time.time() < deadline:
        if tools._api_session_status(tools._get_session(launched["session_id"])) == "done":
            break
        result = tools._last_assistant_text(launched["session_id"])
        if result and "API-SMOKE-OK" in result:
            break
        _time.sleep(2.0)
    result = tools._last_assistant_text(launched["session_id"])
    assert result and "API-SMOKE-OK" in result


def test_watch_opencode_live_smoke(monkeypatch):
    """Opt-in: REAL OpenCode-native watcher round-trip — api-mode launch
    (no herdr), arm watch_session by session_id, run the waiter command,
    verify it exits 0 on done. HERMES_WATCH_OPENCODE_SMOKE=1."""
    import os
    if os.environ.get("HERMES_WATCH_OPENCODE_SMOKE") != "1":
        pytest.skip("HERMES_WATCH_OPENCODE_SMOKE not set — opt-in live smoke")
    monkeypatch.setenv("HERMES_LAUNCH_MODE", "api")
    launched = json.loads(tools.launch_session(
        {"agent_name": "hermes-watch-oc",
         "initial_prompt": "Reply with exactly: WATCH-OC-OK",
         "model": "omniroute/combo-free-distrib"}))
    assert launched["status"] == "ok" and launched["launch_mode"] == "api", launched
    session_id = launched["session_id"]
    assert session_id and session_id.startswith("ses_")
    watched = json.loads(tools.watch_session({"session_id": session_id,
                                               "timeout_ms": 180000}))
    assert watched["status"] == "armed" and watched["watch_mode"] == "opencode", watched
    assert "herdr" not in watched["command"]
    waiter = subprocess.Popen(watched["command"], stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, text=True)
    try:
        rc = waiter.wait(timeout=240)
        assert rc == 0, f"opencode waiter exited {rc} (expected 0 on session done)"
    finally:
        if waiter.poll() is None:
            waiter.kill()


def test_watch_live_smoke():
    """Opt-in: arm a real waiter on a throwaway agent, verify `done` wakes it."""
    import os, shutil
    if os.environ.get("HERMES_WATCH_SMOKE") != "1":
        pytest.skip("HERMES_WATCH_SMOKE not set — opt-in live smoke")
    if shutil.which("herdr") is None:
        pytest.skip("herdr unavailable — cannot run live smoke")
    reachable, _ = tools._herdr_reachable()
    if not reachable:
        pytest.skip("herdr server not reachable — cannot run live smoke")
    workspace_id = None
    waiter = None
    try:
        out = json.loads(tools.launch_session({"agent_name": "hermes-watch",
                                                "initial_prompt": "Reply OK.",
                                                "readiness_timeout": 15000}))
        assert out["status"] == "ok", out
        workspace_id = out.get("workspace_id")
        watched = json.loads(tools.watch_session({"agent_name": "hermes-watch",
                                                   "watch_mode": "herdr",
                                                   "timeout_ms": 120000}))
        assert watched["status"] == "armed", watched
        waiter = subprocess.Popen(watched["command"], stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, text=True)
        rc = waiter.wait(timeout=150)
        assert rc == 0, f"waiter exited {rc} (expected 0 on agent done)"
    finally:
        if waiter is not None and waiter.poll() is None:
            waiter.kill()
        if workspace_id:
            subprocess.run(["herdr", "workspace", "close", workspace_id],
                           capture_output=True, text=True, timeout=30)
