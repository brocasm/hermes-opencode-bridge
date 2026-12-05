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
    and os.environ.get("HERDR_ENV") == "1"
    and shutil.which("herdr") is not None
)

pytestmark = pytest.mark.skipif(
    not _SMOKE_AVAILABLE,
    reason="HERMES_REAL_SMOKE=1 + HERDR_ENV=1 + herdr on PATH required for live smoke",
)


def test_smoke_e2e(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    agent_name = f"hermes-smoke-{int(time.time())}"
    launched = None
    try:
        out = json.loads(tools.launch_session({
            "agent_name": agent_name,
            "agent_args": ["--prompt", "Ask the user a single question via a pending form."],
            "readiness_timeout": 60000,
        }))
        assert out.get("status") == "ok", out
        launched = out
        session_id = out.get("session_id") or out.get("agent_id")

        listed = json.loads(tools.list_sessions())
        assert listed.get("status") == "ok", listed
        ids = [s.get("id") for s in listed.get("sessions", []) if isinstance(s, dict)]
        assert session_id in ids or any(s.get("agent") == agent_name for s in listed.get("sessions", []) if isinstance(s, dict)), listed

        deadline = time.time() + 60.0
        forms = []
        while time.time() < deadline:
            r = json.loads(tools.list_pending_forms({"session_id": session_id}))
            if r.get("status") == "ok" and r.get("forms"):
                forms = r["forms"]
                break
            time.sleep(2.0)
        assert forms, f"no pending form appeared within 60s (session {session_id})"

        form = forms[0]
        form_id = form.get("id")
        fields = form.get("fields") or []
        answers = {}
        for f in fields:
            fid = f.get("id") if isinstance(f, dict) else None
            if fid:
                answers[fid] = "smoke"
        if not answers:
            answers = {"answer": "smoke"}
        reply = json.loads(tools.answer_form({"session_id": session_id, "form_id": form_id, "answers": answers}))
        assert reply.get("status") == "ok", reply
    finally:
        if launched is not None:
            try:
                subprocess.run(["herdr", "agent", "terminate", agent_name], capture_output=True, timeout=30)
            except Exception:
                pass
