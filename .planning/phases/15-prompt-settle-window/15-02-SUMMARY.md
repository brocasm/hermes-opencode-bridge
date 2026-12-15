---
phase: 15-prompt-settle-window
plan: 02
subsystem: hermes-opencode-bridge plugin (herdr tool path)
tags: [prompt-session, settle-window, tdd, wake-14-15-17]
requires: [15-01]
provides:
  - "bounded settle window in prompt_session (deadline-bounded herdr agent get polling, strict > seq comparison)"
  - "settle_timeout_ms bool-first validation before any herdr call (default 3000)"
  - "additive response fields state_change_seq_after / agent_status / settled (+ reason on timeout)"
  - "session_id additive backfill from observed agent_session (never overwrites caller value)"
affects: [plugin/tools.py, plugin/schemas.py, tests/test_prompt_session.py]
tech-stack:
  added: []
  patterns: [deadline-poll-mirrors-launch-session (D-02), bool-first-validation (IN-01), additive-response-evolution (D-03), degradation-never-raise (D-04)]
key-files:
  created: [.gsd/tdd-evidence/15-02/t1-RED.txt, .gsd/tdd-evidence/15-02/t2-GREEN.txt, .gsd/tdd-evidence/15-02/t3-RED.txt, .gsd/tdd-evidence/15-02/t3-GREEN.txt]
  modified: [plugin/tools.py, plugin/schemas.py, tests/test_prompt_session.py]
decisions:
  - "Settle loop mirrors launch_session's deadline shape at 250 ms interval / configurable bound; deadline checked before sleeping, sleep clamped to remaining time (T-15-05)"
  - "before None (failed pre-prompt get) can never settle — resolves to timeout shape, never raises (Pitfall 2, D-04)"
  - "session_id backfilled from observed agent_session ONLY when caller supplied none (T-15-08, Open Question 2)"
  - "note wording pins residual race + re-enumerate + not prompt-specific causality on both paths (WAKE-19, Open Question 1)"
metrics:
  duration: ~8 minutes
  completed: 2026-12-15
status: complete
actuals:
  tokens: 6883  # chars/4 over the realized diff (27531 diff chars, ledger 756504c..4fd3c68)
  tasks: 3
  commits: 4
commits: 4
plan_head_before: 756504c1151f6c01873abe56ba6fa07fe416e965
plan_head_after: 4fd3c68
---

# Phase 15 Plan 02: Bounded Settle Window Summary

**One-liner:** `prompt_session` now returns only after the dispatch is observable — a deadline-bounded 250 ms `herdr agent get` poll until `state_change_seq` strictly exceeds the pre-prompt value (default 3000 ms bound, caller-tunable `settle_timeout_ms`), with additive `settled`/`state_change_seq_after`/`agent_status` fields, timeout degradation that never raises, session_id backfill, and a residual-race note (WAKE-14/15/17, D-02/D-03/D-04).

## What Was Built

- **`plugin/tools.py`** — `prompt_session` extended additively on the restored 15-01 base:
  - `settle_timeout_ms` bool-first positive-int validation (`isinstance(v, bool) or not isinstance(v, int) or v < 1` → structured error) placed BEFORE `shutil.which("herdr")` and any RPC (D-02, SPEC unclassified-1, T-15-07); explicit `None` resolves to the 3000 default.
  - Pre-prompt snapshot now also captures `observed_session_id = _session_id_from_agent(gagent)` (additive capture; backfill applied in Task 3).
  - Bounded settle loop after the single prompt: `settle_deadline = time.time() + settle_timeout_ms/1000`; each tick runs `_herdr_result(["herdr","agent","get",target])` only (T-15-06: no write path), tracks `last_seq`/`last_status`, sets `settled` only on `before is not None and isinstance(gseq, int) and not bool and gseq > before` (strict `>`, SPEC adjacency); per-poll exceptions swallowed → timeout path (D-04, SPEC unclassified-2); deadline checked before sleeping and sleep clamped to `min(0.25, remaining)` (T-15-05, WAKE-17 bound).
  - Response keeps all 7 installed keys and adds `state_change_seq_after` (last observed, even on timeout), `agent_status`, `settled`; timeout adds `reason: "settle_timeout"` (D-03/D-04, WAKE-15).
  - `session_id` backfill: `session_id or observed_session_id` — caller value never overwritten (T-15-08, Open Question 2); observed session also refreshed from settle polls when not yet known.
  - `note` rewritten to pin: residual race (a child may still appear after the window; callers must re-enumerate before re-prompting) and observability-only causality (any agent activity bumps `state_change_seq`, so settling is not prompt-specific causality) — WAKE-19, Open Question 1.
- **`plugin/schemas.py`** — `PROMPT_SESSION_SCHEMA` gains `settle_timeout_ms` `{"type": "integer", "default": 3000, ...}` and the description documents the settle window, residual race and causality caveat; existing properties and `required: ["prompt"]` unchanged (D-02/D-03 additive).
- **`tests/test_prompt_session.py`** — FakeHerdr extended additively (`post_get_seq` per-call snapshots, `post_get_rc` failure mode, `get_agent_session` typed pre-prompt session, default post-prompt bump = dispatch observable on first poll) + 13 new named tests:
  - Task 1 (8): `test_settle_success_seq_advances`, `test_settle_timeout_never_bumps`, `test_settle_response_fields_both_paths`, `test_settle_adjacency_seq_equal_is_not_settled`, `test_settle_timeout_validation_rejects_invalid_values_before_herdr`, `test_settle_schema_exposes_default_3000`, `test_settle_elapsed_within_bound`, `test_settle_poll_count_bounded_by_deadline`.
  - Task 3 (5): `test_settle_before_none_never_settles`, `test_settle_get_failure_mid_poll_takes_timeout_path`, `test_session_id_backfilled_from_agent_get`, `test_caller_session_id_never_overwritten`, `test_note_documents_residual_race_and_observability_causality`.

## TDD Cycle

- **Task 1 RED** (`03da79b`, test-only): 8 failed / 12 deselected, exit 1 — every named test executed and failed on the planned assertion (`KeyError: 'settled'`, missing schema property, validation accepting invalid values with herdr invocations recorded), not an import/collection fault. Evidence: `.gsd/tdd-evidence/15-02/t1-RED.txt`. Valid RED.
- **Task 2 GREEN** (`6fcd1f7`): settle loop + validation + additive fields + schema property. Settle selection 8 passed; full suite **393 passed / 16 skipped** (385 + 8, exact boundary floor); schema grep ≥ 1; tool count 14. Evidence: `.gsd/tdd-evidence/15-02/t2-GREEN.txt`.
- **Task 3 RED** (`70e16d7`, test-only): honest partial RED — `test_session_id_backfilled_from_agent_get` failed substantively (`None != 'ses_observed'`), authorizing the fix; the other 4 pins passed immediately because Task 2 GREEN already implemented before-None degradation, poll-failure timeout path, caller-value preservation and the pinned note wording (the plan's Task 2 steps 3-4 mandated them). Recorded verbatim in `.gsd/tdd-evidence/15-02/t3-RED.txt` — never fabricated.
- **Task 3 GREEN** (`4fd3c68`): narrow fix — backfill `session_id` from observed `agent_session` (pre-prompt get + settle polls) only when the caller supplied none. File 25/25 passed; full suite **398 passed / 16 skipped** (exact plan floor). Evidence: `.gsd/tdd-evidence/15-02/t3-GREEN.txt`.
- **REFACTOR:** none needed — implementation mirrors the established launch_session deadline shape.

## TDD Gate Compliance

| Gate | Commit | Status |
|------|--------|--------|
| RED `test(15-02)` | 03da79b (task 1), 70e16d7 (task 3) | ✓ present, precedes each GREEN |
| GREEN `feat(15-02)` / `fix(15-02)` | 6fcd1f7, 4fd3c68 | ✓ present, descend from their REDs |
| REFACTOR | — | not needed |

## Verification Results

- `pytest tests/test_prompt_session.py -x -q` → 25 passed (12 restored + 8 settle + 5 edge), exit 0.
- Full suite → **398 passed, 16 skipped**, 0 failed (floor 398 met exactly).
- Structural: `grep -c settle_timeout_ms plugin/schemas.py` = 2; tool count grep = 14.
- Scope: `git diff --name-only 756504c..HEAD` lists exactly `plugin/tools.py`, `plugin/schemas.py`, `tests/test_prompt_session.py` + 4 evidence files; no watcher import, no REST/GET-session code, no launch/watch/answer edits; `.planning/config.json` never staged; PM-owned files untouched.

## Open Question Dispositions (pinned)

1. **seq causality (OQ-1):** settled = dispatch observability only; any agent activity bumps `state_change_seq` — pinned by `test_note_documents_residual_race_and_observability_causality` ("not prompt-specific" wording, both paths).
2. **session_id backfill (OQ-2):** additive backfill from observed `agent_session` when caller supplied none; caller value never overwritten — pinned by `test_session_id_backfilled_from_agent_get` + `test_caller_session_id_never_overwritten`.

## Deviations from Plan

**1. [Rule 1 - Bug] Restored exact-set contract tests updated additively in the Task 2 GREEN commit**
- **Found during:** Task 2 — the settle fields are additive by mandate (D-03), but `test_schema_declares_prompt_session_contract` (exact 3-property set) and `test_success_response_contract_keys` (exact 7-key set, `get_calls == 1`) pinned the pre-settle shapes and would fail against any correct GREEN.
- **Fix:** assertions relaxed to supersets (installed keys ⊆ payload; properties include `settle_timeout_ms`; first get still precedes the prompt). Two restored tests also received a small explicit `settle_timeout_ms` (500/100) to keep the suite fast and deterministic now that the settle loop runs by default.
- **Files modified:** tests/test_prompt_session.py (Task 2 commit pathspec extended accordingly)
- **Commit:** 6fcd1f7

**2. [Rule 1 - Bug] Task 3 honest partial RED**
- 4 of 5 Task-3 pins passed at RED because Task 2 already implemented their semantics (plan Task 2 steps 3-4); only the backfill test failed. The RED evidence records this explicitly; the single substantive failure authorized the narrow GREEN fix. Not a gate violation — the plan's Task 3 is a RED→GREEN pin task ("adjust narrowly if any fails").

**3. Evidence handling** — `.gsd/tdd-evidence/` is tracked (not gitignored) in this repo: no `git add -f` needed (same as 15-01). Evidence committed with explicit pathspecs alongside task commits.

**4. State updates** — per orchestrator directive (upstream `gsd_run query state.*` bug, `.planning/bugs/2026-12-08-upstream-gsd-core-progress-derivation.md`), ROADMAP.md plan checkbox + progress line and STATE.md `stopped_at`/`last_activity_desc` were updated by direct edit; no `state.*` verbs ran.

## Threat Flags

None beyond the plan's threat register — T-15-05 (deadline bound, elapsed/poll-count tests), T-15-06 (loop is `agent get` only, single-prompt assertions), T-15-07 (bool-first validation, zero-invocation test), T-15-08 (never-overwrite test) all mitigated and pinned; T-15-SC holds (zero new dependencies).

## Hand-off for 15-03

The settle loop is live and the response builder is the seam for the child scan: add ONE `GET /session` scan OUTSIDE the loop via `_client.build_client()` (D-05), classify fresh children with a pure single-level `parentID` + falsy-`outcome` helper in tools.py (D-06, no watcher import), degrade scan failure/zero-children to `child_enumeration: "inconclusive"` (never "no delegation"), and land the D-07 read-only request-log test (`fake.posts == []`, exactly 1 prompt). The FakeHerdr post-prompt harness is stable for extension. Tool count stays 14; suite floor entering 15-03 is 398 passed / 16 skipped.

## Self-Check: PASSED

- plugin/tools.py, plugin/schemas.py, tests/test_prompt_session.py — FOUND (modified)
- 03da79b, 6fcd1f7, 70e16d7, 4fd3c68 — all ancestors of HEAD (git log verified)
- Suite 398/16 measured post-commit; working tree clean at SUMMARY write