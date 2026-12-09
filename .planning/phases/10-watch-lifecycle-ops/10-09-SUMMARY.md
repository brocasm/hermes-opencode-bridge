---
phase: 10-watch-lifecycle-ops
plan: 09
subsystem: watcher
tags: [gap-closure, permission-gate, corroboration, stale-suppression, fail-closed, wake-07]

# Dependency graph
requires:
  - phase: 10-watch-lifecycle-ops
    provides: 10-01 watch cursor/registry (WAKE-07 dedup authority), 10-04 arm-time read-only tree sweep, 10-06 permission gate engine + E-21 check-before-answer (GATE-01), 10-07 replay catch-up
provides:
  - Wake-time pending-list corroboration before ANY permission escalation wake (in-stream `_dispatch` + arm-time tree sweep), fail-closed on unreadable routes
  - `_corroborate_permission_pending` / `_pending_list_carries_request` helpers in plugin/watcher.py (GET-only, never raises, never POSTs)
  - WR-04: per-arc auto-answer cap counts actual answers only (`perm_state["answer_count"]`)
  - Corroboration contract documented in plugin/README.md and plugin/COVERAGE.md (route ledger rows 27/28)
affects: [10-10 tree-mode re-delivery suppression (E-27, wave 2 — builds on this corroboration), phase-10 re-verification SC1/WAKE-07]

# Actuals (#2632) — same estimateTokens scale as the plan's estimate (chars/4 over the realized diff).
actuals:
  tokens: 11263
  tasks: 3
  commits: 5
  plan_head_before: aae4f6778334de4b9b9ced377ecb64cf5e3a4fab
  plan_head_after: c298437c8cd555803101ca845b5baf8aa9dc5cb0

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Per-route read helper + deterministic combine (`_pending_list_carries_request` → present/empty/unconfirmed, combined by `_corroborate_permission_pending`) — reusable for any multi-route confirmation"
    - "Fail-closed corroboration: 'empty' ONLY when every route is confirmed-readable and absent; any unreadable/non-list route escalates"
    - "Answer-count cap separated from the answered-dedupe set: `answer_count` increments only on an actual 'answered' outcome"

key-files:
  created: []
  modified:
    - plugin/watcher.py
    - tests/test_permission_gate.py
    - tests/test_watcher.py
    - plugin/README.md
    - plugin/COVERAGE.md

key-decisions:
  - "Corroboration reads BOTH pending-list routes (GET /session/<sid>/permission + GET /permission/request); 'empty' only when both are confirmed-readable and neither carries the id; any unreadable/non-list route escalates (fail-closed, T-10-48/T-10-49)"
  - "On 'empty' suppression: clear perm_state['permission_id'] so a later terminal wake carries no gate tail; advance the persisted cursor so the stale frame cannot re-fire; keep listening"
  - "WR-04: answer_count increments ONLY on an actual 'answered' outcome; the answered set stays the pure per-id dedupe (T-10-31); resolved/skipped gates never consume the cap"
  - "Arm-time suppression re-sweeps exactly ONCE (wholesale dict replace, key set never mutated), stores the fresh dict in tree_state['sweep'], and falls through to the root _check_api when nothing remains; form hits are never corroborated (AF-7)"
  - "Corroboration is GET-only (zero POSTs) and never raises; ids are validated before any request (invalid id → unconfirmed, no request issued)"

patterns-established:
  - "Multi-route fail-closed confirmation: per-route readers return present|empty|unconfirmed; the combiner prefers 'present' over 'unconfirmed' over 'empty' — a single unreadable route never suppresses"
  - "Drain-seam test pattern: per-sid read counting keeps the arm-time handoff's first two list fetches and drains later reads, proving sweep-hit-then-resolved-between-sweep-and-wake suppression"

requirements-completed: []  # WAKE-07 code closure is delivered by this plan, but its REQUIREMENTS.md row re-completes ONLY after green re-verification — the plan prohibition forbids any row flip from this plan ("they re-complete only after green re-verification; REQUIREMENTS.md is untouched by this plan's tasks")

# Coverage metadata (#1602)
coverage:
  - id: D1
    description: "Wake-time corroboration suppresses a stale permission.asked escalation wake when both pending-list routes are confirmed empty: no wake, cursor advances, the watcher keeps listening"
    requirement: "WAKE-07"
    verification:
      - kind: unit
        ref: "tests/test_permission_gate.py#test_tracer_stale_permission_only_no_wake_cursor_advances"
        status: pass
      - kind: unit
        ref: "tests/test_permission_gate.py#test_corroboration_both_empty_suppresses"
        status: pass
      - kind: unit
        ref: "tests/test_permission_gate.py#test_tracer_stale_permission_then_done_keeps_listening"
        status: pass
    human_judgment: false
  - id: D2
    description: "Corroboration fails closed: any unreadable pending-list route (exception / non-2xx / non-list body) escalates; a single unreadable route never suppresses on its own"
    requirement: "WAKE-07"
    verification:
      - kind: unit
        ref: "tests/test_permission_gate.py#test_corroborate_helper_routes"
        status: pass
      - kind: unit
        ref: "tests/test_permission_gate.py#test_corroboration_unreadable_list_escalates"
        status: pass
      - kind: unit
        ref: "tests/test_permission_gate.py#test_corroboration_unreadable_global_escalates"
        status: pass
    human_judgment: false
  - id: D3
    description: "A request present on EITHER pending-list route escalates exactly as today: one blocked wake, gate 'permission', zero reply POSTs"
    requirement: "WAKE-07"
    verification:
      - kind: unit
        ref: "tests/test_permission_gate.py#test_corroboration_present_on_list_still_escalates"
        status: pass
      - kind: unit
        ref: "tests/test_permission_gate.py#test_corroboration_global_route_present_escalates"
        status: pass
    human_judgment: false
  - id: D4
    description: "WR-04: the per-arc auto-answer cap counts actual answers only — resolved gates never consume the cap; five resolved + five safe gates all answer (5 posts), done wake carries auto_answered 'once'"
    requirement: "WAKE-07"
    verification:
      - kind: unit
        ref: "tests/test_permission_gate.py#test_answer_cap_counts_only_actual_answers"
        status: pass
      - kind: unit
        ref: "tests/test_permission_gate.py#test_ordering_multiple_pending_answer_cap_escalates_sixth"
        status: pass
    human_judgment: false
  - id: D5
    description: "Arm-time corroboration: a destructive gate that resolves between the sweep and the wake produces no wake and no POST — the watch falls through to the root check and times out (exit 2)"
    requirement: "WAKE-07"
    verification:
      - kind: unit
        ref: "tests/test_permission_gate.py#test_arm_time_corroboration_suppresses_resolved_between_sweep_and_wake"
        status: pass
      - kind: unit
        ref: "tests/test_permission_gate.py#test_flap_empty_then_present_never_suppresses"
        status: pass
    human_judgment: false
  - id: D6
    description: "Corroboration contract documented once in each of README and the route ledger (both routes, both-confirmed-empty suppression, fail-closed on unreadable, GET-only); tool count stays 12; exit codes stay 0/2/3; ten contractual payload keys unchanged"
    verification:
      - kind: other
        ref: "grep -ci corroborat plugin/README.md plugin/COVERAGE.md (1/2 >= 1) + comment-filtered ctx.register_tool( count == 12"
        status: pass
    human_judgment: false

# Metrics
duration: 30min
completed: 2026-12-09
status: complete
---

# Phase 10 Plan 09: Watch Lifecycle Ops — Gap Closure Wave 1 Summary

**Wake-time pending-list corroboration before every permission escalation wake (both routes, fail-closed on unreadable) plus WR-04's answer-count cap — closing verification Gap 1 / SC1 (WAKE-07, CR-02/E-29) structurally.**

## Performance

- **Duration:** 30 min
- **Started:** 2026-12-09T18:22:21Z
- **Completed:** 2026-12-09T18:52:15Z
- **Tasks:** 3
- **Files modified:** 5

## Accomplishments

- `_corroborate_permission_pending(client, session_id, request_id)` → `"empty" | "present" | "unconfirmed"`: re-reads BOTH pending-list routes (`GET /session/<sid>/permission` + `GET /permission/request`) via the per-route reader `_pending_list_carries_request`; GET-only, never raises, validates ids before any request, retries bounded by `_FORM_CHECK_ATTEMPTS`
- Wired into BOTH escalation paths: the in-stream `_dispatch` permission.asked escalate branch (empty → clear permission_id, advance cursor, keep listening) and the arm-time tree-sweep escalate branch (empty → suppress, re-sweep exactly once, fall through to the root `_check_api`)
- WR-04 folded: `perm_state["answer_count"]` replaces `len(answered)` as the cap basis; incremented ONLY on an actual `"answered"` outcome — resolved/skipped gates no longer consume the per-arc budget
- 11 new tests in `tests/test_permission_gate.py` (2 tracer + 6 corroboration/route + flap + answer-cap + arm-time suppression + helper six-combination contract); full suite grew 242 → 253 passed / 16 skipped, zero regressions
- Corroboration contract documented in `plugin/README.md` (permission paragraph) and `plugin/COVERAGE.md` (route ledger rows 27/28 — the two live-verified INTEGRATE rows)

## Task Commits

Each task was committed atomically (TDD tasks: test → feat):

1. **Task 1: Tracer — wake-time corroboration suppresses a stale escalation** (tdd, tracer)
   - RED `7a79962` (test): fake `permission_list_exc` seam (both list routes raise, single-request route never) + 4 tracer/preservation tests + seeded the 4 pre-existing escalation tests
   - GREEN `a9b6705` (feat): helper (per-session route) + `_dispatch` escalate-branch wiring + Rule-1 seed fix in `tests/test_watcher.py`
2. **Task 2: Both routes + arm-time corroboration + WR-04 answer-cap** (tdd)
   - RED `f0588ed` (test): `permission_global_exc` / `permission_session_exc` / drain / per-id status seams + 7 tests (5 genuine fail signals, 7 preservation passes)
   - GREEN `2a08238` (feat): both-route helper + arm-time corroboration + `answer_count` cap
3. **Task 3: Document the corroboration contract** (auto)
   - `c298437` (docs): README permission paragraph + COVERAGE rows 27/28

**Plan metadata:** `docs(10-09)` commit follows this SUMMARY (STATE.md position/decisions + windows-ledger entry included).

_Note: TDD RED/GREEN evidence in `.gsd/tdd-evidence/10-09/` (red-task1.json/xml, green-task1.json/xml, red-task2.json/xml, green-task2.json/xml); both RED records validated `RED_EVIDENCE_OK` / "GREEN authorized" by `gsd_run check tdd-red-evidence`._

## Files Created/Modified

- `plugin/watcher.py` — `_pending_list_carries_request` (per-route reader), `_corroborate_permission_pending` (both-route combiner), `_dispatch` escalation corroboration, arm-time corroboration + one re-sweep, `perm_state["answer_count"]` cap (WR-04)
- `tests/test_permission_gate.py` — fake-client seams (`permission_global_exc`, `permission_session_exc`, `permission_list_drain_after_first`, `permission_single_status_by_id`) + 11 new tests
- `tests/test_watcher.py` — Rule-1 seed: `test_replay_permission_asked_uses_permission_engine` case (c) gets `permissions_by_session` so corroboration confirms present
- `plugin/README.md` — permission paragraph states the corroboration contract (both routes, both-empty suppression, fail-closed, GET-only)
- `plugin/COVERAGE.md` — rows 27 (per-session pending list) and 28 (global request list) name the corroboration use; INTEGRATE/OPT-OUT decisions untouched; no row added

## Decisions Made

- **"empty" requires BOTH routes confirmed-readable** — a single readable-empty route never suppresses (the plan's six-combination contract: present > unconfirmed > empty). The symmetric `permission_session_exc` seam was added beyond the plan's named seams so combination (4) (per-session unreadable + global readable) is provable — see Deviations.
- **Suppression clears `permission_id`** so a later done/terminal wake carries no gate tail for a gate that no longer exists; the cursor advances so the stale frame cannot re-fire (dedup authority stays the cursor, 10-01/10-07).
- **Drain seam keeps the first TWO per-sid list reads** (sweep hit + `_first_pending_permission_request`) and drains the wake-time corroboration read — otherwise the arm-time handoff itself could not locate the request and the suppression path would be untestable.
- **Arm-time re-sweep is wholesale dict replacement** (`tree_state["sweep"]` key set never mutated — 10-06 contract preserved); a form hit is never corroborated (AF-7).
- **`requirements-completed: []`** — WAKE-07's code closure ships here, but the REQUIREMENTS.md row flips only after green re-verification (plan prohibition; #2388 revert stands).

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Seeded the replay permission test in `tests/test_watcher.py`**
- **Found during:** Task 1 (GREEN)
- **Issue:** `test_replay_permission_asked_uses_permission_engine` case (c) expected a blocked wake for a replayed `permission.asked`, but Task 1's new corroboration read the unseeded per-session pending list, which read as confirmed-empty → the wake was correctly suppressed → the test failed
- **Fix:** seeded case (c) with `permissions_by_session={"ses_a": [per_frame(55)["data"]]}` so corroboration confirms present and the escalation is preserved
- **Files modified:** `tests/test_watcher.py`
- **Verification:** full suite green (246 passed / 16 skipped at Task 1 close)
- **Committed in:** `a9b6705` (Task 1 GREEN commit)

**2. [Rule 2 - Missing Critical] Added the `permission_session_exc` fake seam**
- **Found during:** Task 2 (RED)
- **Issue:** the plan's helper contract requires proving "per-session unreadable + global readable-empty → unconfirmed" (T-10-48 fail-closed with one readable route), but the plan's named seams (`permission_list_exc` raises BOTH routes) could not express that combination
- **Fix:** added the symmetric per-session-only raise seam to `_PGFakeClient`; the six-combination helper test proves the full contract
- **Files modified:** `tests/test_permission_gate.py`
- **Verification:** `test_corroborate_helper_routes` passes all seven assertions including combination (4)
- **Committed in:** `f0588ed` (Task 2 RED commit)

---

**Total deviations:** 2 auto-fixed (1 Rule 1 bug, 1 Rule 2 missing critical test seam)
**Impact on plan:** Both necessary for correctness/proof of the planned contract. No scope creep: no new payload key, no new tool, no REQUIREMENTS.md flip, no registry writes in tests (all corroboration tests use the `watches_dir` fixture).

## Issues Encountered

- The arm-time drain seam initially drained after the FIRST read, which would have starved `_first_pending_permission_request` itself; resolved by keeping the first two reads (threshold `> 2`) so the handoff finds the request and the wake-time corroboration sees it gone — exactly the E-29 window.
- No regressions in `tests/test_watcher.py`: its fake does not implement `/permission/request`; the helper's exception path degrades to `"unconfirmed"` → escalation preserved (fail-closed by construction).

## Known Stubs

None — no placeholder, hardcoded-empty, or unwired-data patterns in any file touched by this plan.

## User Setup Required

None — no external service configuration required. (The standing phase-10 human-verification items — manual `hermes gateway restart` + `status` reload, A1 safe-class pinning, A2 live recovery observation, live opt-in suites — are unchanged and remain pending before the phase gate.)

## Next Phase Readiness

- **10-10 (wave 2, depends 10-09)** is unblocked: its tree-mode re-delivery suppression (E-27) builds directly on this corroboration; the drain-seam pattern and the `watches_dir`-based test harness are ready to reuse. The E-27 gate criterion ("arming a tree watch on a root whose child has a recent permission must produce NO wake") stays OPEN until 10-10 lands.
- **Re-verification** (`verification.status`) runs after all three gap-closure waves (10-09/10-10/10-11); requirement rows flip only then.
- Execution baseline moved 242 → **253 passed / 16 skipped** (16 are live opt-ins).

---
*Phase: 10-watch-lifecycle-ops*
*Completed: 2026-12-09*

## Self-Check: PASSED

- All 6 listed files exist (5 modified + this SUMMARY)
- All 5 task commits (`7a79962`, `a9b6705`, `f0588ed`, `2a08238`, `c298437`) are ancestors of HEAD
- Stub scan over the plan-touched files: no TODO/FIXME/placeholder patterns
- Ledger measurement: `git rev-list --count aae4f67..HEAD` = 5 at SUMMARY time (matches `actuals.commits`)