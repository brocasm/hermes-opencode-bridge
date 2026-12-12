"""Offline tests for the phase-9 wake waiter (plugin/watcher.py).

Fake OpenCode client patched at ``watcher._client.build_client``; no live
server needed. Live drift guards opt in via ``HERMES_OPENCODE_LIVE=1``.
"""
import json
import os
import sys
import time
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
    def __init__(self, payload=None, lines=None, status=200, headers=None):
        self._payload = payload
        self._lines = lines or []
        self.status_code = status
        # WAKE-09 (10-07): the replay reader guards on content-type BEFORE
        # parsing any line, so the fake log response must carry headers.
        self.headers = headers if headers is not None else {}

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


def _path_session_id(path):
    """Session id carried by a ``/session/<id>[/<tail>]`` fake-client path.

    Returns None for the bare ``/session`` list scan, so a test can tell "the
    sweep asked about no particular session" from "it asked about a bad one".
    """
    parts = [p for p in path.split("/") if p]
    # ["session", "<sid>"] or ["session", "<sid>", "form"|"permission"]
    if len(parts) >= 2 and parts[0] == "session":
        return parts[1]
    return None


def _exploding_lines(lines, exc):
    """A line iterable that yields ``lines`` then raises ``exc``.

    Used by the fake log route to simulate a mid-iteration stream failure:
    the reader must discard whatever it parsed before the raise and degrade
    to state-check/replay-error — a partial read never fabricates a wake.
    """
    def _gen():
        yield from lines
        raise exc
    return _gen()


class _FakeWatcherClient:
    """Stand-in for the httpx client the watcher uses.

    Implements ``get`` (session payload + pending-form list), ``stream``
    (SSE lines from canned frames), capturing the params of the last stream
    call so wire-format tests can assert the repeated-``types`` format.

    ``get`` routes on the path tail: the EXACT path ``/session`` returns the
    session list (``{"data": [...]}`` — the 10-03 tree scan); ``/session/<id>``
    returns ``session`` (or raises ``session_exc``); ``/session/<id>/form``
    returns ``forms`` (or raises ``forms_exc``). ``stream_opened`` records
    whether the SSE stream was ever opened; ``form_attempts`` counts form GETs
    and ``session_list_attempts`` counts list scans (retry / re-resolution
    assertions). The default session is NOT done (time.created, no idle).
    """

    def __init__(self, session=None, forms=None, frames=None, raw_lines=None,
                 session_exc=None, forms_exc=None, stream_exc=None, forms_fn=None,
                 sessions=None, sessions_fn=None, sessions_exc=None,
                 forms_by_session=None, permissions=None,
                 permissions_by_session=None, form_exc_sessions=None,
                 permission_exc_sessions=None,
                 # GATE-01 (10-06): single-permission request state + reply POST.
                 permission_by_session=None, permission_single=None,
                 permission_single_status=200, permission_single_exc=None,
                 permission_post_status=204, permission_posts=None,
                 # WAKE-07 (10-09): global pending-permission list for corroboration
                 # (/permission/request route). Defaults to [] so pre-10-09 tests
                 # are unaffected (corroboration falls through to the session route).
                 permissions_global=None,
                 # WAKE-09 (10-07): durable-log replay route state. ``stream``
                 # routes "/log" paths here instead of the /event SSE;
                 # ``log_requests`` records every attempt (method/path/params)
                 # so the GET-only + after/follow params assertions read off
                 # it. ``log_raw`` serves a raw body (the text/html SPA shell,
                 # malformed data lines); ``log_exc`` raises at open. Defaults
                 # keep the pre-10-07 suite untouched: no frames, no requests.
                 log_status=200, log_content_type="text/event-stream",
                 log_frames=None, log_exc=None, log_requests=None, log_raw=None,
                 # WAKE-12 (13-03): /session/<id>/message route (the
                 # parent_last_message enrichment source). ``messages`` is the
                 # canned ``data`` list (defaults to [] so untouched tests keep
                 # their current behaviour); ``messages_exc`` raises at GET;
                 # ``messages_status`` answers with a non-2xx (raise_for_status
                 # raises in the caller). Additive only (D-07).
                 messages=None, messages_exc=None, messages_status=200):
        self.session = session if session is not None else {
            "id": "ses_a", "time": {"created": 1}}
        self.forms = forms if forms is not None else []
        self.frames = frames if frames is not None else []
        self.raw_lines = raw_lines
        self.session_exc = session_exc
        self.forms_exc = forms_exc
        self.stream_exc = stream_exc
        # Optional callable(n) -> form list, where n is the form-GET attempt
        # count (dynamic form lists, e.g. resolution-poll tests).
        self.forms_fn = forms_fn
        # Tree-mode session list (GET /session, 10-03). ``sessions`` is the
        # canned payload (a list, or any other value to exercise the SPA
        # trap); ``sessions_fn(n)`` serves a different list per attempt
        # (re-resolution tests); ``sessions_exc`` makes every scan raise.
        self.sessions = sessions
        self.sessions_fn = sessions_fn
        self.sessions_exc = sessions_exc
        # Arm-time tree sweep (10-04 / WAKE-10): per-session form and
        # permission lists, so a gate can sit on a DESCENDANT while the root's
        # own list is empty (E-14). ``*_exc_sessions`` makes one session's
        # check raise (degradation tests). Every default preserves the
        # pre-10-04 suite: empty forms/permissions everywhere.
        self.forms_by_session = forms_by_session or {}
        self.permissions = permissions if permissions is not None else []
        self.permissions_by_session = permissions_by_session or {}
        self.form_exc_sessions = form_exc_sessions or set()
        self.permission_exc_sessions = permission_exc_sessions or set()
        self.last_params = None
        self.stream_opened = False
        self.form_attempts = 0
        self.session_list_attempts = 0
        # Read-only proof (AF-7 / T-10-18): every POST the sweep could issue.
        self.posts = []
        self.permission_attempts = 0
        self.form_get_paths = []
        # 13-02 AC4: every GET path the watcher issues — the classification
        # path must never request /session/{id}/children (the tree comes from
        # the WAKE-10 GET /session parentID scan). Additive recorder: changes
        # no routing.
        self.get_paths = []
        # GATE-01 (10-06): single-permission request state (GET
        # /session/<sid>/permission/<rid>) + the reply POST capture. Defaults
        # preserve the pre-10-06 suite: no single request, 204 replies, no posts.
        self.permission_by_session = permission_by_session or {}
        self.permission_single = permission_single
        self.permission_single_status = permission_single_status
        self.permission_single_exc = permission_single_exc
        self.permission_post_status = permission_post_status
        self.permission_posts = permission_posts if permission_posts is not None else []
        # WAKE-07 (10-09): global pending-permission list for corroboration.
        self.permissions_global = permissions_global if permissions_global is not None else []
        # WAKE-09 (10-07): durable-log replay route state + request record.
        self.log_status = log_status
        self.log_content_type = log_content_type
        self.log_frames = log_frames if log_frames is not None else []
        self.log_exc = log_exc
        self.log_requests = log_requests if log_requests is not None else []
        self.log_raw = log_raw
        # WAKE-12 (13-03): /message route state + recorders (additive).
        self.messages = messages
        self.messages_exc = messages_exc
        self.messages_status = messages_status
        self.message_attempts = 0
        self.message_requests = []

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def get(self, path, **kw):
        # 13-02 AC4 recorder (additive — routing untouched): every GET path.
        self.get_paths.append(path)
        # EXACT /session first: the tree scan path must never be swallowed by
        # the /form or /session/<id> branches below.
        if path == "/session":
            self.session_list_attempts += 1
            if self.sessions_exc is not None:
                raise self.sessions_exc
            if self.sessions_fn is not None:
                return _FakeResp(payload={"data": self.sessions_fn(self.session_list_attempts)})
            return _FakeResp(payload={
                "data": self.sessions if self.sessions is not None else []})
        # GATE-01 (10-06): single-permission request state —
        # GET /session/<sid>/permission/<rid>. Distinct from the per-session
        # LIST route (ends in /permission); checked first so the request tail
        # is never swallowed. A configured exc propagates (unreadable -> the
        # waiter's "unknown"); a >=400 status makes raise_for_status raise in
        # the caller (404 -> "resolved").
        _pparts = [p for p in path.split("/") if p]
        if len(_pparts) == 4 and _pparts[0] == "session" and _pparts[2] == "permission":
            if self.permission_single_exc is not None:
                raise self.permission_single_exc
            _pbody = (self.permission_by_session.get(_pparts[1], self.permission_single)
                      if isinstance(self.permission_by_session, dict)
                      else self.permission_single)
            return _FakeResp(payload=_pbody if isinstance(_pbody, dict) else {},
                             status=self.permission_single_status)
        # WAKE-07 (10-09): global pending-permission list route for corroboration.
        # Checked before the per-session /permission route so it is not swallowed.
        if path == "/permission/request":
            return _FakeResp(payload={"data": self.permissions_global})
        # /permission BEFORE /form: the arm-time tree sweep (10-04) reads both
        # per member, and the permission tail must never fall through to the
        # /session/<id> branch below.
        if path.endswith("/permission"):
            self.permission_attempts += 1
            sid = _path_session_id(path)
            if sid in self.permission_exc_sessions:
                raise RuntimeError(f"permission list unreachable for {sid}")
            items = self.permissions_by_session.get(sid, self.permissions)
            return _FakeResp(payload={"data": items})
        if path.endswith("/form"):
            self.form_attempts += 1
            self.form_get_paths.append(path)
            sid = _path_session_id(path)
            if sid in self.form_exc_sessions:
                raise RuntimeError(f"form list unreachable for {sid}")
            if self.forms_exc is not None:
                raise self.forms_exc
            if self.forms_fn is not None:
                forms = self.forms_fn(self.form_attempts)
            else:
                forms = self.forms_by_session.get(sid, self.forms)
            return _FakeResp(payload={"data": forms})
        # WAKE-12 (13-03): GET /session/<id>/message?order=desc — the
        # parent_last_message enrichment source. Matched on the QUERY-STRIPPED
        # path suffix BEFORE the generic /session/<id> fallback below, so a
        # /message GET can never be served the session payload. The RAW path
        # (query included) is recorded so the ?order=desc pin is observable.
        _raw = path.split("?", 1)[0]
        if _raw.endswith("/message"):
            self.message_attempts += 1
            self.message_requests.append(path)
            sid = _path_session_id(_raw)
            if self.messages_exc is not None:
                raise self.messages_exc
            return _FakeResp(
                payload={"data": self.messages if self.messages is not None else []},
                status=self.messages_status)
        if self.session_exc is not None:
            raise self.session_exc
        return _FakeResp(payload={"data": self.session})

    def post(self, path, json=None, **kw):
        """Record every write the watcher could issue (AF-7 / T-10-18 proof).

        The arm-time sweep is READ-ONLY: a test asserting ``fake.posts == []``
        proves no form was auto-answered and no permission decided. GATE-01
        (10-06) adds the permission reply POST: it is recorded in BOTH ``posts``
        (all writes) and ``permission_posts`` (permission replies only), and
        answers with ``permission_post_status`` (default 204).
        """
        self.posts.append({"path": path, "json": json})
        if "/permission/" in path and path.endswith("/reply"):
            self.permission_posts.append({"path": path, "json": json})
        return _FakeResp(payload={}, status=self.permission_post_status)

    def stream(self, method, path, params=None, timeout=None, **kw):
        # WAKE-09 (10-07): the durable-log replay route. Recorded separately
        # from the live /event stream: log_requests proves the GET-only
        # contract and the after/follow param shape; the live stream_opened /
        # last_params bookkeeping is untouched (the replay route must never
        # masquerade as the SSE stream the wire-format tests inspect).
        if "/log" in path:
            self.log_requests.append({"method": method, "path": path,
                                      "params": params})
            if self.log_raw is not None:
                lines = (self.log_raw.splitlines()
                         if isinstance(self.log_raw, str) else list(self.log_raw))
            else:
                lines = ["data: " + json.dumps(f) for f in self.log_frames]
            if self.log_exc is not None:
                # Mid-iteration failure: the configured lines are yielded
                # FIRST, then the exception — a partial read must never
                # fabricate a wake (the reader discards on any error).
                lines = _exploding_lines(lines, self.log_exc)
            return _FakeResp(lines=lines, status=self.log_status,
                             headers={"content-type": self.log_content_type})
        self.stream_opened = True
        self.last_params = params
        if self.stream_exc is not None:
            raise self.stream_exc
        if self.raw_lines is not None:
            lines = list(self.raw_lines)
        else:
            lines = ["data: " + json.dumps(f) for f in self.frames]
        return _FakeResp(lines=lines)


def _mock_watcher(monkeypatch, frames=None, session=None, forms=None,
                  session_exc=None, forms_exc=None, raw_lines=None,
                  stream_exc=None, forms_fn=None, sessions=None,
                  sessions_fn=None, sessions_exc=None,
                  forms_by_session=None, permissions=None,
                  permissions_by_session=None, form_exc_sessions=None,
                  permission_exc_sessions=None,
                  # GATE-01 (10-06) pass-throughs.
                  permission_by_session=None, permission_single=None,
                  permission_single_status=200, permission_single_exc=None,
                  permission_post_status=204, permission_posts=None,
                  # WAKE-07 (10-09) pass-throughs.
                  permissions_global=None,
                  # WAKE-09 (10-07) replay-route pass-throughs.
                  log_status=200, log_content_type="text/event-stream",
                  log_frames=None, log_exc=None, log_requests=None,
                  log_raw=None,
                  # WAKE-12 (13-03) /message route pass-throughs.
                  messages=None, messages_exc=None, messages_status=200):
    """Patch watcher._client.build_client with a fake client; returns it."""
    fake = _FakeWatcherClient(session=session, forms=forms, frames=frames or [],
                              raw_lines=raw_lines, session_exc=session_exc,
                              forms_exc=forms_exc, stream_exc=stream_exc,
                              forms_fn=forms_fn, sessions=sessions,
                              sessions_fn=sessions_fn, sessions_exc=sessions_exc,
                              forms_by_session=forms_by_session,
                              permissions=permissions,
                              permissions_by_session=permissions_by_session,
                              form_exc_sessions=form_exc_sessions,
                              permission_exc_sessions=permission_exc_sessions,
                              permission_by_session=permission_by_session,
                              permission_single=permission_single,
                              permission_single_status=permission_single_status,
                              permission_single_exc=permission_single_exc,
                              permission_post_status=permission_post_status,
                              permission_posts=permission_posts,
                              permissions_global=permissions_global,
                              log_status=log_status,
                              log_content_type=log_content_type,
                              log_frames=log_frames, log_exc=log_exc,
                              log_requests=log_requests, log_raw=log_raw,
                              messages=messages, messages_exc=messages_exc,
                              messages_status=messages_status)
    monkeypatch.setattr(watcher._client, "build_client", lambda **kw: fake)
    return fake


def _done_frame(session_id, etype="session.execution.succeeded", created=1796666807000):
    """Live-verified v2.4.5 envelope for a done event (data.sessionID).

    ``created`` is overridable so multi-event arcs keep strictly increasing
    created values — the real-stream invariant the cursor's created-fallback
    relies on (equal/earlier created values would be covered and skipped)."""
    return {"id": "evt_1", "created": created, "type": etype,
            "data": {"sessionID": session_id}}


def _form_created_frame(session_id, created=1796666807000):
    """Live-verified v2.4.5 form.created: id nested at data.form.sessionID,
    no top-level data.sessionID. ``created`` overridable for arc monotonicity."""
    return {"id": "evt_2", "created": created, "type": "form.created",
            "data": {"form": {"id": "form_1", "sessionID": session_id}}}


def _permission_asked_frame(session_id, request_id="per_1", action="read",
                            resources=None, created=1796666807050):
    """Live-verified v2.4.5 permission.asked (GATE-01 / 10-06).

    The event ``data`` IS the permission request object: ``{id, sessionID,
    action, resources[]}`` (10-RESEARCH §3). ``data.sessionID`` carries the id
    the membership filter reads. ``created`` overridable for arc monotonicity.
    """
    return {"id": "evt_p", "created": created, "type": "permission.asked",
            "data": {"id": request_id, "sessionID": session_id, "action": action,
                     "resources": resources if resources is not None
                     else ["/root/project/README.md"]}}


def _message_entry(entry_id, text, entry_type="assistant"):
    """One GET /session/<id>/message ``data`` entry (WAKE-12 / 13-03).

    Mirrors the locked route shape: ``id`` (A1 [ASSUMED] offline — the live
    entry id stands in for the real server id), ``type`` and ``content[]``
    with a single ``type:text`` part. ``entry_type`` is overridable so the
    skip rules (synthetic ``idle`` entries, ``reasoning`` parts) can be
    exercised.
    """
    return {"id": entry_id, "type": entry_type,
            "content": [{"type": "text", "text": text}]}


def test_tracer_watch_to_wake_one_line(monkeypatch, capsys, watches_dir):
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


def test_wire_format_repeated_params(monkeypatch, watches_dir):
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


def test_blocked_form_event_nested_session_id(monkeypatch, capsys, watches_dir):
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


def test_arm_already_done_exits_0(monkeypatch, capsys, watches_dir):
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


def test_ac3_byte_compat_zero_active_children(monkeypatch, capsys, watches_dir):
    """13-02 AC3 golden: a terminal parent whose descendants are ALL terminal
    wakes the byte-for-byte pre-change `done` line — no `children`, no
    synthesized `tree` on a non-tree arm, `outcome` preserved. The expected
    literal was captured at HEAD BEFORE any 13-02 source edit (13-VALIDATION
    Wave-0 golden rule; SPEC Edge Coverage empty/R3)."""
    _mock_watcher(
        monkeypatch,
        session={"id": "ses_a", "time": {"created": 1, "busy": 2, "idle": 3},
                 "outcome": "succeeded"},
        sessions=[
            {"id": "ses_a", "time": {"created": 1, "busy": 2, "idle": 3},
             "outcome": "succeeded"},
            {"id": "ses_done_child", "parentID": "ses_a",
             "outcome": "succeeded",
             "time": {"busy": 200, "idle": 250, "updated": 999}},
        ],
        forms=[],
        frames=[],
    )
    code = watcher.main(["--session-id", "ses_a", "--timeout-ms", "5000"])
    out = capsys.readouterr().out
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1, f"expected exactly one stdout line, got {lines!r}"
    # The EXACT line HEAD printed for this fixture before any 13-02 source
    # edit (captured 2026-12-11 at f2b475a; .gsd/tdd-evidence/13-02/
    # t1-ac3-GOLDEN-PRE.txt). Byte-for-byte pin — AC3.
    assert lines[0] == (
        '{"status":"done","matched":"done","session_id":"ses_a",'
        '"rearm":"drop","fired_event":null,"outcome":"succeeded",'
        '"form_confirmed":null,"until":["done","blocked"],'
        '"detail":"already in target state",'
        '"next_action":"Do not re-arm; read the session outcome '
        '(list_sessions / session messages).",'
        '"catchup":"none","catchup_reason":"no-cursor"}'
    )
    assert code == 0


def test_active_children_strict_updated_adjacency():
    """13-02 (WAKE-12, SPEC Edge Coverage adjacency/R1): `time.updated`
    STRICTLY after the parent `time.idle` corroborates an active child;
    equal or older never does. A child with `time.idle`, a non-descendant
    id, a missing/non-string parentID or a missing `busy` is never active."""
    sessions = [
        # active: updated 301 > parent idle 300
        {"id": "c1", "parentID": "root",
         "time": {"busy": 200, "updated": 301}},
        # equal: updated 300 == parent idle 300 -> NOT active
        {"id": "c2", "parentID": "root",
         "time": {"busy": 200, "updated": 300}},
        # older: updated 299 < 300 -> NOT active
        {"id": "c3", "parentID": "root",
         "time": {"busy": 200, "updated": 299}},
        # idle set -> NOT active regardless of timestamps
        {"id": "c4", "parentID": "root",
         "time": {"busy": 200, "idle": 250, "updated": 999}},
        # parentID absent -> NOT active (root, not a child)
        {"id": "c5", "time": {"busy": 200, "updated": 999}},
        # parentID None -> NOT active
        {"id": "c6", "parentID": None,
         "time": {"busy": 200, "updated": 999}},
        # busy absent -> NOT active
        {"id": "c7", "parentID": "root", "time": {"updated": 999}},
        # busy bool (int subclass) -> NOT active
        {"id": "c8", "parentID": "root",
         "time": {"busy": True, "updated": 999}},
        # updated bool -> NOT active
        {"id": "c9", "parentID": "root",
         "time": {"busy": 200, "updated": True}},
        # non-descendant (id not in the resolved member set) -> skipped
        {"id": "c10", "parentID": "root",
         "time": {"busy": 200, "updated": 999}},
    ]
    members = {"c1", "c2", "c3", "c4", "c5", "c6", "c7", "c8", "c9"}
    out = watcher._active_children(sessions, members, 300)
    assert [c["id"] for c in out] == ["c1"]
    assert out[0]["agent"] is None  # missing agent -> None, never fabricated
    # Unusable inputs yield [] (pure, defensive).
    assert watcher._active_children(sessions, members, None) == []
    assert watcher._active_children(sessions, members, True) == []
    assert watcher._active_children(None, members, 300) == []
    assert watcher._active_children(sessions, None, 300) == []


def test_active_children_terminal_outcome_never_active():
    """13-02 (WAKE-12, SPEC Edge Coverage unclassified/R3): a descendant
    with a terminal `outcome` is NEVER active regardless of its timestamps
    — the outcome check runs before any timestamp comparison."""
    sessions = [
        {"id": "t1", "parentID": "root", "outcome": "succeeded",
         "time": {"busy": 200, "updated": 999}},
        {"id": "t2", "parentID": "root", "outcome": "failed",
         "time": {"busy": 200, "idle": 300, "updated": 999}},
        {"id": "t3", "parentID": "root", "outcome": "interrupted",
         "time": {"busy": 200, "updated": 999}},
    ]
    members = {"t1", "t2", "t3"}
    assert watcher._active_children(sessions, members, 300) == []
    # Locked contract (13-02 <context>): ANY truthy `outcome` excludes the
    # descendant — the outcome check runs before any timestamp comparison,
    # so no outcome value can corroborate activity.
    sessions2 = [{"id": "t4", "parentID": "root", "outcome": "running",
                  "time": {"busy": 200, "updated": 999}}]
    assert watcher._active_children(sessions2, {"t4"}, 300) == []
    # Absent/None outcome keeps the row eligible (busy, no idle, fresh).
    sessions3 = [{"id": "t5", "parentID": "root",
                  "time": {"busy": 200, "updated": 999}}]
    out = watcher._active_children(sessions3, {"t5"}, 300)
    assert [c["id"] for c in out] == ["t5"]


def test_parent_supervising_arm_time_wake(monkeypatch, capsys, watches_dir):
    """13-02 Task 1 tracer (WAKE-12/AC1): arming on a terminal parent that
    still supervises an ACTIVE child (the issue-#9 shape) wakes
    parent_supervising on exit 2 — exactly one line, matched done, rearm
    drop, tree.children carrying the active child, tree.resolved counting
    every descendant, stream never opened, zero POSTs. Records the exact
    serialized wake line to .gsd/tdd-evidence/13-02/
    t1-ac1-WAKE-parent_supervising.txt and re-reads it (AC1 final clause:
    a stale/truncated/reformatted artifact fails the test)."""
    now = int(time.time() * 1000)
    parent = {"id": "ses_a",
              "time": {"created": now - 20000, "busy": now - 10000,
                       "idle": now - 5000},
              "outcome": "succeeded"}
    active_child = {"id": "ses_child_active", "parentID": "ses_a",
                    "agent": "gsd-nyquist-auditor",
                    "time": {"created": now - 8000, "busy": now - 4000,
                             "updated": now - 1000}}
    terminal_child = {"id": "ses_child_done", "parentID": "ses_a",
                      "outcome": "succeeded",
                      "time": {"busy": now - 9000, "idle": now - 8000,
                               "updated": now - 7000}}
    fake = _mock_watcher(monkeypatch, session=parent,
                         sessions=[parent, active_child, terminal_child],
                         forms=[], frames=[])
    code = watcher.main(["--session-id", "ses_a", "--timeout-ms", "5000"])
    out = capsys.readouterr().out
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1, f"expected exactly one stdout line, got {lines!r}"
    assert code in (0, 2, 3), f"exit code outside the frozen set: {code}"
    assert code == 2, "a supervising parent wakes on exit 2 (stale precedent)"
    payload = json.loads(lines[0])
    assert payload["status"] == "parent_supervising"
    assert payload["matched"] == "done"
    assert payload["rearm"] == "drop"
    assert payload["outcome"] == "succeeded"
    assert payload["fired_event"] is None
    assert payload["form_confirmed"] is None
    tree = payload.get("tree") or {}
    children = tree.get("children") or []
    assert children == [{"id": "ses_child_active",
                         "agent": "gsd-nyquist-auditor"}]
    assert tree.get("resolved") == 2, "resolved counts EVERY descendant"
    assert fake.stream_opened is False
    assert fake.posts == [], "classification path is read-only (AF-7)"
    na = payload.get("next_action") or ""
    assert na.strip(), "next_action must be plugin-authored and non-empty"
    low = na.lower()
    assert "re-prompt" in low, "next_action must forbid re-prompting"
    assert "re-arm" in low, "next_action must forbid re-arming"
    # AC1 artifact: record the exact serialized line verbatim, re-read it.
    ev_dir = (Path(__file__).resolve().parents[1]
              / ".gsd" / "tdd-evidence" / "13-02")
    ev_dir.mkdir(parents=True, exist_ok=True)
    ev_path = ev_dir / "t1-ac1-WAKE-parent_supervising.txt"
    ev_path.write_text(lines[0] + "\n", encoding="utf-8")
    recorded = ev_path.read_text(encoding="utf-8")
    rlines = [ln for ln in recorded.splitlines() if ln.strip()]
    assert len(rlines) == 1, "the artifact holds exactly one line"
    d = json.loads(rlines[0])
    assert d["status"] == "parent_supervising"
    assert d["matched"] == "done"
    assert d["rearm"] == "drop"
    assert isinstance(d.get("next_action"), str) and d["next_action"].strip()
    k = (d.get("tree") or {}).get("children") or []
    assert len(k) >= 1
    assert all(isinstance(x, dict) and x.get("id") and "agent" in x
               for x in k)


def _term_wrapper(monkeypatch, fake, terminal_row, sid="ses_a"):
    """Serve ``working`` (fake.session) on the first /session/<sid> fetch and
    ``terminal_row`` from the second on — the arm-time row stays not-done so
    the watch reaches the stream, and the event-site refresh sees the done
    row. Additive wrapper: routing and recorders untouched."""
    orig_get = fake.get
    calls = {"n": 0}

    def _get(path, **kw):
        if path == f"/session/{sid}":
            calls["n"] += 1
            if calls["n"] >= 2:
                return _FakeResp(payload={"data": terminal_row})
        return orig_get(path, **kw)

    monkeypatch.setattr(fake, "get", _get)
    return calls


def test_parent_supervising_in_stream_done(monkeypatch, capsys, watches_dir):
    """13-02 Task 2 (WAKE-12/AC1, OQ1 IN SCOPE): the in-stream DONE_EVENTS
    branch classifies before the plain done — a done event under a parent
    that still supervises an active child wakes parent_supervising on exit 2
    with fired_event set and tree.children non-empty."""
    now = int(time.time() * 1000)
    working = {"id": "ses_a",
               "time": {"created": now - 20000, "busy": now - 10000}}
    terminal = {"id": "ses_a",
                "time": {"created": now - 20000, "busy": now - 10000,
                         "idle": now - 5000},
                "outcome": "succeeded"}
    active_child = {"id": "ses_child_active", "parentID": "ses_a",
                    "agent": "gsd-nyquist-auditor",
                    "time": {"created": now - 8000, "busy": now - 4000,
                             "updated": now - 1000}}
    fake = _mock_watcher(monkeypatch, session=working,
                         sessions=[working, active_child],
                         forms=[], frames=[_done_frame("ses_a")])
    _term_wrapper(monkeypatch, fake, terminal)
    code = watcher.main(["--session-id", "ses_a", "--timeout-ms", "5000"])
    out = capsys.readouterr().out
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1, f"expected exactly one stdout line, got {lines!r}"
    assert code in (0, 2, 3) and code == 2
    payload = json.loads(lines[0])
    assert payload["status"] == "parent_supervising"
    assert payload["matched"] == "done"
    assert payload["rearm"] == "drop"
    assert payload["fired_event"] == "session.execution.succeeded"
    assert payload["outcome"] == "succeeded"
    tree = payload.get("tree") or {}
    children = tree.get("children") or []
    assert children == [{"id": "ses_child_active",
                         "agent": "gsd-nyquist-auditor"}]
    assert fake.stream_opened is True
    assert fake.posts == [], "classification path is read-only (AF-7)"


def test_parent_supervising_sse_close(monkeypatch, capsys, watches_dir):
    """13-02 Task 2 (WAKE-12/AC1): the SSE-close fallback classifies with the
    already-fetched row — a stream that ends with no terminal event under a
    supervising parent wakes parent_supervising on exit 2."""
    now = int(time.time() * 1000)
    working = {"id": "ses_a",
               "time": {"created": now - 20000, "busy": now - 10000}}
    terminal = {"id": "ses_a",
                "time": {"created": now - 20000, "busy": now - 10000,
                         "idle": now - 5000},
                "outcome": "succeeded"}
    active_child = {"id": "ses_child_active", "parentID": "ses_a",
                    "agent": "gsd-nyquist-auditor",
                    "time": {"created": now - 8000, "busy": now - 4000,
                             "updated": now - 1000}}
    fake = _mock_watcher(monkeypatch, session=working,
                         sessions=[working, active_child],
                         forms=[], frames=[])
    _term_wrapper(monkeypatch, fake, terminal)
    code = watcher.main(["--session-id", "ses_a", "--timeout-ms", "5000"])
    out = capsys.readouterr().out
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1, f"expected exactly one stdout line, got {lines!r}"
    assert code in (0, 2, 3) and code == 2
    payload = json.loads(lines[0])
    assert payload["status"] == "parent_supervising"
    assert payload["matched"] == "done"
    assert payload["rearm"] == "drop"
    assert payload["outcome"] == "succeeded"
    assert (payload.get("tree") or {}).get("children"), \
        "tree.children carries the active child on the SSE-close site"
    assert fake.posts == []


def test_parent_supervising_sse_error(monkeypatch, capsys, watches_dir):
    """13-02 Task 2 (WAKE-12/AC1): the SSE-error fallback classifies inside
    the existing inner try — a stream error under a supervising parent wakes
    parent_supervising on exit 2 (never an error exit)."""
    now = int(time.time() * 1000)
    working = {"id": "ses_a",
               "time": {"created": now - 20000, "busy": now - 10000}}
    terminal = {"id": "ses_a",
                "time": {"created": now - 20000, "busy": now - 10000,
                         "idle": now - 5000},
                "outcome": "succeeded"}
    active_child = {"id": "ses_child_active", "parentID": "ses_a",
                    "agent": "gsd-nyquist-auditor",
                    "time": {"created": now - 8000, "busy": now - 4000,
                             "updated": now - 1000}}
    fake = _mock_watcher(monkeypatch, session=working,
                         sessions=[working, active_child],
                         forms=[], frames=[],
                         stream_exc=httpx.ReadTimeout("silent stream"))
    _term_wrapper(monkeypatch, fake, terminal)
    code = watcher.main(["--session-id", "ses_a", "--timeout-ms", "5000"])
    out = capsys.readouterr().out
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1, f"expected exactly one stdout line, got {lines!r}"
    assert code in (0, 2, 3) and code == 2
    payload = json.loads(lines[0])
    assert payload["status"] == "parent_supervising"
    assert payload["matched"] == "done"
    assert payload["rearm"] == "drop"
    assert (payload.get("tree") or {}).get("children")
    assert fake.posts == []


def test_parent_supervising_ac4_no_children_route(monkeypatch, capsys,
                                                  watches_dir):
    """13-02 AC4 (WAKE-12/R4): the classification path never requests
    /session/{id}/children — every GET path recorded on the fake is checked
    (the tree comes from the WAKE-10 GET /session parentID scan)."""
    now = int(time.time() * 1000)
    working = {"id": "ses_a",
               "time": {"created": now - 20000, "busy": now - 10000}}
    terminal = {"id": "ses_a",
                "time": {"created": now - 20000, "busy": now - 10000,
                         "idle": now - 5000},
                "outcome": "succeeded"}
    active_child = {"id": "ses_child_active", "parentID": "ses_a",
                    "agent": "gsd-nyquist-auditor",
                    "time": {"created": now - 8000, "busy": now - 4000,
                             "updated": now - 1000}}
    fake = _mock_watcher(monkeypatch, session=working,
                         sessions=[working, active_child],
                         forms=[], frames=[_done_frame("ses_a")])
    _term_wrapper(monkeypatch, fake, terminal)
    code = watcher.main(["--session-id", "ses_a", "--timeout-ms", "5000"])
    assert code in (0, 2, 3)
    assert fake.get_paths, "the recorder must see the classification GETs"
    assert not any(p.endswith("/children") for p in fake.get_paths), \
        f"/children route requested: {fake.get_paths!r}"
    assert not any("/status" in p for p in fake.get_paths), \
        f"/session/status requested: {fake.get_paths!r}"


def test_parent_supervising_payload_budget_concise(monkeypatch, capsys,
                                                   watches_dir):
    """13-02 Task 3 (WAKE-12/AC6, Pitfall 4): the 12-active-descendant
    supervising wake stays ONE line inside the 1000-char concise budget.
    The children representation carries the PO-decided HARD CAP
    (TREE_CHILDREN_MAX = 5, resolver order, flagged deviation from the OQ3
    "no invented cap" lock — research A2: measured 1444 chars uncapped with
    12 realistic ~30-char children) PLUS the budget-aware tail trim in
    main() (cap 5 alone measured 1038 — over budget — so the trim drops
    children from the tail, >= 1 kept, until the line fits).
    tree.resolved still counts EVERY descendant. MEASURED: 1038 chars at
    the hard cap alone -> the trim drops the tail child -> 970 chars,
    4 children listed (resolver-order prefix), resolved 12
    (.gsd/tdd-evidence/13-02/t3-GREEN.txt)."""
    now = int(time.time() * 1000)
    parent = {"id": "ses_a",
              "time": {"created": now - 20000, "busy": now - 10000,
                       "idle": now - 5000},
              "outcome": "succeeded"}
    # Realistic OpenCode-style ~30-char ids and real gsd roster agent names
    # (12-28 chars) — the worst case the probe measured for the cap.
    roster = ["gsd-executor", "gsd-phase-researcher", "gsd-nyquist-auditor",
              "gsd-plan-review-convergence", "gsd-code-reviewer",
              "gsd-phase-planner", "gsd-doc-writer", "gsd-verifier",
              "gsd-debugger", "gsd-integration-checker", "gsd-triager",
              "gsd-assumptions-analyzer"]
    sessions = [parent]
    for i in range(12):
        sessions.append({
            "id": f"ses_019ad23bc{i:017d}", "parentID": "ses_a",
            "agent": roster[i],
            "time": {"created": now - 9000 + i, "busy": now - 4000,
                     "updated": now - 1000 + i},
        })
    fake = _mock_watcher(monkeypatch, session=parent, sessions=sessions,
                         forms=[], frames=[])
    code = watcher.main(["--session-id", "ses_a", "--timeout-ms", "5000"])
    out = capsys.readouterr().out
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1, f"exactly one line, got {len(lines)}: {lines!r}"
    line = lines[0]
    assert code in (0, 2, 3) and code == 2
    payload = json.loads(line)
    assert payload["status"] == "parent_supervising"
    tree = payload["tree"]
    children = tree["children"]
    resolver = [s["id"] for s in sessions[1:]]
    assert 1 <= len(children) <= 5, \
        f"HARD CAP 5 with >= 1 kept (AC1): got {len(children)}"
    assert [c["id"] for c in children] == resolver[:len(children)], \
        "resolver order kept (prefix of the descendant list)"
    assert all(set(c) == {"id", "agent"} for c in children)
    assert tree["resolved"] == 12, "resolved counts EVERY descendant"
    assert len(line) <= 1000, f"concise budget blown: {len(line)} chars"
    assert fake.posts == [], "classification path is read-only (AF-7)"
    assert not any(p.endswith("/children") for p in fake.get_paths)


def test_parent_last_message_picks_newest_assistant(monkeypatch, watches_dir):
    """13-03 Task 1 unit: `_parent_last_message` returns the NEWEST assistant
    text + id from a newest-first fixture, and (None, None) for an empty list,
    a non-list `data`, and a list without assistant text. The route's `data`
    is flat NEWEST-FIRST — the scan runs front-to-back, never `reversed()`."""
    fake = _mock_watcher(monkeypatch, messages=[
        _message_entry("msg_new", "NEWEST"),
        _message_entry("msg_old", "OLDEST"),
    ])
    assert watcher._parent_last_message(fake, "ses_a") == ("NEWEST", "msg_new")
    # Empty message list -> omission (never fabrication).
    fake_empty = _FakeWatcherClient(messages=[])
    assert watcher._parent_last_message(fake_empty, "ses_a") == (None, None)
    # Non-list `data` -> omission.
    fake_nolist = _FakeWatcherClient(messages="not-a-list")
    assert watcher._parent_last_message(fake_nolist, "ses_a") == (None, None)
    # No assistant text anywhere -> omission.
    fake_noa = _FakeWatcherClient(messages=[
        _message_entry("msg_u", "hello", entry_type="user")])
    assert watcher._parent_last_message(fake_noa, "ses_a") == (None, None)


def test_parent_last_message_enrichment_arm_time(monkeypatch, capsys,
                                                 watches_dir):
    """13-03 Task 1 tracer (WAKE-12/AC2, issue-#9 shape): arming on a terminal
    parent with an active child emits ONE `parent_supervising` line carrying
    `parent_last_message` (the newest assistant text, starting with
    `**Nyquist auditor en cours**`) and `parent_last_message_id`, fetched from
    `GET /session/ses_a/message?order=desc` — zero POSTs, stream never opened.
    MEASURED serialized length of the one-line wake: 887 chars (inside the
    1000-char concise budget with the enrichment riding)."""
    now = int(time.time() * 1000)
    parent = {"id": "ses_a",
              "time": {"created": now - 20000, "busy": now - 10000,
                       "idle": now - 5000},
              "outcome": "succeeded"}
    active_child = {"id": "ses_child_active", "parentID": "ses_a",
                    "agent": "gsd-nyquist-auditor",
                    "time": {"created": now - 8000, "busy": now - 4000,
                             "updated": now - 1000}}
    fake = _mock_watcher(
        monkeypatch, session=parent,
        sessions=[parent, active_child],
        forms=[], frames=[],
        messages=[
            _message_entry("msg_2",
                           "**Nyquist auditor en cours** — phase 12 wave 2 "
                           "verification, no re-prompt needed."),
            _message_entry("msg_1", "older handoff text"),
        ])
    code = watcher.main(["--session-id", "ses_a", "--timeout-ms", "5000"])
    out = capsys.readouterr().out
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1, f"expected exactly one stdout line, got {lines!r}"
    assert code in (0, 2, 3) and code == 2
    payload = json.loads(lines[0])
    assert payload["status"] == "parent_supervising"
    assert (payload.get("tree") or {}).get("children"), \
        "tree.children still rides (13-02 classification untouched)"
    assert payload["parent_last_message"].startswith("**Nyquist auditor en cours**")
    assert payload["parent_last_message_id"] == "msg_2"
    # The enrichment source is the pinned route, fetched exactly once, and the
    # /message branch is matched BEFORE the generic /session/<id> fallback
    # (a session payload could never masquerade as message data).
    assert fake.message_requests == ["/session/ses_a/message?order=desc"]
    assert fake.message_attempts == 1
    assert fake.posts == [], "enrichment path is read-only (AF-7)"
    assert fake.stream_opened is False


def test_parent_last_message_order_desc_newest_wins(monkeypatch, watches_dir):
    """13-03 Task 2 (SPEC R2/AC2): the newest assistant entry wins from the
    flat newest-first `data` — a front-to-back scan, never `reversed()`
    semantics — and the recorded request path pins `?order=desc` (ROADMAP
    SC2). A fixture that would only pass under an oldest-first scan fails."""
    fake = _FakeWatcherClient(messages=[
        _message_entry("msg_new", "NEWEST"),
        _message_entry("msg_old", "OLDEST"),
    ])
    text, message_id = watcher._parent_last_message(fake, "ses_a")
    assert text == "NEWEST"
    assert message_id == "msg_new"
    assert fake.message_requests == ["/session/ses_a/message?order=desc"], \
        "the ?order=desc pin must be observable on the request path"


def test_parent_last_message_code_points_not_bytes(monkeypatch, watches_dir):
    """13-03 Task 2 (AC2, SPEC Edge Coverage encoding/R2): the 600-character
    cap is measured in CODE POINTS (Python `str` length), never UTF-8 bytes —
    a multibyte fixture longer than 600 code points yields exactly 600 code
    points while its UTF-8 encoding exceeds 600 bytes."""
    text700 = "\u00e9" * 700  # 700 code points, 1400 UTF-8 bytes
    assert len(text700.encode("utf-8")) > 600
    fake = _FakeWatcherClient(messages=[_message_entry("msg_mb", text700)])
    text, message_id = watcher._parent_last_message(fake, "ses_a")
    assert text is not None
    assert len(text) == 600, "code-point cap: len(str), not bytes"
    assert len(text.encode("utf-8")) > 600, "the cap must NOT be byte-based"
    assert message_id == "msg_mb"


def test_parent_last_message_strips_crlf(monkeypatch, watches_dir):
    """13-03 Task 2 (AC2, single-line JSON contract): a text containing
    \\r\\n and \\n serializes with no \\r/\\n anywhere in the single line —
    CR/LF are replaced with spaces before the cap."""
    fake = _FakeWatcherClient(messages=[
        _message_entry("msg_nl", "line1\r\nline2\nline3\rline4")])
    text, _ = watcher._parent_last_message(fake, "ses_a")
    assert text is not None
    assert "\r" not in text and "\n" not in text
    assert text == "line1  line2 line3 line4"


def test_parent_last_message_skips_idle_and_reasoning(monkeypatch, watches_dir):
    """13-03 Task 2 (SPEC R2 skip rules): a synthetic `type: idle` entry, an
    assistant entry whose only parts are `type: reasoning`, and an assistant
    entry without `content[]` all contribute nothing; the newest assistant
    entry that HAS a `type:text` part wins (newest-first fixture)."""
    fake = _FakeWatcherClient(messages=[
        {"id": "msg_idle", "type": "idle", "content": []},
        {"id": "msg_reason", "type": "assistant",
         "content": [{"type": "reasoning", "text": "hidden thought"}]},
        {"id": "msg_nocontent", "type": "assistant"},
        {"id": "msg_tool", "type": "assistant",
         "content": [{"type": "tool", "text": "tool output"}]},
        _message_entry("msg_real", "the real handoff"),
    ])
    text, message_id = watcher._parent_last_message(fake, "ses_a")
    assert text == "the real handoff"
    assert message_id == "msg_real"


def test_parent_last_message_in_stream_done(monkeypatch, capsys, watches_dir):
    """13-03 Task 2 (WAKE-12 site 2 of 4): the in-stream DONE_EVENTS wake
    carries `parent_last_message`. The arm row stays NON-terminal
    (`time.created`+`busy`, no idle) so arm time cannot wake; the DONE frame
    is the done signal and the event-site refresh sees the terminal row
    (_term_wrapper — the established 13-02 in-stream shape), so classification
    comes from the active child. Exit 2, one line, parent_supervising."""
    now = int(time.time() * 1000)
    working = {"id": "ses_a",
               "time": {"created": now - 20000, "busy": now - 10000}}
    terminal = {"id": "ses_a",
                "time": {"created": now - 20000, "busy": now - 10000,
                         "idle": now - 5000},
                "outcome": "succeeded"}
    active_child = {"id": "ses_child_active", "parentID": "ses_a",
                    "agent": "gsd-nyquist-auditor",
                    "time": {"created": now - 8000, "busy": now - 4000,
                             "updated": now - 1000}}
    fake = _mock_watcher(
        monkeypatch, session=working, sessions=[working, active_child],
        forms=[], frames=[_done_frame("ses_a")],
        messages=[_message_entry("msg_9", "handoff before going idle")])
    _term_wrapper(monkeypatch, fake, terminal)
    code = watcher.main(["--session-id", "ses_a", "--timeout-ms", "5000"])
    out = capsys.readouterr().out
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1, f"expected exactly one stdout line, got {lines!r}"
    assert code in (0, 2, 3) and code == 2
    payload = json.loads(lines[0])
    assert payload["status"] == "parent_supervising"
    assert payload["fired_event"] == "session.execution.succeeded"
    assert payload["parent_last_message"] == "handoff before going idle"
    assert payload["parent_last_message_id"] == "msg_9"
    assert fake.posts == [], "enrichment path is read-only (AF-7)"


def test_parent_supervising_message_budget_minimal(monkeypatch, capsys,
                                                    watches_dir):
    """13-03 Task 2 (WAKE-12/AC6): a MINIMAL supervising wake (one active
    child, ~40-code-point message) is ONE line of at most 1000 characters —
    the gateway's concise display budget with the enrichment riding."""
    now = int(time.time() * 1000)
    parent = {"id": "ses_a",
              "time": {"created": now - 20000, "busy": now - 10000,
                       "idle": now - 5000},
              "outcome": "succeeded"}
    active_child = {"id": "ses_child_active", "parentID": "ses_a",
                    "agent": "gsd-executor",
                    "time": {"created": now - 8000, "busy": now - 4000,
                             "updated": now - 1000}}
    msg = "Auditor run complete, phase 13 wave 2 green."  # ~40 code points
    fake = _mock_watcher(
        monkeypatch, session=parent, sessions=[parent, active_child],
        forms=[], frames=[], messages=[_message_entry("msg_b1", msg)])
    code = watcher.main(["--session-id", "ses_a", "--timeout-ms", "5000"])
    out = capsys.readouterr().out
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1, f"exactly one line, got {len(lines)}: {lines!r}"
    assert len(lines[0]) <= 1000, f"concise budget blown: {len(lines[0])} chars"
    assert code in (0, 2, 3) and code == 2
    payload = json.loads(lines[0])
    assert payload["status"] == "parent_supervising"
    assert payload["parent_last_message"] == msg
    assert fake.posts == []


def test_parent_supervising_message_budget_measured(monkeypatch, capsys,
                                                     watches_dir):
    """13-03 Task 2 (WAKE-12/AC6, measured wake): 12 descendants of which 1
    active + a locked 600-code-point message -> ONE parseable line whose
    measured length is recorded below, with the enrichment keys AFTER the
    contractual ten and after `tree`.

    WHY order + single-line and NOT total <= 1000: a locked 600-code-point
    message alone exceeds the gateway's 1000-char concise display budget, so
    the contractual guarantee is that a prefix truncation can never eat a
    contractual key — enrichment rides after `tree`, and the 13-02 budget-aware
    tail trim still bounds `tree.children` (>= 1 kept). MEASURED total length
    of this fixture's wake line: 1410 chars (exit 2, one parseable line)."""
    now = int(time.time() * 1000)
    parent = {"id": "ses_a",
              "time": {"created": now - 20000, "busy": now - 10000,
                       "idle": now - 5000},
              "outcome": "succeeded"}
    roster = ["gsd-executor", "gsd-phase-researcher", "gsd-nyquist-auditor",
              "gsd-plan-review-convergence", "gsd-code-reviewer",
              "gsd-phase-planner", "gsd-doc-writer", "gsd-verifier",
              "gsd-debugger", "gsd-integration-checker", "gsd-triager",
              "gsd-assumptions-analyzer"]
    sessions = [parent]
    for i in range(12):
        entry = {"id": f"ses_019ad23bc{i:017d}", "parentID": "ses_a",
                 "agent": roster[i],
                 "time": {"created": now - 9000 + i, "busy": now - 4000,
                          "updated": now - 1000 + i}}
        if i > 0:  # only the FIRST descendant stays active; the rest terminal
            entry["outcome"] = "succeeded"
            entry["time"]["idle"] = now - 500
        sessions.append(entry)
    msg600 = ("Nyquist auditor final report: all phase 12 checks green, "
              "no regressions found. " + "x" * 600)[:600]
    assert len(msg600) == 600
    fake = _mock_watcher(
        monkeypatch, session=parent, sessions=sessions, forms=[], frames=[],
        messages=[_message_entry("msg_m1", msg600)])
    code = watcher.main(["--session-id", "ses_a", "--timeout-ms", "5000"])
    out = capsys.readouterr().out
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1, f"exactly one line, got {len(lines)}: {lines!r}"
    line = lines[0]
    assert code in (0, 2, 3) and code == 2
    payload = json.loads(line)  # one parseable line
    assert payload["status"] == "parent_supervising"
    assert len(payload["parent_last_message"]) <= 600
    assert payload["parent_last_message_id"] == "msg_m1"
    tree = payload.get("tree")
    assert tree, "tree still rides on the measured wake"
    assert tree["resolved"] == 12
    assert len(line) == len(line.strip()) and "\n" not in line
    # Enrichment keys sit AFTER the contractual ten and after `tree` — a
    # prefix truncation can never eat a contractual key.
    assert line.index('"next_action":') < line.index('"parent_last_message":')
    assert line.index('"tree":') < line.index('"parent_last_message":')
    assert fake.posts == []


def _supervising_arm_fixture(monkeypatch, **kw):
    """The issue-#9 arm-time supervising fixture with the given extras."""
    now = int(time.time() * 1000)
    parent = {"id": "ses_a",
              "time": {"created": now - 20000, "busy": now - 10000,
                       "idle": now - 5000},
              "outcome": "succeeded"}
    active_child = {"id": "ses_child_active", "parentID": "ses_a",
                    "agent": "gsd-nyquist-auditor",
                    "time": {"created": now - 8000, "busy": now - 4000,
                             "updated": now - 1000}}
    return _mock_watcher(monkeypatch, session=parent,
                         sessions=[parent, active_child],
                         forms=[], frames=[], **kw)


def _assert_omitted_one_wake(capsys, fake, code):
    """AC5/D-06 omission contract: BOTH enrichment keys ABSENT (key absence,
    not null), status/tree unchanged, exactly one line, exit 2, zero POSTs."""
    out = capsys.readouterr().out
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1, f"exactly one line, got {len(lines)}: {lines!r}"
    assert code in (0, 2, 3) and code == 2
    payload = json.loads(lines[0])
    assert payload["status"] == "parent_supervising"
    assert "tree" in payload
    assert "parent_last_message" not in payload, "enrichment must OMIT, never fabricate"
    assert "parent_last_message_id" not in payload
    assert fake.posts == [], "enrichment path is read-only (AF-7)"
    return payload


def test_parent_last_message_missing_text_omits(monkeypatch, capsys,
                                                 watches_dir):
    """13-03 Task 3 (AC5, SPEC Edge Coverage empty/R2): an EMPTY message list
    omits both enrichment fields entirely and still emits the wake — the
    omission is key absence, never a null/empty field."""
    fake = _supervising_arm_fixture(monkeypatch, messages=[])
    code = watcher.main(["--session-id", "ses_a", "--timeout-ms", "5000"])
    _assert_omitted_one_wake(capsys, fake, code)
    assert fake.message_attempts == 1, "the route was consulted, then omitted"


def test_ac5_enrichment_failure_omits(monkeypatch, capsys, watches_dir):
    """13-03 Task 3 (AC5/D-06, T-13-05): a forced /message failure (raise at
    GET) omits both fields; the wake is unchanged — same status, same tree,
    same exit code, exactly once, zero POSTs."""
    fake = _supervising_arm_fixture(
        monkeypatch, messages_exc=RuntimeError("message route down"))
    code = watcher.main(["--session-id", "ses_a", "--timeout-ms", "5000"])
    _assert_omitted_one_wake(capsys, fake, code)


def test_ac5_malformed_data_omits(monkeypatch, capsys, watches_dir):
    """13-03 Task 3 (AC5, SPEC Edge Coverage concurrency/R2): every malformed
    shape omits both fields with one unchanged wake — non-list `data`, an
    entry whose `content` is not a list, and an entry without `content[]`."""
    malformed = [
        "not-a-list",
        [{"type": "assistant", "content": "nope"}],
        [{"type": "assistant"}],
    ]
    for body in malformed:
        fake = _supervising_arm_fixture(monkeypatch, messages=body)
        code = watcher.main(["--session-id", "ses_a", "--timeout-ms", "5000"])
        _assert_omitted_one_wake(capsys, fake, code)


def test_parent_last_message_transport_failure_omits(monkeypatch, capsys,
                                                      watches_dir):
    """13-03 Task 3 (AC5, D-06): a non-2xx transport (messages_status=500, so
    raise_for_status raises in the caller) omits both fields with exit 2 —
    the wake itself is unchanged."""
    fake = _supervising_arm_fixture(monkeypatch, messages_status=500)
    code = watcher.main(["--session-id", "ses_a", "--timeout-ms", "5000"])
    _assert_omitted_one_wake(capsys, fake, code)


def test_parent_last_message_invalid_id_never_raises(monkeypatch, watches_dir):
    """13-03 Task 3 (T-13-07 totality): `_parent_last_message` returns
    (None, None) and never propagates for an invalid id (no client call at
    all), a client whose `get` raises, and a response whose `json()` raises."""
    # Invalid ids: the guard fires BEFORE interpolation — no client call.
    for bad_id in ("../etc", "ses a", "ses/a", "", None, 123):
        fake = _FakeWatcherClient(messages=[_message_entry("msg_x", "text")])
        assert watcher._parent_last_message(fake, bad_id) == (None, None)
        assert fake.message_attempts == 0, \
            f"invalid id {bad_id!r} must never reach the client"

    class _RaisingGet:
        def get(self, path, **kw):
            raise RuntimeError("transport down")

    assert watcher._parent_last_message(_RaisingGet(), "ses_a") == (None, None)

    class _BadJsonResp:
        status_code = 200

        def raise_for_status(self):
            return None

        def json(self):
            raise ValueError("unparseable body")

    class _BadJsonClient:
        def get(self, path, **kw):
            return _BadJsonResp()

    assert watcher._parent_last_message(_BadJsonClient(), "ses_a") == (None, None)


def test_arm_already_blocked_exits_0(monkeypatch, capsys, watches_dir):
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


def test_w13_reprompt_stale_idle_no_false_wake(monkeypatch, capsys, watches_dir):
    """W13-2 (WAKE-13, issue #5 comment 4517): a re-prompted working
    session whose ``idle`` predates the new ``busy`` must NOT arm as
    already-done. The watcher opens the SSE stream instead and exits 2
    (timeout) — no ``already in target state`` false wake.
    """
    monkeypatch.setattr(tools, "_probe_session_exists", lambda sid: "inconclusive")
    armed = json.loads(tools.watch_session({"session_id": "ses_a",
                                            "timeout_ms": 1000}))
    fake = _mock_watcher(
        monkeypatch,
        session={"id": "ses_a", "time": {"created": 100, "busy": 500,
                                         "idle": 300}},
        forms=[],
        frames=[],
    )
    code = watcher.main(armed["command"][3:])
    out = capsys.readouterr().out
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1, f"expected exactly one stdout line, got {lines!r}"
    payload = json.loads(lines[0])
    assert code == 2, f"stale idle must not wake; expect exit 2 (timeout), got {code}"
    assert payload["status"] == "timeout"
    assert payload["detail"] != "already in target state", \
        "stale pre-re-prompt idle produced a false already-done wake (issue #5)"
    assert fake.stream_opened is True, \
        "arm-time path must open the SSE stream, not classify done"


def test_w13_arm_after_prompt_matches_new_completion(monkeypatch, capsys, watches_dir):
    """W13-3 (WAKE-13): after the re-prompt, a NEW terminal event still
    wakes ``done`` exactly once — the stale pre-re-prompt state never
    fires. Same stale session fixture as W13-2, plus one
    session.execution.succeeded frame.
    """
    monkeypatch.setattr(tools, "_probe_session_exists", lambda sid: "inconclusive")
    armed = json.loads(tools.watch_session({"session_id": "ses_a",
                                            "timeout_ms": 1000}))
    _mock_watcher(
        monkeypatch,
        session={"id": "ses_a", "time": {"created": 100, "busy": 500,
                                         "idle": 300}},
        frames=[_done_frame("ses_a")],
    )
    code = watcher.main(armed["command"][3:])
    out = capsys.readouterr().out
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1, f"expected exactly one stdout line, got {lines!r}"
    payload = json.loads(lines[0])
    assert code == 0
    assert payload["status"] == "done"
    assert payload["fired_event"] == "session.execution.succeeded"
    assert payload["detail"] != "already in target state", \
        "the wake must come from the NEW completion, not the stale arm state"


def test_form_check_error_unconfirmed(monkeypatch, capsys, watches_dir):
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


def test_quiet_stream_deadline(monkeypatch, capsys, watches_dir):
    """09-02-03 (WAKE-02, Pitfall 2 / T-9-06): a quiet (heartbeat-only) or
    silent stream exits 2 at the budget, never 3 early. The read timeout sits
    above the verified 15 s heartbeat tick, and the deadline is enforced both
    per line (before comment/blank skip) and on the exception path. 300 ms
    budgets keep the whole test under a few seconds.
    """
    # (0) The SSE read timeout must exceed the 15 s heartbeat tick, or every
    #     quiet window aborts the read (the churn this fixes).
    assert watcher.SSE_READ_TIMEOUT_S > 15.0, \
        f"read timeout {watcher.SSE_READ_TIMEOUT_S} <= 15 s heartbeat tick"

    # (1) Quiet stream: comment-only heartbeats, no terminal event.
    _mock_watcher(monkeypatch, raw_lines=[": heartbeat", ": heartbeat"])
    code = watcher.main(["--session-id", "ses_a", "--timeout-ms", "300"])
    out = capsys.readouterr().out
    assert code == 2, f"quiet stream must exit 2 (timeout), got {code}"
    assert code != 3, "quiet stream must NOT exit 3 (error) before the budget"
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1, f"expected exactly one stdout line, got {lines!r}"
    payload = json.loads(lines[0])
    assert payload["status"] == "timeout"
    assert payload["rearm"] == "drop"

    # (2) Silent stream: the stream raises ReadTimeout on every open.
    _mock_watcher(monkeypatch, stream_exc=httpx.ReadTimeout("silent stream"))
    code = watcher.main(["--session-id", "ses_a", "--timeout-ms", "300"])
    out = capsys.readouterr().out
    assert code == 2, f"silent stream must exit 2 (timeout), got {code}"
    assert code != 3, "silent stream must NOT exit 3 (error) before the budget"
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1, f"expected exactly one stdout line, got {lines!r}"
    assert json.loads(lines[0])["status"] == "timeout"

    # (3) Per-line deadline check: a deadline already in the past raises
    #     _DeadlineReached BEFORE the valid event on the next line is yielded.
    fake = _FakeWatcherClient(
        raw_lines=[": heartbeat",
                   "data: " + json.dumps(_done_frame("ses_a"))])
    past_deadline = time.monotonic() - 1.0
    with pytest.raises(watcher._DeadlineReached):
        list(watcher._iter_sse(fake, ["session.execution.succeeded"],
                               deadline=past_deadline))


def test_exit_payload_matrix(monkeypatch, capsys, watches_dir):
    """09-02-03 (WAKE-02): every exit code (0 done, 0 blocked, 2 timeout,
    3 error) prints exactly one line of valid JSON carrying the six
    contractual keys (status, matched, session_id, until, rearm, next_action)
    and a rearm value from the locked enum {re-arm-fresh, drop}.
    """
    contract_keys = {"status", "matched", "session_id", "until", "rearm",
                     "next_action"}
    rearm_enum = {"re-arm-fresh", "drop"}

    def _one_line_payload():
        out = capsys.readouterr().out
        lines = [ln for ln in out.splitlines() if ln.strip()]
        assert len(lines) == 1, f"expected exactly one stdout line, got {lines!r}"
        payload = json.loads(lines[0])  # valid JSON or fail
        assert contract_keys <= set(payload), \
            f"missing contract keys: {contract_keys - set(payload)}"
        assert payload["rearm"] in rearm_enum, \
            f"rearm {payload['rearm']!r} not in {rearm_enum}"
        return payload

    # (1) exit 0 matched done — in-stream done event.
    _mock_watcher(monkeypatch, frames=[_done_frame("ses_a")])
    assert watcher.main(["--session-id", "ses_a", "--watch-id", "watch-m1",
                         "--timeout-ms", "2000"]) == 0
    assert _one_line_payload()["status"] == "done"

    # (2) exit 0 matched blocked — in-stream form.created (data.form.sessionID).
    _mock_watcher(monkeypatch, frames=[_form_created_frame("ses_a")])
    assert watcher.main(["--session-id", "ses_a", "--watch-id", "watch-m2",
                         "--timeout-ms", "2000"]) == 0
    assert _one_line_payload()["status"] == "blocked"

    # (3) exit 2 timeout — heartbeat-only quiet stream, 300 ms budget.
    _mock_watcher(monkeypatch, raw_lines=[": heartbeat", ": heartbeat"])
    assert watcher.main(["--session-id", "ses_a", "--watch-id", "watch-m3",
                         "--timeout-ms", "300"]) == 2
    assert _one_line_payload()["status"] == "timeout"

    # (4) exit 3 error — the session GET raises at arm time (unreachable).
    _mock_watcher(monkeypatch,
                  session_exc=httpx.ReadTimeout("session unreachable"))
    assert watcher.main(["--session-id", "ses_a", "--watch-id", "watch-m4",
                         "--timeout-ms", "2000"]) == 3
    assert _one_line_payload()["status"] == "error"


# --- WAKE-05 loop mode: bounded one-arc-per-watch ---------------------------------


def test_loop_one_wake_arc(monkeypatch, capsys, watches_dir):
    """WAKE-05/D-06: one form.created→form.replied→succeeded arc = ONE done
    wake: exit 0, exactly one stdout line, status done, fired_event the
    succeeded event, rearm drop, and the additive arc keys (blocked_reached
    true, last_status working, loop_through_blocked true). The SSE filter
    subscribes the three resolution types (repeated params, all in the frozen
    fixture enum); form_confirmed resets to None on resolution."""
    frames = [
        {"id": "evt_0", "created": 1796666806900, "type": "message.part.updated",
         "data": {"sessionID": "ses_a"}},
        _form_created_frame("ses_a"),
        {"id": "evt_3", "created": 1796666807100, "type": "form.replied",
         "data": {"sessionID": "ses_a", "formID": "form_1"}},
        _done_frame("ses_a", created=1796666807200),
    ]
    fake = _mock_watcher(monkeypatch, frames=frames)
    fixture = set(_fixture()["types"])

    code = watcher.main(["--session-id", "ses_a", "--until", "done,blocked",
                         "--timeout-ms", "5000", "--loop-through-blocked"])
    out = capsys.readouterr().out
    assert code == 0
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1, f"expected exactly one stdout line, got {lines!r}"
    payload = json.loads(lines[0])
    assert payload["status"] == "done"
    assert payload["matched"] == "done"
    assert payload["fired_event"] == "session.execution.succeeded"
    assert payload["outcome"] == "succeeded"
    assert payload["rearm"] == "drop"
    assert payload["session_id"] == "ses_a"
    # Additive arc enrichment (D-04), after the contractual key set.
    assert payload["loop_through_blocked"] is True
    assert payload["blocked_reached"] is True
    assert payload["last_status"] == "working"  # form.replied cleared it
    assert payload["form_confirmed"] is None
    # Wire format: repeated ("types", t) params incl. the resolution types.
    params = fake.last_params
    assert params is not None and isinstance(params, list)
    subscribed = {v for k, v in params if k == "types"}
    assert {"form.replied", "form.cancelled", "permission.replied"} <= subscribed
    assert {"form.created", "permission.asked", "session.execution.succeeded"} <= subscribed
    assert subscribed <= fixture, f"phantoms in loop subscription: {subscribed - fixture}"
    assert fake.stream_opened is True


def test_watch_session_loop_flag_reaches_argv(monkeypatch):
    """tools.watch_session (WAKE-05/D-02): loop flag true → done appended to
    until, --loop-through-blocked in argv after the --timeout-ms value, armed
    echo; default call → flag false/absent; herdr + flag → the exact rejection
    detail as the FIRST statement of the herdr branch (no probes, no herdr
    needed on the host)."""
    monkeypatch.setattr(tools, "_probe_session_exists", lambda sid: "inconclusive")

    def _no_spawn(*a, **kw):
        raise AssertionError("opencode mode must not spawn a process")

    monkeypatch.setattr(tools.subprocess, "Popen", _no_spawn)

    out = json.loads(tools.watch_session(
        {"session_id": "ses_a", "loop_through_blocked": True}))
    assert out["status"] == "armed"
    assert out["loop_through_blocked"] is True
    assert "done" in out["until"]  # loop mode always ends at done
    cmd = out["command"]
    assert "--loop-through-blocked" in cmd
    assert cmd[cmd.index("--timeout-ms") + 1] == str(out["timeout_ms"])

    out_default = json.loads(tools.watch_session({"session_id": "ses_a"}))
    assert out_default["status"] == "armed"
    assert out_default["loop_through_blocked"] is False
    assert "--loop-through-blocked" not in out_default["command"]

    out_herdr = json.loads(tools.watch_session(
        {"agent_name": "alpha", "watch_mode": "herdr", "loop_through_blocked": True}))
    assert out_herdr["status"] == "error"
    assert out_herdr["detail"] == \
        "loop_through_blocked is only supported in watch_mode='opencode'"


def test_tree_flag_threaded_from_watch_session(monkeypatch):
    """10-03 (WAKE-10): watch_session(tree=true) threads --tree into argv
    exactly once BETWEEN --watch-id and --until and echoes tree: true on the
    armed return; the default call carries neither. No child event is needed —
    this pins the tool-level wiring, the watcher side is pinned in
    tests/test_tree_watch.py."""
    monkeypatch.setattr(tools, "_probe_session_exists", lambda sid: "inconclusive")

    def _no_spawn(*a, **kw):
        raise AssertionError("opencode mode must not spawn a process")

    monkeypatch.setattr(tools.subprocess, "Popen", _no_spawn)

    out = json.loads(tools.watch_session({"session_id": "ses_a", "tree": True}))
    assert out["status"] == "armed"
    assert out["tree"] is True
    cmd = out["command"]
    assert cmd.count("--tree") == 1
    assert cmd.index("--watch-id") < cmd.index("--tree") < cmd.index("--until")

    out_default = json.loads(tools.watch_session({"session_id": "ses_a"}))
    assert out_default["status"] == "armed"
    assert out_default["tree"] is False
    assert "--tree" not in out_default["command"]


def test_tree_rejected_in_herdr_mode(monkeypatch):
    """10-03 (WAKE-10): the tree closure is resolved from the OpenCode session
    list (GET /session), which herdr `agent wait` has no equivalent of — so
    herdr mode rejects the flag inside the deterministic first-statements
    block, before any agent_name/PATH/reachability probe, and builds no
    herdr command."""
    def _no_spawn(*a, **kw):
        raise AssertionError("herdr must not be spawned")

    monkeypatch.setattr(tools.subprocess, "Popen", _no_spawn)
    monkeypatch.setattr(tools, "_herdr_reachable", lambda *a, **kw: (True, "ok"))
    monkeypatch.setattr(tools.shutil, "which", lambda name: "/usr/bin/herdr")

    out = json.loads(tools.watch_session(
        {"session_id": "ses_a", "watch_mode": "herdr", "tree": True}))
    assert out["status"] == "error"
    assert out["detail"] == "tree is only supported in watch_mode='opencode'"
    assert "command" not in out


def test_loop_midarc_timeout_drop(monkeypatch, capsys, watches_dir):
    """09-05-02 (WAKE-05/D-05/D-06): a blocked-then-quiet arc ends at the
    SINGLE global budget with exit 2 (never 3), exactly one stdout line,
    truthful arc state (blocked_reached true, last_status blocked,
    form_confirmed true), the mid-arc detail, rearm drop, and the
    inspect-before-deciding next_action — no wake, no auto re-arm."""
    _mock_watcher(
        monkeypatch,
        raw_lines=["data: " + json.dumps(_form_created_frame("ses_a")),
                   ": heartbeat", ": heartbeat"],
    )
    code = watcher.main(["--session-id", "ses_a", "--until", "done,blocked",
                         "--timeout-ms", "300", "--loop-through-blocked"])
    out = capsys.readouterr().out
    assert code == 2, f"mid-arc timeout must exit 2, got {code}"
    assert code != 3, "mid-arc timeout must NOT exit 3 (error)"
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1, f"expected exactly one stdout line, got {lines!r}"
    payload = json.loads(lines[0])
    assert payload["status"] == "timeout"
    assert payload["matched"] is None
    assert payload["fired_event"] is None
    assert payload["blocked_reached"] is True
    assert payload["last_status"] == "blocked"
    assert payload["form_confirmed"] is True
    assert payload["detail"] == "global timeout mid-arc"
    assert payload["rearm"] == "drop"
    assert payload["loop_through_blocked"] is True
    assert payload["next_action"] == watcher._NEXT_ACTION_MIDARC_TIMEOUT


def test_loop_arm_blocked_resolution_fallback(monkeypatch, capsys, watches_dir):
    """09-05-02 (WAKE-05/D-08): arming on an already-blocked session ENTERS
    the arc instead of waking — the API form-poll fallback waits until the
    form list is confirmed empty (non-empty for the arm-time check AND the
    first poll, then empty), then the watcher listens for done and exits 0
    with exactly one line. No blocked wake is ever printed; the form
    endpoint is requested at least 3 times (arm-time check + ≥2 polls).
    Read-only throughout: the watcher never answers the form (AF-7)."""
    fake = _mock_watcher(
        monkeypatch,
        session={"id": "ses_a", "time": {"created": 1}},  # not done
        forms_fn=lambda n: ([{"id": "frm_1", "sessionID": "ses_a", "title": "t",
                              "fields": []}] if n <= 2 else []),
        frames=[_done_frame("ses_a")],
    )
    code = watcher.main(["--session-id", "ses_a", "--until", "done,blocked",
                         "--timeout-ms", "5000", "--loop-through-blocked"])
    out = capsys.readouterr().out
    assert code == 0
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1, f"expected exactly one stdout line, got {lines!r}"
    payload = json.loads(lines[0])
    # No blocked wake preceded the done wake: the only line is the done one.
    assert payload["status"] == "done", "no blocked wake may precede done"
    assert payload["matched"] == "done"
    assert payload["fired_event"] == "session.execution.succeeded"
    assert payload["blocked_reached"] is True
    assert payload["last_status"] == "working"  # poll resolved the form
    assert payload["form_confirmed"] is None
    assert payload["rearm"] == "drop"
    assert payload["loop_through_blocked"] is True
    assert fake.form_attempts >= 3, \
        f"expected >=3 form GETs (arm check + >=2 polls), got {fake.form_attempts}"


def test_loop_default_off_unchanged(monkeypatch, capsys, watches_dir):
    """09-05-03 (WAKE-05/D-02/D-04): the default-OFF contract — without the
    flag a form.created frame wakes immediately (blocked, re-arm-fresh,
    form_confirmed true) with the EXACT 09-02 payload: no blocked_reached /
    last_status keys and loop_through_blocked not true. Also pins the
    subscription sets: the default set is disjoint from RESOLUTION_EVENTS and
    equal to 09-01's list; the loop set adds exactly the resolution events;
    every member exists in the v2.4.5 fixture enum."""
    _mock_watcher(
        monkeypatch,
        session={"id": "ses_a", "time": {"created": 1}},  # not done at arm time
        raw_lines=["data: " + json.dumps(_form_created_frame("ses_a"))],
    )
    code = watcher.main(["--session-id", "ses_a", "--until", "done,blocked",
                         "--timeout-ms", "2000"])
    out = capsys.readouterr().out
    assert code == 0
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1, f"expected exactly one stdout line, got {lines!r}"
    payload = json.loads(lines[0])
    assert payload["status"] == "blocked"
    assert payload["rearm"] == "re-arm-fresh"
    assert payload["form_confirmed"] is True
    assert "blocked_reached" not in payload
    assert "last_status" not in payload
    assert payload.get("loop_through_blocked") is not True
    # Subscription-set contracts (09-01 wire format preserved).
    fixture = set(_fixture()["types"])
    default_types = set(watcher._subscription_types())
    loop_types = set(watcher._subscription_types(True))
    assert set(watcher.RESOLUTION_EVENTS).isdisjoint(default_types)
    assert set(watcher.RESOLUTION_EVENTS) <= loop_types
    assert loop_types - default_types == set(watcher.RESOLUTION_EVENTS)
    assert set(default_types) <= fixture
    assert set(loop_types) <= fixture


# --- 09-04 WAKE-04/WAKE-06: re-arm guidance + payload contract --------------


def test_rearm_guidance(monkeypatch, capsys, watches_dir):
    """09-04-01 (WAKE-04): the armed return tells the caller how to read its
    wake — default arm carries rearm 're-arm-fresh', loop mode 'drop' — and
    the done wake of that armed watch answers drop + do-not-re-arm, so the
    armed guidance and the resulting wake agree and a blind re-arm on a done
    session is explicitly countermanded (research Pitfall 5). Opencode mode
    spawns nothing (Popen raises if called; pid None)."""
    monkeypatch.setattr(tools, "_probe_session_exists", lambda sid: "inconclusive")

    def _no_spawn(*a, **kw):
        raise AssertionError("opencode mode must not spawn a process")

    monkeypatch.setattr(tools.subprocess, "Popen", _no_spawn)

    # (1) Default arm: re-arm-fresh guidance naming both wake outcomes.
    armed = json.loads(tools.watch_session({"session_id": "ses_a"}))
    assert armed["status"] == "armed"
    assert armed["rearm"] == "re-arm-fresh"
    assert armed["pid"] is None, "opencode mode must not spawn a process"
    assert armed["next_action"]
    text = armed["next_action"].lower()
    assert "re-arm" in text and "drop" in text, \
        f"guidance must name both outcomes, got {armed['next_action']!r}"

    # (2) Loop-mode arm: the whole arc ends with one wake — drop.
    armed_loop = json.loads(tools.watch_session(
        {"session_id": "ses_a", "loop_through_blocked": True}))
    assert armed_loop["status"] == "armed"
    assert armed_loop["rearm"] == "drop"
    assert armed_loop["next_action"]

    # (3) Feed the DEFAULT armed command to watcher.main against an
    #     already-done session: the wake says drop and forbids re-arm —
    #     WAKE-04 no-loop evidence (armed guidance == wake verdict).
    _mock_watcher(
        monkeypatch,
        session={"time": {"created": 1, "busy": 2, "idle": 3},
                 "outcome": "succeeded"},
        forms=[],
    )
    code = watcher.main(armed["command"][3:])
    out = capsys.readouterr().out
    assert code == 0
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1, f"expected exactly one stdout line, got {lines!r}"
    payload = json.loads(lines[0])
    assert payload["status"] == "done"
    assert payload["rearm"] == "drop"
    assert "not re-arm" in payload["next_action"].lower(), \
        f"done wake must forbid re-arm, got {payload['next_action']!r}"


def test_payload_contract(monkeypatch, capsys, watches_dir):
    """09-06-01 (WAKE-06/D-04): every exit prints exactly one line of JSON
    whose key order is exactly the ten contractual keys — essentials first,
    ahead of the free-text detail/next_action; loop-mode enrichment appears
    only after them; the line stays under 1000 chars with no raw newline."""
    contract = ["status", "matched", "session_id", "rearm", "fired_event",
                "outcome", "form_confirmed", "until", "detail", "next_action"]
    rearm_enum = {"re-arm-fresh", "drop"}

    def _one_line():
        out = capsys.readouterr().out
        lines = [ln for ln in out.splitlines() if ln.strip()]
        assert len(lines) == 1, f"expected exactly one stdout line, got {lines!r}"
        line = lines[0]
        assert "\n" not in line
        payload = json.loads(line)  # valid JSON or fail
        assert payload["rearm"] in rearm_enum, \
            f"rearm {payload['rearm']!r} not in {rearm_enum}"
        assert len(line) <= 1000, f"payload line too long: {len(line)} chars"
        return payload

    # (a) done event: exact ten-key order, drop, plugin-authored constant.
    _mock_watcher(monkeypatch, frames=[_done_frame("ses_a")])
    assert watcher.main(["--session-id", "ses_a", "--watch-id", "watch-p1",
                         "--timeout-ms", "2000"]) == 0
    payload = _one_line()
    # 10-07 (WAKE-09): the additive catchup tail rides on EVERY wake, so the
    # contract is a PREFIX assertion — the ten keys keep their exact order at
    # indices 0-9 and catchup/catchup_reason follow the tail. A cold-start
    # wake (no cursor) states catchup none / no-cursor.
    assert list(payload.keys())[:10] == contract, \
        f"key order drift: {list(payload.keys())[:10]} != {contract}"
    assert payload["catchup"] == "none"
    assert payload["catchup_reason"] == "no-cursor"
    assert payload["rearm"] == "drop"
    assert payload["form_confirmed"] is None
    assert payload["outcome"] == "succeeded"
    assert payload["next_action"] == watcher._NEXT_ACTION_BY_STATUS["done"]

    # (b) loop arc (form.created -> form.replied -> done): same ten keys
    #     first; the enrichment keys appear only after index 9.
    frames = [_form_created_frame("ses_a"),
              {"id": "evt_3", "created": 1796666807100, "type": "form.replied",
               "data": {"sessionID": "ses_a", "formID": "form_1"}},
              _done_frame("ses_a", created=1796666807200)]
    _mock_watcher(monkeypatch, frames=frames)
    assert watcher.main(["--session-id", "ses_a", "--watch-id", "watch-p2",
                         "--until", "done,blocked",
                         "--timeout-ms", "5000", "--loop-through-blocked"]) == 0
    payload = _one_line()
    keys = list(payload.keys())
    assert keys[:10] == contract, f"key order drift: {keys[:10]} != {contract}"
    assert payload["loop_through_blocked"] is True
    for key in ("loop_through_blocked", "last_status", "blocked_reached"):
        assert keys.index(key) > 9, f"enrichment {key} must follow the ten contractual keys"

    # (c) error path (session GET raises at arm time): same ten keys, drop.
    _mock_watcher(monkeypatch,
                  session_exc=httpx.ReadTimeout("session unreachable"))
    assert watcher.main(["--session-id", "ses_a", "--watch-id", "watch-p3",
                         "--timeout-ms", "2000"]) == 3
    payload = _one_line()
    # 10-07 (WAKE-09): the error exit fires before the catch-up arm runs, so
    # it carries the cold-start default catchup none / no-cursor; the ten
    # contractual keys keep their exact order at indices 0-9.
    assert list(payload.keys())[:10] == contract, \
        f"key order drift: {list(payload.keys())[:10]} != {contract}"
    assert payload["catchup"] == "none"
    assert payload["catchup_reason"] == "no-cursor"
    assert payload["rearm"] == "drop"


def test_permission_gate_payload_after_sortie_keys(watches_dir):
    """GATE-01 (10-06): the additive gate tail (gate/auto_answered/permission_id)
    is appended AFTER the contractual ten, the arc enrichment, stale and tree —
    never inside them — so a concise-mode truncation cannot eat a contractual key
    or reorder the gate fields ahead of tree/stale."""
    contract = ["status", "matched", "session_id", "rearm", "fired_event",
                "outcome", "form_confirmed", "until", "detail", "next_action"]
    result = {
        "status": "done", "matched": "done",
        "fired_event": "session.execution.succeeded", "outcome": "succeeded",
        "form_confirmed": None, "detail": "event session.execution.succeeded",
        "stale": {"age_ms": 0, "last_updated": 1, "source": "session"},
        "tree": {"root": "ses_a", "resolved": 0, "coverage": "full",
                 "fired_session_id": None, "sweep": dict(watcher._EMPTY_SWEEP)},
        "gate": "permission", "auto_answered": "once", "permission_id": "per_1",
    }
    payload = watcher._build_payload(result, "ses_a", ["done", "blocked"])
    keys = list(payload.keys())
    assert keys[:10] == contract, f"key order drift: {keys[:10]} != {contract}"
    for key in ("gate", "auto_answered", "permission_id"):
        assert key in payload, f"{key} must be present when a gate was observed"
        assert keys.index(key) > keys.index("stale"), f"{key} must follow stale"
        assert keys.index(key) > keys.index("tree"), f"{key} must follow tree"


def test_answer_form_rearm_guidance(monkeypatch):
    """WAKE-04/D-03 (answer half): every answer_form return carries the
    rearm/next_action pair — ok invites a fresh arm, escalate forbids
    auto-answer (AF-7) and re-arm until the user decides, errors forbid a
    blind retry. The pre-existing answer_form contract stays intact (the
    five assertions in tests/test_answer_form.py keep passing unchanged)."""
    posted = []

    class _FakeResp:
        def __init__(self, status=200):
            self.status_code = status
            self.text = "bad"

        def raise_for_status(self):
            if self.status_code >= 400:
                raise httpx.HTTPStatusError(
                    "err", request=httpx.Request("POST", "/"),
                    response=httpx.Response(self.status_code, text="bad"))

    class _FakeClient:
        def __init__(self, status=200):
            self._status = status

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def post(self, path, json=None):
            posted.append(path)
            return _FakeResp(self._status)

    monkeypatch.setattr(tools._client, "build_client",
                        lambda **kw: _FakeClient(200))

    # (1) ok: the form was answered -> re-arm-fresh guidance.
    out = json.loads(tools.answer_form({"session_id": "ses_a", "form_id": "f1",
                                        "answers": {"q": "a"}}))
    assert out["status"] == "ok"
    assert out["replied"] is True
    assert out["rearm"] == "re-arm-fresh"
    assert "re-arm" in out["next_action"].lower()

    # (2) escalate: drop + never auto-answer; NO POST is issued (AF-7).
    posted.clear()
    out = json.loads(tools.answer_form({"session_id": "ses_a", "form_id": "f1",
                                        "escalate": True}))
    assert out["status"] == "escalate"
    assert out["rearm"] == "drop"
    assert "do not" in out["next_action"].lower()
    assert posted == [], "escalate must never POST a reply"

    # (3) missing answers -> the same escalate pair, no POST.
    out = json.loads(tools.answer_form({"session_id": "ses_a", "form_id": "f1"}))
    assert out["status"] == "escalate"
    assert out["rearm"] == "drop"
    assert "do not" in out["next_action"].lower()
    assert posted == []

    # (4) missing session_id -> error + drop.
    out = json.loads(tools.answer_form({"form_id": "f1"}))
    assert out["status"] == "error"
    assert out["rearm"] == "drop"

    # (5) server rejection (400) -> error + drop, http_status intact.
    monkeypatch.setattr(tools._client, "build_client",
                        lambda **kw: _FakeClient(400))
    out = json.loads(tools.answer_form({"session_id": "ses_a", "form_id": "f1",
                                        "answers": {"q": "a"}}))
    assert out["status"] == "error"
    assert out["http_status"] == 400
    assert out["rearm"] == "drop"


def test_tracer_cursor_one_event_two_arms(monkeypatch, capsys, watches_dir):
    """Tracer (WAKE-07): one done event, two arms of the same watch_id.

    Arm 1 (cold cursor) delivers the done wake and persists the cursor at
    seq 42; arm 2 over the identical event stream exits 2 (timeout) with
    zero done wakes because the cursor skip guard covers both events. The
    registry holds exactly one watch-a entry at generation 2, and a
    never-armed id reads as a cold cursor (last_seq 0, last_created 0).
    """
    # Frame 1 carries the durable seq (the cursor's primary sequence source);
    # frame 2 is the done event with NO durable key and a created value one
    # second later, so the created-fallback comparison does not treat it as
    # covered by frame 1's cursor advance (equal created values would be).
    frames = [
        {"id": "evt_msg", "type": "message.updated", "created": 1796666807000,
         "durable": {"seq": 42}, "data": {"sessionID": "ses_a"}},
        {"id": "evt_done", "type": "session.execution.succeeded",
         "created": 1796666808000, "data": {"sessionID": "ses_a"}},
    ]
    argv = ["--session-id", "ses_a", "--watch-id", "watch-a",
            "--until", "done", "--timeout-ms", "2000"]

    # Arm 1: message.updated advances the cursor (seq 42), the done frame
    # wakes -> exit 0, exactly one stdout line.
    _mock_watcher(monkeypatch, frames=frames)
    assert watcher.main(argv) == 0
    out1 = capsys.readouterr().out
    lines1 = [ln for ln in out1.splitlines() if ln.strip()]
    assert len(lines1) == 1, f"arm 1: expected one stdout line, got {lines1!r}"
    p1 = json.loads(lines1[0])
    assert p1["status"] == "done"
    assert p1["fired_event"] == "session.execution.succeeded"

    cur = json.loads((watches_dir / "watch-a.cursor.json").read_text())
    assert cur["last_seq"] == 42
    assert cur["session_id"] == "ses_a"
    assert cur["types"] == ["done"]

    # Arm 2: same argv, same frames (the fake's stream is single-pass, so a
    # fresh _mock_watcher per arm). Both events are covered by the persisted
    # cursor -> no wake, exit 2 timeout.
    _mock_watcher(monkeypatch, frames=frames)
    assert watcher.main(argv) == 2
    out2 = capsys.readouterr().out
    lines2 = [ln for ln in out2.splitlines() if ln.strip()]
    assert len(lines2) == 1, f"arm 2: expected one stdout line, got {lines2!r}"
    p2 = json.loads(lines2[0])
    assert p2["status"] == "timeout"
    assert p2["fired_event"] not in watcher.DONE_EVENTS

    reg = json.loads((watches_dir / "registry.json").read_text())
    assert list(reg.keys()) == ["watch-a"]
    entry = reg["watch-a"]
    assert entry["generation"] == 2
    assert entry["session_id"] == "ses_a"
    assert isinstance(entry["pid"], int)
    assert entry["until"] == ["done"]
    assert entry["tree"] is False

    cold = watcher.read_cursor("never-armed")
    assert cold["last_seq"] == 0
    assert cold["last_created"] == 0


def test_armed_argv_carries_watch_id(monkeypatch):
    """10-01 (WAKE-07): a supplied watch_id is threaded into the armed argv —
    `--watch-id <id>` immediately after `--session-id <id>` and before
    `--until` — and echoed in the armed return."""
    monkeypatch.setattr(tools, "_probe_session_exists", lambda sid: "inconclusive")

    def _no_spawn(*a, **kw):
        raise AssertionError("opencode mode must not spawn a process")

    monkeypatch.setattr(tools.subprocess, "Popen", _no_spawn)

    out = json.loads(tools.watch_session(
        {"session_id": "ses_a", "watch_id": "watch-custom", "until": ["done"]}))
    assert out["status"] == "armed"
    assert out["watch_id"] == "watch-custom"
    cmd = out["command"]
    assert cmd[cmd.index("--watch-id") + 1] == "watch-custom"
    assert cmd.index("--watch-id") > cmd.index("--session-id")
    assert cmd.index("--watch-id") < cmd.index("--until")


def test_watch_id_defaults_to_session(monkeypatch):
    """10-01 (WAKE-07): no watch_id → default `watch-<session_id>` in argv and
    in the armed return (handle stays the human-readable alias)."""
    monkeypatch.setattr(tools, "_probe_session_exists", lambda sid: "inconclusive")

    def _no_spawn(*a, **kw):
        raise AssertionError("opencode mode must not spawn a process")

    monkeypatch.setattr(tools.subprocess, "Popen", _no_spawn)

    out = json.loads(tools.watch_session({"session_id": "ses_a"}))
    assert out["status"] == "armed"
    assert out["watch_id"] == "watch-ses_a"
    assert out["handle"] == "watch-ses_a"
    cmd = out["command"]
    assert cmd[cmd.index("--watch-id") + 1] == "watch-ses_a"


def test_invalid_watch_id_rejected(monkeypatch):
    """10-01 (T-10-01): a watch_id failing ^[A-Za-z0-9_-]+$ is rejected with
    {"status": "error"} naming watch_id — no argv, no client build."""
    monkeypatch.setattr(tools, "_probe_session_exists", lambda sid: "inconclusive")

    def _no_spawn(*a, **kw):
        raise AssertionError("opencode mode must not spawn a process")

    monkeypatch.setattr(tools.subprocess, "Popen", _no_spawn)

    out = json.loads(tools.watch_session(
        {"session_id": "ses_a", "watch_id": "../escape"}))
    assert out["status"] == "error"
    assert "watch_id" in out["detail"]
    assert "escape" in out["detail"]
    assert "command" not in out
    assert out.get("pid") is None


def test_watch_id_rejected_in_herdr_mode(monkeypatch):
    """10-01: watch_id is opencode-mode only — a non-empty watch_id in herdr
    mode returns the exact error and builds no herdr command."""
    def _no_spawn(*a, **kw):
        raise AssertionError("herdr must not be spawned")

    monkeypatch.setattr(tools.subprocess, "Popen", _no_spawn)
    monkeypatch.setattr(tools, "_herdr_reachable", lambda *a, **kw: (True, "ok"))
    monkeypatch.setattr(tools.shutil, "which", lambda name: "/usr/bin/herdr")

    out = json.loads(tools.watch_session(
        {"agent_name": "alpha", "watch_mode": "herdr", "watch_id": "watch-custom"}))
    assert out["status"] == "error"
    assert out["detail"] == "watch_id is supported in watch_mode 'opencode' only"
    assert "command" not in out
    assert "pid" not in out


def test_cursor_falls_back_to_created_when_seq_absent(monkeypatch, watches_dir):
    """10-01 (T-10-03): an event with no durable key yields _event_seq None
    and falls back to the created comparison. With last_created 1000 an arm
    skips created 1000 and delivers created 1001; the two comparison rules
    never mix within one cursor."""
    watcher.write_cursor("watch-a", {"session_id": "ses_a", "types": ["done"],
                                     "last_seq": 0, "last_created": 1000})
    frames = [
        {"id": "e1", "type": "message.updated", "created": 1000,
         "data": {"sessionID": "ses_a"}},
        {"id": "e2", "type": "session.execution.succeeded", "created": 1001,
         "data": {"sessionID": "ses_a"}},
    ]
    _mock_watcher(monkeypatch, frames=frames)
    assert watcher.main(["--session-id", "ses_a", "--watch-id", "watch-a",
                         "--until", "done", "--timeout-ms", "2000"]) == 0
    cur = watcher.read_cursor("watch-a")
    assert cur["last_created"] == 1001
    # No seq was ever seen: last_seq stays 0 — created and seq never mix.
    assert cur["last_seq"] == 0


def test_cursor_equal_seq_skipped_in_arrival_order(monkeypatch, watches_dir):
    """10-01 (T-10-03): _cursor_covers is True at seq equal to last_seq (42)
    and False one above it (43); the SSE consumer never sorts or reorders,
    so arrival order == resume order."""
    cur = {"last_seq": 42, "last_created": 0}
    assert watcher._cursor_covers(cur, {"durable": {"seq": 42}}) is True
    assert watcher._cursor_covers(cur, {"durable": {"seq": 43}}) is False

    watcher.write_cursor("watch-a", {"session_id": "ses_a", "types": ["done"],
                                     "last_seq": 42, "last_created": 0})
    frames = [
        {"id": "e1", "type": "message.updated", "created": 5000,
         "durable": {"seq": 42}, "data": {"sessionID": "ses_a"}},
        {"id": "e2", "type": "session.execution.succeeded", "created": 5001,
         "durable": {"seq": 43}, "data": {"sessionID": "ses_a"}},
    ]
    _mock_watcher(monkeypatch, frames=frames)
    assert watcher.main(["--session-id", "ses_a", "--watch-id", "watch-a",
                         "--until", "done", "--timeout-ms", "2000"]) == 0
    cur2 = watcher.read_cursor("watch-a")
    assert cur2["last_seq"] == 43


def test_registry_status_updated_on_exit_without_generation_bump(
        monkeypatch, capsys, watches_dir):
    """10-01 (T-10-03): after a timeout exit the registry entry records
    status "timeout", exit_code 2 and an int finished_at, with the SAME
    generation as before the exit (the arm owns the generation — D-01)."""
    _mock_watcher(monkeypatch, frames=[])  # nothing delivered -> timeout
    code = watcher.main(["--session-id", "ses_a", "--watch-id", "watch-a",
                         "--until", "done", "--timeout-ms", "50"])
    assert code == 2
    out = capsys.readouterr().out
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1
    p = json.loads(lines[0])
    assert p["status"] == "timeout"

    reg = json.loads((watches_dir / "registry.json").read_text())
    entry = reg["watch-a"]
    assert entry["status"] == "timeout"
    assert entry["exit_code"] == 2
    assert isinstance(entry["finished_at"], int)
    # The exit record never bumps the arm generation.
    assert entry["generation"] == 1


def test_tracer_takeover_displaced_exits_cancelled(monkeypatch, capsys, watches_dir):
    """Tracer (WAKE-07/ROADMAP SC2): a second arm of the same watch_id
    displaces the first. The displaced waiter observes the newer generation
    before dispatching its first in-scope event and exits 2 as a labeled
    `cancelled` non-event — no done wake even though a done frame follows —
    and its exit record never clobbers the newer arm's entry."""
    frames = [
        {"id": "evt_inert", "type": "message.updated", "created": 1796666806000,
         "data": {"sessionID": "ses_a"}},
        _done_frame("ses_a", created=1796666807000),
    ]
    fake = _mock_watcher(monkeypatch, frames=frames)

    # Arm B takes over the registry while arm A (this process) is doing its
    # initial API check: the fake's session GET triggers a real second
    # write exactly once — generation 2, a different pid.
    real_get = fake.get
    taken = {"n": 0}

    def _get_with_takeover(path, **kw):
        if path == "/session/ses_a" and taken["n"] == 0:
            taken["n"] += 1
            watcher.write_registry_entry(
                "watch-a", {"pid": 999999, "session_id": "ses_a"})
        return real_get(path, **kw)

    fake.get = _get_with_takeover

    code = watcher.main(["--session-id", "ses_a", "--watch-id", "watch-a",
                         "--until", "done,blocked", "--timeout-ms", "2000"])
    out = capsys.readouterr().out
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1, f"expected exactly one stdout line, got {lines!r}"
    payload = json.loads(lines[0])
    assert code == 2
    assert list(payload.keys())[0] == "status"
    assert payload["status"] == "cancelled"
    assert payload["rearm"] == "drop"
    assert payload["fired_event"] is None  # no done wake despite the done frame
    reg = json.loads((watches_dir / "registry.json").read_text())
    assert reg["watch-a"]["generation"] == 2  # displaced exit did not clobber
    assert reg["watch-a"]["pid"] == 999999


def test_cancel_during_stream_exits_cancelled_no_done(monkeypatch, capsys,
                                                      watches_dir):
    """10-02 Task 3 (flagged edge WAKE-08/cancel-during-stream): a cancel
    observed while the stream lifecycle is active — the fake client's session
    GET marks the registry `cancelled` exactly once, SAME generation (a
    cancel_watch mark, not a takeover: D-01 keeps the generation counter with
    the arm) — exits the waiter 2 as a labeled non-event. The done frame that
    follows is NEVER dispatched: the displacement check sits at the TOP of
    every SSE event iteration, before the session filter and type dispatch."""
    frames = [
        {"id": "evt_inert", "type": "message.updated", "created": 1796666806000,
         "data": {"sessionID": "ses_a"}},
        _done_frame("ses_a", created=1796666807000),
    ]
    fake = _mock_watcher(monkeypatch, frames=frames)

    # The session GET (initial API check) marks the registry `cancelled`
    # exactly once — a same-generation merge, never a generation bump.
    real_get = fake.get
    marked = {"n": 0}

    def _get_with_cancel(path, **kw):
        if path == "/session/ses_a" and marked["n"] == 0:
            marked["n"] += 1
            watcher.update_registry_entry("watch-a", {"status": "cancelled"})
        return real_get(path, **kw)

    fake.get = _get_with_cancel

    code = watcher.main(["--session-id", "ses_a", "--watch-id", "watch-a",
                         "--until", "done,blocked", "--timeout-ms", "2000"])
    out = capsys.readouterr().out
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1, f"expected exactly one stdout line, got {lines!r}"
    payload = json.loads(lines[0])
    assert code == 2
    assert payload["status"] == "cancelled"
    assert payload["rearm"] == "drop"
    assert payload["fired_event"] is None  # no done wake despite the done frame
    # The registry keeps the cancel mark at the arm's own generation; the
    # same-generation exit record merges without clobbering or bumping.
    reg = json.loads((watches_dir / "registry.json").read_text())
    assert reg["watch-a"]["status"] == "cancelled"
    assert reg["watch-a"]["generation"] == 1


def test_exit_record_generation_guard(watches_dir):
    """10-02 Task 3 (T-10-09): _record_exit is generation-guarded. A displaced
    (older-generation) exit never touches a newer arm's entry; a
    same-generation exit merges status/exit_code/finished_at WITHOUT bumping
    generation; an already-`cancelled` entry is never overwritten by a
    non-cancelled status."""
    # Two arms of the same watch_id: the entry ends at generation 2.
    watcher.write_registry_entry("watch-a", {"pid": 4242, "session_id": "ses_a"})
    watcher.write_registry_entry("watch-a", {"pid": 999999, "session_id": "ses_a"})
    assert watcher.read_registry()["watch-a"]["generation"] == 2

    # Displaced exit (own generation 1 vs stored 2): no-op — entry untouched.
    watcher._record_exit("watch-a", 1, "timeout", 2)
    entry = watcher.read_registry()["watch-a"]
    assert entry["generation"] == 2
    assert entry["status"] == "armed"
    assert "exit_code" not in entry
    assert "finished_at" not in entry

    # Same-generation exit (2 vs stored 2): merges, generation preserved.
    watcher._record_exit("watch-a", 2, "done", 0)
    entry = watcher.read_registry()["watch-a"]
    assert entry["generation"] == 2
    assert entry["status"] == "done"
    assert entry["exit_code"] == 0
    assert isinstance(entry["finished_at"], int)

    # Cancelled-entry guard: a non-cancelled status never overwrites it.
    watcher.update_registry_entry("watch-a", {"status": "cancelled"})
    watcher._record_exit("watch-a", 2, "timeout", 2)
    entry = watcher.read_registry()["watch-a"]
    assert entry["status"] == "cancelled"
    assert entry["exit_code"] == 0  # unchanged by the skipped record


# --- WAKE-11 stale poller (10-05) ---------------------------------------
# Injected fake clock: stale tests must NEVER sleep or wait on a wall-clock
# threshold (RESEARCH §Wave 0 gap — the pre-10-05 suite used real time with a
# small timeout_ms). `_now_ms` is the single injectable wall-clock source; the
# poll intervals collapse so the stale poller evaluates on every tick.


@pytest.fixture
def fake_stale_clock(monkeypatch):
    """Freeze the watcher's wall clock for stale tests (no sleeps).

    Returns a mutable ``{"now": <epoch ms>}`` dict; tests mutate ``now``.
    ``_now_ms`` / ``STALE_POLL_INTERVAL_S`` / ``POLL_INTERVAL_S`` are patched
    with ``raising=False`` so the fixture stays loadable before 10-05 defines
    them (RED phase) — exactly like the ``watches_dir`` fixture.
    """
    clock = {"now": 1_800_000_000_000}
    monkeypatch.setattr(watcher, "_now_ms", lambda: clock["now"], raising=False)
    monkeypatch.setattr(watcher, "STALE_POLL_INTERVAL_S", 0.0, raising=False)
    monkeypatch.setattr(watcher, "POLL_INTERVAL_S", 0.01, raising=False)
    return clock


def test_tracer_stale_frozen_session_wakes_once(monkeypatch, capsys, watches_dir,
                                                fake_stale_clock):
    """Tracer (WAKE-11): a session frozen past the threshold wakes exactly once
    as additive status `stale` on exit 2, with the plugin-authored guidance and
    the additive `stale` object — never from event arrival or heartbeats."""
    now = fake_stale_clock["now"]
    frozen = {"id": "ses_a",
              "time": {"updated": now - 1800001, "created": now - 9_000_000}}
    _mock_watcher(monkeypatch, session=frozen, frames=[])
    code = watcher.main(["--session-id", "ses_a", "--until", "stale",
                         "--stale-after-ms", "1800000", "--timeout-ms", "2000"])
    out = capsys.readouterr().out
    assert code == 2
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1, f"expected exactly one stdout line, got {lines!r}"
    payload = json.loads(lines[0])
    assert payload["status"] == "stale"
    assert payload["matched"] is None
    assert payload["rearm"] == "drop"
    assert payload["next_action"] == watcher._NEXT_ACTION_BY_STATUS["stale"]
    assert payload["stale"] == {"age_ms": 1800001, "threshold_ms": 1800000,
                                "last_updated": now - 1800001, "source": "updated"}
    assert "stale" in payload["until"]
    # stale adds NO SSE subscription: the 5-member baseline is unchanged.
    types = watcher._subscription_types()
    assert len(types) == 5 and "stale" not in types


def test_stale_boundary_exact_threshold_no_wake(monkeypatch, capsys, watches_dir,
                                                fake_stale_clock):
    """age exactly at the threshold is FRESH — strictly-greater comparison."""
    now = fake_stale_clock["now"]
    _mock_watcher(monkeypatch,
                  session={"id": "ses_a", "time": {"updated": now - 1800000}},
                  frames=[])
    code = watcher.main(["--session-id", "ses_a", "--until", "stale",
                         "--stale-after-ms", "1800000", "--timeout-ms", "300"])
    out = capsys.readouterr().out
    assert code == 2
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1
    payload = json.loads(lines[0])
    assert payload["status"] == "timeout"  # never "stale"
    assert "stale" not in payload


def test_stale_boundary_one_step_under_no_wake(monkeypatch, capsys, watches_dir,
                                               fake_stale_clock):
    """age one ms under the threshold is FRESH — never stale."""
    now = fake_stale_clock["now"]
    _mock_watcher(monkeypatch,
                  session={"id": "ses_a", "time": {"updated": now - 1799999}},
                  frames=[])
    code = watcher.main(["--session-id", "ses_a", "--until", "stale",
                         "--stale-after-ms", "1800000", "--timeout-ms", "300"])
    out = capsys.readouterr().out
    assert code == 2
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1
    payload = json.loads(lines[0])
    assert payload["status"] == "timeout"  # never "stale"
    assert "stale" not in payload


def test_stale_boundary_one_step_over_wakes(monkeypatch, capsys, watches_dir,
                                            fake_stale_clock):
    """threshold+1 ms IS stale: pure age/state assertions plus one CLI arm."""
    now = fake_stale_clock["now"]
    assert watcher.stale_age_ms({"time": {"updated": now - 1800001}}, now) == 1800001
    assert watcher.stale_age_ms({"time": {"updated": now - 1800000}}, now) == 1800000
    assert watcher.stale_age_ms({"time": {"updated": now - 1799999}}, now) == 1799999
    sess = {"id": "ses_a", "time": {"updated": now - 1800001}}
    is_stale, age, last_updated, source = watcher._stale_state(
        None, "ses_a", 1800000, session=sess)
    assert is_stale is True and age == 1800001
    assert last_updated == now - 1800001 and source == "updated"
    # through the CLI: a frozen-by-one arm wakes stale on exit 2.
    _mock_watcher(monkeypatch, session=sess, frames=[])
    code = watcher.main(["--session-id", "ses_a", "--until", "stale",
                         "--stale-after-ms", "1800000", "--timeout-ms", "2000"])
    out = capsys.readouterr().out
    assert code == 2
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1
    payload = json.loads(lines[0])
    assert payload["status"] == "stale"


# --- WAKE-11 tool/schema wiring (10-05 Task 2) --------------------------
# watch_session must accept `stale` in `until`, validate + thread
# `stale_after_ms` into the armed argv (default 1800000), reject invalid
# values and herdr usage, and the schema must document both. Names keep the
# `until_stale` token so the 10-VALIDATION row `-k until_stale` selects them.


def _no_spawn(*a, **kw):
    raise AssertionError("opencode mode must not spawn a process")


def test_until_stale_vocabulary_accepted(monkeypatch):
    """watch_session(until=["stale"]) arms (no invalid-until error), the argv
    carries --until stale and --stale-after-ms 1800000 (the default), and the
    armed return echoes stale_after_ms 1800000."""
    monkeypatch.setattr(tools, "_probe_session_exists", lambda sid: "inconclusive")
    monkeypatch.setattr(tools.subprocess, "Popen", _no_spawn)

    out = json.loads(tools.watch_session(
        {"session_id": "ses_a", "until": ["stale"], "timeout_ms": 2000}))
    assert out["status"] == "armed"
    assert out["until"] == ["stale"]
    cmd = out["command"]
    assert cmd[cmd.index("--until") + 1] == "stale"
    assert "--stale-after-ms" in cmd
    assert cmd[cmd.index("--stale-after-ms") + 1] == "1800000"
    assert out["stale_after_ms"] == 1800000


def test_until_stale_explicit_stale_after_ms(monkeypatch):
    """An explicit stale_after_ms (60000) is threaded into argv and echoed."""
    monkeypatch.setattr(tools, "_probe_session_exists", lambda sid: "inconclusive")
    monkeypatch.setattr(tools.subprocess, "Popen", _no_spawn)

    out = json.loads(tools.watch_session(
        {"session_id": "ses_a", "until": ["stale"], "stale_after_ms": 60000}))
    assert out["status"] == "armed"
    cmd = out["command"]
    assert cmd[cmd.index("--stale-after-ms") + 1] == "60000"
    assert out["stale_after_ms"] == 60000


def test_until_stale_with_done_accepted(monkeypatch):
    """until=["done","stale"] arms; argv carries both until values joined and
    the stale flag pair."""
    monkeypatch.setattr(tools, "_probe_session_exists", lambda sid: "inconclusive")
    monkeypatch.setattr(tools.subprocess, "Popen", _no_spawn)

    out = json.loads(tools.watch_session(
        {"session_id": "ses_a", "until": ["done", "stale"]}))
    assert out["status"] == "armed"
    assert "done" in out["until"] and "stale" in out["until"]
    cmd = out["command"]
    assert cmd[cmd.index("--until") + 1] == "done,stale"
    assert "--stale-after-ms" in cmd
    assert out["stale_after_ms"] == 1800000


def test_until_stale_not_added_for_non_stale_until(monkeypatch):
    """A non-stale until keeps the pre-plan argv byte-for-byte: no
    --stale-after-ms flag, and the echoed stale_after_ms is None."""
    monkeypatch.setattr(tools, "_probe_session_exists", lambda sid: "inconclusive")
    monkeypatch.setattr(tools.subprocess, "Popen", _no_spawn)

    out = json.loads(tools.watch_session(
        {"session_id": "ses_a", "until": ["done", "blocked"]}))
    assert out["status"] == "armed"
    cmd = out["command"]
    assert "--stale-after-ms" not in cmd
    assert out.get("stale_after_ms") is None


@pytest.mark.parametrize("bad", ["abc", -1, 0, 999, 86400001, True, 1.5])
def test_until_stale_invalid_stale_after_ms_rejected(monkeypatch, bad):
    """A non-int / bool / out-of-range stale_after_ms returns status error
    naming stale_after_ms, with NO command key (no argv, no client)."""
    monkeypatch.setattr(tools, "_probe_session_exists", lambda sid: "inconclusive")
    monkeypatch.setattr(tools.subprocess, "Popen", _no_spawn)

    out = json.loads(tools.watch_session(
        {"session_id": "ses_a", "until": ["stale"], "stale_after_ms": bad}))
    assert out["status"] == "error"
    assert "stale_after_ms" in out["detail"]
    assert "command" not in out


def test_until_stale_rejected_in_herdr_mode(monkeypatch):
    """herdr mode rejects stale in until as the FIRST statement of the herdr
    branch (no probes, no herdr on the host); subprocess.Popen is never called."""
    calls = []
    monkeypatch.setattr(tools.subprocess, "Popen",
                        lambda *a, **kw: calls.append(a))
    out = json.loads(tools.watch_session(
        {"agent_name": "a1", "watch_mode": "herdr", "until": ["stale"]}))
    assert out["status"] == "error"
    assert out["detail"] == \
        "until 'stale' is only supported in watch_mode='opencode'"
    assert calls == []


# --- WAKE-11 precision + interaction edges (10-05 Task 3) ----------------
# Injected-clock precision edges: wall-clock epoch age, created fallback,
# fresh-default, future clamp, heartbeat immunity, displacement precedence,
# failed-read no-fabrication, additive payload order, root-only tree staleness.
# All use fake_stale_clock (no sleeps > 0.05s) and watches_dir (no real state).


def test_stale_missing_updated_uses_created(monkeypatch, capsys, watches_dir,
                                            fake_stale_clock):
    """Missing time.updated falls back to time.created: a created-only session
    frozen past the threshold wakes stale with source 'created'."""
    now = fake_stale_clock["now"]
    sess = {"id": "ses_a", "time": {"created": now - 1800001}}
    assert watcher.stale_age_ms(sess, now) == 1800001
    _mock_watcher(monkeypatch, session=sess, frames=[])
    code = watcher.main(["--session-id", "ses_a", "--until", "stale",
                         "--stale-after-ms", "1800000", "--timeout-ms", "2000"])
    out = capsys.readouterr().out
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1
    payload = json.loads(lines[0])
    assert code == 2
    assert payload["status"] == "stale"
    assert payload["stale"]["source"] == "created"
    assert payload["stale"]["age_ms"] == 1800001


def test_stale_missing_timestamps_never_wakes(monkeypatch, capsys, watches_dir,
                                              fake_stale_clock):
    """Both timestamps absent is the FRESH default: never a fabricated frozen
    wake — the arm exits 2 as timeout, with no stale object."""
    fake_stale_clock["now"]
    _mock_watcher(monkeypatch, session={"id": "ses_a", "time": {}}, frames=[])
    code = watcher.main(["--session-id", "ses_a", "--until", "stale",
                         "--stale-after-ms", "1000", "--timeout-ms", "50"])
    out = capsys.readouterr().out
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1
    payload = json.loads(lines[0])
    assert code == 2
    assert payload["status"] == "timeout"  # never "stale"
    assert "stale" not in payload


def test_stale_future_timestamp_is_fresh(monkeypatch, capsys, watches_dir,
                                         fake_stale_clock):
    """A server timestamp ahead of a lagging local clock clamps to age 0:
    never an immediate stale; the arm exits 2 as timeout."""
    now = fake_stale_clock["now"]
    assert watcher.stale_age_ms({"time": {"updated": now + 5000}}, now) == 0
    _mock_watcher(monkeypatch,
                  session={"id": "ses_a", "time": {"updated": now + 5000}},
                  frames=[])
    code = watcher.main(["--session-id", "ses_a", "--until", "stale",
                         "--stale-after-ms", "1800000", "--timeout-ms", "300"])
    out = capsys.readouterr().out
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1
    payload = json.loads(lines[0])
    assert code == 2
    assert payload["status"] == "timeout"  # never "stale"
    assert "stale" not in payload


def test_stale_heartbeats_do_not_mask_freeze(monkeypatch, capsys, watches_dir,
                                             fake_stale_clock):
    """A frozen session whose stream emits only heartbeat lines still wakes
    stale: heartbeats tick the poller but never reset last_updated or mask the
    age (Research Pattern 4 — heartbeats prove server liveness, not session)."""
    now = fake_stale_clock["now"]
    sess = {"id": "ses_a", "time": {"updated": now - 1800001}}
    _mock_watcher(monkeypatch, session=sess, raw_lines=[": heartbeat"] * 5)
    code = watcher.main(["--session-id", "ses_a", "--until", "stale",
                         "--stale-after-ms", "1800000", "--timeout-ms", "2000"])
    out = capsys.readouterr().out
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1
    payload = json.loads(lines[0])
    assert code == 2
    assert payload["status"] == "stale"
    # the heartbeat lines did not change the computed age
    assert payload["stale"]["age_ms"] == 1800001
    assert payload["stale"]["source"] == "updated"


def test_stale_heartbeats_on_fresh_session_do_not_wake(monkeypatch, capsys,
                                                       watches_dir,
                                                       fake_stale_clock):
    """Heartbeat-only lines on a FRESH session never wake stale: the arm exits
    2 as timeout (heartbeats are server liveness, not session liveness)."""
    now = fake_stale_clock["now"]
    _mock_watcher(monkeypatch,
                  session={"id": "ses_a", "time": {"updated": now - 1000}},
                  raw_lines=[": heartbeat"] * 5)
    code = watcher.main(["--session-id", "ses_a", "--until", "stale",
                         "--stale-after-ms", "1800000", "--timeout-ms", "300"])
    out = capsys.readouterr().out
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1
    payload = json.loads(lines[0])
    assert code == 2
    assert payload["status"] == "timeout"  # never "stale"
    assert "stale" not in payload


def test_stale_cancelled_watch_never_stale_wakes(monkeypatch, capsys, watches_dir,
                                                 fake_stale_clock):
    """Displacement precedence: a registry takeover (generation+1, a live
    different pid) observed before the stale tick exits 2 as `cancelled`, never
    `stale` — _stale_eval checks _displaced FIRST (10-02 ordering)."""
    now = fake_stale_clock["now"]
    sess = {"id": "ses_a", "time": {"updated": now - 1800001}}  # frozen
    fake = _mock_watcher(monkeypatch, session=sess, frames=[])
    # Arm B takes over the registry on the arm-time session GET: generation 2,
    # a different pid. The frozen session would wake stale, but displacement wins.
    real_get = fake.get
    taken = {"n": 0}

    def _get_with_takeover(path, **kw):
        if path == "/session/ses_a" and taken["n"] == 0:
            taken["n"] += 1
            watcher.write_registry_entry(
                "watch-a", {"pid": 999999, "session_id": "ses_a"})
        return real_get(path, **kw)

    fake.get = _get_with_takeover
    code = watcher.main(["--session-id", "ses_a", "--watch-id", "watch-a",
                         "--until", "stale", "--stale-after-ms", "1800000",
                         "--timeout-ms", "2000"])
    out = capsys.readouterr().out
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1
    payload = json.loads(lines[0])
    assert code == 2
    assert payload["status"] == "cancelled"  # never "stale"
    assert payload["rearm"] == "drop"
    assert "stale" not in payload


def test_stale_failed_session_read_never_fabricates_wake(monkeypatch, capsys,
                                                         watches_dir,
                                                         fake_stale_clock):
    """A liveness read that raises is NEVER read as frozen: no stale wake, and
    the run exits through its timeout path (not a fabricated stale). The stale
    poller swallows its own exceptions, so it never advances the SSE error
    budget either (the deadline, not the error limit, ends the run)."""
    now = fake_stale_clock["now"]
    fresh = {"id": "ses_a", "time": {"updated": now - 1000}}
    fake = _mock_watcher(monkeypatch, session=fresh, frames=[])
    # The arm-time session GET succeeds (fresh); every LATER GET (stale poll +
    # fallback) raises. The stale poller swallows it -> not stale -> timeout.
    real_get = fake.get
    reads = {"n": 0}

    def _get_flaky(path, **kw):
        if path == "/session/ses_a":
            reads["n"] += 1
            if reads["n"] > 1:
                raise RuntimeError("session read failed")
        return real_get(path, **kw)

    fake.get = _get_flaky
    code = watcher.main(["--session-id", "ses_a", "--until", "stale",
                         "--stale-after-ms", "1800000", "--timeout-ms", "60"])
    out = capsys.readouterr().out
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1
    payload = json.loads(lines[0])
    assert code == 2
    assert payload["status"] == "timeout"  # never a fabricated "stale"
    assert "stale" not in payload


def test_stale_payload_additive_after_ten_keys(monkeypatch, capsys, watches_dir,
                                               fake_stale_clock):
    """The stale wake keeps the ten contractual keys in order; `stale` sits
    after index 9 (never inside the ten), detail is the frozen-session line,
    one line of valid JSON; _subscription_types() is unchanged at 5."""
    now = fake_stale_clock["now"]
    sess = {"id": "ses_a", "time": {"updated": now - 1800001}}
    _mock_watcher(monkeypatch, session=sess, frames=[])
    code = watcher.main(["--session-id", "ses_a", "--until", "stale",
                         "--stale-after-ms", "1800000", "--timeout-ms", "2000"])
    out = capsys.readouterr().out
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1
    line = lines[0]
    assert "\n" not in line
    payload = json.loads(line)
    contract = ["status", "matched", "session_id", "rearm", "fired_event",
                "outcome", "form_confirmed", "until", "detail", "next_action"]
    assert list(payload)[:10] == contract
    assert "stale" in payload
    assert list(payload).index("stale") > 9
    assert payload["detail"] == "no update for 30 min (frozen?)"
    assert payload["status"] == "stale"
    # stale adds NO SSE subscription: the 5-member baseline is unchanged.
    types = watcher._subscription_types()
    assert len(types) == 5 and "stale" not in types


def test_stale_root_only_for_tree_watch(monkeypatch, capsys, watches_dir,
                                        fake_stale_clock):
    """Tree staleness is ROOT-only (Research Pattern 4 / D-07): a descendant
    frozen far past the threshold does NOT wake a watch whose root is fresh."""
    now = fake_stale_clock["now"]
    root = {"id": "ses_a", "time": {"updated": now - 1000}}  # fresh root
    sessions = [
        {"id": "ses_a", "parentID": None, "time": {"updated": now - 1000}},
        {"id": "ses_child", "parentID": "ses_a",
         "time": {"updated": now - 1800001}},  # very old descendant
    ]
    _mock_watcher(monkeypatch, session=root, sessions=sessions, frames=[])
    code = watcher.main(["--session-id", "ses_a", "--tree", "--until", "stale",
                         "--stale-after-ms", "1800000", "--timeout-ms", "300"])
    out = capsys.readouterr().out
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1
    payload = json.loads(lines[0])
    assert code == 2
    assert payload["status"] == "timeout"  # root fresh -> never stale
    assert "stale" not in payload


# --- WAKE-09 replay catch-up (10-07) ---------------------------------------
# A re-armed watch reads the durable session log window from its persisted
# cursor (GET /experimental/session/<id>/log?after=&follow=false — the
# live-verified D-12 contract), content-type-guarded against the 200
# text/html SPA trap, dispatches what it recovers through the SAME rules as
# in-stream events, and always states which catch-up path ran in the
# additive catchup/catchup_reason payload tail — never a silent skip.
# A2: the store was never observed to carry entries in live probes, so the
# arm-time state check stays the authoritative half and the replay the
# fidelity half. Every test here uses the watches_dir fixture (10-01
# isolation): the real state directory is never touched.


def _log_synced_frame(session_id="ses_a", seq=60):
    """Live-verified log-route head marker (D-12): never an event itself."""
    return {"type": "log.synced", "aggregateID": session_id, "seq": seq}


def _replay_done_frame(session_id="ses_a", seq=55, created=1796666899000):
    """A stored done entry as the durable log carries it: durable.seq at the
    top level (the cursor's primary sequence source, 10-01)."""
    return {"id": "evt_r", "created": created,
            "type": "session.execution.succeeded",
            "durable": {"seq": seq}, "data": {"sessionID": session_id}}


def replay_cursor(watches_dir, watch_id="watch-a", session_id="ses_a",
                  last_seq=41, last_created=0, types=None):
    """Seed a persisted cursor through 10-01's write_cursor under the
    watches_dir fixture (isolated state dir)."""
    watcher.write_cursor(watch_id, {
        "session_id": session_id,
        "types": list(types) if types is not None else ["done", "blocked"],
        "last_seq": int(last_seq),
        "last_created": int(last_created),
    })
    return watcher.read_cursor(watch_id)


def test_tracer_replay_recovers_missed_done_once(monkeypatch, capsys,
                                                 watches_dir):
    """Tracer (WAKE-09 replay half): a re-arm of watch-a whose persisted
    cursor holds last_seq 41, whose session went done while the watcher was
    down, and whose log route answers text/event-stream with a log.synced
    marker (seq 60) + one stored session.execution.succeeded (durable.seq
    55) exits 0 with exactly ONE line: status done, catchup log-replay,
    catchup_reason replayed, detail naming the recovered type, cursor
    last_seq 55. The same event also present on /event yields exactly ONE
    wake — the replay batch is consumed to completion BEFORE the stream
    opens, so the terminal recovery exits before /event is ever opened (and
    the stream copy would be cursor-covered anyway)."""
    replay_cursor(watches_dir, last_seq=41)
    fake = _mock_watcher(
        monkeypatch,
        frames=[_done_frame("ses_a")],  # duplicate copy on the live stream
        log_frames=[_log_synced_frame(seq=60), _replay_done_frame(seq=55)],
    )
    code = watcher.main(["--session-id", "ses_a", "--watch-id", "watch-a",
                         "--until", "done,blocked", "--timeout-ms", "2000"])
    out = capsys.readouterr().out
    assert code == 0
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1, f"expected exactly one stdout line, got {lines!r}"
    payload = json.loads(lines[0])
    assert payload["status"] == "done"
    assert payload["matched"] == "done"
    assert payload["fired_event"] == "session.execution.succeeded"
    assert payload["detail"] == "event session.execution.succeeded"
    assert payload["catchup"] == "log-replay"
    assert payload["catchup_reason"] == "replayed"
    cur = json.loads((watches_dir / "watch-a.cursor.json").read_text())
    assert cur["last_seq"] == 55, f"cursor must advance to the replayed seq, got {cur}"
    # Exactly ONE wake: the replayed terminal exits before /event opens.
    assert fake.stream_opened is False, \
        "a replayed terminal event must exit before the live stream opens"


def test_tracer_replay_spa_trap_falls_back_to_state_check(monkeypatch, capsys,
                                                          watches_dir):
    """Tracer (WAKE-09 degradation half): the same re-arm against a log route
    that answers 200 text/html (the SPA shell) parses NOTHING from it,
    fabricates no wake, and the mandatory state-check catch-up runs: the
    session reads done through the existing arm-time API check — one line,
    exit 0, status done, catchup state-check, catchup_reason non-sse."""
    replay_cursor(watches_dir, last_seq=41)
    fake = _mock_watcher(
        monkeypatch,
        session={"time": {"created": 1, "busy": 2, "idle": 3},
                 "outcome": "succeeded"},  # done at arm -> state check wakes
        log_content_type="text/html",
        log_raw="<html>app shell</html>",
    )
    code = watcher.main(["--session-id", "ses_a", "--watch-id", "watch-a",
                         "--until", "done,blocked", "--timeout-ms", "2000"])
    out = capsys.readouterr().out
    assert code == 0
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1, f"expected exactly one stdout line, got {lines!r}"
    payload = json.loads(lines[0])
    assert payload["status"] == "done"
    assert payload["catchup"] == "state-check"
    assert payload["catchup_reason"] == "non-sse"
    # The wake is the arm-time STATE check, never a fabricated event.
    assert payload["detail"] == "already in target state"
    assert payload["fired_event"] is None
    # The log route was queried exactly once, GET-only; nothing was parsed.
    assert len(fake.log_requests) == 1
    assert fake.log_requests[0]["method"] == "GET"
    assert fake.stream_opened is False


def test_tracer_replay_empty_log_falls_back_to_state_check(monkeypatch,
                                                           capsys, watches_dir):
    """An SSE log carrying only the log.synced head marker (no stored
    entries — the A2 status) yields the same state-check wake with
    catchup_reason empty-log: the marker is never an event, and the
    mandatory state check still runs."""
    replay_cursor(watches_dir, last_seq=41)
    fake = _mock_watcher(
        monkeypatch,
        session={"time": {"created": 1, "busy": 2, "idle": 3},
                 "outcome": "succeeded"},
        log_frames=[_log_synced_frame(seq=60)],
    )
    code = watcher.main(["--session-id", "ses_a", "--watch-id", "watch-a",
                         "--until", "done,blocked", "--timeout-ms", "2000"])
    out = capsys.readouterr().out
    assert code == 0
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1, f"expected exactly one stdout line, got {lines!r}"
    payload = json.loads(lines[0])
    assert payload["status"] == "done"
    assert payload["catchup"] == "state-check"
    assert payload["catchup_reason"] == "empty-log"
    assert payload["fired_event"] is None
    assert len(fake.log_requests) == 1


def test_replay_cold_start_skips_log_route(monkeypatch, capsys, watches_dir):
    """Cold start: with NO cursor file, zero requests are issued to the log
    route, the watch arms exactly as 10-01 left it, and the wake carries
    catchup none with catchup_reason no-cursor."""
    fake = _mock_watcher(monkeypatch, frames=[_done_frame("ses_a")])
    code = watcher.main(["--session-id", "ses_a", "--watch-id", "watch-cold",
                         "--until", "done,blocked", "--timeout-ms", "2000"])
    out = capsys.readouterr().out
    assert code == 0
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1, f"expected exactly one stdout line, got {lines!r}"
    payload = json.loads(lines[0])
    assert payload["status"] == "done"
    assert payload["fired_event"] == "session.execution.succeeded"
    assert payload["catchup"] == "none"
    assert payload["catchup_reason"] == "no-cursor"
    assert fake.log_requests == [], "a cold start must never touch the log route"
    assert fake.stream_opened is True  # the normal in-stream wake, unchanged


def test_catchup_payload_keys_follow_permission_tail(watches_dir):
    """The ten contractual keys stay at indices 0-9 in their fixed order;
    catchup then catchup_reason are appended AFTER the loop enrichment,
    tree, stale, gate, auto_answered and permission_id — present on EVERY
    wake, single-line valid JSON within the 1000-char budget."""
    contract = ["status", "matched", "session_id", "rearm", "fired_event",
                "outcome", "form_confirmed", "until", "detail", "next_action"]
    result = {
        "status": "done", "matched": "done",
        "fired_event": "session.execution.succeeded", "outcome": "succeeded",
        "form_confirmed": None, "detail": "event session.execution.succeeded",
        "stale": {"age_ms": 0, "last_updated": 1, "source": "session"},
        "tree": {"root": "ses_a", "resolved": 0, "coverage": "full",
                 "fired_session_id": None, "sweep": dict(watcher._EMPTY_SWEEP)},
        "gate": "permission", "auto_answered": "once", "permission_id": "per_1",
        "catchup": "log-replay", "catchup_reason": "replayed",
    }
    payload = watcher._build_payload(result, "ses_a", ["done", "blocked"])
    keys = list(payload.keys())
    assert keys[:10] == contract, f"key order drift: {keys[:10]} != {contract}"
    assert payload["catchup"] == "log-replay"
    assert payload["catchup_reason"] == "replayed"
    for key in ("catchup", "catchup_reason"):
        assert key in payload, f"{key} must be present on every wake"
        assert keys.index(key) > keys.index("permission_id")
        assert keys.index(key) > keys.index("gate")
        assert keys.index(key) > keys.index("auto_answered")
        assert keys.index(key) > keys.index("stale")
        assert keys.index(key) > keys.index("tree")
    assert keys.index("catchup_reason") > keys.index("catchup")
    line = json.dumps(payload)
    assert "\n" not in line
    assert len(line) <= 1000, f"payload line too long: {len(line)} chars"


# --- WAKE-09 replay hardening (10-07 Task 2) --------------------------------
# Validation and degradation edges: a hostile or malformed log body can never
# produce a wake or a parse crash; sequences are monotonic and cursor-safe;
# recovered gates run through 10-06's check-before-answer engine; the replay
# stays bounded and GET-only. Every drop is observable only through the
# counters/reason — never a fabricated wake.


def _replay_msg_frame(session_id="ses_a", seq=52, created=1796666899000):
    """A non-terminal stored entry (message.updated): accepted by validation,
    dispatched without a wake, advances the cursor."""
    return {"id": "evt_m", "created": created, "type": "message.updated",
            "durable": {"seq": seq}, "data": {"sessionID": session_id}}


def test_replay_drops_malformed_and_foreign_events(monkeypatch, capsys,
                                                   watches_dir):
    """Malformed JSON, a non-dict payload, a non-string type and another
    session's done entry are ALL dropped: catchup_reason empty-log, no wake,
    cursor untouched."""
    replay_cursor(watches_dir, last_seq=41)
    foreign = {"id": "evt_x", "created": 1796666899000,
               "type": "session.execution.succeeded",
               "durable": {"seq": 55}, "data": {"sessionID": "ses_b"}}
    raw = ["data: {not json", "data: []", 'data: {"type": 42}',
           "data: " + json.dumps(foreign),
           "data: " + json.dumps(_log_synced_frame(seq=60))]
    fake = _mock_watcher(monkeypatch, frames=[],
                         session={"time": {"created": 1}}, log_raw=raw)
    # Unit level: the reader accepts nothing (the marker is never an event).
    out = watcher.replay_catchup(fake, "ses_a",
                                 {"last_seq": 41, "last_created": 0})
    assert out["mode"] == "state-check" and out["reason"] == "empty-log"
    assert out["events"] == [] and out["entries"] == 0
    # End to end: no wake, the watch arms and times out.
    code = watcher.main(["--session-id", "ses_a", "--watch-id", "watch-a",
                         "--until", "done", "--timeout-ms", "300"])
    out2 = capsys.readouterr().out
    assert code == 2
    lines = [ln for ln in out2.splitlines() if ln.strip()]
    assert len(lines) == 1, f"expected exactly one stdout line, got {lines!r}"
    payload = json.loads(lines[0])
    assert payload["status"] == "timeout"
    assert payload["fired_event"] is None
    assert payload["catchup"] == "state-check"
    assert payload["catchup_reason"] == "empty-log"
    cur = json.loads((watches_dir / "watch-a.cursor.json").read_text())
    assert cur["last_seq"] == 41  # nothing accepted -> cursor untouched


def test_replay_drops_non_monotonic_and_covered_sequences(monkeypatch, capsys,
                                                          watches_dir):
    """Entries at or below the persisted cursor are dropped; within the batch
    only strictly-increasing seqs survive (high-water mark); a lower seq never
    moves the cursor backwards; the terminal wake fires at the highest
    accepted seq."""
    replay_cursor(watches_dir, last_seq=41)
    frames = [
        _log_synced_frame(seq=60),
        _replay_done_frame(seq=41),   # == cursor last_seq: dropped
        _replay_msg_frame(seq=55),    # accepted (high-water -> 55)
        _replay_done_frame(seq=50),   # < high-water: dropped
        _replay_done_frame(seq=60, created=1796666900000),  # accepted -> wake
    ]
    fake = _mock_watcher(monkeypatch, frames=[], log_frames=frames)
    # Unit level: only the monotonic subset survives, in stream order.
    out = watcher.replay_catchup(fake, "ses_a",
                                 {"last_seq": 41, "last_created": 0})
    assert out["mode"] == "log-replay" and out["reason"] == "replayed"
    assert [watcher._event_seq(e) for e in out["events"]] == [55, 60]
    assert out["entries"] == 2 and out["head_seq"] == 60
    # End to end: exactly ONE terminal wake, at the highest accepted seq.
    code = watcher.main(["--session-id", "ses_a", "--watch-id", "watch-a",
                         "--until", "done", "--timeout-ms", "2000"])
    out2 = capsys.readouterr().out
    assert code == 0
    lines = [ln for ln in out2.splitlines() if ln.strip()]
    assert len(lines) == 1, f"expected exactly one stdout line, got {lines!r}"
    payload = json.loads(lines[0])
    assert payload["status"] == "done"
    assert payload["catchup"] == "log-replay"
    assert payload["catchup_reason"] == "replayed"
    cur = json.loads((watches_dir / "watch-a.cursor.json").read_text())
    assert cur["last_seq"] == 60  # never backwards, never the dropped 50


def test_replay_created_fallback_when_seq_absent(monkeypatch, capsys,
                                                 watches_dir):
    """Without a durable.seq the created fallback governs: created ==
    last_created is dropped, created > last_created is accepted."""
    replay_cursor(watches_dir, last_seq=0, last_created=1000)
    no_seq = lambda created, etype: {
        "id": "evt_ns", "created": created, "type": etype,
        "data": {"sessionID": "ses_a"}}
    frames = [
        _log_synced_frame(seq=60),
        no_seq(1000, "message.updated"),          # == last_created: dropped
        no_seq(1001, "session.execution.succeeded"),  # > last_created: wake
    ]
    fake = _mock_watcher(monkeypatch, frames=[], log_frames=frames)
    # Unit level: only the created-1001 entry survives.
    out = watcher.replay_catchup(fake, "ses_a",
                                 {"last_seq": 0, "last_created": 1000})
    assert out["mode"] == "log-replay" and out["reason"] == "replayed"
    assert out["entries"] == 1
    assert watcher._event_created(out["events"][0]) == 1001
    # End to end: the created-1001 done wakes; last_seq stays 0 (no seq).
    code = watcher.main(["--session-id", "ses_a", "--watch-id", "watch-a",
                         "--until", "done", "--timeout-ms", "2000"])
    out2 = capsys.readouterr().out
    assert code == 0
    lines = [ln for ln in out2.splitlines() if ln.strip()]
    assert len(lines) == 1, f"expected exactly one stdout line, got {lines!r}"
    payload = json.loads(lines[0])
    assert payload["status"] == "done"
    cur = json.loads((watches_dir / "watch-a.cursor.json").read_text())
    assert cur["last_created"] == 1001
    assert cur["last_seq"] == 0


def test_replay_error_degrades_and_arms(monkeypatch, capsys, watches_dir):
    """A log stream that raises MID-ITERATION (after yielding a valid done
    entry) and an HTTP-error answer both degrade to state-check/replay-error:
    the partial read is discarded (no fabricated wake), the watch arms
    normally and exits through its timeout path."""
    replay_cursor(watches_dir, last_seq=41)
    # (a) mid-iteration raise after one valid accepted entry.
    fake = _mock_watcher(
        monkeypatch, frames=[], session={"time": {"created": 1}},
        log_frames=[_replay_done_frame(seq=55)],
        log_exc=RuntimeError("log stream died mid-read"))
    code = watcher.main(["--session-id", "ses_a", "--watch-id", "watch-a",
                         "--until", "done", "--timeout-ms", "300"])
    out = capsys.readouterr().out
    assert code == 2  # arms normally -> timeout, never exit 3, no wake
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1, f"expected exactly one stdout line, got {lines!r}"
    payload = json.loads(lines[0])
    assert payload["status"] == "timeout"
    assert payload["fired_event"] is None  # the partial read woke nothing
    assert payload["catchup"] == "state-check"
    assert payload["catchup_reason"] == "replay-error"
    cur = json.loads((watches_dir / "watch-a.cursor.json").read_text())
    assert cur["last_seq"] == 41  # discarded events never advance the cursor
    # (b) HTTP error answer: same degradation, no request beyond the one GET.
    replay_cursor(watches_dir, watch_id="watch-b", last_seq=41)
    fake2 = _mock_watcher(
        monkeypatch, frames=[], session={"time": {"created": 1}},
        log_frames=[_replay_done_frame(seq=55)], log_status=500)
    code2 = watcher.main(["--session-id", "ses_a", "--watch-id", "watch-b",
                          "--until", "done", "--timeout-ms", "300"])
    out2 = capsys.readouterr().out
    assert code2 == 2
    lines2 = [ln for ln in out2.splitlines() if ln.strip()]
    assert len(lines2) == 1
    p2 = json.loads(lines2[0])
    assert p2["status"] == "timeout" and p2["fired_event"] is None
    assert p2["catchup"] == "state-check"
    assert p2["catchup_reason"] == "replay-error"


def test_replay_cap_bounds_events(monkeypatch, capsys, watches_dir):
    """More than REPLAY_MAX_EVENTS entries: the reader stops at the cap and
    reports catchup_reason capped with mode log-replay (at least one was
    accepted); the cursor ends at the cap, no wake fires from the batch."""
    replay_cursor(watches_dir, watch_id="watch-cap", last_seq=0, last_created=1)
    frames = [_log_synced_frame(seq=300)]
    frames += [_replay_msg_frame(seq=i) for i in range(1, 251)]
    fake = _mock_watcher(monkeypatch, frames=[], session={"time": {"created": 1}},
                         log_frames=frames)
    # Unit level: the reader stops exactly at the cap.
    out = watcher.replay_catchup(fake, "ses_a",
                                 {"last_seq": 0, "last_created": 1})
    assert out["mode"] == "log-replay" and out["reason"] == "capped"
    assert out["entries"] == watcher.REPLAY_MAX_EVENTS
    assert [watcher._event_seq(e) for e in out["events"]] == \
        list(range(1, watcher.REPLAY_MAX_EVENTS + 1))
    # End to end: 200 dispatches advance the cursor to the cap; no wake.
    code = watcher.main(["--session-id", "ses_a", "--watch-id", "watch-cap",
                         "--until", "done", "--timeout-ms", "300"])
    out2 = capsys.readouterr().out
    assert code == 2
    lines = [ln for ln in out2.splitlines() if ln.strip()]
    assert len(lines) == 1, f"expected exactly one stdout line, got {lines!r}"
    payload = json.loads(lines[0])
    assert payload["status"] == "timeout"
    assert payload["catchup"] == "log-replay"
    assert payload["catchup_reason"] == "capped"
    cur = json.loads((watches_dir / "watch-cap.cursor.json").read_text())
    assert cur["last_seq"] == watcher.REPLAY_MAX_EVENTS


def _pg_watcher_safe_patch(monkeypatch):
    """Pin the safe class for one test (the production default is fail-closed
    unpinned: SAFE_CLASS_PINNED False / SAFE_ACTIONS empty deny everything)."""
    monkeypatch.setattr(watcher, "SAFE_CLASS_PINNED", True)
    monkeypatch.setattr(watcher, "SAFE_ACTIONS",
                        {"read": ("/root/project/README.md",)})


def test_replay_permission_asked_uses_permission_engine(monkeypatch, capsys,
                                                        watches_dir):
    """A recovered permission.asked goes through 10-06's check-before-answer
    engine, never a second copy of the rules: pending safe -> exactly one
    `once` POST and NO wake; already resolved -> zero POSTs and no wake;
    unreadable state -> escalate: one blocked wake with gate == "permission"
    and zero POSTs. The catchup keys still reflect the replay in every case."""
    _pg_watcher_safe_patch(monkeypatch)
    per_frame = lambda seq: {
        "id": "evt_p", "created": 1796666899000, "type": "permission.asked",
        "durable": {"seq": seq},
        "data": {"id": "per_1", "sessionID": "ses_a", "action": "read",
                 "resources": ["/root/project/README.md"]}}
    argv = ["--session-id", "ses_a", "--watch-id", "watch-g",
            "--until", "done", "--timeout-ms", "300"]

    # (a) pending + pinned-safe: verified, answered `once`, no wake.
    replay_cursor(watches_dir, watch_id="watch-g", last_seq=41)
    fake = _mock_watcher(
        monkeypatch, frames=[], session={"time": {"created": 1}},
        log_frames=[per_frame(55)],
        permission_single={"id": "per_1", "sessionID": "ses_a",
                           "action": "read",
                           "resources": ["/root/project/README.md"]})
    code = watcher.main(argv)
    out = capsys.readouterr().out
    assert code == 2  # no wake from the gate -> timeout
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1
    payload = json.loads(lines[0])
    assert payload["status"] == "timeout"
    assert "gate" not in payload  # the handled gate never wakes
    assert payload["catchup"] == "log-replay"
    assert payload["catchup_reason"] == "replayed"
    assert len(fake.permission_posts) == 1
    assert fake.permission_posts[0]["json"] == {"decision": "once"}
    assert fake.permission_posts[0]["path"].endswith("/permission/per_1/reply")

    # (b) already resolved (404 on the state check): skip, zero POSTs, no wake.
    replay_cursor(watches_dir, watch_id="watch-h", last_seq=41)
    fake2 = _mock_watcher(
        monkeypatch, frames=[], session={"time": {"created": 1}},
        log_frames=[per_frame(55)], permission_single_status=404)
    code2 = watcher.main(["--session-id", "ses_a", "--watch-id", "watch-h",
                          "--until", "done", "--timeout-ms", "300"])
    out2 = capsys.readouterr().out
    assert code2 == 2
    lines2 = [ln for ln in out2.splitlines() if ln.strip()]
    assert len(lines2) == 1
    p2 = json.loads(lines2[0])
    assert p2["status"] == "timeout" and "gate" not in p2
    assert fake2.permission_posts == []  # resolved elsewhere: never POST
    assert p2["catchup_reason"] == "replayed"

    # (c) unreadable state: fail closed — escalate, one blocked wake, zero POSTs.
    # WAKE-07 (10-09): the gate is genuinely pending, so the per-session list is
    # seeded present — wake-time corroboration confirms it and escalates (the
    # unreadable-LIST fail-closed case is proven separately in
    # test_permission_gate.py::test_corroboration_unreadable_list_escalates).
    replay_cursor(watches_dir, watch_id="watch-i", last_seq=41)
    fake3 = _mock_watcher(
        monkeypatch, frames=[], session={"time": {"created": 1}},
        log_frames=[per_frame(55)],
        permissions_by_session={"ses_a": [per_frame(55)["data"]]},
        permission_single_exc=httpx.ReadTimeout("permission state unreadable"))
    code3 = watcher.main(["--session-id", "ses_a", "--watch-id", "watch-i",
                          "--until", "done", "--timeout-ms", "300"])
    out3 = capsys.readouterr().out
    assert code3 == 0
    lines3 = [ln for ln in out3.splitlines() if ln.strip()]
    assert len(lines3) == 1
    p3 = json.loads(lines3[0])
    assert p3["status"] == "blocked"
    assert p3["gate"] == "permission"
    assert p3["auto_answered"] is False
    assert p3["permission_id"] == "per_1"
    assert p3["next_action"] == watcher._NEXT_ACTION_PERMISSION_ESCALATION
    assert fake3.permission_posts == []  # escalation never POSTs
    assert p3["catchup"] == "log-replay"
    assert p3["catchup_reason"] == "replayed"


def test_replay_event_outside_until_is_not_a_wake(monkeypatch, capsys,
                                                  watches_dir):
    """A recovered done with --until blocked is not a wake: it advances the
    cursor and the watch runs to its timeout."""
    replay_cursor(watches_dir, watch_id="watch-u", last_seq=41)
    fake = _mock_watcher(monkeypatch, frames=[], session={"time": {"created": 1}},
                         log_frames=[_replay_done_frame(seq=55)])
    code = watcher.main(["--session-id", "ses_a", "--watch-id", "watch-u",
                         "--until", "blocked", "--timeout-ms", "300"])
    out = capsys.readouterr().out
    assert code == 2
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1, f"expected exactly one stdout line, got {lines!r}"
    payload = json.loads(lines[0])
    assert payload["status"] == "timeout"
    assert payload["fired_event"] is None  # the done was NOT delivered
    assert payload["catchup"] == "log-replay"
    assert payload["catchup_reason"] == "replayed"
    cur = json.loads((watches_dir / "watch-u.cursor.json").read_text())
    assert cur["last_seq"] == 55  # accepted and dispatched, just not a wake


def test_replay_request_is_get_with_after_and_follow_false(monkeypatch,
                                                           watches_dir):
    """The log request is GET-only with `after` a decimal string and `follow`
    "false" — asserted from the fake's recorded requests (prohibition: never
    a non-GET to the log route)."""
    replay_cursor(watches_dir, watch_id="watch-q", last_seq=41)
    fake = _mock_watcher(monkeypatch, frames=[],
                         log_frames=[_log_synced_frame(seq=60)])
    assert watcher.main(["--session-id", "ses_a", "--watch-id", "watch-q",
                         "--until", "done", "--timeout-ms", "300"]) == 2
    assert fake.log_requests == [
        {"method": "GET", "path": "/experimental/session/ses_a/log",
         "params": {"after": "41", "follow": "false"}}]
    params = fake.log_requests[0]["params"]
    assert isinstance(params["after"], str) and params["after"] == "41"
    assert params["follow"] == "false"
    # The param builder itself: decimal string, never a bare int, never true.
    assert watcher._log_route_params(41) == {"after": "41", "follow": "false"}
    assert watcher._log_route_params(None) == {"after": "0", "follow": "false"}
    assert watcher._log_route_params(0) == {"after": "0", "follow": "false"}


def test_replay_catchup_values_are_clamped_to_enums(watches_dir):
    """catchup/catchup_reason are clamped to the plugin-authored enum sets in
    _build_payload: an injected junk value renders state-check/replay-error,
    an absent pair renders the cold-start default none/no-cursor, valid
    members pass through untouched."""
    assert watcher._CATCHUP_MODES == {"log-replay", "state-check", "none"}
    assert watcher._CATCHUP_REASONS == {"no-cursor", "replayed", "empty-log",
                                        "non-sse", "replay-error", "capped"}
    base = {"status": "done", "matched": "done", "detail": "d",
            "fired_event": None, "outcome": None, "form_confirmed": None}
    # junk -> conservative clamp
    p = watcher._build_payload(dict(base, catchup="junk",
                                    catchup_reason="garbage"), "ses_a", ["done"])
    assert p["catchup"] == "state-check" and p["catchup_reason"] == "replay-error"
    # absent -> cold-start default
    p = watcher._build_payload(dict(base), "ses_a", ["done"])
    assert p["catchup"] == "none" and p["catchup_reason"] == "no-cursor"
    # valid members pass through
    p = watcher._build_payload(dict(base, catchup="log-replay",
                                    catchup_reason="replayed"), "ses_a", ["done"])
    assert p["catchup"] == "log-replay" and p["catchup_reason"] == "replayed"


# --- WAKE-09 live re-probe of assumption A2 (10-07 Task 3) -------------------
# Opt-in (HERMES_OPENCODE_LIVE=1) drift guard: the durable-log route is
# re-probed THROUGH PRODUCTION CODE (replay_catchup, never a copy) so the
# check exercises exactly what the watcher ships. It asserts STRUCTURAL
# facts only — the SPA trap (a non-SSE 200) is a hard failure, the reader
# must return an enum-shaped result — and never requires stored entries
# (A2: the store was never observed to carry them; an empty-log result
# PASSES and its observation is printed for the SUMMARY).


def _live_log_content_type(client, session_id):
    """Best-effort content-type capture for the SPA-trap failure message.

    Only evaluated when the non-sse assertion fires (Python evaluates an
    assert message lazily); one extra GET, bounded, never parsed.
    """
    try:
        with client.stream("GET", f"/experimental/session/{session_id}/log",
                           params=watcher._log_route_params(0),
                           timeout=httpx.Timeout(connect=5.0, read=5.0,
                                                 write=None, pool=5.0)) as resp:
            return resp.headers.get("content-type", "?")
    except Exception as e:  # noqa: BLE001 — message enrichment only
        return f"unreadable ({e})"


@LIVE
@pytest.mark.live
def test_live_log_route_probe():
    """Live re-probe of the durable-log route (assumption A2, 10-07 Task 3).

    Lists sessions, picks the first ``ses_`` id, and opens the log route
    through ``replay_catchup`` with a zero cursor. Structural assertions
    only: a ``non-sse`` reason FAILS (the 200 text/html SPA shell is never
    a working replay route — D-12), and the result must be enum-shaped.
    Prints one JSON line ``{session_id, mode, reason, entries, head_seq}``
    so the executor can transcribe A2's current status into the SUMMARY.
    An unreachable service is a clean skip, never a red test.
    """
    try:
        client = watcher._client.build_client(timeout=10.0)
    except Exception as e:  # noqa: BLE001 — config/auth problem -> skip
        pytest.skip(f"live service unavailable: {e}")
    try:
        resp = client.get("/session")
        resp.raise_for_status()
        sessions = resp.json()
    except Exception as e:  # noqa: BLE001 — unreachable service -> skip
        pytest.skip(f"live service unavailable: {e}")
    if isinstance(sessions, dict):  # the payload dict reads ["data"]
        sessions = sessions.get("data")
    session_id = None
    if isinstance(sessions, list):
        for entry in sessions:
            if not isinstance(entry, dict):
                continue
            cand = entry.get("id")
            if (isinstance(cand, str) and cand.startswith("ses_")
                    and watcher._validate_session_id_generic(cand) is None):
                session_id = cand
                break
    if session_id is None:
        pytest.skip("no live ses_ session available to probe the log route")

    out = watcher.replay_catchup(client, session_id,
                                 {"last_seq": 0, "last_created": 0})
    assert out["reason"] != "non-sse", (
        f"SPA trap: GET /experimental/session/{session_id}/log answered a "
        f"non-SSE body (content-type: "
        f"{_live_log_content_type(client, session_id)}) — the route is not "
        f"a working replay route (D-12 / 10-RESEARCH Live Route Verification)")
    assert out["mode"] in watcher._CATCHUP_MODES
    assert out["reason"] in watcher._CATCHUP_REASONS
    # One JSON line: the A2 observation for the SUMMARY (never asserts
    # entries > 0 — an empty store is the expected honest outcome).
    print(json.dumps({"session_id": session_id, "mode": out["mode"],
                      "reason": out["reason"], "entries": out["entries"],
                      "head_seq": out["head_seq"]}))
