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
import tools  # noqa: E402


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
                 sessions=None, permissions_by_session=None,
                 forms_by_session=None, permissions_global=None,
                 permission_list_exc=None, permission_global_exc=None,
                 permission_session_exc=None,
                 permission_list_drain_after_first=None,
                 permission_single_status_by_id=None,
                 permission_list_read_cap=None,
                 forms_after_reads=None):
        self.session = session if session is not None else {
            "id": "ses_a", "time": {"created": 1}}
        self.frames = frames if frames is not None else []
        self.forms = forms if forms is not None else []
        self.sessions = sessions if sessions is not None else []
        # GATE-01 (10-06) arm-time support: per-session pending permission lists
        # (session_id -> [request dicts]). A reply POST removes the answered
        # request, mirroring the live service so a re-sweep sees it gone.
        self.permissions_by_session = permissions_by_session or {}
        # Global pending-permission list (list-permissions CLI: /permission/request).
        self.permissions_global = permissions_global or []
        # Per-session form lists for the arm-time form-wins edge (falls back to
        # the global ``forms`` so pre-10-06 tests are unaffected).
        self.forms_by_session = forms_by_session or {}
        self.permission_single = permission_single
        self.permission_single_status = permission_single_status
        self.permission_single_exc = permission_single_exc
        self.permission_post_status = permission_post_status
        # WAKE-07 gap closure (10-09): when set, BOTH pending-list routes raise on
        # every GET — the corroboration fail-closed ("unreadable") seam. None keeps
        # the readable-list default so the current suite is unchanged.
        self.permission_list_exc = permission_list_exc
        # WAKE-07 (10-09 Task 2): raise ONLY on the global /permission/request
        # route (the per-session list stays readable) — the global-unreadable seam.
        self.permission_global_exc = permission_global_exc
        # WAKE-07 (10-09 Task 2): raise ONLY on the per-session list route (the
        # global list stays readable) — the per-session-unreadable seam, the
        # symmetric counterpart of permission_global_exc for the fail-closed proof.
        self.permission_session_exc = permission_session_exc
        # WAKE-07 (10-09 Task 2): session ids whose per-session list returns its
        # items on the FIRST read then [] on later reads — an arm-time sweep sees
        # the hit but the wake-time corroboration sees it gone (drain seam).
        self.permission_list_drain_after_first = set(permission_list_drain_after_first or ())
        self._perm_list_reads = {}  # sid -> read count, for the drain seam
        # WAKE-07 (10-09 Task 2): per-request-id status override for the single
        # permission GET (e.g. 404 for resolved ids, 200 for pending ones), so the
        # answer-cap test can mix resolved and pending gates in one run.
        self.permission_single_status_by_id = dict(permission_single_status_by_id or {})
        # Issue #8 (settle window): per-session permission list returns its
        # items only on the first N reads; later reads see [] — the
        # "gate resolved between the initial corroboration and the settle
        # re-check" seam. None keeps every read serving the list.
        self.permission_list_read_cap = permission_list_read_cap
        # Issue #8 (settle window): the form endpoint serves [] on the first N
        # reads, then its items — so the arm-time _check_api form read sees a
        # confirmed-empty list (no arm-time wake) and only the settle re-check's
        # read sees the pending form. None keeps every read serving the list.
        self.forms_after_reads = forms_after_reads
        self._form_reads = 0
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
            rid = parts[3]
            body = self.permission_single
            if not isinstance(body, dict):
                # Fall back to the matching request in the per-session list so an
                # arm-time handoff's check-before-answer sees the real body.
                for item in self.permissions_by_session.get(parts[1], []):
                    if isinstance(item, dict) and item.get("id") == rid:
                        body = item
                        break
            body = body if isinstance(body, dict) else {}
            status = self.permission_single_status
            if rid in self.permission_single_status_by_id:
                status = self.permission_single_status_by_id[rid]
            return _PGResp(payload=body, status=status)
        # Global pending-permission list: /permission/request (list-permissions
        # CLI with no --session-id).
        if path == "/permission/request":
            if self.permission_list_exc is not None:
                raise self.permission_list_exc
            if self.permission_global_exc is not None:
                raise self.permission_global_exc
            return _PGResp(payload={"data": self.permissions_global})
        # Per-session permission list: /session/<sid>/permission. GATE-01 (10-06)
        # arm-time tests seed pending permissions here; a reply POST removes them.
        # WAKE-07 gap closure (10-09): permission_list_exc makes this route (and
        # the global one above) raise — the corroboration fail-closed seam.
        # permission_list_drain_after_first: items on the first read, [] after.
        if path.endswith("/permission"):
            if self.permission_list_exc is not None:
                raise self.permission_list_exc
            if self.permission_session_exc is not None:
                raise self.permission_session_exc
            sid = parts[1] if len(parts) >= 2 else ""
            self._perm_list_reads[sid] = self._perm_list_reads.get(sid, 0) + 1
            # Drain seam: keep the arm-time handoff's two initial fetches (the
            # sweep hit + `_first_pending_permission_request`) returning items,
            # then drain the WAKE-time corroboration read (and the re-sweep) to
            # [] — so the sweep sees the hit but the corroboration sees it gone.
            if self.permission_list_read_cap is not None \
                    and self._perm_list_reads[sid] > self.permission_list_read_cap:
                return _PGResp(payload={"data": []})
            if sid in self.permission_list_drain_after_first \
                    and self._perm_list_reads[sid] > 2:
                return _PGResp(payload={"data": []})
            return _PGResp(payload={"data": self.permissions_by_session.get(sid, [])})
        if path.endswith("/form"):
            sid = parts[1] if len(parts) >= 2 else ""
            self._form_reads += 1
            if self.forms_after_reads is not None \
                    and self._form_reads <= self.forms_after_reads:
                return _PGResp(payload={"data": []})
            return _PGResp(payload={
                "data": self.forms_by_session.get(sid, self.forms)})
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
            # GATE-01 (10-06): a reply REMOVES the request from the pending list
            # (live behaviour), so an arm-time handoff's re-sweep sees the
            # answered gate gone instead of fabricating it again.
            parts = [p for p in path.split("/") if p]  # session/<sid>/permission/<rid>/reply
            if len(parts) == 5 and parts[0] == "session" and parts[4] == "reply":
                member, rid = parts[1], parts[3]
                lst = self.permissions_by_session.get(member)
                if isinstance(lst, list):
                    self.permissions_by_session[member] = [
                        it for it in lst
                        if not (isinstance(it, dict) and it.get("id") == rid)]
        return _PGResp(payload={}, status=self.permission_post_status)

    def stream(self, method, path, params=None, timeout=None, **kw):
        lines = ["data: " + json.dumps(f) for f in self.frames]
        return _PGResp(lines=lines)


def _pg_mock(monkeypatch, **kw):
    fake = _PGFakeClient(**kw)
    monkeypatch.setattr(watcher._client, "build_client", lambda **k: fake)
    return fake


def _cli_mock(monkeypatch, **kw):
    """Patch ``tools._client.build_client`` for the answer-permission /
    list-permissions CLI tests (same self-contained fake, different seam)."""
    fake = _PGFakeClient(**kw)
    monkeypatch.setattr(tools._client, "build_client", lambda **k: fake)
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
    and auto_answered False. WAKE-07 (10-09): the request is seeded present on
    the per-session list so wake-time corroboration confirms it and escalates."""
    destructive = {"id": "per_2", "sessionID": "ses_a", "action": "shell",
                   "resources": ["rm -rf /tmp/x"]}
    fake = _pg_mock(monkeypatch,
                    frames=[_pg_permission_frame("ses_a", request_id="per_2",
                                                 action="shell",
                                                 resources=["rm -rf /tmp/x"])],
                    permission_single={"id": "per_2", "sessionID": "ses_a",
                                       "action": "shell",
                                       "resources": ["rm -rf /tmp/x"]},
                    permission_single_status=200,
                    permissions_by_session={"ses_a": [destructive]})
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
    pending = {"id": "per_4", "sessionID": "ses_a", "action": "read",
               "resources": ["/root/project/README.md"]}
    fake = _pg_mock(monkeypatch,
                    frames=[_pg_permission_frame("ses_a", request_id="per_4")],
                    permission_single_exc=httpx.ReadTimeout(marker),
                    permissions_by_session={"ses_a": [pending]})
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


def test_cr01_sticky_permission_id_never_corroborates_later_malformed_frame(
        monkeypatch, capsys, watches_dir, permission_policy):
    """CR-01 regression (phase-10 review): a handled gate's sticky
    ``perm_state["permission_id"]`` must NEVER corroborate a LATER malformed
    ``permission.asked`` frame. The safe gate below is auto-answered (sticky
    ``per_1``); the malformed frame that follows carries no id of its own, so
    wake-time corroboration has nothing to verify — it must NOT fall back to
    the stale rid (a confirmed-empty read of the ANSWERED gate's lists would
    suppress the malformed frame and advance the cursor). The frame escalates
    fail-closed: exit 0, one blocked wake, zero POSTs from the malformed frame.
    """
    safe = {"id": "per_1", "sessionID": "ses_a", "action": "read",
            "resources": ["/root/project/README.md"]}
    malformed = {"id": "evt_bad", "created": 1796666807050,
                 "type": "permission.asked", "data": {"sessionID": "ses_a"}}
    fake = _pg_mock(monkeypatch,
                    frames=[_pg_permission_frame("ses_a", request_id="per_1"),
                            malformed],
                    permission_single=safe, permission_single_status=200)
    code = watcher.main(["--session-id", "ses_a", "--until", "done,blocked",
                         "--timeout-ms", "300"])
    assert code == 0, (
        "a malformed frame after a handled gate must escalate (exit 0), "
        "never be corroborated against the stale sticky id (exit 2)")
    assert fake.permission_posts == [] or len(fake.permission_posts) == 1
    payload = _one_line(capsys)
    assert payload["status"] == "blocked"
    assert payload["gate"] == "permission"
    assert payload["auto_answered"] is False
    assert payload["next_action"] == watcher._NEXT_ACTION_PERMISSION_ESCALATION


def test_wr01_malformed_frame_wake_omits_stale_permission_id(
        monkeypatch, capsys, watches_dir, permission_policy):
    """WR-01 regression (phase-10 review): the escalation wake for a malformed
    frame must not publish the PREVIOUS gate's sticky permission_id. The safe
    gate below is auto-answered (sticky ``per_1``); the malformed frame that
    follows carries no id of its own, so its fail-closed wake omits the
    permission_id key entirely — the PO is never told the unparseable frame is
    gate ``per_1``."""
    safe = {"id": "per_1", "sessionID": "ses_a", "action": "read",
            "resources": ["/root/project/README.md"]}
    malformed = {"id": "evt_bad", "created": 1796666807050,
                 "type": "permission.asked", "data": {"sessionID": "ses_a"}}
    fake = _pg_mock(monkeypatch,
                    frames=[_pg_permission_frame("ses_a", request_id="per_1"),
                            malformed],
                    permission_single=safe, permission_single_status=200)
    code = watcher.main(["--session-id", "ses_a", "--until", "done,blocked",
                         "--timeout-ms", "300"])
    assert code == 0
    payload = _one_line(capsys)
    assert payload["status"] == "blocked"
    assert payload["gate"] == "permission"
    assert payload["auto_answered"] is False
    assert "permission_id" not in payload, (
        "a malformed frame's wake must not publish the stale sticky id")


# --- WAKE-07 gap closure (10-09 / CR-02 / E-29): wake-time pending-list
# corroboration. A permission.asked whose request the server already cleared must
# NOT wake; a corroborated-present or unreadable-list gate escalates as today.

def test_tracer_stale_permission_only_no_wake_cursor_advances(
        monkeypatch, capsys, watches_dir, permission_policy):
    """Tracer no-wake: a destructive permission.asked whose per-session pending
    list is CONFIRMED empty produces NO blocked wake — the stale frame is
    consumed, the cursor advances past it, and the run keeps listening until the
    budget expires (exit 2, status timeout), never a blocked escalation."""
    frame = _pg_permission_frame("ses_a", request_id="per_1",
                                 action="shell", resources=["rm -rf /x"])
    fake = _pg_mock(monkeypatch, frames=[frame])
    code = watcher.main(["--session-id", "ses_a", "--until", "done,blocked",
                         "--timeout-ms", "300"])
    assert code == 2, "a corroborated-empty gate must not wake blocked"
    payload = _one_line(capsys)
    assert payload["status"] == "timeout", "suppression keeps listening -> timeout"
    assert "gate" not in payload, "a suppressed gate leaves no gate tail"
    assert fake.permission_posts == [], "no corroboration read may POST"
    cursor = watcher.read_cursor("watch-ses_a")
    assert cursor["last_created"] >= frame["created"], \
        "the stale frame must advance the cursor so it cannot re-fire"


def test_tracer_stale_permission_then_done_keeps_listening(
        monkeypatch, capsys, watches_dir, permission_policy):
    """Tracer keep-listening: the same stale frame followed by a done frame
    produces exactly ONE stdout line — the done wake. The suppressed stale gate
    leaves no gate tail and no blocked line in between."""
    frame = _pg_permission_frame("ses_a", request_id="per_1",
                                 action="shell", resources=["rm -rf /x"])
    fake = _pg_mock(monkeypatch, frames=[frame, _pg_done_frame("ses_a")])
    code = watcher.main(["--session-id", "ses_a", "--until", "done,blocked",
                         "--timeout-ms", "2000"])
    assert code == 0
    payload = _one_line(capsys)
    assert payload["status"] == "done"
    assert payload["fired_event"] == "session.execution.succeeded"
    assert "gate" not in payload, "the suppressed stale gate must leave no tail"
    assert "permission_id" not in payload
    assert fake.permission_posts == []


def test_corroboration_present_on_list_still_escalates(
        monkeypatch, capsys, watches_dir, permission_policy):
    """WAKE-07 / T-10-48: a destructive request still PRESENT on the per-session
    pending list escalates exactly as today — one blocked wake with the gate tail
    and escalation guidance, zero reply POSTs."""
    destructive = {"id": "per_1", "sessionID": "ses_a", "action": "shell",
                   "resources": ["rm -rf /x"]}
    fake = _pg_mock(monkeypatch,
                    frames=[_pg_permission_frame("ses_a", request_id="per_1",
                                                 action="shell",
                                                 resources=["rm -rf /x"])],
                    permission_single=destructive, permission_single_status=200,
                    permissions_by_session={"ses_a": [destructive]})
    code = watcher.main(["--session-id", "ses_a", "--until", "done,blocked",
                         "--timeout-ms", "2000"])
    assert code == 0
    assert fake.permission_posts == [], "a present gate must never be blind-POSTed"
    assert fake.posts == []
    payload = _one_line(capsys)
    assert payload["status"] == "blocked"
    assert payload["gate"] == "permission"
    assert payload["auto_answered"] is False
    assert payload["permission_id"] == "per_1"
    assert payload["next_action"] == watcher._NEXT_ACTION_PERMISSION_ESCALATION


def test_corroboration_unreadable_list_escalates(
        monkeypatch, capsys, watches_dir, permission_policy):
    """WAKE-07 fail-closed / T-10-48: the per-session pending-list GET raising on
    every attempt escalates rather than suppressing — one blocked wake, zero
    POSTs, plugin-authored detail with no server exception text."""
    marker = "ZZZ_LIST_EXCEPTION_ZZZ"
    fake = _pg_mock(monkeypatch,
                    frames=[_pg_permission_frame("ses_a", request_id="per_1",
                                                 action="shell",
                                                 resources=["rm -rf /x"])],
                    permission_list_exc=httpx.ReadTimeout(marker))
    code = watcher.main(["--session-id", "ses_a", "--until", "done,blocked",
                         "--timeout-ms", "2000"])
    assert code == 0
    assert fake.permission_posts == [], "an unreadable list must never blind POST"
    assert fake.posts == []
    payload = _one_line(capsys)
    assert payload["status"] == "blocked"
    assert payload["gate"] == "permission"
    assert payload["auto_answered"] is False
    assert payload["next_action"] == watcher._NEXT_ACTION_PERMISSION_ESCALATION
    assert marker not in payload["detail"], "no server text may leak into detail"


# --- WAKE-07 (10-09 Task 2): BOTH pending-list routes, fail-closed on
# unreadable, arm-time corroboration, and the answer-cap that counts real answers.

def test_corroborate_helper_routes(monkeypatch):
    """Direct helper contract (T-10-48/T-10-49): "empty" ONLY when BOTH routes
    are readable and neither carries the id; "present" when EITHER carries it;
    "unconfirmed" when ANY route is unreadable (fail-closed). An invalid id
    issues no request and fails closed."""
    req = {"id": "per_1", "sessionID": "ses_a", "action": "read",
           "resources": ["/root/project/README.md"]}
    # (1) both readable, neither carries the id -> empty
    fake = _pg_mock(monkeypatch, permissions_by_session={"ses_a": []},
                    permissions_global=[])
    assert watcher._corroborate_permission_pending(fake, "ses_a", "per_1") == "empty"
    # (2) per-session present + global empty -> present
    fake = _pg_mock(monkeypatch, permissions_by_session={"ses_a": [req]},
                    permissions_global=[])
    assert watcher._corroborate_permission_pending(fake, "ses_a", "per_1") == "present"
    # (3) per-session empty + global present -> present
    fake = _pg_mock(monkeypatch, permissions_by_session={"ses_a": []},
                    permissions_global=[req])
    assert watcher._corroborate_permission_pending(fake, "ses_a", "per_1") == "present"
    # (4) per-session unreadable + global readable-empty -> unconfirmed
    fake = _pg_mock(monkeypatch, permissions_by_session={"ses_a": []},
                    permissions_global=[],
                    permission_session_exc=httpx.ReadTimeout("x"))
    assert watcher._corroborate_permission_pending(fake, "ses_a", "per_1") == "unconfirmed"
    # (5) per-session readable-empty + global unreadable -> unconfirmed
    fake = _pg_mock(monkeypatch, permissions_by_session={"ses_a": []},
                    permissions_global=[],
                    permission_global_exc=httpx.ReadTimeout("x"))
    assert watcher._corroborate_permission_pending(fake, "ses_a", "per_1") == "unconfirmed"
    # (6) both unreadable -> unconfirmed
    fake = _pg_mock(monkeypatch, permissions_by_session={"ses_a": []},
                    permissions_global=[],
                    permission_list_exc=httpx.ReadTimeout("x"))
    assert watcher._corroborate_permission_pending(fake, "ses_a", "per_1") == "unconfirmed"
    # invalid id: no request issued, fail closed
    fake = _pg_mock(monkeypatch)
    assert watcher._corroborate_permission_pending(fake, "ses_a", "../bad") == "unconfirmed"
    assert fake.get_paths == [], "an invalid id must issue no request"


class _WR02MalformedListClient:
    """Stub whose pending-list routes answer 2xx with a dict body that has
    NO "data" key (WR-02 seam): a malformed envelope that must read as
    unreadable, never as a confirmed-empty list."""

    def __init__(self):
        self.get_paths = []

    def get(self, path, **kw):
        self.get_paths.append(path)
        return _PGResp(payload={"message": "unexpected envelope"})


def test_wr02_dict_body_without_data_is_unconfirmed_never_empty(monkeypatch):
    """WR-02 regression (phase-10 review / T-10-49): ``payload.get("data", [])``
    defaulted a missing "data" key to ``[]``, so a 2xx dict body WITHOUT the
    key read as a confirmed-empty list ("empty") and could suppress a wake.
    The malformed shape must fail closed: "unconfirmed" on every route,
    never "empty"."""
    client = _WR02MalformedListClient()
    assert watcher._pending_list_carries_request(
        client, "/permission/request", "per_1") == "unconfirmed"
    assert watcher._pending_list_carries_request(
        client, "/session/ses_a/permission", "per_1") == "unconfirmed"
    # through the aggregator: any unreadable route -> unconfirmed, never empty
    assert watcher._corroborate_permission_pending(
        client, "ses_a", "per_1") == "unconfirmed"


def test_corroboration_global_route_present_escalates(
        monkeypatch, capsys, watches_dir, permission_policy):
    """A request present ONLY on the global /permission/request route (the
    per-session list readable-empty) still escalates — one blocked wake, zero
    POSTs ("present" via the global route)."""
    req = {"id": "per_1", "sessionID": "ses_a", "action": "shell",
           "resources": ["rm -rf /x"]}
    fake = _pg_mock(monkeypatch,
                    frames=[_pg_permission_frame("ses_a", request_id="per_1",
                                                 action="shell",
                                                 resources=["rm -rf /x"])],
                    permission_single=req, permission_single_status=200,
                    permissions_by_session={"ses_a": []},
                    permissions_global=[req])
    code = watcher.main(["--session-id", "ses_a", "--until", "done,blocked",
                         "--timeout-ms", "2000"])
    assert code == 0
    assert fake.permission_posts == []
    assert fake.posts == []
    payload = _one_line(capsys)
    assert payload["status"] == "blocked"
    assert payload["gate"] == "permission"
    assert payload["auto_answered"] is False
    assert payload["permission_id"] == "per_1"


def test_corroboration_unreadable_global_escalates(
        monkeypatch, capsys, watches_dir, permission_policy):
    """Fail-closed (T-10-48): the per-session list is readable-empty but the
    global route raises -> "unconfirmed" -> escalate (one blocked wake, zero
    POSTs). A single unreadable route never suppresses."""
    fake = _pg_mock(monkeypatch,
                    frames=[_pg_permission_frame("ses_a", request_id="per_1",
                                                 action="shell",
                                                 resources=["rm -rf /x"])],
                    permissions_by_session={"ses_a": []},
                    permission_global_exc=httpx.ReadTimeout("ZZZ_GLOBAL_EXC_ZZZ"))
    code = watcher.main(["--session-id", "ses_a", "--until", "done,blocked",
                         "--timeout-ms", "2000"])
    assert code == 0
    assert fake.permission_posts == []
    payload = _one_line(capsys)
    assert payload["status"] == "blocked"
    assert payload["gate"] == "permission"
    assert "ZZZ_GLOBAL_EXC_ZZZ" not in payload["detail"]


def test_corroboration_both_empty_suppresses(
        monkeypatch, capsys, watches_dir, permission_policy):
    """BOTH pending-list routes readable and neither carries the request ->
    "empty" -> NO wake; the run keeps listening to its timeout and the cursor
    advances past the stale frame."""
    frame = _pg_permission_frame("ses_a", request_id="per_1",
                                 action="shell", resources=["rm -rf /x"])
    fake = _pg_mock(monkeypatch, frames=[frame],
                    permissions_by_session={"ses_a": []},
                    permissions_global=[])
    code = watcher.main(["--session-id", "ses_a", "--until", "done,blocked",
                         "--timeout-ms", "300"])
    assert code == 2
    payload = _one_line(capsys)
    assert payload["status"] == "timeout"
    assert "gate" not in payload
    assert fake.permission_posts == []
    cursor = watcher.read_cursor("watch-ses_a")
    assert cursor["last_created"] >= frame["created"]


def test_flap_empty_then_present_never_suppresses(
        monkeypatch, capsys, watches_dir, permission_policy):
    """A stale (corroborated-empty) frame followed by a still-present frame never
    lets the first suppression swallow the second — suppression is per-frame, so
    a flap cannot mask a real pending gate."""
    stale = _pg_permission_frame("ses_a", request_id="per_1",
                                 action="shell", resources=["rm -rf /x"],
                                 created=1796666807050)
    present_req = {"id": "per_2", "sessionID": "ses_a", "action": "shell",
                   "resources": ["rm -rf /y"]}
    present = _pg_permission_frame("ses_a", request_id="per_2",
                                   action="shell", resources=["rm -rf /y"],
                                   created=1796666807250)
    # per_1 is NOT in the list (stale -> empty -> suppress); per_2 IS (present).
    fake = _pg_mock(monkeypatch, frames=[stale, present],
                    permissions_by_session={"ses_a": [present_req]})
    code = watcher.main(["--session-id", "ses_a", "--until", "done,blocked",
                         "--timeout-ms", "2000"])
    assert code == 0
    assert fake.permission_posts == []
    payload = _one_line(capsys)
    assert payload["status"] == "blocked", "the present gate must still wake"
    assert payload["gate"] == "permission"
    assert payload["permission_id"] == "per_2"


def test_answer_cap_counts_only_actual_answers(
        monkeypatch, capsys, watches_dir, permission_policy):
    """WR-04 (10-09 Task 2): the per-arc auto-answer cap counts ACTUAL "once"
    answers only. Five RESOLVED gates (single GET 404 -> skip) do NOT consume the
    cap, so the five SAFE gates that follow are ALL answered (len(posts)==5) and
    the trailing done wake reports auto_answered "once" with no early escalation."""
    resolved_ids = [f"per_r{i}" for i in range(1, 6)]
    safe_ids = [f"per_s{i}" for i in range(1, 6)]
    frames = []
    for rid in resolved_ids + safe_ids:
        frames.append(_pg_permission_frame("ses_a", request_id=rid,
                                           created=1796666807000 + len(frames)))
    frames.append(_pg_done_frame("ses_a"))
    status_by_id = {rid: 404 for rid in resolved_ids}  # resolved ids -> 404
    safe_reqs = [{"id": rid, "sessionID": "ses_a", "action": "read",
                  "resources": ["/root/project/README.md"]} for rid in safe_ids]
    fake = _pg_mock(monkeypatch, frames=frames,
                    permission_single_status_by_id=status_by_id,
                    permissions_by_session={"ses_a": list(safe_reqs)})
    code = watcher.main(["--session-id", "ses_a", "--until", "done,blocked",
                         "--timeout-ms", "2000"])
    assert code == 0
    assert len(fake.permission_posts) == 5, \
        f"five resolved gates must not consume the cap; got {len(fake.permission_posts)} posts"
    assert watcher._PERMISSION_MAX_AUTO_ANSWERS == 5
    payload = _one_line(capsys)
    assert payload["status"] == "done"
    assert payload["auto_answered"] == "once"


def test_arm_time_corroboration_suppresses_resolved_between_sweep_and_wake(
        monkeypatch, capsys, watches_dir, permission_policy):
    """Arm-time corroboration (10-09 Task 2): a destructive permission hit whose
    request resolves between the sweep and the wake-time corroboration (drain
    seam: the child list keeps its items for the handoff's first fetches then
    drains) produces NO wake, no POST — the watch continues to its idle/root
    check and times out (exit 2)."""
    destructive = {"id": "per_9", "sessionID": "ses_child", "action": "shell",
                   "resources": ["rm -rf /"]}
    fake = _pg_mock(monkeypatch,
                    frames=[],
                    sessions=_pg_tree_sessions(),
                    permissions_by_session={"ses_child": [destructive]},
                    permission_list_drain_after_first={"ses_child"})
    code = watcher.main(["--session-id", "ses_root", "--watch-id", "watch-arm",
                         "--tree", "--until", "done,blocked", "--timeout-ms", "2000"])
    assert code == 2, "a corroborated-empty arm-time gate must not wake blocked"
    payload = _one_line(capsys)
    assert payload["status"] == "timeout"
    assert "gate" not in payload
    assert fake.permission_posts == []
    assert fake.posts == []


def test_wr03_resweep_wake_after_suppression_carries_the_remaining_gate_id(
        monkeypatch, capsys, watches_dir, permission_policy):
    """WR-03 regression (phase-10 review): after a corroborated-empty arm-time
    suppression resets the sticky id, the re-sweep's remaining-gate wake must
    still carry a permission_id — resolved from the re-sweep hit itself, not
    from the reset sticky. ``per_A`` (ses_child) drains away between the sweep
    and the corroboration read (suppressed, sticky reset to None); ``per_B``
    (ses_other) remains and its wake must name ``per_B``, never wake with
    gate=permission but no id."""
    now = watcher._now_ms()
    sessions = [
        {"id": "ses_root", "parentID": None, "time": {"updated": now - 60_000}},
        {"id": "ses_child", "parentID": "ses_root", "time": {"updated": now - 60_000}},
        {"id": "ses_other", "parentID": "ses_root", "time": {"updated": now - 60_000}},
    ]
    per_a = {"id": "per_A", "sessionID": "ses_child", "action": "shell",
             "resources": ["rm -rf /"]}
    per_b = {"id": "per_B", "sessionID": "ses_other", "action": "shell",
             "resources": ["rm -rf /"]}
    fake = _pg_mock(monkeypatch,
                    frames=[],
                    sessions=sessions,
                    permissions_by_session={"ses_child": [per_a],
                                            "ses_other": [per_b]},
                    permission_list_drain_after_first={"ses_child"})
    code = watcher.main(["--session-id", "ses_root", "--watch-id", "watch-wr03",
                         "--tree", "--until", "done,blocked", "--timeout-ms", "2000"])
    assert code == 0
    assert fake.permission_posts == [], "zero POSTs on the escalation path"
    payload = _one_line(capsys)
    assert payload["status"] == "blocked"
    assert payload["gate"] == "permission"
    assert payload["auto_answered"] is False
    assert payload["permission_id"] == "per_B", (
        "the re-sweep wake must name the REMAINING gate, not lose the id")


# --- Task 2 (10-06 / GATE-01): safe-class matcher discipline, the arm-time
# tree permission handoff, and the A1 field-verification observation. The
# matcher is fail-closed by construction (T-10-28): the pin is the gate, an
# unobserved A1 leaves the allowlist empty, and everything unrecognized
# escalates to the PO with zero POSTs.

def _pg_tree_sessions(root="ses_root", child="ses_child"):
    """A root + one descendant closure for the --tree arm-time tests.

    Timestamps come from the REAL clock so ``resolve_tree``'s 24h age filter
    (TREE_MAX_AGE_MS) never drops the descendant as stale.
    """
    now = watcher._now_ms()
    return [
        {"id": root, "parentID": None, "time": {"updated": now - 60_000}},
        {"id": child, "parentID": root, "time": {"updated": now - 60_000}},
    ]


# --- matcher discipline: five fail-closed cases ------------------------------
def test_matcher_fail_closed_when_unpinned(monkeypatch):
    """The pin is the gate: with SAFE_CLASS_PINNED False, even a request that
    would EXACTLY match a populated allowlist is denied (assumption A1 leaves
    the matcher fail-closed until a real observation pins it)."""
    monkeypatch.setattr(watcher, "SAFE_CLASS_PINNED", False)
    monkeypatch.setattr(watcher, "SAFE_ACTIONS",
                        {"read": ("/root/project/README.md",)})
    assert watcher.is_safe_class({"action": "read",
                                  "resources": ["/root/project/README.md"]}) is False
    assert watcher.is_safe_class({"action": "read", "resources": []}) is False
    assert watcher.is_safe_class({}) is False


def test_matcher_allows_exact_pinned_action_and_resources(permission_policy):
    """Pinned with {read: (/root/project/README.md,)}: exactly that action +
    resources pair is safe (byte-for-byte)."""
    assert watcher.is_safe_class({"action": "read",
                                  "resources": ["/root/project/README.md"]}) is True


def test_matcher_denies_unknown_action(permission_policy):
    """An action outside the allowlist (write/shell) is unsafe even when the
    resource is the pinned one."""
    assert watcher.is_safe_class({"action": "write",
                                  "resources": ["/root/project/README.md"]}) is False
    assert watcher.is_safe_class({"action": "shell",
                                  "resources": ["/root/project/README.md"]}) is False


def test_matcher_denies_nonlist_or_mixed_resources(permission_policy):
    """A non-list, a mixed-type list, a superset resource, a missing resources
    and a missing action are ALL unsafe (fail-closed)."""
    base = "/root/project/README.md"
    assert watcher.is_safe_class({"action": "read", "resources": base}) is False
    assert watcher.is_safe_class({"action": "read", "resources": [base, 123]}) is False
    assert watcher.is_safe_class({"action": "read",
                                  "resources": [base, "/etc/passwd"]}) is False
    assert watcher.is_safe_class({"action": "read"}) is False
    assert watcher.is_safe_class({"resources": [base]}) is False


def test_matcher_denies_truncated_request(permission_policy):
    """``truncated: True`` denies even an otherwise-safe request (defensive per
    the route docs — a truncated payload cannot be trusted to be complete)."""
    assert watcher.is_safe_class({"action": "read",
                                  "resources": ["/root/project/README.md"],
                                  "truncated": True}) is False


# --- arm-time tree permission handoff ---------------------------------------
def test_arm_time_safe_permission_auto_answered_without_wake(
        monkeypatch, capsys, watches_dir, permission_policy):
    """A pinned-safe permission on a tree DESCENDANT is answered `once` at arm
    time with NO wake: exactly one POST on the child, the sweep re-runs once (the
    answered request is gone), and the later root done wake carries the gate tail
    plus the registry audit — tree.sweep keeps exactly its five 10-04 keys."""
    safe = {"id": "per_9", "sessionID": "ses_child", "action": "read",
            "resources": ["/root/project/README.md"]}
    fake = _pg_mock(monkeypatch,
                    frames=[_pg_done_frame("ses_root")],
                    sessions=_pg_tree_sessions(),
                    permissions_by_session={"ses_child": [safe]})
    code = watcher.main(["--session-id", "ses_root", "--watch-id", "watch-at",
                         "--tree", "--until", "done,blocked", "--timeout-ms", "2000"])
    assert code == 0
    # Exactly one reply POST, on the CHILD, decision once only.
    assert len(fake.permission_posts) == 1, \
        f"expected one arm-time reply, got {fake.permission_posts!r}"
    assert fake.permission_posts[0]["path"] == "/session/ses_child/permission/per_9/reply"
    assert fake.permission_posts[0]["json"] == {"decision": "once"}
    payload = _one_line(capsys)
    assert payload["status"] == "done", "the answered gate must not wake blocked"
    assert payload["gate"] == "permission"
    assert payload["auto_answered"] == "once"
    assert payload["permission_id"] == "per_9"
    # tree.sweep keeps exactly its five 10-04 keys; the re-sweep cleared the hit.
    sweep = payload["tree"]["sweep"]
    assert set(sweep.keys()) == {"checked", "forms", "permissions", "coverage", "hit"}
    assert sweep["hit"] is None and sweep["permissions"] == 0
    # Registry audit recorded the auto-answer (additive; exit path unchanged).
    entry = watcher.read_registry().get("watch-at") or {}
    assert entry.get("last_auto_answer", {}).get("permission_id") == "per_9", \
        "the arm-time auto-answer must be audited to the registry"


def test_arm_time_destructive_permission_blocks_without_post(
        monkeypatch, capsys, watches_dir, permission_policy):
    """A destructive (not-in-allowlist) permission on a descendant escalates at
    arm time: ZERO POSTs, one blocked wake with the gate tail and escalation
    guidance; tree.sweep.hit keeps its shape."""
    destructive = {"id": "per_8", "sessionID": "ses_child", "action": "shell",
                   "resources": ["rm -rf /"]}
    fake = _pg_mock(monkeypatch,
                    frames=[],
                    sessions=_pg_tree_sessions(),
                    permissions_by_session={"ses_child": [destructive]})
    code = watcher.main(["--session-id", "ses_root", "--tree",
                         "--until", "done,blocked", "--timeout-ms", "2000"])
    assert code == 0
    assert fake.permission_posts == [], "destructive arm-time gate must never POST"
    assert fake.posts == []
    payload = _one_line(capsys)
    assert payload["status"] == "blocked"
    assert payload["matched"] == "blocked"
    assert payload["gate"] == "permission"
    assert payload["auto_answered"] is False
    assert payload["permission_id"] == "per_8"
    assert payload["next_action"] == watcher._NEXT_ACTION_PERMISSION_ESCALATION
    sweep = payload["tree"]["sweep"]
    assert sweep["hit"] == {"session_id": "ses_child", "gate": "permission"}
    assert set(sweep.keys()) == {"checked", "forms", "permissions", "coverage", "hit"}


def test_arm_time_form_wins_over_permission_on_one_member(
        monkeypatch, capsys, watches_dir, permission_policy):
    """A member holding BOTH a safe permission and a form: the FORM wins the
    wake (AF-7 interactive gate), zero permission POSTs, gate=form."""
    safe = {"id": "per_9", "sessionID": "ses_child", "action": "read",
            "resources": ["/root/project/README.md"]}
    fake = _pg_mock(monkeypatch,
                    frames=[],
                    sessions=_pg_tree_sessions(),
                    forms_by_session={"ses_child": [{"id": "frm_1"}]},
                    permissions_by_session={"ses_child": [safe]})
    code = watcher.main(["--session-id", "ses_root", "--tree",
                         "--until", "done,blocked", "--timeout-ms", "2000"])
    assert code == 0
    assert fake.permission_posts == [], "a form must outrank the permission (AF-7)"
    assert fake.posts == []
    payload = _one_line(capsys)
    assert payload["status"] == "blocked"
    assert payload["gate"] == "form"
    sweep = payload["tree"]["sweep"]
    assert sweep["hit"] == {"session_id": "ses_child", "gate": "form"}


def test_empty_permission_lists_arm_normally(monkeypatch, capsys, watches_dir):
    """No pending permission anywhere at arm: the sweep finds no gate, the watch
    arms normally, and the wake carries NO gate key at all."""
    fake = _pg_mock(monkeypatch,
                    frames=[_pg_done_frame("ses_root")],
                    sessions=_pg_tree_sessions())
    code = watcher.main(["--session-id", "ses_root", "--tree",
                         "--until", "done,blocked", "--timeout-ms", "2000"])
    assert code == 0
    assert fake.permission_posts == []
    payload = _one_line(capsys)
    assert payload["status"] == "done"
    assert "gate" not in payload
    assert "auto_answered" not in payload
    assert "permission_id" not in payload


# --- A1 field verification (opt-in live observation) -------------------------
@pytest.mark.live
@pytest.mark.skipif(os.environ.get("HERMES_OPENCODE_LIVE") != "1",
                    reason="live field-verification opt-in (HERMES_OPENCODE_LIVE=1)")
def test_field_verify_safe_class_observation():
    """Assumption A1 field verification: observe the live permission request shape
    so the safe-class allowlist can be pinned from a REAL request, never inferred.

    Asserts ONLY structural facts (object body, list under ``data``, every id a
    ``per``-prefixed string) and PRINTS the observed ``action``/``resources`` for
    the executor to transcribe into the SUMMARY. Skips cleanly when the live
    service is unreachable or no request is pending — an unobserved A1 leaves the
    matcher fail-closed, which is a valid outcome (a fabricated allowlist is not).
    """
    try:
        with watcher._client.build_client(timeout=15.0) as client:
            resp = client.get("/permission/request")
            resp.raise_for_status()
            payload = resp.json()
            items = payload.get("data", []) if isinstance(payload, dict) else payload
            for item in (items if isinstance(items, list) else []):
                sid = item.get("sessionID") if isinstance(item, dict) else None
                if isinstance(sid, str) and sid:
                    try:
                        client.get(f"/session/{sid}/permission").raise_for_status()
                    except Exception:
                        pass  # per-session read is best-effort observation only
    except Exception as e:
        pytest.skip(f"live permission observation unavailable: {type(e).__name__}")
    assert isinstance(payload, dict), "permission/request body is not an object"
    assert isinstance(items, list), "permission/request data is not a list"
    if not items:
        pytest.skip("no pending permission request to observe (A1 still unobserved)")
    for item in items:
        assert isinstance(item, dict), "a permission request item is not an object"
        rid = item.get("id")
        assert isinstance(rid, str) and rid.startswith("per"), \
            f"permission id does not match the ^per pattern: {rid!r}"
        print(f"[A1 observe] action={item.get('action')!r} "
              f"resources={item.get('resources')!r}")


# --- Task 3 (10-06 / GATE-01): CLI answer/list surfaces + the allocated edges
# (encoding / ordering / concurrency / adjacency) + AF-7 + the 12-tool gate.
# The CLI fakes patch ``tools._client.build_client`` and capture get/post.

CONTRACT_KEYS = ["status", "matched", "session_id", "rearm", "fired_event",
                 "outcome", "form_confirmed", "until", "detail", "next_action"]


def _safe_single(request_id="per_1"):
    return {"id": request_id, "sessionID": "ses_a", "action": "read",
            "resources": ["/root/project/README.md"]}


# --- CLI: answer-permission --------------------------------------------------
def test_cli_answer_permission_once_posts_decision(monkeypatch, capsys):
    """answer-permission --decision once: a GET check first, then EXACTLY one POST
    with {"decision": "once"} and one answered JSON object, exit 0."""
    fake = _cli_mock(monkeypatch, permission_single=_safe_single(),
                     permission_single_status=200)
    code = tools._answer_permission_main(["--session-id", "ses_a",
                                          "--request-id", "per_1",
                                          "--decision", "once"])
    assert code == 0
    assert fake.get_paths[0] == "/session/ses_a/permission/per_1", "check-before-answer GET first"
    assert len(fake.permission_posts) == 1
    assert fake.permission_posts[0]["path"] == "/session/ses_a/permission/per_1/reply"
    assert fake.permission_posts[0]["json"] == {"decision": "once"}
    out = json.loads([ln for ln in capsys.readouterr().out.splitlines() if ln.strip()][0])
    assert out["status"] == "answered"
    assert out["decision"] == "once"
    assert out["request_id"] == "per_1"


def test_cli_answer_permission_reject_forwards_message(monkeypatch, capsys):
    """--decision reject --message forwards {"decision","message"} and carries the
    plugin-authored sibling-rejection note."""
    fake = _cli_mock(monkeypatch, permission_single=_safe_single(),
                     permission_single_status=200)
    code = tools._answer_permission_main(["--session-id", "ses_a", "--request-id", "per_1",
                                          "--decision", "reject", "--message", "not allowed"])
    assert code == 0
    assert fake.permission_posts[0]["json"] == {"decision": "reject", "message": "not allowed"}
    out = json.loads([ln for ln in capsys.readouterr().out.splitlines() if ln.strip()][0])
    assert out["status"] == "answered"
    assert "sibling" in out.get("note", "").lower()


def test_cli_answer_permission_always_body_and_note(monkeypatch, capsys):
    """--decision always POSTs {"decision":"always"} (no message) and warns that
    it persists project allow rules (PO-only)."""
    fake = _cli_mock(monkeypatch, permission_single=_safe_single(),
                     permission_single_status=200)
    code = tools._answer_permission_main(["--session-id", "ses_a", "--request-id", "per_1",
                                          "--decision", "always"])
    assert code == 0
    assert fake.permission_posts[0]["json"] == {"decision": "always"}
    out = json.loads([ln for ln in capsys.readouterr().out.splitlines() if ln.strip()][0])
    assert out["status"] == "answered"
    assert "persist" in out.get("note", "").lower()


def test_cli_answer_permission_invalid_decision_rejected(monkeypatch, capsys):
    """--decision maybe is an argparse choices error under the permission CLIs'
    TOTAL exit contract (10-11): exit 3 with exactly one JSON line on stdout
    (status error, no usage dump); no client is built, no GET, no POST."""
    fake = _cli_mock(monkeypatch)
    with pytest.raises(SystemExit) as exc:
        tools._answer_permission_main(["--session-id", "ses_a", "--request-id", "per_1",
                                       "--decision", "maybe"])
    assert exc.value.code == 3
    out = json.loads([ln for ln in capsys.readouterr().out.splitlines() if ln.strip()][0])
    assert out["status"] == "error"
    assert fake.get_paths == [] and fake.posts == []


def test_cli_answer_permission_rejects_path_steering_ids(monkeypatch, capsys):
    """A path-steering request_id or session_id is refused with an error naming the
    field — no GET, no POST (T-10-29)."""
    fake = _cli_mock(monkeypatch)
    code = tools._answer_permission_main(["--session-id", "ses_a", "--request-id", "per/1",
                                          "--decision", "once"])
    assert code == 3
    out = json.loads([ln for ln in capsys.readouterr().out.splitlines() if ln.strip()][0])
    assert out["status"] == "error" and "request_id" in out["detail"]
    assert fake.get_paths == [] and fake.posts == []
    capsys.readouterr()
    code = tools._answer_permission_main(["--session-id", "ses/a", "--request-id", "per_1",
                                          "--decision", "once"])
    assert code == 3
    out = json.loads([ln for ln in capsys.readouterr().out.splitlines() if ln.strip()][0])
    assert out["status"] == "error" and "session_id" in out["detail"]
    assert fake.get_paths == [] and fake.posts == []


def test_cli_answer_permission_check_before_answer_resolved(monkeypatch, capsys):
    """E-21: a 404 on the check GET means the request is already resolved — the
    CLI reports resolved, replied False, and NEVER POSTs."""
    fake = _cli_mock(monkeypatch, permission_single_status=404)
    code = tools._answer_permission_main(["--session-id", "ses_a", "--request-id", "per_1",
                                          "--decision", "once"])
    assert code == 0
    assert fake.permission_posts == [], "a resolved gate must never POST"
    out = json.loads([ln for ln in capsys.readouterr().out.splitlines() if ln.strip()][0])
    assert out["status"] == "resolved"
    assert out["replied"] is False


# --- CLI: list-permissions ---------------------------------------------------
def test_cli_list_permissions_global_and_session(monkeypatch, capsys):
    """list-permissions with no --session-id hits the global /permission/request;
    with --session-id it hits the per-session list. Both print the ok shape."""
    fake = _cli_mock(
        monkeypatch,
        permissions_global=[{"id": "per_g", "sessionID": "ses_g",
                             "action": "read", "resources": ["/x"]}],
        permissions_by_session={"ses_a": [{"id": "per_1", "sessionID": "ses_a",
                                           "action": "read", "resources": ["/y"]}]})
    code = tools._list_permissions_main([])
    assert code == 0
    assert fake.get_paths[-1] == "/permission/request"
    out = json.loads([ln for ln in capsys.readouterr().out.splitlines() if ln.strip()][0])
    assert out["status"] == "ok" and out["count"] == 1 and out["empty"] is False
    assert out["permissions"][0]["request_id"] == "per_g"
    assert out["permissions"][0]["session_id"] == "ses_g"
    code = tools._list_permissions_main(["--session-id", "ses_a"])
    assert code == 0
    assert fake.get_paths[-1] == "/session/ses_a/permission"
    out = json.loads([ln for ln in capsys.readouterr().out.splitlines() if ln.strip()][0])
    assert out["count"] == 1 and out["permissions"][0]["request_id"] == "per_1"


def test_cli_subcommands_dispatch_without_a_source_scan():
    """WR-05 (10-11): the dispatch is proven by callable BEHAVIOUR, not by a
    source substring. The replaced test asserted the module source contained
    '_answer_permission_main()' — the pre-fix no-argv call shape — so the green
    suite structurally could not catch CR-01 (the dead CLI at the real entry).
    WR-05's defect was a green suite asserting the broken shape, so this test
    proves behaviour only: both mains are callable; a missing-required-args
    invocation raises SystemExit with code 3 (the total exit contract through
    the new parser); an invalid session id returns 3. No source-text scan of
    the module file and no substring assertion on the source."""
    assert callable(tools._answer_permission_main)
    assert callable(tools._list_permissions_main)
    with pytest.raises(SystemExit) as exc:
        tools._answer_permission_main([])
    assert exc.value.code == 3
    assert tools._list_permissions_main(["--session-id", "ses_/bad"]) == 3


# --- allocated edges: encoding / ordering / concurrency / adjacency / AF-7 ----
def test_encoding_reply_body_decision_once_only(
        monkeypatch, capsys, watches_dir, permission_policy):
    """Encoding (T-10-30): the waiter's auto-answer reply body carries EXACTLY one
    key — decision=once (no message, no extra keys; additionalProperties:false)."""
    fake = _pg_mock(monkeypatch,
                    frames=[_pg_permission_frame("ses_a", request_id="per_1"),
                            _pg_done_frame("ses_a")],
                    permission_single=_safe_single(), permission_single_status=200)
    code = watcher.main(["--session-id", "ses_a", "--until", "done,blocked",
                         "--timeout-ms", "2000"])
    assert code == 0
    assert len(fake.permission_posts) == 1
    body = fake.permission_posts[0]["json"]
    assert body == {"decision": "once"}
    assert len(body) == 1, f"reply body must have exactly one key, got {body!r}"


def test_ordering_multiple_pending_answer_cap_escalates_sixth(
        monkeypatch, capsys, watches_dir, permission_policy):
    """Ordering/cap (T-10-33): five safe permissions are answered `once`, the
    SIXTH escalates with zero POST for it — an auto-answer storm cannot hot-loop."""
    frames = [_pg_permission_frame("ses_a", request_id=f"per_{i}",
                                   created=1796666807000 + i)
              for i in range(1, 7)]
    # WAKE-07 (10-09): seed all six pending so the sixth (cap breach -> escalate)
    # is corroborated present. The fake's reply POST removes the five answered
    # ids, so per_6 remains for the wake-time corroboration read.
    pending_six = [{"id": f"per_{i}", "sessionID": "ses_a", "action": "read",
                    "resources": ["/root/project/README.md"]}
                   for i in range(1, 7)]
    fake = _pg_mock(monkeypatch, frames=frames,
                    permission_single=_safe_single(), permission_single_status=200,
                    permissions_by_session={"ses_a": pending_six})
    code = watcher.main(["--session-id", "ses_a", "--until", "done,blocked",
                         "--timeout-ms", "2000"])
    assert code == 0
    assert len(fake.permission_posts) == watcher._PERMISSION_MAX_AUTO_ANSWERS
    posted = {p["path"].split("/permission/")[1].split("/reply")[0]
              for p in fake.permission_posts}
    assert "per_6" not in posted, "the sixth must escalate, not be answered"
    payload = _one_line(capsys)
    assert payload["status"] == "blocked"
    assert payload["gate"] == "permission"
    assert payload["auto_answered"] is False


def test_concurrency_resolved_elsewhere_post_404_skipped(
        monkeypatch, capsys, watches_dir, permission_policy):
    """Concurrency (T-10-31): the reply POST 404s because another actor already
    resolved the request — the waiter records it resolved and SKIPS it (no wake,
    no retry); the terminal done wake carries auto_answered False."""
    fake = _pg_mock(monkeypatch,
                    frames=[_pg_permission_frame("ses_a", request_id="per_1"),
                            _pg_done_frame("ses_a")],
                    permission_single=_safe_single(), permission_single_status=200,
                    permission_post_status=404)
    code = watcher.main(["--session-id", "ses_a", "--until", "done,blocked",
                         "--timeout-ms", "2000"])
    assert code == 0
    assert len(fake.permission_posts) == 1, "the POST is attempted once, never retried"
    payload = _one_line(capsys)
    assert payload["status"] == "done", "a resolved-elsewhere gate must not wake blocked"
    assert payload["gate"] == "permission"
    assert payload["auto_answered"] is False


def test_adjacency_form_and_permission_same_tick(
        monkeypatch, capsys, watches_dir, permission_policy):
    """Adjacency edge: a member holding a form AND a safe permission at arm time
    counts BOTH in tree.sweep, the wake names the FORM (AF-7), and the safe
    permission is never POSTed (the form gate wins the tick)."""
    fake = _pg_mock(monkeypatch,
                    frames=[],
                    sessions=_pg_tree_sessions(),
                    forms_by_session={"ses_child": [{"id": "frm_1"}]},
                    permissions_by_session={"ses_child": [_safe_single("per_9")]})
    code = watcher.main(["--session-id", "ses_root", "--tree",
                         "--until", "done,blocked", "--timeout-ms", "2000"])
    assert code == 0
    assert fake.permission_posts == [], "the form gate wins; the permission is never POSTed"
    assert fake.posts == []
    payload = _one_line(capsys)
    assert payload["status"] == "blocked"
    assert payload["gate"] == "form"
    sweep = payload["tree"]["sweep"]
    assert sweep["forms"] == 1 and sweep["permissions"] == 1, "both gates counted"
    assert sweep["hit"] == {"session_id": "ses_child", "gate": "form"}


def test_forms_never_auto_answered(monkeypatch, capsys, watches_dir):
    """AF-7: a form.created wake is blocked with gate=form and ZERO POSTs anywhere
    — forms are never auto-answered; answer_form is the only form surface."""
    fake = _pg_mock(monkeypatch,
                    frames=[{"id": "evt_f", "created": 1796666807050,
                             "type": "form.created",
                             "data": {"sessionID": "ses_a", "formID": "frm_1"}}])
    code = watcher.main(["--session-id", "ses_a", "--until", "done,blocked",
                         "--timeout-ms", "2000"])
    assert code == 0
    assert fake.posts == [], "a form gate must never POST (AF-7)"
    assert fake.permission_posts == []
    payload = _one_line(capsys)
    assert payload["status"] == "blocked"
    assert payload["gate"] == "form"


def test_gate_payload_permission_escalation_tail(
        monkeypatch, capsys, watches_dir, permission_policy):
    """The escalation wake's gate tail (gate/auto_answered/permission_id) is
    additive: it sits AFTER the ten contractual keys, never inside them.
    WAKE-07 (10-09): the request is seeded present so corroboration escalates."""
    destructive = {"id": "per_2", "sessionID": "ses_a", "action": "shell",
                   "resources": ["rm -rf /"]}
    fake = _pg_mock(monkeypatch,
                    frames=[_pg_permission_frame("ses_a", request_id="per_2",
                                                 action="shell", resources=["rm -rf /"])],
                    permission_single={"id": "per_2", "sessionID": "ses_a",
                                       "action": "shell", "resources": ["rm -rf /"]},
                    permission_single_status=200,
                    permissions_by_session={"ses_a": [destructive]})
    code = watcher.main(["--session-id", "ses_a", "--until", "done,blocked",
                         "--timeout-ms", "2000"])
    assert code == 0
    payload = _one_line(capsys)
    keys = list(payload.keys())
    assert keys[:10] == CONTRACT_KEYS, f"key order drift: {keys[:10]} != {CONTRACT_KEYS}"
    assert payload["gate"] == "permission"
    assert payload["auto_answered"] is False
    assert payload["permission_id"] == "per_2"
    assert keys.index("gate") > 9


def test_auto_answer_duplicate_frame_posts_once(
        monkeypatch, capsys, watches_dir, permission_policy):
    """T-10-31: the SAME request id delivered twice in one arc is answered at most
    once — the second frame is skipped (already in the per-arc answered set)."""
    frame = _pg_permission_frame("ses_a", request_id="per_1")
    dup = dict(frame)
    dup["created"] = frame["created"] + 1  # distinct so the cursor never skips it
    fake = _pg_mock(monkeypatch,
                    frames=[frame, dup, _pg_done_frame("ses_a")],
                    permission_single=_safe_single(), permission_single_status=200)
    code = watcher.main(["--session-id", "ses_a", "--until", "done,blocked",
                         "--timeout-ms", "2000"])
    assert code == 0
    assert len(fake.permission_posts) == 1, "a duplicate request id must not POST twice"
    payload = _one_line(capsys)
    assert payload["status"] == "done"
    assert payload["auto_answered"] == "once"


# --- Task 2 (10-10 / WAKE-07/E-27): tree-mode pre-arm permission composition --

def test_tree_pre_arm_permission_corroborated_present_escalates_no_post(
        monkeypatch, capsys, watches_dir):
    """A pre-boundary child permission with BOTH pending-list routes carrying it
    escalates with zero POSTs and no single-request GET.

    The frame is created before the arm boundary, but both pending-list routes
    (per-session and global) carry the request, so corroboration returns
    "present" and the frame escalates with zero POSTs (no auto-answer, no
    single-request state GET).
    """
    import time
    now = int(time.time() * 1000)
    request = {"id": "per_1", "sessionID": "ses_child", "action": "shell",
               "resources": ["rm -rf /x"]}
    fake = _pg_mock(monkeypatch,
                    frames=[_pg_permission_frame("ses_child", request_id="per_1",
                                                 action="shell",
                                                 resources=["rm -rf /x"],
                                                 created=now - 30_000)],
                    session={"id": "ses_root", "time": {"created": 1}},
                    sessions=[{"id": "ses_root", "parentID": None,
                               "time": {"updated": now - 60_000}},
                              {"id": "ses_child", "parentID": "ses_root",
                               "time": {"updated": now - 60_000}}],
                    permissions_by_session={"ses_child": [request], "ses_root": []},
                    permissions_global=[request])
    
    code = watcher.main(["--session-id", "ses_root", "--tree",
                         "--until", "done", "--timeout-ms", "1000"])
    assert code == 0, f"expected exit 0 (blocked wake), got {code}"
    payload = _one_line(capsys)
    assert payload["status"] == "blocked"
    assert payload["gate"] == "permission"
    assert payload["auto_answered"] is False
    assert payload["permission_id"] == "per_1"
    # Critical contract: zero POSTs (no auto-answer, no reply).
    assert fake.permission_posts == [], f"zero POSTs expected, got {fake.permission_posts!r}"


def test_wr04_pre_arm_present_corroborates_once_no_double_read(
        monkeypatch, capsys, watches_dir):
    """WR-04 regression (phase-10 review), UPDATED for issue #8's settle window:
    a pre-arm member permission the pre-arm branch ALREADY corroborated
    "present" is NOT re-corroborated by the wake-time fast-path block — but the
    MANDATED issue #8 settle re-check runs exactly once before the wake
    (hard requirement 3: "regardless of pre_arm_present"). The settle re-check
    is the one extra corroboration; its "empty" outcome is authoritative
    (a gate resolved during the settle window must not wake), which is the
    deliberate replacement for WR-04's flap-suppression concern.

    Setup: the frame is created strictly below the arm boundary (pre-arm) and
    ONLY the global pending-list route carries the request, so the arm-time
    sweep (per-session route only) never fires first. The wake still fires
    (exit 0, blocked, permission_id per_1, zero POSTs); the global route is
    read EXACTLY TWICE — the pre-arm corroboration plus the settle re-check —
    and the wake-time fast-path block does not re-corroborate on its own.
    """
    import time
    now = int(time.time() * 1000)
    request = {"id": "per_1", "sessionID": "ses_child", "action": "shell",
               "resources": ["rm -rf /x"]}
    fake = _pg_mock(monkeypatch,
                    frames=[_pg_permission_frame("ses_child", request_id="per_1",
                                                 action="shell",
                                                 resources=["rm -rf /x"],
                                                 created=now - 90_000)],
                    session={"id": "ses_root", "time": {"created": 1}},
                    sessions=[{"id": "ses_root", "parentID": None,
                               "time": {"updated": now - 60_000}},
                              {"id": "ses_child", "parentID": "ses_root",
                               "time": {"updated": now - 60_000}}],
                    permissions_by_session={"ses_child": [], "ses_root": []},
                    permissions_global=[request])
    code = watcher.main(["--session-id", "ses_root", "--tree",
                         "--until", "done,blocked", "--timeout-ms", "1500"])
    assert code == 0, f"expected exit 0 (blocked wake), got {code}"
    payload = _one_line(capsys)
    assert payload["status"] == "blocked"
    assert payload["gate"] == "permission"
    assert payload["auto_answered"] is False
    assert payload["permission_id"] == "per_1"
    assert fake.permission_posts == [], "zero POSTs on the pre-arm path"
    # WR-04 + issue #8: the global pending-list route is read exactly TWICE —
    # the pre-arm corroboration (1) and the mandated settle re-check (1); the
    # wake-time fast-path block must not add a third read of its own.
    assert fake.get_paths.count("/permission/request") == 2, (
        "pre-arm gate corroborated more than once beyond the settle re-check: "
        f"{fake.get_paths.count('/permission/request')} reads of /permission/request")
    # per-session route: arm-time sweep (1) + pre-arm corroboration (1) +
    # settle re-check (1) = 3, never the wake-time fast-path re-read (4).
    assert fake.get_paths.count("/session/ses_child/permission") == 3, (
        "per-session list re-read at wake time: "
        f"{fake.get_paths.count('/session/ses_child/permission')} reads")


def test_tree_pre_arm_permission_both_lists_empty_no_wake(
        monkeypatch, capsys, watches_dir):
    """A pre-boundary child permission with BOTH pending-list routes empty
    produces no wake.

    The frame is created before the arm boundary, and both pending-list routes
    (per-session and global) are empty, so corroboration returns "empty" and
    the frame is suppressed (no wake, exit 2 timeout).
    """
    import time
    now = int(time.time() * 1000)
    fake = _pg_mock(monkeypatch,
                    frames=[_pg_permission_frame("ses_child", request_id="per_1",
                                                 action="shell",
                                                 resources=["rm -rf /x"],
                                                 created=now - 30_000)],
                    session={"id": "ses_root", "time": {"created": 1}},
                    sessions=[{"id": "ses_root", "parentID": None,
                               "time": {"updated": now - 60_000}},
                              {"id": "ses_child", "parentID": "ses_root",
                               "time": {"updated": now - 60_000}}],
                    permissions_by_session={"ses_child": [], "ses_root": []},
                    permissions_global=[])
    
    code = watcher.main(["--session-id", "ses_root", "--tree",
                         "--until", "done", "--timeout-ms", "1000"])
    assert code == 2, f"expected exit 2 (timeout), got {code}"
    payload = _one_line(capsys)
    assert payload["status"] == "timeout"
    assert "gate" not in payload, "no gate key on suppressed pre-arm frame"
    assert "permission_id" not in payload, "no permission_id on suppressed frame"
    # Critical contract: zero POSTs.
    assert fake.permission_posts == [], f"zero POSTs expected, got {fake.permission_posts!r}"


# --- Task 3 (10-10 / WAKE-07/E-29): root-only E-29 regression ---------------

def test_e29_root_only_transient_permissions_corroboration_zero_blocked_wakes(
        monkeypatch, capsys, watches_dir):
    """E-29 root-only: with --tree absent, three root permission.asked frames
    whose per-session and global lists are both empty (10-09 corroboration)
    produce zero blocked wakes; a following done frame wakes exactly once.

    The two fixes compose (arm-boundary suppression for tree, wake-time
    corroboration for root-only) and root-only semantics stay unchanged.
    """
    fake = _pg_mock(monkeypatch,
                    frames=[
                        _pg_permission_frame("ses_a", request_id="per_1",
                                             action="shell",
                                             resources=["rm -rf /x"]),
                        _pg_permission_frame("ses_a", request_id="per_2",
                                             action="shell",
                                             resources=["rm -rf /y"]),
                        _pg_permission_frame("ses_a", request_id="per_3",
                                             action="shell",
                                             resources=["rm -rf /z"]),
                        _pg_done_frame("ses_a"),
                    ],
                    permissions_by_session={"ses_a": []},
                    permissions_global=[])
    
    # Root-only mode (no --tree).
    code = watcher.main(["--session-id", "ses_a", "--until", "done,blocked",
                         "--timeout-ms", "2000"])
    assert code == 0, f"expected exit 0 (done wake), got {code}"
    
    # Exactly one wake (done), no blocked wakes.
    out = capsys.readouterr().out
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1, f"expected exactly one stdout line, got {lines!r}"
    payload = json.loads(lines[0])
    assert payload["status"] == "done"
    assert "gate" not in payload, "no gate key on root-only E-29 regression"
    assert fake.permission_posts == [], f"zero POSTs expected, got {fake.permission_posts!r}"


# --- Issue #8: permission settle window before escalation wake ---------------
# Each test pins a small settle value via monkeypatch (test-local override of
# the conftest autouse 0.0 pin) and uses read-count/sequence seams instead of
# wall-clock races where possible. Every settle path is GET-only.


def test_settle_gate_resolves_during_window_no_wake_cursor_advances(
        monkeypatch, capsys, watches_dir, permission_policy):
    """Issue #8 settle: the gate resolves between the initial corroboration
    and the settle re-check — NO blocked wake, the frame's cursor is advanced
    anyway (no re-fire), and the watch keeps listening until the done frame.
    """
    monkeypatch.setattr(watcher, "PERMISSION_SETTLE_S", 0.02)
    fake = _pg_mock(
        monkeypatch,
        frames=[_pg_permission_frame("ses_a", request_id="per_1",
                                     action="shell",
                                     resources=["rm -rf /x"]),
                _pg_done_frame("ses_a")],
        permissions_by_session={"ses_a": [
            {"id": "per_1", "sessionID": "ses_a", "action": "shell",
             "resources": ["rm -rf /x"]}]})
    # The per-session pending list stops carrying the request after the
    # initial fast-path corroboration read (read 1); the settle re-check
    # (read 2) sees it gone. The global route never carries it.
    fake.permission_list_read_cap = 1
    code = watcher.main(["--session-id", "ses_a", "--until", "done",
                         "--timeout-ms", "3000"])
    assert code == 0, f"expected exit 0 (done wake), got {code}"
    payload = _one_line(capsys)
    assert payload["status"] == "done"
    assert "gate" not in payload, "no gate tail when the settle saw the gate gone"
    assert "permission_id" not in payload, "no permission_id on a suppressed settle"
    # Zero POSTs: the safe-class engine never ran (unknown class) and the
    # settle is GET-only.
    assert fake.posts == [], f"zero POSTs expected, got {fake.posts!r}"
    # Cursor advanced past the permission frame (created 1796666807050), so
    # the identical copy can never re-fire.
    cursor = watcher.read_cursor("watch-ses_a")
    assert int(cursor.get("last_created", 0)) >= 1796666807050


def test_settle_still_present_wakes_once_with_own_rid(
        monkeypatch, capsys, watches_dir, permission_policy):
    """Issue #8 settle: the gate is STILL pending after the settle window —
    exactly one blocked permission wake naming the frame's own rid, cursor
    advanced, zero POSTs.
    """
    monkeypatch.setattr(watcher, "PERMISSION_SETTLE_S", 0.02)
    request = {"id": "per_1", "sessionID": "ses_a", "action": "shell",
               "resources": ["rm -rf /x"]}
    fake = _pg_mock(monkeypatch,
                    frames=[_pg_permission_frame("ses_a", request_id="per_1",
                                                 action="shell",
                                                 resources=["rm -rf /x"])],
                    permissions_by_session={"ses_a": [request]})
    code = watcher.main(["--session-id", "ses_a", "--until", "done,blocked",
                         "--timeout-ms", "3000"])
    assert code == 0, f"expected exit 0 (blocked wake), got {code}"
    payload = _one_line(capsys)
    assert payload["status"] == "blocked"
    assert payload["gate"] == "permission"
    assert payload["auto_answered"] is False
    assert payload["permission_id"] == "per_1"
    assert fake.posts == [], f"zero POSTs expected, got {fake.posts!r}"
    cursor = watcher.read_cursor("watch-ses_a")
    assert int(cursor.get("last_created", 0)) >= 1796666807050


def test_settle_form_pending_wakes_blocked_form_path(
        monkeypatch, capsys, watches_dir, permission_policy):
    """Issue #8 settle: the permission gate is gone at the settle re-check
    but a form is confirmed pending — blocked FORM wake (gate "form",
    form_confirmed True, no permission_id), cursor advanced, zero POSTs.
    """
    monkeypatch.setattr(watcher, "PERMISSION_SETTLE_S", 0.02)
    request = {"id": "per_1", "sessionID": "ses_a", "action": "shell",
               "resources": ["rm -rf /x"]}
    fake = _pg_mock(
        monkeypatch,
        frames=[_pg_permission_frame("ses_a", request_id="per_1",
                                     action="shell",
                                     resources=["rm -rf /x"])],
        permissions_by_session={"ses_a": [request]},
        forms_by_session={"ses_a": [{"id": "form_1"}]})
    # Permission list drains after the initial corroboration read (read 1);
    # the settle re-check (read 2) sees it gone while the form list serves
    # its item — the form wins the settle outcome.
    fake.permission_list_read_cap = 1
    # The arm-time _check_api form read (read 1) must see a confirmed-empty
    # list — no arm-time blocked wake — so the settle re-check's form read
    # (read 2) is the first read that sees the pending form.
    fake.forms_after_reads = 1
    code = watcher.main(["--session-id", "ses_a", "--until", "done,blocked",
                         "--timeout-ms", "3000"])
    assert code == 0, f"expected exit 0 (blocked form wake), got {code}"
    payload = _one_line(capsys)
    assert payload["status"] == "blocked"
    assert payload["gate"] == "form"
    assert payload["form_confirmed"] is True
    assert "permission_id" not in payload, "form wake carries no permission_id"
    assert fake.posts == [], f"zero POSTs expected, got {fake.posts!r}"
    cursor = watcher.read_cursor("watch-ses_a")
    assert int(cursor.get("last_created", 0)) >= 1796666807050


def test_settle_unconfirmed_escalates_fail_closed_zero_posts(
        monkeypatch, capsys, watches_dir, permission_policy):
    """Issue #8 settle: the settle re-check finds the pending list UNREADABLE
    (both routes raise) — fail-closed blocked permission wake, exit 0, zero
    POSTs, no server text in the detail.
    """
    monkeypatch.setattr(watcher, "PERMISSION_SETTLE_S", 0.02)
    import httpx as _httpx
    marker = "settle-marker-SECRET"
    request = {"id": "per_1", "sessionID": "ses_a", "action": "shell",
               "resources": ["rm -rf /x"]}
    fake = _pg_mock(
        monkeypatch,
        frames=[_pg_permission_frame("ses_a", request_id="per_1",
                                     action="shell",
                                     resources=["rm -rf /x"])],
        permissions_by_session={"ses_a": [request]},
        permission_list_exc=_httpx.ReadTimeout(marker))
    code = watcher.main(["--session-id", "ses_a", "--until", "done,blocked",
                         "--timeout-ms", "3000"])
    assert code == 0, f"expected exit 0 (fail-closed blocked wake), got {code}"
    payload = _one_line(capsys)
    assert payload["status"] == "blocked"
    assert payload["gate"] == "permission"
    assert payload["auto_answered"] is False
    assert payload["permission_id"] == "per_1"
    assert marker not in json.dumps(payload), "no server text in the detail"
    assert fake.posts == [], f"zero POSTs expected, got {fake.posts!r}"


def test_settle_deadline_expires_mid_window_no_blocked_wake(
        monkeypatch, capsys, watches_dir, permission_policy):
    """Issue #8 settle: the global budget expires mid-settle window —
    timeout semantics (exit 2, status "timeout"), NEVER a blocked wake past
    the deadline, zero POSTs.
    """
    monkeypatch.setattr(watcher, "PERMISSION_SETTLE_S", 30.0)
    request = {"id": "per_1", "sessionID": "ses_a", "action": "shell",
               "resources": ["rm -rf /x"]}
    fake = _pg_mock(monkeypatch,
                    frames=[_pg_permission_frame("ses_a", request_id="per_1",
                                                 action="shell",
                                                 resources=["rm -rf /x"])],
                    permissions_by_session={"ses_a": [request]})
    # --timeout-ms 300 is the whole budget: the settle sleep is clamped to
    # the remaining budget, then the deadline check fires.
    code = watcher.main(["--session-id", "ses_a", "--until", "done,blocked",
                         "--timeout-ms", "300"])
    assert code == 2, f"expected exit 2 (timeout, not a late blocked wake), got {code}"
    payload = _one_line(capsys)
    assert payload["status"] == "timeout"
    assert "gate" not in payload, "no gate tail on the deadline path"
    assert fake.posts == [], f"zero POSTs expected, got {fake.posts!r}"


def test_settle_displaced_mid_window_cancelled_no_blocked_wake(
        monkeypatch, capsys, watches_dir, permission_policy):
    """Issue #8 settle: the watch is displaced (takeover replaces the
    registry entry with a newer generation) mid-settle window — the exit is
    the cancelled non-event (exit 2), never a blocked wake.
    """
    import time as _time
    # A settle SHORTER than the remaining budget: the sleep elapses inside the
    # window, the deadline check passes, and the displacement check (run right
    # after) is what exits — proving mid-settle displacement wins over a late wake.
    monkeypatch.setattr(watcher, "PERMISSION_SETTLE_S", 0.3)
    request = {"id": "per_1", "sessionID": "ses_a", "action": "shell",
               "resources": ["rm -rf /x"]}
    fake = _pg_mock(monkeypatch,
                    frames=[_pg_permission_frame("ses_a", request_id="per_1",
                                                 action="shell",
                                                 resources=["rm -rf /x"])],
                    permissions_by_session={"ses_a": [request]})

    # Displace the arm from inside the settle sleep: the client wrapper runs
    # once per settle re-check read; at that point the registry entry has
    # already been replaced by a "takeover" with generation+1.
    real_get = fake.get

    def _displacing_get(path, **kw):
        if path.endswith("/permission") or path == "/permission/request":
            _time.sleep(0.02)  # stand in for the settle sleep having elapsed
            reg = watcher.read_registry()
            entry = dict(reg.get("watch-ses_a", {}))
            entry["generation"] = int(entry.get("generation", 0)) + 1
            entry["pid"] = 424242  # the newer arm
            reg["watch-ses_a"] = entry
            watcher._atomic_write_json(watcher._registry_path(), reg)
        return real_get(path, **kw)

    fake.get = _displacing_get
    code = watcher.main(["--session-id", "ses_a", "--until", "done,blocked",
                         "--timeout-ms", "3000"])
    assert code == 2, f"expected exit 2 (cancelled non-event), got {code}"
    payload = _one_line(capsys)
    assert payload["status"] == "cancelled"
    assert "gate" not in payload, "no gate tail on the cancelled path"
    assert fake.posts == [], f"zero POSTs expected, got {fake.posts!r}"
