---
phase: 14-read-only-session-messages-tool
reviewed: 2026-12-12T14:34:26Z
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
  warning: 2
  info: 3
  total: 5
  necessity: 0
status: issues_found
---

# Phase 14: Code Review Report

**Reviewed:** 2026-12-12T14:34:26Z
**Depth:** standard
**Files Reviewed:** 8
**Status:** issues_found

## Summary

Phase 14 ships the 13th registered tool `read_session_messages` (one GET, read-only) plus its 14-02/14-03 feature slices (`last_text_only`, `full_text` compaction, `role` filter, `include_tool_parts`), 26 new offline tests, and doc updates across three README surfaces. The handler core is solid: the strict `^ses_...$` gate runs before any URL interpolation (zero requests on invalid shape — verified by test), the fetch is exactly one query-less GET with zero POSTs, filtering precedes sort/slice so `limit` counts real messages only, the bool-is-int trap is handled on `limit`, the `(time.created, id)` descending sort is stable and deterministic, and the structured `ok`/`empty`/`error` envelopes match the documented contract. Offline verification: `tests/test_read_session_messages.py` + `tests/test_install.py` = 40 passed.

Two warnings: the shipped tool-schema property descriptions still describe three of the four phase-14 parameters as "Reserved in this slice" / "lands in 14-02/14-03" although the features are now implemented (contract drift on the surface Hermes actually reads), and `limit: null` is rejected while the sibling optional params `role`/`full_text` explicitly resolve `null` to their defaults — an inconsistency for the exact caller behavior the code already defends against. Three info items follow. No security findings: the id gate blocks path steering, the tool is GET-only, no secrets, no injection surface. No necessity findings: the guarded states I probed (bool-timestamp trap, idle-row exclusion as documented defence-in-depth D-12, trust-boundary id validation) either cannot be proven impossible from the repo or fall under the defence-in-depth/test-seam exclusions.

## Warnings

### WR-01: Shipped schema still labels role/last_text_only/include_tool_parts/full_text as "reserved" for future plans

**File:** `plugin/schemas.py:166-171`
**Issue:** `READ_SESSION_MESSAGES_SCHEMA` — the description surface registered with `ctx.register_tool` and consumed by the Hermes model — was written in the 14-01 slice and never updated when 14-02 shipped `last_text_only` + `full_text: false` (commits 012b486/ff55c4b) and 14-03 shipped the `role` filter + `include_tool_parts` (commits e3dbf96/9e332f0). It still says `(selectable role filtering lands in 14-03)`, `Reserved in this slice — last-assistant-text selection lands in 14-02`, `Reserved in this slice — per-message tool_parts [{name, status}] land in 14-03`, and `the false compact view lands in 14-02` — all four features work today. The tool-level description (`plugin/schemas.py:174`) likewise omits every new parameter behavior. A caller trusting this text will avoid `last_text_only`/`include_tool_parts`, or pass `role` believing it is a no-op when it actually filters — a live contract drift between the two shipped representations of the same tool (plugin/README.md:290-296 documents the correct semantics).
**Fix:** Rewrite the four property descriptions (and extend the tool-level description) to present tense, mirroring `plugin/README.md:291-296`, e.g.:

```python
"role": {"type": "string", "default": "all", "description": "One of assistant | user | all — scopes full-mode results; last_text_only ignores it; unknown value is a structured error"},
"last_text_only": {"type": "boolean", "default": False, "description": "true = return only the newest assistant text ({status, session_id, text, created, message_id}; structured {status: empty} when none)"},
"include_tool_parts": {"type": "boolean", "default": False, "description": "true = decorate each full-mode message with tool_parts [{name, status}] (status from state.status, [] when tool-free); key absent when false"},
"full_text": {"type": "boolean", "default": True, "description": "true = verbatim code points; false = whitespace-collapsed single-line-safe view (never truncated)"},
```

### WR-02: `limit: null` is rejected while sibling optional params resolve `null` to defaults

**File:** `plugin/tools.py:1676-1679`
**Issue:** The handler defensively anticipates a caller materializing explicit JSON nulls for omitted optional properties: `role` maps `None` to `"all"` (`plugin/tools.py:1685-1686`) and `full_text` maps `None` to `True` (`plugin/tools.py:1697-1698`). `limit` does not — `params.get("limit", kwargs.get("limit", 5))` returns `None` when the key is present with a null value, which then fails the `isinstance(limit, int)` check and returns `{"status": "error", "detail": "limit must be a positive integer"}` with zero requests, instead of applying the documented default 5 (`plugin/schemas.py:167`, plugin/README.md:292). Same caller behavior, two different outcomes across sibling parameters of the same tool — a spurious hard error for exactly the harness shape the code already defends against elsewhere.
**Fix:** Resolve the null like the siblings, before the type guard:

```python
limit = params.get("limit", kwargs.get("limit", 5))
if limit is None:
    limit = 5
if isinstance(limit, bool) or not isinstance(limit, int) or limit <= 0:
    ...
```

## Info

### IN-01: Boolean flags are consumed truthiness-style without type validation

**File:** `plugin/tools.py:1690-1698`
**Issue:** `last_text_only`, `include_tool_parts` and `full_text` are used directly in boolean contexts. `limit` and `role` received strict validation on this same boundary (including the bool-is-int trap), but a string `"false"` here is truthy → verbatim mode when the caller asked for compaction, and `full_text: 0` silently selects compaction. The schema declares these as `boolean` (`plugin/schemas.py:169-171`), so the harness likely coerces — hence Info, but the rigor is inconsistent with the sibling params.
**Fix:** `if not isinstance(full_text, bool): return error` (or coerce explicitly) for the three flags, matching the limit/role validation pattern.

### IN-02: `_entry_sort_key` can raise TypeError on a non-string message id

**File:** `plugin/tools.py:1627`
**Issue:** The sort key is `(created_ms or 0, entry.get("id") or "")`. If the server ever emits one entry with a numeric id among string ids, tuple comparison raises `TypeError: '<' not supported between instances of 'int' and 'str'`, which the outer `except Exception` converts to `{"status": "error", "detail": "unexpected: ..."}` — the whole call fails instead of degrading. All in-repo evidence (fixtures, `_flatten`, research) shows string ids, so this rests on judgment about server variance rather than a provable repo state.
**Fix:** `str(entry.get("id") or "")` in the sort key — one token, makes the ordering total.

### IN-03: Stale source-line count in root README

**File:** `README.md:80`
**Issue:** The project-structure block still says `tools.py — Tool implementations (~1493 lines)`; phase 14 added 212 lines and the file is now 2203 lines. The "~N lines" annotation style guarantees this rots every phase.
**Fix:** Either update to `~2200 lines` or drop the line count from the annotation.

---

_Reviewed: 2026-12-12T14:34:26Z_
_Reviewer: the agent (gsd-code-reviewer)_
_Depth: standard_
