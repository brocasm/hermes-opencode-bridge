---
phase: 15-prompt-settle-window
plan: 01
subsystem: hermes-opencode-bridge plugin (herdr tool path)
tags: [prompt-session, tdd, drift-remediation, wake-14..19]
requires: []
provides:
  - "repo-restored prompt_session tool (verbatim installed contract) registered as the 14th tool"
  - "FakeHerdr offline invocation-recorder harness extended by plans 15-02/15-03"
affects: [plugin/tools.py, plugin/schemas.py, plugin/__init__.py, tests/test_install.py]
tech-stack:
  added: []
  patterns: [verbatim-port-then-evolve (D-01), validation-before-herdr-call (IN-01), argv passthrough (D-07)]
key-files:
  created: [tests/test_prompt_session.py, .gsd/tdd-evidence/15-01/t1-RED.txt, .gsd/tdd-evidence/15-01/t2-GREEN.txt]
  modified: [plugin/tools.py, plugin/schemas.py, plugin/__init__.py, tests/test_install.py]
decisions:
  - "Port is byte-identical to installed tree (diff-verified both files); zero settle behavior added (D-01 separates restore from improve)"
  - "RED evidence captured as plain-text CMD+output records following the phase-13/14 precedent (.gsd/tdd-evidence/); no force-add needed — .gsd/ is tracked, not gitignored"
metrics:
  duration: ~5 minutes
  completed: 2026-12-15
status: complete
actuals:
  tokens: 9009  # chars/4 over the realized diff (36034 diff chars, ledger 7c81886..a1811ee)
  tasks: 2
  commits: 2
commits: 2
plan_head_before: 7c81886dd5001f83433ea766afc9fb43a95dfe7f
plan_head_after: a1811eed2dd7167d802380e0c226642baaa5ccaa
---

# Phase 15 Plan 01: Restore prompt_session Verbatim Summary

**One-liner:** `prompt_session` restored byte-identically from the installed tree into repo source (Pitfall 9 drift closed) and locked as the 14th registered tool with 12 named offline contract tests — no settle behavior yet (that is plan 15-02).

## What Was Built

- **`plugin/tools.py`** — `prompt_session` ported VERBATIM from `/root/.hermes/plugins/hermes-opencode-bridge/tools.py` L1349-1429, placed between `launch_session` and `close_session`. Byte-identity proven by `diff` against the installed source (TOOLS_IDENTICAL). Preserves the installed 7-key response contract exactly: `status, sent, agent_name, session_id, state_change_seq_before, mode, note` (D-01/D-03). Validation-before-call discipline (prompt non-empty → agent_name/session_id presence → `_AGENT_NAME_RE` → `_validate_session_id` strict `ses_` gate) precedes every herdr call; the prompt reaches herdr as one verbatim argv token (`herdr agent prompt <target> <prompt>`, no shell interpolation — T-15-01 mitigated).
- **`plugin/schemas.py`** — `PROMPT_SESSION_SCHEMA` ported VERBATIM (installed L91-100; SCHEMA_IDENTICAL), placed between `LAUNCH_SESSION_SCHEMA` and `CLOSE_SESSION_SCHEMA`. Properties `agent_name`/`session_id`/`prompt`, `required: ["prompt"]`; no `settle_timeout_ms` yet (plan 15-02, D-02 additive evolution).
- **`plugin/__init__.py`** — 14th `ctx.register_tool` for `prompt_session` immediately after `watch_session` (index 7), same keyword shape as neighbours. Tool count gate: `grep -v '^\s*#' plugin/__init__.py | grep -c 'ctx.register_tool('` reads **14** (was 13).
- **`tests/test_prompt_session.py`** (new) — `FakeHerdr` offline recorder (captures every argv in `invocations`, answers herdr 0.9.5 envelopes for `agent list`/`get`/`prompt`, AssertionError on unexpected argv, configurable get_rc/prompt_rc/get_seq/agents) + monkeypatch helper for `tools.shutil.which` / `tools.subprocess.run` + the 12 named contract tests:
  1. `test_schema_declares_prompt_session_contract`
  2. `test_prompt_required_non_empty`
  3. `test_agent_name_or_session_id_required`
  4. `test_invalid_agent_name_rejected_before_any_herdr_call`
  5. `test_invalid_session_id_rejected_before_any_herdr_call`
  6. `test_herdr_missing_on_path_returns_error`
  7. `test_session_id_resolved_via_agent_list`
  8. `test_unknown_session_id_returns_error`
  9. `test_prompt_passed_verbatim_as_single_argv_token` (also backstops: agent_name given → zero `agent list` calls)
  10. `test_prompt_failure_returns_structured_error` (also: prompt never echoed into detail — T-15-03)
  11. `test_success_response_contract_keys` (exact 7-key set; pre-prompt get ordering)
  12. `test_pre_prompt_get_failure_leaves_before_none`
- **`tests/test_install.py`** — count lock 13 → **14** (comment cites Phase 15 D-01 superseding the phase-14 DOE-08/AC8 lock); `calls[7]` prompt_session identity assertions (name/callable/handler/schema); shifted indices: close_session 8, cancel_watch 9, list_watches 10, oneshot_session 11, pilot_workflow 12 (new assertion), read_session_messages 13.

## TDD Cycle

- **RED** (`a03b26e`, test-only): 14 failed / 1 passed, exit 1 — all 12 named tests fail on missing `tools.prompt_session` / `schemas.PROMPT_SESSION_SCHEMA` (AttributeError inside test bodies, not collection/import faults) and both install tests fail on the 13≠14 count and stale indices. Evidence: `.gsd/tdd-evidence/15-01/t1-RED.txt`. Semantic assessment: valid RED — every target test executed and failed on the planned assertion for the intended reason (symbols absent pre-port).
- **GREEN** (`a1811ee`): verbatim port + registration. Target files 15 passed (12 new + 3 install); tool count 14; structural greps = 1/1; full suite **385 passed, 16 skipped in 30.09s** (baseline 373 + 12 new; exactly at the plan floor). Evidence: `.gsd/tdd-evidence/15-01/t2-GREEN.txt`.
- **REFACTOR:** none — the port is verbatim by mandate (D-01); any cleanup would violate the restore-first contract.

## TDD Gate Compliance

| Gate | Commit | Status |
|------|--------|--------|
| RED `test(15-01)` | a03b26e | ✓ present, precedes GREEN |
| GREEN `feat(15-01)` | a1811ee | ✓ present, descends from RED |
| REFACTOR | — | not needed (verbatim port) |

## Verification Results

- `pytest tests/test_prompt_session.py tests/test_install.py -x -q` → 15 passed, exit 0.
- Tool count gate → 14.
- Full suite → 385 passed, 16 skipped, 0 failed.
- Structural: `verify.plan-structure` valid: true; `frontmatter.validate --schema plan` valid: true.
- Scope: `git diff --name-only 7c81886..a1811ee` lists exactly the 5 planned source files + 2 evidence files; installed tree untouched (read-only); `.planning/config.json` never staged; no PM-owned files edited.

## Deviations from Plan

None — plan executed exactly as written. Note: `.gsd/tdd-evidence/` did NOT need force-add (the directory is tracked in this repo, not gitignored); evidence files were committed with explicit pathspecs alongside their task commits.

## Threat Flags

None beyond the plan's threat register — all T-15-01..04 mitigations are implemented and pinned by named tests; T-15-SC (no new dependencies) holds (zero imports/deps added).

## Hand-off for 15-02

The restored handler is the base for the settle window: add `settle_timeout_ms` validation (D-02, bool-first, before any herdr call), poll `herdr agent get` `state_change_seq` until it exceeds `state_change_seq_before` or the bound expires (WAKE-14/17), extend the response with `state_change_seq_after`/`agent_status`/`settled`/`reason` (D-03/D-04, additive — the 7 installed keys stay), and the single best-effort `GET /session` child scan outside the loop (D-05/D-06/D-07). The `FakeHerdr` recorder in `tests/test_prompt_session.py` is the harness to extend (add a seq-bumping get fixture); `tests/test_install.py` count lock stays 14.

## Self-Check: PASSED

- tests/test_prompt_session.py — FOUND
- plugin/tools.py, plugin/schemas.py, plugin/__init__.py, tests/test_install.py — FOUND (modified)
- a03b26e, a1811ee — both ancestors of HEAD (git log verified)
- Suite 385/16 measured post-commit; working tree clean at SUMMARY write.
