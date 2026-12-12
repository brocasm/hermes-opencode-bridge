---
phase: 14-read-only-session-messages-tool
plan: 02
subsystem: hermes-opencode-bridge plugin (read_session_messages handler)
tags: [phase-14, read-session-messages, doe-02, doe-03, doe-07, last-text-only, full-text, tdd, offline-tests]
requires:
  - phase: 14-read-only-session-messages-tool
    plan: 01
    provides: "read_session_messages full-mode slice + _entry_created_ms/_entry_text/_entry_sort_key helpers + FakeMessagesClient harness"
provides:
  - "last_text_only branch in read_session_messages (plugin/tools.py): newest assistant text by (time.created, id) descending, no finish gate, exact ok/empty shapes"
  - "_compact_text helper (plugin/tools.py): whitespace-collapse-only view for full_text=false, never truncates"
  - "full_text resolution (None → True; only literal false compacts) applied in BOTH modes"
  - "tests/test_read_session_messages.py — 11 new named tests (7 Task-1 + 4 Task-3), file now at 27"
affects: [plugin/README.md, plugin/COVERAGE.md, README.md]  # doc surfaces land in 14-04
tech-stack:
  added: []
  patterns:
    - "selection via max(candidates, key=_entry_sort_key) — newest by key, never 'last server entry' (Pitfall 4)"
    - "structured empty with exactly two keys, nothing fabricated (D-07/NEG-3)"
    - "collapse-only compaction helper beside the _entry_* helpers (D-02)"
key-files:
  created: []
  modified: [plugin/tools.py, tests/test_read_session_messages.py]
decisions:
  - "D-03 honored: last_text_only = newest ASSISTANT entry with ≥1 text part, NO finish gate; role ignored by construction (assistant-only predicate)"
  - "Selection is max(candidates, key=_entry_sort_key) — (time.created, id) descending, never server position (Pitfall 4)"
  - "D-02 honored: full_text None/absent/True → code-point-verbatim in both modes; only literal false selects _compact_text; compaction never truncates (NEG-2)"
  - "NEG-4 upheld: _extract_final_text / _last_assistant_text NOT reused; contrast test pins their finish gate + per-part strip as unchanged"
  - "D-01 separator pinned by held-out test: multiple text parts joined by exactly one '\\n', verbatim, no trailing separator"
metrics:
  duration_minutes: 4
  completed: "2026-12-12"
  tasks_completed: 3
  files_created: 0
  files_modified: 2
status: complete
actuals:
  tokens: 4155
  tasks: 3
  commits: 6
requirements-completed: [DOE-02, DOE-03, DOE-07]
commits: 6
plan_head_before: 16698eceff3289154dd806588fa73da79d3b23c6
plan_head_after: ff55c4bc0649534c43852f273a0c36fef276f220
---

# Phase 14 Plan 02: Read-Only Session Messages Tool (last_text_only + full_text) Summary

**One-liner:** `read_session_messages` gained the `last_text_only` view (newest assistant text by `(time.created, id)` descending, no finish gate, exact 5-key ok / 2-key empty shapes) and `full_text` semantics (default code-point-verbatim in both modes; literal `false` collapses CR/LF/tabs/whitespace runs to single spaces via `_compact_text`, never truncating) — proven by 11 new offline tests (RED→GREEN per task), 14-01 full-mode behavior byte-preserved.

## What was built

- **`plugin/tools.py` — `last_text_only` branch** (step 6b, after envelope unwrap + non-list guard, before the full-mode filter): candidates = entries that are dicts, `type == "assistant"`, and `_entry_text(e) != ""`; none → `{"status": "empty", "session_id"}` (exactly two keys, nothing fabricated); else `best = max(candidates, key=_entry_sort_key)` and exactly `{"status": "ok", "session_id", "text": _entry_text(best), "created": _entry_created_ms(best), "message_id": best.get("id")}`. No `_extract_final_text` / `_last_assistant_text` reuse, no extra `c.get(` — still exactly one query-less GET per call (D-05/NEG-7). Tool/reasoning-only assistants are ineligible by construction; idle rows excluded (assistant-only predicate subsumes D-12); role ignored by construction (D-09).
- **`plugin/tools.py` — `_compact_text(text)`** module-private helper beside the `_entry_*` helpers: `" ".join(text.split())` — collapse-only, no slicing, no length cap, never truncating (D-02/NEG-2).
- **`plugin/tools.py` — `full_text` resolution**: bound from params/kwargs as in 14-01, then `None` resolved to `True` so only a literal `false` selects compaction. Applied in BOTH modes: the `last_text_only` ok branch (`text = _entry_text(best)` then compact if false) and the full-mode per-message build (verbatim expression unchanged for the true path). `_entry_text`, the `"\n"` separator, key sets, sort, slice, fetch, schema and registration untouched.
- **`tests/test_read_session_messages.py`** — 11 named tests appended (7 Task-1 + 4 Task-3) on the existing `_msg` / `FakeMessagesClient` / `_call` harness; every read-only test asserts `fake.posts == []` and exactly one recorded GET path. File now 27 tests.

## Tasks & commits

| Task | Type | Commit | Content |
|------|------|--------|---------|
| 1 | RED (tdd) | `928184e` | `test(14-02): add failing offline tests for last_text_only` — 7 named tests; RED run 7 failed / 16 passed, exit 1; evidence `.gsd/tdd-evidence/14-02/t1-RED.txt` |
| 1-fix | Rule 1 auto-fix | `bd58b6d` | `test(14-02): fix finish-gate variant to explicit-None key shape` — harness `_msg(finish=None)` omits the key, so the variant test's `del` raised KeyError; rebuilt as `dict(..., finish=None)` explicit-None shape (see Deviations) |
| 2 | GREEN (tdd) | `012b486` | `feat(14-02): add last_text_only selection with exact ok/empty shapes` — branch + docstring; quick suite 23 passed; evidence `.gsd/tdd-evidence/14-02/t2-GREEN.txt` |
| 3 | RED (tdd) | `40de8c0` | `test(14-02): pin full_text modes, separator, and extract_final_text contrast` — 4 named tests; RED run 1 failed (the full_text=false test) / 26 passed — the other 3 are locks on 14-01's shipped verbatim join, passing immediately by design; evidence `.gsd/tdd-evidence/14-02/t3-RED.txt` |
| 3 | GREEN (tdd) | `ff55c4b` | `feat(14-02): implement full_text compaction for both modes` — `_compact_text` + both-mode application + None resolution; quick suite 27 passed; evidence `.gsd/tdd-evidence/14-02/t3-GREEN.txt` |

## Test names added (11)

Task 1 (7): `test_last_text_only_returns_newest_assistant_fields`, `test_last_text_only_skips_trailing_user_and_idle`, `test_last_text_only_selects_by_created_not_server_position`, `test_last_text_only_skips_tool_only_assistant`, `test_last_text_only_has_no_finish_gate` (absent-key + explicit-None variants), `test_last_text_only_no_assistant_text_is_empty`, `test_last_text_only_verbatim_over_1000_chars` (1202 code points).

Task 3 (4): `test_full_text_true_is_code_point_verbatim` (full mode + explicit None + last_text_only), `test_full_text_false_collapses_whitespace_without_truncation` (4-line collapse; 400-word fixture == `" ".join(original.split())`, no CR/LF/tab, 400 words, >1000 chars; cross-mode last_text_only), `test_multi_text_part_separator_is_single_newline` (`"alpha\nbeta"` exact, not `"alpha beta"` nor `"alpha\nbeta\n"`; padded parts `"  padded  \ntail"`), `test_extract_final_text_contract_unchanged_and_tool_is_verbatim` (contrast pin: strip + finish gate intact vs tool verbatim + no gate).

## Measured suite totals

- `tests/test_read_session_messages.py`: **27 passed** (16 from 14-01 unmodified + 11 new).
- Full suite: **359 passed, 16 skipped, 0 failed** (floor 359 met; Task-2 checkpoint measured 355/16).
- `tests/test_launch_session.py -k "extract_final_text or oneshot"`: **12 passed, 1 skipped, 47 deselected** — matches the plan's validated HEAD run; NEG-4 contract preserved.
- Tool catalog: **13** (`grep -v '^\s*#' plugin/__init__.py | grep -c 'ctx.register_tool('` → 13; `tests/test_install.py` green in full suite).
- Plan-level checks: `verify.plan-structure` → `valid: true` (3 tasks); `frontmatter.validate --schema plan` → `valid: true`.
- Scope check: `git diff --name-only <ledger-base>..HEAD` for THIS plan's 5 commits lists only `plugin/tools.py` and `tests/test_read_session_messages.py` (the range also contains the pre-existing orchestrator commit `b540082 docs(pm): Phase 14 wave 14-02 launched under probe`, which touches only `.planning/ORCHESTRATION_LOG.md`; hence `commits: 6` measured vs 5 plan commits). No schema or registration change; `.planning/config.json` never staged.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Finish-gate variant test hit KeyError on the absent-key shape**
- **Found during:** Task 2 GREEN verification
- **Issue:** the harness `_msg(..., finish=None)` omits the `finish` key entirely, so the Task-1 variant's `del no_key["finish"]` raised `KeyError: 'finish'` — the RED run's 7th failure was a test bug, not missing functionality.
- **Fix:** variant rebuilt as `dict(unfinished, id="m_explicit_none", time={"created": 700}, finish=None)` — an explicit-None key shape, which is what the no-gate contract actually needs to cover alongside the absent-key shape (the primary assertion already uses the omitted-key form).
- **Files modified:** `tests/test_read_session_messages.py`
- **Commit:** `bd58b6d`

### Project-locked deviations (orchestrator directive)

- STATE.md NOT written; no `gsd_run query state.*` verb run (orchestrator owns STATE.md). ROADMAP not updated by this executor.
- `.gsd/tdd-evidence/` is gitignored in this worktree — evidence recorded on disk only (t1-RED.txt, t2-GREEN.txt, t3-RED.txt, t3-GREEN.txt), never force-staged (14-01 precedent).
- `commits: 6` measured from the persisted ledger includes one pre-existing orchestrator wave-launch docs commit (`b540082`); this plan authored 5 commits.

## Hand-off to 14-03

- `include_tool_parts` (additive `tool_parts: [{name, status}]`, status from `state` nesting — A2/Pitfall 2, D-11).
- `role` filtering: closed set {assistant, user, all}, invalid → structured error (D-09); currently read but ignored in full mode. **Pin: `last_text_only` ignores role** — its assistant-only candidate predicate must stay untouched by role filtering.
- `limit` precision-error named tests (`True`, `5.0`, `"5"`, `0`, `-1` — guard exists since 14-01, named tests land in 14-03).

## Hand-off to 14-04

- Doc surfaces: plugin/README.md Tools overview + tool section for `last_text_only`/`full_text` behavior now live, plugin/COVERAGE.md message-route row, root README.md, installed-tree rsync; repo-boundary check.

## Known Stubs

None. The schema's remaining reserved parameters (`role` selectable behavior, `include_tool_parts`) are explicitly scoped to 14-03 by the plan and described as reserved in the schema — not stubs preventing this plan's goal.

## Threat Flags

None — no security-relevant surface beyond the plan's threat register: T-14-08 (read-only, GET-only) has its named offline test in Task 1 (`fake.posts == []` + single-GET assertions on every new test); T-14-09/T-14-10 mitigations are the Task-3 named tests (tool-only assistant ineligible; >1000-char verbatim). No new endpoints, auth paths, file access, or schema changes.

## Self-Check

PASSED — SUMMARY.md exists; both modified source files exist on disk; all 5 plan commits (`928184e`, `bd58b6d`, `012b486`, `40de8c0`, `ff55c4b`) are ancestors of HEAD; all 4 TDD evidence files exist under `.gsd/tdd-evidence/14-02/` (gitignored, disk-only per 14-01 precedent); tool count 13; plan-structure and frontmatter checks `valid: true`.