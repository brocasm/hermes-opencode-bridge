---
phase: 13-wake-classification-correctness
reviewed: 2026-12-12T09:30:00Z
depth: standard
files_reviewed: 10
files_reviewed_list:
  - plugin/session_state.py
  - plugin/tools.py
  - plugin/watcher.py
  - plugin/README.md
  - plugin/COVERAGE.md
  - tests/test_session_state.py
  - tests/test_watcher.py
  - tests/test_tree_watch.py
  - tests/test_smoke_cleanup.py
  - tests/test_smoke_e2e.py
findings:
  critical: 0
  warning: 1
  info: 5
  total: 6
  necessity: 0
status: issues_found
---

# Phase 13: Code Review Report

**Reviewed:** 2026-12-12T09:30:00Z
**Depth:** standard
**Files Reviewed:** 10
**Status:** issues_found

## Summary

Phase 13 delivers a single shared terminal predicate (`plugin/session_state.is_terminal`), the WAKE-12 `parent_supervising` classification at four wake sites with bounded `parent_last_message` enrichment, WAKE-13 strict `idle > time.busy` semantics on both the watcher and the tool side, and the smoke-tab-close fix (tab-scoped cleanup, never a workspace close). The `.gsd/tdd-evidence/*` transcripts were treated as supporting context, not review targets.

Overall the implementation is solid. The adversarial pass found **no Critical issues**:

- **Security:** every REST path interpolation is guarded — public boundaries use the strict `^ses_[A-Za-z0-9_-]+$` regex (`tools.py`) and internal paths use `_GENERIC_ID_RE` / `_validate_session_id_generic` before any f-string into a URL (`_session_payload`, `_parent_last_message`, `resolve_tree`, `_validate_request_id`). The /message enrichment path validates the session id *before* client use (tested exhaustively in `test_parent_last_message_invalid_id_never_raises`, including `../etc`). All classification/enrichment paths are GET-only — `fake.posts == []` is asserted at every wake site, and no form or permission is ever auto-answered. No secrets, no injection surface, no unsafe deserialization (responses parsed defensively with `isinstance` checks at every layer).
- **Correctness:** the classification semantics match the locked SPEC — outcome checked before timestamps, `updated` strictly greater than parent `idle` (tested at the equal/older boundary), terminal descendants never active, zero active children preserves the pre-change `done` wake byte-for-byte (AC3 golden pinned against a captured pre-edit line). All four classification sites (arm-time, in-stream, SSE-close, SSE-error) are covered by tests, as are the omission-only enrichment failure modes and the ≥1-child budget trim.
- **Docs:** `README.md` and `COVERAGE.md` were checked against the code — the wake contract tail order (`stale, tree, parent_last_message, parent_last_message_id, gate, …`), the 600-code-point / CR-LF / idle-and-reasoning-skip enrichment bounds, and the "children only when ≥1 active child" rule all match `_build_payload` / `_attach_tree` / `_parent_last_message` exactly. The `261211-wtn` smoke cleanup is fully covered by the mocked-herdr contract tests (`test_smoke_cleanup.py`) and the workspace close is verifiably gone from the smoke path.
- **Necessity:** `/root/.config/opencode/gsd-core/references/necessity-review.md` was read. No necessity findings — the guards reviewed all defend real states (HTTP/network data crossing a trust boundary, or a documented API contract), and none is an impossible-state guard on a provably local invariant. Several candidate necessity items (e.g. `_supervising_children` ignoring `tree_state`, exit-2 semantics, done-event cursor consumption) were already adjudicated as deliberate, documented PO decisions and were not re-raised.

The single Warning is an inconsistency in hardening inside the one predicate the whole phase was built to share, and the Info items are dead code, doc drift, and a budget-unit mismatch. None blocks the phase.

## Warnings

### WR-01: Shared terminal predicate accepts `bool` as a numeric timestamp — asymmetric with every other numeric guard in the phase

**File:** `plugin/session_state.py:43-45` (see also `plugin/watcher.py:1004-1009`)
**Category:** consistency / edge semantics
**Issue:** `is_terminal` gates `idle`/`busy` with `isinstance(x, (int, float))` only. Since `bool` subclasses `int`, a payload like `{"time": {"idle": True, "busy": False}}` classifies as terminal (`1 > 0`) and a `bool` busy passes the "busy set" check. This violates the phase's locked semantic ("non-numeric values are never terminal") for the *one* predicate that both classifiers delegate to, while every other numeric guard written in this same phase explicitly excludes bool: `resolve_tree` (`watcher.py:772-773`), `_tree_high_water` (`watcher.py:829`), `_active_children` (`watcher.py:1009`), `_stale_state`. Notably `test_active_children_strict_updated_adjacency` asserts a bool child `busy` is "NOT active", so the child side of WAKE-12 is protected and the parent side is not. Additionally, in `_active_children` a `bool` child `time.idle` passes the "idle must be absent/non-numeric" check and is treated as absent. Unreachable from a well-formed OpenCode server (timestamps are ints), so not Critical — but the asymmetry is in the shared code path and the test matrix (`tests/test_session_state.py` `_MATRIX_CASES`) has no bool case to pin either behavior.
**Fix:**
```python
if not isinstance(idle, (int, float)) or isinstance(idle, bool):
    return False
if not isinstance(busy, (int, float)) or isinstance(busy, bool):
    return False
```
Mirror the `not isinstance(x, bool)` guard in `_active_children`'s idle-absence check, and add two bool rows to `_MATRIX_CASES` so the matrix pins the semantics.

## Info

### IN-01: `TERMINAL_OUTCOMES` is dead in production and duplicated in `watcher._match_outcome`

**File:** `plugin/session_state.py:25`; `plugin/watcher.py:1211-1216` (`_match_outcome`)
**Issue:** `TERMINAL_OUTCOMES = ("succeeded", "failed", "interrupted")` is defined at the module that owns the shared semantics, but no production code consumes it — `is_terminal` deliberately ignores `outcome` (OQ2), and `_match_outcome` in `watcher.py` re-lists the same three literals inline. The only consumer is a test assertion (`tests/test_session_state.py:68`). Two copies of the terminal-outcome vocabulary can drift (e.g. if OpenCode adds a terminal outcome), and the constant gives a false impression that the predicate uses it.
**Fix:** Either delete the constant, or have `_match_outcome` import `session_state.TERMINAL_OUTCOMES` instead of re-listing the literals.

### IN-02: `_api_session_status` docstring claims a `blocked` mapping the function cannot produce

**File:** `plugin/tools.py:917-932`
**Issue:** The docstring (carried through the WAKE-13 rewrite) says the function maps to `done|blocked|working|unknown` and that "A pending ask-user form means blocked", but the body can only return `done | working | unknown` — the `blocked` classification lives in the `oneshot_session` api-mode poll loop, which consults pending forms separately. A maintainer relying on the docstring would expect `blocked` from this helper and could wire the wrong call site.
**Fix:** Rewrite the docstring: `done|working|unknown` only, and one sentence noting the `blocked` mapping is the caller's responsibility (pending-form check in the `oneshot_session` poll loop).

### IN-03: Unreachable guard `if not text:` in `_parent_last_message`

**File:** `plugin/watcher.py:701`
**Issue:** `text` at that point is `"\n".join(parts)` where every member is a non-empty stripped `part["text"]` — the scan only appends after `txt = part.get("text")` passes truthiness and strip. `"\n".join` of at least one non-empty string is never empty, so the `return (None, None)` branch is dead. Harmless, but it suggests a failure mode the code above already prevents and invites a future reader to "fix" the join instead.
**Fix:** Drop the branch, or keep it and add a brief comment that it is defensive-only; if kept, add a unit case pinning it.

### IN-04: `updated` type tolerance differs between `_tree_high_water` and `resolve_tree`/`_active_children`

**File:** `plugin/watcher.py:829` vs `watcher.py:772-773` / `watcher.py:1009`
**Issue:** `_tree_high_water` accepts only `isinstance(upd, int)` for the arm-boundary high-water mark, while `resolve_tree` and `_active_children` accept `int | float`. A server returning `updated` as a float (JSON numbers are not typed) would contribute no high water and be treated as "missing/zero" — fail-open toward the corroborating path by design, so no wake is lost, but two sibling phase-13 guards on the same field disagree. Booleans are correctly excluded in both.
**Fix:** Align `_tree_high_water` on `isinstance(upd, (int, float)) and not isinstance(upd, bool)`.

### IN-05: Concise-budget trim measures escaped-JSON length while the enrichment cap counts code points

**File:** `plugin/watcher.py:2929-2933` (`main()` trim) vs `watcher.py:112` / `_PARENT_MESSAGE_LIMIT` usage
**Issue:** `json.dumps` defaults to `ensure_ascii=True`, so a non-ASCII `parent_last_message` (600 code points of e.g. `é`) serializes to ~3600 characters while the 600-code-point cap looks satisfied. The `main()` trim can only pop `tree.children` (≥1 kept), so a long non-ASCII enrichment yields a wake line far beyond the 1000-char concise budget. The phase already accepts exceeding the budget with a locked 600-code-point *ASCII* message (measured 1410 chars in `test_parent_supervising_message_budget_measured`, which trades the budget for the "prefix truncation can never eat a contractual key" ordering guarantee), so this is an untested escalation of an accepted property, not a new contract break — but it is undocumented.
**Fix:** Document in the README wake-payload paragraph (or a code comment at the trim) that the 1000-char concise budget is best-effort and that non-ASCII enrichment inflates the rendered line ~6×; optionally re-slice the enrichment text against the rendered budget before serialization.

---

_Reviewed: 2026-12-12T09:30:00Z_
_Reviewer: the agent (gsd-code-reviewer)_
_Depth: standard_
