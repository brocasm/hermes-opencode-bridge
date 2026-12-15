---
phase: 16
plan: 02
subsystem: plugin/tools.py + plugin/schemas.py (TGATE-03 payload-file escape hatches)
tags: [tgate-03, prompt_file, answers_file, tdd, escape-hatch]
requires: [16-01]
provides: ["prompt_file param on prompt_session", "answers_file param on answer_form", "_read_payload_file helper"]
affects: [plugin/tools.py, plugin/schemas.py, tests/test_prompt_session.py, tests/test_answer_form.py, tests/test_schema_shape.py]
tech-stack:
  added: []
  patterns: ["sync validated file read (path traversal/symlink/UTF-8/size guards) before side effects"]
key-files:
  created: [".gsd/tdd-evidence/16-02/t1-RED.txt", ".gsd/tdd-evidence/16-02/t2-GREEN.txt"]
  modified: [plugin/tools.py, plugin/schemas.py, tests/test_prompt_session.py, tests/test_answer_form.py, tests/test_schema_shape.py]
decisions:
  - "D-07: prompt_file/answers_file are structured-error paths — never silent success/escalate"
  - "D-08: explicit non-empty param wins over file param; file read only when explicit param fails the non-empty check"
  - "D-09: sync reads; '..' rejected before resolution; symlinks rejected; regular-file check; strict UTF-8; 1 MB cap"
  - "Content returned verbatim (no strip); whitespace-only prompt_file content falls through to the existing non-empty guard (byte-identical error style)"
metrics:
  duration: "~40 min"
  completed: "2026-12-15"
status: complete
actuals:
  tokens: 8965
  tasks: 2
  commits: 2
commits: 2
plan_head_before: b09a6d5a837d6a3e5812433e7f3c9fe4ec5cbd9a
plan_head_after: 2405149e02358156923bed0505ceb80c35a3c187
---

# Phase 16 Plan 02: TGATE-03 Payload-File Escape Hatches Summary

Sync-validated `prompt_file` / `answers_file` reads with traversal/symlink/UTF-8/size guards, riding the existing param-extraction heads of `answer_form` and `prompt_session`.

## Skill-Read Proof

Agent-skills bundle read at spawn from `/tmp/opencode/executor-skills-16.txt` (execution flow, deviation rules, checkpoint protocol, SUMMARY template, commit protocol). Followed throughout.

## Tasks

| # | Task | Type | Commit | Result |
|---|------|------|--------|--------|
| 1 | RED: failing tests for prompt_file / answers_file | auto (TDD) | `c32bcdc` | 9 failed / 3 passed on the -k selection (assertion failures only, no collection errors) |
| 2 | GREEN: implement helper + handler branches + schema entries | auto (TDD) | `2405149` | selection 12 passed; FULL suite 434 passed / 16 skipped |

### Task 1 — RED (`c32bcdc`)

10 new tests + 2 updated content-identity pins:
- `tests/test_prompt_session.py`: 5 `test_prompt_file_*` + 1 `test_prompt_explicit_wins_over_prompt_file` (payload ≥500 code points, accented, emoji, trailing newline; verbatim argv identity; missing/empty/unreadable/traversal/symlink error paths with zero herdr invocations).
- `tests/test_answer_form.py`: 3 `test_answers_file_*` + 1 `test_explicit_answers_wins_over_answers_file` (verbatim JSON POST identity, error matrix with guidance tail, traversal/symlink with zero POSTs).
- `tests/test_schema_shape.py`: content-identity pins extended for the sanctioned D-08 additions (optional string, not required) — file still has exactly 4 top-level tests.

Evidence: `.gsd/tdd-evidence/16-02/t1-RED.txt`.

### Task 2 — GREEN (`2405149`)

- `plugin/tools.py`: `_read_payload_file(raw_path, param_name)` helper (validation-before-side-effect, structured param-naming errors that never dump content) + `prompt_session` branch (explicit prompt wins; file read before any herdr call) + `answer_form` branch (explicit answers win; escalate short-circuit preserved; non-empty JSON object required; guidance tail on errors).
- `plugin/schemas.py`: ONE sanctioned D-08 property each — `prompt_file` (PROMPT_SESSION_SCHEMA), `answers_file` (ANSWER_SCHEMA); optional strings, not required; plan-verbatim descriptions.

Evidence: `.gsd/tdd-evidence/16-02/t2-GREEN.txt`.

## Verification Gates (all passed)

| Gate | Expected | Actual |
|------|----------|--------|
| `grep -c '^def test_prompt_file_' tests/test_prompt_session.py` | 5 | 5 |
| `grep -c '^def test_prompt_explicit_wins_over_prompt_file'` | 1 | 1 |
| `grep -c '^def test_answers_file_' tests/test_answer_form.py` | 3 | 3 |
| explicit-answers test count | 1 | 1 |
| `grep -c '^def test_' tests/test_schema_shape.py` | 4 | 4 |
| RED selection | non-zero exit, assertion failures only | exit 1, 9 failed / 3 passed |
| GREEN selection | exit 0 | 12 passed |
| FULL suite floor | ≥434 passed / 16 skipped | **434 passed / 16 skipped** (exit 0) |
| `grep -c '^def _read_payload_file' plugin/tools.py` | 1 | 1 |
| `prompt_file` / `answers_file` in plugin/schemas.py | present | 1 each |
| Tool count | 14 | 14 (`register_tool` occurrences; `plugin/__init__.py` untouched — empty diff) |

## Deviations from Plan

1. **[Precedent] Evidence staged with `git add -f`** — `.gsd/` is gitignored; 15-02/16-01 documented precedent. Both RED and GREEN commits stage evidence explicitly.
2. **[Rule 1 — Bug, self-inflicted] RED split was 7 failed / 3 passed among the 10 new tests** (plan stated 8/2). `test_prompt_file_empty_returns_error_no_herdr` passes at RED because the post-16-01 handler already rejects the absent prompt with the same structured error (`"prompt must be a non-empty string"`) that the GREEN empty-file path produces by design (D-07 byte-identical error style). The test still guards the GREEN contract (empty AND whitespace-only file content → error, zero herdr calls). The other 9 selected tests (7 new + 2 content-identity pins) failed at RED as expected. No test weakened.
3. **Contract pin updated in the RED commit** — `test_schema_declares_prompt_session_contract` in `tests/test_prompt_session.py` pins the exact property key set; updated there to expect `prompt_file` so the GREEN commit's pathspec stays exactly the plan's (plugin files + evidence). Test-only change within the RED pathspec.
4. **Existing `_mock_form_client` helper reused** — the plan said to add a stateful mock; it already existed (from 16-01 work), so the 4 answers_file tests reuse it rather than duplicating.
5. **[Rule 1 — Bug] Fixed key corruption introduced during editing** — an edit accidentally renamed `"session_id"` to `"ses_live"` inside the skipped live test `test_live_answer_form`; restored immediately before the RED commit (verified by grep).

## Auth Gates

None.

## Known Stubs

None — no hardcoded empty values, placeholders, or unwired data introduced.

## Threat Flags

None beyond the plan's registered threats (T-16-04..T-16-07/SC all mitigated: traversal rejected pre-resolution, symlinks rejected, size cap, strict UTF-8, errors never dump content, no silent success/escalate, zero side effects on error paths).

## Self-Check: PASSED

- `tests/test_prompt_session.py`, `tests/test_answer_form.py`, `tests/test_schema_shape.py`, `plugin/tools.py`, `plugin/schemas.py` — FOUND (committed).
- `.gsd/tdd-evidence/16-02/t1-RED.txt`, `t2-GREEN.txt` — FOUND (committed via `git add -f`).
- Commits verified with `git cat-file -e`: `c32bcdc` OK, `2405149` OK; both are descendants of ledger base `b09a6d5`.
- Suite: 434 passed / 16 skipped (floor met exactly).