"""OpenCode-native wake waiter for watch_session (token-free, no LLM).

Run as ``python <plugin>/tools.py watch --session-id <id> --until
done,blocked --timeout-ms <ms>`` (see watch_session in tools.py) — by file
path, not ``-m``, so it works from any cwd.

The gateway runs this command as a background terminal with
notify-on-complete (the only wake channel — AF-1/AF-2: no resident daemon,
no CLI injection). The waiter consumes the OpenCode SSE stream
(``GET /event``, filtered to the target session) and exits 0 as soon as the
session reaches one of the requested terminal states (done|blocked),
printing exactly one single-line JSON wake payload: status, matched,
session_id, rearm, until, detail, fired_event, outcome, form_confirmed,
next_action. It polls the session/forms API only as a fallback (SSE drop) —
plain HTTP, zero LLM tokens. It never answers forms itself (AF-7): on a
blocked wake the orchestrator (LLM, woken by the gateway) calls
``list_pending_forms``/``answer_form`` and re-arms the watch per the
payload's ``rearm``/``next_action``.

Exit codes: 0 = matched an ``until`` state, 2 = timeout, 3 = error
(session not found / unreachable after retries).

herdr is NOT involved here: it is only a launch workaround (OpenCode #6573
shell-tool freeze). Once OpenCode is patched, launching can go fully
REST-native and this watcher keeps working unchanged.
"""
import argparse
import json
import re
import sys
import time

try:
    from . import client as _client
except ImportError:  # direct import / script run
    import client as _client

# Live-verified OpenCode v2.4.5 event tables (dumped 2026-12-07; frozen in
# tests/fixtures/opencode_event_types_v2.4.5.json). Every member below is a
# member of the live enum — the phantom names removed by WAKE-01 are NOT
# aliased here; they do not exist on the server.
DONE_EVENTS = {
    "session.execution.succeeded": "done",
    "session.execution.failed": "done",
    "session.execution.interrupted": "done",
}

BLOCKED_EVENTS = {
    "form.created": "blocked",
    "permission.asked": "blocked",
}


def _subscription_types():
    """Deterministic SSE type filter: sorted union of the event tables.

    Sent as repeated ``types`` query parameters (see _iter_sse); a single
    comma-joined string is rejected by OpenCode v2.4.5 with HTTP 400.
    """
    return sorted(set(DONE_EVENTS) | set(BLOCKED_EVENTS))


POLL_INTERVAL_S = 2.0
SSE_READ_TIMEOUT_S = 10.0
MAX_CONSECUTIVE_ERRORS = 15

# Machine-readable re-arm rule (D-03): exactly re-arm-fresh | drop.
_REARM_BY_STATUS = {
    "done": "drop",
    "blocked": "re-arm-fresh",
    "timeout": "drop",
    "error": "drop",
}

# Human-readable guidance, plugin-authored constants only (T-9-02): server-
# derived text must never be interpolated into these.
_NEXT_ACTION_BY_STATUS = {
    "done": "Do not re-arm; read the session outcome (list_sessions / session messages).",
    "blocked": "Call list_pending_forms(session_id), then answer_form(...), then re-arm the watch.",
    "timeout": "Inspect the session state and decide explicitly whether to re-arm.",
    "error": "Fix connectivity or the session id, then re-arm deliberately.",
}

# Defense in depth (WR-01): session_id is interpolated into REST paths.
# The waiter command is armed with a validated id, but reject any
# path-steering value here too so a direct invocation can't build a bad URL.
_GENERIC_ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")


def _validate_session_id_generic(session_id) -> str | None:
    if not isinstance(session_id, str) or not _GENERIC_ID_RE.match(session_id):
        return f"session_id {session_id!r} has invalid format"
    return None


def _event_session_id(event):
    """Session id carried by an SSE event, or None.

    Live-verified v2.4.5: most events nest the id at ``data.sessionID``,
    but ``form.created`` nests it at ``data.form.sessionID`` — without the
    fallback, blocked detection would silently never match.
    """
    if not isinstance(event, dict):
        return None
    data = event.get("data")
    if not isinstance(data, dict):
        return None
    sid = data.get("sessionID")
    if sid is not None:
        return sid
    form = data.get("form")
    if isinstance(form, dict):
        return form.get("sessionID")
    return None


def _safe_line(value, limit=300):
    """Coerce untrusted text to a bounded single line (T-9-02)."""
    text = "" if value is None else str(value)
    text = text.replace("\r", " ").replace("\n", " ")
    if len(text) > limit:
        text = text[:limit]
    return text


def _mk_result(status, matched, detail, fired_event=None, outcome=None,
               form_confirmed=None):
    """Build a run() result dict; the six contract keys are always present."""
    return {
        "status": status,
        "matched": matched,
        "detail": detail,
        "fired_event": fired_event,
        "outcome": outcome,
        "form_confirmed": form_confirmed,
    }


def _session_payload(client, session_id):
    bad = _validate_session_id_generic(session_id)
    if bad:
        raise ValueError(bad)
    resp = client.get(f"/session/{session_id}")
    resp.raise_for_status()
    payload = resp.json()
    sess = payload.get("data", payload) if isinstance(payload, dict) else payload
    return sess if isinstance(sess, dict) else None


def _session_done(session):
    """Done = time.idle set after time.busy (same rule as tools._api_session_status)."""
    if not isinstance(session, dict):
        return False
    t = session.get("time") if isinstance(session.get("time"), dict) else {}
    return bool(t.get("idle") and t.get("busy", 0) > t.get("created", 0))


def _has_pending_form(client, session_id):
    bad = _validate_session_id_generic(session_id)
    if bad:
        return False
    try:
        resp = client.get(f"/session/{session_id}/form")
        resp.raise_for_status()
        payload = resp.json()
        items = payload.get("data", []) if isinstance(payload, dict) else payload
        return bool(items)
    except Exception:
        return False


def _check_api(client, session_id, until):
    """Fallback/periodic check. Returns a matched status or None."""
    if "blocked" in until and _has_pending_form(client, session_id):
        return "blocked"
    if "done" in until and _session_done(_session_payload(client, session_id)):
        return "done"
    return None


def _iter_sse(client, types):
    """Yield parsed SSE events (dicts with type/data) for the given types."""
    import httpx

    # Repeated ``types`` query parameters (live-verified v2.4.5 wire
    # format): one ("types", <type>) tuple per subscribed type, never a
    # single comma-joined string (HTTP 400). Empty set sends no param.
    params = [("types", t) for t in types] if types else []
    with client.stream("GET", "/event", params=params,
                       timeout=httpx.Timeout(connect=5.0, read=SSE_READ_TIMEOUT_S,
                                             write=None, pool=5.0)) as resp:
        resp.raise_for_status()
        for line in resp.iter_lines():
            if not line or line.startswith(":") or not line.startswith("data: "):
                continue
            try:
                ev = json.loads(line[6:])
            except Exception:
                continue
            if isinstance(ev, dict):
                yield ev


def run(session_id, until, timeout_ms):
    """Block until the session matches an `until` state, timeout, or error.

    Returns (exit_code, result_dict) where result_dict always carries
    status, matched, detail, fired_event, outcome, form_confirmed.
    Exit codes: 0 matched, 2 timeout, 3 error.
    """
    bad = _validate_session_id_generic(session_id)
    if bad:
        return 3, _mk_result("error", None, bad)
    until = list(until or ["done", "blocked"])
    deadline = time.monotonic() + max(timeout_ms, 1) / 1000.0
    types = _subscription_types()
    errors = 0
    with _client.build_client(timeout=15.0) as client:
        # Fail fast on an unknown session id instead of waiting forever.
        try:
            initial = _session_payload(client, session_id)
        except Exception as e:
            return 3, _mk_result("error", None, f"session {session_id} not reachable: {e}")
        if initial is None:
            return 3, _mk_result("error", None, f"session {session_id} not found")

        matched = _check_api(client, session_id, until)
        if matched:
            return 0, _mk_result(matched, matched, "already in target state",
                                 form_confirmed=True if matched == "blocked" else None)

        while time.monotonic() < deadline:
            try:
                for ev in _iter_sse(client, types):
                    errors = 0
                    if _event_session_id(ev) != session_id:
                        continue
                    etype = str(ev.get("type") or "")
                    if etype in DONE_EVENTS and "done" in until:
                        return 0, _mk_result("done", "done", f"event {etype}",
                                             fired_event=etype,
                                             outcome=etype.rsplit(".", 1)[-1])
                    if etype in BLOCKED_EVENTS and "blocked" in until:
                        return 0, _mk_result("blocked", "blocked", f"event {etype}",
                                             fired_event=etype, form_confirmed=True)
                    if time.monotonic() >= deadline:
                        break
                # SSE stream ended/closed without a terminal event: fall
                # back to an API check, then reconnect the stream.
                matched = _check_api(client, session_id, until)
                if matched:
                    return 0, _mk_result(matched, matched, "api check after SSE close",
                                         form_confirmed=True if matched == "blocked" else None)
                # IN-04: clean close with no match — back off before
                # reconnecting (mirror the error path), clamped to deadline.
                time.sleep(min(POLL_INTERVAL_S, max(0.1, deadline - time.monotonic())))
            except Exception:
                errors += 1
                if errors > MAX_CONSECUTIVE_ERRORS:
                    return 3, _mk_result("error", None, "OpenCode event stream unreachable")
                try:
                    matched = _check_api(client, session_id, until)
                    if matched:
                        return 0, _mk_result(matched, matched, "api check after SSE error",
                                             form_confirmed=True if matched == "blocked" else None)
                except Exception:
                    pass
                time.sleep(min(POLL_INTERVAL_S, max(0.1, deadline - time.monotonic())))
    return 2, _mk_result("timeout", None, "timeout")


def _build_payload(result, session_id, until):
    """Single-line wake payload, essentials first (D-04 / WAKE-06 minimal).

    ``status`` uses the unified done|blocked|timeout|error vocabulary;
    ``matched`` is kept as the additive alias of the matched state.
    ``rearm``/``next_action`` come from the constant maps only.
    """
    status = result.get("status") or "error"
    return {
        "status": status,
        "matched": result.get("matched"),
        "session_id": session_id,
        "rearm": _REARM_BY_STATUS.get(status, "drop"),
        "until": until,
        "detail": _safe_line(result.get("detail")),
        "fired_event": result.get("fired_event"),
        "outcome": result.get("outcome"),
        "form_confirmed": result.get("form_confirmed"),
        "next_action": _NEXT_ACTION_BY_STATUS.get(status, ""),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--session-id", required=True)
    parser.add_argument("--until", default="done,blocked",
                        help="comma-separated statuses (done,blocked,...)")
    parser.add_argument("--timeout-ms", type=int, default=1800000)
    args = parser.parse_args(argv)
    until = [u.strip() for u in str(args.until).split(",") if u.strip()]
    code, result = run(args.session_id, until, args.timeout_ms)
    # Exactly one stdout line: the wake payload the gateway delivers.
    print(json.dumps(_build_payload(result, args.session_id, until)))
    return code


if __name__ == "__main__":
    sys.exit(main())
