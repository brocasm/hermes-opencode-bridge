---
phase: 14-read-only-session-messages-tool
fixed_at: 2026-12-12T15:05:00Z
review_path: /root/workspace/hermes-opencode-bridge-wt-phase14/.planning/phases/14-read-only-session-messages-tool/14-REVIEW.md
iteration: 1
findings_in_scope: 2
fixed: 2
skipped: 0
status: all_fixed
---

# Phase 14: Code Review Fix Report

**Fixed at:** 2026-12-12T15:05:00Z
**Source review:** /root/workspace/hermes-opencode-bridge-wt-phase14/.planning/phases/14-read-only-session-messages-tool/14-REVIEW.md
**Iteration:** 1

**Summary:**
- Findings in scope: 2 (WR-01, WR-02 — critical_warning scope; IN-01..IN-03 out of scope, untouched)
- Fixed: 2
- Skipped: 0

## Fixed Issues

### WR-01: Shipped schema still labels role/last_text_only/include_tool_parts/full_text as "reserved" for future plans

**Files modified:** `plugin/schemas.py`
**Commit:** `8b4f14c`
**Status:** fixed
**Applied fix:** Rewrote the four property descriptions of `READ_SESSION_MESSAGES_SCHEMA` from "Reserved in this slice / lands in 14-02/14-03" future-tense language to present-tense semantics mirroring `plugin/README.md:291-296` (role scopes full-mode results and last_text_only ignores it; last_text_only returns the newest assistant text envelope with structured `{status: empty}`; include_tool_parts decorates full-mode messages with `[{name, status}]`, key absent when false; full_text=false is the whitespace-collapsed never-truncated view). Extended the tool-level description with a "Modes:" sentence covering all four behaviors. No test pinned the old wording (`test_schema_declares_doe01_parameters` asserts only key set, `required`, and defaults), so no test change was required.

### WR-02: `limit: null` is rejected while sibling optional params resolve `null` to defaults

**Files modified:** `plugin/tools.py`, `tests/test_read_session_messages.py`
**Commit:** `39cca97`
**Status:** fixed: requires human verification
**Applied fix:** Added `if limit is None: limit = 5` between the params extraction and the type guard in `read_session_messages`, mirroring the sibling `role` (None → `"all"`) and `full_text` (None → `True`) resolutions. The bool-first precision order is preserved: the None branch matches only actual `None`, so `True` falls through untouched and is still rejected first by `isinstance(limit, bool)` in the guard. Added named test `test_limit_null_resolves_to_default_five` (explicit `limit: null` over 7 real messages → default 5 newest, one GET, zero POSTs); the existing `test_limit_rejects_bool_float_string_and_nonpositive` (True, 5.0, "5", 0, -1 → structured error, zero requests) still passes unchanged. GET-only strict scope preserved: no new verbs, no pagination.

## Verification

**Where gates ran:** the orchestrator-scoped checkout `/root/workspace/hermes-opencode-bridge-wt-phase14` on branch `gsd/phase-14-read-session-messages` (explicitly instructed: no worktree creation, no branch operations). Numbers below are reproducible from this checkout.

- Tier 1 (re-read): both edited sections confirmed present and intact; registration count still 13 (`grep -v '^\s*#' plugin/__init__.py | grep -c 'ctx.register_tool('`).
- Tier 2 (syntax): `ast.parse` OK on `plugin/schemas.py`, `plugin/tools.py`, `tests/test_read_session_messages.py`.
- Quick file (after each fix): `tests/test_read_session_messages.py` + `tests/test_install.py` → 40 passed (WR-01), 41 passed (WR-02, +1 new test).
- Full suite floor (after both fixes, required by orchestrator): **370 passed, 16 skipped, 0 failed** in 29.41s — floor ≥369/16/0 met (370 > 369 due to the new WR-02 test).
- WR-02 is a conditional/state-handling logic change → flagged "requires human verification" per fixer policy; the targeted tests above are the semantic evidence (null → default 5; True still rejected).
- `.planning/config.json` (pre-existing local modification) was NOT staged in either commit; no push, no PR, no branch operations performed.

## Skipped Issues

None.

---

_Fixed: 2026-12-12T15:05:00Z_
_Fixer: the agent (gsd-code-fixer)_
_Iteration: 1_
