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
payload's ``rearm``/``next_action``. With ``--tree`` (per-call opt-in,
WAKE-10) the watch covers the session's parentID descendant closure — one
``GET /session`` scan at arm time, re-resolved in place on ``session.created``
— so a sub-agent's event wakes the ROOT watch once; every wake then carries an
additive ``tree`` coverage object (root/resolved/coverage/fired_session_id)
appended after the contractual keys. A re-armed watch is persistent
(WAKE-07/WAKE-09): it replays the durable session-log window from its
persisted cursor — ``GET /experimental/session/<id>/log``, content-type
guarded against the text/html SPA trap, bounded and GET-only — recovers the
events it missed while it was down through the SAME dispatch rules as the
live stream, and every wake states the catch-up path in the additive
``catchup``/``catchup_reason`` tail (log-replay or the mandatory
state-check — never silent; A2: the state check stays authoritative).

Exit codes: 0 = matched an ``until`` state, 2 = timeout or ``cancelled``
(additive status on the same exit code, D-08: a displaced/replaced waiter),
3 = error (session not found / unreachable after retries).

herdr is NOT involved here: it is only a launch workaround (OpenCode #6573
shell-tool freeze). Once OpenCode is patched, launching can go fully
REST-native and this watcher keeps working unchanged.
"""
import argparse
import json
import math
import os
import random
import re
import sys
import tempfile
import time
from pathlib import Path

try:
    from . import client as _client
    from . import session_state as _session_state
except ImportError:  # direct import / script run
    import client as _client
    import session_state as _session_state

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

# --- Tree watch (WAKE-10 / D-04+D-05) ------------------------------------
# A tree watch covers the root's FULL parentID descendant closure, resolved
# from ONE GET /session scan at arm time — there is no children route
# (D-05 live verification; the session-list scan IS the mechanism).
# Semantics are the PORTED stopgap resolver (do not re-invent,
# D-04): 12-level BFS cap, root excluded (E-19 role-split — this process
# already covers the root), cross-project isolation, time.updated freshness
# with a missing value treated as fresh, missing parentID tolerated, cycles
# terminate. Field evidence E-14: form frm_2548b08ee0016MlQZkMpkbi0aj lived
# on child session ses_dab7cdc71ffeofVhJlbTKvRTUi while the orchestrator's
# /form and /permission returned [] — a root-only watch is blind to it.
TREE_MAX_LEVELS = 12
TREE_MAX_AGE_MS = 24 * 3600 * 1000
# WAKE-12 (13-02): HARD CAP on the tree.children representation — PO decision
# 2026-12-11 (flagged deviation from the OQ3 "no invented cap" lock; research
# A2 anticipated it: the 1000-char concise budget cannot hold with 12
# realistic children — measured 1444 chars uncapped). Resolver order kept,
# >= 1 child always observable (AC1), tree.resolved still counts EVERY
# descendant regardless of the cap. The hard cap alone is not sufficient
# with realistic ~30-char ids/names (measured 1038 with cap 5 — the
# synthesized tree's fired_session_id/sweep members ride too), so main()
# applies the budget-aware tail trim below on top of this cap.
TREE_CHILDREN_MAX = 5
# The 09-04/WAKE-06 concise-mode budget (watcher main() print path). A
# supervising wake that still exceeds it drops children from the tail
# (resolver order, >= 1 kept) — budget-aware cap, PO decision 2026-12-11.
CONCISE_BUDGET_CHARS = 1000
# The only event that can signal a possibly-new descendant. It joins the SSE
# subscription ONLY when tree mode is on, so the no-argument and loop-mode
# subscription lists stay byte-identical to their previous wire format.
TREE_REFRESH_EVENTS = {"session.created"}


def _subscription_types(loop_through_blocked=False, tree=False):
    """Deterministic SSE type filter: sorted union of the event tables.

    Sent as repeated ``types`` query parameters (see _iter_sse); a single
    comma-joined string is rejected by OpenCode v2.4.5 with HTTP 400.
    The resolution types join the union only when loop mode is explicitly
    enabled, and ``session.created`` only when tree mode is explicitly
    enabled (WAKE-10); the no-argument call is byte-identical to the
    09-01 list.
    """
    return sorted(set(DONE_EVENTS) | set(BLOCKED_EVENTS)
                  | (RESOLUTION_EVENTS if loop_through_blocked else set())
                  | (TREE_REFRESH_EVENTS if tree else set()))


POLL_INTERVAL_S = 2.0
# Must stay well above the verified 15 s server heartbeat tick (OpenCode
# Stream.tick("15 seconds")): the old 10.0 aborted every quiet window and
# caused reconnect churn on a live-but-quiet session (Pitfall 2 / T-9-06).
SSE_READ_TIMEOUT_S = 25.0
MAX_CONSECUTIVE_ERRORS = 15

# Issue #8 (permission settle window): before ANY permission escalation wake,
# the watcher sleeps this many seconds (bounded by the watch monotonic
# deadline and displacement), then RE-corroborates the frame's own pending
# permission AND the pending forms — a gate resolved in the TOCTOU window
# between the initial corroboration and the wake no longer fires a false
# blocked wake. Overridable at runtime via the ``HERMES_PERMISSION_SETTLE_S``
# env var (non-negative finite float; invalid/unset falls back to this
# constant, read at call time by ``_permission_settle_s()``). The settle is
# GET-only: it never POSTs and never auto-answers anything.
PERMISSION_SETTLE_S = 5.0

# WAKE-11 (10-05 / D-07): the stale poller's OWN cadence. It is independent of
# the SSE error budget — it never feeds or reads MAX_CONSECUTIVE_ERRORS
# (Pitfall 5): a quiet window polls for staleness without counting as a stream
# error, and a stale tick never resets the SSE error counter.
STALE_POLL_INTERVAL_S = 60.0
# Issue #17 — silent status-poll watchdog mode. GET-only, token-free: the
# watcher issues ONE session GET + ONE /session scan + the pending-form and
# pending-permission lists per tick, NEVER a POST (AF-7: nothing is ever
# auto-answered), and no LLM call exists in this process (verifiable from the
# armed argv — the gateway background terminal runs this file alone). The
# defaults below are PER-WATCH parameters (each watch carries its own copy in
# its registry entry); they are fallbacks for the CLI/tool layer only, never
# shared mutable state.
POLL_BASE_INTERVAL_S = 15.0
POLL_JITTER_S = 15.0
POLL_STAGNATION_MS = 1800000
# Clamps for the per-watch poll parameters (hard requirement, issue #17):
# base 0.05..3600 s, jitter 0..3600 s, stagnation 1000..86400000 ms.
_POLL_BASE_MIN_S = 0.05
_POLL_BASE_MAX_S = 3600.0
_POLL_JITTER_MIN_S = 0.0
_POLL_JITTER_MAX_S = 3600.0
_POLL_STAGNATION_MIN_MS = 1000
_POLL_STAGNATION_MAX_MS = 86400000

# WAKE-09 (10-07 / D-12+A2): bounded, GET-only replay of the durable session
# log (GET /experimental/session/<id>/log?after=&follow=false — the
# live-verified contract; the historical 400 came from a different route).
# The replay is the fidelity half of catch-up; the arm-time state check stays
# the authoritative half (A2: stored entries were never observed in live
# probes), so no success criterion here requires stored-entry replay.
REPLAY_READ_TIMEOUT_S = 8.0
# Monotonic budget for the WHOLE replay read, checked at the top of every
# line — a silent stream cannot block the arm (T-10-38).
REPLAY_DEADLINE_S = 5.0
# Hard cap on accepted replay events per arm (T-10-38).
REPLAY_MAX_EVENTS = 200
# The ONLY values the payload's catchup/catchup_reason keys may carry —
# plugin-authored constants, clamped in _build_payload via _catchup_tail;
# server text never reaches them (T-10-40).
_CATCHUP_MODES = {"log-replay", "state-check", "none"}
_CATCHUP_REASONS = {"no-cursor", "replayed", "empty-log", "non-sse",
                    "replay-error", "capped"}


def _now_ms():
    """Wall-clock epoch milliseconds — the single injectable clock source.

    Every stale computation reads time through this (tests monkeypatch it);
    never compare a server wall-clock timestamp against ``time.monotonic()``
    (Research Pattern 4 / precision edge: the server's ``time.updated`` is
    wall-clock epoch ms, and monotonic is incomparable with it).
    """
    return int(time.time() * 1000)


class _DeadlineReached(Exception):
    """Private signal: the run() budget expired.

    Raised by ``_iter_sse`` at the top of every line (comment-only heartbeats
    included) and caught by ``run()`` so a quiet or silent stream exits 2 at
    ``timeout_ms`` instead of churning reconnects or exiting 3 early (T-9-06).
    """


class _StaleTick(Exception):
    """Private signal: the stale poller fired (WAKE-11 / D-08).

    Raised by the ``_stale_eval``/``_tick`` closures inside ``_run_watch`` and
    caught there, so a frozen session exits 2 as the additive ``stale`` status —
    or, when ``displaced``, as the labeled ``cancelled`` non-event (10-02
    ordering: displacement is checked BEFORE any liveness read). Never crosses
    into the broad ``except Exception`` handler.
    """

    def __init__(self, displaced=False, age_ms=0, last_updated=None, source=None):
        super().__init__()
        self.displaced = displaced
        self.age_ms = age_ms
        self.last_updated = last_updated
        self.source = source


# --- Issue #17 poll-mode clock seams -----------------------------------------
# The poll loop reads time ONLY through these three seams (plus _now_ms for
# wall-clock age), so tests drive a virtual clock with zero real sleeps.
def _poll_monotonic():
    """Monotonic seconds — the poll loop's deadline clock (injectable seam)."""
    return time.monotonic()


def _poll_sleep(seconds):
    """Sleep between polls (injectable seam); the only place the loop waits."""
    time.sleep(seconds)


def _poll_interval(base_s, jitter_s):
    """One jittered interval draw: ``base_s + uniform(0, jitter_s)``.

    Per-watch bounded jitter (issue #17): every interval lands in
    [base_s, base_s + jitter_s], so two watches armed with the same base
    never lockstep. ``random.uniform`` is called through this seam only.
    """
    return base_s + random.uniform(_POLL_JITTER_MIN_S, jitter_s)

# Machine-readable re-arm rule (D-03): exactly re-arm-fresh | drop.
# `cancelled` (D-08, additive on exit 2): a displaced/replaced waiter is a
# labeled non-event — never re-arm from it.
_REARM_BY_STATUS = {
    "done": "drop",
    "blocked": "re-arm-fresh",
    "timeout": "drop",
    "error": "drop",
    "cancelled": "drop",
    # WAKE-11 / D-08 (additive on exit 2): a frozen session is a labeled
    # non-event — never re-arm blindly from it.
    "stale": "drop",
    # WAKE-12 (13-02, additive on exit 2): an idle parent still supervising
    # an active child — re-arming would duplicate the in-flight delegation.
    "parent_supervising": "drop",
}

# Human-readable guidance, plugin-authored constants only (T-9-02): server-
# derived text must never be interpolated into these.
_NEXT_ACTION_BY_STATUS = {
    "done": "Do not re-arm; read the session outcome (list_sessions / session messages).",
    "blocked": "Call list_pending_forms(session_id), then answer_form(...), then re-arm the watch.",
    "timeout": "Inspect the session state and decide explicitly whether to re-arm.",
    "error": "Fix connectivity or the session id, then re-arm deliberately.",
    # Cancelled/replaced (WAKE-07/08, D-08 additive on exit 2): a labeled
    # non-event — never a misleading done/blocked wake (Pattern 1 semantics).
    "cancelled": ("Watch cancelled or replaced — this wake is a labeled "
                  "non-event; no action. Re-arm only if a wait is still needed."),
    # WAKE-11 / D-08 (plugin-authored constant, T-9-02: never interpolate
    # server text): the session stopped updating and may be frozen — inspect
    # before deciding; never auto re-arm.
    "stale": ("Session has not updated for the stale threshold — it may be "
              "frozen. Inspect the session state (list_sessions / session "
              "messages / list_pending_forms) and decide whether to re-arm; "
              "never auto re-arm."),
    # WAKE-12 (13-02, plugin-authored constant, T-9-02: no interpolated id,
    # agent name or server text): the parent is idle ONLY while supervising
    # an active child — forbid BOTH re-prompting and re-arming, point at the
    # additive tree.children list.
    "parent_supervising": ("Parent is idle only while supervising an active "
                           "child session — do NOT re-prompt the parent and "
                           "do NOT re-arm this watch; read tree.children for "
                           "the active child and follow it there."),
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

# Arm-time tree sweep hit (10-04 / WAKE-10): the gate lives on a DESCENDANT the
# root's own /form and /permission lists hide (E-14). Plugin-authored constant
# (T-9-02: never interpolate a session id or server text into guidance) — the
# owning session is named additively in tree.sweep.hit, never in this string.
_NEXT_ACTION_SWEEP_BLOCKED = (
    "Arm-time tree sweep found a pending gate on a session-tree member. "
    "Read tree.sweep.hit.session_id, call list_pending_forms for that "
    "session, answer it, then re-arm the watch."
)

# Permission-gate escalation (GATE-01 / 10-06 / D-11): a permission gate is
# pending and was NOT auto-answered — destructive/unknown class, an unreadable
# state, or the per-arc cap. Plugin-authored constant (T-9-02: never interpolate
# a request id or server text); it names the CLI answer path, states that
# `always` is PO-only, and keeps answer_form scoped to forms (AF-7).
_NEXT_ACTION_PERMISSION_ESCALATION = (
    "A permission gate is pending and was not auto-answered (destructive or "
    "unknown class, unreadable state, or the per-arc cap). List it with the "
    "list-permissions CLI, then answer it with answer-permission --session-id "
    "<id> --request-id <id> --decision once|always|reject (--message only for "
    "reject), then re-arm; `always` is PO-only (it persists project rules) and "
    "answer_form is for forms only."
)

# Detail sentence for a sweep wake — module-authored, no interpolated id.
_SWEEP_BLOCKED_DETAIL = "arm-time tree sweep: pending gate on a session-tree member"

# Detail sentence for a parent-supervising wake (WAKE-12 / 13-02) —
# module-authored fixed string, NO interpolated session id, agent name or
# server text (T-13-03).
_PARENT_SUPERVISING_DETAIL = ("parent supervising: an active child session "
                              "is still running under this parent")

# The sweep member of the `tree` payload object when no sweep ran (a refresh
# path that never reached the sweep): stated degraded, never a silent zero.
_EMPTY_SWEEP = {"checked": 0, "forms": 0, "permissions": 0,
                "coverage": "degraded", "hit": None}

# Defense in depth (WR-01): session_id is interpolated into REST paths.
# The waiter command is armed with a validated id, but reject any
# path-steering value here too so a direct invocation can't build a bad URL.
_GENERIC_ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")


def _validate_session_id_generic(session_id) -> str | None:
    if not isinstance(session_id, str) or not _GENERIC_ID_RE.match(session_id):
        return f"session_id {session_id!r} has invalid format"
    return None


# GATE-01 (10-06 / T-10-29): a permission request id is interpolated into the
# reply URL path. The live Permission.ID pattern is ^per; tightened to a
# path-safe charset (no "/", "..", whitespace, query or fragment) so a
# remote-derived id can never steer a GET/POST to an unintended endpoint.
_PERMISSION_ID_RE = re.compile(r"^per[A-Za-z0-9_-]*$")


def _validate_permission_id(request_id) -> str | None:
    """Error string for a malformed permission request id, else None."""
    if not isinstance(request_id, str) or not _PERMISSION_ID_RE.match(request_id):
        return f"permission request id {request_id!r} has invalid format"
    return None


# --- Watch state (Phase 10 / WAKE-07) ------------------------------------
# Per-watch registry entry + per-watch event cursor under
# ~/.local/state/hermes-opencode-bridge/watches/. The cursor makes
# "delivered once" a property of disk state, not of the process lifetime.
# WATCHES_DIR is a module global read at call time — never bound as a
# default argument or captured as a local at import time — so tests can
# monkeypatch it and every accessor sees the override.
WATCHES_DIR = Path.home() / ".local" / "state" / "hermes-opencode-bridge" / "watches"


def _resolve_watch_id(session_id, watch_id):
    """Default `watch-<session_id>`; fullmatch or None (T-10-01).

    The charset is the existing `_GENERIC_ID_RE` (`^[A-Za-z0-9_-]+$`) — no
    second regex for watch ids, so a caller-supplied id can never steer a
    registry/cursor path outside WATCHES_DIR.
    """
    if not watch_id:
        return f"watch-{session_id}"
    if _GENERIC_ID_RE.match(watch_id):
        return watch_id
    return None


def _registry_path():
    return WATCHES_DIR / "registry.json"


def _cursor_path(watch_id):
    return WATCHES_DIR / f"{watch_id}.cursor.json"


def _atomic_write_json(path, payload):
    """Atomic JSON write: mkstemp in the same dir + os.replace (T-10-02).

    A crash leaves either the old file or a stray `.tmp`, never a
    half-written JSON that would read as cold start and re-deliver.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, sort_keys=True)
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except Exception:
            pass
        raise


def read_registry():
    """Read the registry; missing/empty/corrupt/non-dict input -> {} (T-10-03)."""
    try:
        path = _registry_path()
        if not path.exists():
            return {}
        raw = path.read_text(encoding="utf-8")
        if not raw.strip():
            return {}
        data = json.loads(raw)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def write_registry_entry(watch_id, entry):
    """One registry entry per watch_id; re-arm REPLACES (D-01).

    generation = previous + 1 (never copied between different watch_ids);
    armed_at stamps the write; status is always "armed" at arm time.
    """
    reg = read_registry()
    previous = reg.get(watch_id, {})
    generation = int(previous.get("generation", 0) or 0) + 1
    merged = dict(entry)
    merged["generation"] = generation
    merged["armed_at"] = int(time.time() * 1000)
    merged["status"] = "armed"
    reg[watch_id] = merged
    _atomic_write_json(_registry_path(), reg)
    return merged


def update_registry_entry(watch_id, fields):
    """Merge fields into the existing entry; never touch generation.

    Creates the entry with generation 0 only when it is absent — a status
    recorded at exit must not bump the arm generation.
    """
    reg = read_registry()
    entry = reg.get(watch_id)
    if not isinstance(entry, dict):
        entry = {"generation": 0}
    entry = dict(entry)
    for key, value in fields.items():
        entry[key] = value
    reg[watch_id] = entry
    _atomic_write_json(_registry_path(), reg)
    return entry


def pid_alive(pid):
    """Liveness probe for a registry pid (T-10-08): True only for a positive
    int whose ``os.kill(pid, 0)`` succeeds. Signal 0 never delivers anything;
    every failure (ProcessLookupError, PermissionError, OSError) reads as not
    alive. Callers MUST probe before signalling a recorded pid — a recycled
    pid must never receive a signal.
    """
    if isinstance(pid, bool) or not isinstance(pid, int) or pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except (ProcessLookupError, PermissionError, OSError):
        return False
    return True


def _displaced(watch_id, generation):
    """True when this arm no longer owns the registry entry (WAKE-07).

    Displaced = the entry is absent, its stored generation differs from this
    arm's, or its status is already "cancelled" (cancel_watch marks it
    synchronously). A None generation (setup error before the arm write) never
    reads as displaced. The registry read is a tiny JSON file — cheap enough
    to run on every SSE event and fallback cycle, with no throttle.
    """
    if generation is None:
        return False
    entry = read_registry().get(watch_id)
    if not isinstance(entry, dict):
        return True
    try:
        stored = int(entry.get("generation"))
    except (TypeError, ValueError):
        return True
    if stored != int(generation):
        return True
    return entry.get("status") == "cancelled"


def _record_exit(watch_id, generation, status, code):
    """Generation-guarded terminal record (WAKE-07, T-10-09).

    Merges status/exit_code/finished_at WITHOUT touching generation, but ONLY
    while the stored generation still equals this watcher's own and the stored
    status is not already "cancelled" (unless the new status is also
    "cancelled") — a displaced waiter can never clobber a newer arm's entry.
    Skips entirely on a missing entry or missing generation (an unresolvable
    id creates no file). Every state-dir error is swallowed: persistence must
    never change the exit code or the single JSON wake line.
    """
    if watch_id is None or generation is None:
        return
    try:
        entry = read_registry().get(watch_id)
        if not isinstance(entry, dict):
            return
        try:
            stored = int(entry.get("generation"))
        except (TypeError, ValueError):
            return
        if stored != int(generation):
            return
        if entry.get("status") == "cancelled" and status != "cancelled":
            return
        update_registry_entry(watch_id, {
            "status": status,
            "exit_code": code,
            "finished_at": int(time.time() * 1000),
        })
    except Exception:
        pass


def _live_sibling_watch(session_id, watch_id, mode):
    """Issue #17 cross-mode dedup: the registry entry of a LIVE watch on the
    same session id that uses the OTHER mode, or None.

    "Live" means the entry's pid passes ``pid_alive`` (a dead waiter leaves no
    dedup shadow). "Sibling" means a DIFFERENT watch_id — a same-watch_id arm
    is a takeover, not a sibling (the generation displacement rules own that
    case). An entry with no ``mode`` key is treated as ``"sse"`` (legacy arms
    predate the key). Never raises: any registry error reads as "no sibling".
    """
    try:
        reg = read_registry()
        if not isinstance(reg, dict):
            return None
        for other_id, entry in reg.items():
            if other_id == watch_id or not isinstance(entry, dict):
                continue
            if entry.get("session_id") != session_id:
                continue
            other_mode = entry.get("mode") or "sse"
            if other_mode == mode:
                continue
            if entry.get("status") == "cancelled":
                continue
            if pid_alive(entry.get("pid")):
                return entry
        return None
    except Exception:
        return None



# Flagged-edge pins (10-02 must_haves — the four allocated fallback edges,
# authored `verification: flagged-unverified`; each is exercised by a
# regression test and pinned here together with the two rules they rely on:
# the displacement check precedes dispatch, and the exit record is
# generation-guarded):
# - WAKE-07/takeover-adjacency: two arms of ONE watch_id REPLACE the entry
#   (generation+1, the second arm's pid); arms with different watch_ids stay
#   two independent entries — no cursor or generation copy across watch_ids.
# - WAKE-08/cancel-during-stream: the displacement check at the TOP of every
#   SSE event iteration runs BEFORE the session filter and type dispatch, so
#   a done frame arriving after a cancel/takeover never produces a done wake;
#   the exit is the additive `cancelled` status (D-08).
# - WAKE-08/cancel-dead-pid: pid_alive gates every signal — a dead pid is
#   still marked `cancelled` but never signalled (no os.kill with a signal).
# - WAKE-08/concurrent-cancels: cancel_watch is idempotent — a second cancel
#   reports already_cancelled and sends no second signal; the atomic tmp +
#   os.replace write keeps registry.json parseable under interleaving.


def read_cursor(watch_id):
    """Cold start on any failure — never interpreted as "all delivered".

    Missing/unparseable/non-dict input yields the defaults; a corrupt file
    must never cause events to be skipped (T-10-03).
    """
    defaults = {"session_id": None, "types": [], "last_seq": 0,
                "last_created": 0, "updated_at": None}
    try:
        path = _cursor_path(watch_id)
        if not path.exists():
            return dict(defaults)
        raw = path.read_text(encoding="utf-8")
        if not raw.strip():
            return dict(defaults)
        data = json.loads(raw)
        if not isinstance(data, dict):
            return dict(defaults)
        cur = dict(defaults)
        cur.update(data)
        return cur
    except Exception:
        return dict(defaults)


def write_cursor(watch_id, cursor):
    """Stamp updated_at and write the cursor atomically."""
    cur = dict(cursor)
    cur["updated_at"] = int(time.time() * 1000)
    _atomic_write_json(_cursor_path(watch_id), cur)
    return cur


def _event_seq(event):
    """durable.seq from the top level, else from data.durable.seq; int or None."""
    try:
        if isinstance(event, dict):
            durable = event.get("durable")
            if not isinstance(durable, dict):
                data = event.get("data")
                durable = data.get("durable") if isinstance(data, dict) else None
            if isinstance(durable, dict):
                seq = durable.get("seq")
                if seq is not None:
                    return int(seq)
    except Exception:
        pass
    return None


def _event_created(event):
    try:
        return int(event.get("created", 0) or 0) if isinstance(event, dict) else 0
    except Exception:
        return 0


def _cursor_covers(cursor, event):
    """True when the cursor already covers the event — skip it.

    Once any seq has been seen, only last_seq governs: a seq is never
    compared against created, and vice versa (one rule per arm). Events
    without a seq fall back to the created comparison.
    """
    seq = _event_seq(event)
    if seq is not None:
        return seq <= int(cursor.get("last_seq", 0) or 0)
    last_created = int(cursor.get("last_created", 0) or 0)
    return last_created > 0 and _event_created(event) <= last_created


def _advance_cursor(cursor, event):
    """Raise last_seq/last_created to the max with the event (max, never sort).

    The SSE consumer never reorders events; arrival order == resume order.
    """
    seq = _event_seq(event)
    if seq is not None:
        cursor["last_seq"] = max(int(cursor.get("last_seq", 0) or 0), seq)
    created = _event_created(event)
    if created:
        cursor["last_created"] = max(int(cursor.get("last_created", 0) or 0), created)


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


# WAKE-12 (13-03 / D-05/AC2): the parent_last_message enrichment bounds.
# The message text is capped at 600 CODE POINTS (Python `str` length, never
# UTF-8 bytes) so the single-line JSON contract can never break; the entry id
# is server data written into the payload, so it gets the same bounded
# single-line treatment. NOT _safe_line's 300 default — that bound belongs to
# `detail` and its callers depend on it (do not edit _safe_line).
_PARENT_MESSAGE_LIMIT = 600
_PARENT_MESSAGE_ID_LIMIT = 200


def _parent_last_message(client, session_id):
    """``(text | None, message_id | None)`` — the parent's newest handoff text.

    WAKE-12 (13-03): ONE GET ``/session/{id}/message?order=desc`` through the
    EXISTING client (the ``_session_payload`` shape). TOTAL (D-06): returns
    ``(None, None)`` on EVERY failure — raise at GET, non-2xx, unparseable
    body, non-list ``data``, entries without ``content[]``, missing text — and
    never raises; the caller degrades to omission, never fabrication.

    Selection (SPEC R2, locked): the route's ``data`` is flat NEWEST-FIRST, so
    the scan runs FRONT to BACK (never ``reversed()``); synthetic ``type:
    idle`` entries and ``type: reasoning`` parts never contribute text; the
    newest assistant entry that HAS a ``type:text`` part wins; there is NO
    ``finish`` gate (OQ4). The qualifying parts join with ``"\\n"`` (the
    ``_extract_final_text`` join shape), CR/LF are replaced with spaces, and
    the text is sliced to ``_PARENT_MESSAGE_LIMIT`` CODE POINTS. An absent or
    non-string entry ``id`` omits ONLY the id field (A1) — the text still
    rides. No clock, no filesystem, no I/O beyond the single GET.
    """
    try:
        bad = _validate_session_id_generic(session_id)
        if bad is not None:
            return (None, None)
        resp = client.get(f"/session/{session_id}/message?order=desc")
        resp.raise_for_status()
        payload = resp.json()
        items = payload.get("data") if isinstance(payload, dict) else payload
        if not isinstance(items, list):
            return (None, None)
        for entry in items:
            if not isinstance(entry, dict):
                continue
            if entry.get("type") == "idle":
                continue  # synthetic entry (named explicitly by the SPEC)
            if entry.get("type") != "assistant":
                continue
            content = entry.get("content")
            if not isinstance(content, list):
                continue
            parts = [str(p["text"]).strip()
                     for p in content
                     if isinstance(p, dict) and p.get("type") == "text"
                     and isinstance(p.get("text"), str)
                     and p.get("text").strip()]
            if not parts:
                continue  # no qualifying part: try the next (older) entry
            text = "\n".join(parts)
            text = text.replace("\r", " ").replace("\n", " ")
            text = text[:_PARENT_MESSAGE_LIMIT]
            raw_id = entry.get("id")
            message_id = (_safe_line(raw_id, limit=_PARENT_MESSAGE_ID_LIMIT)
                          if isinstance(raw_id, str) and raw_id.strip()
                          else None)
            return (text, message_id)
        return (None, None)
    except Exception:
        return (None, None)


def _attach_parent_last_message(client, session_id, result):
    """The ONLY attachment point for the WAKE-12 enrichment (13-03).

    No-op (``return result``) unless ``result["status"] ==
    "parent_supervising"`` — no I/O on any other wake, so plain
    done/blocked/timeout payloads stay byte-identical (AC3 untouched by
    construction). TOTAL (D-06): any enrichment failure omits BOTH fields and
    the wake is still emitted exactly once with the same exit code. Never
    touches status/matched/detail/outcome/tree or the exit code; never sets an
    empty-string or null enrichment key (``_build_payload`` emits only
    ``is not None`` values).
    """
    if result.get("status") != "parent_supervising":
        return result
    try:
        text, message_id = _parent_last_message(client, session_id)
    except Exception:
        return result
    if text is not None:
        result["parent_last_message"] = text
    if message_id is not None:
        result["parent_last_message_id"] = message_id
    return result


def resolve_tree(sessions, root, now_ms=None, max_age_ms=TREE_MAX_AGE_MS):
    """Descendant closure of `root` — pure port of the retired jq resolver.

    No client, no filesystem, no clock read when `now_ms` is passed. Accepts
    the GET /session payload dict (reads ``["data"]``) or a bare list; any
    other shape yields the empty set. Only string ids and string parentIDs
    participate (an int/None parentID means "root, not a child"); every id
    is shape-validated against the generic guard (T-10-12) so a junk or
    path-steering id can never enter the membership set. The BFS runs at
    most TREE_MAX_LEVELS generations with `seen` consulted BEFORE the
    frontier extends, so a parentID cycle terminates with each id added once;
    the root itself is excluded (E-19 role-split); members older than
    `max_age_ms` are dropped, and a missing/invalid ``time.updated`` is
    treated as fresh (never stale — that would silently shrink the closure).
    """
    if now_ms is None:
        now_ms = int(time.time() * 1000)
    if isinstance(sessions, dict):
        sessions = sessions.get("data")
    if not isinstance(sessions, list):
        return set()
    children = {}   # parentID -> [child ids]
    updated = {}    # id -> time.updated (ms) or None
    for entry in sessions:
        if not isinstance(entry, dict):
            continue
        sid = entry.get("id")
        if _validate_session_id_generic(sid) is not None:
            continue
        pid = entry.get("parentID")
        if isinstance(pid, str) and pid:
            children.setdefault(pid, []).append(sid)
        t = entry.get("time")
        upd = t.get("updated") if isinstance(t, dict) else None
        updated[sid] = (upd if isinstance(upd, (int, float))
                        and not isinstance(upd, bool) else None)
    # BFS: at most TREE_MAX_LEVELS generations; `seen` is consulted before
    # the frontier extends, so a cycle adds each node once and terminates.
    seen = {root}
    frontier = [root]
    for _ in range(TREE_MAX_LEVELS):
        nxt = []
        for pid in frontier:
            for cid in children.get(pid, ()):
                if cid in seen:
                    continue
                seen.add(cid)
                nxt.append(cid)
        frontier = nxt
        if not frontier:
            break
    # Root exclusion + age filter (missing/invalid updated = fresh).
    members = set()
    for sid in seen:
        if sid == root:
            continue
        upd = updated.get(sid)
        if upd is None or (now_ms - upd) <= max_age_ms:
            members.add(sid)
    return members


def _tree_high_water(sessions, ids):
    """Maximum ``time.updated`` over watched members at arm time (WAKE-07/E-27).

    Pure helper: no client, no filesystem, no clock read. Accepts the parsed
    ``GET /session`` payload (dict with ``data`` or a bare list) and an id set,
    and returns the maximum ``time.updated`` over entries whose ``id`` is a
    member of the set — integer-valued and non-bool only. A non-list payload,
    non-dict entries, a missing/invalid ``time.updated``, or no matching entry
    yields 0 (0 means "no boundary", never a suppress).

    The boundary is the newest activity already observed on a watched member
    at arm time: any event created before it is, by construction, already
    reflected in that member's state. Task 2 adds the degraded-coverage gates
    and the clock clamp.
    """
    if isinstance(sessions, dict):
        sessions = sessions.get("data")
    if not isinstance(sessions, list):
        return 0
    max_updated = 0
    for entry in sessions:
        if not isinstance(entry, dict):
            continue
        sid = entry.get("id")
        if sid not in ids:
            continue
        t = entry.get("time")
        upd = t.get("updated") if isinstance(t, dict) else None
        # Integer-valued and non-bool only (bool is a subclass of int in Python).
        if isinstance(upd, int) and not isinstance(upd, bool):
            max_updated = max(max_updated, upd)
    return max_updated


def _tree_member_pre_arm(event, tree_state, root):
    """True when `event` is a member event created BEFORE the arm boundary.

    WAKE-07/E-27 (10-10): the structural half of the stale-re-delivery fix.
    A member event (not the root) with a positive `created` strictly below a
    positive arm boundary is, by construction, already reflected in that
    member's state — the boundary is the newest activity observed on the
    watched set at arm time. Returning True lets the caller drop the event
    before the gate/terminal dispatch (no wake, no cursor advance).

    Task 2 hardens the predicate with two coverage gates (D-12):
    - `tree_state["coverage"] == "full"`: a degraded session scan never proves
      a member gate-free, so the event must reach the existing path.
    - `tree_state["sweep"]["coverage"] == "full"`: a degraded arm-time sweep
      never proves a member gate-free, so the event must reach the existing path.
    A missing sweep (the replay batch runs before the sweep; replay is root-only,
    so no member event is affected) keeps the False behaviour.

    Never raises. Missing/zero `created` returns False (fail-open to the
    existing path — a malformed frame must never be silently suppressed).
    """
    if tree_state is None:
        return False
    ev_sid = _event_session_id(event)
    if not isinstance(ev_sid, str) or ev_sid == root:
        return False
    boundary = int(tree_state.get("arm_high_water", 0) or 0)
    if boundary <= 0:
        return False
    # Task 2: coverage gates (D-12). A degraded session scan or a degraded
    # sweep never proves a member gate-free, so the event must reach the
    # existing (corroborating) path rather than be dropped.
    if tree_state.get("coverage") != "full":
        return False
    sweep = tree_state.get("sweep")
    if not isinstance(sweep, dict) or sweep.get("coverage") != "full":
        return False
    created = _event_created(event)
    if created <= 0:
        return False
    return created < boundary


def _fetch_session_index(client):
    """One GET /session scan → the parsed session list, or None.

    Never raises (T-10-12): any exception, a non-list ``data``, or a 200
    text/html body (the SPA trap — ``.json()`` fails) lands here as None,
    which the caller reports as degraded coverage rather than crashing.
    """
    try:
        resp = client.get("/session")
        resp.raise_for_status()
        payload = resp.json()
        items = payload.get("data") if isinstance(payload, dict) else payload
        return items if isinstance(items, list) else None
    except Exception:
        return None


def _resolve_tree_members(client, root):
    """``(members, coverage, sessions)`` — coverage is stated, never silent (D-12).

    "full" means the last resolution parsed — 0 descendants is legitimate
    and still "full"; "degraded" means the last attempt failed and the
    member set is stale or empty. The third value is the parsed session list
    (or None when the scan failed); its only consumer is `_refresh_tree_members`
    for the arm-time boundary stamp. The root is always watched regardless of
    coverage.
    """
    index = _fetch_session_index(client)
    if index is None:
        return set(), "degraded", None
    return resolve_tree(index, root), "full", index


def _refresh_tree_members(watched, tree_state, client):
    """Re-resolve the descendant portion of `watched` in place (WAKE-10).

    REPLACES the descendant portion of the membership set (the root is
    always kept) and updates tree_state's resolved/coverage — replacement,
    never append, so a repeated session.created cannot double an id
    (T-10-14). A failed scan never silently shrinks the tree: the previous
    member set is kept and coverage is marked "degraded" (T-10-15/D-12);
    on an arm-time failure there is no previous set, so resolved stays 0.

    WAKE-07/E-27 (10-10): stamps the arm-time boundary exactly ONCE per watch
    (the key is absent on the first call, present on every refresh after).
    The boundary is the maximum ``time.updated`` across the watched set at
    arm time; a reconnect refresh or a ``session.created`` refresh must never
    re-stamp it (a later refresh must not start suppressing events that
    occurred during the outage). Task 2 adds the degraded-coverage gates and
    the clock clamp.
    """
    root = tree_state["root"]
    members, coverage, sessions = _resolve_tree_members(client, root)
    if coverage == "degraded":
        previous = tree_state.get("members")
        if previous:
            members = set(previous)
        tree_state["coverage"] = "degraded"
        tree_state["resolved"] = len(members)
    else:
        tree_state["coverage"] = "full"
        tree_state["resolved"] = len(members)
        tree_state["members"] = set(members)
    watched.clear()
    watched.add(root)
    watched.update(members)
    # Arm-time boundary stamp (WAKE-07/E-27): once per watch, never on refresh.
    # A reconnect or session.created refresh must not re-stamp — a later scan
    # would start suppressing events that occurred during the outage window.
    # Task 2: clamp to the local clock. A server time.updated ahead of the
    # local clock must never widen the suppression window (it would swallow
    # fresh events); the clamp is an upper bound only.
    if "arm_high_water" not in tree_state:
        tree_state["arm_high_water"] = min(_tree_high_water(sessions, watched), _now_ms())


def _active_children(sessions, members, parent_idle):
    """The ACTIVE descendants of the parent — PURE classifier (WAKE-12).

    No client, no I/O, no clock. `sessions` is the parsed GET /session list
    (or its ``{"data": [...]}`` wrapper), `members` the resolved descendant
    id set from the WAKE-10 scan, `parent_idle` the parent's numeric
    ``time.idle``. An entry is an active child iff ALL of:

    - its ``id`` is in `members` (the WAKE-10 descendant closure);
    - ``parentID`` is a non-empty ``str``;
    - ``outcome`` is falsy — a terminal outcome is NEVER active, checked
      before any timestamp (SPEC Edge Coverage unclassified/R3);
    - ``time.busy`` is numeric and non-bool;
    - ``time.idle`` is absent/None/non-numeric (a child with an idle marker
      is not active);
    - ``time.updated`` is numeric non-bool AND STRICTLY greater than
      ``parent_idle`` — equality never corroborates (SPEC Edge Coverage
      adjacency/R1).

    Returns ``[{"id": <session id>, "agent": <agent str or None>}]`` in
    discovery order (order is not contractual — membership and count are).
    Any unusable input yields ``[]``; nothing is ever fabricated.
    """
    if isinstance(sessions, dict):
        sessions = sessions.get("data")
    if not isinstance(sessions, list):
        return []
    if members is None:
        return []
    if isinstance(parent_idle, bool) or not isinstance(parent_idle, (int, float)):
        return []
    out = []
    for entry in sessions:
        if not isinstance(entry, dict):
            continue
        sid = entry.get("id")
        try:
            if sid not in members:
                continue
        except TypeError:
            return []
        pid = entry.get("parentID")
        if not isinstance(pid, str) or not pid:
            continue
        if entry.get("outcome"):
            continue
        t = entry.get("time")
        if not isinstance(t, dict):
            continue
        busy = t.get("busy")
        if isinstance(busy, bool) or not isinstance(busy, (int, float)):
            continue
        idle = t.get("idle")
        if (isinstance(idle, (int, float)) and not isinstance(idle, bool)):
            continue
        updated = t.get("updated")
        if isinstance(updated, bool) or not isinstance(updated, (int, float)):
            continue
        if not updated > parent_idle:
            continue
        agent = entry.get("agent")
        out.append({"id": sid, "agent": agent if isinstance(agent, str) else None})
    return out


def _supervising_children(client, session_id, session, tree_state=None):
    """``(children, resolved_count, coverage)`` — best-effort glue (WAKE-12).

    Reads ``parent_idle`` from the SAME `session` row the done verdict came
    from (never a re-fetch, no second tree mechanism). Resolves the
    descendant set through the EXISTING WAKE-10 mechanism
    (``_resolve_tree_members`` — one GET /session parentID scan; never the
    REST children endpoint, never ``/session/status``, AC4). TOTAL: any
    failure returns ``([], 0, "degraded")`` — classification can never fail
    or delay-forever a wake (a failed scan yields plain ``done``).
    ``tree_state`` may be None (non-tree watch); it is not required.
    """
    try:
        if not isinstance(session, dict):
            return [], 0, "degraded"
        t = session.get("time")
        parent_idle = t.get("idle") if isinstance(t, dict) else None
        if (isinstance(parent_idle, bool)
                or not isinstance(parent_idle, (int, float))):
            return [], 0, "degraded"
        members, coverage, sessions = _resolve_tree_members(client, session_id)
        if coverage != "full" or sessions is None:
            return [], 0, "degraded"
        children = _active_children(sessions, members, parent_idle)
        return children, len(members), coverage
    except Exception:
        return [], 0, "degraded"


def _attach_tree(result, tree_state, session_id=None):
    """Attach the additive tree object; a no-op when tree mode is off.

    The object is appended AFTER the ten contractual keys (and after the
    loop-mode enrichment) in _build_payload, so a gateway concise-mode
    truncation can never eat a contractual key. Coverage rides on EVERY
    exit — including the cancelled/displaced one — so a cancelled tree
    watch still says what it covered (D-12: never silent).

    WAKE-12 (13-02): when the result carries ``tree_children`` (>= 1 active
    child), ``children`` rides LAST inside ``tree`` — for a tree watch as
    the sixth member, or (tree_state None) as a SYNTHESIZED tree object
    carrying only the coverage shape + the children. With zero active
    children the payload is byte-for-byte the pre-change one: no ``tree``
    key on a non-tree arm, the same five keys on a tree arm (AC3).
    """
    children = result.get("tree_children")
    if children:
        # WAKE-12 (13-02): HARD CAP on the children representation (PO
        # decision 2026-12-11, TREE_CHILDREN_MAX) — resolver order kept,
        # tree.resolved still counts EVERY descendant, >= 1 child stays
        # observable (AC1). The cap bounds the single-line payload inside
        # the 09-04/WAKE-06 1000-char concise budget.
        children = children[:TREE_CHILDREN_MAX]
    if tree_state is None:
        if not children:
            return result
        result["tree"] = {
            "root": session_id,
            "resolved": result.get("tree_resolved", 0),
            "coverage": result.get("tree_coverage", "degraded"),
            "fired_session_id": None,
            "sweep": dict(_EMPTY_SWEEP),
            "children": children,
        }
        return result
    result["tree"] = {
        "root": tree_state["root"],
        "resolved": tree_state["resolved"],
        "coverage": tree_state["coverage"],
        "fired_session_id": tree_state.get("fired_session_id"),
        # Additive sweep member (10-04): the same four key names above are
        # kept and `tree.coverage` keeps exactly full|degraded — nothing is
        # renamed. A refresh path that never reached the sweep states degraded
        # rather than claiming a clean scan it never ran.
        "sweep": tree_state.get("sweep") or dict(_EMPTY_SWEEP),
    }
    if children:
        # WAKE-12: children LAST inside tree — present only with >= 1 active
        # child (membership + count contractual, order not).
        result["tree"]["children"] = children
    return result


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
    """Done per the WAKE-13 strict rule (13-SPEC.md W13-1): the session's
    idle marker must strictly post-date its last busy marker. Equal
    timestamps, a stale pre-re-prompt idle, and a never-ran session are
    never done. The single predicate lives in session_state.py (D-01) —
    delegate, never re-implement here.
    """
    return _session_state.is_terminal(session)


def stale_age_ms(session, now_ms=None):
    """Wall-clock age (ms) of a session's last update, or None when unknown.

    Reads ``time.updated``, else ``time.created``, else None (both missing is
    the FRESH default — never a fabricated frozen wake). The timestamp is
    coerced to int inside try/except (a non-numeric value counts as missing).
    Negatives clamp to 0: a server timestamp ahead of a lagging local clock is
    age 0, never an immediate stale. ``now_ms`` defaults to ``_now_ms()`` — the
    single injectable wall-clock source — never ``time.monotonic`` (Research
    Pattern 4 / precision edge: the server timestamp is wall-clock epoch and
    monotonic is incomparable with it).
    """
    if not isinstance(session, dict):
        return None
    t = session.get("time")
    t = t if isinstance(t, dict) else {}
    ts = t.get("updated")
    if ts is None:
        ts = t.get("created")
    if ts is None:
        return None
    try:
        ts = int(ts)
    except (TypeError, ValueError):
        return None
    now = _now_ms() if now_ms is None else now_ms
    return max(0, now - ts)


def _stale_state(client, session_id, stale_after_ms, session=None):
    """Liveness state for the ROOT session: ``(is_stale, age_ms, last_updated, source)``.

    ``source`` is ``"updated"`` | ``"created"`` | ``"none"`` | ``"error"``.
    ``is_stale`` is False for ``"none"``/``"error"`` — a missing or unreadable
    timestamp is NEVER read as frozen (D-07: a failed liveness read must not
    fabricate a wake). The comparison is STRICTLY greater than ``stale_after_ms``
    (exclusive at the threshold). Fetches with ``_session_payload`` only when
    ``session`` is None; any exception is swallowed -> ``(False, 0, None,
    "error")`` and never raises. Tree staleness is ROOT-only (Research Pattern
    4 / D-07): this is always called with the root ``session_id``, never a
    descendant's timestamp.
    """
    bad = _validate_session_id_generic(session_id)
    if bad:
        return (False, 0, None, "error")
    if session is None:
        try:
            session = _session_payload(client, session_id)
        except Exception:
            return (False, 0, None, "error")
    if not isinstance(session, dict):
        return (False, 0, None, "none")
    t = session.get("time")
    t = t if isinstance(t, dict) else {}
    updated = t.get("updated")
    created = t.get("created")
    ts = updated
    source = "updated"
    if ts is None:
        ts = created
        source = "created"
    if ts is None:
        return (False, 0, None, "none")
    try:
        ts = int(ts)
    except (TypeError, ValueError):
        return (False, 0, None, "none")
    age = max(0, _now_ms() - ts)
    return (age > stale_after_ms, age, ts, source)


def _match_outcome(session, matched):
    """Session outcome for a done match; known outcomes only, else None.

    The accepted vocabulary is the shared ``session_state.TERMINAL_OUTCOMES``
    (IN-01) — one source of truth; a drift in the constant would silently
    change the done-match outcome.
    """
    if matched != "done" or not isinstance(session, dict):
        return None
    outcome = session.get("outcome")
    return outcome if outcome in _session_state.TERMINAL_OUTCOMES else None


_FORM_CHECK_ATTEMPTS = 2

# Bounds a FAILING-service arm (10-04 / T-10-19): after this many CONSECUTIVE
# members whose form AND permission checks both failed to confirm, the sweep
# stops scanning and arms with coverage "degraded" — a dead service costs three
# members' worth of retries, never one client timeout per member. A stopped
# sweep is always reported as degraded and never fabricates a wake.
_SWEEP_MAX_UNCONFIRMED = 3


def _pending_permission_state(client, session_id):
    """Pending-permission check returning ``(has_permission, confirmed)``.

    Line-for-line mirror of ``_pending_form_state`` with the same retry
    discipline: up to ``_FORM_CHECK_ATTEMPTS`` GET attempts on
    ``/session/<id>/permission``; an id failing the generic guard returns
    ``(False, False)`` without any request; a successful response reads
    ``payload["data"]`` (a bare list tolerated) and returns ``(bool(items),
    True)``; any exception continues, and exhausted attempts return
    ``(False, False)`` — never a silent "no permission".

    READ-ONLY (T-10-18 / AF-7): this function never POSTs. Answering a
    permission belongs to GATE-01 (plan 10-06), not to the arm-time sweep.
    """
    bad = _validate_session_id_generic(session_id)
    if bad:
        return (False, False)
    for _ in range(_FORM_CHECK_ATTEMPTS):
        try:
            resp = client.get(f"/session/{session_id}/permission")
            resp.raise_for_status()
            payload = resp.json()
            items = payload.get("data", []) if isinstance(payload, dict) else payload
            return (bool(items), True)
        except Exception:
            continue
    return (False, False)


def _poll_pending_items(client, session_id, route):
    """Issue #17: bounded GET of one pending-list route → ``(count, first_id)``.

    Mirrors the ``_pending_form_state`` retry discipline (``_FORM_CHECK_ATTEMPTS``
    attempts) but returns the pending COUNT and the first item's id for the
    poll fingerprint, or ``None`` when every attempt failed — an unreadable
    list is NEVER a fabricated 0 (T-10-49 discipline). READ-ONLY (AF-7): never
    POSTs, never auto-answers; ``first_id`` is the raw id only — the caller
    validates/bounds it before it reaches any payload key.
    """
    bad = _validate_session_id_generic(session_id)
    if bad:
        return None
    for _ in range(_FORM_CHECK_ATTEMPTS):
        try:
            resp = client.get(f"/session/{session_id}/{route}")
            resp.raise_for_status()
            payload = resp.json()
            items = payload.get("data", []) if isinstance(payload, dict) else payload
            if not isinstance(items, list):
                continue
            first_id = None
            for item in items:
                if isinstance(item, dict) and isinstance(item.get("id"), str):
                    first_id = item.get("id")
                    break
            return (len(items), first_id)
        except Exception:
            continue
    return None


# --- GATE-01 (10-06): safe-class permission policy + answer engine ----------
# Assumption A1: the real safe-class action/resources values were NEVER observed
# on a live service, so the allowlist ships EMPTY and the matcher is fail-closed.
# SAFE_CLASS_PINNED must be True AND SAFE_ACTIONS non-empty before ANY permission
# is auto-answered; it is flipped only by the Task-2 field-verification
# observation (a fabricated allowlist is invalid). While unpinned, is_safe_class
# denies EVERY request, so every permission escalates to the PO instead.
SAFE_CLASS_PINNED = False
# action -> tuple of EXACT resource literals, compared byte-for-byte (no strip,
# no casefold, no prefix match — a normalization would widen the allowlist, which
# is fail-open, T-10-28). An empty tuple denies every resource for that action.
SAFE_ACTIONS = {}
# Per-arc cap on auto-answered permissions (T-10-33): past the cap the waiter
# escalates instead of answering, so an auto-answer storm can never hot-loop.
_PERMISSION_MAX_AUTO_ANSWERS = 5


def is_safe_class(request) -> bool:
    """True only for a request that EXACTLY matches the pinned safe class.

    Fail-closed by construction (T-10-28): denies on a non-dict request, on
    ``truncated: True``, when the class is not pinned or the allowlist is empty,
    when ``action`` is not a non-empty string or ``resources`` is not a list of
    strings, and whenever the action/resources pair is not an exact member of
    SAFE_ACTIONS. Never raises.
    """
    if not isinstance(request, dict):
        return False
    if request.get("truncated") is True:
        return False
    if SAFE_CLASS_PINNED is not True:
        return False
    if not isinstance(SAFE_ACTIONS, dict) or not SAFE_ACTIONS:
        return False
    action = request.get("action")
    resources = request.get("resources")
    if not isinstance(action, str) or not action:
        return False
    if not isinstance(resources, list) or not all(isinstance(r, str) for r in resources):
        return False
    allowed = SAFE_ACTIONS.get(action)
    if not isinstance(allowed, tuple):
        return False
    return all(r in allowed for r in resources)


def _permission_request_state(client, session_id, request_id):
    """Current state of one permission request: ``(state, body)`` (E-21).

    ``state`` is ``"pending"`` | ``"resolved"`` | ``"unknown"``. Validates BOTH
    ids before any request (T-10-29): an invalid id returns ``("unknown", None)``
    with NO request issued. Up to ``_FORM_CHECK_ATTEMPTS`` GETs on
    ``/session/<sid>/permission/<rid>``; a 404 returns ``("resolved", None)``; a
    2xx with a dict body returns ``("pending", body)``; any other exception or a
    non-dict body falls through to ``("unknown", None)``. NEVER raises, NEVER
    POSTs — this is the read-only check-before-answer gate.
    """
    if _validate_session_id_generic(session_id) or _validate_permission_id(request_id):
        return ("unknown", None)
    for _ in range(_FORM_CHECK_ATTEMPTS):
        try:
            resp = client.get(f"/session/{session_id}/permission/{request_id}")
            resp.raise_for_status()
            body = resp.json()
            if isinstance(body, dict):
                return ("pending", body)
            return ("unknown", None)
        except Exception as e:
            # httpx.HTTPStatusError carries .response.status_code; a 404 means the
            # request is gone (resolved elsewhere). Anything else is retried, then
            # degrades to "unknown" — never a blind answer.
            status = getattr(getattr(e, "response", None), "status_code", None)
            if status == 404:
                return ("resolved", None)
            continue
    return ("unknown", None)


def _pending_list_carries_request(client, path, request_id):
    """Read ONE pending-list route: ``"present" | "empty" | "unconfirmed"``.

    Up to ``_FORM_CHECK_ATTEMPTS`` GETs on ``path``. A 2xx whose body yields a
    list under ``data`` (a bare list tolerated) returns ``"present"`` when any
    dict item's ``id`` equals ``request_id``, else ``"empty"``; any exception or
    a non-list body falls through the attempts to ``"unconfirmed"`` (T-10-49: a
    malformed/non-list body is unreadable, NEVER an empty list). Never raises,
    never POSTs.
    """
    for _ in range(_FORM_CHECK_ATTEMPTS):
        try:
            resp = client.get(path)
            resp.raise_for_status()
            payload = resp.json()
        except Exception:
            continue
        # WR-02 (phase-10 review / T-10-49): a dict body WITHOUT a "data" key
        # is a malformed shape — unreadable, NEVER a confirmed-empty list.
        # Only an explicit list (under "data", or a bare list) is readable;
        # anything else falls through the attempts to "unconfirmed".
        items = payload.get("data") if isinstance(payload, dict) else payload
        if not isinstance(items, list):
            continue
        for item in items:
            if isinstance(item, dict) and item.get("id") == request_id:
                return "present"
        return "empty"
    return "unconfirmed"


def _corroborate_permission_pending(client, session_id, request_id):
    """Wake-time corroboration: is ``request_id`` STILL pending? (WAKE-07 /
    CR-02 / E-29 gap closure, 10-09.)

    A stale or replayed ``permission.asked`` frame can arrive after the server
    already cleared the request; waking on it is the E-29 escalation storm.
    Before an escalation wake fires, re-read BOTH pending-list routes so the
    caller can suppress a wake for a gate that no longer exists. Returns exactly
    one of ``"empty"`` | ``"present"`` | ``"unconfirmed"``:

    - ``"present"``: EITHER route is CONFIRMED-readable and carries a dict item
      whose ``id`` equals ``request_id`` — the gate is still pending; escalate.
    - ``"empty"``: BOTH routes are CONFIRMED-readable (a list under ``data``, a
      bare list tolerated) and NEITHER carries the id — the gate is gone; the
      caller may suppress the wake and advance the cursor.
    - ``"unconfirmed"``: ANY route is unreadable (exception / non-2xx / a
      non-list body after ``_FORM_CHECK_ATTEMPTS`` attempts) or an id fails
      validation — fail CLOSED and escalate; a single unreadable route NEVER
      reads as empty and never suppresses on its own (T-10-48 / T-10-49).

    READ-ONLY: never POSTs (the E-21 check-before-answer discipline stays in
    force), never raises, and retries no more than ``_FORM_CHECK_ATTEMPTS`` per
    route. Routes read: ``GET /session/<sid>/permission`` and
    ``GET /permission/request`` (both live-verified INTEGRATE rows).
    """
    if _validate_session_id_generic(session_id) or _validate_permission_id(request_id):
        return "unconfirmed"
    per_session = _pending_list_carries_request(
        client, f"/session/{session_id}/permission", request_id)
    global_list = _pending_list_carries_request(
        client, "/permission/request", request_id)
    if per_session == "present" or global_list == "present":
        return "present"
    if per_session == "unconfirmed" or global_list == "unconfirmed":
        return "unconfirmed"
    return "empty"


def _answer_permission_once(client, session_id, request_id):
    """Answer one permission request with exactly ``{"decision": "once"}``.

    Re-validates both ids (invalid -> ``"failed"``, NO request). POSTs
    ``/session/<sid>/permission/<rid>/reply`` with ``json={"decision": "once"}``
    ONLY — the route is additionalProperties:false and T-10-30 forbids any other
    decision here (`always`/`reject` are PO-only via the CLI). A 2xx (204
    included) returns ``"answered"``; a 404/409 returns ``"resolved"`` (another
    actor answered or rejected it first); any other status or exception returns
    ``"failed"``. NEVER raises, NEVER retries in a loop.
    """
    if _validate_session_id_generic(session_id) or _validate_permission_id(request_id):
        return "failed"
    try:
        resp = client.post(f"/session/{session_id}/permission/{request_id}/reply",
                           json={"decision": "once"})
        resp.raise_for_status()
        return "answered"
    except Exception as e:
        status = getattr(getattr(e, "response", None), "status_code", None)
        if status in (404, 409):
            return "resolved"
        return "failed"


def _permission_event_request(event):
    """The request dict carried by a permission.asked frame, or None.

    The live v2.4.5 event ``data`` IS the permission request object
    (``{id, sessionID, action, resources[], ...}``). Returns None when ``data``
    is not a dict or carries no non-empty string ``id`` — a malformed frame the
    caller escalates, never auto-answers (T-10-32).
    """
    if not isinstance(event, dict):
        return None
    data = event.get("data")
    if not isinstance(data, dict):
        return None
    rid = data.get("id")
    if not isinstance(rid, str) or not rid:
        return None
    return data


def _handle_permission_gate(client, session_id, request, answered, arc):
    """Decide one permission gate: ``"auto_answered" | "escalate" | "skip"``.

    ``answered`` is the per-arc set of request ids already handled, so a request
    id is answered at most once per arc (T-10-31 concurrency); ``arc`` is mutated
    for the audit (``arc["permission_id"]``, ``arc["auto_answered"]``) and for the
    WR-04 cap (``arc["answer_count"]``, incremented ONLY on an actual "answered"
    outcome). Order: validate the id; skip if already answered or past the
    answer-count cap; check current state (E-21) — resolved -> skip, unknown ->
    escalate (fail-closed), pending -> safe class ? answer `once` : escalate.
    NEVER posts always/reject and never retries a failed answer in a loop
    (T-10-30/T-10-33).
    """
    rid = request.get("id") if isinstance(request, dict) else None
    if _validate_permission_id(rid) is not None:
        # invalid/missing permission id -> escalate with no request issued (T-10-29)
        return "escalate"
    if rid in answered:
        return "skip"
    if arc.get("answer_count", 0) >= _PERMISSION_MAX_AUTO_ANSWERS:
        # cap breach -> escalate (one wake naming this gate), never a hot loop.
        # WR-04 (10-09): the cap counts ACTUAL "once" answers (answer_count), not
        # len(answered) — resolved/skipped gates no longer consume the budget.
        arc["permission_id"] = rid
        return "escalate"
    state, body = _permission_request_state(client, session_id, rid)
    if state == "resolved":
        answered.add(rid)
        arc["permission_id"] = rid
        return "skip"
    if state == "unknown":
        arc["permission_id"] = rid
        return "escalate"
    # pending: answer only the pinned safe class, byte-for-byte (T-10-28)
    if not is_safe_class(body if isinstance(body, dict) else request):
        arc["permission_id"] = rid
        return "escalate"
    outcome = _answer_permission_once(client, session_id, rid)
    answered.add(rid)
    arc["permission_id"] = rid
    if outcome == "answered":
        arc["auto_answered"] = "once"
        # WR-04 (10-09): count this ACTUAL answer toward the per-arc cap — the
        # only outcome that increments (resolved/failed never consume it).
        arc["answer_count"] = arc.get("answer_count", 0) + 1
        return "auto_answered"
    if outcome == "resolved":
        return "skip"
    return "escalate"


def _attach_perm_gate(result, perm_state):
    """Attach the additive GATE-01 tail to a terminal result, iff a permission
    gate was observed in this arc. No-op (no keys added) when none was — a wake
    with no gate involvement carries none of gate/auto_answered/permission_id."""
    if not perm_state:
        return result
    pid = perm_state.get("permission_id")
    if pid is None:
        return result
    result["gate"] = "permission"
    result["auto_answered"] = perm_state.get("auto_answered", False)
    result["permission_id"] = pid
    return result


def _first_pending_permission_request(client, session_id):
    """The first pending permission request on a session, or None (arm-time use).

    Reads the per-session list (``GET /session/<sid>/permission``) and returns
    the first item that carries a usable non-empty string ``id``. Returns None
    when the list is empty, unreadable, or carries no usable id — the caller
    then escalates rather than fabricating a request to auto-answer (T-10-32).
    Never raises; the id is re-validated by ``_handle_permission_gate`` before
    any reply POST, so this helper only LOCATES the request.
    """
    try:
        resp = client.get(f"/session/{session_id}/permission")
        resp.raise_for_status()
        payload = resp.json()
    except Exception:
        return None
    items = payload.get("data", []) if isinstance(payload, dict) else payload
    if not isinstance(items, list):
        return None
    for item in items:
        if isinstance(item, dict) and isinstance(item.get("id"), str) and item.get("id"):
            return item
    return None


def _record_auto_answer(watch_id, request_id):
    """Persist the last auto-answered permission to the registry (audit only).

    Additive single key ``last_auto_answer`` (``{permission_id, decision, at}``),
    never a growing list. Best-effort: a state-dir error is swallowed so
    persistence can never change the exit path (D-11 / T-10-33). No-op when
    either id is absent.
    """
    if watch_id is None or request_id is None:
        return
    try:
        update_registry_entry(watch_id, {
            "last_auto_answer": {"permission_id": request_id,
                                 "decision": "once", "at": _now_ms()}})
    except Exception:
        pass


def _permission_settle_s():
    """Settle window in seconds: ``HERMES_PERMISSION_SETTLE_S`` when it parses
    as a non-negative finite float, else ``PERMISSION_SETTLE_S`` (issue #8).

    Read at CALL time (never bound at import) so tests and ops can override
    without re-importing. A malformed, negative, non-finite or unset value
    falls back to the module constant — the settle window can never be
    poisoned into a negative sleep or a NaN. Never raises.
    """
    raw = os.environ.get("HERMES_PERMISSION_SETTLE_S")
    if raw is None:
        return PERMISSION_SETTLE_S
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return PERMISSION_SETTLE_S
    if not math.isfinite(value) or value < 0.0:
        return PERMISSION_SETTLE_S
    return value


def _settle_and_recheck_permission(client, session_id, request_id, deadline,
                                   watch_id, generation):
    """Bounded settle window + re-corroboration before a permission wake (issue #8).

    Sleeps ``min(max(0, _permission_settle_s()), max(0, deadline - now))`` —
    never past the watch's monotonic deadline — then checks, in order:

    1. deadline expired → ``"timeout"`` (the caller emits timeout semantics,
       never a blocked wake past the deadline);
    2. displaced (takeover/cancel, WAKE-07) → ``"cancelled"``;
    3. otherwise re-corroborate BOTH the frame's own pending permission
       (``_corroborate_permission_pending`` — ``request_id`` ONLY, never a
       sticky id; CR-01/WR-01.04/WAKE-07) and the pending forms
       (``_pending_form_state``), returning:

       - ``"empty"``            — permission corroboration ``empty`` AND the
         form check confirmed empty: the gate is gone, suppress the wake;
       - ``"form"``             — form confirmed pending: wake the blocked
         form path (AF-7: never auto-answered, zero POSTs);
       - ``"form_unconfirmed"`` — permission empty but the form check
         unreadable: fail closed as a permission escalation;
       - ``"present"``          — the gate is still pending: wake once;
       - ``"unconfirmed"``      — permission corroboration unreadable (or an
         invalid/missing ``request_id``): fail closed, zero POSTs.

    READ-ONLY and total: no POST ever, never raises, bounded by the existing
    per-route attempt counts. A malformed frame (``request_id`` None/invalid)
    has nothing to corroborate and fails closed as ``"unconfirmed"`` — the
    settle never suppresses it and never invents an id.
    """
    sleep_s = min(max(0.0, _permission_settle_s()),
                  max(0.0, deadline - time.monotonic()))
    if sleep_s > 0:
        time.sleep(sleep_s)
    if time.monotonic() >= deadline:
        return "timeout"
    if _displaced(watch_id, generation):
        return "cancelled"
    corroboration = _corroborate_permission_pending(client, session_id, request_id)
    if corroboration == "empty":
        has_form, form_confirmed = _pending_form_state(client, session_id)
        if has_form and form_confirmed:
            return "form"
        if not form_confirmed:
            return "form_unconfirmed"
        return "empty"
    if corroboration == "present":
        return "present"
    return "unconfirmed"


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


def _sweep_tree_gates(client, root, watched):
    """Arm-time sweep of forms AND permissions across root + every member.

    Productized semantics of the retired shell sweep stopgap
    (D-04: do not re-invent traversal — the closure comes from 10-03's
    ``resolve_tree`` and this sweep only reads each member).

    Deterministic order — root FIRST, then sorted member ids — so the same
    snapshot always names the same owning session, and the root is queried
    exactly once even when a parentID cycle re-reaches it (T-10-20). Every id
    is re-validated against the generic guard BEFORE any path interpolation
    (T-10-17): an invalid id is skipped with no request and coverage is marked
    degraded, never silently dropped.

    A failed check is NEVER read as "no gate": it marks ``coverage`` degraded
    and counts toward ``_SWEEP_MAX_UNCONFIRMED``, after which the scan stops
    and the watch ARMS rather than waking on a fabricated gate. A confirmed
    hit found before the failure is still reported.

    READ-ONLY (T-10-18 / AF-7): only GET form/permission lists — no
    ``POST .../reply``, no auto-answer of a form, no permission decision.
    Never raises: each member goes through the already-returning helpers.
    """
    result = {"checked": 0, "forms": 0, "permissions": 0,
              "coverage": "full", "hit": None}
    order = [root] + sorted(sid for sid in watched if sid != root)
    unconfirmed = 0
    for sid in order:
        if _validate_session_id_generic(sid) is not None:
            # No request, no path interpolation — and never silent (T-10-17).
            result["coverage"] = "degraded"
            continue
        result["checked"] += 1
        has_form, form_ok = _pending_form_state(client, sid)
        has_permission, permission_ok = _pending_permission_state(client, sid)
        if has_form:
            result["forms"] += 1
        if has_permission:
            result["permissions"] += 1
        if result["hit"] is None and (has_form or has_permission):
            # A form outranks a permission on the SAME member (AF-7's
            # interactive gate); both counters still increment.
            result["hit"] = {"session_id": sid,
                             "gate": "form" if has_form else "permission"}
        if form_ok and permission_ok:
            unconfirmed = 0
        else:
            result["coverage"] = "degraded"
            unconfirmed += 1
            if unconfirmed >= _SWEEP_MAX_UNCONFIRMED:
                # Bounded stop (T-10-19): arm degraded, keep any hit found.
                break
    return result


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


def _iter_sse(client, types, deadline=None, on_tick=None):
    """Yield parsed SSE events (dicts with type/data) for the given types.

    ``deadline`` is a ``time.monotonic()`` budget checked at the top of every
    line — BEFORE the blank/comment/data-prefix skip — so comment-only
    heartbeats also observe it and a quiet stream raises ``_DeadlineReached``
    instead of blocking past the budget (Pitfall 2 / T-9-06).

    ``on_tick`` (WAKE-11 / 10-05) is called immediately AFTER that deadline
    check and BEFORE the skip, so a server heartbeat line ticks the stale
    poller too. The tick is a clock, never a liveness signal: it does not reset
    ``last_updated`` nor count toward any error budget (Pitfall 5).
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
            if on_tick is not None:
                on_tick()
            if not line or line.startswith(":") or not line.startswith("data: "):
                continue
            try:
                ev = json.loads(line[6:])
            except Exception:
                continue
            if isinstance(ev, dict):
                yield ev


def _log_route_params(last_seq):
    """The live-verified parameter shape for the durable-log route (D-12).

    ``after`` is a decimal STRING of the cursor's last_seq, ``follow`` is
    always the literal "false" (a one-shot bounded read, never a live
    tail). Never a bare int, never follow true.
    """
    return {"after": str(int(last_seq or 0)), "follow": "false"}


def _validate_replayed_event(ev, cursor, high_water, session_id):
    """The replayed event if it may be delivered, else None (T-10-36).

    Requires a dict with a non-empty string ``type``, the watched session id
    (format-checked), and a ``durable.seq`` strictly greater than BOTH the
    persisted cursor and the replay high-water mark — an event at or below
    the cursor is never replayed, so a hostile or stale body cannot re-fire
    a delivered event. Without a seq, falls back to ``created`` strictly
    greater than the cursor's ``last_created``. Never mutates the event.
    """
    if not isinstance(ev, dict):
        return None
    etype = ev.get("type")
    if not isinstance(etype, str) or not etype:
        return None
    sid = _event_session_id(ev)
    if sid != session_id or _validate_session_id_generic(sid) is not None:
        return None
    seq = _event_seq(ev)
    if seq is not None:
        if seq <= int(cursor.get("last_seq", 0) or 0):
            return None
        if seq <= int(high_water or 0):
            return None
        return ev
    if _event_created(ev) > int(cursor.get("last_created", 0) or 0):
        return ev
    return None


def replay_catchup(client, session_id, cursor):
    """Bounded, GET-only replay of the durable session log from a cursor.

    Live-verified D-12 contract: ``GET /experimental/session/<id>/log`` with
    ``after`` (decimal string) and ``follow=false``; the first event is the
    ``log.synced`` head marker (never an event itself); 200 arrives as
    ``text/event-stream``. A ``200 text/html`` answer (the SPA shell) is
    NEVER parsed: the status check and the content-type guard run BEFORE any
    line is read, and a non-SSE body degrades to the mandatory state check
    (reason ``non-sse``) — the trap is never treated as a working route.

    Returns ``{"mode", "reason", "events", "head_seq", "entries"}``:
    ``mode`` is log-replay when at least one event was accepted, else
    state-check; ``reason`` is one of _CATCHUP_REASONS (replayed, empty-log,
    non-sse, replay-error, capped); ``events`` are the accepted events in
    stream order; ``head_seq`` is the marker's seq or None. Bounded by
    REPLAY_DEADLINE_S (checked per line, BEFORE the blank/comment skip) and
    REPLAY_MAX_EVENTS; the ``with`` block closes the response before the
    caller opens the live /event stream (T-10-38). Any exception — connect,
    HTTP status, malformed JSON, mid-iteration failure — degrades to
    state-check/replay-error with NO events: a partial or hostile read never
    fabricates a wake, and the arm-time state check stays authoritative
    (A2). The request is GET-only, always (prohibition: never a non-GET to
    the log route).
    """
    import httpx

    out = {"mode": "state-check", "reason": "replay-error", "events": [],
           "head_seq": None, "entries": 0}
    # T-10-39: validate BEFORE the URL is built — an invalid id issues no
    # request at all and degrades to the state check.
    if _validate_session_id_generic(session_id) is not None:
        return out
    cursor = cursor if isinstance(cursor, dict) else {}
    accepted = []
    high_water = 0
    try:
        with client.stream("GET", f"/experimental/session/{session_id}/log",
                           params=_log_route_params(cursor.get("last_seq")),
                           timeout=httpx.Timeout(connect=5.0,
                                                 read=REPLAY_READ_TIMEOUT_S,
                                                 write=None, pool=5.0)) as resp:
            # T-10-35: status first, then the content-type guard — a non-SSE
            # body (the 200 text/html SPA trap) is never parsed.
            resp.raise_for_status()
            ctype = resp.headers.get("content-type", "")
            if "text/event-stream" not in ctype:
                return {"mode": "state-check", "reason": "non-sse",
                        "events": [], "head_seq": None, "entries": 0}
            deadline = time.monotonic() + REPLAY_DEADLINE_S
            for line in resp.iter_lines():
                # Checked BEFORE the blank/comment skip so a silent stream
                # cannot block the arm (T-10-38).
                if time.monotonic() >= deadline:
                    break
                if not line or line.startswith(":"):
                    continue
                if not line.startswith("data: "):
                    continue
                try:
                    ev = json.loads(line[6:])
                except Exception:
                    continue
                if not isinstance(ev, dict):
                    continue
                if ev.get("type") == "log.synced":
                    # Head marker: record its seq, never an event (D-12).
                    try:
                        out["head_seq"] = int(ev.get("seq"))
                    except Exception:
                        pass
                    continue
                kept = _validate_replayed_event(ev, cursor, high_water,
                                                session_id)
                if kept is None:
                    continue
                seq = _event_seq(kept)
                if seq is not None and seq > high_water:
                    high_water = seq
                accepted.append(kept)
                if len(accepted) >= REPLAY_MAX_EVENTS:
                    break  # cap reached; stop cleanly (T-10-38)
    except Exception:
        # Any failure degrades to the state check with NO events — a partial
        # or hostile read never fabricates a wake; the mandatory state check
        # still runs downstream (never a silent skip, D-12).
        out["head_seq"] = None
        return out
    out["events"] = accepted
    out["entries"] = len(accepted)
    if not accepted:
        out["mode"] = "state-check"
        out["reason"] = "empty-log"
    elif len(accepted) >= REPLAY_MAX_EVENTS:
        out["mode"] = "log-replay"
        out["reason"] = "capped"
    else:
        out["mode"] = "log-replay"
        out["reason"] = "replayed"
    return out


def _arc_result(result, arc):
    """Attach the additive loop-mode keys to a run() result (D-04).

    Loop-mode results carry loop_through_blocked/last_status/blocked_reached
    AFTER the contractual key set; non-loop results are returned untouched so
    the 09-02 payload stays byte-identical.

    WAKE-09 (10-07): the catchup/catchup_reason pair also rides through here
    when the arc recorded one (the catch-up arm ran), so every arc-aware exit
    carries the stated catch-up path into _build_payload's additive tail. A
    pre-arm error exit never reaches here and renders the cold-start default.
    """
    if "catchup" in arc:
        result["catchup"] = arc["catchup"]
    if "catchup_reason" in arc:
        result["catchup_reason"] = arc["catchup_reason"]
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


def _stale_result(age_ms, last_updated, source, threshold_ms, arc):
    """Additive ``stale`` wake result (WAKE-11 / D-08, exit 2).

    ``detail`` names the frozen age in whole minutes; the additive ``stale``
    object carries the exact age/threshold/last_updated/source so the gateway
    can act on it. ``rearm``/``next_action`` come from the plugin-authored
    maps only (T-9-02: never interpolate server text). Loop context rides on
    through ``_arc_result`` (D-04), so a loop-mode stale wake keeps its arc.
    """
    result = _mk_result("stale", None, f"no update for {age_ms // 60000} min (frozen?)")
    result["stale"] = {"age_ms": age_ms, "threshold_ms": threshold_ms,
                       "last_updated": last_updated, "source": source}
    return _arc_result(result, arc)


def _stale_exit(tick, arc, stale_after_ms):
    """Map a ``_StaleTick`` to its ``(code, result)`` exit — one semantic, one place.

    Displaced -> the exact 10-02 ``cancelled`` result (a labeled non-event,
    never a misleading stale wake; D-08). Otherwise -> the additive ``stale``
    result on exit 2 (D-08: stale rides the frozen exit code, never a new one).
    Shared by every ``except _StaleTick`` site so the handler logic lives once.
    """
    if tick.displaced:
        return 2, _arc_result(_mk_result("cancelled", None,
                             "watch cancelled or replaced (no action)"), arc)
    return 2, _stale_result(tick.age_ms, tick.last_updated, tick.source,
                            stale_after_ms, arc)


# --- Issue #17: silent status-poll watchdog mode -----------------------------
# The SSE arm stays the default and is byte-for-byte unchanged; poll mode is an
# ADDITIVE alternative transport for the same wake contract. Hard rules (PLAN
# 261216-062639): the poll path is GET-only with ZERO POSTs (AF-7 — nothing is
# ever auto-answered), no LLM call exists in this process, the SSE watch
# behaviour is byte-identical when ``poll`` is not set, and cross-mode
# deduplication goes through the shared registry so at most one wake fires per
# transition per session id (SSE and poll watches never double-wake).

# Bounded safe charset for a server-derived gate id riding on a payload key:
# the generic id charset plus a length bound (T-9-02: never interpolate raw
# server text; an unsafe/oversized id renders as None, never trimmed text).
_POLL_GATE_ID_MAX = 128


def _poll_validate_params(poll_base_s, poll_jitter_s, poll_stagnation_ms):
    """Validate the per-watch poll parameters → ``(values, error)``.

    Returns clamped ``(base_s, jitter_s, stagnation_ms)`` or ``(None, detail)``
    when a value is a bool, non-numeric, non-finite, or out of range. The
    detail names the offending field (plugin-authored text only). Clamps:
    base 0.05..3600 s, jitter 0..3600 s, stagnation 1000..86400000 ms.
    """
    def _num(value, name):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return None
        try:
            value = float(value)
        except (TypeError, ValueError):
            return None
        if not math.isfinite(value):
            return None
        return value

    base = _num(poll_base_s, "poll_base_s")
    if base is None or base < _POLL_BASE_MIN_S or base > _POLL_BASE_MAX_S:
        return None, (f"poll_base_s must be a finite number between "
                      f"{_POLL_BASE_MIN_S} and {_POLL_BASE_MAX_S}")
    jitter = _num(poll_jitter_s, "poll_jitter_s")
    if jitter is None or jitter < _POLL_JITTER_MIN_S or jitter > _POLL_JITTER_MAX_S:
        return None, (f"poll_jitter_s must be a finite number between "
                      f"{_POLL_JITTER_MIN_S} and {_POLL_JITTER_MAX_S}")
    if (isinstance(poll_stagnation_ms, bool)
            or not isinstance(poll_stagnation_ms, (int, float))
            or not math.isfinite(float(poll_stagnation_ms))
            or poll_stagnation_ms < _POLL_STAGNATION_MIN_MS
            or poll_stagnation_ms > _POLL_STAGNATION_MAX_MS):
        return None, (f"poll_stagnation_ms must be an integer between "
                      f"{_POLL_STAGNATION_MIN_MS} and {_POLL_STAGNATION_MAX_MS}")
    return (base, jitter, int(poll_stagnation_ms)), None


def _poll_gate_id(first_id):
    """Bound a server-derived gate id for a payload key, or None.

    Only a ``str`` inside the generic charset and ``_POLL_GATE_ID_MAX`` long
    survives; anything else (missing, unsafe, oversized) renders as None —
    never truncated server text (T-9-02).
    """
    if (isinstance(first_id, str) and first_id
            and len(first_id) <= _POLL_GATE_ID_MAX
            and _GENERIC_ID_RE.match(first_id)):
        return first_id
    return None


def _poll_fingerprint(session, active_children, forms, permissions):
    """Compact state fingerprint (flat 7 keys, clamped scalar values only).

    ``outcome``, ``time_busy``, ``time_idle``, ``time_updated`` come from the
    session row (None when absent/unusable — never fabricated);
    ``active_children`` is the pure WAKE-12 count (None when the scan was
    degraded); ``pending_forms``/``pending_permissions`` are the pending
    counts from ``_poll_pending_items`` (None when unreadable — a failed
    read is NEVER a fabricated 0, T-10-49). No server free text rides here:
    every value is None or a scalar (bool/int/float/str).
    """
    t = session.get("time") if isinstance(session, dict) else None
    t = t if isinstance(t, dict) else {}
    outcome = session.get("outcome") if isinstance(session, dict) else None
    if not isinstance(outcome, (str, int, float, bool)) or isinstance(outcome, bool):
        outcome = None
    return {
        "outcome": outcome,
        "time_busy": t.get("busy"),
        "time_idle": t.get("idle"),
        "time_updated": t.get("updated"),
        "active_children": active_children,
        "pending_forms": forms,
        "pending_permissions": permissions,
    }


def _run_poll_watch(session_id, until, timeout_ms, watch_id=None,
                    poll_base_s=None, poll_jitter_s=None,
                    poll_stagnation_ms=None, state=None):
    """Issue #17: block on a silent GET-only status-poll loop.

    Mirrors ``_run_watch``'s arm order (validate ids → dedup check → registry
    arm → displacement check → fail-fast session read), then polls until one
    wake fires, the budget expires, or the watch is displaced/cancelled.
    GET-only with ZERO POSTs (AF-7): the pending lists are read, never
    answered. The wake vocabulary is the existing one — terminal outcome →
    ``done`` (exit 0); a pending form/permission confirmed on TWO consecutive
    readable polls → ``blocked`` (exit 0, informational only); a frozen
    ``time.updated`` while busy with no active child past the stagnation
    threshold → ``stale`` (exit 2, the existing stale result shape). Every
    wake carries the additive ``poll`` tail (fingerprint + reason + count).
    """
    bad = _validate_session_id_generic(session_id)
    if bad:
        return 3, _mk_result("error", None, bad)
    resolved_watch_id = _resolve_watch_id(session_id, watch_id)
    if resolved_watch_id is None:
        return 3, _mk_result("error", None, f"watch_id {watch_id!r} has invalid format")
    watch_id = resolved_watch_id
    until = list(until or ["done", "blocked"])

    # Per-watch poll parameters (issue #17): validated + clamped BEFORE any
    # registry write or request; a rejected value is a plugin-authored error.
    params, param_err = _poll_validate_params(
        poll_base_s if poll_base_s is not None else POLL_BASE_INTERVAL_S,
        poll_jitter_s if poll_jitter_s is not None else POLL_JITTER_S,
        poll_stagnation_ms if poll_stagnation_ms is not None else POLL_STAGNATION_MS)
    if param_err:
        return 3, _mk_result("error", None, param_err)
    poll_base_s, poll_jitter_s, poll_stagnation_ms = params

    # Cross-mode dedup (issue #17): a LIVE watch on the same session id in
    # the OTHER mode owns the wake — this arm exits as a labeled non-event
    # WITHOUT writing its registry entry (no double wake per transition).
    # Checked BEFORE the arm write so the registry keeps the live sibling.
    sibling = _live_sibling_watch(session_id, watch_id, "poll")
    if sibling is not None:
        return 2, _mk_result("cancelled", None,
                             "live watch on this session (no action)")

    # Persist the arm BEFORE any API interaction (D-01 discipline): one
    # registry entry per watch_id, generation = previous + 1, carrying the
    # mode and the per-watch poll parameters so a later reader can tell a
    # poll watch from an SSE watch.
    entry = write_registry_entry(watch_id, {
        "pid": os.getpid(), "session_id": session_id,
        "tree_root": session_id, "tree": False, "mode": "poll",
        "poll_base_s": poll_base_s, "poll_jitter_s": poll_jitter_s,
        "poll_stagnation_ms": poll_stagnation_ms, "until": list(until)})
    generation = entry.get("generation")
    if state is not None:
        state["watch_id"] = watch_id
        state["generation"] = generation
    if _displaced(watch_id, generation):
        return 2, _mk_result("cancelled", None,
                             "watch cancelled or replaced (no action)")

    deadline = _poll_monotonic() + max(timeout_ms, 1) / 1000.0
    poll_count = 0
    last_fp = None
    gate_streak = 0          # consecutive readable polls carrying the SAME gate
    gate_signature = None    # (gate_class, gate_id) of the current streak
    frozen_since_ms = None   # wall-clock ms when the frozen condition was seen
    with _client.build_client(timeout=15.0) as client:
        # Fail fast on an unknown session id instead of polling forever
        # (the _run_watch order: one GET before the loop starts).
        try:
            initial = _session_payload(client, session_id)
        except Exception as e:
            return 3, _mk_result("error", None, f"session {session_id} not reachable: {e}")
        if initial is None:
            return 3, _mk_result("error", None, f"session {session_id} not found")
        while True:
            # Displacement (WAKE-07/08) before ANY wake: a takeover or cancel
            # exits as the labeled non-event, never a misleading wake.
            if _displaced(watch_id, generation):
                return 2, _mk_result("cancelled", None,
                                     "watch cancelled or replaced (no action)")
            # Cross-mode dedup re-checked before every wake: an SSE sibling
            # armed between ticks suppresses this watch (issue #17).
            if _live_sibling_watch(session_id, watch_id, "poll") is not None:
                return 2, _mk_result("cancelled", None,
                                     "live watch on this session (no action)")

            session = None
            degraded = False
            try:
                session = _session_payload(client, session_id)
            except Exception:
                degraded = True
            if session is None and not degraded:
                # 404/None after the arm: the session is gone — exit 3 error.
                return 3, _mk_result("error", None, f"session {session_id} not found")
            if degraded:
                # Degraded tick: no wake, no fingerprint change emitted, and
                # both streaks reset (an unreadable list never proves absence
                # nor presence).
                last_fp = None
                gate_streak = 0
                gate_signature = None
                frozen_since_ms = None
            else:
                # One GET /session scan for the active-child count (WAKE-10
                # mechanism reused); a degraded scan yields None, never 0.
                try:
                    members, coverage, sessions = _resolve_tree_members(client, session_id)
                except Exception:
                    members, coverage, sessions = set(), "degraded", None
                if coverage != "full" or sessions is None:
                    active_children = None
                else:
                    t = session.get("time") if isinstance(session, dict) else None
                    t = t if isinstance(t, dict) else {}
                    parent_idle = t.get("idle")
                    children = _active_children(sessions, members, parent_idle)
                    active_children = len(children)

                forms = _poll_pending_items(client, session_id, "form")
                permissions = _poll_pending_items(client, session_id, "permission")
                # The fingerprint carries the COUNTS only (None when the list
                # was unreadable); the (count, first_id) tuples stay local.
                fp = _poll_fingerprint(
                    session, active_children,
                    forms[0] if forms is not None else None,
                    permissions[0] if permissions is not None else None)

                # Wake rule (a): terminal outcome → done (exit 0). The
                # session_state strict rule is the single predicate.
                if _session_done(session):
                    outcome = session.get("outcome")
                    outcome = (outcome if outcome in _session_state.TERMINAL_OUTCOMES
                               else None)
                    result = _mk_result("done", "done",
                                        "session reached a terminal outcome",
                                        outcome=outcome)
                    result["poll"] = {"fingerprint": fp, "reason": "terminal",
                                      "poll_count": poll_count + 1}
                    return 0, result

                # Wake rule (b): gate confirmation on TWO consecutive
                # readable polls (a form wins over a permission).
                forms_n = forms[0] if forms is not None else 0
                perms_n = permissions[0] if permissions is not None else 0
                if forms_n > 0:
                    signature = ("form", _poll_gate_id(forms[1]))
                elif perms_n > 0:
                    signature = ("permission", _poll_gate_id(permissions[1]))
                else:
                    signature = None
                if signature is not None and signature == gate_signature:
                    gate_streak += 1
                else:
                    gate_signature = signature
                    gate_streak = 1 if signature is not None else 0
                if signature is not None and gate_streak >= 2:
                    gate_class, gate_id = signature
                    result = _mk_result("blocked", "blocked",
                                        "pending gate confirmed on consecutive polls",
                                        outcome=None, form_confirmed=True)
                    result["gate"] = gate_class
                    result["poll"] = {"fingerprint": fp, "reason": "gate",
                                      "poll_count": poll_count + 1}
                    if gate_id is not None:
                        result["poll"]["gate_id"] = gate_id
                        if gate_class == "permission":
                            result["permission_id"] = gate_id
                    return 0, result

                # Wake rule (c): stagnation — busy with no active child and a
                # frozen time.updated strictly past the per-watch threshold.
                busy = fp["time_busy"]
                updated = fp["time_updated"]
                updated_num = (not isinstance(updated, bool)
                               and isinstance(updated, (int, float)))
                frozen = (bool(busy) and active_children == 0 and updated_num)
                if frozen:
                    if frozen_since_ms is None:
                        frozen_since_ms = _now_ms()
                    elif _now_ms() - frozen_since_ms > poll_stagnation_ms:
                        age_ms = max(0, _now_ms() - int(updated))
                        result = _stale_result(age_ms, int(updated), "updated",
                                               poll_stagnation_ms, {})
                        # Issue #17: the poll stagnation wake names its own
                        # match (the SSE stale path keeps matched=None — that
                        # shape is byte-for-byte unchanged).
                        result["matched"] = "stale"
                        result["poll"] = {"fingerprint": fp, "reason": "stagnation",
                                          "poll_count": poll_count + 1}
                        return 2, result
                else:
                    frozen_since_ms = None
                last_fp = fp

            # Quiet tick: sleep the per-watch jittered interval, clamped to
            # the deadline; expiry exits 2 timeout (the existing shape).
            interval = _poll_interval(poll_base_s, poll_jitter_s)
            sleep_s = max(0.0, min(interval, deadline - _poll_monotonic()))
            poll_count += 1
            if sleep_s <= 0.0:
                return 2, _timeout_result({})
            _poll_sleep(sleep_s)


def run(session_id, until, timeout_ms, loop_through_blocked=False, watch_id=None,
        tree=False, stale_after_ms=None, poll=False, poll_base_s=None,
        poll_jitter_s=None, poll_stagnation_ms=None):
    """Thin public wrapper (10-02): _run_core + generation-guarded exit record.

    Keeps the 10-01 signature and contract. The registry exit record moved
    here from main() so the generation guard lives in one place: a displaced
    waiter (older generation) never clobbers the newer arm's entry (T-10-09),
    an unresolvable id still skips the write entirely (no file for a bad id),
    and a persistence failure never changes the exit code or the single JSON
    line (_record_exit swallows every state-dir error).

    ``tree`` (10-03 / WAKE-10, per-call opt-in, default OFF) widens the
    membership set to the root's parentID descendant closure; the wake
    contract is unchanged and the additive ``tree`` key rides on every exit.

    ``stale_after_ms`` (10-05 / WAKE-11, D-07): liveness threshold in ms, used
    only when ``"stale"`` is in ``until``. Defaults to 1800000 (30 min); a
    bool, a non-int, or a value outside 1000..86400000 is rejected with exit 3
    (the existing error code — D-08 freezes 0/2/3, never a new code). When
    ``stale`` is absent this parameter is inert and behavior is unchanged.
    """
    if "stale" in (until or []):
        if stale_after_ms is None:
            stale_after_ms = 1800000
        if (isinstance(stale_after_ms, bool) or not isinstance(stale_after_ms, int)
                or stale_after_ms < 1000 or stale_after_ms > 86400000):
            return 3, _mk_result("error", None,
                                 "stale_after_ms must be an integer between 1000 and 86400000")
    state = {}
    if poll:
        # Issue #17: the poll transport is a separate arm — no tree state, no
        # SSE loop, no cursor. The generation-guarded exit record below still
        # applies (the poll arm writes its generation into ``state``).
        code, result = _run_poll_watch(session_id, until, timeout_ms,
                                        watch_id=watch_id, state=state,
                                        poll_base_s=poll_base_s,
                                        poll_jitter_s=poll_jitter_s,
                                        poll_stagnation_ms=poll_stagnation_ms)
    else:
        code, result = _run_core(session_id, until, timeout_ms,
                                 loop_through_blocked=loop_through_blocked,
                                 watch_id=watch_id, state=state, tree=tree,
                                 stale_after_ms=stale_after_ms)
    _record_exit(_resolve_watch_id(session_id, watch_id),
                 state.get("generation"), result.get("status"), code)
    return code, result


def _run_core(session_id, until, timeout_ms, loop_through_blocked=False,
              watch_id=None, state=None, tree=False, stale_after_ms=None):
    """Tree fan-out wrapper (10-03): _run_watch + additive tree coverage.

    Builds the membership set and the tree state, runs the watch, and attaches
    the additive ``tree`` object to EVERY exit — including the setup-error,
    cancelled/displaced and timeout ones — so a tree watch always says what it
    covered (D-12: never silent). With ``tree`` off the membership set is
    exactly ``{session_id}``, the pre-10-03 behaviour, and no ``tree`` key is
    attached at all (strictly additive contract).

    The tree state is only built for a shape-valid session id (T-10-12): an
    unvalidated id never becomes a ``tree.root``, and never reaches the
    resolver.
    """
    tree = bool(tree)
    tree_state = None
    if tree and _validate_session_id_generic(session_id) is None:
        # Coverage starts "degraded"/0: no scan has succeeded yet. The first
        # successful resolution upgrades it to "full" (0 descendants included).
        tree_state = {"root": session_id, "resolved": 0, "coverage": "degraded",
                      "fired_session_id": None}
    code, result = _run_watch(session_id, until, timeout_ms,
                              loop_through_blocked=loop_through_blocked,
                              watch_id=watch_id, state=state, tree=tree,
                              tree_state=tree_state, watched={session_id},
                              stale_after_ms=stale_after_ms)
    return code, _attach_tree(result, tree_state, session_id)


def _run_watch(session_id, until, timeout_ms, loop_through_blocked=False,
               watch_id=None, state=None, tree=False, tree_state=None,
               watched=None, stale_after_ms=None):
    """Block until the session matches an `until` state, timeout, or error.

    ``state`` (optional dict filled for the run() wrapper) receives this arm's
    resolved ``watch_id`` and ``generation`` so the exit record can be written
    behind the generation guard (T-10-09). Displacement checks (WAKE-07/08)
    observe a takeover or cancel at three points — after the arm write before
    the initial API check, at the top of every SSE event iteration BEFORE the
    session filter/dispatch, and at the start of every API-fallback cycle —
    so a displaced waiter exits 2 as the additive `cancelled` status (D-08)
    instead of producing a misleading done/blocked wake.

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

    ``watch_id`` (Phase 10 / WAKE-07): registry key for this arm. Absent or
    empty -> ``watch-<session_id>``, a value outside ``^[A-Za-z0-9_-]+$``
    -> exit 3, the same setup-error shape as an invalid session id. At arm
    time the registry entry is written (generation = previous + 1, D-01) and
    the cursor is read; the in-scope cursor guard then resumes *after* what
    the previous arm delivered.

    ``tree`` / ``tree_state`` / ``watched`` (10-03 / WAKE-10): the membership
    set this watch fires on. Off, it is exactly ``{session_id}`` — the
    pre-10-03 root-only behaviour, byte-for-byte. On, ``watched`` holds the
    root plus its resolved parentID descendants, ``tree_state`` carries the
    coverage counters, and a ``session.created`` event re-resolves the
    descendant portion in place (replacement, never append — T-10-14). The
    additive ``tree`` key itself is attached by the _run_core wrapper on every
    exit, so no return path below has to know about it.
    """
    bad = _validate_session_id_generic(session_id)
    if bad:
        return 3, _mk_result("error", None, bad)
    resolved_watch_id = _resolve_watch_id(session_id, watch_id)
    if resolved_watch_id is None:
        return 3, _mk_result("error", None, f"watch_id {watch_id!r} has invalid format")
    watch_id = resolved_watch_id
    until = list(until or ["done", "blocked"])
    loop_through_blocked = bool(loop_through_blocked)
    tree = bool(tree)
    if watched is None:
        watched = {session_id}
    # Arc state lives ONLY inside this call (D-02: no module-level state, no
    # persistent config) — one dict per watch, never shared across sessions.
    arc = {"blocked_reached": False, "last_status": None,
           "form_confirmed": None, "loop_through_blocked": loop_through_blocked}
    # GATE-01 (10-06): per-arc permission-gate state. ``answered`` guarantees one
    # POST per request id (T-10-31); ``permission_id``/``auto_answered`` ride on
    # the terminal wake via _attach_perm_gate. Initialized unconditionally — it is
    # only read/written when a permission.asked frame or an arm-time sweep hit
    # arrives, so a wake with no gate involvement carries none of the gate keys.
    # WR-04 (10-09): ``answer_count`` counts ACTUAL "once" answers only — the
    # per-arc cap reads it, so resolved/skipped gates no longer consume it
    # (``answered`` stays the pure per-id dedupe set).
    perm_state = {"auto_answered": False, "permission_id": None, "answered": set(),
                  "answer_count": 0}
    deadline = time.monotonic() + max(timeout_ms, 1) / 1000.0
    types = _subscription_types(loop_through_blocked, tree=tree)
    errors = 0
    # Persist the arm BEFORE any API interaction (D-01): one registry entry
    # per watch_id (re-arm REPLACES it; generation increments, never copied
    # between different watch_ids) and a cursor carrying the session id and
    # the persisted type list. ``tree`` records the arm's mode so a later
    # reader can tell a root-only watch from a tree watch. ``mode`` (issue
    # #17, additive) labels the arm "sse" so a poll arm armed later can
    # dedup against it via the shared registry.
    entry = write_registry_entry(watch_id, {"pid": os.getpid(), "session_id": session_id,
                                            "tree_root": session_id, "tree": tree,
                                            "mode": "sse", "until": list(until)})
    generation = entry.get("generation")
    if state is not None:
        state["watch_id"] = watch_id
        state["generation"] = generation
    # Displacement check (WAKE-07/08), point 1 of 3: a takeover or cancel
    # observed before the initial API check means this arm no longer owns the
    # watch — exit as a labeled non-event instead of waking.
    if _displaced(watch_id, generation):
        return 2, _arc_result(_mk_result("cancelled", None,
                                         "watch cancelled or replaced (no action)"), arc)
    # Issue #17 cross-mode dedup: a LIVE poll watch on the same session id
    # owns the wake — this SSE arm exits as a labeled non-event instead of
    # double-waking the transition. Checked AFTER the arm write (the SSE arm
    # keeps its registry entry; the poll sibling is the live one).
    if _live_sibling_watch(session_id, watch_id, "sse") is not None:
        return 2, _arc_result(_mk_result("cancelled", None,
                                         "live watch on this session (no action)"), arc)
    cursor = read_cursor(watch_id)
    cursor["session_id"] = session_id
    cursor["types"] = sorted(until)
    write_cursor(watch_id, cursor)
    with _client.build_client(timeout=15.0) as client:
        # Fail fast on an unknown session id instead of waiting forever.
        try:
            initial = _session_payload(client, session_id)
        except Exception as e:
            return 3, _mk_result("error", None, f"session {session_id} not reachable: {e}")
        if initial is None:
            return 3, _mk_result("error", None, f"session {session_id} not found")
        # WAKE-09 (10-07 / D-12+A2): catch-up arm. A re-armed watch replays
        # the durable session-log window from its persisted cursor BEFORE
        # anything else, so the events it missed while it was down are
        # recovered exactly once (T-10-37: the replay batch is consumed to
        # completion below and advances the cursor exactly as an in-stream
        # event does; the identical copy arriving later on the live stream
        # is dropped by _cursor_covers). The arm-time state check stays
        # MANDATORY — A2: the store was never observed to carry entries in
        # live probes — and the payload always states which path ran
        # (catchup/catchup_reason), never a silent skip.
        replay_batch = []
        if (int(cursor.get("last_seq", 0) or 0) > 0
                or int(cursor.get("last_created", 0) or 0) > 0):
            try:
                _rc = replay_catchup(client, session_id, cursor)
            except Exception:
                # A reader bug can never prevent the mandatory state check.
                _rc = {"mode": "state-check", "reason": "replay-error",
                       "events": [], "head_seq": None, "entries": 0}
            arc["catchup"] = _rc.get("mode")
            arc["catchup_reason"] = _rc.get("reason")
            replay_batch = list(_rc.get("events") or [])
        else:
            # Cold start: no cursor, zero requests to the log route, no
            # replay; the wake states the default (none/no-cursor).
            arc["catchup"] = "none"
            arc["catchup_reason"] = "no-cursor"

        def _dispatch(ev):
            """Dispatch ONE event through the watch rules: ``None`` to
            continue, a ``(code, result)`` tuple to exit.

            Extracted verbatim from the SSE consumer (10-07 Task 1) so the
            replay batch and the live stream share ONE copy of the rules —
            membership filter, cursor skip guard, GATE-01 permission engine,
            DONE/BLOCKED/RESOLUTION dispatch, cursor advance. Behaviour is
            byte-identical to the pre-10-07 inline block: the stream loop
            keeps its displacement check, tree-refresh handling and error
            budget around this call.
            """
            etype = str(ev.get("type") or "")
            ev_sid = _event_session_id(ev)
            # Membership filter (10-03): the root alone when tree is
            # off (byte-identical to the pre-10-03 equality check), the
            # root + resolved descendants when tree is on.
            if ev_sid not in watched:
                return None
            # WAKE-07/E-27 (10-10): tree-mode arm-boundary suppression.
            # A member event created strictly BEFORE the arm boundary is,
            # by construction, already reflected in that member's state —
            # drop it before the cursor guard and the gate/terminal dispatch.
            # Task 1 keeps this minimal (no coverage gates yet); Task 2 adds
            # the degraded-scan/sweep conditions and the clock clamp.
            pre_arm = _tree_member_pre_arm(ev, tree_state, session_id)
            if pre_arm and etype != "permission.asked":
                # Non-permission member event: no wake, no cursor advance
                # (deterministic — the same re-delivery is still pre-boundary).
                return None
            # Cursor skip guard (WAKE-07): an event already covered
            # by the persisted cursor is skipped, never re-fired.
            # Events filtered out by membership above are not advanced
            # or written either. This is also the dedup authority for the
            # WAKE-09 concurrency edge (T-10-37): an event recovered by
            # replay advances the cursor here, so the identical copy
            # arriving later on the live stream is dropped.
            if _cursor_covers(cursor, ev):
                return None
            # GATE-01 (10-06): permission.asked is checked/answered BEFORE
            # the blocked/terminal dispatch. A pinned-safe request on a
            # watched session is verified (E-21) and auto-answered `once`
            # with NO wake; everything else escalates with zero POSTs.
            # form.created keeps its untouched blocked dispatch (AF-7).
            if etype == "permission.asked":
                request = _permission_event_request(ev)
                # WAKE-07/E-27 (10-10): pre-arm member permission branch.
                # A pre-arm permission is corroborated (10-09) but NEVER
                # auto-answered — the pre-arm path is GET-only (no single-request
                # state GET, no reply POST). On "empty" the gate is gone (stale
                # replay): no wake, no cursor move. On "present"/"unconfirmed"
                # the gate is still pending: skip the gate engine entirely and
                # fall through to the existing blocked-escalation return.
                # An invalid/missing id leaves the pre-arm branch and behaves
                # exactly as today (corroboration returns "unconfirmed" on an
                # invalid id, so it escalates). Task 2 adds the coverage gates.
                skip_gate_engine = False
                # WR-04 (phase-10 review): when the pre-arm branch already
                # corroborated "present", the wake-time block must NOT
                # re-corroborate the same rid — the second read costs 2 more
                # GETs and its flap to "empty" could suppress a gate that was
                # just confirmed pending.
                pre_arm_present = False
                if pre_arm and request is not None:
                    rid = request.get("id")
                    if _validate_permission_id(rid) is None:
                        corroboration = _corroborate_permission_pending(client, ev_sid, rid)
                        if corroboration == "empty":
                            # Stale: no wake, no cursor move, keep listening.
                            return None
                        # present/unconfirmed: escalate without the gate engine.
                        perm_state["permission_id"] = rid
                        skip_gate_engine = True
                        pre_arm_present = (corroboration == "present")
                    else:
                        # Invalid id: leave the pre-arm branch, behave as today.
                        pass
                outcome = None
                if request is not None and not skip_gate_engine:
                    outcome = _handle_permission_gate(client, ev_sid, request,
                                                      perm_state["answered"],
                                                      perm_state)
                if outcome == "auto_answered":
                    # Audit the auto-answer as an additive registry key
                    # (T-10-33); a state-dir error never changes the path.
                    _record_auto_answer(watch_id,
                                        perm_state.get("permission_id"))
                if outcome in ("auto_answered", "skip"):
                    # gate handled, no wake — keep listening for the terminal
                    return None
                # WAKE-07 gap closure (10-09 / CR-02 / E-29): corroborate that
                # the gate is STILL pending before waking. A stale/replayed
                # permission.asked whose request the server already cleared must
                # NOT wake — a confirmed-empty pending list advances the cursor
                # (the frame cannot re-fire) and keeps the watcher listening.
                # Present or unreadable falls through to the escalation below.
                # A malformed frame (no request) and an invalid id skip it.
                # CR-01 (phase-10 review): corroborate ONLY the current
                # frame's own id — never the sticky perm_state id of an
                # earlier gate. A malformed frame (no id of its own) has
                # nothing to corroborate and escalates fail-closed below;
                # falling back to a stale rid could corroborate it against
                # the ANSWERED gate's confirmed-empty lists and suppress it.
                # WR-04 (phase-10 review): skip entirely when the pre-arm
                # branch already corroborated "present" — the second read is
                # redundant (2 more GETs) and its flap to "empty" could
                # suppress a gate just confirmed pending.
                if not pre_arm_present:
                    _cid = request.get("id") if isinstance(request, dict) else None
                    if _cid is not None and _validate_permission_id(_cid) is None:
                        if _corroborate_permission_pending(client, ev_sid, _cid) == "empty":
                            # Confirmed gone: no wake, no gate tail, keep listening.
                            perm_state["permission_id"] = None
                            _advance_cursor(cursor, ev)
                            write_cursor(watch_id, cursor)
                            return None
                # Issue #8 (permission settle window): BEFORE the escalation
                # wake, sleep PERMISSION_SETTLE_S bounded by the deadline and
                # displacement, then RE-corroborate the frame's own rid AND
                # the pending forms. Exactly ONE settle per permission wake,
                # regardless of pre_arm_present. GET-only, never raises.
                _settle_rid = request.get("id") if isinstance(request, dict) else None
                _settle = _settle_and_recheck_permission(client, ev_sid,
                                                         _settle_rid, deadline,
                                                         watch_id, generation)
                if _settle == "timeout":
                    # Budget expired mid-settle: timeout semantics, never a
                    # blocked wake past the deadline (issue #8).
                    return 2, _timeout_result(arc)
                if _settle == "cancelled":
                    # Displaced mid-settle: cancelled non-event (WAKE-07/08).
                    return 2, _arc_result(_mk_result("cancelled", None,
                                                     "watch cancelled or replaced (no action)"), arc)
                if _settle == "empty":
                    # Gate gone during the settle window: clear the sticky
                    # id, advance the cursor (the frame cannot re-fire), keep
                    # listening — no wake, no gate tail (issue #8).
                    perm_state["permission_id"] = None
                    _advance_cursor(cursor, ev)
                    write_cursor(watch_id, cursor)
                    return None
                if _settle == "form":
                    # Form confirmed pending at the settle re-check: the
                    # blocked FORM path (AF-7 — never auto-answered, zero
                    # POSTs, no permission_id on the wake; issue #8).
                    _advance_cursor(cursor, ev)
                    write_cursor(watch_id, cursor)
                    if tree_state is not None:
                        tree_state["fired_session_id"] = ev_sid
                    _res = _mk_result("blocked", "blocked",
                                      "permission gate pending: settle re-check "
                                      "found a pending form (AF-7, zero POSTs)",
                                      form_confirmed=True)
                    _res["gate"] = "form"
                    return 0, _arc_result(_res, arc)
                # "present" / "unconfirmed" / "form_unconfirmed": fall through
                # to the existing blocked permission escalation wake
                # (fail-closed, zero POSTs, own rid or omitted when malformed).
                # escalate (or a malformed frame): the triggering gate was
                # NOT auto-answered; fail closed with zero POSTs and steer to
                # the answer-permission CLI path (D-11).
                _advance_cursor(cursor, ev)
                write_cursor(watch_id, cursor)
                if tree_state is not None:
                    tree_state["fired_session_id"] = ev_sid
                _res = _mk_result(
                    "blocked", "blocked",
                    "permission gate pending: auto-answer refused "
                    "(destructive, unknown class, unreadable or capped state)",
                    form_confirmed=False)
                _res["gate"] = "permission"
                _res["auto_answered"] = False
                # WR-01 (phase-10 review): publish the CURRENT frame's own id,
                # or omit the key when the frame carries none — never the
                # sticky id of an earlier handled gate.
                _pid = request.get("id") if isinstance(request, dict) else None
                if _pid is not None:
                    _res["permission_id"] = _pid
                return 0, _arc_result(_res, arc)
            if etype in DONE_EVENTS and ("done" in until or loop_through_blocked):
                _advance_cursor(cursor, ev)
                write_cursor(watch_id, cursor)
                if tree_state is not None:
                    tree_state["fired_session_id"] = ev_sid
                # WAKE-12 (13-02): in-stream done site (2 of 4). Refresh the
                # parent row and classify before the plain done — best-effort:
                # a failed fetch or scan yields the unchanged done wake below.
                _fresh = None
                try:
                    _fresh = _session_payload(client, session_id)
                except Exception:
                    _fresh = None
                if _fresh is not None:
                    _children, _resolved, _coverage = _supervising_children(
                        client, session_id, _fresh, tree_state)
                    if _children:
                        _res = _mk_result("parent_supervising", "done",
                                          _PARENT_SUPERVISING_DETAIL,
                                          fired_event=etype,
                                          outcome=etype.rsplit(".", 1)[-1])
                        _res["tree_children"] = _children
                        _res["tree_resolved"] = _resolved
                        _res["tree_coverage"] = _coverage
                        _attach_perm_gate(_res, perm_state)
                        # WAKE-12 (13-03): in-stream enrichment attachment —
                        # total, omission-only (D-06); same exit code either way.
                        return 2, _arc_result(
                            _attach_parent_last_message(client, session_id, _res), arc)
                _res = _mk_result("done", "done", f"event {etype}",
                                  fired_event=etype,
                                  outcome=etype.rsplit(".", 1)[-1])
                _attach_perm_gate(_res, perm_state)
                return 0, _arc_result(_res, arc)
            if etype in BLOCKED_EVENTS:
                if not loop_through_blocked:
                    if "blocked" in until:
                        _advance_cursor(cursor, ev)
                        write_cursor(watch_id, cursor)
                        if tree_state is not None:
                            tree_state["fired_session_id"] = ev_sid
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
                    _advance_cursor(cursor, ev)
                    write_cursor(watch_id, cursor)
                    return None
            if etype in RESOLUTION_EVENTS and loop_through_blocked:
                # Resolution observed (primary path, D-08): the blocked
                # phase ended, the session is working again — keep
                # listening for done, never terminal.
                arc["last_status"] = "working"
                arc["form_confirmed"] = None
                _advance_cursor(cursor, ev)
                write_cursor(watch_id, cursor)
                return None
            # Accepted event that does not return: advance + persist
            # the cursor after the dispatch, preserving arrival order.
            _advance_cursor(cursor, ev)
            write_cursor(watch_id, cursor)
            return None

        # WAKE-09 concurrency edge (T-10-37): consume the replay batch to
        # completion BEFORE the live /event stream opens. A recovered
        # terminal event exits HERE, before /event is ever opened; anything
        # else advances the cursor (the dedup authority) and the watch
        # continues into the arm-time sweep and the stream.
        for _ev in replay_batch:
            _res = _dispatch(_ev)
            if _res is not None:
                return _res
        replay_batch = []  # a reconnect cycle can never re-consume it

        # Arm-time tree resolution (WAKE-10): ONE GET /session scan fills the
        # descendant membership before any event is dispatched, so a child
        # event that arrives in the first millisecond is never missed. A
        # failed scan leaves the root watched and coverage "degraded" — never
        # a silent empty tree (T-10-15/D-12).
        if tree_state is not None:
            _refresh_tree_members(watched, tree_state, client)
            # WAKE-07/E-27 (10-10): persist the arm-time boundary additively
            # BEFORE the sweep, so the boundary survives even if the sweep
            # escalates and the process exits. Root-only mode never writes
            # this key (tree_state is None). Task 2 adds the clamp.
            cursor["tree_arm_high_water"] = int(tree_state.get("arm_high_water", 0) or 0)
            write_cursor(watch_id, cursor)
            # Arm-time tree sweep (10-04 / WAKE-10): forms AND permissions
            # across the root and EVERY resolved descendant, BEFORE the root's
            # own API check — E-14's gate lives on a child the root's lists
            # hide, and blocked-before-done precedence means a confirmed hit
            # outranks a root that merely looks idle (Phase 9 rule).
            tree_state["sweep"] = _sweep_tree_gates(client, session_id, watched)
            _hit = tree_state["sweep"].get("hit")
            if isinstance(_hit, dict) and _hit.get("gate") == "permission":
                # GATE-01 (10-06) arm-time permission handoff: a permission gate
                # on a tree member is ANSWERABLE, not a dead end. Run the SAME
                # engine as the SSE path. Safe class -> answer `once`, re-sweep
                # ONCE so the cleared member stops fabricating a gate, then fall
                # through to the root check (no wake). Destructive/unknown/capped
                # -> escalate with zero POSTs. Never mutate the sweep key set.
                member = _hit.get("session_id")
                request = _first_pending_permission_request(client, member)
                outcome = ("escalate" if request is None else
                           _handle_permission_gate(client, member, request,
                                                   perm_state["answered"],
                                                   perm_state))
                _suppress = False
                if outcome == "escalate":
                    # WAKE-07 gap closure (10-09 Task 2): corroborate BOTH
                    # pending-list routes before the arm-time escalation wake.
                    # A gate resolved between the sweep and the wake must not
                    # wake (E-29): "empty" suppresses the wake, re-sweeps
                    # ONCE, and falls through to the root check when nothing
                    # remains. "present"/"unconfirmed" keep the wake (T-10-48/49).
                    # The helper validates ids and never POSTs; a malformed
                    # handoff (no request) escalates fail-closed. CR-01:
                    # corroborate ONLY the member's own handoff request id —
                    # never a stale sticky id from an earlier gate.
                    _cid = request.get("id") if isinstance(request, dict) else None
                    if (_cid is not None
                            and _validate_permission_id(_cid) is None
                            and _corroborate_permission_pending(
                                    client, member, _cid) == "empty"):
                        perm_state["permission_id"] = None
                        _suppress = True
                if outcome == "escalate" and not _suppress:
                    # Issue #8 (permission settle window): bounded settle +
                    # re-corroboration of the member's own rid AND the pending
                    # forms before the arm-time escalation wake. Exactly ONE
                    # settle, GET-only, never raises. The five-key tree.sweep
                    # shape is never mutated by the settle.
                    _settle_rid = request.get("id") if isinstance(request, dict) else None
                    _settle = _settle_and_recheck_permission(client, member,
                                                             _settle_rid, deadline,
                                                             watch_id, generation)
                    if _settle == "timeout":
                        # Budget expired mid-settle: timeout semantics, never
                        # a blocked wake past the deadline (issue #8).
                        return 2, _timeout_result(arc)
                    if _settle == "cancelled":
                        # Displaced mid-settle: cancelled non-event (WAKE-07/08).
                        return 2, _arc_result(_mk_result("cancelled", None,
                                                         "watch cancelled or replaced (no action)"), arc)
                    if _settle == "empty":
                        # Gate gone during the settle window: suppress the
                        # wake, audit the auto-answer (if any), re-sweep ONCE
                        # and fall through when nothing remains (issue #8).
                        perm_state["permission_id"] = None
                        if outcome == "auto_answered":
                            _record_auto_answer(watch_id, perm_state.get("permission_id"))
                        tree_state["sweep"] = _sweep_tree_gates(client, session_id, watched)
                        _hit2 = tree_state["sweep"].get("hit")
                        if isinstance(_hit2, dict):
                            if _hit2.get("gate") == "permission":
                                member2 = _hit2.get("session_id")
                                req2 = _first_pending_permission_request(client, member2)
                                _pid = req2.get("id") if isinstance(req2, dict) else None
                                if _pid is not None:
                                    perm_state["permission_id"] = _pid
                                _res = _mk_result("blocked", "blocked",
                                                  "arm-time tree sweep: permission gate "
                                                  "pending and not auto-answered",
                                                  form_confirmed=False)
                                _res["gate"] = "permission"
                                _res["auto_answered"] = False
                                if _pid is not None:
                                    _res["permission_id"] = _pid
                                return 0, _arc_result(_res, arc)
                            # A form remains: 10-04's blocked wake, byte-for-byte.
                            return 0, _arc_result(_mk_result("blocked", "blocked",
                                                             _SWEEP_BLOCKED_DETAIL,
                                                             form_confirmed=True), arc)
                        # No remaining hit: fall through to the root
                        # _check_api with no wake (issue #8).
                    elif _settle == "form":
                        # Form confirmed pending at the settle re-check: the
                        # blocked FORM path (AF-7 — never auto-answered, zero
                        # POSTs, no permission_id; issue #8).
                        _res = _mk_result("blocked", "blocked",
                                          _SWEEP_BLOCKED_DETAIL,
                                          form_confirmed=True)
                        _res["gate"] = "form"
                        return 0, _arc_result(_res, arc)
                    # "present" / "unconfirmed" / "form_unconfirmed": keep the
                    # existing fail-closed blocked permission wake below.
                    _res = _mk_result("blocked", "blocked",
                                      "arm-time tree sweep: permission gate "
                                      "pending and not auto-answered",
                                      form_confirmed=False)
                    _res["gate"] = "permission"
                    _res["auto_answered"] = False
                    # WR-01 (phase-10 review): publish the member's own
                    # handoff request id, or omit the key for a malformed
                    # handoff — never a stale id from an earlier gate.
                    _pid = request.get("id") if isinstance(request, dict) else None
                    if _pid is not None:
                        _res["permission_id"] = _pid
                    return 0, _arc_result(_res, arc)
                # auto_answered, skip, or corroborated-empty suppression:
                # audit the auto-answer (if any), then re-sweep exactly ONCE.
                # A remaining gate wakes; none falls through to the root
                # _check_api with no wake (the resolved gate is gone).
                if outcome == "auto_answered":
                    _record_auto_answer(watch_id, perm_state.get("permission_id"))
                tree_state["sweep"] = _sweep_tree_gates(client, session_id, watched)
                _hit2 = tree_state["sweep"].get("hit")
                if isinstance(_hit2, dict):
                    if _hit2.get("gate") == "permission":
                        # Another permission remains: escalate it (zero POSTs) so
                        # the wake is never a blind answer. WR-03 (phase-10
                        # review): resolve the rid from the re-sweep hit itself —
                        # the sticky id may have been reset by a preceding
                        # corroborated-empty suppression, so the wake must never
                        # lose (or stale-name) the remaining gate.
                        member2 = _hit2.get("session_id")
                        req2 = _first_pending_permission_request(client, member2)
                        _pid = req2.get("id") if isinstance(req2, dict) else None
                        if _pid is not None:
                            perm_state["permission_id"] = _pid
                        # Issue #8 (permission settle window): the remaining
                        # gate gets its own bounded settle + re-corroboration
                        # before its escalation wake (GET-only, never raises;
                        # the five-key tree.sweep shape is never mutated).
                        _settle2 = _settle_and_recheck_permission(client, member2,
                                                                  _pid, deadline,
                                                                  watch_id, generation)
                        if _settle2 == "timeout":
                            return 2, _timeout_result(arc)
                        if _settle2 == "cancelled":
                            return 2, _arc_result(_mk_result("cancelled", None,
                                                             "watch cancelled or replaced (no action)"), arc)
                        if _settle2 == "empty":
                            # Gone during the settle window: the re-sweep-once
                            # budget is spent — fall through to the root
                            # _check_api with no wake (issue #8).
                            perm_state["permission_id"] = None
                        elif _settle2 == "form":
                            # Form confirmed pending at the settle re-check:
                            # blocked FORM path (AF-7, zero POSTs; issue #8).
                            _res = _mk_result("blocked", "blocked",
                                              _SWEEP_BLOCKED_DETAIL,
                                              form_confirmed=True)
                            _res["gate"] = "form"
                            return 0, _arc_result(_res, arc)
                        # "present" / "unconfirmed" / "form_unconfirmed": keep
                        # the existing fail-closed blocked permission wake.
                        else:
                            _res = _mk_result("blocked", "blocked",
                                              "arm-time tree sweep: permission gate "
                                              "pending and not auto-answered",
                                              form_confirmed=False)
                            _res["gate"] = "permission"
                            _res["auto_answered"] = False
                            if _pid is not None:
                                _res["permission_id"] = _pid
                            return 0, _arc_result(_res, arc)
                    # A form remains: 10-04's blocked wake, byte-for-byte.
                    return 0, _arc_result(_mk_result("blocked", "blocked",
                                                     _SWEEP_BLOCKED_DETAIL,
                                                     form_confirmed=True), arc)
                # No remaining hit: fall through to the root _check_api (no wake).
            elif isinstance(_hit, dict):
                # FORM hit: 10-04 behaviour byte-for-byte (no permission fetch,
                # no POST) — AF-7's interactive gate is never auto-answered.
                return 0, _arc_result(_mk_result("blocked", "blocked",
                                                 _SWEEP_BLOCKED_DETAIL,
                                                 form_confirmed=True), arc)

        matched, form_confirmed = _check_api(client, session_id, until, session=initial)
        if matched == "done":
            # WAKE-12 (13-02): before a plain done, check whether the parent
            # still supervises an ACTIVE child — arm-time classification site
            # (1 of 4; the other three are the in-stream DONE_EVENTS, SSE-close
            # and SSE-error done returns). Best-effort: a failed scan yields
            # the unchanged done wake below.
            _children, _resolved, _coverage = _supervising_children(
                client, session_id, initial, tree_state)
            if _children:
                _res = _mk_result("parent_supervising", "done",
                                  _PARENT_SUPERVISING_DETAIL,
                                  outcome=_match_outcome(initial, "done"),
                                  form_confirmed=form_confirmed)
                _res["tree_children"] = _children
                _res["tree_resolved"] = _resolved
                _res["tree_coverage"] = _coverage
                # WAKE-12 (13-03): the enrichment attachment point — total,
                # omission-only (D-06); the status guard makes it inert on
                # every other wake.
                return 2, _arc_result(
                    _attach_parent_last_message(client, session_id, _res), arc)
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

        # WAKE-11 (10-05 / D-07): the stale poller. Wired ONLY when `stale` is
        # in `until`; age is wall-clock epoch ms from time.updated (via _now_ms),
        # polled on its OWN cadence (STALE_POLL_INTERVAL_S), independent of the
        # SSE error budget (Pitfall 5). Tree staleness is ROOT-only (Research
        # Pattern 4): _stale_eval always reads the root session_id, never a
        # descendant. Displacement is checked FIRST so a cancelled/replaced watch
        # exits `cancelled`, never stale (10-02 ordering).
        stale_enabled = "stale" in until
        if stale_enabled:
            def _stale_eval(session=None):
                if _displaced(watch_id, generation):
                    raise _StaleTick(displaced=True)
                is_stale, age, last_updated, source = _stale_state(
                    client, session_id, stale_after_ms, session=session)
                if is_stale:
                    raise _StaleTick(displaced=False, age_ms=age,
                                     last_updated=last_updated, source=source)

            _last_poll = [0.0]  # monotonic throttle; never stored as a liveness value

            def _tick():
                # A heartbeat line only triggers this poll — it never resets
                # last_updated and never counts as an update (Research Pattern 4).
                now = time.monotonic()
                if now - _last_poll[0] >= STALE_POLL_INTERVAL_S:
                    _last_poll[0] = now
                    _stale_eval()
        else:
            _stale_eval = None
            _tick = None

        if _stale_eval is not None:
            # Eval point 1 (10-05): right after the initial API check found no
            # match, before the loop — reuse the already-fetched `initial` so no
            # extra GET is spent. Raised _StaleTick is caught here (this call is
            # outside the in-loop try), mapped by the one _stale_exit semantic.
            try:
                _stale_eval(session=initial)
            except _StaleTick as tick:
                return _stale_exit(tick, arc, stale_after_ms)

        # Reconnect refresh flag (10-03, RESEARCH Pattern 3): the arm-time scan
        # above is the FIRST pass, so the loop-top refresh fires only when
        # _iter_sse is RE-ENTERED after a stream close or error — one cheap GET
        # per reconnect, throttle-free, so a tree that grew while the stream was
        # down is picked up without waiting for a session.created.
        _tree_first_pass = True
        while time.monotonic() < deadline:
            if tree_state is not None and not _tree_first_pass:
                _refresh_tree_members(watched, tree_state, client)
            _tree_first_pass = False
            try:
                if _stale_eval is not None:
                    # Eval point 2 (10-05): top of every iteration, fresh read.
                    _stale_eval()
                for ev in _iter_sse(client, types, deadline, on_tick=_tick):
                    # Displacement check (WAKE-07/08), point 2 of 3: at the
                    # TOP of every event iteration, BEFORE the session filter
                    # and type dispatch — a cancel or a newer arm is observed
                    # before any later event is dispatched, so a done frame
                    # arriving after displacement never produces a done wake.
                    if _displaced(watch_id, generation):
                        return 2, _arc_result(_mk_result("cancelled", None,
                                                         "watch cancelled or replaced (no action)"), arc)
                    errors = 0
                    etype = str(ev.get("type") or "")
                    if tree_state is not None and etype in TREE_REFRESH_EVENTS:
                        # A session.created can introduce a NEW descendant that
                        # the arm-time closure did not contain yet: re-resolve
                        # BEFORE the membership filter so its later events are
                        # not dropped as foreign. Replacement, never append
                        # (T-10-14); a failed scan keeps the previous members
                        # and marks coverage degraded (T-10-15/D-12).
                        _refresh_tree_members(watched, tree_state, client)
                        # A creation event is never terminal: it only widens
                        # the membership set, so it is consumed here and the
                        # loop moves on. No cursor advance — nothing was
                        # delivered, so a re-arm still sees it.
                        continue
                    # WAKE-09 (10-07): the post-filter dispatch block lives in
                    # _dispatch — the SAME rules the replay batch runs through
                    # (membership filter, cursor skip guard, GATE-01 engine,
                    # DONE/BLOCKED/RESOLUTION branches, cursor advance). The
                    # stream keeps its own displacement check, tree-refresh
                    # handling and error budget around this call.
                    res = _dispatch(ev)
                    if res is not None:
                        return res
                    if time.monotonic() >= deadline:
                        break
                # SSE stream ended/closed without a terminal event.
                # Displacement check (WAKE-07/08), point 3 of 3: at the START
                # of each API-fallback cycle, before any API interaction — a
                # cancel or newer generation is observed before the cycle runs.
                if _displaced(watch_id, generation):
                    return 2, _arc_result(_mk_result("cancelled", None,
                                                     "watch cancelled or replaced (no action)"), arc)
                # Re-check the deadline BEFORE the API fallback so an expired
                # budget never churns another cycle (T-9-06).
                if time.monotonic() >= deadline:
                    break
                if _stale_eval is not None:
                    # Eval point 3a (10-05): stale check before the SSE-close
                    # fallback session GET (inside the try -> _StaleTick caught).
                    _stale_eval()
                sess = _session_payload(client, session_id)
                matched, form_confirmed = _check_api(client, session_id, until, session=sess)
                if matched == "done":
                    # WAKE-12 (13-02): SSE-close done site (3 of 4) — classify
                    # with the already-fetched row before the plain done.
                    # _supervising_children is total: any failure yields no
                    # children and the unchanged done wake below.
                    _children, _resolved, _coverage = _supervising_children(
                        client, session_id, sess, tree_state)
                    if _children:
                        _res = _mk_result("parent_supervising", "done",
                                          _PARENT_SUPERVISING_DETAIL,
                                          outcome=_match_outcome(sess, matched),
                                          form_confirmed=form_confirmed)
                        _res["tree_children"] = _children
                        _res["tree_resolved"] = _resolved
                        _res["tree_coverage"] = _coverage
                        # WAKE-12 (13-03): SSE-close enrichment attachment —
                        # total, omission-only (D-06); same exit code either way.
                        return 2, _arc_result(
                            _attach_parent_last_message(client, session_id, _res), arc)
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
            except _StaleTick as tick:
                # WAKE-11 (10-05): a stale tick from the in-stream on_tick, the
                # loop-top eval, or the SSE-close fallback eval. One semantic via
                # _stale_exit (displaced -> cancelled non-event, else additive
                # stale on exit 2 — D-08: never a new exit code).
                return _stale_exit(tick, arc, stale_after_ms)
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
                    # WAKE-09: the catch-up arm already ran — carry its
                    # stated path onto the error exit (additive tail, D-12).
                    return 3, _arc_result(_mk_result("error", None,
                                                     "OpenCode event stream unreachable"), arc)
                if _stale_eval is not None:
                    # Eval point 3b (10-05): stale check before the SSE-error
                    # fallback session GET. Raised INSIDE `except Exception`, so
                    # it escapes that handler and is caught here locally.
                    try:
                        _stale_eval()
                    except _StaleTick as tick:
                        return _stale_exit(tick, arc, stale_after_ms)
                try:
                    sess = _session_payload(client, session_id)
                    matched, form_confirmed = _check_api(client, session_id, until, session=sess)
                    if matched == "done":
                        # WAKE-12 (13-02): SSE-error done site (4 of 4) —
                        # classify inside the existing inner try; a
                        # classification failure falls through to the plain
                        # done/error path below (swallowed by `except`).
                        _children, _resolved, _coverage = _supervising_children(
                            client, session_id, sess, tree_state)
                        if _children:
                            _res = _mk_result("parent_supervising", "done",
                                              _PARENT_SUPERVISING_DETAIL,
                                              outcome=_match_outcome(sess, matched),
                                              form_confirmed=form_confirmed)
                            _res["tree_children"] = _children
                            _res["tree_resolved"] = _resolved
                            _res["tree_coverage"] = _coverage
                            # WAKE-12 (13-03): SSE-error enrichment attachment —
                            # inside the existing inner try; the helper's totality
                            # swallows any enrichment exception, so a done wake is
                            # never converted into an error exit (D-06).
                            return 2, _arc_result(
                                _attach_parent_last_message(client, session_id, _res), arc)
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


def _catchup_tail(result):
    """The clamped ``(catchup, catchup_reason)`` pair for the payload tail.

    Both keys ride on EVERY wake (WAKE-09 / D-12: never silent about which
    catch-up path ran). A value outside the plugin-authored enums renders the
    conservative state-check/replay-error pair; a result carrying neither key
    (a pre-arm error exit) renders the cold-start default none/no-cursor.
    Server text can never reach them (T-10-40): only _CATCHUP_MODES /
    _CATCHUP_REASONS members do.
    """
    mode = result.get("catchup")
    reason = result.get("catchup_reason")
    if mode is None and reason is None:
        return "none", "no-cursor"
    if mode not in _CATCHUP_MODES:
        mode = "state-check"
    if reason not in _CATCHUP_REASONS:
        reason = "replay-error"
    return mode, reason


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
    Tree-mode results (10-03 additive coverage) append `tree` LAST of all, so
    neither the contractual ten nor the arc enrichment can be truncated away.
    """
    status = result.get("status") or "error"
    next_action = _NEXT_ACTION_BY_STATUS.get(status, "")
    if status == "blocked" and result.get("form_confirmed") is False:
        # Unconfirmed blocked (form check failed): verify-first guidance
        # (D-07/T-9-04), distinct from the confirmed-form next_action.
        next_action = _NEXT_ACTION_UNCONFIRMED_BLOCKED
    _tree = result.get("tree")
    if status == "blocked" and isinstance(_tree, dict):
        _sweep = _tree.get("sweep")
        if isinstance(_sweep, dict) and isinstance(_sweep.get("hit"), dict):
            # Sweep-found blocked (10-04 / WAKE-10): the gate is on a member,
            # not necessarily on the contractual session_id — guide to the
            # additive field instead of the root-only answer_form hint.
            # Plugin-authored constant (T-9-02); no id is interpolated. The
            # top-level `gate` field belongs to 10-06 and is NOT added here.
            next_action = _NEXT_ACTION_SWEEP_BLOCKED
    if (result.get("loop_through_blocked") and result.get("blocked_reached")
            and status == "timeout"):
        # Mid-arc expiry (D-06): the global budget ran out inside the blocked
        # phase — inspect-before-deciding guidance, never auto re-arm.
        next_action = _NEXT_ACTION_MIDARC_TIMEOUT
    if status == "cancelled":
        # Displaced/cancelled (WAKE-07/08, D-08 additive on exit 2): the wake
        # is a labeled non-event — plugin-authored constant (T-9-02), never
        # server text; re-arm only if a wait is still needed.
        next_action = _NEXT_ACTION_BY_STATUS["cancelled"]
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
    if result.get("stale"):
        # Additive liveness object (WAKE-11 / D-08): AFTER the contractual ten
        # and the arc enrichment, BEFORE tree — never inside the ten keys, so a
        # concise-mode truncation can never eat it or a contractual key.
        payload["stale"] = result["stale"]
    if result.get("tree") is not None:
        # Additive tree coverage (10-03 / WAKE-10): after the contractual ten and
        # the arc enrichment; the GATE-01 tail below still follows it. Absent
        # entirely when tree mode is off.
        payload["tree"] = result["tree"]
    if result.get("parent_last_message") is not None:
        # WAKE-12 (13-03) additive enrichment tail: the parent's newest handoff
        # text (<=600 code points, CR/LF-free) and its entry id. Present ONLY on
        # parent-supervising wakes (the only producer of these result keys), so
        # the contractual ten keys and `tree` never move and a prefix truncation
        # can never eat a contractual key. Emitted only when not None — an
        # enrichment failure omits BOTH keys, never a null/empty field (D-06).
        payload["parent_last_message"] = result["parent_last_message"]
    if result.get("parent_last_message_id") is not None:
        payload["parent_last_message_id"] = result["parent_last_message_id"]
    # --- GATE-01 (10-06) additive tail: gate / auto_answered / permission_id ---
    # Appended AFTER the contractual ten, the loop enrichment, stale and tree, so
    # a concise-mode truncation can never eat a contractual key. A wake with no
    # gate involvement carries none of the three (strictly additive). `gate` is
    # "permission" when _run_watch attached it, else derived as "form" for a form
    # blocked wake or a 10-04 sweep hit naming a form (AF-7: the interactive gate
    # outranks a permission and is never auto-answered).
    gate = result.get("gate")
    if gate is None and status == "blocked":
        if result.get("fired_event") == "form.created":
            gate = "form"
        else:
            _tr = result.get("tree")
            if isinstance(_tr, dict):
                _sw = _tr.get("sweep")
                if (isinstance(_sw, dict) and isinstance(_sw.get("hit"), dict)
                        and _sw["hit"].get("gate") == "form"):
                    gate = "form"
    if gate is not None:
        payload["gate"] = gate
        # D-11: a blocked permission wake steers to the answer-permission CLI path;
        # a form wake keeps the existing blocked/sweep guidance (answer_form). The
        # override applies only to blocked wakes — a done wake after an answered
        # permission keeps its done guidance.
        if gate == "permission" and status == "blocked":
            payload["next_action"] = _NEXT_ACTION_PERMISSION_ESCALATION
        aa = result.get("auto_answered")
        if aa is not None:
            # contract (T-10-30): "once" or False, never True
            payload["auto_answered"] = aa if aa in ("once", False) else False
        pid = result.get("permission_id")
        if pid is not None:
            payload["permission_id"] = pid
    # --- WAKE-09 (10-07) additive tail: catchup / catchup_reason ---
    # Appended AFTER every existing key (contractual ten, loop enrichment,
    # stale, tree, gate tail) and present on EVERY wake (D-12: the wake always
    # states which catch-up path ran — never a silent skip). Values are
    # clamped to the plugin-authored enum sets by _catchup_tail, so a future
    # caller can never inject free text into them (T-10-40).
    payload["catchup"], payload["catchup_reason"] = _catchup_tail(result)
    # --- Issue #17 additive tail: poll ---
    # Appended LAST (after catchup/catchup_reason), only when the wake came
    # from the poll transport. Values are plugin-authored or bounded scalars
    # (the fingerprint carries clamped scalars only; gate_id is validated and
    # bounded by _poll_gate_id) — server free text never rides here.
    poll_tail = result.get("poll")
    if poll_tail is not None:
        payload["poll"] = poll_tail
    return payload


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--session-id", required=True)
    parser.add_argument("--until", default="done,blocked",
                        help="comma-separated statuses (done,blocked,stale,...); "
                             "'stale' wakes when the session's time.updated age "
                             "exceeds --stale-after-ms (opencode mode only)")
    parser.add_argument("--timeout-ms", type=int, default=1800000)
    parser.add_argument("--loop-through-blocked", action="store_true",
                        help="opt-in bounded loop (WAKE-05/D-02): blocked is a "
                             "waypoint, not terminal; --timeout-ms is the whole "
                             "blocked->done arc budget; exactly one wake at done")
    parser.add_argument("--watch-id", default=None,
                        help="registry key for the watch; default watch-<session_id>; "
                             "charset ^[A-Za-z0-9_-]+$ (T-10-01)")
    parser.add_argument("--tree", action="store_true",
                        help="opt-in tree watch (WAKE-10): cover the root's "
                             "parentID descendant closure resolved from one GET "
                             "/session scan; a child event wakes the root watch "
                             "once and the payload carries an additive `tree` "
                             "coverage object")
    parser.add_argument("--stale-after-ms", type=int, default=1800000,
                        help="liveness threshold in ms (1000..86400000, default "
                             "1800000 = 30 min) used only when --until contains "
                             "'stale'; age is now - time.updated (wall-clock epoch "
                             "ms) and a strictly greater age wakes with status "
                             "'stale' on exit 2 (opencode mode only)")
    parser.add_argument("--poll", action="store_true",
                        help="issue #17: silent status-poll mode — GET-only, "
                             "token-free watchdog (no LLM call, zero POSTs); "
                             "wake on terminal outcome, a gate confirmed on two "
                             "consecutive polls, or stagnation past "
                             "--poll-stagnation-ms")
    parser.add_argument("--poll-base-s", type=float, default=POLL_BASE_INTERVAL_S,
                        help="poll interval base in seconds (0.05..3600, default "
                             "15.0); per-watch parameter")
    parser.add_argument("--poll-jitter-s", type=float, default=POLL_JITTER_S,
                        help="poll interval jitter in seconds (0..3600, default "
                             "15.0); every interval lands in [base, base+jitter], "
                             "drawn per tick")
    parser.add_argument("--poll-stagnation-ms", type=int, default=POLL_STAGNATION_MS,
                        help="stagnation threshold in ms (1000..86400000, default "
                             "1800000 = 30 min): a frozen time.updated while busy "
                             "with no active child past this age wakes 'stale'")
    args = parser.parse_args(argv)
    until = [u.strip() for u in str(args.until).split(",") if u.strip()]
    code, result = run(args.session_id, until, args.timeout_ms,
                       loop_through_blocked=args.loop_through_blocked,
                       watch_id=args.watch_id, tree=args.tree,
                       stale_after_ms=args.stale_after_ms,
                       poll=args.poll, poll_base_s=args.poll_base_s,
                       poll_jitter_s=args.poll_jitter_s,
                       poll_stagnation_ms=args.poll_stagnation_ms)
    # The generation-guarded exit record now lives inside run()/_record_exit
    # (moved out of main() by 10-02 so the guard lives in one place): a
    # displaced waiter never clobbers a newer arm's entry, an unresolvable id
    # still creates no file, and every state-dir error is swallowed there —
    # persistence never alters this exit code or the line below.
    # Exactly one stdout line: the wake payload the gateway delivers.
    # WAKE-09 (10-07): compact separators keep EVERY wake inside the
    # 09-04/WAKE-06 1000-char concise-mode budget with headroom — the
    # additive tails (gate, catchup) stack up, and the tree-sweep
    # escalation path was already at 966 chars before the catchup tail.
    # Key order, values and single-line JSON semantics are unchanged:
    # parsers ignore insignificant whitespace.
    # WAKE-12 (13-02): the parent-supervising wake can still exceed the
    # budget with realistic ~30-char children (measured 1038 at the
    # TREE_CHILDREN_MAX hard cap) — the budget-aware tail trim drops
    # children from the tail (resolver order, >= 1 kept: AC1) until the
    # line fits. Plugin-authored only; no server text is trimmed or
    # fabricated (T-13-04). Every other wake is untouched (<= budget).
    payload = _build_payload(result, args.session_id, until)
    line = json.dumps(payload, separators=(",", ":"))
    tree = payload.get("tree")
    if len(line) > CONCISE_BUDGET_CHARS and isinstance(tree, dict):
        children = tree.get("children")
        if isinstance(children, list):
            while len(children) > 1 and len(line) > CONCISE_BUDGET_CHARS:
                children.pop()
                line = json.dumps(payload, separators=(",", ":"))
    print(line)
    return code


if __name__ == "__main__":
    sys.exit(main())
