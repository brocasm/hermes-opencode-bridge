## Phase 10 rewrite — Watch Lifecycle Ops (revised 2026-12-07)

Revision reasons, each backed by a live observation during phase 9 execution:

- The 09-02 fix proved the SSE waiter works (first real wake, `permission.asked`), but a
  re-arm immediately re-fired a **stale** matched event, because the waiter has no cursor.
  Dedupe alone (WAKE-07) does not fix this: the cursor does.
- The "gateway relay / wake queue" idea was withdrawn by the PO: the gateway cannot host a
  long-lived event consumer (no survival across reloads, cannot re-arm itself via notify) and
  could only *observe* OpenCode, never wake a Hermes session. A wake is a prompt to the
  existing orchestrator, so no broker and no SQLite queue are needed. One watcher per concern,
  each with a persisted cursor, is the whole design.
- A wake on `permission.asked` is currently unactionable: the bridge answers forms only
  (`list_pending_forms` returned 0 on a permission wake). A wake the pilot cannot honour is a
  broken wake, so permission answering belongs in this phase.
- WAKE-09's route (`GET /api/experimental/session/:id/log?after=&follow=`) has **never been
  called successfully** — four probe variants returned `400 InvalidRequestError …
  ["sessionID"]`. Writing a success criterion on an unverified route is the same mistake as
  declaring a phase ready on file count. It must be resolved before the replay item is
  planned.

### Revised scope (three items)

**10-A — Cursor + dedupe + cancel (WAKE-07, WAKE-08, + new)**
- Persist a cursor per watch (`(session_id, event-type-set)` → last seen sequence/timestamp)
  under `~/.local/state/hermes-opencode-bridge/watches/`; a re-armed watch resumes **after**
  the cursor, so historical events never re-fire (fixes the observed false wake).
- Registry replaces instead of adding: re-arming a session takes over its existing watch
  (`--watch-id` keyed stdlib pidfile), never creates a second waiter.
- `cancel_watch` tool (11 → 12): stops a live waiter, marks it cancelled, and guarantees a
  killed run produces no spurious wake. Ships with the registry, never half-built.
- Acceptance: arm → fire → re-arm produces **no** duplicate wake from the same event; two
  arms leave exactly one live waiter; `cancel_watch` on a live watch yields no wake.

**10-B — Durable replay recovery (WAKE-09, route to verify first)**
- Resolve the real event-log route and parameter shape against the running service (probe
  `/api/session/event-log`, nested variants, `after`/`follow`); record the confirmed contract
  plus the `200 text/html` SPA trap in `COVERAGE.md`.
- Catch-up after arming: read the durable log from the persisted cursor so events that
  happened while nothing was armed are delivered once.
- Graceful degradation: if the endpoint disappears (experimental), fall back to an API
  status+form poll and say so in the payload — never silently miss events.
- Acceptance: an event produced while no watcher was armed is delivered on the next arm,
  exactly once; with the endpoint stubbed unavailable the fallback still reports state.

**10-C — Permission gates answerable (new)**
- `list_pending_permissions(session_id)` → `GET /api/session/{id}/permission` (confirmed live:
  `{"data":[…]}`).
- `answer_permission(session_id, permission_id, response)` with `response ∈ {once, always,
  reject}`; `always` requires explicit PO approval — the pilot may auto-answer `once` only for
  a known-safe class (read-only inspection, test runs).
- Waiter payload gains `gate: "form" | "permission"` so `next_action` stops pointing at
  `answer_form` for a permission.
- Acceptance: a permission wake leads to an answerable gate; answering `once` unblocks the
  run; `always` is refused without approval.

### Out of scope (explicitly)

- Gateway-side consumer / relay / wake queue (withdrawn — see above).
- MQTT (no client in Hermes; the concern is local state, not transport).
- Multi-session watch (D-5) stays deferred until concurrent supervision is actually observed.
