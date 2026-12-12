---
phase: 14-read-only-session-messages-tool
plan: 03
subsystem: hermes-opencode-bridge plugin (read_session_messages handler)
tags: [phase-14, read-session-messages, doe-01, doe-03, doe-04, doe-07, role-filter, include-tool-parts, limit-precision, tdd, offline-tests]
requires:
  - phase: 14-read-only-session-messages-tool
    plan: 02
    provides: "last_text_only + full_text views; _entry_* helpers; FakeMessagesClient harness at 27 tests"
provides:
  - "_ROLE_TYPES mapping + role validation before fetch + role predicate in the full-mode loop (plugin/tools.py)"
  - "_entry_tool_parts helper (plugin/tools.py): verbatim {name, status} per tool part, server order, A2 state.status extraction"
  - "conditional tool_parts key on full-mode messages — absent entirely unless include_tool_parts is truthy"
  - "tests/test_read_session_messages.py — 10 new named tests (5 role + 5 include_tool_parts/limit precision), file now at 37"
affects: [plugin/README.md, plugin/COVERAGE.md, README.md]  # doc surfaces land in 14-04
tech-stack:
  added: []
  patterns:
    - "closed-set role mapping (_ROLE_TYPES) — data-driven predicate replaces the hard-coded assistant/user tuple"
    - "validation-before-fetch: unknown role returns a structured error and issues zero HTTP requests"
    - "verbatim two-key extraction helper beside the _entry_* helpers (A2/T-14-12)"
key-files:
  created: []
  modified: [plugin/tools.py, tests/test_read_session_messages.py]
decisions:
  - "A3/D-09 honored: role closed set {assistant, user, all}; 'all' = assistant+user ONLY; system/compaction/synthetic/skill/shell/switched never surface under any role; idle skip retained first as defence-in-depth (D-12)"
  - "A2/T-14-12 honored: tool-part name read from the part top level; status from state.status when state is a dict, else None; a top-level status on the part is IGNORED; only {name, status} copied — tool state bodies never leak"
  - "Rule 2 hardening: role validated with an isinstance(role, str) guard before the _ROLE_TYPES membership check (unhashable caller values would raise TypeError)"
  - "include_tool_parts default false → the tool_parts key is absent entirely (never None, never []); the last_text_only five-key shape is untouched"
metrics:
  duration_minutes: 8
  completed: "2026-12-12"
  tasks_completed: 3
  files_created: 0
  files_modified: 2
status: complete
actuals:
  tokens: 3758
  tasks: 3
  commits: 4
requirements-completed: [DOE-04, DOE-01, DOE-03, DOE-07]
commits: 4
plan_head_before: 3a681ec1c11f78a9deac3827286317a3ae5c8977
plan_head_after: 9e332f0c29e09d0da371807472e1ce5086065f12
---

# Phase 14 Plan 03: Read-Only Session Messages Tool (role filter + include_tool_parts + limit precision) Summary

**One-liner:** `read_session_messages` gained the closed-set `role` filter ({assistant, user, all} validated before the fetch, unknown role → structured error with zero requests), the opt-in `include_tool_parts` view (verbatim `{name, status}` objects per tool part in server order, status from the part's `state`, key absent by default), and the bool-first `limit` precision guarantee is now pinned by named tests — proven by 10 new offline tests (RED→GREEN per task), 14-01/14-02 behavior byte-preserved.

## What was built

- **`plugin/tools.py` — `_ROLE_TYPES` mapping** (module level, beside `_compact_text`): `{"assistant": ("assistant",), "user": ("user",), "all": ("assistant", "user")}` — data-driven per A3/D-09; `"all"` is assistant+user ONLY, so system/compaction/synthetic/skill/shell/switched rows never surface under any role value.
- **`plugin/tools.py` — role validation before the fetch**: `role` bound from params/kwargs (default `"all"`, `None` → `"all"`), then `if not isinstance(role, str) or role not in _ROLE_TYPES: return json.dumps({"status": "error", "detail": "role must be assistant, user, or all"})` — a structured error with zero HTTP requests (no client constructed). The isinstance guard is Rule-2 hardening beyond the plan text (unhashable values like lists/dicts would raise `TypeError` on a dict membership test).
- **`plugin/tools.py` — role predicate in the full-mode loop**: the hard-coded `e.get("type") in ("assistant", "user")` filter became `e.get("type") in _ROLE_TYPES[role]`; the synthetic `idle` skip stays FIRST (defence-in-depth, D-12) and filtering still precedes sort/slice (Pitfall 6). `last_text_only` has no role reference — verified by grep and pinned by `test_last_text_only_ignores_role`.
- **`plugin/tools.py` — `_entry_tool_parts(entry)`** module-private helper beside `_entry_text`: `[]` when the entry is not a dict or `content` is not a list; else one `{"name": p.get("name"), "status": state.get("status") if isinstance(state, dict) else None}` per dict content element with `type == "tool"`, in server order. `name` comes from the part top level; `status` comes from `state` — a top-level `status` on the part is never read (A2/T-14-12). Only those two keys are copied; tool state bodies, text and reasoning parts never enter the list (NEG-3 — nothing fabricated).
- **`plugin/tools.py` — conditional `tool_parts` key**: the full-mode per-message build now constructs the message dict first and attaches `message["tool_parts"] = _entry_tool_parts(e)` ONLY when `include_tool_parts` is truthy. Default false → the key is absent entirely (never `None`, never `[]`); the `last_text_only` five-key shape is untouched. The `include_tool_parts` local binding from 14-01 was reused as-is.
- **`plugin/tools.py` — `limit` guard**: verified bool-first (`isinstance(limit, bool)` checked before `not isinstance(limit, int)`, then `<= 0`) — shipped by 14-01, unchanged here, now pinned by `test_limit_rejects_bool_float_string_and_nonpositive` (True, 5.0, "5", 0, -1 → structured error, zero requests each).
- **`plugin/tools.py` — docstring**: the "behavior lands in 14-03 — this handler does not implement it yet" sentence replaced with the real `role` and `include_tool_parts` descriptions.
- **`tests/test_read_session_messages.py`** — 10 named tests appended (5 role + 5 include_tool_parts/limit) on the existing `_msg` / `FakeMessagesClient` / `_call` harness; every new-path test asserts `fake.posts == []`, exactly one recorded GET path, and (invalid params) zero recorded paths. File now 37 tests.

## Tasks & commits

Each task committed atomically:

1. **Task 1 (RED): role filtering tests** — `f03a037` (test) — 5 role tests appended; RED run: 3 failed / 29 passed (failures: tests 1, 2, 4; tests 3 and 5 are intended locks — A3 pin and ignores-role pin — that pass immediately, see Deviations).
2. **Task 2 (GREEN): role validation + filter** — `e3dbf96` (feat) — `_ROLE_TYPES`, pre-fetch validation, predicate swap, docstring; quick suite 32 passed, full suite 364 passed / 16 skipped / 0 failed.
3. **Task 3 (RED): include_tool_parts + limit precision tests** — `f83ba23` (test) — 5 tests appended; RED run: 3 failed / 34 passed (failures: verbatim/order, empty-list, state-vs-top-level — all `KeyError: 'tool_parts'`; default-omission and limit-guard tests are intended locks).
4. **Task 3 (GREEN): `_entry_tool_parts` + conditional key** — `9e332f0` (feat) — helper, conditional attach, docstring; quick suite 37 passed, full suite 369 passed / 16 skipped / 0 failed.

**Plan metadata commit:** this SUMMARY commit (docs).

## The 10 named tests (exact)

Task 1 (role):

1. `test_role_user_returns_only_user_messages`
2. `test_role_assistant_returns_only_assistant_messages`
3. `test_role_all_and_absent_role_return_assistant_and_user_only`
4. `test_unknown_role_returns_structured_error_with_zero_requests`
5. `test_last_text_only_ignores_role`

Task 3 (include_tool_parts / limit precision):

6. `test_include_tool_parts_default_omits_key`
7. `test_include_tool_parts_true_returns_verbatim_names_and_status_in_server_order`
8. `test_include_tool_parts_tool_free_message_yields_empty_list`
9. `test_tool_part_status_comes_from_state_not_top_level`
10. `test_limit_rejects_bool_float_string_and_nonpositive`

## Verification (measured)

| Gate | Result |
|---|---|
| Quick suite after Task 2 (`pytest tests/test_read_session_messages.py -x -q`) | 32 passed |
| Full suite after Task 2 (`pytest tests/ -x -q`) | **364 passed, 16 skipped, 0 failed** (floor ≥364 met) |
| Quick suite after Task 3 | **37 passed** |
| Full suite after Task 3 | **369 passed, 16 skipped, 0 failed** (floor ≥369 met) |
| `register_tool` count (`grep -v '^[[:space:]]*#' plugin/__init__.py \| grep -c 'ctx.register_tool('`) | **13** (unchanged) |
| 14-01/14-02 regression contract (`pytest tests/test_launch_session.py tests/test_watcher.py -q`) | 151 passed, 8 skipped, 0 failed |
| `gsd_run query verify.plan-structure 14-03-PLAN.md` | passed (no findings) |
| `gsd_run query frontmatter.validate 14-03-PLAN.md --schema plan` | passed |
| Scope (`git diff --name-only 3a681ec..HEAD`) | only `plugin/tools.py` + `tests/test_read_session_messages.py` |
| Deletions in any task commit | none |
| TDD evidence | `.gsd/tdd-evidence/14-03/{t1-RED,t2-GREEN,t3-RED,t3-GREEN}.txt` (gitignored, disk-only per 14-02 precedent) |

Suite command throughout: `env -u PYTHONPATH /root/workspace/hermes-opencode-bridge/.venv/bin/python -m pytest …` from the worktree CWD (never system python).

## Decisions Made

- **A3/D-09 (shipped):** role closed set `{assistant, user, all}`; `"all"` = assistant+user ONLY. The data-driven `_ROLE_TYPES` predicate replaces the hard-coded tuple; the explicit `idle` skip is retained first as defence-in-depth (D-12). Unknown role → structured error, zero requests.
- **A2/T-14-12 (shipped):** tool-part `name` is read from the part top level; `status` from `state.status` when `state` is a dict, else `None`. A top-level `status` on the part is ignored. Only `{name, status}` is copied — tool state bodies never leak into the response.
- **Rule 2 hardening (shipped):** the role guard is `not isinstance(role, str) or role not in _ROLE_TYPES` — the isinstance check protects against unhashable caller values (e.g. `role: []`), which would otherwise raise `TypeError` instead of returning the structured error.
- **`include_tool_parts` default (shipped):** false → the `tool_parts` key is absent entirely from every message object (never `None`, never `[]`), matching the plan's must-have wording.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Missing Critical] isinstance guard on role validation**
- **Found during:** Task 2 (role validation + filter)
- **Issue:** the plan text specified only `role not in _ROLE_TYPES`; a non-string unhashable caller value (list/dict) would raise `TypeError` before the membership test, crashing instead of returning a structured error.
- **Fix:** guard changed to `not isinstance(role, str) or role not in _ROLE_TYPES`.
- **Files modified:** `plugin/tools.py`
- **Verification:** `test_unknown_role_returns_structured_error_with_zero_requests` (string role) passes; guard logic reviewed; full suite green.
- **Committed in:** `e3dbf96`

### Plan-wording corrections (empirical record)

**2. Task 1 RED count:** the plan's action text anticipated four failing tests; the empirical RED run was **3 failed / 29 passed** — `test_role_all_and_absent_role_return_assistant_and_user_only` and `test_last_text_only_ignores_role` are behavior locks (A3 pin + ignores-role pin) that pass immediately by design. Evidence: `.gsd/tdd-evidence/14-03/t1-RED.txt`.

### Project-locked adjustments (orchestrator directive, verbatim scope)

**3. STATE.md / ROADMAP untouched:** per the project-locked deviation, this executor did NOT write STATE.md and did NOT run any `gsd_run query state.*` verb (progress-derivation bug; orchestrator owns STATE.md). ROADMAP was not updated, following the 14-02 precedent.

---

**Total deviations:** 2 auto-fixed/corrected (1 Rule-2 hardening, 1 plan-wording correction) + 1 project-locked adjustment.
**Impact on plan:** all adjustments necessary for correctness or mandated by the orchestrator; no scope creep. Scope held to `plugin/tools.py` + `tests/test_read_session_messages.py` (+ this SUMMARY).

## Issues Encountered

None in-plan — the 14-01/14-02 harness (`_msg`, `FakeMessagesClient`, `_call`) absorbed all 10 new tests without new fakes, and both RED runs failed exactly on the intended keys.

**Out-of-scope observation (not acted on):** `.planning/REQUIREMENTS.md` still shows **DOE-02** as `[ ]` / "Pending" even though 14-02-SUMMARY declares it complete (`requirements-completed: [DOE-02, DOE-03, DOE-07]`). This executor's `requirements.mark-complete` run only touched DOE-04 (the one pending ID in 14-03's list). Flagged for the orchestrator / 14-04 — no REQUIREMENTS.md edit beyond the verb's own output was made.

## Hand-off to 14-04 (documentation surfaces)

1. **`plugin/README.md`** — refresh the test count (now 37 in `tests/test_read_session_messages.py`; full suite 369 passed / 16 skipped) and ensure the `read_session_messages` tool section documents `role` ({assistant, user, all}, validated, unknown → error with zero requests), `include_tool_parts` (default false → key absent; true → verbatim `{name, status}` in server order, status from `state`), and the `limit` precision guarantee (bool/non-int/≤0 rejected before any request).
2. **`plugin/COVERAGE.md`** — add/refresh the message-route row for `GET /session/{id}/message` (one query-less GET per call, GET-only surface).
3. **Root `README.md`** — refresh the test count (stale "242 passed" baseline per 14-RESEARCH Pitfall 9; real totals above).
4. **Review checks** — repo-boundary check (no persistence, no writes outside the response) and no-persistence check (tool state bodies never leave the process; only `{name, status}` is serialized).

## Self-Check: PASSED

- `14-03-SUMMARY.md` exists at `.planning/phases/14-read-only-session-messages-tool/`.
- All four task commits verified as ancestors of HEAD: `f03a037`, `e3dbf96`, `f83ba23`, `9e332f0` (FOUND each).
- Scope verified: `git diff --name-only 3a681ec..HEAD` = `plugin/tools.py` + `tests/test_read_session_messages.py` only; no deletions in any commit.
- Measured from ledger `gsd-plan-head-before-14-03` (base `3a681ec`): 4 commits, HEAD `9e332f0c29e09d0da371807472e1ce5086065f12`.

---
*Phase: 14-read-only-session-messages-tool*
*Completed: 2026-12-12*