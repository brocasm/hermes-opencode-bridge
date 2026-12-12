---
phase: 14-read-only-session-messages-tool
reviewed: 2026-12-12T16:10:00Z
depth: standard
files_reviewed: 8
files_reviewed_list:
  - plugin/schemas.py
  - plugin/tools.py
  - plugin/__init__.py
  - tests/test_read_session_messages.py
  - tests/test_install.py
  - plugin/README.md
  - plugin/COVERAGE.md
  - README.md
findings:
  critical: 0
  warning: 0
  info: 4
  total: 4
  necessity: 0
status: issues_found
---

# Phase 14: Code Review Report (iteration 2 — fix verification)

**Reviewed:** 2026-12-12T16:10:00Z
**Depth:** standard
**Files Reviewed:** 8
**Status:** issues_found

## Summary

Re-review at HEAD (`gsd/phase-14-read-session-messages`, suite 370 passed / 16 skipped / 0 failed; the two in-scope test files re-run at 41 passed). Both prior warnings are **verified resolved** against the actual code, and neither fix commit introduces a regression:

- **WR-01 → fixed** (`8b4f14c`, `plugin/schemas.py`): the four property descriptions and the tool-level description now state shipped semantics in present tense. Each claim was cross-checked against the handler: `role` scopes full mode and errors on unknown values (`tools.py:1690-1695`), `last_text_only` returns the newest assistant text with `{status: empty}` when none (`tools.py:1725-1742`), `include_tool_parts` decorates with `{name, status}` from `state.status`, `[]` when tool-free, key absent when false (`tools.py:1765-1766`, `_entry_tool_parts`), `full_text: false` collapses whitespace without truncation (`tools.py:1630-1634`, `_compact_text`). The descriptions now agree with `plugin/README.md:291-296` — the contract drift between the two shipped representations is closed.
- **WR-02 → fixed** (`39cca97`, `plugin/tools.py` + new test): `limit` resolves an explicit `null` to the default 5 (`tools.py:1681-1682`) exactly like the sibling optional params `role` (`tools.py:1691-1692`) and `full_text` (`tools.py:1703-1704`). The bool-first precision order is untouched — `True` does not hit the `None` branch and is still rejected by the unchanged guard at `tools.py:1683-1685`. The new test `test_limit_null_resolves_to_default_five` (`tests/test_read_session_messages.py:750-765`) asserts 7 real messages → the 5 newest, exactly one GET, zero POSTs, and it passes.

No new Critical or Warning findings. Four Info items remain open: two carried unchanged from the prior review (out of the fix scope), one carried and slightly extended (root-README metrics went stale again, this time as a side effect of the WR-02 fix adding a test), and one small new doc gap introduced by the WR-02 fix itself (the new null-resolution behavior is undocumented on the schema surface). No necessity findings (reference `necessity-review.md` read; no guarded state could be proven impossible from the repo — the id shape gate and role set are trust-boundary guards, the idle-row exclusion is documented defence-in-depth D-12).

## Fix Verification

| ID | Commit | Verdict | Evidence |
|----|--------|---------|----------|
| WR-01 | `8b4f14c` | **fixed** | `plugin/schemas.py:167-171,174` — no "Reserved in this slice" / "lands in 14-0x" text remains; descriptions match handler behavior and `plugin/README.md:291-296` |
| WR-02 | `39cca97` | **fixed** | `plugin/tools.py:1681-1682` null→5 before the bool-first guard; `tests/test_read_session_messages.py:750-765` passes; `test_limit_rejects_bool_float_string_and_nonpositive` still passes (True rejected) |

Fix-commit regression scan: `8b4f14c` touches descriptions only (no schema shape/keys/defaults changed — required list, types, defaults intact). `39cca97` inserts a pure `None`-resolution branch (no reordering of the bool guard) and appends one test using the file's existing `_call`/`_msg` harness. No regressions found.

## Info

### IN-01: Boolean flags are consumed truthiness-style without type validation

**File:** `plugin/tools.py:1696-1704`
**Issue:** Carried unchanged from the prior review (explicitly out of the fix scope). `last_text_only`, `include_tool_parts` and `full_text` are used directly in boolean contexts — a string `"false"` is truthy → verbatim mode when the caller asked for compaction, and `full_text: 0` silently selects compaction. `limit` and `role` received strict validation on this same boundary (including the bool-is-int trap and now null resolution), so the rigor is inconsistent across sibling params of one tool. The schema declares all three as `boolean` (`plugin/schemas.py:169-171`), so the harness likely coerces — hence Info.
**Fix:** `if not isinstance(full_text, bool): return error` (or coerce explicitly) for the three flags, matching the limit/role validation pattern.

### IN-02: `_entry_sort_key` can raise TypeError on a non-string message id

**File:** `plugin/tools.py:1627`
**Issue:** Carried unchanged from the prior review. The sort key is `(created_ms or 0, entry.get("id") or "")`. If the server ever emits one entry with a numeric id among string ids, tuple comparison raises `TypeError: '<' not supported between instances of 'int' and 'str'`, which the outer `except Exception` (`tools.py:1772-1773`) converts to `{"status": "error", "detail": "unexpected: ..."}` — the whole call fails instead of degrading. All in-repo evidence (fixtures, `_flatten`, research) shows string ids, so this rests on judgment about server variance rather than a provable repo state.
**Fix:** `str(entry.get("id") or "")` in the sort key — one token, makes the ordering total.

### IN-03: Stale metrics in root README — line count and suite count (extended by the WR-02 fix)

**File:** `README.md:80,82`
**Issue:** Carried from the prior review and now worse: line 80 still says `tools.py — Tool implementations (~1493 lines)`; the file is 2209 lines. Line 82 says `tests/ — Offline test suite (369 passed, 16 skipped)` — the WR-02 fix commit added one test, so the suite is now 370 passed; the fix itself invalidated the count the same day. The "~N lines" and "N passed" annotation style guarantees both rot every phase.
**Fix:** Update to `~2200 lines` and `370 passed, 16 skipped`, or drop both volatile counts from the annotation.

### IN-04: New `limit` null-resolution behavior is undocumented on the schema/README surfaces

**File:** `plugin/schemas.py:167`
**Issue:** Introduced by the WR-02 fix. `plugin/schemas.py:167` still says `limit` accepts `positive integer only`, but the handler now accepts an explicit `null` and resolves it to the default 5 (`plugin/tools.py:1681-1682`); `plugin/README.md:292` enumerates the rejected types (bool, float, string, ≤0) without mentioning that `null` resolves to the default, unlike `role`/`full_text` whose defaults it documents. The behavior is correct and tested; only its contract text lags — the same schema-surface drift pattern WR-01 was fixed for, at one-ninth the scale.
**Fix:** Extend the description: `"Number of newest messages returned; applied client-side after filtering (positive integer only; an explicit null resolves to the default 5)"` and mirror it in `plugin/README.md:292`.

---

_Reviewed: 2026-12-12T16:10:00Z_
_Reviewer: the agent (gsd-code-reviewer)_
_Depth: standard_
