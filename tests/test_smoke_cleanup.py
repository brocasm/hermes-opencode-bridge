"""Offline contract tests for the tab-scoped smoke cleanup (issue #7).

Proves the helpers in ``tests/test_smoke_e2e.py`` close ONLY the smoke
agent's herdr tab — via the plugin primitive ``tools.close_session``
(``herdr tab close <tab_id>``) — and NEVER touch the shared bridge
workspace every sibling agent lives in. The herdr CLI boundary is fully
mocked: no live herdr workspace/tab operation runs here.

Contract under test (must_haves, 261211-wtn):
  A. ``_close_agent_tab`` removes only the smoke agent's tab; the shared
     workspace is never closed (zero ``workspace close`` argv, workspace
     still listed after the close); sibling tabs survive.
  B. ``_agent_tab_present`` tracks the smoke agent's TAB only — True before
     the close, False after; a sibling tab is not mistaken for it.
  C. The payload seam scopes the close to one agent: ``agent_name`` always,
     ``session_id`` only when passed.
"""

import json
import sys
from pathlib import Path

import pytest

# tests/ is not a package (no __init__.py); pytest's prepend import mode
# makes test_smoke_e2e importable by its bare name once this directory is
# on sys.path.
TESTS_DIR = Path(__file__).resolve().parent
if str(TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(TESTS_DIR))

from test_smoke_e2e import _agent_tab_present, _close_agent_tab  # noqa: E402
from test_smoke_e2e import tools as smoke_tools  # noqa: E402

AGENT = "hermes-smoke-1"
WS_ID = "w18"

# Every herdr argv the cleanup path is allowed to issue. Anything else
# (notably `herdr workspace close`) fails the behavioural guard below.
MODELLED_ARGV_HEADS = (
    ("herdr", "workspace", "list"),
    ("herdr", "tab", "list"),
    ("herdr", "tab", "close"),
    ("herdr", "agent", "list"),
)


class FakeProcess:
    """Stand-in for subprocess.CompletedProcess."""

    def __init__(self, result=None, returncode=0, stderr=""):
        self.returncode = returncode
        self.stdout = "" if result is None else json.dumps({"result": result})
        self.stderr = stderr


def _initial_state():
    """Shared bridge workspace `w18` holding the smoke tab + a sibling."""
    return {
        "workspaces": [{"workspace_id": WS_ID, "label": "hermes-bridge"}],
        "tabs": [
            {"tab_id": "t-smoke", "label": AGENT},
            {"tab_id": "t-other", "label": "other-agent"},
        ],
    }


def make_fake_herdr(state, recorder):
    """Fake herdr CLI over a mutable `state` dict; records every argv.

    Modelled commands:
      workspace list           -> {"workspaces": state["workspaces"]}
      tab list --workspace <id>-> {"tabs": state["tabs"]} when <id> is a
                                   known workspace, else empty
      tab close <tab_id>       -> drops that tab from state["tabs"]
      agent list               -> {"agents": []} (keeps the opportunistic
                                   idle-tab GC inert: no agent metadata =>
                                   no session => no extra close)
    Any unmodelled argv returns an explicit failure envelope (rc=1) so an
    unexpected CLI call surfaces as a test error, not a silent pass.
    """
    ws_ids = {w["workspace_id"] for w in state["workspaces"]}

    def fake_run(argv, **kwargs):
        recorder.append(list(argv))
        argv = [str(a) for a in argv]
        if argv[:2] == ["herdr", "workspace"] and argv[2:3] == ["list"]:
            return FakeProcess({"workspaces": state["workspaces"]})
        if argv[:3] == ["herdr", "tab", "list"] and argv[3:4] == ["--workspace"]:
            ws = argv[4] if len(argv) > 4 else None
            tabs = state["tabs"] if ws in ws_ids else []
            return FakeProcess({"tabs": tabs})
        if argv[:3] == ["herdr", "tab", "close"] and len(argv) == 4:
            tab_id = argv[3]
            for i, t in enumerate(state["tabs"]):
                if t.get("tab_id") == tab_id:
                    del state["tabs"][i]
                    return FakeProcess({"tab": {"tab_id": tab_id}})
            return FakeProcess(returncode=1, stderr=f"no such tab: {tab_id}")
        if argv[:2] == ["herdr", "agent"] and argv[2:3] == ["list"]:
            return FakeProcess({"agents": []})
        return FakeProcess(returncode=1, stderr=f"unmodelled herdr argv: {argv!r}")

    return fake_run


def _install_fake(monkeypatch, state, recorder):
    """Patch the herdr CLI boundary through the module the smoke test itself
    imported (installed vs repo `tools` resolution must not matter)."""
    monkeypatch.setattr(smoke_tools.subprocess, "run", make_fake_herdr(state, recorder))
    # close_session gates on `herdr` being on PATH; keep that deterministic
    # and offline regardless of the host.
    monkeypatch.setattr(smoke_tools.shutil, "which", lambda name: "/fake/herdr")


def _assert_no_workspace_close(recorder):
    """Behavioural guard: no workspace-scoped call, nothing unmodelled."""
    assert not any(a[1:3] == ["workspace", "close"] for a in recorder), \
        f"workspace close issued: {recorder}"
    for a in recorder:
        assert tuple(a[:3]) in MODELLED_ARGV_HEADS, \
            f"unmodelled herdr argv recorded: {a!r}"


def test_close_agent_tab_closes_only_smoke_tab(monkeypatch):
    """Test A — real close_session behind a fake herdr CLI."""
    state = _initial_state()
    recorder = []
    _install_fake(monkeypatch, state, recorder)

    result = _close_agent_tab(AGENT, "sess-1")

    assert result.get("status") == "ok", result
    assert result.get("closed") is True, result
    assert result.get("tab_id") == "t-smoke", result

    # ONLY the smoke tab was removed; the sibling tab survives (issue #7:
    # the old workspace close killed every agent tab).
    tab_ids = [t.get("tab_id") for t in state["tabs"]]
    assert "t-smoke" not in tab_ids
    assert "t-other" in tab_ids

    # The shared bridge workspace is still listed — it was never closed.
    assert any(w.get("workspace_id") == WS_ID for w in state["workspaces"])
    _assert_no_workspace_close(recorder)
    # The close itself went through a tab-scoped command.
    assert any(a[:3] == ["herdr", "tab", "close"] and a[3] == "t-smoke"
               for a in recorder), recorder


def test_agent_tab_present_tracks_only_smoke_tab(monkeypatch):
    """Test B — leftover helper is tab-scoped, never workspace-scoped."""
    state = _initial_state()
    recorder = []
    _install_fake(monkeypatch, state, recorder)

    # Before the close: the smoke tab is present; a sibling is present too
    # and is matched only by its own label.
    assert _agent_tab_present(WS_ID, AGENT, timeout=1.0) is True
    assert _agent_tab_present(WS_ID, "other-agent", timeout=1.0) is True

    close_result = _close_agent_tab(AGENT)
    assert close_result.get("closed") is True, close_result

    # After the close: the smoke tab is gone (poll confirms absence);
    # the sibling tab is NOT mistaken for it.
    assert _agent_tab_present(WS_ID, AGENT, timeout=2.0) is False
    assert _agent_tab_present(WS_ID, "other-agent", timeout=1.0) is True
    _assert_no_workspace_close(recorder)


def test_close_agent_tab_payload_seam(monkeypatch):
    """Test C — the payload scopes close_session to exactly one agent."""
    calls = []

    def recorder(payload):
        calls.append(payload)
        return json.dumps({"status": "ok", "closed": True})

    monkeypatch.setattr(smoke_tools, "close_session", recorder)

    result = _close_agent_tab("hermes-smoke-1")
    assert result.get("status") == "ok", result
    assert calls == [{"agent_name": "hermes-smoke-1"}], calls

    result = _close_agent_tab("hermes-smoke-1", "sess-1")
    assert result.get("status") == "ok", result
    assert calls == [
        {"agent_name": "hermes-smoke-1"},
        {"agent_name": "hermes-smoke-1", "session_id": "sess-1"},
    ], calls
