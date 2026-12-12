---
phase: 14-read-only-session-messages-tool
plan: 01
subsystem: hermes-opencode-bridge plugin (tool catalog + session-messages route)
tags: [phase-14, read-session-messages, doe-01, tdd, single-get, offline-tests]
requires: []
provides:
  - "READ_SESSION_MESSAGES_SCHEMA (plugin/schemas.py) — DOE-01 six-parameter flat-dict schema"
  - "read_session_messages handler + _entry_created_ms / _entry_text / _entry_sort_key helpers (plugin/tools.py)"
  - "13th ctx.register_tool entry (plugin/__init__.py)"
  - "tests/test_read_session_messages.py — 16 named offline tests (FakeMessagesClient harness + _msg fixture builder)"
  - "tests/test_install.py — catalog locked at 13 tools with 13th-entry name/handler/schema identity assertions"
affects: [plugin/README.md, plugin/COVERAGE.md, README.md]  # doc surfaces land in 14-04
tech-stack:
  added: []
  patterns:
    - "tool-shell envelope (try / with _client.build_client() / except httpx.HTTPError / except Exception)"
    - "validate-before-interpolation with _validate_session_id (T-10-17 convention)"
    - "offline FakeClient harness on tools._client.build_client with request recorders (get_paths / posts / message_attempts)"
key-files:
  created: [tests/test_read_session_messages.py]
  modified: [plugin/schemas.py, plugin/tools.py, plugin/__init__.py, tests/test_install.py]
decisions:
  - "D-04 honored: independent handler; _extract_final_text / _last_assistant_text NOT reused (NEG-4)"
  - "A3 implemented: role all = type in {assistant, user}; explicit idle skip kept as defence-in-depth (D-12)"
  - "FakeMessagesClient serves the raw payload verbatim from .json() so tests pass full server bodies (e.g. {data: [...]}) — matches _last_assistant_text unwrap semantics"
  - "Task 3 needed NO production change: Task 2's defensive helpers already covered mixed shapes → test(14-01): commit prefix per plan"
metrics:
  duration_minutes: 5
  completed: "2026-12-12"
  tasks_completed: 3
  files_created: 1
  files_modified: 4
status: complete
actuals:
  tokens: 6198
  tasks: 3
  commits: 3
commits: 3
plan_head_before: 9b1e63e6f1ac6a560c97e12cbb25388941132d9e
plan_head_after: d6188b2a23557abb46a9f61ab71c0c6421b6f555
---

# Phase 14 Plan 01: Read-Only Session Messages Tool (full-mode slice) Summary

**One-liner:** `read_session_messages` shipped as the 13th registered bridge tool — strict `ses_` validation, exactly one query-less `GET /session/{id}/message`, client-side newest-first sort by `(time.created, id)` descending, idle/non-conversational rows filtered before the default-5 client-side slice, structured error envelopes on every failure path — proven by 16 offline tests (RED→GREEN per task).

## What was built

- **`plugin/schemas.py`** — `READ_SESSION_MESSAGES_SCHEMA` appended after `PILOT_WORKFLOW_SCHEMA`: flat-dict convention, exactly six properties (`session_id` required; `limit` 5, `role` "all", `last_text_only` False, `include_tool_parts` False, `full_text` True), description states read-only/GET-only plus the two honest limitations (server default first page only; messages outside that page not included). Reserved parameters are described as reserved — the description never claims 14-02/14-03 behavior.
- **`plugin/tools.py`** — `read_session_messages(params, **kwargs) -> str` under a `# --- read_session_messages (DOE-01..DOE-08) ---` banner, placed after `_last_assistant_text` and before `_oneshot_wait`. Order-of-operations contract: session_id presence → `_validate_session_id` (zero requests on rejection) → limit guard (bool rejected first, then non-int, then ≤0) → flags read but NOT implemented → one `c.get(f"/session/{session_id}/message")` → envelope unwrap → per-entry filter (non-dict, `idle`, non assistant/user skipped BEFORE sort/slice) → `_entry_sort_key` reverse sort → `[:limit]` slice → `{"status": "ok", "session_id", "messages", "count"}`. Two-branch error envelope (`httpx.HTTPError` / `Exception`); details carry transport/validation text only, never message bodies. Helpers: `_entry_created_ms` (nested `time.created`, bool rejected, never fabricated), `_entry_text` (`"\n"` verbatim join of `content[]` text parts, top-level `text` fallback for user shape, `""` otherwise), `_entry_sort_key` (`(created or 0, id or "")`).
- **`plugin/__init__.py`** — 13th `ctx.register_tool` call after `pilot_workflow`, same keyword set/ordering as neighbours. Count gate: `grep -v '^\s*#' plugin/__init__.py | grep -c 'ctx.register_tool('` → **13**.
- **`tests/test_read_session_messages.py`** (NEW) — `_msg` fixture builder (richer than `_message_entry`: nested `time.created`, tool parts with `state` nesting, user top-level text, optional content), `FakeMessagesClient` (records `get_paths` verbatim incl. query, `posts`, `message_attempts`, `message_requests`; query-stripped `/message` suffix branch before any generic fallback), and 16 named tests (13 Task-1 + 3 Task-3).
- **`tests/test_install.py`** — `assert len(calls) == 13` with the DOE-08/AC8 comment superseding the phase-10 D-02 lock; `calls[12]` name/callable/handler-identity/schema-identity assertions via repo-first `import schemas, tools`.

## Tasks & commits

| Task | Type | Commit | Content |
|------|------|--------|---------|
| 1 | RED (tdd) | `95e0ff5` | `test(14-01): add failing offline tests for read_session_messages full-mode slice` — 13 named tests + install-count update; RED run 14 failed / 2 passed, errors naming the absent symbols; evidence `.gsd/tdd-evidence/14-01/t1-RED.txt` |
| 2 | GREEN | `6ee0927` | `feat(14-01): register read_session_messages with single-GET full-mode handler` — schema + handler + 13th registration; quick suite 16 passed, tool count 13, full suite **345 passed / 16 skipped**; evidence `t2-GREEN.txt` |
| 3 | GREEN (tdd) | `d6188b2` | `test(14-01): cover mixed message shapes in read_session_messages` — 3 mixed-shape tests; passed immediately (no production change needed → `test(14-01):` prefix per plan); full suite **348 passed / 16 skipped**; evidence `t3-RED.txt` / `t3-GREEN.txt` |

Note: `.gsd/tdd-evidence/` is gitignored in this worktree — evidence files exist on disk at `.gsd/tdd-evidence/14-01/` and were NOT force-staged (per standing rule). The phase-13 evidence files are tracked from an earlier tree state; current `.gitignore` governs.

## Test names added (16)

Task 1: `test_schema_declares_doe01_parameters`, `test_full_mode_returns_newest_first`, `test_full_mode_stable_on_equal_timestamps`, `test_full_mode_excludes_idle_and_system_rows`, `test_full_mode_limit_defaults_to_five`, `test_full_mode_limit_custom_and_above_available`, `test_full_mode_empty_session_returns_empty_list`, `test_single_get_without_query_params`, `test_get_only_zero_posts`, `test_invalid_session_id_issues_zero_requests`, `test_server_error_returns_structured_error`, `test_non_list_payload_returns_structured_error`, `test_missing_session_id_returns_structured_error`.
Task 3: `test_user_message_top_level_text_returned`, `test_missing_or_non_numeric_created_is_none`, `test_assistant_message_without_content_yields_empty_text`.

## Measured suite totals

- Baseline at spawn (HEAD `9b1e63e`): 332 passed / 16 skipped.
- After Task 2: **345 passed / 16 skipped** (floor ≥345 met exactly).
- After Task 3: **348 passed / 16 skipped** (floor ≥348 met exactly), 0 failed.
- Plan-structure + frontmatter validation: `valid: true` both.
- Scope check: the three task commits touch exactly `plugin/schemas.py`, `plugin/tools.py`, `plugin/__init__.py`, `tests/test_read_session_messages.py`, `tests/test_install.py`; `.planning/config.json` never staged.

## Deviations from Plan

### Auto-fixed Issues

None — plan executed exactly as written.

### Project-locked deviations (orchestrator directive)

1. **STATE.md not written; no `gsd_run query state.*` verbs run** (progress-derivation bug; orchestrator owns STATE.md). Pre-existing working-tree modifications to `.planning/STATE.md` / `.planning/config.json` were left untouched and never staged.
2. **TDD evidence not committed**: `.gsd/tdd-evidence/` is gitignored in this worktree; evidence recorded on disk only (no force-staging).
3. **Task 3 commit prefix**: plan allows `test(14-01):` when no production change was needed — used, because Task 2's defensive helpers already satisfied the mixed-shape contract (RED run passed immediately, recorded honestly in `t3-RED.txt`).

## Hand-off to 14-02

- `last_text_only: true` selection (newest assistant with ≥1 text part, server order, NO finish gate, D-03) — schema parameter exists, behavior does not.
- `full_text=false` compact view (CR/LF + whitespace runs → single spaces, never truncate, D-02) — schema parameter exists, behavior does not.
- Separator/`>1000`-char code-point pins (NEG-2 verbatim proof; D-01 held-out edge test).
- `last_text_only` empty shape: `{"status": "empty", "session_id"}` with no fabricated fields (D-07/NEG-3).

## Hand-off to 14-03

- `role` filtering (assistant | user | all, closed set, invalid → structured error, D-09) — currently `role` is read but ignored; full mode always returns assistant+user.
- `limit` precision errors named tests (`True`, `5.0`, `"5"`, `0`, `-1` — guard exists, named tests land here).
- `include_tool_parts` (additive `tool_parts: [{name, status}]`, status from `state` nesting — A2/Pitfall 2).

## Hand-off to 14-04

- Doc surfaces: plugin/README.md (:7 count 13, Tools overview, new tool section, :223 grep 12→13), plugin/COVERAGE.md message-route row extension, root README.md :7, installed-tree rsync; repo-boundary check.

## Known Stubs

None. The schema's reserved parameters (`last_text_only`, `include_tool_parts`, `full_text=false`, selectable `role`) are explicitly scoped to 14-02/14-03 by the plan's scope boundary and are described as reserved in the schema — not stubs preventing this plan's goal.

## Threat Flags

None — no security-relevant surface beyond the plan's threat register (T-14-01..T-14-07 mitigations all implemented: strict id gate before interpolation, single GET-only call path, transport-only error details, no persistence, no retry/polling, verbatim text, closed parameter set).

## Self-Check

PASSED — SUMMARY.md exists; all 5 declared source files + 4 TDD evidence files exist on disk; commits `95e0ff5`, `6ee0927`, `d6188b2` are all ancestors of HEAD.
