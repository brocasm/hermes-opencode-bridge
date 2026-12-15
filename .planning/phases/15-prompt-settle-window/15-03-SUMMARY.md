---
phase: 15-prompt-settle-window
plan: 03
subsystem: hermes-opencode-bridge plugin (herdr tool path)
tags: [prompt-session, fresh-children, read-only, tdd, wake-16-18]
requires: [15-02]
provides:
  - "pure _fresh_children(sessions, session_id) classifier in plugin/tools.py (parentID match, falsy-outcome freshness, {id,agent,title} items, created-desc + id-desc tiebreak, bare-list/{data:[...]} unwrap)"
  - "exactly ONE post-settle GET /session scan in prompt_session via _client.build_client() (runtime service.json Basic auth)"
  - "fresh_children: [{id, agent, title}] array-always newest-first when found; child_enumeration \"inconclusive\" on zero/failure/no-session — never an error, never \"no delegation\", settle fields untouched"
  - "D-07 read-only request-log proof: 1 herdr agent prompt, N agent get, 1 GET /session, zero POSTs/form/permission"
affects: [plugin/tools.py, tests/test_prompt_session.py]
tech-stack:
  added: []
  patterns: [pure-classifier-no-watcher-import (D-06), degrade-to-inconclusive-never-fabricate (D-05), single-scan-outside-settle-loop (D-05), offline-fake-http-recorder (D-07)]
key-files:
  created: [.gsd/tdd-evidence/15-03/t1-RED.txt, .gsd/tdd-evidence/15-03/t2-GREEN.txt, .gsd/tdd-evidence/15-03/t3-RED.txt, .gsd/tdd-evidence/15-03/t3-GREEN.txt]
  modified: [plugin/tools.py, tests/test_prompt_session.py]
decisions:
  - "fresh_children is ALWAYS an array (single child = one-element array), superseding the SPEC edge-row 'single child -> object' variant per D-05 planner discretion — pinned by test_single_fresh_child_is_still_an_array"
  - "sort by (created, id) descending; created is sort-only (non-numeric/bool -> 0) and never appears in output items (exactly id/agent/title keys)"
  - "no resolvable session id (caller none + no observed agent_session) -> child_enumeration inconclusive with ZERO HTTP requests (never fabricate a scan)"
  - "autouse _http_offline fixture installs an empty-session FakeHttp for EVERY test in the file so the new scan never touches a real server; tests that pin scan behaviour install their own FakeHttp on top"
metrics:
  duration: ~14 minutes
  completed: 2026-12-15
status: complete
actuals:
  tokens: 5649  # chars/4 over the realized diff (22596 diff chars, ledger d0765ac..fc8c4e2)
  tasks: 3
  commits: 3   # MEASURED: git rev-list --count d0765ac..HEAD
commits: 3
plan_head_before: d0765ac697d5b3e392c7f43ee6ecdb01cc77b7d3
plan_head_after: fc8c4e2f9da12f5ee6b7f044b3ba61334c7994af
---

# Phase 15 Plan 03: Fresh-Child Enumeration & Read-Only Request Log Summary

**One-liner:** After the bounded settle window resolves, `prompt_session` now performs exactly ONE read-only `GET /session` scan (via `_client.build_client()`) and best-effort reports fresh children (`parentID` match, falsy `outcome`) as `fresh_children: [{id, agent, title}]` newest-first — degrading absence/failure/no-session to `child_enumeration: "inconclusive"` without ever raising or fabricating "no delegation" — with a request-log test proving the whole flow issues one prompt, only reads, one scan and zero POSTs (WAKE-16/18, D-05/D-06/D-07).

## What Was Built

- **`plugin/tools.py`**
  - `_fresh_children(sessions, session_id)` — module-private PURE helper beside `prompt_session` (D-06: watcher algorithm referenced, module NEVER imported). Unwraps bare list or `{"data": [...]}`; `[]` on unusable input or falsy `session_id`. An entry qualifies iff dict, `parentID` str == `session_id`, `outcome` falsy, `id` non-empty str, and not the parent itself. Items carry exactly `{id, agent, title}`; sorted by `(created, id)` descending (created sort-only, non-numeric/bool → 0, never in output). Single child stays a one-element array (D-05 array-always).
  - `prompt_session` — after the settle loop (both settled and timeout paths) and before serialization: effective session id = caller value or backfilled `observed_session_id`. No id → `child_enumeration: "inconclusive"` with NO HTTP request. Else exactly one `with _client.build_client() as c: resp = c.get("/session"); resp.raise_for_status()` wrapped in a top-level `except Exception` → `fresh = None`, never raise, never retry. Non-empty fresh → `fresh_children` (no `child_enumeration`); else → `child_enumeration: "inconclusive"` (no `fresh_children`). `settled`/`reason`/all settle fields untouched (T-15-10).
- **`tests/test_prompt_session.py`** — `FakeResponse`/`FakeHttp` offline recorders (`get_paths`, `posts`, optional shared `events` log, configurable `/session` payload or `raise_on_get`), `_install_http` monkeypatching `tools._client.build_client`, autouse `_http_offline` fixture (empty session list for every test), FakeHerdr additive `events` parameter, + 11 named tests:
  - Task 1 (7): `test_fresh_children_newest_first_and_shape`, `test_single_fresh_child_is_still_an_array`, `test_no_fresh_child_is_inconclusive`, `test_child_scan_failure_is_inconclusive`, `test_fresh_children_filters_outcome_and_parent_mismatch`, `test_child_scan_supports_bare_list_and_data_wrapper`, `test_child_scan_failure_does_not_affect_settled`.
  - Task 3 (4): `test_read_only_request_log_settle_window`, `test_child_scan_runs_once_after_settle_loop`, `test_child_scan_uses_backfilled_session_id`, `test_no_session_id_marks_inconclusive_without_scan`.

## TDD Cycle

- **Task 1 RED** (`d47290a`, test-only): 7 failed / 25 passed, exit 1 — every new test failed on the planned assertion (`KeyError: 'child_enumeration'` / missing `fresh_children`), not a collection fault. The 25 existing tests stayed green under the new autouse offline fixture. Evidence: `.gsd/tdd-evidence/15-03/t1-RED.txt`. Valid RED.
- **Task 2 GREEN** (`cdf65ff`): `_fresh_children` + single post-settle scan. Child selection 7 passed; full suite **405 passed / 16 skipped** (398 + 7, exact boundary floor); `_fresh_children` grep = 1. Evidence: `.gsd/tdd-evidence/15-03/t2-GREEN.txt`.
- **Task 3 RED** (`fc8c4e2`, test-only): honest partial RED — `test_read_only_request_log_settle_window` failed substantively (`get_paths == [] != ['/session']`) because its premise (agent_name only, no `agent_session`) collided with the D-05 no-session short-circuit that the same task's test 4 pins; the other 3 pins passed immediately because Task 2 GREEN already implemented scan-after-loop ordering, backfilled-id scanning and the no-session zero-HTTP path. Recorded verbatim in `.gsd/tdd-evidence/15-03/t3-RED.txt` — never fabricated.
- **Task 3 GREEN** (same commit `fc8c4e2`): test-side premise fix only — the request-log fake now exposes `agent_session: {"value": "ses_target"}` so a session id IS resolvable and the log can prove the scan; NO production adjustment was needed (the implementation had no gap). File 36/36 passed; full suite **409 passed / 16 skipped** (exact plan floor). Evidence: `.gsd/tdd-evidence/15-03/t3-GREEN.txt`.
- **REFACTOR:** none needed — the helper mirrors the watcher's defensive unwrap/classifier shape without importing it.

## TDD Gate Compliance

| Gate | Commit | Status |
|------|--------|--------|
| RED `test(15-03)` | d47290a (task 1), fc8c4e2 (task 3) | ✓ present, precedes/accompanies each GREEN |
| GREEN `feat(15-03)` | cdf65ff | ✓ present, descends from its RED |
| REFACTOR | — | not needed |

## Verification Results

- `pytest tests/test_prompt_session.py -x -q` → 36 passed (12 restored + 8 settle + 5 edge + 7 child + 4 read-only), exit 0.
- Full suite → **409 passed, 16 skipped**, 0 failed (floor 409 met exactly; entering floor was 398/16).
- Structural: `grep -c '^def _fresh_children' plugin/tools.py` = 1; schema count 14 (tool count unchanged).
- Scope: `git diff --name-only d0765ac..HEAD` lists exactly `plugin/tools.py`, `tests/test_prompt_session.py` + 4 evidence files; no watcher/client/schema/registration edits; `.planning/config.json` never staged; PM-owned files untouched; no merge/push/PR.

## Threat Dispositions (pinned)

- **T-15-09 (writes/duplicate prompt/gate answer):** `test_read_only_request_log_settle_window` pins 1 prompt (verbatim argv), reads-only herdr log, `get_paths == ["/session"]`, `posts == []`, no `/form`//`/permission` path.
- **T-15-10 (fabricated "no delegation"):** absence/failure/no-session all yield `child_enumeration: "inconclusive"`; `test_no_fresh_child_is_inconclusive`, `test_child_scan_failure_is_inconclusive`, `test_child_scan_failure_does_not_affect_settled`, `test_no_session_id_marks_inconclusive_without_scan` pin it; settle fields never change on scan failure.
- **T-15-11 (malformed payloads / watcher leakage):** `test_fresh_children_filters_outcome_and_parent_mismatch` + `test_child_scan_supports_bare_list_and_data_wrapper` pin defensive unwrap/skip; watcher-import count unchanged from baseline (diff adds 0).
- **T-15-SC:** no dependency added.

## Deviations from Plan

**1. [Rule 1 - Test premise] Task 3 request-log test required a resolvable session id**
- **Found during:** Task 3 RED — the plan's test 1 spec (agent_name only, no `agent_session`) contradicts the D-05 no-session short-circuit that the same task's test 4 mandates: with no session id resolvable the handler correctly issues ZERO HTTP requests, so `get_paths == ['/session']` was unsatisfiable.
- **Fix:** test-side only — FakeHerdr now exposes `agent_session: {"value": "ses_target"}` in that test so the scan runs and the request log proves it. No production code touched; the honest RED (1 failed / 35 passed) is recorded verbatim.
- **Commit:** fc8c4e2

**2. [Rule 2 - Harness] Autouse `_http_offline` fixture added in the Task 1 RED commit**
- The plan's Task 1 acceptance says "do not rename/modify existing tests"; no test was modified — a new autouse fixture was ADDED that installs an empty-session FakeHttp for every test in the file, so the post-GREEN child scan never reaches a real server from the 25 pre-existing tests (offline determinism). Tests pinning scan behaviour install their own FakeHttp on top.

**3. Plan grep gate interpreted against baseline**
- The plan's literal gate `grep -c 'import watcher\|from watcher' plugin/tools.py == 0` cannot hold: tools.py already carried 7 watcher-import matches at baseline (pre-existing watch_session path, out of scope). The D-06 intent — no NEW watcher import in the tool path — is satisfied: count is 7 before and 7 after; the 15-03 diff adds none. Recorded in `.gsd/tdd-evidence/15-03/t2-GREEN.txt`.

**4. Evidence handling** — `.gsd/tdd-evidence/` is tracked (not gitignored) in this repo: no `git add -f` needed (same as 15-01/15-02). Evidence committed with explicit pathspecs alongside task commits.

**5. State updates** — per orchestrator directive (upstream `gsd_run query state.*` bug, `.planning/bugs/2026-12-08-upstream-gsd-core-progress-derivation.md`), ROADMAP.md plan checkbox + Plans count and STATE.md `stopped_at`/`last_activity_desc` were updated by direct edit; no `state.*` verbs ran.

## Hand-off for 15-04

Docs plan: README/root README/COVERAGE updates for the `fresh_children`/`child_enumeration` contract (array-always, newest-first, inconclusive semantics, no-session zero-HTTP), residual-race wording (already pinned in the response note by 15-02), herdr-only contract test, and final gates (tool count 14, suite floor 409/16). The response `note` already documents the residual race; docs must not claim "no delegation" certainty.

## Self-Check: PASSED

- plugin/tools.py, tests/test_prompt_session.py — FOUND (modified)
- d47290a, cdf65ff, fc8c4e2 — all ancestors of HEAD (git log verified)
- Suite 409/16 measured post-commit; working tree clean at SUMMARY write
