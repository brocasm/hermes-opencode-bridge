"""GATE-01 (plan 10-06) offline tests for the watcher permission gate.

Self-contained fakes (modelled on tests/test_answer_form.py:9-35) patched at
``watcher._client.build_client`` — no live server needed, no shared fixture
import from test_watcher.py. The ``permission_policy`` fixture pins a known-safe
class (``read`` of ``/root/project/README.md``) and restores the fail-closed
empty defaults afterwards. Live drift guards opt in via HERMES_OPENCODE_LIVE=1.
"""
import json
import os
import sys
from pathlib import Path

# Plugin source lives in the repo (plugin/) and is the source of truth; import
# repo-first so tests always exercise the committed code (mirrors conftest.py).
REPO_PLUGIN_DIR = Path(__file__).resolve().parents[1] / "plugin"
INSTALLED_PLUGIN_DIR = Path.home() / ".hermes" / "plugins" / "hermes-opencode-bridge"
PLUGIN_DIR = REPO_PLUGIN_DIR if REPO_PLUGIN_DIR.is_dir() else INSTALLED_PLUGIN_DIR
if str(PLUGIN_DIR) not in sys.path:
    sys.path.insert(0, str(PLUGIN_DIR))

import httpx  # noqa: E402
import pytest  # noqa: E402

import watcher  # noqa: E402


# --- self-contained fake client --------------------------------------------
class _PGResp:
    def __init__(self, payload=None, lines=None, status=200):
        self._payload = payload
        self._lines = lines or []
        self.status_code = status

    def raise_for_status(self):
        if self.status_code >= 400:
            raise httpx.HTTPStatusError(
                "err", request=httpx.Request("GET", "/"),
                response=httpx.Response(self.status_code))

    def json(self):
        return self._payload

    def iter_lines(self):
        yield from self._lines

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class _PGFakeClient:
    """Lean stand-in for the httpx client the watcher uses.

    Routes: ``GET /session/<sid>/permission/<rid>`` (single request state),
    ``GET /session/<sid>/permission`` (per-session list), ``GET
    /session/<sid>/form`` (form list), ``GET /session/<sid>`` (session
    payload), ``GET /session`` (tree scan), and ``POST .../reply`` (captured).
    ``stream`` replays canned SSE frames. Every default preserves a quiet run:
    no pending permission, no form, a session that is NOT done.
    """

    def __init__(self, session=None, frames=None, forms=None,
                 permission_single=None, permission_single_status=200,
                 permission_single_exc=None, permission_post_status=204,
                 sessions=None):
        self.session = session if session is not None else {
            "id": "ses_a", "time": {"created": 1}}
        self.frames = frames if frames is not None else []
        self.forms = forms if forms is not None else []
        self.sessions = sessions if sessions is not None else []
        self.permission_single = permission_single
        self.permission_single_status = permission_single_status
        self.permission_single_exc = permission_single_exc
        self.permission_post_status = permission_post_status
        # Write captures (AF-7 / T-10-18 proof): every POST, and permission
        # reply POSTs only.
        self.posts = []
        self.permission_posts = []
        self.get_paths = []

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def get(self, path, **kw):
        self.get_paths.append(path)
        parts = [p for p in path.split("/") if p]
        # Single permission request state: /session/<sid>/permission/<rid>.
        # A configured exc propagates (unreadable -> the waiter's "unknown");
        # a >=400 status makes raise_for_status raise in the caller.
        if len(parts) == 4 and parts[0] == "session" and parts[2] == "permission":
            if self.permission_single_exc is not None:
                raise self.permission_single_exc
            body = (self.permission_single
                    if isinstance(self.permission_single, dict) else {})
            return _PGResp(payload=body, status=self.permission_single_status)
        # Per-session permission list: /session/<sid>/permission.
        if path.endswith("/permission"):
            return _PGResp(payload={"data": []})
        if path.endswith("/form"):
            return _PGResp(payload={"data": self.forms})
        # Tree scan: exact /session.
        if path == "/session":
            return _PGResp(payload={"data": self.sessions})
        # Session payload: /session/<sid>.
        if self.session is None:
            return _PGResp(payload={"data": None})
        return _PGResp(payload={"data": self.session})

    def post(self, path, json=None, **kw):
        self.posts.append({"path": path, "json": json})
        if "/permission/" in path and path.endswith("/reply"):
            self.permission_posts.append({"path": path, "json": json})
        return _PGResp(payload={}, status=self.permission_post_status)

    def stream(self, method, path, params=None, timeout=None, **kw):
        lines = ["data: " + json.dumps(f) for f in self.frames]
        return _PGResp(lines=lines)


def _pg_mock(monkeypatch, **kw):
    fake = _PGFakeClient(**kw)
    monkeypatch.setattr(watcher._client, "build_client", lambda **k: fake)
    return fake


# --- frame helpers (live-verified v2.4.5 envelopes) -------------------------
def _pg_done_frame(session_id, etype="session.execution.succeeded",
                   created=1796666807200):
    return {"id": "evt_d", "created": created, "type": etype,
            "data": {"sessionID": session_id}}


def _pg_permission_frame(session_id, request_id="per_1", action="read",
                         resources=None, created=1796666807050, extra=None):
    data = {"id": request_id, "sessionID": session_id, "action": action,
            "resources": resources if resources is not None
            else ["/root/project/README.md"]}
    if extra:
        data.update(extra)
    return {"id": "evt_p", "created": created, "type": "permission.asked",
            "data": data}


# --- fixtures ---------------------------------------------------------------
@pytest.fixture
def permission_policy(monkeypatch):
    """Pin a known-safe class for the duration of one test, then restore.

    At RED ``SAFE_CLASS_PINNED``/``SAFE_ACTIONS`` do not exist yet, so
    monkeypatch.setattr raises AttributeError and every test that uses this
    fixture errors — the intended "implementation missing" signal.
    """
    monkeypatch.setattr(watcher, "SAFE_CLASS_PINNED", True)
    monkeypatch.setattr(watcher, "SAFE_ACTIONS", {"read": ("/root/project/README.md",)})
    return {"pinned": True, "actions": {"read": ("/root/project/README.md",)}}


CONTRACT = ["status", "matched", "session_id", "rearm", "fired_event",
            "outcome", "form_confirmed", "until", "detail", "next_action"]


def _one_line(capsys):
    out = capsys.readouterr().out
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1, f"expected exactly one stdout line, got {lines!r}"
    assert "\n" not in lines[0]
    assert len(lines[0]) <= 1000, f"payload line too long: {len(lines[0])}"
    return json.loads(lines[0])


# --- Task 1 tracer + check-before-answer tests ------------------------------
def test_tracer_safe_permission_auto_answer_once_then_done_wake(
        monkeypatch, capsys, watches_dir, permission_policy):
    """Tracer safe half: a pinned-safe permission.asked on the watched session
    is checked (GET pending), answered with exactly one POST {"decision":
    "once"}, does NOT wake, and the run's terminal done wake carries the
    additive gate tail (gate/auto_answered/permission_id) after index 9."""
    fake = _pg_mock(monkeypatch,
                    frames=[_pg_permission_frame("ses_a", request_id="per_1"),
                            _pg_done_frame("ses_a")],
                    permission_single={"id": "per_1", "sessionID": "ses_a",
                                       "action": "read",
                                       "resources": ["/root/project/README.md"]},
                    permission_single_status=200)
    code = watcher.main(["--session-id", "ses_a", "--until", "done,blocked",
                         "--timeout-ms", "2000"])
    assert code == 0
    # Exactly one reply POST, exact path and body.
    assert len(fake.permission_posts) == 1, \
        f"expected one permission reply, got {fake.permission_posts!r}"
    assert fake.permission_posts[0]["path"] == "/session/ses_a/permission/per_1/reply"
    assert fake.permission_posts[0]["json"] == {"decision": "once"}
    payload = _one_line(capsys)
    assert payload["status"] == "done"
    assert payload["gate"] == "permission"
    assert payload["auto_answered"] == "once"
    assert payload["permission_id"] == "per_1"
    # Ten contractual keys unchanged at indices 0-9; gate tail after them.
    keys = list(payload.keys())
    assert keys[:10] == CONTRACT, f"key order drift: {keys[:10]} != {CONTRACT}"
    assert keys.index("gate") > 9


def test_tracer_destructive_permission_escalates_without_post(
        monkeypatch, capsys, watches_dir, permission_policy):
    """A destructive request under a pinned allowlist that does not contain it
    escalates: ZERO POSTs, one blocked wake with the permission gate guidance
    and auto_answered False."""
    fake = _pg_mock(monkeypatch,
                    frames=[_pg_permission_frame("ses_a", request_id="per_2",
                                                 action="shell",
                                                 resources=["rm -rf /tmp/x"])],
                    permission_single={"id": "per_2", "sessionID": "ses_a",
                                       "action": "shell",
                                       "resources": ["rm -rf /tmp/x"]},
                    permission_single_status=200)
    code = watcher.main(["--session-id", "ses_a", "--until", "done,blocked",
                         "--timeout-ms", "2000"])
    assert code == 0
    assert fake.permission_posts == [], "destructive gate must never POST"
    assert fake.posts == []
    payload = _one_line(capsys)
    assert payload["status"] == "blocked"
    assert payload["matched"] == "blocked"
    assert payload["gate"] == "permission"
    assert payload["auto_answered"] is False
    assert payload["permission_id"] == "per_2"
    assert payload["next_action"] == watcher._NEXT_ACTION_PERMISSION_ESCALATION


def test_check_before_answer_404_skips_without_post(
        monkeypatch, capsys, watches_dir, permission_policy):
    """E-21 check-before-answer: a 404 on GET .../permission/<rid> marks the
    gate resolved — NO POST, no wake for that gate; the run continues to the
    done frame, which records the observed-but-resolved id (auto_answered
    False)."""
    fake = _pg_mock(monkeypatch,
                    frames=[_pg_permission_frame("ses_a", request_id="per_3"),
                            _pg_done_frame("ses_a")],
                    permission_single_status=404)
    code = watcher.main(["--session-id", "ses_a", "--until", "done,blocked",
                         "--timeout-ms", "2000"])
    assert code == 0
    assert fake.permission_posts == [], "a resolved gate must never POST"
    payload = _one_line(capsys)
    assert payload["status"] == "done"
    assert payload["gate"] == "permission"
    assert payload["auto_answered"] is False
    assert payload["permission_id"] == "per_3"


def test_check_before_answer_unknown_state_never_blind_posts(
        monkeypatch, capsys, watches_dir, permission_policy):
    """A GET that raises on every attempt (unreadable state) escalates
    fail-closed: ZERO POSTs, blocked wake, and a plugin-authored detail that
    never interpolates the server exception text."""
    marker = "ZZZ_SERVER_EXCEPTION_TEXT_ZZZ"
    fake = _pg_mock(monkeypatch,
                    frames=[_pg_permission_frame("ses_a", request_id="per_4")],
                    permission_single_exc=httpx.ReadTimeout(marker))
    code = watcher.main(["--session-id", "ses_a", "--until", "done,blocked",
                         "--timeout-ms", "2000"])
    assert code == 0
    assert fake.permission_posts == [], "unreadable state must never blind POST"
    payload = _one_line(capsys)
    assert payload["status"] == "blocked"
    assert payload["gate"] == "permission"
    assert payload["auto_answered"] is False
    assert payload["permission_id"] == "per_4"
    assert payload["next_action"] == watcher._NEXT_ACTION_PERMISSION_ESCALATION
    # No server text leaked into the contractual detail (T-9-02).
    assert marker not in payload["detail"]


def test_tracer_malformed_permission_frame_escalates_without_post(
        monkeypatch, capsys, watches_dir):
    """A permission.asked frame whose data carries no string id is malformed:
    it is escalated (never auto-answered, never dropped), with zero POSTs."""
    fake = _pg_mock(monkeypatch,
                    frames=[{"id": "evt_bad", "created": 1796666807050,
                             "type": "permission.asked",
                             "data": {"sessionID": "ses_a"}}])
    code = watcher.main(["--session-id", "ses_a", "--until", "done,blocked",
                         "--timeout-ms", "2000"])
    assert code == 0
    assert fake.permission_posts == [], "malformed frame must never POST"
    payload = _one_line(capsys)
    assert payload["status"] == "blocked"
    assert payload["gate"] == "permission"
    assert payload["auto_answered"] is False
    assert payload["next_action"] == watcher._NEXT_ACTION_PERMISSION_ESCALATION
