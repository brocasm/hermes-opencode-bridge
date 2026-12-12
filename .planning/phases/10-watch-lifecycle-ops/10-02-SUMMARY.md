---
phase: 10-watch-lifecycle-ops
plan: 02
subsystem: infra
tags: [watch, registry, takeover, cancel, list-watches, generation-guard, phase-10]

# Dependency graph
requires:
  - phase: 10-01
    provides: registry entry helpers (write_registry_entry replace-per-watch_id with generation+1, update_registry_entry merge-without-bump, read_registry corrupt-tolerant), atomic tmp+os.replace JSON writes, WATCHES_DIR global + watches_dir fixture, cursor machinery, exit-status merge semantics, 140-passed/14-skipped offline baseline
provides:
  - generation-guarded registry takeover — a displaced waiter exits 2 with the additive `cancelled` status (D-08), rearm `drop`, a no-action next_action, and never a done/blocked wake (WAKE-07 / ROADMAP SC2)
  - `_record_exit` generation-guarded terminal record moved into the run() wrapper — a retiring process can never clobber a newer arm's entry (T-10-09)
  - `cancel_watch` tool — synchronous cancelled mark BEFORE any signal, probe-gated SIGTERM (pid_alive os.kill(pid,0)), not_found + path-steering error shapes, plugin-authored note constant (WAKE-08)
  - `list_watches` tool — registry-backed listing with per-entry `alive` probe; dead pids reported never hidden; corrupt/empty registry reads as count 0 (WAKE-08)
  - 12-tool registration contract (D-02, one-way): cancel_watch + list_watches registered; list_pending_permissions/answer_permission stay CLI-only
affects: [10-03 tree closure (registry layout carries tree_root/tree), 10-08 docs contract (README 12-tool + cancelled status), 12 deploy gate (tool-count baseline 12)]

# Actuals (#2632) — chars/4 over the realized diff of the files this plan changed.
actuals:
  tokens: 10219
  tasks: 3
  commits: 6
  plan_head_before: 708d3d3c6e3536440dc303b5be18ae6dcd488bd7
  plan_head_after: aa34739b2c0f8d273216e9e5db8f6290010f46e5

# Tech tracking
tech-stack:
  added: []
  patterns:
    - generation-guarded exit record — status/exit_code/finished_at merge only while the stored generation equals the exiting arm's own and the stored status is not already `cancelled`
    - mark-before-signal cancellation — the registry `cancelled` mark is synchronous and lands before any os.kill; the sig-0 probe gates the SIGTERM (recycled-pid prohibition)
    - displacement checks at exactly three points (after arm write, top of every SSE iteration BEFORE dispatch, start of every API-fallback cycle) with no throttle — the registry read is a tiny JSON file
    - plugin-authored constant guidance — rearm/next_action/note strings come from plugin constant maps (T-9-02), never server text

key-files:
  created: []
  modified:
    - plugin/watcher.py
    - plugin/tools.py
    - plugin/schemas.py
    - plugin/__init__.py
    - tests/test_registry.py
    - tests/test_watcher.py
    - tests/test_install.py

key-decisions:
  - "run() is a thin public wrapper over _run_core + _record_exit — the 10-01 signature/contract is unchanged and the generation guard lives in one place; main() no longer records the exit itself"
  - "Displaced/cancelled waiter exits 2 (not 3 — the watch resolved fine, it was retired) with additive status `cancelled`, rearm `drop`, fired_event None, detail 'watch cancelled or replaced (no action)' (D-08)"
  - "_displaced: entry absent/non-dict, stored generation mismatch, or stored status `cancelled` all read as displaced; a None generation (setup error before the arm write) never reads as displaced and _record_exit skips (no file for a bad id)"
  - "cancel_watch order: validate watch_id (charset guard) → mark cancelled synchronously (generation untouched, D-01) → pid_alive probe → SIGTERM only if alive and not already cancelled; second cancel is idempotent (already_cancelled true, no second signal)"
  - "list_watches envelope is exactly {status, count, watches, empty} per the plan's behavior block (no `skipped` key — the plan governs over the list_pending_forms template)"
  - "Task 3 committed as regression pins after an investigated unexpected GREEN (see TDD Gate Compliance) — no RED evidence fabricated"

patterns-established:
  - "A retiring watcher process can never corrupt the registry: every terminal write is generation-guarded, every state-dir error is swallowed, and the single-line wake payload is immune to persistence failures"
  - "Exactly one live waiter per watch_id is a structural property: re-arm replaces (generation+1) and the displaced arm observes the takeover at its next check point and exits as a labeled non-event"
  - "Signal discipline: os.kill(pid, 0) probe before any signal; dead pids are marked, reported alive:false, and never signalled"

requirements-completed: [WAKE-07, WAKE-08]

# Coverage metadata (#1602)
coverage:
  - id: D1
    description: "Generation-guarded registry takeover: a second arm of the same watch_id displaces the first; the displaced waiter exits 2 as additive `cancelled` with rearm drop and never wakes done, and its exit record leaves the newer arm's entry untouched"
    requirement: "WAKE-07"
    verification:
      - kind: unit
        ref: "tests/test_watcher.py#test_tracer_takeover_displaced_exits_cancelled"
        status: pass
      - kind: unit
        ref: "tests/test_registry.py#test_takeover_second_arm_displaces_first"
        status: pass
    human_judgment: false
  - id: D2
    description: "cancel_watch tool: marks the registry entry `cancelled` first, then probe-gated SIGTERM; dead pid marked but never signalled; unknown id → not_found; path-steering id → error naming watch_id with no registry mutation"
    requirement: "WAKE-08"
    verification:
      - kind: unit
        ref: "tests/test_registry.py#test_cancel_watch_marks_and_signals"
        status: pass
      - kind: unit
        ref: "tests/test_registry.py#test_cancel_watch_dead_pid_no_signal"
        status: pass
      - kind: unit
        ref: "tests/test_registry.py#test_cancel_watch_unknown_id_not_found"
        status: pass
      - kind: unit
        ref: "tests/test_registry.py#test_cancel_watch_rejects_path_steering"
        status: pass
    human_judgment: false
  - id: D3
    description: "list_watches tool: registry-backed listing with per-entry `alive` pid probe; empty registry → count 0/empty true; corrupt registry.json → count 0 without raising"
    requirement: "WAKE-08"
    verification:
      - kind: unit
        ref: "tests/test_registry.py#test_list_watches_reports_alive"
        status: pass
      - kind: unit
        ref: "tests/test_registry.py#test_list_watches_empty"
        status: pass
      - kind: unit
        ref: "tests/test_registry.py#test_list_watches_corrupt_registry_count_zero"
        status: pass
    human_judgment: false
  - id: D4
    description: "12-tool registration contract (D-02, one-way): cancel_watch + list_watches registered after watch_session/close_session; no permission tool registered"
    verification:
      - kind: unit
        ref: "tests/test_install.py#test_register_exposes_tool"
        status: pass
      - kind: other
        ref: "python tool-count gate: 12 uncommented ctx.register_tool blocks, deferred names absent (plan 10-02 Task 2 verify #2)"
        status: pass
    human_judgment: false
  - id: D5
    description: "Lifecycle edge matrix pins: cancel observed mid-stream exits 2 cancelled with no done dispatch; _record_exit generation guard (mismatch no-op, same-gen merge without bump, cancelled-entry protection); concurrent cancels idempotent with exactly one SIGTERM"
    verification:
      - kind: unit
        ref: "tests/test_watcher.py#test_cancel_during_stream_exits_cancelled_no_done"
        status: pass
      - kind: unit
        ref: "tests/test_watcher.py#test_exit_record_generation_guard"
        status: pass
      - kind: unit
        ref: "tests/test_registry.py#test_concurrent_cancel_idempotent"
        status: pass
    human_judgment: false
  - id: D6
    description: "A killed/cancelled run produces no spurious wake AT THE GATEWAY (WAKE-08 requirement clause): the waiter-side half is unit-proven (exit 2, labeled cancelled payload, rearm drop); the gateway's notify_on_complete behavior on a SIGTERM'd waiter is live-process behavior"
    verification: []
    human_judgment: true
    rationale: "Assumption A8 (10-VALIDATION.md row 'Gateway notify_on_complete behavior on a SIGTERM'd watcher'): live gateway behavior is not unit-observable; VALIDATION.md schedules an opt-in live UAT check (HERMES_OPENCODE_LIVE=1 suite). A verifier must confirm on a live gateway that no done/blocked wake is delivered for a cancelled watch."

# Metrics
duration: ~49min
completed: 2026-12-09
status: complete
---

# Phase 10 Watch Lifecycle Ops — Plan 02: Registry Takeover + Cancel/List Tools Summary

**Generation-guarded watch takeover (displaced waiters exit as labeled `cancelled` non-events) plus the `cancel_watch`/`list_watches` tools, taking the plugin to exactly the D-02-locked 12 registered tools.**

## Performance

- **Duration:** ~49 min
- **Started:** 2026-12-09T09:04:43Z
- **Completed:** 2026-12-09T09:53:13Z
- **Tasks:** 3
- **Files modified:** 7

## Accomplishments

- Registry takeover is now end-to-end: re-arm replaces (10-01) AND the displaced waiter observes it at three check points and exits 2 as additive `cancelled` — no done/blocked wake, rearm `drop`, single JSON line (WAKE-07 / ROADMAP SC2)
- `cancel_watch` marks the registry synchronously BEFORE any signal and only SIGTERMs a probe-confirmed live pid; `list_watches` reports every entry with an `alive` probe, tolerating corrupt/empty registries (WAKE-08)
- The plugin registers exactly 12 tools (D-02 one-way contract); permission surfaces stay CLI-only (assumption A5 honored)
- Full offline suite: 152 passed / 14 skipped (baseline 140 + 12 new tests), zero failures

## Task Commits

Each task was committed atomically:

1. **Task 1: Generation-guarded registry takeover (tracer)** — `2460d24` (test RED) → `e6bd57a` (feat GREEN)
2. **Task 2: cancel_watch + list_watches + 12-tool registration** — `4f18715` (test RED) → `fead34d` (feat GREEN)
3. **Task 3: Lifecycle edge matrix** — `9098006` (test pins) + `aa34739` (docs comment pins) — unexpected GREEN investigated per fail-fast rule 1, see TDD Gate Compliance

**Plan metadata:** docs commit containing this SUMMARY follows immediately (docs(10-02): complete registry takeover + cancel/list plan)

## Files Created/Modified

- `plugin/watcher.py` — `_run_core`/`run` wrapper split; `pid_alive`, `_displaced`, `_record_exit`; three displacement check points; `cancelled` rearm/next_action map entries; flagged-edge comment pins
- `plugin/tools.py` — `cancel_watch` (mark-then-probe-then-SIGTERM), `list_watches` (registry + alive envelope), `_CANCEL_WATCH_NOTE` constant, `signal` import
- `plugin/schemas.py` — `CANCEL_WATCH_SCHEMA` (watch_id required), `LIST_WATCHES_SCHEMA`
- `plugin/__init__.py` — two register_tool blocks after watch_session/close_session → 12 tools
- `tests/test_registry.py` — 8 new tests (takeover pin, 6 cancel/list tests, concurrent-cancel + corrupt-registry edges)
- `tests/test_watcher.py` — tracer test + cancel-during-stream + exit-record guard tests
- `tests/test_install.py` — tool-count pin 10 → 12 and registration-order indices (Rule 3 deviation)

## Decisions Made

- See frontmatter `key-decisions` — wrapper split, exit-2-not-3 for cancelled, _displaced semantics, cancel ordering, envelope shape, Task 3 pin commit.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] test_install.py tool-count pin moved 10 → 12**
- **Found during:** Task 2 (GREEN full-suite regression)
- **Issue:** `tests/test_install.py` asserted `len(calls) == 10` and index-based registration order (calls[8] == oneshot_session) — the superseded pre-D-02 contract. Task 3's plan verify requires the full suite to exit 0 with zero failures, and D-02 locks 12, so the stale pin blocked completion.
- **Fix:** Updated both pin sites to 12 with the new order (cancel_watch=8, list_watches=9, oneshot_session=10) and a comment naming the D-02 contract.
- **Files modified:** tests/test_install.py
- **Verification:** full suite 148 passed / 14 skipped at Task 2 close; 152/14 at Task 3 close
- **Committed in:** fead34d (Task 2 GREEN commit)

**2. [TDD deviation - unexpected GREEN] Task 3 edge tests passed before any production code**
- **Found during:** Task 3 (RED phase)
- **Issue:** All four edge-matrix tests passed immediately — the behavior already exists.
- **Investigation (tdd.md fail-fast rule 1):** the displacement/exit-record machinery shipped in this plan's Task 1 (tracer, `e6bd57a`) and the cancel/list tools in Task 2 (`fead34d`); the tests assert exactly the plan's Task 3 `<behavior>` semantics for the four `flagged-unverified` must-have edges and pass for the right reasons. The plan's Task 3 action text frames the production work as "ensure … keep … add concise comments" — verification and comment pinning, not new behavior.
- **Fix:** No RED evidence fabricated (the classifier would correctly return `unexpected_green`). Committed the tests as regression pins (`9098006`) and added the plan-mandated comment pins to watcher.py (`aa34739`). Plan-level gate sequence (test → feat ancestry) is satisfied by Tasks 1-2 commits within this plan.
- **Committed in:** 9098006, aa34739

---

**Total deviations:** 2 (1 blocking auto-fix, 1 TDD-discipline deviation handled per the canonical fail-fast rule)
**Impact on plan:** Both necessary. No scope creep; no production behavior added beyond the plan's three tasks.

## TDD Gate Compliance

- **Task 1 (tracer, tdd=true):** RED `2460d24` — evidence `.gsd/tdd-evidence/10-02/red-task1.{json,xml}`, classifier verdict **RED_EVIDENCE_OK** (reason `target_test_failed`); semantic assessment PASS: the target test executed and failed on the planned assertion (`assert 0 == 2` — the displaced waiter woke `done` because displacement detection did not exist). GREEN `e6bd57a`. **Tracer feedback gate:** auto mode active + automated-only verify → re-ran `<verify>` end-to-end → 2 passed → "⚡ Tracer verified end-to-end — expanding" (no checkpoint).
- **Task 2 (tdd=true):** RED `4f18715` — evidence `.gsd/tdd-evidence/10-02/red-task2.{json,xml}`, classifier verdict **RED_EVIDENCE_OK** (reason `target_test_failed`); semantic assessment PASS: all six tests failed in the call phase with `AttributeError` — the handlers were not implemented (feature-not-yet-implemented RED, not a collection/fixture/load fault). GREEN `fead34d`; both plan verify commands passed (6 tests; tool-count gate exactly 12).
- **Task 3 (tdd=true):** unexpected GREEN at RED — see Deviations #2. Investigated per fail-fast rule 1; committed as pins + docs; both Task 3 verify commands passed (42 passed/2 skipped file pair; full suite 152 passed/14 skipped, zero failed/error).
- **Gate commit verification:** `git log --grep "^test\(10-02\)"` → 2460d24, 4f18715, 9098006; `--grep "^feat\(10-02\)"` → e6bd57a, fead34d. Every GREEN descends from a RED of this plan. No violation.

## Issues Encountered

- The plan-head ledger (`.git/gsd-plan-head-before-10-02`) was initially stale (base 4259695); corrected to the checkpoint-confirmed plan-start HEAD 708d3d3 before Task 1's RED commit — the SUMMARY commit count is measured from the corrected base.
- The `edit` tool rejected one snake_case parameter pair; retried with camelCase (cosmetic, no impact).

## Known Stubs

None — no hardcoded empty values, placeholder text, or unwired components were introduced.

## User Setup Required

None - no external service configuration required. (The opt-in live suite for assumption A8 uses `HERMES_OPENCODE_LIVE=1` when a verifier runs it; no new env vars are introduced by this plan.)

## Next Phase Readiness

- **10-08 owns the docs contract:** `plugin/README.md` still states "10 tools" and "no cancel tool yet" — expected until 10-08, whose must-haves explicitly cover the 12-tool contract, the `cancelled` exit status, and the new watch params. Phase 12's deploy gate will assert 12.
- **Assumption A8** (gateway notify-on-complete on a SIGTERM'd watcher) remains for live UAT — routed via coverage D6 (human_judgment).
- 10-03 (tree closure) can build on the registry layout: entries already persist `tree_root`/`tree` fields.

## Self-Check

- All 7 modified files exist and are committed (git status clean except the intentionally dirty `.planning/config.json`, `.planning/state.json`, backups, and research cache — never staged).
- Commits 2460d24, e6bd57a, 4f18715, fead34d, 9098006, aa34739 all exist and are ancestors of HEAD (verified with `git merge-base --is-ancestor`).

## Self-Check: PASSED

---
*Phase: 10-watch-lifecycle-ops*
*Completed: 2026-12-09*