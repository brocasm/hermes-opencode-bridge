---
phase: 15
generated_at: 2026-12-15T10:52:28Z
source_review: .planning/phases/15-prompt-settle-window/15-REVIEW.md
source_security: .planning/phases/15-prompt-settle-window/15-SECURITY-AUDIT.json
directive: PM zero-debt — fix ALL findings; no silent deferrals; TDD RED→GREEN per finding
branch: gsd/issues-8-15-16-17
checkout: /root/workspace/hermes-opencode-bridge-wt-issues (main checkout, PM worktree override)
---

# Phase 15 — Review Disposition Ledger

Every finding below is **fixed**. Zero deferrals. Every closing SHA was
verified with `git cat-file -e <sha>^{commit}` (all 14 OK at generation time).
TDD evidence: `.gsd/tdd-evidence/15-fix/` (committed with each RED/GREEN commit).

## Findings

### WR-01 — hung settle poll can outlive the settle window — **fixed**

- **RED:** `f7892dd` (test(15-fix): WR-01 RED — evidence `wr01-RED.txt`: `poll timeout 10.0 not clamped to remaining window`)
- **GREEN (closing):** `211477c` (fix(15-fix): WR-01/S-15-C — evidence `wr01-GREEN.txt`)
- **Named test:** `test_settle_hung_poll_timeout_clamped_to_remaining_window`
- **Fix:** per-poll subprocess timeout clamped to the remaining settle window:
  `timeout=min(10.0, max(0.05, settle_deadline - time.time()))` in the settle loop
  (`plugin/tools.py`). A poll that outlives the window still returns within the bound;
  pre-prompt snapshot keeps the 10s RPC timeout (outside the window).

### WR-02 — non-int pre-prompt seq → never-settles path with swallowed TypeError — **fixed**

- **RED:** `43caea7` (evidence `wr02-RED.txt`: `assert '7' is None` — raw non-int echoed)
- **GREEN (closing):** `283db41` (evidence `wr02-GREEN.txt`)
- **Named test:** `test_settle_non_int_before_snapshot_degrades_to_never_settles`
- **Fix:** pre-prompt capture validated symmetrically with the poll guard —
  `isinstance(raw_before, int) and not isinstance(raw_before, bool)`; anything else
  degrades to the documented `before is None` never-settles path (D-04), never a
  TypeError swallowed on every poll, never a raw non-int in the response.
- **Note:** GREEN commit also fixes a latent harness bug — `FakeHerdr` used
  `snap.get("state_change_seq", self.get_seq + 1)`; `dict.get` evaluates the default
  eagerly, so a non-int `get_seq` raised TypeError on every post-prompt poll. Default
  is now lazy. (Discovered while producing GREEN evidence; committed in the same
  atomic GREEN commit.)

### WR-03 — degraded poll overwrites last observed values (D-03) — **fixed**

- **RED:** `ee24f0f` (evidence `wr03-RED.txt`: `assert None == 10`)
- **GREEN (closing):** `40455af` (evidence `wr03-GREEN.txt`)
- **Named test:** `test_settle_degraded_poll_keeps_last_observed_values`
- **Fix:** `last_seq`/`last_status` overwritten only when the poll actually yielded a
  value (`if gseq is not None` / `if observed_status is not None`); a poll that succeeds
  but whose agent object lacks the fields no longer erases prior observations.

### IN-01 — dead `settled or` operand at deadline check — **fixed** (choice: REMOVE)

- **PIN:** `1cb3553` (evidence `in01-PIN.txt`; refactor pin — RED N/A: dead-code removal
  cannot change behavior, pin passes before AND after by design)
- **GREEN (closing):** `e0658fe` (evidence `in01-GREEN.txt`)
- **Named test:** `test_settle_success_breaks_fast_path_before_deadline`
- **Choice documented:** the operand was provably dead (`settled = True` is immediately
  followed by `break`, so `settled` can never be True when the deadline check runs).
  Removed rather than commented; the pin test guards the invariant the removal relies on
  (settled fast-path returns well before the deadline).

### IN-02 — non-numeric `created` silently degrades newest-first order — **fixed**

- **RED:** `ba69866` (evidence `in02-RED.txt`: numeric-string child sorted last)
- **GREEN (closing):** `ae7d128` (evidence `in02-GREEN.txt`)
- **Named test:** `test_fresh_children_numeric_string_created_sorts_bool_excluded`
- **Fix:** numeric-string `created` parsed as float for ordering; bool excluded
  (`True` → 0, not 1.0 — the review sketch's `float(True)` latent bug avoided by
  checking bool first); non-numeric still → 0 (sort-only, never in output). Docstring
  updated.

### S-15-A — unvalidated agent/title passthrough (Information Disclosure residual) — **fixed**

- **RED:** `a5432f8` (evidence `s15a-RED.txt`: raw dict leaked into response)
- **GREEN (closing):** `a215ce1` (evidence `s15a-GREEN.txt`)
- **Named test:** `test_fresh_children_passthrough_agent_title_bounded_and_str`
- **Fix:** `_passthrough_str` helper in `plugin/tools.py` — coerces herdr passthrough
  fields to str, caps at `_PASSTHROUGH_STR_LIMIT = 256` chars, preserves None
  (omission, never fabrication). Applied to `agent` and `title` in `_fresh_children` rows.

### S-15-B — `settle_timeout_ms` unbounded (DoS residual) — **fixed**

- **RED:** `92f4596` (evidence `s15b-RED.txt`: `assert 'ok' == 'error'` for 60001)
- **GREEN (closing):** `9a868a1` (evidence `s15b-GREEN.txt`)
- **Named test:** `test_settle_timeout_ms_upper_clamp_rejects_before_herdr`
- **Fix:** upper clamp 60000 ms (60 s); values above rejected with a structured error
  BEFORE any herdr invocation (same bool-first validation block as D-02); boundary 60000
  accepted. `plugin/schemas.py` description updated to `positive integer 1..60000`.

### S-15-C — DoS residual of T-15-05 (hung poll) — **fixed** (closed by WR-01)

- **Closing commit:** `211477c` (WR-01 GREEN — same root cause, same clamp; no separate
  commit needed). The per-poll timeout clamp is precisely the S-15-C remediation.

## Verification summary

- **Full suite:** `/usr/bin/python3 -m pytest -q` → **418 passed, 16 skipped**
  (baseline 411 + 7 new tests = 418 floor met; ran in the main checkout per PM
  worktree override — reproducible from this tree).
- **Tool count:** `grep -c 'ctx.register_tool(' plugin/__init__.py` → **14** (unchanged;
  S-15-A helper is a module-private function, not a registered tool).
- **SHAs:** all 14 commits verified with `git cat-file -e <sha>^{commit}` — OK.
- **Working tree:** clean at ledger generation (all fixes + evidence committed with
  explicit pathspec; `.planning/config.json` never staged).
- **Evidence files:** `.gsd/tdd-evidence/15-fix/{wr01,wr02,wr03,in01,in02,s15a,s15b}-*.txt`
  (RED/GREEN or PIN per finding, committed alongside each fix commit).

## Deferrals

None. No finding was deferred — the zero-debt directive is fully discharged.

open: 0
