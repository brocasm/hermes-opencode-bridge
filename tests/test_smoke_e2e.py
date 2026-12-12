import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

PLUGIN_DIR = Path.home() / ".hermes" / "plugins" / "hermes-opencode-bridge"
sys.path.insert(0, str(PLUGIN_DIR))

import tools  # noqa: E402

_SMOKE_AVAILABLE = (
    os.environ.get("HERMES_REAL_SMOKE") == "1"
    and shutil.which("herdr") is not None
)

pytestmark = pytest.mark.skipif(
    not _SMOKE_AVAILABLE,
    reason="HERMES_REAL_SMOKE=1 + herdr on PATH required for live smoke "
           "(HERDR_ENV=1 optional fast-path; herdr server reachability probed at runtime)",
)

# Explicit, prescriptive prompt: the local model + project context can otherwise
# drift into "investigating" instead of asking (observed live 2026-12-05).
FORM_PROMPT = ("Use the question tool right now. Do not run shell commands, do not read files. "
               "Ask the user exactly one question: 'Smoke test: is the bridge operational?' "
               "This is a connectivity test — ask the question and nothing else.")


def _herdr_agent_get(agent_name: str) -> dict:
    r = subprocess.run(["herdr", "agent", "get", agent_name],
                       capture_output=True, text=True, timeout=30)
    env = json.loads(r.stdout)
    return (env.get("result") or {}).get("agent") or {}


def _wait_for_session(agent_name: str, timeout: float = 60.0):
    """Poll `herdr agent get` until result.agent.agent_session.value is non-null."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            sess = _herdr_agent_get(agent_name).get("agent_session") or {}
            if isinstance(sess, dict) and sess.get("value"):
                return sess["value"]
        except Exception:
            pass
        time.sleep(3.0)
    return None


def _wait_for_form(session_id: str, timeout: float = 60.0):
    """Poll list_pending_forms until a form appears or the deadline passes."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        r = json.loads(tools.list_pending_forms({"session_id": session_id}))
        if r.get("status") == "ok" and r.get("forms"):
            return r["forms"]
        time.sleep(2.0)
    return []


def _close_agent_tab(agent_name: str, session_id: str | None = None) -> dict:
    """Close ONLY the smoke agent's bridge tab (issue #7).

    Goes through the plugin primitive ``tools.close_session``, which runs
    ``herdr tab close <tab_id>`` for the single tab whose label equals the
    agent name. The OpenCode session itself is untouched. The shared
    ``hermes-bridge`` workspace is NEVER closed: every sibling agent lives
    in it — issue #7 was a workspace close that killed every agent tab and
    orphaned the smoke executor. There is no workspace-close fallback.
    """
    payload = {"agent_name": agent_name}
    if session_id:
        payload["session_id"] = session_id
    return json.loads(tools.close_session(payload))


def _agent_tab_present(workspace_id: str, agent_name: str,
                       timeout: float = 10.0) -> bool:
    """True while a tab labelled ``agent_name`` exists in ``workspace_id``.

    Tab-scoped leftover probe: polls ``herdr tab list --workspace <id>``
    at ~1s cadence until the deadline. Fails loud — unparseable output,
    non-zero rc or an exception returns True (assume leftover), the same
    direction the old workspace probe took. Never calls ``herdr workspace
    list`` / ``herdr workspace close``.
    """
    deadline = time.time() + timeout
    while True:
        try:
            r = subprocess.run(["herdr", "tab", "list", "--workspace", workspace_id],
                               capture_output=True, text=True, timeout=30)
            if r.returncode != 0:
                return True  # cannot verify → assume leftover
            tabs = (json.loads(r.stdout).get("result") or {}).get("tabs") or []
            if any(isinstance(t, dict) and t.get("label") == agent_name for t in tabs):
                return True
        except Exception:
            return True  # cannot verify → assume leftover
        if time.time() >= deadline:
            return False
        time.sleep(1.0)


def test_smoke_e2e(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    agent_name = f"hermes-smoke-{int(time.time())}"
    out: dict = {}
    tab_closed = False
    try:
        # Clean cwd (tmp_path) keeps the agent away from whatever project the
        # herdr server cwd happens to hold; bare TUI start + initial_prompt
        # delivered via `herdr agent prompt` (passing --prompt through agent
        # start args breaks herdr's readiness gate — confirmed live).
        out = json.loads(tools.launch_session({
            "agent_name": agent_name,
            "initial_prompt": FORM_PROMPT,
            "cwd": str(tmp_path),
            "readiness_timeout": 60000,
        }))
        assert out.get("status") == "ok", out
        workspace_id = out.get("workspace_id")
        assert workspace_id, out
        session_id = out.get("session_id") or _wait_for_session(agent_name, 60.0)
        assert session_id, f"no OpenCode session id resolved for {agent_name}: {out}"

        # TEST-01: the launched session is visible via the OpenCode API
        listed = json.loads(tools.list_sessions())
        assert listed.get("status") == "ok", listed
        ids = [s.get("id") for s in listed.get("sessions", []) if isinstance(s, dict)]
        assert session_id in ids or any(
            isinstance(s, dict) and s.get("agent") == agent_name
            for s in listed.get("sessions", [])
        ), listed

        # TEST-02: the initial prompt drives the agent to call opencode's
        # `question` tool (the mechanism that creates pending forms). The
        # local model is slow — firstToken measured at ~84s with heavy
        # reasoning, so the form can appear well beyond 60s. Single 150s
        # window; no nudge retry (a second prompt would just queue behind
        # the blocked question tool).
        forms = _wait_for_form(session_id, 150.0)
        assert forms, f"no pending form appeared within 150s (session {session_id})"

        form = forms[0]
        form_id = form.get("id")
        answers = {}
        for f in form.get("fields") or []:
            if not isinstance(f, dict):
                continue
            key = f.get("key") or f.get("id")
            if not key:
                continue
            options = f.get("options") or []
            answers[key] = (options[0].get("value") if options and isinstance(options[0], dict)
                            else "smoke")
        if not answers:
            answers = {"answer": "smoke"}
        reply = json.loads(tools.answer_form({"session_id": session_id, "form_id": form_id,
                                              "answers": answers}))
        assert reply.get("status") == "ok", reply

        # cleanup + no-leftover verification — TAB-scoped, never workspace-scoped.
        # Close only the smoke agent's own tab via close_session; the shared
        # bridge workspace (workspace_id) must stay open for sibling agents (#7).
        close_result = _close_agent_tab(agent_name, session_id)
        assert close_result.get("status") == "ok", close_result
        assert close_result.get("closed") is True, close_result
        assert not _agent_tab_present(workspace_id, agent_name), (
            f"agent tab '{agent_name}' still present in bridge workspace {workspace_id} "
            f"after close_session"
        )
        tab_closed = True
    finally:
        # safety net: retry the TAB close on failure, never raise, and never
        # escalate to a workspace-scoped call. The shared bridge workspace
        # (workspace_id) is intentionally left open — sibling agents live in it.
        if not tab_closed:
            try:
                _close_agent_tab(agent_name,
                                 out.get("session_id") if isinstance(out, dict) else None)
            except Exception:
                pass
