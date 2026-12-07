"""Offline tests for the phase-9 wake waiter (plugin/watcher.py).

Fake OpenCode client patched at ``watcher._client.build_client``; no live
server needed. Live drift guards opt in via ``HERMES_OPENCODE_LIVE=1``.
"""
import json
import os
import sys
from pathlib import Path

# Plugin source lives in the repo (plugin/) and is the source of truth; the
# installed copy under ~/.hermes/plugins is a deployment of it. Import
# repo-first so tests always exercise the committed code — and so a stale
# installed copy cannot shadow repo modules via sys.path order (collection
# of test_smoke_e2e.py can leave its dir first on sys.path).
REPO_PLUGIN_DIR = Path(__file__).resolve().parents[1] / "plugin"
INSTALLED_PLUGIN_DIR = Path.home() / ".hermes" / "plugins" / "hermes-opencode-bridge"
PLUGIN_DIR = REPO_PLUGIN_DIR if REPO_PLUGIN_DIR.is_dir() else INSTALLED_PLUGIN_DIR
sys.path.insert(0, str(PLUGIN_DIR))

import httpx  # noqa: E402
import pytest  # noqa: E402

import tools  # noqa: E402
import watcher  # noqa: E402


class _FakeResp:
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


class _FakeWatcherClient:
    """Stand-in for the httpx client the watcher uses.

    Implements ``get`` (session payload + pending-form list), ``stream``
    (SSE lines from canned frames), capturing the params of the last stream
    call so wire-format tests can assert the repeated-``types`` format.

    ``get`` routes on the path tail: ``/session/<id>`` returns ``session``
    (or raises ``session_exc``); ``/session/<id>/form`` returns ``forms``
    (or raises ``forms_exc``). ``stream_opened`` records whether the SSE
    stream was ever opened; ``form_attempts`` counts form GETs (retry-path
    assertions). The default session is NOT done (time.created, no idle).
    """

    def __init__(self, session=None, forms=None, frames=None,
                 session_exc=None, forms_exc=None):
        self.session = session if session is not None else {
            "id": "ses_a", "time": {"created": 1}}
        self.forms = forms if forms is not None else []
        self.frames = frames if frames is not None else []
        self.session_exc = session_exc
        self.forms_exc = forms_exc
        self.last_params = None
        self.stream_opened = False
        self.form_attempts = 0

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def get(self, path, **kw):
        if path.endswith("/form"):
            self.form_attempts += 1
            if self.forms_exc is not None:
                raise self.forms_exc
            return _FakeResp(payload={"data": self.forms})
        if self.session_exc is not None:
            raise self.session_exc
        return _FakeResp(payload={"data": self.session})

    def stream(self, method, path, params=None, timeout=None, **kw):
        self.stream_opened = True
        self.last_params = params
        lines = ["data: " + json.dumps(f) for f in self.frames]
        return _FakeResp(lines=lines)


def _mock_watcher(monkeypatch, frames=None, session=None, forms=None,
                  session_exc=None, forms_exc=None):
    """Patch watcher._client.build_client with a fake client; returns it."""
    fake = _FakeWatcherClient(session=session, forms=forms, frames=frames or [],
                              session_exc=session_exc, forms_exc=forms_exc)
    monkeypatch.setattr(watcher._client, "build_client", lambda **kw: fake)
    return fake


def _done_frame(session_id, etype="session.execution.succeeded"):
    """Live-verified v2.4.5 envelope for a done event (data.sessionID)."""
    return {"id": "evt_1", "created": 1796666807000, "type": etype,
            "data": {"sessionID": session_id}}


def _form_created_frame(session_id):
    """Live-verified v2.4.5 form.created: id nested at data.form.sessionID,
    no top-level data.sessionID."""
    return {"id": "evt_2", "created": 1796666807000, "type": "form.created",
            "data": {"form": {"id": "form_1", "sessionID": session_id}}}


def test_tracer_watch_to_wake_one_line(monkeypatch, capsys):
    """Tracer (WAKE-01/WAKE-02): arm → gateway command → watcher → one line.

    watch_session spawns nothing (pid None, Popen raises if called); the
    returned command drives watcher.main, and a single session.execution.
    succeeded event wakes with exactly one stdout line of valid JSON.
    """
    _mock_watcher(monkeypatch, frames=[_done_frame("ses_a")])
    monkeypatch.setattr(tools, "_probe_session_exists", lambda sid: "inconclusive")

    def _no_spawn(*a, **kw):
        raise AssertionError("opencode mode must not spawn a process")

    monkeypatch.setattr(tools.subprocess, "Popen", _no_spawn)
    armed = json.loads(tools.watch_session({"session_id": "ses_a", "timeout_ms": 2000}))
    assert armed["status"] == "armed"
    assert armed["pid"] is None
    argv = armed["command"]
    assert argv[2] == "watch"

    code = watcher.main(argv[3:])
    out = capsys.readouterr().out
    assert code == 0
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1, f"expected exactly one stdout line, got {lines!r}"
    payload = json.loads(lines[0])
    assert payload["status"] == "done"
    assert payload["matched"] == "done"
    assert payload["fired_event"] == "session.execution.succeeded"
    assert payload["rearm"] == "drop"
    assert payload["session_id"] == "ses_a"


# Phantom event types from REQUIREMENTS.md WAKE-01: named by the old watcher
# table but absent from the live v2.4.5 enum (09-RESEARCH.md Live-Enum #5).
PHANTOM_TYPES = [
    "session.execution.done",
    "session.execution.completed",
    "session.execution.finished",
    "session.execution.canceled",
    "session.execution.cancelled",
    "session.updated",
    "question.created",
    "question.asked",
]


def _fixture():
    path = Path(__file__).parent / "fixtures" / "opencode_event_types_v2.4.5.json"
    return json.loads(path.read_text())


def test_event_table_no_phantoms():
    """Offline drift guard (09-01-01): runtime tables and subscription list
    contain only types from the frozen live v2.4.5 enum; no phantoms."""
    fixture = _fixture()
    assert fixture["count"] == 101
    assert len(fixture["types"]) == 101
    enum = set(fixture["types"])
    done = set(watcher.DONE_EVENTS)
    blocked = set(watcher.BLOCKED_EVENTS)
    subs = set(watcher._subscription_types())
    assert done <= enum, f"phantoms in DONE_EVENTS: {done - enum}"
    assert blocked <= enum, f"phantoms in BLOCKED_EVENTS: {blocked - enum}"
    assert subs <= enum, f"phantoms in _subscription_types(): {subs - enum}"
    for phantom in PHANTOM_TYPES:
        assert phantom not in done
        assert phantom not in blocked
        assert phantom not in subs
    # WAKE-01: session.idle / session.status are never completion events.
    assert "session.idle" not in done
    assert "session.status" not in done


LIVE = pytest.mark.skipif(os.environ.get("HERMES_OPENCODE_LIVE") != "1",
                          reason="live test opt-in")


def _live_openapi_enum(client):
    """Fetch the live types enum from the server-root /openapi.json.

    httpx 0.28.1 merges a relative ``/openapi.json`` under the ``/api``
    base_url, so build an absolute root URL (used as-is, Basic auth kept).
    """
    root = str(client.base_url).rstrip("/").removesuffix("/api")
    resp = client.get(root + "/openapi.json")
    resp.raise_for_status()
    spec = resp.json()
    params = spec["paths"]["/api/event"]["get"]["parameters"]
    types_param = next(p for p in params if p.get("name") == "types")
    branch = next(b for b in types_param["schema"]["anyOf"]
                  if b.get("type") == "string" and "enum" in b)
    return set(branch["enum"])


@LIVE
def test_live_enum_contains_table():
    """Live drift guard (09-01-03): the real installation still serves every
    subscribed type (PROJECT.md real-tests constraint)."""
    client = watcher._client.build_client(timeout=10.0)
    live = _live_openapi_enum(client)
    assert len(live) == 101
    required = set(watcher.DONE_EVENTS) | set(watcher.BLOCKED_EVENTS)
    assert {"form.created", "permission.asked"} <= live
    assert required <= live, f"live enum lost: {required - live}"


@LIVE
def test_live_repeated_param_filter_delivers_inert_type():
    """Settles research OQ 6 / Assumption A4 with a direct assertion.

    Repeated-params filtering delivers a listed non-terminal type
    (``session.created``) alongside a done type, and nothing off-filter
    except the ``server.connected`` stream-control event. The session
    created by ``POST /session`` stays idle and needs no cleanup.
    """
    client = watcher._client.build_client(timeout=10.0)
    subscribed = ["session.created", "session.execution.succeeded"]
    params = [("types", t) for t in subscribed]
    timeout = httpx.Timeout(connect=5.0, read=15.0, write=None, pool=5.0)
    delivered = []
    target_sid = None
    # The ``with`` block closes the SSE response on every exit path
    # (finally-equivalent; no leaked stream on assert failures).
    with client.stream("GET", "/event", params=params, timeout=timeout) as resp:
        resp.raise_for_status()
        created = client.post("/session", json={})
        created.raise_for_status()
        body = created.json()
        target_sid = (body.get("id") or body.get("sessionID")
                      or (body.get("data") or {}).get("id"))
        assert target_sid, f"POST /session returned no session id: {body!r}"
        for line in resp.iter_lines():
            if not line.startswith("data:"):
                continue  # ": heartbeat" comment lines carry no type; ignored
            try:
                frame = json.loads(line[len("data:"):].strip())
            except json.JSONDecodeError:
                continue
            if not isinstance(frame, dict):
                continue
            data = frame.get("data") if isinstance(frame.get("data"), dict) else {}
            etype = frame.get("type") or data.get("type")
            if etype not in subscribed:
                # Exclusivity: only the stream-control event may appear.
                assert etype == "server.connected", \
                    f"off-filter type delivered: {etype!r}"
                continue
            delivered.append((etype, data.get("sessionID")))
            if etype == "session.created" and data.get("sessionID") == target_sid:
                break
    assert ("session.created", target_sid) in delivered, \
        f"session.created for {target_sid} never delivered; got {delivered!r}"


def test_wire_format_repeated_params(monkeypatch):
    """09-01-02: the SSE filter goes on the wire as repeated ("types", t)
    params — never a dict, a joined string, or a comma-containing value
    (comma-joined is HTTP 400 on v2.4.5; 09-RESEARCH.md Live-Enum #3–#4)."""
    fake = _mock_watcher(monkeypatch, frames=[_done_frame("ses_a")])
    code = watcher.main(["--session-id", "ses_a", "--timeout-ms", "2000"])
    assert code == 0
    params = fake.last_params
    expected = [("types", t) for t in watcher._subscription_types()]
    assert params == expected, f"wire format drift: {params!r} != {expected!r}"
    assert not isinstance(params, (dict, str))
    for item in params:
        assert isinstance(item, tuple) and len(item) == 2
        assert item[0] == "types"
        assert "," not in item[1]


def test_blocked_form_event_nested_session_id(monkeypatch, capsys):
    """form.created nests the session id at data.form.sessionID (no top-level
    data.sessionID); the watcher must still match it and wake blocked with
    re-arm-fresh (09-RESEARCH.md Live-Enum #6)."""
    _mock_watcher(monkeypatch, frames=[_form_created_frame("ses_a")])
    code = watcher.main(["--session-id", "ses_a", "--timeout-ms", "2000"])
    out = capsys.readouterr().out
    assert code == 0
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1, f"expected exactly one stdout line, got {lines!r}"
    payload = json.loads(lines[0])
    assert payload["status"] == "blocked"
    assert payload["matched"] == "blocked"
    assert payload["fired_event"] == "form.created"
    assert payload["form_confirmed"] is True
    assert payload["rearm"] == "re-arm-fresh"


def test_watch_session_returns_no_pid_in_opencode_mode(monkeypatch):
    """WAKE-02 single-runtime contract at the tool surface (T-9-03): opencode
    mode spawns nothing, returns a gateway-runnable command and wake_requires."""
    monkeypatch.setattr(tools, "_probe_session_exists", lambda sid: "inconclusive")

    def _no_spawn(*a, **kw):
        raise AssertionError("opencode mode must not spawn a process")

    monkeypatch.setattr(tools.subprocess, "Popen", _no_spawn)
    out = json.loads(tools.watch_session({"session_id": "ses_a"}))
    assert out["status"] == "armed"
    assert out["pid"] is None
    assert out["watch_mode"] == "opencode"
    argv = out["command"]
    assert argv[1].endswith("tools.py")
    assert argv[2] == "watch"
    assert "notify_on_complete" in out["wake_requires"]
    assert isinstance(out["handle"], str) and out["handle"]


def test_arm_already_done_exits_0(monkeypatch, capsys):
    """09-02-01 (WAKE-03): arming on an already-done session wakes immediately
    (exit 0, one line, detail 'already in target state') WITHOUT opening the
    SSE stream — the transition happened before the watch was armed (issue #5).
    """
    fake = _mock_watcher(
        monkeypatch,
        session={"time": {"created": 1, "busy": 2, "idle": 3},
                 "outcome": "succeeded"},
        forms=[],
    )
    code = watcher.main(["--session-id", "ses_a", "--timeout-ms", "5000"])
    out = capsys.readouterr().out
    assert code == 0
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1, f"expected exactly one stdout line, got {lines!r}"
    payload = json.loads(lines[0])
    assert payload["status"] == "done"
    assert payload["matched"] == "done"
    assert payload["form_confirmed"] is None
    assert payload["fired_event"] is None
    assert payload["detail"] == "already in target state"
    assert payload["rearm"] == "drop"
    assert payload["outcome"] == "succeeded"
    assert fake.stream_opened is False, "arm-time match must not open the SSE stream"


def test_arm_already_blocked_exits_0(monkeypatch, capsys):
    """09-02-01 (WAKE-03): arming on an already-blocked session (a pending
    form) wakes immediately (exit 0, one line, form_confirmed true, re-arm-
    fresh) WITHOUT opening the SSE stream.
    """
    fake = _mock_watcher(
        monkeypatch,
        session={"id": "ses_a", "time": {"created": 1}},  # not done
        forms=[{"id": "frm_1", "sessionID": "ses_a", "title": "t", "fields": []}],
    )
    code = watcher.main(["--session-id", "ses_a", "--timeout-ms", "5000"])
    out = capsys.readouterr().out
    assert code == 0
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1, f"expected exactly one stdout line, got {lines!r}"
    payload = json.loads(lines[0])
    assert payload["status"] == "blocked"
    assert payload["matched"] == "blocked"
    assert payload["form_confirmed"] is True
    assert payload["fired_event"] is None
    assert payload["detail"] == "already in target state"
    assert payload["rearm"] == "re-arm-fresh"
    assert fake.stream_opened is False, "arm-time match must not open the SSE stream"


def test_form_check_error_unconfirmed(monkeypatch, capsys):
    """09-02-02 (WAKE-03, D-07/T-9-04): a form check that fails on every
    attempt never reads as "not blocked". The watcher exits 0 with status
    blocked, form_confirmed exactly False, re-arm-fresh, a verify-first
    next_action, and exactly _FORM_CHECK_ATTEMPTS form GETs (retry proven).
    """
    fake = _mock_watcher(
        monkeypatch,
        session={"id": "ses_a", "time": {"created": 1}},  # not done
        forms_exc=httpx.ReadTimeout("form endpoint unreachable"),
    )
    code = watcher.main(["--session-id", "ses_a", "--timeout-ms", "5000"])
    out = capsys.readouterr().out
    assert code == 0
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1, f"expected exactly one stdout line, got {lines!r}"
    payload = json.loads(lines[0])
    assert payload["status"] == "blocked"
    assert payload["form_confirmed"] is False  # exactly False, not None/absent
    assert payload["rearm"] == "re-arm-fresh"
    assert "list_pending_forms" in payload["next_action"]
    assert fake.form_attempts == watcher._FORM_CHECK_ATTEMPTS, \
        f"expected exactly {watcher._FORM_CHECK_ATTEMPTS} form attempts, got {fake.form_attempts}"
