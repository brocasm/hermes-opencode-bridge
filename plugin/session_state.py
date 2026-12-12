"""Single terminal-session predicate for hermes-opencode-bridge (WAKE-13).

Phase 13 (13-SPEC.md W13-1; decisions D-01/D-02 in 13-CONTEXT.md): ONE pure
stdlib module decides terminality for BOTH classifiers — ``watcher.
_session_done`` and ``tools._api_session_status`` delegate here and nowhere
else, so the two can never diverge (threat T-13-01).

Purity contract: no client, no I/O, no clock read, no process-exit path —
``is_terminal`` returns a bool and nothing else happens.

Locked semantics (cite, never re-decide):

- W13-1 strict rule: terminal iff ``time.idle`` is STRICTLY greater than
  ``time.busy``. Equal timestamps are never terminal; an ``idle`` that
  predates the latest ``busy`` (re-prompted working session, issue #5
  comment 4517) is never terminal; a session that never ran (either
  timestamp absent) is never terminal; non-numeric values are never
  terminal — no coercion, session rows carry numeric epoch-ms values.
  Booleans are rejected as well: ``bool`` is an ``int`` subclass, so a
  payload carrying ``true``/``false`` timestamps is a type-confusion
  false positive, never terminal (WR-01).
- OQ2 permissive reading (13-PLAN-OUTLINE): ``outcome`` is informational —
  a terminal outcome corroborates but never gates terminality; absence or
  a non-terminal value with ``idle > busy`` is still terminal. Do not
  over-tighten.
"""

TERMINAL_OUTCOMES = ("succeeded", "failed", "interrupted")


def is_terminal(session) -> bool:
    """True iff the session row is strictly past its last busy phase.

    ``session`` is a GET /session row (dict) carrying ``time`` and
    optionally ``outcome``. Anything else — None, a non-dict, a missing or
    non-dict ``time``, an absent or non-numeric ``idle``/``busy`` — is
    never terminal. Pure: no I/O, no clock, no process exit.
    """
    if not isinstance(session, dict):
        return False
    t = session.get("time")
    if not isinstance(t, dict):
        return False
    idle = t.get("idle")
    busy = t.get("busy")
    if not isinstance(idle, (int, float)) or isinstance(idle, bool):
        return False
    if not isinstance(busy, (int, float)) or isinstance(busy, bool):
        return False
    return idle > busy
