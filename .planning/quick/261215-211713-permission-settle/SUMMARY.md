---
phase: quick
plan: 261215-211713
subsystem: watcher
tags: [permission-gate, settle-window, issue-8, tdd, wake-contract]

# Dependency graph
requires:
  - phase: prior
    provides: WAKE-07 corroboration, GATE-01 permission gate engine, arm-time tree sweep (issue #8 builds on these)
provides:
  - PERMISSION_SETTLE_S (5.0 s default) + HERMES_PERMISSION_SETTLE_S env override
  - _permission_settle_s() env reader (call-time, fail-safe to constant)
  - _settle_and_recheck_permission() shared settle seam (GET-only, never raises)
  - settle wiring on all three permission escalation wakes
affects: [watcher permission escalation, wake payload contract, arm-time tree sweep]

# Depth over effort
tech-stack:
  added: []
  patterns: [bounded settle window, read-count test seams, fail-closed corroboration]

key-files:
  created: []
  modified:
    - plugin/watcher.py
    - plugin/README.md
    - tests/conftest.py
    - tests/test_permission_gate.py

decisions:
  - Settle runs exactly once per escalation wake regardless of pre_arm_present (hard requirement 3) — WR-04's old single-read count was superseded
  - Displacement check runs AFTER the deadline check inside the settle helper (deadline-first ordering per PLAN)
  - Deadline test uses settle 30.0 clamped to the 300 ms budget; displacement test uses settle 0.3 < 3 s budget so the displacement check (not the deadline) exits

metrics:
  duration: ~55 min
  completed: 2026-12-15
status: complete

actuals:
  tokens: 4800
  tasks: 3
  commits: 2
  plan_head_before: eed1cacba891d97c16c18286e5fd9557d65eb422
  plan_head_after: 795000a
---

# Phase quick Plan 261215-211713: Permission Settle Window Summary

**One-liner:** Bounded settle window (5.0 s default, `HERMES_PERMISSION_SETTLE_S` override) before any permission escalation wake — deadline- and displacement-clamped sleep, then GET-only re-corroboration of the frame's own request id on both pending lists plus a form-list check — eliminating false/transient blocked wakes (issue #8).

## What Was Built

**Task 1 (RED):** Six settle-window tests appended to `tests/test_permission_gate.py` under a dedicated header, plus an autouse fixture in `tests/conftest.py` pinning `watcher.PERMISSION_SETTLE_S = 0.0` (raising=False, `HERMES_PERMISSION_SETTLE_S` removed from env) so pre-GREEN collection works and existing tests stay fast. Two read-count seams on `_PGFakeClient`: `permission_list_read_cap` (per-session permission list serves items only on the first N reads) and `forms_after_reads` (form endpoint serves [] on the first N reads, then items) — no wall-clock races.

RED evidence: `python3 -m pytest tests/test_permission_gate.py -q` → **4 failed, 50 passed, 1 skipped** (the four failing tests were the settle-window tests asserting new behavior; `still_present`/`unconfirmed` passed at RED because they assert existing wake behavior — their GREEN signal is the settle guarantee itself).

**Task 2 (GREEN):** In `plugin/watcher.py`:
- `PERMISSION_SETTLE_S = 5.0` inserted beside `MAX_CONSECUTIVE_ERRORS` with an issue #8 comment block.
- `_permission_settle_s()`: reads `HERMES_PERMISSION_SETTLE_S` at call time; unset/parse-fail/non-finite/negative → constant.
- `_settle_and_recheck_permission(client, session_id, request_id, deadline, watch_id, generation)`: sleeps `min(max(0, settle), max(0, deadline - now))` when > 0; then deadline-first (`>= deadline` → `"timeout"`), then `_displaced` → `"cancelled"`, then `_corroborate_permission_pending` (own rid only) + `_pending_form_state`; returns `"empty"` / `"form"` / `"form_unconfirmed"` / `"present"` / `"unconfirmed"`. GET-only, never raises.
- Wired into exactly three sites: the `_dispatch` escalation path (after the fast-path corroboration, before the blocked wake — runs exactly once including when `pre_arm_present`), the arm-time tree-sweep initial escalation, and the arm-time re-sweep remaining-permission wake. Semantics: `timeout` → `2, _timeout_result(arc)`; `cancelled` → cancelled non-event exit 2; `empty` → clear `permission_id`, advance cursor + `write_cursor`, keep listening (arm-time: inline re-sweep-once flow); `form` → blocked form wake (`gate="form"`, `form_confirmed=True`, no `permission_id`); `present`/`unconfirmed`/`form_unconfirmed` → existing fail-closed blocked permission wake.

Preserved invariants: safe-class auto-answer untouched (no settle on `auto_answered`/`skip`), AF-7 (forms never auto-answered), zero POSTs on every settle path, CR-01/WR-01.04/WAKE-07 (own rid only, malformed frame escalates fail-closed, no sticky-id fallback), cursor semantics, `form.created` lag-free (untouched), D-04 key order, five-key `tree.sweep` shape. `plugin/README.md` documents the settle window in the Permission gates section.

GREEN evidence: `python3 -m pytest tests/test_permission_gate.py -q` → **54 passed, 1 skipped**.

**Task 3:** Full suite `python3 -m pytest tests/ -x -q` → **451 passed, 16 skipped in 33.70s**. Fix commit `795000a` (`fix(watcher): settle permission gates before wake (#8)`); STATE.md row added; planning artifacts committed separately.

## PERMISSION_SETTLE_S Value + Rationale

**5.0 s default** (PO decision): long enough to absorb the observed transient-gate flap window (server-side request clearing between the `permission.asked` frame and the wake) without meaningfully delaying legitimate escalations; short enough to stay inside any realistic `timeout_ms` budget (default 30 min) and clamped to the remaining budget so it can never push a watch past its deadline. Tunable per deployment via `HERMES_PERMISSION_SETTLE_S` (non-negative finite float; invalid/unset falls back to the constant).

## Deviations from Plan

**1. [Rule 1 - Bug] WR-04 pre-arm read counts superseded**
- **Found during:** Task 2 GREEN
- **Issue:** `test_wr04_pre_arm_present_corroborates_once_no_double_read` asserted exactly 1 read of `/permission/request`; the mandated issue #8 settle re-check (hard requirement 3: settle runs regardless of `pre_arm_present`) legitimately adds one more read.
- **Fix:** Updated the test to assert `== 2` global reads (pre-arm corroboration + settle re-check) and `== 3` per-session reads (sweep + pre-arm + settle; never the wake-time fast-path re-read), with a rewritten docstring explaining the supersession.

**2. [Rule 1 - Bug] Test 3 (form pending) needed a `forms_after_reads` seam**
- **Found during:** Task 2 GREEN
- **Issue:** In root-only mode the arm-time `_check_api` form read saw the seeded pending form first and emitted an arm-time blocked wake (no `gate` key) before the permission frame ever dispatched — `KeyError: 'gate'`.
- **Fix:** Added `forms_after_reads` seam to `_PGFakeClient` (form endpoint serves [] on the first N reads); test sets `forms_after_reads = 1` so only the settle re-check's read sees the form.

**3. [Rule 1 - Bug] Displacement test settle value**
- **Found during:** Task 2 GREEN
- **Issue:** With settle 30.0 and `--timeout-ms 3000`, the sleep clamps to the remaining budget and the deadline check fires before the displacement check → `"timeout"` instead of `"cancelled"`.
- **Fix:** Settled on 0.3 s with a 3 s budget so the deadline check passes and the displacement check (run right after, per PLAN ordering) exits `"cancelled"`.

**Total deviations:** 3 auto-fixed (all Rule 1, all test-side; zero plan-behavior deviations).

## Skills evidence

Reference files read (per bootstrap dedup guard — the prompt carried the `<agent_skills>` block, so self-load was skipped):
- `/tmp/opencode/agent-skills-executor.md`
- `/root/.config/opencode/gsd-core/references/mandatory-initial-read.md`
- `/root/.config/opencode/gsd-core/references/research-documentation-lookup.md`
- `/root/.config/opencode/gsd-core/references/agent-skills-bootstrap.md`
- `/root/.config/opencode/gsd-core/references/gsd-run-resolver.md`
- `/root/.config/opencode/gsd-core/references/executor-state-sections.md`
- `/root/.config/opencode/gsd-core/templates/summary.md`

Context7: not used — project-internal code only, no new library APIs.

## Known Stubs

None.

## Self-Check: PASSED

- `plugin/watcher.py` — FOUND (commit 795000a)
- `plugin/README.md` — FOUND (commit 795000a)
- `tests/conftest.py` — FOUND (commit 795000a)
- `tests/test_permission_gate.py` — FOUND (commit 795000a)
- Commits: 795000a is ancestor of HEAD — FOUND
- Full suite: 451 passed, 16 skipped — PASS