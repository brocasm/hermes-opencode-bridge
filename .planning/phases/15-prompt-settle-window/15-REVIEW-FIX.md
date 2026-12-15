---
phase: 15
fixed_at: 2026-12-15T10:52:28Z
review_path: .planning/phases/15-prompt-settle-window/15-REVIEW.md
security_audit: .planning/phases/15-prompt-settle-window/15-SECURITY-AUDIT.json
iteration: 1
findings_in_scope: 8
fixed: 8
skipped: 0
status: all_fixed
---

# Phase 15: Code Review Fix Report

**Fixed at:** 2026-12-15T10:52:28Z
**Source review:** `.planning/phases/15-prompt-settle-window/15-REVIEW.md` (+ `15-SECURITY-AUDIT.json` residuals)
**Iteration:** 1
**Directive:** PM zero-debt — fix ALL findings (WR-01..03, IN-01..02, S-15-A..C); no silent deferrals.
**Execution:** main checkout `gsd/issues-8-15-16-17` (PM worktree override — no isolated worktree, no temp branch).

**Summary:**
- Findings in scope: 8 (WR-01, WR-02, WR-03, IN-01, IN-02, S-15-A, S-15-B, S-15-C)
- Fixed: 8
- Skipped: 0
- Deferred: 0

## Fixed Issues

### WR-01: Hung settle poll can outlive the settle window
**Files modified:** `plugin/tools.py`, `tests/test_prompt_session.py`
**Commits:** RED `f7892dd` → GREEN `211477c`
**Named test:** `test_settle_hung_poll_timeout_clamped_to_remaining_window`
**Applied fix:** per-poll subprocess timeout clamped to remaining window
(`min(10.0, max(0.05, settle_deadline - time.time()))`).

### WR-02: Non-int pre-prompt seq → swallowed TypeError, never-settles + raw echo
**Files modified:** `plugin/tools.py`, `tests/test_prompt_session.py`
**Commits:** RED `43caea7` → GREEN `283db41`
**Named test:** `test_settle_non_int_before_snapshot_degrades_to_never_settles`
**Applied fix:** capture validated symmetrically with poll guard (int, not bool);
non-int degrades to documented `before=None` never-settles path. GREEN also fixes
latent `FakeHerdr` eager-default bug (`dict.get` default evaluated eagerly →
TypeError on non-int `get_seq`).
**Human verification recommended:** logic-level fix (semantics pinned by named test
+ full suite; confirm per verifier convention).

### WR-03: Degraded poll erases last observed seq/status (D-03)
**Files modified:** `plugin/tools.py`, `tests/test_prompt_session.py`
**Commits:** RED `ee24f0f` → GREEN `40455af`
**Named test:** `test_settle_degraded_poll_keeps_last_observed_values`
**Applied fix:** overwrite `last_seq`/`last_status` only when the poll yielded a value.
**Human verification recommended:** logic-level fix.

### IN-01: Dead `settled or` operand at deadline check
**Files modified:** `plugin/tools.py`, `tests/test_prompt_session.py`
**Commits:** PIN `1cb3553` → REMOVAL `e0658fe`
**Named test:** `test_settle_success_breaks_fast_path_before_deadline`
**Applied fix:** choice = REMOVE (provably dead: `settled=True` immediately followed by
`break`). Refactor pin passes before AND after (RED N/A for dead-code removal).

### IN-02: Non-numeric `created` silently degrades newest-first order
**Files modified:** `plugin/tools.py`, `tests/test_prompt_session.py`
**Commits:** RED `ba69866` → GREEN `ae7d128`
**Named test:** `test_fresh_children_numeric_string_created_sorts_bool_excluded`
**Applied fix:** numeric-string `created` → float for ordering; bool excluded before
float parse (avoids sketch's `float(True)=1.0` bug); non-numeric → 0; docstring updated.

### S-15-A: Unvalidated agent/title passthrough (Information Disclosure residual)
**Files modified:** `plugin/tools.py`, `tests/test_prompt_session.py`
**Commits:** RED `a5432f8` → GREEN `a215ce1`
**Named test:** `test_fresh_children_passthrough_agent_title_bounded_and_str`
**Applied fix:** `_passthrough_str` — coerce to str, 256-char cap, None preserved.

### S-15-B: `settle_timeout_ms` unbounded (DoS residual)
**Files modified:** `plugin/tools.py`, `plugin/schemas.py`, `tests/test_prompt_session.py`
**Commits:** RED `92f4596` → GREEN `9a868a1`
**Named test:** `test_settle_timeout_ms_upper_clamp_rejects_before_herdr`
**Applied fix:** upper clamp 60000 ms, structured error before any herdr call; boundary
60000 accepted; schema description updated.

### S-15-C: DoS residual of T-15-05 (hung poll)
**Closing commit:** `211477c` (WR-01 GREEN — same root cause; the clamp IS the remediation).

## Skipped Issues

None.

## Verification

- Ran in the **main checkout** (`/root/workspace/hermes-opencode-bridge-wt-issues`,
  branch `gsd/issues-8-15-16-17`) — PM worktree override; results reproducible from
  this tree (no worktree teardown).
- Full suite: `/usr/bin/python3 -m pytest -q` → **418 passed, 16 skipped** (baseline
  411 + 7 new tests; floor ≥ 418 met).
- Tool count: `grep -c 'ctx.register_tool(' plugin/__init__.py` → **14** (unchanged).
- All 14 closing/RED SHAs verified: `git cat-file -e <sha>^{commit}` → OK.
- Per-fix Tier 1 (re-read) + Tier 2 (ast.parse + named test) passed for every fix;
  evidence in `.gsd/tdd-evidence/15-fix/`.
- Working tree clean at report time (ledger + this report are workflow artifacts,
  left uncommitted for the orchestrator/PM per convention).

---

_Fixed: 2026-12-15T10:52:28Z_
_Fixer: the agent (gsd-code-fixer)_
_Iteration: 1_
