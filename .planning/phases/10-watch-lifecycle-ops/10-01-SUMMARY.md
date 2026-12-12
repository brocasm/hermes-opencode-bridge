---
phase: 10-watch-lifecycle-ops
plan: 01
subsystem: infra
tags: [watch, registry, cursor, wake-once, phase-10]

# Dependency graph
requires:
  - phase: 09-event-watch-wake
    provides: wake waiter (watcher.py run/main), watch_session tool, single-line wake payload contract, exit codes 0/2/3
provides:
  - per-watch registry entry (registry.json) keyed by watch_id — pid, session_id, tree_root, tree, until, generation, status, armed_at
  - per-watch event cursor (<watch_id>.cursor.json) — session_id, types, last_seq, last_created, updated_at
  - cursor skip guard: a re-arm resumes AFTER the last delivered event instead of starting cold (wake-once, WAKE-07 / ROADMAP SC1)
  - watch_id threading end-to-end: watch_session param + WATCH_SESSION_SCHEMA property + watcher --watch-id CLI flag
affects: [10-02 takeover/cancel/list, 10-03 tree closure, 10-05 stale liveness, 10-06 permission gates, 10-07 log replay from cursor]

# Actuals (#2632) — chars/4 over the realized diff of the files this plan changed.
actuals:
  tokens: 12167
  tasks: 3
  commits: 8
  plan_head_before: 04f60ea4e77f967be6d5b911a970f044b3c868cb
  plan_head_after: b4183b43e1d72e56745de66d41b86f9dc2f723f8

# Tech tracking
tech-stack:
  added: []
  patterns:
    - atomic JSON write (tempfile.mkstemp + os.replace) for every registry/cursor write (T-10-02)
    - module-global WATCHES_DIR read at call time — monkeypatchable; tests never touch real ~/.local/state
    - seq-primary / created-fallback cursor; max-only advance; SSE consumer never reorders (arrival order == resume order)

key-files:
  created:
    - tests/test_registry.py
  modified:
    - plugin/watcher.py
    - plugin/tools.py
    - plugin/schemas.py
    - tests/conftest.py
    - tests/test_watcher.py

key-decisions:
  - "Registry + cursor live under ~/.local/state/hermes-opencode-bridge/watches/, keyed by --watch-id; re-arm REPLACES the entry (generation+1), never adds a second watch (D-01)"
  - "Cursor sequence: durable.seq primary, created fallback; once any seq has been seen only last_seq governs (seq and created never mix); _cursor_covers uses <=, _advance_cursor uses max; the consumer never sorts"
  - "watch_id defaults to watch-<session_id>, charset ^[A-Za-z0-9_-]+$, opencode-mode only (herdr rejects it); validation stays module-local in tools.py (no watcher import)"
  - "Exit-status recording (status/exit_code/finished_at) merges into the entry WITHOUT bumping generation; state-dir persistence failures are swallowed so the exit code and the single-line payload never change (T-10-04)"

patterns-established:
  - "Per-watch disk state (registry + cursor) makes delivered-once a property of the state dir, not of the process lifetime"
  - "Atomic tmp+os.replace writes for all state-dir JSON — a crash leaves the old file or a stray .tmp, never a half-written read as cold start"
  - "watches_dir fixture (tests/conftest.py) isolates watcher state to tmp_path; every watcher test requests it"

requirements-completed: [WAKE-07]

# Coverage metadata (#1602) — one entry per shipped deliverable.
coverage:
  - id: D1
    description: "Tracer: one done event across two arms of watch-a — arm 1 exits 0 (done wake), arm 2 exits 2 (timeout, no re-fire); cursor last_seq 42; registry generation 2; a never-armed id reads cold"
    requirement: WAKE-07
    verification:
      - kind: unit
        ref: "tests/test_watcher.py#test_tracer_cursor_one_event_two_arms"
        status: pass
    human_judgment: false
  - id: D2
    description: "Registry holds one entry per watch_id (pid, session_id, tree_root, tree, until, generation, status, armed_at); generation increments per arm and is unchanged when the exit status is recorded"
    requirement: WAKE-07
    verification:
      - kind: unit
        ref: "tests/test_registry.py#test_registry_entry_records_arm_fields"
        status: pass
      - kind: unit
        ref: "tests/test_watcher.py#test_registry_status_updated_on_exit_without_generation_bump"
        status: pass
    human_judgment: false
  - id: D3
    description: "Cold start: a missing, empty, corrupt or non-dict cursor/registry reads as defaults (last_seq 0) and is never interpreted as 'all delivered'; an empty watches dir reads {}"
    requirement: WAKE-07
    verification:
      - kind: unit
        ref: "tests/test_registry.py#test_cursor_corrupt_file_starts_cold"
        status: pass
      - kind: unit
        ref: "tests/test_registry.py#test_registry_empty_dir_reads_empty"
        status: pass
    human_judgment: false
  - id: D4
    description: "watch_id end-to-end: schema property, watch_session param (default watch-<session_id>, ^[A-Za-z0-9_-]+$ validation, herdr rejection), --watch-id in the armed argv between --session-id and --until; registered tool count stays 10"
    requirement: WAKE-07
    verification:
      - kind: unit
        ref: "tests/test_watcher.py -k watch_id (4 tests)"
        status: pass
      - kind: other
        ref: "tool-count gate: register_tool >= 10 and no cancel_watch/list_watches in plugin/__init__.py"
        status: pass
    human_judgment: false
  - id: D5
    description: "Cursor ordering rules: durable.seq primary with created fallback, seq/created comparisons never mixed within one cursor; _cursor_covers True at equal seq and False one above; the consumer processes SSE arrival order with no sort"
    requirement: WAKE-07
    verification:
      - kind: unit
        ref: "tests/test_watcher.py#test_cursor_falls_back_to_created_when_seq_absent"
        status: pass
      - kind: unit
        ref: "tests/test_watcher.py#test_cursor_equal_seq_skipped_in_arrival_order"
        status: pass
    human_judgment: false
  - id: D6
    description: "Adjacency: the same watch_id maps to the same registry entry (generation+1); different watch_ids are separate entries. Displaced-waiter takeover and re-arm-storm prevention are plan 10-02 scope"
    requirement: WAKE-07
    verification:
      - kind: unit
        ref: "tests/test_registry.py#test_registry_entry_records_arm_fields"
        status: pass
    human_judgment: true
    rationale: "Registry keying is structurally proven and the same-id generation bump is unit-tested, but the displaced-waiter exit and re-arm-storm prevention land in plan 10-02; the verifier confirms the adjacency contract holds across the phase boundary"

# Metrics
duration: 19h 34m elapsed (includes the 2026-12-08 server reboot + provider interruption; ~3 active work sessions)
completed: 2026-12-09
status: complete
---

# Phase 10 Watch Lifecycle Ops — Plan 01: Watch Registry + Event Cursor Summary

**Per-watch registry + event cursor under `~/.local/state/hermes-opencode-bridge/watches/` so a re-armed watch resumes after the last event it delivered (wake-once), with `watch_id` threaded end-to-end through `watch_session`, its schema and the watcher CLI.**

## Performance

- **Duration:** 19h 34m elapsed window (2026-12-08T12:49:46Z → 2026-12-09T08:23Z); includes a server reboot + provider interruption between Task 1 and Task 2 — active work spanned ~3 sessions
- **Started:** 2026-12-08T12:49:46Z
- **Completed:** 2026-12-09T08:23:24Z
- **Tasks:** 3
- **Files modified:** 6 (5 modified + 1 created)

## Accomplishments

- **Wake-once across arms (WAKE-07 / ROADMAP SC1):** the 2026-12-07 stale `permission.asked` re-fire is structurally prevented — the cursor skip guard makes a re-arm resume *after* the last delivered event; the tracer proves one done wake across two arms of `watch-a` (exit 0 then 2, cursor `last_seq` 42, registry generation 2).
- **Registry + cursor on disk:** `registry.json` holds one entry per `watch_id` (pid, session_id, tree_root, tree, until, generation, status, armed_at); re-arm REPLACES it (generation+1, D-01). `<watch_id>.cursor.json` persists session_id/types/last_seq/last_created/updated_at; corrupt, empty or non-dict state reads as a cold start, never as "all delivered" (T-10-03).
- **`watch_id` end-to-end:** `watch_session` accepts/defaults (`watch-<session_id>`)/validates (`^[A-Za-z0-9_-]+$`) it, threads `--watch-id` into the armed argv between `--session-id` and `--until`, echoes it in the armed return, and rejects it in herdr mode; `WATCH_SESSION_SCHEMA` documents it; the registered tool count stays 10.
- **Exit-status recording:** `main()` merges `status`/`exit_code`/`finished_at` into the registry entry on exit WITHOUT bumping generation; every state-dir failure is swallowed so the exit code and the single-line payload never change (T-10-04). Exit codes remain 0/2/3 only.
- **Offline suite green:** 140 passed / 14 skipped (baseline 128 + 12 new tests), both Task 3 verify commands exit 0.

## Task Commits

Each task was committed atomically (TDD: test → feat):

1. **Task 1 (tracer): registry entry + cursor skip guard** — RED `1ed7e1b` (test) → GREEN `71a516e` (feat)
2. **Task 2: thread `watch_id` through watch_session + schema** — RED `2a28426` (test) → GREEN `38df6b7` (feat)
3. **Task 3: cursor robustness, edge predicates, exit-status recording** — RED `63a7aed` (test) → GREEN `b4183b4` (feat)

**Plan metadata:** pending (docs commit follows this SUMMARY)

> Note: the ledger range `04f60ea..HEAD` measures 8 commits — the 6 task commits above plus 2 orchestrator docs commits (`5e2edd4` server-reboot logbook, `16a4374` pilot todo) that landed during the reboot recovery. They are not plan work; `actuals.commits` is the measured instrument value.

## Files Created/Modified

- `plugin/watcher.py` — `WATCHES_DIR` constant; `_resolve_watch_id`, `_registry_path`, `_cursor_path`, `_atomic_write_json`, `read_registry`, `write_registry_entry`, `update_registry_entry`, `read_cursor`, `write_cursor`, `_event_seq`, `_event_created`, `_cursor_covers`, `_advance_cursor`; `run(..., watch_id=)` with the cursor skip guard; `--watch-id` CLI flag; `main()` exit-status recording
- `plugin/tools.py` — `watch_session` resolves/validates `watch_id`, threads `--watch-id` into the opencode argv, echoes it in the armed return, rejects it in herdr mode (herdr arm reports `watch_id: null`)
- `plugin/schemas.py` — `WATCH_SESSION_SCHEMA.properties.watch_id`; `until` description notes the status set is persisted in the registry entry + cursor type list
- `tests/conftest.py` — `watches_dir` fixture (monkeypatches `watcher.WATCHES_DIR` to `tmp_path`)
- `tests/test_registry.py` (new) — registry arm fields, cursor roundtrip, empty-dir read, corrupt-cursor cold start
- `tests/test_watcher.py` — two-arms tracer, 4 `watch_id` plumbing tests, 3 cursor-robustness tests; 14 phase-9 tests isolated + monotonic-arc fixes (see Deviations)

## Decisions Made

- Followed the plan as specified (D-01 registry replaces/generation+1; D-02 tool count stays 10; D-12 no invented endpoints; Phase 9 contract: exit 0/2/3, single-line payload, constant-map rearm/next_action).
- Cursor sequence source is `durable.seq` (primary) with `created` (fallback), per the live-verified v2.4.5 envelope (09-RESEARCH §6); once any seq is seen only `last_seq` governs.
- `watch_id` validation stays module-local in `tools.py` (no `watcher` import) — WR-01 guards the registry filename before any path is built (T-10-01).

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Phase-9 watcher tests wrote registry/cursor to the REAL state dir**
- **Found during:** Task 3 (RED run) — `test_wire_format_repeated_params` failed (`assert 2 == 0`)
- **Issue:** Task 1 added on-disk persistence, but 14 pre-existing phase-9 tests call `watcher.main` without the `watches_dir` fixture, so they wrote `registry.json`/cursors to the real `~/.local/state/.../watches/` and poisoned each other's cursors (a later arm's done event was covered by an earlier test's cursor → skipped → timeout).
- **Fix:** added the `watches_dir` fixture to all 14 tests; removed the test-created `watch-ses_a` artifacts from the real state dir (preserving the orchestrator's real `watch-ses_daa53d…` entry).
- **Files modified:** tests/test_watcher.py
- **Verification:** full combined suite green (30 passed / 2 skipped quick; 140 passed / 14 skipped full)
- **Committed in:** `63a7aed` (Task 3 RED commit)

**2. [Rule 1 - Bug] Non-monotonic fake frames broke the cursor's created-fallback**
- **Found during:** Task 3 (RED run) — `test_loop_one_wake_arc` and `test_payload_contract` failed
- **Issue:** those arcs used `_done_frame` (created 1796666807000) AFTER a `form.replied` frame with a later created (1796666807100); the cursor's created-fallback then treated the done event as covered (created ≤ last_created) and skipped it → timeout instead of done. Real OpenCode streams are monotonic in `created`; the fakes were not.
- **Fix:** added a `created` override to `_done_frame`/`_form_created_frame` (backward-compatible default) and made the two arcs strictly increasing (done frame created 1796666807200).
- **Files modified:** tests/test_watcher.py
- **Verification:** both tests pass; tracer + robustness tests unaffected
- **Committed in:** `63a7aed`

**3. [Rule 1 - Bug] Multi-arm tests reused the default watch id across arms**
- **Found during:** Task 3 (RED run)
- **Issue:** `test_exit_payload_matrix` (4 arms) and `test_payload_contract` (3 arms) reused the default `watch-<session_id>` id; with the cursor persisted per watch_id, later arms skipped earlier arms' events.
- **Fix:** gave each arm a distinct `--watch-id` (watch-m1..m4, watch-p1..p3), preserving the tests' original independent-arm semantics.
- **Files modified:** tests/test_watcher.py
- **Verification:** both tests pass
- **Committed in:** `63a7aed`

---

**Total deviations:** 3 auto-fixed (all Rule 1 — test-side bugs exposed by Task 1's new persistence) + 1 runtime cleanup (real-state-dir test artifacts)
**Impact on plan:** All auto-fixes were necessary for the suite to stay green after persistence landed; production code matched the plan exactly. No scope creep. The fixes are test-only and preserve each test's original intent.

## TDD Gate Compliance

All three tasks carry `tdd="true"`; each followed RED → GREEN with a committed test before the production change:

- Task 1: `test(10-01)` `1ed7e1b` → `feat(10-01)` `71a516e` — RED evidence `RED_EVIDENCE_OK` (`.gsd/tdd-evidence/10-01/red-task1.json`)
- Task 2: `test(10-01)` `2a28426` → `feat(10-01)` `38df6b7` — RED evidence `RED_EVIDENCE_OK` (`red-task2.json`)
- Task 3: `test(10-01)` `63a7aed` → `feat(10-01)` `b4183b4` — RED evidence `RED_EVIDENCE_OK` (`red-task3.json`)

Tracer feedback gate (Task 1, `type="tracer"`): auto-mode active + `human_verify_mode: end-of-phase` + automated-only `<verify>` → re-ran the verify end-to-end (3 passed, exit 0) and expanded with no checkpoint.

## Issues Encountered

- **Server restart + provider interruption** between Task 1 and Task 2 wiped the `/tmp` pin-guard script and the session context; the guard was recreated and execution resumed from disk state (commits + evidence verified intact). The 2 orchestrator docs commits in the ledger range are a product of that recovery.
- **Real-state-dir pollution** (Deviation 1) required a one-time cleanup of test-created `watch-ses_a` artifacts; the orchestrator's real watch entry was preserved.

## User Setup Required

None - no external service configuration required. (The state dir `~/.local/state/hermes-opencode-bridge/watches/` is created on first arm; no env vars or dashboard steps.)

## Next Phase Readiness

- **Ready for 10-02 (takeover/cancel/list):** the registry entry (pid, session_id, generation, status) and the `--watch-id` keying are the exact surfaces `cancel_watch`/`list_watches` will read; the displaced-waiter exit (additive status `cancelled`, exit 2) is the reserved next step. Tool count is still 10 — 10-02 adds the two registry tools (→ 12).
- **Ready for 10-07 (log replay from cursor):** the cursor's `last_seq`/`last_created` + `types` are the resume point.
- **No blockers.** The wake-once foundation (SC1) is proven by the tracer and the robustness suite.

## Self-Check: PASSED

- All 6 created/modified files exist (plugin/watcher.py, plugin/tools.py, plugin/schemas.py, tests/conftest.py, tests/test_registry.py, tests/test_watcher.py)
- All 6 task commits are ancestors of HEAD (1ed7e1b, 71a516e, 2a28426, 38df6b7, 63a7aed, b4183b4)
- All 3 RED evidence records validated (RED_EVIDENCE_OK) and present in .gsd/tdd-evidence/10-01/
