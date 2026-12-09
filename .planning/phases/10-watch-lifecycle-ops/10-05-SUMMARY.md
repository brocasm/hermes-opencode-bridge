---
phase: 10-watch-lifecycle-ops
plan: 05
subsystem: infra
tags: [watch, liveness, stale, fake-clock, phase-10]

# Dependency graph
requires:
  - phase: 10-02
    provides: "`_run_core`/`run` wrapper split, generation-guarded `_record_exit`, registry takeover + `_displaced` (cancel-during-stream), the 12-tool lock, and the labeled `cancelled` non-event a stale wake must defer to"
  - phase: 10-03
    provides: "the `_run_watch` main loop (`while` / `_iter_sse` / `_DeadlineReached` / broad `except Exception`), `_session_payload`, `_attach_tree`, and the additive `tree` payload that rides after the ten contractual keys"
  - phase: 10-04
    provides: "the arm block inside `_run_watch` where the stale closures slot in, `_refresh_tree_members`, and the arm-time sweep the stale eval runs after"
provides:
  - "WAKE-11 / ROADMAP SC7: a `--until stale` liveness wake computed from the session's `time.updated` age — a frozen session exits 2 with the additive `stale` status and a `stale` object `{age_ms, threshold_ms, last_updated, source}`"
  - "`stale_age_ms(session, now_ms=None)` (wall-clock epoch age, clamped negatives), `_stale_state(client, session_id, stale_after_ms, session=None)` → `(is_stale, age_ms, last_updated, source)` with `source` in `updated|created|none|error`, `_StaleTick`, `_stale_exit(tick, arc, stale_after_ms)`, `_stale_result`"
  - "`--stale-after-ms` CLI flag (default 1800000, clamp 1000..86400000, exit 3 on invalid) threaded through `watch_session` and `WATCH_SESSION_SCHEMA` as `stale_after_ms`"
  - "`stale` joins `tools._WATCH_STATUSES` (OpenCode-mode only — herdr rejects it before any probe); `_NEXT_ACTION_BY_STATUS[\"stale\"]` and `_REARM[\"stale\"] = \"drop\"`"
  - "constraints held: registry stays 12 tools, `_subscription_types()` stays 5, exit codes stay 0/2/3, the ten contractual payload keys keep indices 0-9"
affects: ["10-06 gate field + permission answering (a stale wake is a non-event with no form/permission interaction)", "10-07 cursor/replay E-27 owner (stale reads never advance the SSE error budget, so they neither cause nor mask E-27)", "10-08 docs contract (plugin/README.md + COVERAGE.md must document `--until stale`, `--stale-after-ms`, and the `stale` status)", "12 deploy gate"]

# Actuals (#2632) — chars/4 over the realized diff of the files this plan changed.
actuals:
  tokens: 13219
  tasks: 3
  commits: 5
  plan_head_before: 5277a5214702d06aa3bd6b1cdbb8d61c2e554402
  plan_head_after: 0752953aafef0e64dfc586c9871c730ba1b09fb5

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "the stale detector is module-level pure helpers (`stale_age_ms`, `_stale_state`, `_stale_exit`) plus two closures (`_stale_eval`, `_tick`) wired into `_run_watch` — the age math is testable with an injected fake clock, no sleeps"
    - "one `_stale_exit(tick, arc, stale_after_ms)` maps every `_StaleTick` to its exit (displaced → `cancelled`, else → `stale`), so the handler logic lives once across the three catch sites"
    - "liveness reads are isolated from the SSE error budget: `_stale_state` swallows its own exceptions and `_tick` never touches the error counter, so a dead session endpoint ends the run via the deadline, not the error limit"
    - "additive-only payload growth: the `stale` object rides after the ten contractual keys (and after loop-mode enrichment), guarded by `if result.get(\"stale\")`; a non-stale payload carries no `stale` key and keeps its previous argv byte-for-byte"

key-files:
  created: []
  modified:
    - plugin/watcher.py
    - plugin/tools.py
    - plugin/schemas.py
    - tests/test_watcher.py

key-decisions:
  - "Stale age is wall-clock epoch ms (`_now_ms()`), never `time.monotonic`; the poll cadence uses monotonic only and never stores it as a liveness value (Research Pattern 4 / precision edge — the server `time.updated` is wall-clock epoch and monotonic is incomparable)"
  - "Displacement is checked FIRST in `_stale_eval` so a cancelled/replaced watch exits 10-02's labeled `cancelled` non-event, never `stale` (10-02 ordering preserved)"
  - "A missing or unreadable timestamp is the FRESH default (`source: none`/`error`, `is_stale` False) — a failed liveness read never fabricates a frozen wake (D-07)"
  - "Heartbeats tick the poller but never reset `last_updated` — they prove server liveness, not session liveness (Research Pattern 4 pitfall)"
  - "Tree staleness is ROOT-only: `_stale_state` is always called with the root `session_id`, never a descendant's timestamp (D-07 / Research Pattern 4)"
  - "The `stale` object rides AFTER the ten contractual keys (and after loop-mode enrichment), guarded by `if result.get('stale')` — the payload contract and `_subscription_types()` (5) are untouched"
  - "Task 3 hit an unexpected GREEN: Task 1 shipped the full detector and all of Task 3's precision comments, so the nine pins passed on first run and no genuine RED was reachable. No evidence was fabricated; three pins were mutation-verified to have teeth and committed as regression pins (the same handling 10-04 Task 2 used)"
  - "The plan named a `_finish(code, result)` closure in `_run_core` and put the main loop there; the shipped code has no `_finish` — `_run_core` is a thin tree wrapper and the main loop lives in `_run_watch`. The stale closures and `except _StaleTick` were placed in `_run_watch` (the real site), preserving the plan's intent; documented as a deviation, as 10-04 did"

patterns-established:
  - "Liveness thresholds are a single validated integer (`stale_after_ms`) parsed first in `watch_session` and validated identically in the watcher CLI (exit 3), so the tool and the CLI can never disagree on the range"
  - "Every precision edge ships with an injected-clock test (no sleeps > 0.05s) isolated through the `watches_dir` fixture, so the real registry is never touched"

requirements-completed: [WAKE-11]

# Coverage metadata (#1602) — one entry per shipped deliverable.
coverage:
  - id: D1
    description: "Tracer: a session whose `time.updated` is `NOW-1800001` armed `--until stale --stale-after-ms 1800000` exits 2 with exactly one stdout line — `status` stale, `matched` null, `rearm` drop, `next_action` = `_NEXT_ACTION_BY_STATUS['stale']`, and `stale` = `{age_ms 1800001, threshold_ms 1800000, source 'updated'}`"
    requirement: WAKE-11
    verification:
      - kind: unit
        ref: "tests/test_watcher.py#test_tracer_stale_frozen_session_wakes_once"
        status: pass
    human_judgment: false
  - id: D2
    description: "Boundary (strictly greater): age exactly 1800000 and 1799999 do NOT wake stale (exit 2 as `timeout`), age 1800001 DOES; one stdout line each"
    requirement: WAKE-11
    verification:
      - kind: unit
        ref: "tests/test_watcher.py#test_stale_boundary_one_step_over_wakes"
        status: pass
      - kind: unit
        ref: "tests/test_watcher.py#test_stale_boundary_exact_threshold_no_wake"
        status: pass
    human_judgment: false
  - id: D3
    description: "Defaults: `watch_session(until:['stale'])` with no `stale_after_ms` emits argv `--stale-after-ms` followed by `1800000` and echoes `stale_after_ms: 1800000`; the watcher CLI default is 1800000"
    requirement: WAKE-11
    verification:
      - kind: unit
        ref: "tests/test_watcher.py#test_until_stale_vocabulary_accepted"
        status: pass
    human_judgment: false
  - id: D4
    description: "Vocabulary: `tools._WATCH_STATUSES` contains `stale` so `watch_session(until:['stale'])` arms instead of returning an invalid-until error; a herdr-mode arm with `stale` returns an error naming the opencode-only restriction and builds no herdr command (Popen never called)"
    requirement: WAKE-11
    verification:
      - kind: unit
        ref: "tests/test_watcher.py#test_until_stale_rejected_in_herdr_mode"
        status: pass
    human_judgment: false
  - id: D5
    description: "Input validation (WR-01): a `stale_after_ms` that is not a non-bool integer or falls outside 1000..86400000 returns an error naming `stale_after_ms` with no argv and no client; the watcher CLI rejects the same range with exit 3 (never a new exit code)"
    requirement: WAKE-11
    verification:
      - kind: unit
        ref: "tests/test_watcher.py#test_until_stale_invalid_stale_after_ms_rejected"
        status: pass
    human_judgment: false
  - id: D6
    description: "Payload contract preserved: the ten contractual keys stay at indices 0-9 in fixed order, `stale` is appended after them (and after loop-mode enrichment), `detail` is `no update for N min (frozen?)`, and the line stays single-line valid JSON"
    requirement: WAKE-11
    verification:
      - kind: unit
        ref: "tests/test_watcher.py#test_stale_payload_additive_after_ten_keys"
        status: pass
    human_judgment: false
  - id: D7
    description: "Interaction: a cancelled or replaced watch (registry `status: cancelled` or a newer `generation`) never emits a stale wake — the displacement check runs before every stale evaluation and the exit is 10-02's labeled `cancelled` non-event"
    requirement: WAKE-11
    verification:
      - kind: unit
        ref: "tests/test_watcher.py#test_stale_cancelled_watch_never_stale_wakes"
        status: pass
    human_judgment: false
  - id: D8
    description: "A failed liveness read (session GET raising every attempt) never fabricates a stale wake and never counts toward the SSE error budget; the watch still ends through its existing timeout path"
    requirement: WAKE-11
    verification:
      - kind: unit
        ref: "tests/test_watcher.py#test_stale_failed_session_read_never_fabricates_wake"
        status: pass
    human_judgment: false
  - id: D9
    description: "Precision edges: missing `time.updated` falls back to `time.created`; both missing is fresh-default (never a fabricated wake); a future timestamp clamps to age 0; heartbeat-only streams neither mask a frozen session nor wake a fresh one; tree staleness consults the root only"
    requirement: WAKE-11
    verification:
      - kind: unit
        ref: "tests/test_watcher.py#test_stale_missing_updated_uses_created"
        status: pass
      - kind: unit
        ref: "tests/test_watcher.py#test_stale_future_timestamp_is_fresh"
        status: pass
      - kind: unit
        ref: "tests/test_watcher.py#test_stale_heartbeats_do_not_mask_freeze"
        status: pass
      - kind: unit
        ref: "tests/test_watcher.py#test_stale_root_only_for_tree_watch"
        status: pass
    human_judgment: false
  - id: D10
    description: "No new registered tool (registry stays 12), no new SSE subscription type (`_subscription_types()` stays 5 with no `stale` member), no new HTTP route; exit codes remain 0/2/3"
    requirement: WAKE-11
    verification:
      - kind: other
        ref: "python -c 'import watcher; len(watcher._subscription_types())==5 and not \"stale\" in watcher._subscription_types() and hasattr(watcher,\"_stale_state\")' + 12x ctx.register_tool count gate"
        status: pass
    human_judgment: false

# Metrics
duration: 38min
completed: 2026-12-09
status: complete
---

# Phase 10 Plan 05: Watch Lifecycle Ops — Stale Liveness Wake Summary

**A frozen OpenCode session now wakes the pilot as an additive `stale` status on exit 2: a wall-clock `time.updated` age poller (default 30 min via `--stale-after-ms`) threaded through `watch_session` and its schema, with displacement precedence, heartbeat immunity, and the ten-key payload contract preserved.**

## Performance

- **Duration:** ~38 min
- **Started:** 2026-12-09T11:28:00Z (10-05 dispatched)
- **Completed:** 2026-12-09T12:06:00Z
- **Tasks:** 3
- **Files modified:** 4 (`plugin/watcher.py`, `plugin/tools.py`, `plugin/schemas.py`, `tests/test_watcher.py`)

## Accomplishments

- A frozen session (`time.updated` age strictly greater than the threshold) wakes the pilot as the additive `stale` status on exit 2, carrying a `stale` object `{age_ms, threshold_ms, last_updated, source}`; `matched` is null, `rearm` is `drop`.
- `--until stale` + `--stale-after-ms` (default 1800000, clamp 1000..86400000) threaded through `watch_session` and `WATCH_SESSION_SCHEMA`; `stale` joins `_WATCH_STATUSES` and is OpenCode-only — herdr mode rejects it before any probe.
- Precision edges proven with an injected fake clock (no sleeps): wall-clock epoch age with clamped negatives, `created` fallback, fresh-default for missing timestamps, heartbeat immunity, displacement precedence, root-only tree staleness, and a failed read that never fabricates a wake.
- Constraints held: registry stays 12 tools, `_subscription_types()` stays 5, exit codes stay 0/2/3, and the ten contractual payload keys keep indices 0-9.

## Task Commits

Each task was committed atomically:

1. **Task 1: WAKE-11 stale poller (tracer, `tdd="true"`)** — `9ea712c` (test RED) → `83f09f0` (feat GREEN)
2. **Task 2: thread `--until stale` + `--stale-after-ms` through `watch_session` + schema (`tdd="true"`)** — `fe2099a` (test RED) → `2753710` (feat GREEN)
3. **Task 3: precision + interaction edges (`tdd="true"`)** — `0752953` (test regression pins; unexpected GREEN, mutation-verified — see Issues Encountered)

**Plan metadata:** the docs commit that writes this SUMMARY + STATE.md + ROADMAP.md (follows this file).

## Files Created/Modified

- `plugin/watcher.py` — the stale detector: `STALE_POLL_INTERVAL_S`, `_now_ms()`, `stale_age_ms()`, `_stale_state()`, `_StaleTick`, `_stale_result()`, `_stale_exit()`, `_stale_eval`/`_tick` closures + the three eval points and `except _StaleTick` in `_run_watch`, `--stale-after-ms` CLI (default 1800000, exit 3 on invalid range), and the additive `stale` payload object after the ten keys.
- `plugin/tools.py` — `stale` joins `_WATCH_STATUSES` (OpenCode-only); `stale_after_ms` parsed + validated first (non-bool int 1000..86400000, else error naming the field, no argv/client); herdr rejects `stale` as the branch's first statement; `--stale-after-ms` rides argv only when `stale` is in `until`; additive `stale_after_ms` echo on the opencode armed return.
- `plugin/schemas.py` — `WATCH_SESSION_SCHEMA.stale_after_ms` (integer, default 1800000) + the `until` description names `stale` with the liveness semantics and the herdr exclusion.
- `tests/test_watcher.py` — 25 stale tests (4 tracer/boundary + 12 `until_stale` + 9 precision) and the `fake_stale_clock` fixture.

## Decisions Made

- **Wall-clock age, monotonic cadence.** Age is `int(time.time()*1000) - time.updated` (wall-clock epoch); `time.monotonic()` drives only the poll cadence and the run deadline and is never stored as a liveness value. Rationale: the server timestamp is wall-clock epoch and monotonic is incomparable with it (Research Pattern 4 / precision edge).
- **Displacement first.** `_stale_eval` checks `_displaced(watch_id, generation)` before any liveness read, so a cancelled/replaced watch exits 10-02's labeled `cancelled` non-event, never `stale`. Rationale: preserves the 10-02 ordering where a takeover outranks everything.
- **Fresh default on missing/unreadable timestamps.** `source` is `none`/`error` with `is_stale` False — a missing or failing read is never read as frozen. Rationale: D-07 forbids a fabricated wake from a failed liveness read.
- **Heartbeats are not updates.** A heartbeat line triggers a poll but never resets `last_updated`. Rationale: heartbeats prove server liveness, not session liveness (Research Pattern 4 pitfall).
- **Root-only tree staleness.** `_stale_state` is always called with the root `session_id`. Rationale: D-07 / Research Pattern 4 — a descendant's timestamp must not wake a fresh-root watch.
- **Additive payload.** The `stale` object rides after the ten contractual keys (and after loop-mode enrichment), guarded by `if result.get("stale")`. Rationale: the payload contract and `_subscription_types()` (5) are untouched; a non-stale arm keeps its previous argv byte-for-byte.
- **Unexpected GREEN handled without a fabricated RED.** Task 3's pins passed on first run because Task 1 shipped the behavior; three pins were mutation-verified to prove teeth and committed as regression pins. Rationale: the TDD fail-fast rule forbids fabricating RED evidence; mutation verification is the honest proof a pin is not vacuous (10-04 precedent).

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Plan named a `_finish(code, result)` closure that does not exist in the shipped code**
- **Found during:** Task 1 (GREEN)
- **Issue:** The plan's `<context>`/`<action>` named a local `_finish(code, result)` closure in `_run_core` and put the main while-loop there. The shipped 10-03/10-04 code has no `_finish` — `_run_core` is a thin tree wrapper and the main loop (`while` / `_iter_sse` / `_DeadlineReached` / broad `except Exception`) lives in `_run_watch`.
- **Fix:** Placed the stale closures (`_stale_eval`, `_tick`), the three eval points, and the `except _StaleTick` clause in `_run_watch` (the real site), preserving the plan's intent. `_attach_tree` / `_record_exit` still run via the wrapper structure.
- **Files modified:** `plugin/watcher.py`
- **Verification:** tracer + boundary + `until_stale` + precision tests pass; full suite green (198 passed / 14 skipped / 0 failed).
- **Committed in:** `83f09f0` (Task 1 GREEN)

---

**Total deviations:** 1 auto-fixed (Rule 1)
**Impact on plan:** Necessary to place the feature at the real code site; no behaviour changed. This is the same `_finish`-vs-`_run_watch` correction 10-04 documented.

## Issues Encountered

**Unexpected GREEN at Task 3's RED (tdd.md fail-fast rule).** Task 1's `<action>` already specified and shipped the full stale detector — `stale_age_ms`, `_stale_state` (`source` `updated|created|none|error`, `is_stale` False for `none`/`error`), `_StaleTick`, the `_stale_eval`/`_tick` closures with displacement-checked-FIRST ordering, the heartbeat-is-not-an-update rule, and the additive stale payload — plus all of Task 3's precision comments (a)-(f). The nine Task-3 pins therefore passed on first run and no genuine RED was reachable.

No RED evidence was fabricated (the classifier would correctly return `unexpected_green`). Instead the pins were **mutation-verified** to prove they are not vacuous:

| Mutation to `plugin/watcher.py` | Target pin | Result |
|---|---|---|
| removed the `_displaced`-first check from `_stale_eval` | `test_stale_cancelled_watch_never_stale_wakes` | FAILED (teeth) |
| removed the `max(0, ...)` clamp from `stale_age_ms` | `test_stale_future_timestamp_is_fresh` | FAILED (teeth) |
| removed the `time.created` fallback from `_stale_state` | `test_stale_missing_updated_uses_created` | FAILED (teeth) |

`plugin/watcher.py` was restored byte-identical after all three (sha256 `9235dcf9…` matches the pre-mutation copy; `git status` clean vs HEAD). The rationale is recorded in `.gsd/tdd-evidence/10-05/green-task3-note.json` (gitignored). This is the same handling 10-04 Task 2 and 10-03 Tasks 2/3 used.

**Suite count moved 173 → 198.** Pre-10-05 baseline was ~173; Task 1 added 4 stale tests (→ 177), Task 2 added 12 `until_stale` cases (→ 189), Task 3 added 9 precision pins (→ 198). Final: **198 passed / 14 skipped / 0 failed**.

**Real watcher registry untouched.** All stale tests isolate state through the `watches_dir` fixture; the live registry was never read, written or deleted. No live gateway interaction was required or performed (the plan's `autonomous: true` scope).

**E-27 stays OPEN and owned by 10-07.** This plan's stale reads never advance the SSE error budget and never fabricate a wake, but the E-27 tree-watch replay false positive (a spurious wake from a replayed historical event) is a cursor/replay concern owned by 10-07. Do not read this plan's `complete` status as closing E-27.

## User Setup Required

None - no external service configuration required. No package installed, no new env var. (`--stale-after-ms` / `stale_after_ms` are new but carry a default and need no setup.)

## Next Phase Readiness

- WAKE-11 / ROADMAP SC7 satisfied: a frozen session wakes as the additive `stale` status on exit 2.
- 10-06 (gate field + permission answering) can proceed; a stale wake is a non-event with no form/permission interaction.
- 10-07 (cursor/replay) still owns E-27; the stale poller is isolated from the SSE error budget so it neither causes nor masks E-27.
- 10-08 (docs contract) must document `--until stale` + `--stale-after-ms` in `plugin/README.md` and the `stale` status in the payload contract (`plugin/COVERAGE.md`).

---
*Phase: 10-watch-lifecycle-ops*
*Completed: 2026-12-09*
