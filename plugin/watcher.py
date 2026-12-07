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
next_action. With ``--loop-through-blocked`` (per-call opt-in, WAKE-05/D-02)
blocked is a waypoint instead of a terminal state: the watcher records the
arc, waits for form resolution (in-stream RESOLUTION_EVENTS or the API form
poll), and exits 0 exactly once at done — one wake for the whole arc, under
the single ``--timeout-ms`` global budget (D-05/D-06). It polls the
session/forms API only as a fallback (SSE drop) —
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

# Loop-mode-only resolution events (WAKE-05): live-verified members of the
# v2.4.5 enum that tell the bounded-loop arc the blocked phase ended. Never
# terminal on their own; never subscribed unless loop_through_blocked is on
# (D-02 per-call opt-in — the no-argument subscription list stays 09-01's).
RESOLUTION_EVENTS = {
    "form.replied",
    "form.cancelled",
    "permission.replied",
}


def _subscription_types(loop_through_blocked=False):
    """Deterministic SSE type filter: sorted union of the event tables.

    Sent as repeated ``types`` query parameters (see _iter_sse); a single
    comma-joined string is rejected by OpenCode v2.4.5 with HTTP 400.
    The resolution types join the union only when loop mode is explicitly
    enabled; the no-argument call is byte-identical to the 09-01 list.
    """
    return sorted(set(DONE_EVENTS) | set(BLOCKED_EVENTS)
                  | (RESOLUTION_EVENTS if loop_through_blocked else set()))


POLL_INTERVAL_S = 2.0
# Must stay well above the verified 15 s server heartbeat tick (OpenCode
# Stream.tick("15 seconds")): the old 10.0 aborted every quiet window and
# caused reconnect churn on a live-but-quiet session (Pitfall 2 / T-9-06).
SSE_READ_TIMEOUT_S = 25.0
MAX_CONSECUTIVE_ERRORS = 15


class _DeadlineReached(Exception):
    """Private signal: the run() budget expired.

    Raised by ``_iter_sse`` at the top of every line (comment-only heartbeats
    included) and caught by ``run()`` so a quiet or silent stream exits 2 at
    ``timeout_ms`` instead of churning reconnects or exiting 3 early (T-9-06).
    """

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

# Unconfirmed blocked (form check failed every attempt, D-07/T-9-04): the
# wake must never read as "no form". Plugin-authored constant (T-9-07) —
# verify before answering; never auto-answer (AF-7).
_NEXT_ACTION_UNCONFIRMED_BLOCKED = (
    "Form check could not confirm a pending form; verify with "
    "list_pending_forms(session_id) before calling answer_form, then re-arm "
    "only after the user/orchestrator decides. Never auto-answer (AF-7)."
)

# Mid-arc timeout (WAKE-05/D-06): the single global budget expired while the
# arc was inside a blocked phase — no done seen. Plugin-authored constant
# (T-9-02: never interpolate server text): inspect the session state before
# deciding; never re-arm automatically.
_NEXT_ACTION_MIDARC_TIMEOUT = (
    "Loop arc timed out on the global budget after the session reached "
    "blocked with no done seen. Inspect the session state (list_sessions / "
    "session messages / list_pending_forms) and decide explicitly whether "
    "to re-arm; never auto re-arm."
)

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


def _match_outcome(session, matched):
    """Session outcome for a done match; known outcomes only, else None."""
    if matched != "done" or not isinstance(session, dict):
        return None
    outcome = session.get("outcome")
    return outcome if outcome in ("succeeded", "failed", "interrupted") else None


_FORM_CHECK_ATTEMPTS = 2


def _pending_form_state(client, session_id):
    """Pending-form check returning ``(has_form, confirmed)`` (D-07/T-9-04).

    Up to ``_FORM_CHECK_ATTEMPTS`` GET attempts on the form endpoint; any
    exception continues to the next attempt. A successful response returns
    ``(bool(items), True)``. If every attempt fails the result is
    ``(False, False)`` — unconfirmed, never a silent "no form" (a failed
    check must not read as "not blocked"). An invalid session id returns
    ``(False, False)``.
    """
    bad = _validate_session_id_generic(session_id)
    if bad:
        return (False, False)
    for _ in range(_FORM_CHECK_ATTEMPTS):
        try:
            resp = client.get(f"/session/{session_id}/form")
            resp.raise_for_status()
            payload = resp.json()
            items = payload.get("data", []) if isinstance(payload, dict) else payload
            return (bool(items), True)
        except Exception:
            continue
    return (False, False)


def _check_api(client, session_id, until, session=None):
    """Fallback/periodic check. Returns ``(matched, form_confirmed)``.

    ``matched`` is ``"blocked"`` | ``"done"`` | None; ``form_confirmed`` is
    True/False for a blocked match and None otherwise. The blocked branch is
    evaluated FIRST: a session suspended on a form can carry ``time.idle``,
    so a pending form must outrank the idle marker; a genuinely finished
    session with a stale form self-corrects on the next re-arm (the form list
    empties, done wins). When the form check is unconfirmed and the session is
    not done, the result is a tentative ``("blocked", False)`` — the loud
    fail-open of D-07/T-9-04 (never a silent "not blocked").
    """
    if session is None and ("done" in until or "blocked" in until):
        session = _session_payload(client, session_id)
    session_done = _session_done(session)
    if "blocked" in until:
        has_form, confirmed = _pending_form_state(client, session_id)
        if has_form:
            return ("blocked", True)
        if not confirmed and not session_done:
            return ("blocked", False)
    if "done" in until and session_done:
        return ("done", None)
    return (None, None)


def _poll_resolution(client, session_id, deadline):
    """D-08 API form-poll fallback: True once the pending-form list is
    confirmed empty; False when the global budget expires.

    Used ONLY when no resolution event is observed in-stream (blocked at
    arm time, SSE close, SSE error). Read-only — it never answers a form
    (AF-7) and never interpolates server text (T-9-02). Each poll reuses
    ``_pending_form_state``'s retry semantics: only a CONFIRMED empty list
    resolves the arc; a failed check keeps polling until the deadline.
    """
    while time.monotonic() < deadline:
        has_form, confirmed = _pending_form_state(client, session_id)
        if confirmed and not has_form:
            return True
        time.sleep(min(POLL_INTERVAL_S, max(0.1, deadline - time.monotonic())))
    return False


def _iter_sse(client, types, deadline=None):
    """Yield parsed SSE events (dicts with type/data) for the given types.

    ``deadline`` is a ``time.monotonic()`` budget checked at the top of every
    line — BEFORE the blank/comment/data-prefix skip — so comment-only
    heartbeats also observe it and a quiet stream raises ``_DeadlineReached``
    instead of blocking past the budget (Pitfall 2 / T-9-06).
    """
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
            if deadline is not None and time.monotonic() >= deadline:
                raise _DeadlineReached()
            if not line or line.startswith(":") or not line.startswith("data: "):
                continue
            try:
                ev = json.loads(line[6:])
            except Exception:
                continue
            if isinstance(ev, dict):
                yield ev


def _arc_result(result, arc):
    """Attach the additive loop-mode keys to a run() result (D-04).

    Loop-mode results carry loop_through_blocked/last_status/blocked_reached
    AFTER the contractual key set; non-loop results are returned untouched so
    the 09-02 payload stays byte-identical.
    """
    if not arc.get("loop_through_blocked"):
        return result
    result["loop_through_blocked"] = True
    result["last_status"] = arc.get("last_status")
    result["blocked_reached"] = arc.get("blocked_reached")
    return result


def _timeout_result(arc):
    """Timeout exit result with arc context (D-06, WAKE-05).

    Mid-arc expiry — the global budget ran out after blocked was reached
    with no done seen — carries the distinct detail ``global timeout
    mid-arc``, the arc's form_confirmed, and the plugin-authored
    ``_NEXT_ACTION_MIDARC_TIMEOUT`` guidance (inspect before deciding, never
    auto re-arm; T-9-02: no server text). ``rearm`` is always the timeout
    map member ``drop``. Non-loop and pre-blocked expiry keep the exact
    09-02 result shape; arc keys are attached only when loop mode is on
    (D-04). Every timeout exit in run() routes through here.
    """
    midarc = bool(arc.get("blocked_reached")) and bool(arc.get("loop_through_blocked"))
    result = {
        "status": "timeout",
        "matched": None,
        "detail": "global timeout mid-arc" if midarc else "timeout",
        "fired_event": None,
        "outcome": None,
        "form_confirmed": arc.get("form_confirmed") if midarc else None,
        "rearm": _REARM_BY_STATUS["timeout"],
        "next_action": (_NEXT_ACTION_MIDARC_TIMEOUT if midarc
                        else _NEXT_ACTION_BY_STATUS["timeout"]),
    }
    return _arc_result(result, arc)


def run(session_id, until, timeout_ms, loop_through_blocked=False):
    """Block until the session matches an `until` state, timeout, or error.

    Returns (exit_code, result_dict) where result_dict always carries
    status, matched, detail, fired_event, outcome, form_confirmed.
    Exit codes: 0 matched, 2 timeout, 3 error.

    ``loop_through_blocked`` (WAKE-05/D-02, per-call opt-in, default OFF)
    turns the watch into one bounded arc: a blocked match is a WAYPOINT
    (recorded in the local ``arc`` dict, never terminal, never a wake),
    resolution events mark the session working again, and the process exits
    0 exactly once at done. ``timeout_ms`` is the SINGLE global budget for
    the whole blocked->done arc (D-05); a mid-arc expiry exits 2 with the
    arc state (D-06). Non-loop behavior is unchanged.
    """
    bad = _validate_session_id_generic(session_id)
    if bad:
        return 3, _mk_result("error", None, bad)
    until = list(until or ["done", "blocked"])
    loop_through_blocked = bool(loop_through_blocked)
    # Arc state lives ONLY inside this call (D-02: no module-level state, no
    # persistent config) — one dict per watch, never shared across sessions.
    arc = {"blocked_reached": False, "last_status": None,
           "form_confirmed": None, "loop_through_blocked": loop_through_blocked}
    deadline = time.monotonic() + max(timeout_ms, 1) / 1000.0
    types = _subscription_types(loop_through_blocked)
    errors = 0
    with _client.build_client(timeout=15.0) as client:
        # Fail fast on an unknown session id instead of waiting forever.
        try:
            initial = _session_payload(client, session_id)
        except Exception as e:
            return 3, _mk_result("error", None, f"session {session_id} not reachable: {e}")
        if initial is None:
            return 3, _mk_result("error", None, f"session {session_id} not found")

        matched, form_confirmed = _check_api(client, session_id, until, session=initial)
        if matched == "done":
            return 0, _arc_result(_mk_result("done", "done", "already in target state",
                                             outcome=_match_outcome(initial, matched),
                                             form_confirmed=form_confirmed), arc)
        if matched == "blocked" and loop_through_blocked:
            # Already blocked at arm time: enter the arc instead of waking
            # (WAKE-05). D-08 fallback: poll the form API until the list is
            # confirmed empty (never answer a form — AF-7), then listen for
            # done under the single global budget (D-05).
            arc["blocked_reached"] = True
            arc["last_status"] = "blocked"
            arc["form_confirmed"] = form_confirmed
            if _poll_resolution(client, session_id, deadline):
                arc["last_status"] = "working"
                arc["form_confirmed"] = None
            else:
                return 2, _timeout_result(arc)
        elif matched:
            return 0, _arc_result(_mk_result(matched, matched, "already in target state",
                                             outcome=_match_outcome(initial, matched),
                                             form_confirmed=form_confirmed), arc)

        while time.monotonic() < deadline:
            try:
                for ev in _iter_sse(client, types, deadline):
                    errors = 0
                    if _event_session_id(ev) != session_id:
                        continue
                    etype = str(ev.get("type") or "")
                    if etype in DONE_EVENTS and ("done" in until or loop_through_blocked):
                        return 0, _arc_result(_mk_result("done", "done", f"event {etype}",
                                                         fired_event=etype,
                                                         outcome=etype.rsplit(".", 1)[-1]), arc)
                    if etype in BLOCKED_EVENTS:
                        if not loop_through_blocked:
                            if "blocked" in until:
                                return 0, _arc_result(_mk_result("blocked", "blocked", f"event {etype}",
                                                                 fired_event=etype, form_confirmed=True), arc)
                        else:
                            # Loop mode: blocked is a waypoint, never a wake
                            # (WAKE-05/D-06). In-stream blocked is confirmed
                            # by definition (D-08) — keep listening for the
                            # resolution / done.
                            arc["blocked_reached"] = True
                            arc["last_status"] = "blocked"
                            arc["form_confirmed"] = True
                            continue
                    if etype in RESOLUTION_EVENTS and loop_through_blocked:
                        # Resolution observed in-stream (primary path, D-08):
                        # the blocked phase ended, the session is working
                        # again — keep listening for done, never terminal.
                        arc["last_status"] = "working"
                        arc["form_confirmed"] = None
                        continue
                    if time.monotonic() >= deadline:
                        break
                # SSE stream ended/closed without a terminal event. Re-check
                # the deadline BEFORE the API fallback so an expired budget
                # never churns another cycle (T-9-06).
                if time.monotonic() >= deadline:
                    break
                sess = _session_payload(client, session_id)
                matched, form_confirmed = _check_api(client, session_id, until, session=sess)
                if matched == "done":
                    return 0, _arc_result(_mk_result("done", "done", "api check after SSE close",
                                                     outcome=_match_outcome(sess, matched),
                                                     form_confirmed=form_confirmed), arc)
                if matched == "blocked" and loop_through_blocked:
                    # Loop mode: a blocked match after an SSE close is a
                    # waypoint, not a wake — D-08 form-poll fallback before
                    # reconnecting (never answer a form — AF-7).
                    arc["blocked_reached"] = True
                    arc["last_status"] = "blocked"
                    arc["form_confirmed"] = form_confirmed
                    if _poll_resolution(client, session_id, deadline):
                        arc["last_status"] = "working"
                        arc["form_confirmed"] = None
                        continue
                    return 2, _timeout_result(arc)
                if matched:
                    return 0, _arc_result(_mk_result(matched, matched, "api check after SSE close",
                                                     outcome=_match_outcome(sess, matched),
                                                     form_confirmed=form_confirmed), arc)
                # IN-04: clean close with no match — back off before
                # reconnecting (mirror the error path), clamped to deadline.
                time.sleep(min(POLL_INTERVAL_S, max(0.1, deadline - time.monotonic())))
            except _DeadlineReached:
                # Budget expired (per-line check in _iter_sse): exit 2, never
                # exit 3 (T-9-06); mid-arc carries the arc state (D-06).
                return 2, _timeout_result(arc)
            except Exception:
                # An expired budget must never be reported as exit 3: check
                # the deadline BEFORE counting the error (T-9-06).
                if time.monotonic() >= deadline:
                    return 2, _timeout_result(arc)
                errors += 1
                if errors > MAX_CONSECUTIVE_ERRORS:
                    return 3, _mk_result("error", None, "OpenCode event stream unreachable")
                try:
                    sess = _session_payload(client, session_id)
                    matched, form_confirmed = _check_api(client, session_id, until, session=sess)
                    if matched == "done":
                        return 0, _arc_result(_mk_result("done", "done", "api check after SSE error",
                                                         outcome=_match_outcome(sess, matched),
                                                         form_confirmed=form_confirmed), arc)
                    if matched == "blocked" and loop_through_blocked:
                        # Loop mode: blocked after an SSE error is a waypoint —
                        # D-08 form-poll fallback; on success fall through to
                        # the backoff sleep and reconnect (no wake).
                        arc["blocked_reached"] = True
                        arc["last_status"] = "blocked"
                        arc["form_confirmed"] = form_confirmed
                        if not _poll_resolution(client, session_id, deadline):
                            return 2, _timeout_result(arc)
                        arc["last_status"] = "working"
                        arc["form_confirmed"] = None
                    elif matched:
                        return 0, _arc_result(_mk_result(matched, matched, "api check after SSE error",
                                                         outcome=_match_outcome(sess, matched),
                                                         form_confirmed=form_confirmed), arc)
                except Exception:
                    pass
                time.sleep(min(POLL_INTERVAL_S, max(0.1, deadline - time.monotonic())))
    return 2, _timeout_result(arc)


def _build_payload(result, session_id, until):
    """Single-line wake payload, essentials first (D-04 / WAKE-06 minimal).

    ``status`` uses the unified done|blocked|timeout|error vocabulary;
    ``matched`` is kept as the additive alias of the matched state.
    ``rearm``/``next_action`` come from the constant maps only.
    The contractual ten keys are emitted in the fixed essentials-first order
    finalized by 09-04 (WAKE-06/D-04): status, matched, session_id, rearm,
    fired_event, outcome, form_confirmed, until, detail, next_action.
    Loop-mode results (D-04 additive enrichment) append loop_through_blocked,
    last_status, blocked_reached AFTER that contractual key set.
    """
    status = result.get("status") or "error"
    next_action = _NEXT_ACTION_BY_STATUS.get(status, "")
    if status == "blocked" and result.get("form_confirmed") is False:
        # Unconfirmed blocked (form check failed): verify-first guidance
        # (D-07/T-9-04), distinct from the confirmed-form next_action.
        next_action = _NEXT_ACTION_UNCONFIRMED_BLOCKED
    if (result.get("loop_through_blocked") and result.get("blocked_reached")
            and status == "timeout"):
        # Mid-arc expiry (D-06): the global budget ran out inside the blocked
        # phase — inspect-before-deciding guidance, never auto re-arm.
        next_action = _NEXT_ACTION_MIDARC_TIMEOUT
    # Essentials-first order (WAKE-06/D-04): under the gateway's default
    # `concise` verbosity the wake is ONE line, so the D-04 snapshot
    # (fired_event/outcome/form_confirmed) and the `rearm` decision must
    # precede the free-text `detail` — truncation can then never eat the
    # contractual snapshot. `until`/`detail` sit just before `next_action`.
    payload = {
        "status": status,
        "matched": result.get("matched"),
        "session_id": session_id,
        "rearm": _REARM_BY_STATUS.get(status, "drop"),
        "fired_event": result.get("fired_event"),
        "outcome": result.get("outcome"),
        "form_confirmed": result.get("form_confirmed"),
        "until": until,
        "detail": _safe_line(result.get("detail")),
        "next_action": next_action,
    }
    if result.get("loop_through_blocked"):
        # Additive arc enrichment, single-line safe (D-04): the contractual
        # snapshot above stays first and unchanged.
        payload["loop_through_blocked"] = True
        payload["last_status"] = result.get("last_status")
        payload["blocked_reached"] = result.get("blocked_reached")
    return payload


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--session-id", required=True)
    parser.add_argument("--until", default="done,blocked",
                        help="comma-separated statuses (done,blocked,...)")
    parser.add_argument("--timeout-ms", type=int, default=1800000)
    parser.add_argument("--loop-through-blocked", action="store_true",
                        help="opt-in bounded loop (WAKE-05/D-02): blocked is a "
                             "waypoint, not terminal; --timeout-ms is the whole "
                             "blocked->done arc budget; exactly one wake at done")
    args = parser.parse_args(argv)
    until = [u.strip() for u in str(args.until).split(",") if u.strip()]
    code, result = run(args.session_id, until, args.timeout_ms,
                       loop_through_blocked=args.loop_through_blocked)
    # Exactly one stdout line: the wake payload the gateway delivers.
    print(json.dumps(_build_payload(result, args.session_id, until)))
    return code


if __name__ == "__main__":
    sys.exit(main())
