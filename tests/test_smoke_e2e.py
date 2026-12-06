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


def _close_workspace(workspace_id: str) -> bool:
    """`herdr agent terminate` does not exist — close the workspace instead."""
    r = subprocess.run(["herdr", "workspace", "close", workspace_id],
                       capture_output=True, text=True, timeout=30)
    return r.returncode == 0


def _workspace_remaining(workspace_id: str) -> bool:
    r = subprocess.run(["herdr", "workspace", "list"], capture_output=True, text=True, timeout=30)
    try:
        env = json.loads(r.stdout)
        workspaces = (env.get("result") or {}).get("workspaces") or []
    except Exception:
        return True  # cannot verify → assume leftover
    return any(isinstance(w, dict) and w.get("workspace_id") == workspace_id for w in workspaces)


def test_smoke_e2e(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    agent_name = f"hermes-smoke-{int(time.time())}"
    out: dict = {}
    workspace_closed = False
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

        # cleanup + no-leftover verification
        workspace_closed = _close_workspace(workspace_id)
        assert workspace_closed, f"workspace close failed for {workspace_id}"
        assert not _workspace_remaining(workspace_id), f"workspace {workspace_id} left over after close"
    finally:
        # safety net: never leave a leftover workspace, even on failure
        if not workspace_closed:
            workspace_id = out.get("workspace_id") if isinstance(out, dict) else None
            if workspace_id:
                try:
                    _close_workspace(workspace_id)
                except Exception:
                    pass
