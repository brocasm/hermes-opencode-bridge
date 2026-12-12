---
phase: 10-watch-lifecycle-ops
plan: 04
subsystem: infra
tags: [watch, tree, arm-time-sweep, forms, permissions, stopgap-deletion, phase-10]

# Dependency graph
requires:
  - phase: 10-03
    provides: `resolve_tree` (pure port of the jq resolver: 12-level BFS, root excluded, 24h freshness, cycle-safe, id-validated), the `watched` membership set `{root} ∪ descendants`, `_refresh_tree_members`, `_attach_tree`, and the additive `tree` payload object `{root, resolved, coverage, fired_session_id}` attached on every exit
  - phase: 10-01
    provides: `_validate_session_id_generic` charset guard (`^[A-Za-z0-9_-]+$`), `_pending_form_state` retry discipline (`_FORM_CHECK_ATTEMPTS = 2`), WATCHES_DIR/watches_dir test isolation
  - phase: 10-02
    provides: `_run_core`/`run` wrapper split, generation-guarded `_record_exit`, registry takeover, 12-tool lock
provides:
  - arm-time tree sweep (WAKE-10 / ROADMAP SC6, sweep half): a watch armed with `tree: true` sweeps pending forms AND permissions across the root and every resolved descendant, so a gate living on a sub-agent session wakes the pilot even though the root's own `/form` and `/permission` return `[]` (E-14 regression)
  - `_sweep_tree_gates(client, root, watched)` → `{"checked", "forms", "permissions", "coverage", "hit"}`, `hit` = `None` | `{"session_id", "gate"}`; deterministic order (root first, then sorted member ids), each id re-validated before any path interpolation (T-10-17), strictly GET-only (T-10-18)
  - `_pending_permission_state(client, session_id)` → `(has_permission, confirmed)`, mirroring `_pending_form_state` exactly
  - `_SWEEP_MAX_UNCONFIRMED = 3` — consecutive-unconfirmed cap: a dead service costs three members, never one client timeout per member (T-10-19), and coverage is stated `degraded` rather than a wake being fabricated
  - `_NEXT_ACTION_SWEEP_BLOCKED` — plugin-authored constant naming the additive field; no session id is ever interpolated into contractual guidance (T-9-02)
  - additive `tree.sweep` member — `tree` is EXTENDED, never renamed: 10-03's four keys keep their names, `tree.coverage` stays exactly `full` | `degraded`, and `tree` still rides after the ten contractual keys
  - stopgap retirement (E-19/E-20): `scripts/session_tree.jq`, `scripts/form_sweep.sh` and `tests/test_session_tree_jq.py` deleted with `git rm` in the plan that ships their productized replacement, so exactly one watcher covers the tree
affects: [10-05 staleness poller (consumes the same membership set), 10-06 gate field + permission answering (owns the POST this plan deliberately never issues), 10-08 docs contract (plugin/README.md, plugin/COVERAGE.md), 12 deploy gate (the deleted scripts must not be re-synced to the install root)]

# Actuals (#2632) — chars/4 over the realized diff of the files this plan changed.
actuals:
  tokens: 12015
  tasks: 3
  commits: 4
  plan_head_before: 1205b3ed34735cdd9d0eca0b63ca8eb5faa7d5ce
  plan_head_after: 371d2e911c627adbfbfcfd13a319d014789873a3

# Tech tracking
tech-stack:
  added: []
  patterns:
    - one finite waiter owns root ∪ descendants — the sweep runs inside the same process that already holds the SSE subscription, so no second sweeper process can wake twice on one gate (E-19 role-split, Pitfall 1)
    - read-only at arm time — the sweep issues GET form/permission lists and nothing else; answering a form (AF-7) and deciding a permission (GATE-01/10-06) stay out of it, asserted by `fake.posts == []` in every sweep test
    - remote-derived ids are never trusted — every member id passes `_validate_session_id_generic` BEFORE interpolation into a REST path, and a skipped member is stated (`coverage: degraded`), never silently dropped (T-10-17)
    - degradation is bounded and stated — a failing member check keeps the confirmed members and still arms the watch; the consecutive-unconfirmed cap stops the scan so a dead service is cheap (T-10-19/D-12)
    - additive-only payload growth — `tree` gains a nested `sweep` object; 10-03's key names and the two-value `tree.coverage` vocabulary are untouched, and a non-tree payload carries no `tree` key at all

key-files:
  created: []
  modified:
    - plugin/watcher.py
    - tests/test_watcher.py
    - tests/test_tree_watch.py
    - README.md
  deleted:
    - scripts/session_tree.jq
    - scripts/form_sweep.sh
    - tests/test_session_tree_jq.py

key-decisions:
  - "The sweep slots between `_refresh_tree_members` and the initial root `_check_api` inside the same `if tree:` arm block — that ordering is what makes a confirmed sweep hit outrank a root that merely looks idle (blocked-before-done, Phase 9 precedence) and keeps E-14's child gate from being missed"
  - "Form outranks permission on the SAME member (AF-7): the interactive gate is answered by a human today, so it is named first — but both counters increment, so the payload never under-reports what is pending"
  - "The consecutive-unconfirmed counter resets only on a fully confirmed member, and `break` at `_SWEEP_MAX_UNCONFIRMED` (3) marks coverage `degraded` and ARMS — a dead service never blocks the watch and never fabricates a wake"
  - "`tree.sweep.hit` is the ONLY place an owning session id is surfaced; the contractual `session_id` stays the root and `detail`/`next_action` never interpolate an id (T-9-02/T-10-21)"
  - "The root is queried exactly once per sweep pass even under a parentID cycle that re-reaches it — `resolve_tree`'s `seen` guard absorbs the malformed duplicate row, and the sweep order is `[root] + sorted(members != root)`"
  - "Task 2 hit an unexpected GREEN: Task 1's `<action>` specified `_sweep_tree_gates` as ONE function already carrying the root-first ordering, the per-member validation, the form-over-permission precedence and the bounded stop, so no genuine RED was reachable. No evidence was fabricated; the seven pins were mutation-verified to have teeth and committed as regression pins (the same handling 10-03 used for its Tasks 2 and 3)"
  - "The plan's `<context>` named a local `_finish(code, result)` closure in `_run_core`; the shipped 10-03 code has no such closure — the arm block lives inside `_run_watch`. The sweep was placed at the real site (`_refresh_tree_members` → sweep → `_check_api`), preserving the plan's intent; documented as a deviation, no behaviour changed"

patterns-established:
  - "Sweep result is a plain dict with a fixed five-key shape, so the payload member and the tests share one vocabulary and a future gate kind extends `hit.gate` without touching the container"
  - "Fake-client routing is session-scoped (`forms_by_session`, `permissions_by_session`, `form_exc_sessions`, `permission_exc_sessions`) with recorders (`posts`, `permission_attempts`, `form_get_paths`) — that is what makes 'GET-only' and 'each id once' assertable rather than aspirational"

requirements-completed: [WAKE-10]

# Coverage metadata (#1602) — one entry per shipped deliverable.
coverage:
  - id: D1
    description: "E-14 regression: a tree watch armed where the ROOT's `/form` returns `[]` but a form sits on a descendant exits 0 as `blocked` after exactly one stdout line, contractual `session_id` still the root, `form_confirmed: true`, and `tree.sweep.hit == {session_id: <child>, gate: \"form\"}`"
    requirement: WAKE-10
    verification:
      - kind: unit
        ref: "tests/test_tree_watch.py#test_sweep_finds_form_on_descendant"
        status: pass
    human_judgment: false
  - id: D2
    description: "A clear sweep changes nothing: the watch arms and waits exactly as Phase 9/10-03 left it, `tree.sweep.hit` is null, `tree.sweep.coverage == \"full\"`, and the root's done event still wakes exit 0"
    requirement: WAKE-10
    verification:
      - kind: unit
        ref: "tests/test_tree_watch.py#test_sweep_clear_arms_and_waits"
        status: pass
    human_judgment: false
  - id: D3
    description: "A permission pending on a descendant wakes `blocked` with `tree.sweep.hit.gate == \"permission\"` and `permissions >= 1`, and the sweep issues no POST for it (answering belongs to 10-06; AF-7 and the read-only rule hold at arm time)"
    requirement: WAKE-10
    verification:
      - kind: unit
        ref: "tests/test_tree_watch.py#test_sweep_permission_on_descendant"
        status: pass
    human_judgment: false
  - id: D4
    description: "Precedence and counting: a member holding BOTH gates counts both and names the form (AF-7 outranks a permission on the same member), so the payload never under-reports"
    requirement: WAKE-10
    verification:
      - kind: unit
        ref: "tests/test_tree_watch.py#test_sweep_form_wins_over_permission_on_one_member"
        status: pass
    human_judgment: false
  - id: D5
    description: "Sweep partial failure is stated, never silent and never a fabricated wake: one member's query failing on both attempts yields `tree.sweep.coverage == \"degraded\"`, keeps the confirmed members, and the watch still arms"
    requirement: WAKE-10
    verification:
      - kind: unit
        ref: "tests/test_tree_watch.py#test_sweep_partial_failure_degraded"
        status: pass
    human_judgment: false
  - id: D6
    description: "Bounded fan-out: five members whose checks all raise stop the sweep at `_SWEEP_MAX_UNCONFIRMED` (3) with degraded coverage and the watch armed — three members x the retry cap, never one client timeout per member (T-10-19)"
    requirement: WAKE-10
    verification:
      - kind: unit
        ref: "tests/test_tree_watch.py#test_sweep_stops_after_max_unconfirmed"
        status: pass
    human_judgment: false
  - id: D7
    description: "Root-also-watched / duplicate detection (sweep variant of the E-17/E-19 role-split): a parentID cycle re-reaching the root queries each id AT MOST ONCE, the root EXACTLY ONCE, and the sweep exits before `_check_api`, so one gate can never wake the pilot twice"
    requirement: WAKE-10
    verification:
      - kind: unit
        ref: "tests/test_tree_watch.py#test_sweep_no_double_query_role_split"
        status: pass
    human_judgment: false
  - id: D8
    description: "Path-steering guard (T-10-17): a member id failing `_GENERIC_ID_RE` is skipped with no request and no path interpolation, and coverage is stated degraded rather than the member vanishing"
    requirement: WAKE-10
    verification:
      - kind: unit
        ref: "tests/test_tree_watch.py#test_sweep_skips_invalid_session_id"
        status: pass
    human_judgment: false
  - id: D9
    description: "Payload contract is additive only: the ten contractual keys keep their order, `tree` keeps 10-03's four names and gains only the nested `sweep`, `tree.coverage` stays `full` | `degraded`, and a non-tree payload carries no `tree` key at all"
    requirement: WAKE-10
    verification:
      - kind: unit
        ref: "tests/test_tree_watch.py#test_sweep_payload_extended_not_renamed"
        status: pass
    human_judgment: false
  - id: D10
    description: "Stopgap retirement (E-19/E-20): `scripts/session_tree.jq`, `scripts/form_sweep.sh` and `tests/test_session_tree_jq.py` are removed with `git rm`, the root README describes the built-in `--tree` sweep in prose, and no reference to them survives under `README.md` or `plugin/`"
    requirement: WAKE-10
    verification:
      - kind: unit
        ref: "git ls-files -- scripts/session_tree.jq scripts/form_sweep.sh tests/test_session_tree_jq.py (empty) + grep -rn 'form_sweep.sh|session_tree.jq|test_session_tree_jq' README.md plugin/ (no match)"
        status: pass
    human_judgment: false
  - id: D11
    description: "No surface growth: the registry still registers exactly 12 tools, no new CLI flag and no new exit code (0/2/3 only) — the sweep is waiter-internal and its only surface is the additive payload"
    requirement: WAKE-10
    verification:
      - kind: unit
        ref: "grep -v '^\\s*#' plugin/__init__.py | grep -c 'ctx.register_tool(' → 12; parser.add_argument list unchanged"
        status: pass
    human_judgment: false

# Metrics
duration: 8min
completed: 2026-12-09
status: complete
---

# Phase 10 Plan 04: Arm-Time Tree Sweep + Stopgap Retirement Summary

**A tree watch now sweeps pending forms AND permissions across the root and every resolved descendant at arm time, so a gate on a sub-agent session wakes the pilot even when the root's own lists are empty (E-14) — read-only, bounded, deterministically ordered, with degradation stated — and the three shell/jq stopgap assets are deleted in the same plan that productizes their semantics.**

## Performance

- **Duration:** ~8 min
- **Started:** 2026-12-09T12:08:00+01:00
- **Completed:** 2026-12-09T12:16:11+01:00
- **Tasks:** 3
- **Files modified:** 4 modified + 3 deleted

## Accomplishments

- **E-14 closed for real.** `_sweep_tree_gates` runs after `_refresh_tree_members` and before the root's initial `_check_api`, so the arm-time sweep sees a gate on `ses_child` that the root's own `/form` list hides, wakes `blocked` once, and names the owner only in the additive `tree.sweep.hit`. The contractual `session_id` stays the root.
- **Permissions are swept too, and never answered.** `_pending_permission_state` mirrors `_pending_form_state`'s retry discipline; every sweep test asserts `fake.posts == []`. Answering a permission (and the top-level `gate` field) stays with 10-06/GATE-01 — this plan is read-only at arm time by design, not by omission.
- **Failure is cheap and loud.** A member whose query fails on both attempts keeps the confirmed members, states `tree.sweep.coverage == "degraded"` and still arms; after `_SWEEP_MAX_UNCONFIRMED` (3) consecutive unconfirmed members the scan stops, so a dead service costs three members' retries instead of one client timeout each.
- **One watcher per surface.** The stopgap trio (`scripts/session_tree.jq`, `scripts/form_sweep.sh`, `tests/test_session_tree_jq.py`) is gone via `git rm`, the root README's `## Scripts` table became prose about the built-in `--tree` sweep, and no tracked reference survives under `README.md` or `plugin/`. Their seven resolver cases continue to run — ported as pure-Python tests by 10-03 — so nothing was lost, only duplicated.
- **Contract held.** Ten contractual payload keys in fixed order, `tree` extended (never renamed) with a nested `sweep`, `tree.coverage` still exactly `full` | `degraded`, tool count still 12, exit codes still 0/2/3, no new CLI flag, no package installed.

## Task Commits

Each task was committed atomically:

1. **Task 1: Arm-time tree sweep wakes on a descendant's pending form** (tracer, `tdd="true"`) — `b29d0c4` (test RED) → `09e0e93` (feat GREEN)
2. **Task 2: Sweep edges — permission gates, bounded degradation, role-split** (`tdd="true"`) — `81c3407` (test pins; unexpected GREEN, see Deviations)
3. **Task 3: Retire the tree-sweep stopgap trio** — `371d2e9` (feat: `git rm` three assets + README prose + provenance comments)

**Plan metadata:** pending (docs: complete plan) — see below.

## Files Created/Modified

- `plugin/watcher.py` — `_SWEEP_MAX_UNCONFIRMED`, `_pending_permission_state`, `_sweep_tree_gates`, `_NEXT_ACTION_SWEEP_BLOCKED`, the `tree.sweep` member emitted by `_attach_tree`, and the `next_action` branch in `_build_payload` that selects the sweep guidance for a sweep-found blocked wake. Provenance comments no longer name the deleted paths.
- `tests/test_watcher.py` — `_FakeWatcherClient` gained `forms_by_session`, `permissions`, `permissions_by_session`, `form_exc_sessions`, `permission_exc_sessions`, plus the `posts`, `permission_attempts` and `form_get_paths` recorders and a `post()` method; `_path_session_id` helper; `_mock_watcher` passes every new kwarg through. Defaults preserve the pre-10-04 suite exactly.
- `tests/test_tree_watch.py` — nine sweep tests (tracer + clear-arm + seven edges), a `_clear_sweep(checked)` helper pinning the extended `tree` object, and the three 10-03 tree-dict assertions extended to name the additive member explicitly.
- `README.md` — the `## Scripts` table row naming `scripts/form_sweep.sh` replaced by a `## Tree watch (WAKE-10)` prose section, keeping the why-the-tree / why-scoped rationale.
- DELETED: `scripts/session_tree.jq`, `scripts/form_sweep.sh`, `tests/test_session_tree_jq.py` (all tracked at `827d5b1`, removed via `git rm` in `371d2e9`).

## Decisions Made

See frontmatter `key-decisions` — sweep placement between refresh and `_check_api`, form-over-permission precedence on one member, the reset-on-confirmed unconfirmed counter, the additive-only surface for the owning id, the root-queried-once guarantee under a cycle, the no-fabricated-RED handling of Task 2, and the `_finish` closure plan-vs-code correction.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Plan named a `_finish(code, result)` closure that does not exist in the shipped code**
- **Found during:** Task 1 (arm-time sweep placement)
- **Issue:** The plan's `<context>` says 10-02 provides "the local `_finish(code, result)` closure" in `_run_core` and instructs slotting the sweep there. The shipped 10-03 code has no such closure: `_run_core` is a thin tree-state wrapper that calls `_run_watch(...)` and then `_attach_tree(result, tree_state)` on every exit. The arm block actually lives inside `_run_watch`, at the `if tree_state is not None: _refresh_tree_members(...)` site, immediately before `matched, form_confirmed = _check_api(...)`.
- **Fix:** Placed the sweep at the real site — `_refresh_tree_members` → `_sweep_tree_gates` → `tree_state["sweep"]` → `_check_api` — which preserves the plan's stated ordering intent (sweep hit outranks an idle root; blocked-before-done) and its key_link contract. No behaviour differs from what the plan asked for.
- **Files modified:** `plugin/watcher.py`
- **Verification:** `test_sweep_finds_form_on_descendant`, `test_sweep_clear_arms_and_waits`, `test_sweep_partial_failure_degraded` (a degraded sweep never blocks the done wake) and the full suite.
- **Committed in:** `09e0e93`

**2. [Rule 1 - Bug] Three 10-03 tests pinned the exact `tree` dict and broke on the additive member**
- **Found during:** Task 1 (GREEN)
- **Issue:** `test_tracer_tree_child_event_wakes_root`, `test_tree_coverage_degraded_*` and `test_tree_full_with_zero_descendants` assert `payload["tree"] == {...four keys...}`. Adding `sweep` is correct and planned, but those equality pins then failed.
- **Fix:** Extended the three assertions to name the extended object explicitly via a `_clear_sweep(checked)` helper (`{checked, forms: 0, permissions: 0, coverage: "full", hit: None}`), so the pins state the EXTENDED object rather than loosening to a subset. Nothing was renamed and no assertion was weakened.
- **Files modified:** `tests/test_tree_watch.py`
- **Verification:** `pytest tests/test_tree_watch.py -q` → 19 passed; full suite green.
- **Committed in:** `09e0e93`

**3. [Rule 3 - Blocking] Stale CPython-3.14 bytecode made the plan's verify-2 grep report a dangling reference**
- **Found during:** Task 3 (stopgap retirement verification)
- **Issue:** `bash -c "! grep -rn 'form_sweep.sh\|session_tree.jq\|test_session_tree_jq' README.md plugin/"` exited 1 with no text match. `grep -rl` localized it to `plugin/__pycache__/watcher.cpython-314.pyc` — a gitignored, untracked bytecode artifact written by a 3.14 interpreter. This plan's runs use `/usr/bin/python3` (3.12), so the 3.14 cache was never invalidated and still embedded the pre-edit source containing the deleted paths' names.
- **Fix:** Removed that one generated file (`rm -f plugin/__pycache__/watcher.cpython-314.pyc`). Nothing tracked changed; no source edit was needed because the real source references had already been reworded in the same commit.
- **Files modified:** none tracked (generated artifact only)
- **Verification:** verify-2 now exits 0 with no match; verify-1 (three paths untracked) and verify-3 (full suite) still pass.
- **Committed in:** n/a (untracked, gitignored)

**4. [Rule 1 - Bug] Task 2's RED assertion was wrong, not the implementation**
- **Found during:** Task 2 (sweep edges RED)
- **Issue:** `test_sweep_skips_invalid_session_id` first asserted `fake.form_get_paths == []` ("no form GET at all for an invalid member"). That contradicts the plan's own must-have: the valid root IS still queried (`checked == 1`); the guarantee is that the *invalid* id issues nothing and never reaches a REST path.
- **Fix:** Corrected the pin to assert what the plan specifies — `form_get_paths == ["/session/ses_root/form"]`, `permission_attempts == 1`, no path contains `bad/id`, `coverage == "degraded"`.
- **Files modified:** `tests/test_tree_watch.py`
- **Verification:** the corrected pin passes and still fails under the "skip the per-member validation" mutation.
- **Committed in:** `81c3407`

---

**Total deviations:** 4 auto-fixed (3 Rule 1, 1 Rule 3)
**Impact on plan:** All four were necessary for correctness or to complete the task; none expanded scope. The `_finish` correction is a plan-text inaccuracy, not a behaviour change — the sweep sits exactly where the plan wanted it relative to `_refresh_tree_members` and `_check_api`.

## Issues Encountered

**Unexpected GREEN at Task 2's RED (tdd.md fail-fast rule 1).** The plan's Task 2 `<action>` says "harden `_sweep_tree_gates` until every `<behavior>` holds", but Task 1's `<action>` already specified it as ONE function carrying the root-first ordering, the per-member `_validate_session_id_generic` re-check, the form-over-permission precedence and the `_SWEEP_MAX_UNCONFIRMED` bounded stop. All of it shipped in `09e0e93`, so the seven new pins passed on first run and no genuine RED was reachable.

No RED evidence was fabricated (the classifier would correctly return `unexpected_green`). Instead the pins were **mutation-verified** to prove they are not vacuous:

| Mutation to `plugin/watcher.py` | Target pin | Result |
|---|---|---|
| `_SWEEP_MAX_UNCONFIRMED` 3 → 100 | `test_sweep_stops_after_max_unconfirmed` | FAILED (teeth) |
| drop `sid != root` from the sweep order | `test_sweep_no_double_query_role_split` | FAILED (teeth) |
| skip the per-member validation guard | `test_sweep_skips_invalid_session_id` | FAILED (teeth) |

`plugin/watcher.py` was restored byte-identical to its pre-mutation copy after all three. The rationale is recorded in `.gsd/tdd-evidence/10-04/green-task2-note.json` (gitignored). This is the same handling 10-03 applied to its Tasks 2 and 3.

**Suite count moved 180 → 173 after the deletion, as the plan expects.** `tests/test_session_tree_jq.py` carried seven jq-subprocess cases; those semantics survive as the seven pure-Python resolver cases in `tests/test_tree_watch.py` (ported by 10-03, verified green before the `git rm`). They were NOT re-added — the plan forbids compensating for the dropped file. Net: +9 sweep tests, −7 jq tests, from 170 (post-10-03 baseline) to 173.

**Real watcher registry untouched.** All sweep tests isolate state through the `watches_dir` fixture; the preserved live watch entry was never read, written or deleted. No live gateway interaction was required or performed (the plan's `autonomous: true` scope).

**E-27 — live-test false positive found in the tree watch's EVENT path after delivery (not by this plan).** The pilot session ran the new tree watch against the real service (`watch --session-id <root> --tree --until blocked`) and it exited immediately on `fired_event: permission.asked` with `fired_session_id` pointing at a child session that was **already terminal** — while the arm-time sweep correctly reported `{checked: 9, forms: 0, permissions: 0, coverage: "full"}`. Tree resolution itself worked (`resolved: 8`, `coverage: "full"`); the wake came from a **replayed historical event**, not from the sweep, so the WAKE-07 cursor failed to suppress it in tree mode.

Scope read: this plan's sweep is exonerated — it found nothing pending and fabricated no wake, which is exactly the behaviour its tests pin. The defect is in the interaction between the event-replay/cursor path (WAKE-07, 10-01) and 10-03's tree fan-out, and it lands in the WAKE-09 replay-catch-up plan (10-07). The pilot logged it in `.planning/MAIN-COURANTE.md` (`b4e0dc3`) and added a **phase-10 gate acceptance criterion**: *arming a tree watch on a root whose child has a recent permission must produce no wake.* That criterion is not satisfied by anything shipped so far and must be tracked to closure before the phase gate — it is recorded here so it is not lost behind a "complete" plan.

## User Setup Required

None - no external service configuration required. No package installed, no new env var, no new CLI flag.

## Next Phase Readiness

- **10-05 (staleness poller)** inherits the same membership set and the same "state it, never fabricate it" discipline; `_sweep_tree_gates` is the template for a bounded, read-only, coverage-stating arm-time pass.
- **10-06 (GATE-01 / `gate` payload field)** owns the POST this plan deliberately never issues and the top-level `gate` field. `tree.sweep.hit.gate` already carries the two-value vocabulary (`form` | `permission`), so 10-06 promotes it rather than inventing it.
- **10-08 (docs contract)** must still update `plugin/README.md` and `plugin/COVERAGE.md` — deliberately untouched here. The root README's stopgap row is already retired, so 10-08 has one fewer dangling reference to chase.
- **12 (deploy gate)** must not re-sync the deleted scripts to the install root; they are gone from the index at `371d2e9`.
- **WAKE-10 is now complete across both halves** (10-03 tree coverage + fan-out, 10-04 forms/permissions sweep), so `REQUIREMENTS.md` can flip WAKE-10 from Pending to Complete. The remaining Pending phase-10 requirements are WAKE-09 (10-07), WAKE-11 (10-05) and GATE-01 (10-06).
- **One open defect carried forward: E-27** (see Issues Encountered). A tree watch armed on a root whose child holds a recent permission currently wakes spuriously from a replayed `permission.asked`, despite the sweep reporting nothing pending. The pilot's phase-10 gate criterion — *no wake in that situation* — is **not yet satisfied** and belongs to the cursor/replay path (WAKE-07/10-01, WAKE-09/10-07), not to this plan's sweep. Do not read this plan's `complete` status as closing E-27.
- The regression gate at phase end will source prior-phase test files from `.planning/phases/09-event-watch-wake/09-VERIFICATION.md` (the only prior-phase verification file present).
- **WAKE-10 is marked Complete on capability, with the E-27 caveat above.** All three parts of the requirement are implemented and unit-verified (arm-time closure, tree-member event fan-out, forms+permissions sweep). E-27 is a spurious-wake defect in the adjacent replay/cursor path rather than a missing half of WAKE-10, so it is tracked against WAKE-07/WAKE-09 and the phase gate rather than reopening this requirement.

## Self-Check

- All three task commits exist on `dev`: `b29d0c4`, `09e0e93`, `81c3407`, `371d2e9` — verified with `git merge-base --is-ancestor`.
- Plan head ledger: before `1205b3ed34735cdd9d0eca0b63ca8eb5faa7d5ce`, after `371d2e911c627adbfbfcfd13a319d014789873a3`, `git rev-list --count` = 4.
- Plan `<verification>` block: all ten checks re-run and green (see below).
- No never-commit path staged: `.planning/config.json`, `.planning/state.json`, `.planning/config.json.bak-*` and `.planning/research/.cache/` remain dirty and uncommitted, as intended.

---
*Phase: 10-watch-lifecycle-ops*
*Completed: 2026-12-09*