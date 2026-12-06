"""OpenCode-native wake waiter for watch_session (token-free, no LLM).

Run as ``python <plugin>/tools.py watch --session-id <id> --until
done,blocked --timeout-ms <ms>`` (see watch_session in tools.py) — by file
path, not ``-m``, so it works from any cwd.

The waiter is a plain detached subprocess: it consumes the OpenCode SSE
stream (``GET /event``, already used by subscribe_events) filtered to the
target session, and exits 0 as soon as the session reaches one of the
requested terminal states (done|blocked). It polls the session/forms API
only as a fallback (SSE drop, or every ``--poll-interval`` seconds — still
plain HTTP, zero LLM tokens). It never answers forms itself: on a blocked
wake the orchestrator (LLM, woken by the gateway) calls
``list_pending_forms``/``answer_form`` and re-arms the watch.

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

TERMINAL_EVENTS = {
    "session.execution.succeeded": "done",
    "session.execution.done": "done",
    "session.execution.completed": "done",
    "session.execution.finished": "done",
    "session.execution.failed": "done",
    "session.execution.interrupted": "done",
    "session.execution.canceled": "done",
    "session.execution.cancelled": "done",
}

POLL_INTERVAL_S = 2.0
SSE_READ_TIMEOUT_S = 10.0
MAX_CONSECUTIVE_ERRORS = 15

# Defense in depth (WR-01): session_id is interpolated into REST paths.
# The detached waiter is spawned with a validated id, but reject any
# path-steering value here too so a direct invocation can't build a bad URL.
_GENERIC_ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")


def _validate_session_id_generic(session_id) -> str | None:
    if not isinstance(session_id, str) or not _GENERIC_ID_RE.match(session_id):
        return f"session_id {session_id!r} has invalid format"
    return None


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

    query = {"types": ",".join(types)} if types else {}
    with client.stream("GET", "/event", params=query,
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

    Returns (exit_code, matched_status|None, detail)."""
    bad = _validate_session_id_generic(session_id)
    if bad:
        return 3, None, bad
    until = list(until or ["done", "blocked"])
    deadline = time.monotonic() + max(timeout_ms, 1) / 1000.0
    types = list(TERMINAL_EVENTS) + ["session.status", "session.updated",
                                     "question.created", "question.asked"]
    errors = 0
    with _client.build_client(timeout=15.0) as client:
        # Fail fast on an unknown session id instead of waiting forever.
        try:
            initial = _session_payload(client, session_id)
        except Exception as e:
            return 3, None, f"session {session_id} not reachable: {e}"
        if initial is None:
            return 3, None, f"session {session_id} not found"

        matched = _check_api(client, session_id, until)
        if matched:
            return 0, matched, "already in target state"

        while time.monotonic() < deadline:
            try:
                for ev in _iter_sse(client, types):
                    errors = 0
                    data = ev.get("data") if isinstance(ev.get("data"), dict) else {}
                    if data.get("sessionID") != session_id:
                        continue
                    etype = str(ev.get("type") or "")
                    if etype in TERMINAL_EVENTS:
                        status = TERMINAL_EVENTS[etype]
                        if status in until:
                            return 0, status, f"event {etype}"
                    if time.monotonic() >= deadline:
                        break
                # SSE stream ended/closed without a terminal event: fall
                # back to an API check, then reconnect the stream.
                matched = _check_api(client, session_id, until)
                if matched:
                    return 0, matched, "api check after SSE close"
                # IN-04: clean close with no match — back off before
                # reconnecting (mirror the error path), clamped to deadline.
                time.sleep(min(POLL_INTERVAL_S, max(0.1, deadline - time.monotonic())))
            except Exception:
                errors += 1
                if errors > MAX_CONSECUTIVE_ERRORS:
                    return 3, None, "OpenCode event stream unreachable"
                try:
                    matched = _check_api(client, session_id, until)
                    if matched:
                        return 0, matched, "api check after SSE error"
                except Exception:
                    pass
                time.sleep(min(POLL_INTERVAL_S, max(0.1, deadline - time.monotonic())))
    return 2, None, "timeout"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--session-id", required=True)
    parser.add_argument("--until", default="done,blocked",
                        help="comma-separated statuses (done,blocked,...)")
    parser.add_argument("--timeout-ms", type=int, default=1800000)
    args = parser.parse_args(argv)
    until = [u.strip() for u in str(args.until).split(",") if u.strip()]
    code, matched, detail = run(args.session_id, until, args.timeout_ms)
    print(json.dumps({"status": "matched" if code == 0 else "timeout" if code == 2 else "error",
                      "matched": matched, "session_id": args.session_id,
                      "until": until, "detail": detail}))
    return code


if __name__ == "__main__":
    sys.exit(main())
