---
phase: 10-watch-lifecycle-ops
plan: 03
subsystem: infra
tags: [watch, tree, wake, sse, descendant-closure, degradation, phase-10]

# Dependency graph
requires:
  - phase: 10-01
    provides: registry entry helpers, WATCHES_DIR global + watches_dir fixture, cursor machinery, `_validate_session_id_generic` charset guard, SSE subscription type filter
  - phase: 10-02
    provides: `_run_core`/`run` wrapper split, generation-guarded `_record_exit`, three displacement check points, additive `cancelled` status on exit 2, registry entries persisting `tree_root`/`tree`, 152-passed/14-skipped offline baseline
provides:
  - tree-watch coverage (WAKE-10): a watch armed with `tree: true` covers the root's FULL parentID descendant closure resolved from ONE `GET /session` scan at arm time — a sub-agent's done/blocked event wakes the ROOT watch exactly once while the contractual `session_id` stays the root (ROADMAP SC6)
  - `resolve_tree` — the pure Python port of `scripts/session_tree.jq` (12-level BFS cap, root excluded per E-19 role-split, 24h `time.updated` freshness with a missing value treated as fresh, missing parentID tolerated, cycle-terminating `seen` guard, every id shape-validated per T-10-12)
  - stated degradation (D-12): `tree.coverage` is `"full"` when the last scan parsed (0 descendants is legitimate) and `"degraded"` when it failed — never a third value, never silent; a failed refresh keeps the previous members instead of shrinking the tree (T-10-15)
  - re-resolution cadence: arm-time scan, one scan per SSE reconnect before `_iter_sse` is re-entered, and one per `session.created` event — replacement never append (T-10-14), throttle-free with a deterministic call count
  - additive `tree` payload object `{root, resolved, coverage, fired_session_id}` appended AFTER the ten contractual keys (and after the loop-mode enrichment), riding on EVERY exit including cancelled/displaced
  - `watch_session(tree=...)` per-call opt-in (D-02): `--tree` threaded between `--watch-id` and `--until`, armed echo, herdr rejection with the exact detail; tool count stays 12, exit codes stay 0/2/3
affects: [10-04 form/permission sweep over members (consumes the membership set), 10-05 staleness poller, 10-06 gate field, 10-08 docs contract (README tree param), 12 deploy gate]

# Actuals (#2632) — chars/4 over the realized diff of the files this plan changed.
actuals:
  tokens: 13807
  tasks: 3
  commits: 4
  plan_head_before: 74f7ddf79714a1bdb6a5c0e180086dc88bd7c994
  plan_head_after: 1e48a82c3c3c82604275727ad06ea127f36418fd

# Tech tracking
tech-stack:
  added: []
  patterns:
    - descendant closure resolved from ONE GET /session scan — there is no children route (D-05 live verification), so the session-list scan IS the mechanism
    - pure resolver separated from the client — `resolve_tree(sessions, root, now_ms=...)` reads no clock, no filesystem, no network when `now_ms` is passed, which is what makes the seven legacy jq cases portable as offline unit tests
    - coverage stated on every exit — the additive `tree` key is attached by the `_run_core` wrapper on EVERY return path (including the setup-error, cancelled/displaced and timeout ones), so no dispatch site has to know about it and none can forget it
    - replacement-not-append re-resolution — a repeated `session.created` cannot double an id; a failed scan keeps the previous member set and marks coverage degraded
    - additive-only contract — with `tree` off the membership set is exactly `{session_id}` (byte-identical to the pre-10-03 equality check) and no `tree` key is emitted at all

key-files:
  created:
    - tests/test_tree_watch.py
  modified:
    - plugin/watcher.py
    - plugin/tools.py
    - plugin/schemas.py
    - tests/test_watcher.py

key-decisions:
  - "`_run_core` became a thin tree wrapper over a renamed `_run_watch` body: the additive `tree` key is attached once at the wrapper on every exit, so the 22 dispatch return paths stay untouched and cannot forget the coverage object"
  - "tree state is only built for a shape-valid session id (T-10-12) — an unvalidated id never becomes a `tree.root` and never reaches the resolver"
  - "coverage starts `degraded`/0 and is upgraded to `full` by the first successful scan; an exit that happens before any scan therefore reports degraded rather than claiming coverage it never measured"
  - "the arm-time scan is the FIRST pass of the reconnect loop, so the loop-top refresh fires only on re-entry — this keeps `session_list_attempts == 2` (arm + one refresh) deterministic and testable"
  - "`session.created` is consumed with `continue` after the refresh: a creation event is never terminal and never advances the cursor, so a re-arm still sees it"
  - "fired_session_id is recorded on in-stream wakes only (done/blocked dispatch); API-fallback wakes have no event and stay None"
  - "Tasks 2 and 3 committed after investigated unexpected GREENs — no RED evidence fabricated (see TDD Gate Compliance)"

patterns-established:
  - "A tree watch is a superset watch: the membership set is `{root} ∪ resolve_tree(root)`, an event outside it is skipped exactly as before tree mode existed (T-10-13 blast-radius containment), and the root is discarded from the descendant set so it is dispatched once, never twice (E-19)"
  - "Degradation is observable, never silent: a failed or non-JSON list scan yields `coverage: \"degraded\"` with the root still watched and still delivering wakes — the SPA-trap guard (`.json()` on a text/html 200) lands in the same path"
  - "Legacy shell/jq semantics are ported as pure functions and pinned by tests that share the legacy fixture values verbatim, so the jq script can be deleted (10-04) without losing a single assertion"

requirements-completed: [WAKE-10]

# Coverage metadata (#1602)
coverage:
  - id: D1
    description: "End-to-end tree watch: a descendant's real-enum done event wakes the ROOT watch exactly once — exit 0, one stdout line, contractual `session_id` stays the root, and the additive tree dict names the child that fired; the same frames are ignored without `tree`"
    requirement: "WAKE-10"
    verification:
      - kind: unit
        ref: "tests/test_tree_watch.py#test_tracer_tree_child_event_wakes_root"
        status: pass
      - kind: unit
        ref: "tests/test_tree_watch.py#test_tree_off_ignores_child_event"
        status: pass
    human_judgment: false
  - id: D2
    description: "Closure semantics pinned in pure Python: the seven `scripts/session_tree.jq` cases ported verbatim by name (recursive descendants, root excluded, cross-project isolation, age filter, unknown root, missing parentID/updated) plus the 12-level cap and a reachable parentID cycle — zero skips, no jq dependency"
    requirement: "WAKE-10"
    verification:
      - kind: unit
        ref: "tests/test_tree_watch.py#test_returns_descendants_recursively"
        status: pass
      - kind: unit
        ref: "tests/test_tree_watch.py#test_excludes_another_project_entirely"
        status: pass
      - kind: unit
        ref: "tests/test_tree_watch.py#test_age_filter_drops_stale_sessions"
        status: pass
      - kind: unit
        ref: "tests/test_tree_watch.py#test_tolerates_missing_parent_id_and_updated"
        status: pass
      - kind: unit
        ref: "tests/test_tree_watch.py#test_level_cap_bounds_deep_chain"
        status: pass
      - kind: unit
        ref: "tests/test_tree_watch.py#test_parentid_cycle_terminates"
        status: pass
    human_judgment: false
  - id: D3
    description: "Re-resolution on `session.created`: a child created after arming becomes watchable after exactly one refresh, with the fake's session-list call count growing by exactly one (arm + refresh)"
    requirement: "WAKE-10"
    verification:
      - kind: unit
        ref: "tests/test_tree_watch.py#test_tree_reresolves_on_session_created"
        status: pass
    human_judgment: false
  - id: D4
    description: "Stated degradation: a raising list scan and a non-list/SPA-trap payload both yield `tree.coverage == \"degraded\"` with the root watch still delivering wakes and no exception escaping; `full` with 0 descendants is legitimate, not an error"
    requirement: "WAKE-10"
    verification:
      - kind: unit
        ref: "tests/test_tree_watch.py#test_tree_degraded_when_session_list_fails"
        status: pass
      - kind: unit
        ref: "tests/test_tree_watch.py#test_tree_degraded_on_non_json_session_list"
        status: pass
      - kind: unit
        ref: "tests/test_tree_watch.py#test_tree_full_with_zero_descendants"
        status: pass
    human_judgment: false
  - id: D5
    description: "Additive payload contract: `tree` sits after the ten contractual keys in payload order (keys 0-9 unchanged) and after the loop-mode enrichment; a non-tree payload carries no `tree` key at all"
    requirement: "WAKE-10"
    verification:
      - kind: unit
        ref: "tests/test_tree_watch.py#test_tree_payload_after_ten_contractual_keys"
        status: pass
    human_judgment: false
  - id: D6
    description: "Tool-level wiring: `watch_session(tree=true)` threads `--tree` into argv exactly once between `--watch-id` and `--until`, echoes `tree: true` on the armed return, the default call carries neither, and herdr mode rejects the flag with the exact detail while building no command"
    requirement: "WAKE-10"
    verification:
      - kind: unit
        ref: "tests/test_watcher.py#test_tree_flag_threaded_from_watch_session"
        status: pass
      - kind: unit
        ref: "tests/test_watcher.py#test_tree_rejected_in_herdr_mode"
        status: pass
    human_judgment: false
  - id: D7
    description: "Live end-to-end tree wake against a real OpenCode server: arm a tree watch on a root with a real child session, drive the child to done, and confirm the gateway delivers ONE wake naming the child while `session_id` stays the root (the E-14 field-evidence shape)"
    verification: []
    human_judgment: true
    rationale: "The offline suite exercises the watcher against a fake client, so the live wire shape (a real `session.created`/done frame for a child, a real `GET /session` listing, gateway notify-on-complete delivery) is not unit-observable. This repo's live drift guards opt in via `HERMES_OPENCODE_LIVE=1` (tests/test_watcher.py LIVE marker); a verifier must confirm on a live server that the tree wake arrives exactly once."

# Metrics
duration: ~55min
completed: 2026-12-09
status: complete
---

# Phase 10 Watch Lifecycle Ops — Plan 03: Tree Watch Coverage Summary

**A tree watch covers the root session's full parentID descendant closure from one `GET /session` scan, so a sub-agent's done event wakes the ROOT watch exactly once — with coverage stated (`full`/`degraded`) on every exit and the tool count still locked at 12.**

## Performance

- **Duration:** ~55 min
- **Started:** 2026-12-09T11:02:16+01:00 (plan-head ledger written)
- **Completed:** 2026-12-09T11:57:03+01:00
- **Tasks:** 3
- **Files modified:** 5 (1 created, 4 modified)

## Accomplishments

- Tree mode is end-to-end: `watch_session(tree=true)` → `--tree` in argv → one arm-time `GET /session` scan → membership set `{root} ∪ descendants` → a child's real-enum done event wakes the ROOT watch once, `session_id` stays the root, and the wake names the child in `tree.fired_session_id` (WAKE-10 / ROADMAP SC6)
- The seven `scripts/session_tree.jq` closure cases now run as pure-Python unit tests with the same names and fixture values — the jq script can be deleted by 10-04 without losing a single assertion; the 12-level cap and a reachable parentID cycle are pinned too, with zero skips
- Degradation is observable, never silent: a raising scan, a non-list/SPA-trap payload, and `full`-with-zero-descendants each produce the stated coverage while the root watch keeps delivering wakes
- `tree` is strictly additive: with the flag off the membership set is exactly `{session_id}` (byte-identical to the pre-10-03 equality check), no `tree` key is emitted, and the ten contractual payload keys keep their order
- Full offline suite: **170 passed / 14 skipped** (baseline 152 + 18 new tests), zero failures

## Task Commits

Each task was committed atomically:

1. **Task 1: End-to-end tree watch — a descendant's done event wakes the root (tracer)** — `75c0a0d` (test RED) → `5c4e783` (feat GREEN)
2. **Task 2: Port the seven session_tree.jq cases in pure Python** — `556af1c` (test pins) — unexpected GREEN investigated per fail-fast rule 1, see TDD Gate Compliance
3. **Task 3: Re-resolution cadence, stated degradation, payload order** — `1e48a82` (feat + pins) — unexpected GREEN on the re-resolution pin, see TDD Gate Compliance

**Plan metadata:** the docs commit containing this SUMMARY follows immediately (docs(10-03): complete tree watch coverage plan)

## Files Created/Modified

- `tests/test_tree_watch.py` (created) — 16 tests: the tracer + isolation pair, the seven ported jq cases, the level cap, cycle termination, re-resolution, three degradation/coverage cases, and the payload-order pin
- `plugin/watcher.py` — `TREE_MAX_LEVELS`/`TREE_MAX_AGE_MS`/`TREE_REFRESH_EVENTS`; `resolve_tree`, `_fetch_session_index`, `_resolve_tree_members`, `_refresh_tree_members`, `_attach_tree`; `_run_core` → tree wrapper over the renamed `_run_watch`; membership filter, `session.created` refresh + `continue`, reconnect refresh; `--tree` CLI flag; registry `tree` flag; `_build_payload` appends `tree` last
- `plugin/tools.py` — `watch_session(tree=...)` per-call opt-in, `--tree` between `--watch-id` and `--until`, armed `tree` echo, herdr rejection, docstring
- `plugin/schemas.py` — `WATCH_SESSION_SCHEMA.properties.tree`
- `tests/test_watcher.py` — `_FakeWatcherClient`/`_mock_watcher` gained `sessions`/`sessions_fn`/`sessions_exc` routing on the exact `/session` path (checked before the `/form` and `/session/<id>` branches) with a `session_list_attempts` counter; two new tool-level tests

## Decisions Made

- See frontmatter `key-decisions` — wrapper split over 22 return paths, T-10-12 validation gate on the tree state, degraded-initial coverage, first-pass-is-the-arm-scan, creation-event `continue`, in-stream-only `fired_session_id`, and the two pin commits.

## Deviations from Plan

### Auto-fixed Issues

**1. [TDD deviation - unexpected GREEN] Task 2's ported cases passed before any new production code**
- **Found during:** Task 2 (RED phase)
- **Issue:** All nine new tests passed immediately — `resolve_tree` already satisfied every assertion.
- **Investigation (tdd.md fail-fast rule 1):** the plan's Task 1 `<implementation>` already required porting the `scripts/session_tree.jq` semantics into `resolve_tree` (12-level BFS, root exclusion, age filter, cycle termination, id validation), and that port shipped in `feat(10-03)` `5c4e783`. Task 2 therefore pins already-delivered behaviour — there was no unimplemented behaviour left to fail on, so no genuine RED was reachable.
- **Fix:** No RED evidence fabricated (the classifier would correctly return `unexpected_green`). Mutation-checked the pins to prove they are not vacuous: `TREE_MAX_LEVELS` 12 → 12 members vs 20 → 13 members (the cap assertion has teeth); `max_age_ms=150_000` drops a 180s-old descendant (the age assertion has teeth); the parentID cycle terminates even with `TREE_MAX_LEVELS=10_000`, proving termination comes from the `seen` guard consulted before the frontier extends rather than the cap masking an infinite loop. Committed as regression pins (`556af1c`).
- **Committed in:** 556af1c

**2. [TDD deviation - unexpected GREEN] Task 3's re-resolution pin passed on first run**
- **Found during:** Task 3 (RED phase)
- **Issue:** `test_tree_reresolves_on_session_created` passed immediately — the `session.created` refresh shipped in Task 1's GREEN.
- **Investigation (tdd.md fail-fast rule 1):** the refresh call itself is Task 1 work; Task 3's genuinely new code is the reconnect cadence (one refresh per SSE reconnect before `_iter_sse` is re-entered) and the creation-event `continue`. No genuine RED was reachable for the pin.
- **Fix:** No RED evidence fabricated. Mutation-checked the pin: disabling the `session.created` refresh in `_run_watch` turns `test_tree_reresolves_on_session_created` red (exit 2 instead of 0 — the new child is filtered out of the membership set); restoring the file returns 16/16 green and a byte-exact `watcher.py`. The two cadence changes are new in this task and are covered by the same pin plus the `session_list_attempts == 2` assertion. Committed with the implementation (`1e48a82`).
- **Committed in:** 1e48a82

---

**Total deviations:** 2 (both TDD-discipline deviations handled per the canonical fail-fast rule; no production behaviour added beyond the plan's three tasks)
**Impact on plan:** None of the two required fabricated RED evidence or scope creep. Both pins were mutation-verified to have teeth.

## TDD Gate Compliance

- **Task 1 (tracer, tdd=true):** RED `75c0a0d` — evidence `.gsd/tdd-evidence/10-03/red-task1.{json,xml}`, classifier verdict **RED_EVIDENCE_OK** (reason `target_test_failed`); semantic assessment PASS: both target tests executed and failed on the planned assertions (`armed.get("tree") is None` — no `tree` key in the armed return; `assert None is False` — the same missing key), i.e. feature-not-yet-implemented RED, not a collection/fixture fault. GREEN `5c4e783`. **Tracer feedback gate:** auto mode active (`workflow.auto_advance: true`, `mode: yolo`) + automated-only verify → re-ran `<verify>` end-to-end → 2 passed, then the full suite 154 passed/14 skipped → "⚡ Tracer verified end-to-end — expanding" (no checkpoint).
- **Task 2 (tdd=true):** unexpected GREEN at RED — see Deviations #1. Investigated per fail-fast rule 1, mutation-verified, committed as pins (`556af1c`). Plan verify `pytest tests/test_tree_watch.py -x -q` → 11 passed at Task 2 close, 16 at Task 3 close; zero skips.
- **Task 3 (tdd=true):** unexpected GREEN on the re-resolution pin — see Deviations #2. All three plan verify commands passed: `tests/test_tree_watch.py -k "tree_"` → 16 passed (≥7 required); `tests/test_watcher.py -k "tree"` → 2 passed (≥2 required); `tests/ -q` → 170 passed / 14 skipped, zero failed/error, no "no tests ran".
- **Gate commit verification:** `git log --grep "^test\(10-03\)"` → 75c0a0d, 556af1c; `--grep "^feat\(10-03\)"` → 5c4e783, 1e48a82. Every GREEN descends from a RED of this plan (Tasks 2-3 pins follow Task 1's RED→GREEN pair within the plan). No violation.

## Issues Encountered

- The `edit` tool rejected two snake_case parameter pairs (`old_string`/`new_string`); retried with camelCase each time — cosmetic, no impact on the committed tree.
- `test_tree_payload_after_ten_contractual_keys` initially failed because both arms in the test shared the default `watch-ses_root` watch_id: the second arm's cursor covered the first arm's done frame (same `created`) and skipped it, producing a timeout. Fixed by giving each arm a distinct `watch_id` (`watch-order-tree` / `watch-order-plain`) — a test-harness issue, not a production defect.
- The five Task 3 tests initially raised `KeyError: 'command'` because `_probe_session_exists` was not stubbed, so `watch_session` performed a real HTTP probe and returned an error envelope. Fixed by adding the same `monkeypatch.setattr(tools, "_probe_session_exists", lambda sid: "inconclusive")` stub the existing watcher tests use.

## Known Stubs

None — no hardcoded empty values, placeholder text, or unwired components were introduced. `scripts/session_tree.jq`, `scripts/form_sweep.sh` and `tests/test_session_tree_jq.py` are deliberately untouched (10-04 owns their deletion); this plan ports their semantics and deletes nothing.

## User Setup Required

None — no external service configuration required, no new environment variables. (The live tree-wake check routed via coverage D7 uses the existing `HERMES_OPENCODE_LIVE=1` opt-in when a verifier runs it.)

## Next Phase Readiness

- **10-04 (form/permission sweep over members)** can consume the membership set directly: `resolve_tree` is pure and `_refresh_tree_members` keeps it current; the plan's own boundary forbids adding the sweep here, so the hook point is the `watched` set plus `tree_state`.
- **10-05 (staleness poller)** and **10-06 (`gate` field)** build on `tree_state`/`tree_state["coverage"]` — the coverage vocabulary is exactly two values and is asserted in tests, so a third value would be a contract change.
- **10-08 (docs contract)** must document the `tree` parameter, the additive `tree` payload object, and the `--tree` flag; `plugin/README.md` is still pre-tree until then.
- **Assumption (D-05)** — "no children route exists; the session-list scan IS the mechanism" — is load-bearing for this plan and was verified live during research (E-14/E-05). Coverage D7 routes the remaining live end-to-end confirmation to a verifier.

## Self-Check

- All 5 files exist and are committed: `tests/test_tree_watch.py` (created), `plugin/watcher.py`, `plugin/tools.py`, `plugin/schemas.py`, `tests/test_watcher.py`. `git status --short` is clean except the intentionally dirty, never-staged parallel-session paths (`.planning/config.json`, `.planning/state.json`, `.planning/config.json.bak-*`, `.planning/research/.cache/`).
- Commits `75c0a0d`, `5c4e783`, `556af1c`, `1e48a82` all exist and are ancestors of HEAD (verified with `git merge-base --is-ancestor`); `git rev-list --count 74f7ddf..HEAD` = 4, matching frontmatter `actuals.commits`.
- Plan verify commands re-run at SUMMARY time: `tests/test_tree_watch.py` 16 passed / 0 skipped; `tests/` 170 passed / 14 skipped, zero failed/error.
- Tracked-source check: `git ls-files -- plugin/watcher.py plugin/tools.py plugin/schemas.py tests/test_watcher.py scripts/session_tree.jq tests/test_session_tree_jq.py` is non-empty for each; `tests/test_tree_watch.py` is the one new file. No gitignored install/runtime mirror path is referenced (tests import the repo `plugin/` first).
- Tool count: 12 `ctx.register_tool` blocks, no tree-named tool in `plugin/__init__.py`; exit codes asserted in the new tests are only 0 and 2.

## Self-Check: PASSED

---
*Phase: 10-watch-lifecycle-ops*
*Completed: 2026-12-09*