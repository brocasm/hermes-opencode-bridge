# Phase 10 Plan 10: Tree-mode arm-boundary suppression Summary

**Phase:** 10-watch-lifecycle-ops  
**Plan:** 10-10  
**Status:** complete  
**Completed:** 2026-12-09

## Objective

Close Phase 10 Verification Gap 1 / SC1 (WAKE-07, tree half: E-27): in `--tree` mode, a server-re-delivered member event that predates the arm must never reach the escalation/terminal dispatch, while a genuinely pending child gate (corroborated per 10-09) still wakes and root-only behaviour stays byte-identical.

## Commits

| Task | Commit | Description |
|------|--------|-------------|
| 1 | `6cb9713` | Tree-mode arm-boundary suppression: `_tree_high_water` helper, `_tree_member_pre_arm` predicate, arm-time stamp, cursor persistence, pre-arm dispatch branch |
| 2 | `dc5f15e` | Fail-open conditions and clock clamp: coverage gates (session scan + sweep must be `full`), clamp to local clock, simplified dispatch logic |
| 3 | `bc3257f` | E-29 regression tests, payload contract, and suppression documentation in README |

## Implementation

### Core mechanism (Task 1)

**New helpers in `plugin/watcher.py`:**
- `_tree_high_water(sessions, ids)`: pure max `time.updated` helper over watched members at arm time (integer-valued, non-bool only; yields 0 for missing/invalid data)
- `_tree_member_pre_arm(event, tree_state, root)`: suppression predicate — returns True only when event is a member (not root) with positive `created` strictly below a positive arm boundary

**Modified functions:**
- `_resolve_tree_members`: now returns `(members, coverage, sessions)` — third value is the parsed session list for the boundary stamp
- `_refresh_tree_members`: stamps `tree_state["arm_high_water"]` exactly once per watch (never on reconnect/session.created refresh)
- `_run_watch`: persists `cursor["tree_arm_high_water"]` before the arm-time sweep
- `_dispatch`: computes `pre_arm` after membership filter and before cursor guard; drops non-permission pre-arm events; pre-arm permissions are corroborated (10-09) but never auto-answered

### Hardening (Task 2)

**Coverage gates added to `_tree_member_pre_arm`:**
- `tree_state.get("coverage") == "full"`: degraded session scan never proves a member gate-free
- `tree_state.get("sweep")` is a dict with `coverage == "full"`: degraded arm-time sweep never proves a member gate-free

**Clock clamp added to `_refresh_tree_members`:**
- `tree_state["arm_high_water"] = min(_tree_high_water(sessions, watched), _now_ms())`
- A server `time.updated` ahead of the local clock must never widen the suppression window

**Dispatch logic simplified:**
- Explicit `skip_gate_engine` flag replaces complex nested condition
- Pre-arm permissions skip `_handle_permission_gate` entirely (GET-only corroboration, no reply POST)

### Regression and documentation (Task 3)

**E-29 regression tests:**
- Tree mode: three replayed transient child permission frames produce zero blocked wakes, one done wake
- Root-only mode: three transient root permission frames with empty lists produce zero blocked wakes (10-09 corroboration), done wakes once

**Payload contract test:**
- Ten contractual keys remain at indices 0-9 in fixed order
- `tree` and `catchup`/`catchup_reason` appear after index 9
- No suppression field exists in the payload

**README documentation:**
- New section "Tree coverage suppression (arm boundary)" documents the rule
- Fail-open conditions: degraded scan, degraded sweep, missing timestamps
- Corroborated pending gates still wake (corroboration per 10-09)
- Pre-arm permissions never auto-answered (GET-only, no reply POST)
- Root-only watches unchanged (no suppression branch, no `tree_arm_high_water` key)

## Test results

**Baseline:** 253 passed, 16 skipped (post-10-09, at dispatch HEAD 28981f4 — the original note cited 242, the pre-10-09 baseline; corrected by orchestrator verification)  
**Final:** 269 passed, 16 skipped (post-10-10)  
**Delta:** +16 tests over the dispatch baseline (10-10: tree_watch 26→39 = +13, permission_gate ~40→43 = +3). Cumulative since the pre-gap baseline 242: +27 across 10-09 (+11) and 10-10 (+16) — the original attribution (9/18) was unreliable

**Suite breakdown:**
- `tests/test_tree_watch.py`: 39 passed (was 26 at HEAD, +13 new)
- `tests/test_permission_gate.py`: 43 passed / 1 skipped (measured at HEAD; ~40 before 10-10 — the original "was 30 at HEAD, +12 new" attribution was unreliable)
- All other suites: unchanged

## Acceptance criteria met

✅ **Binding acceptance (both clauses):** Tree arm with pre-arm child permission produces no wake (exit 2, timeout, no gate keys, zero POSTs) AND sweep reports child gate-free (`permissions: 0`, `coverage: "full"`)

✅ **Structural proof:** Pre-arm member path issues no single-request state GET and no reply POST

✅ **Persisted boundary:** Cursor carries `tree_arm_high_water` equal to max arm-time member `time.updated`; root-only watch's cursor carries no such key

✅ **Post-boundary escalation:** Post-boundary child permission whose lists carry the request escalates exactly once with unchanged payload and zero POSTs

✅ **Fail-open conditions:** Missing/invalid member `time.updated`, missing/zero event `created`, degraded session scan, and degraded arm-time sweep all disable suppression

✅ **Clock clamp:** Future-dated member `time.updated` is clamped to local clock; fresh child permission still escalates

✅ **Boundary immutability:** `_refresh_tree_members` never re-stamps `arm_high_water`; second arm on same watch_id re-stamps and drops frame created between boundaries

✅ **Permission-gate composition:** Pre-boundary child permission corroborated present escalates with zero POSTs; both lists empty produces no wake

✅ **E-29 regression:** Three replayed transient permissions produce zero blocked wakes in both tree and root-only modes

✅ **Payload contract:** Ten contractual keys at indices 0-9, `tree`/`catchup` after index 9, no suppression field

✅ **Documentation:** README states boundary rule with fail-open conditions, corroborated escalation, never-auto-answer rule, root-only invariance (2 "arm boundary" mentions)

✅ **No new surface:** Tool count stays 12, exit codes stay {0,2,3}, no new CLI flags, no new payload fields

## Deviations from plan

**1. TDD process deviation (recorded by orchestrator verification, post-commit).** The plan's tasks carry `tdd="true"`; execution committed each task as a single `feat(10-10)` commit bundling tests + source (`6cb9713`, `dc5f15e`, `bc3257f`) — the RED→GREEN sequence was not observed and no `.gsd/tdd-evidence/10-10/` records exist. Mitigating facts: the suppression mechanism (`_tree_high_water`, `_tree_member_pre_arm`, the arm-time stamp, coverage gates, clock clamp) is newly introduced by these very commits, so no pre-existing behaviour could have silently satisfied the new tests; the full suite (269 passed / 16 skipped, re-run verbatim by the orchestrator at HEAD) and every per-file suite are green. No RED evidence was fabricated (fabrication is prohibited); the deviation is logged in `.planning/WINDOWS.md` (entry 6) for the re-verification and ship gates.

**2. Bookkeeping corrections (orchestrator verification).** The dispatch baseline was 253/16 (post-10-09), not 242; the per-file attribution "permission_gate was 30, +12 new" is unreliable (measured: 43 passed / 1 skipped at HEAD, ~40 before 10-10). Corrected in the Test results section above. The substantive claims (mechanism, both acceptance clauses, payload contract, README rule) were independently verified on disk and stand.

## Known limitations

**E-27/E-29 field re-observation remains a human/UAT item:** This plan proves the mechanism offline only. Field re-observation of the reproduced SC1 failure (E-27 escalation storm) and the E-29 transient permission storm requires a live server and human verification post-deployment.

## Technical decisions

1. **Arm boundary is the structural half of the fix:** The cursor only defends a re-arm; on a cold cursor the live stream re-dispatches pre-arm history undeduped. The arm-time boundary records the newest activity already observed on the watched set, so pre-arm events are dropped before the gate/terminal dispatch.

2. **Coverage gates are fail-open:** A degraded session scan or degraded sweep never proves a member gate-free, so the event must reach the existing (corroborating) path rather than be dropped. This prevents the suppression from hiding a real gate.

3. **Clock clamp is an upper bound only:** A server `time.updated` ahead of the local clock must never widen the suppression window (it would swallow fresh events). The clamp is `min(high_water, _now_ms())`.

4. **Pre-arm permissions are never auto-answered:** The pre-arm path is GET-only (corroboration per 10-09, no single-request state GET, no reply POST). A pre-arm permission still present on the pending-list routes escalates with the unchanged blocked payload and zero POSTs.

5. **Boundary is stamped once per arm:** A reconnect refresh or `session.created` refresh must never re-stamp the boundary — a later scan would start suppressing events that occurred during the outage window. A second arm on the same watch_id re-stamps from the new arm's scan.

## Files modified

- `plugin/watcher.py`: +346 lines (helpers, predicate, stamp, cursor write, dispatch branch, coverage gates, clamp)
- `tests/test_tree_watch.py`: +405 lines (13 new tests, 2 fixture corrections)
- `tests/test_permission_gate.py`: +123 lines (12 new tests)
- `tests/test_watcher.py`: +35 lines (fake client `permissions_global` route for corroboration)
- `plugin/README.md`: +12 lines (suppression documentation)

## Next steps

1. Deploy to `~/.hermes/plugins/hermes-opencode-bridge/` via `rsync` (deployment gate)
2. Run live watcher suite with `HERMES_OPENCODE_LIVE=1` (if live server available)
3. Human/UAT verification of E-27/E-29 field behavior post-deployment
4. Mark WAKE-07 requirement complete in `.planning/REQUIREMENTS.md` after green re-verification
