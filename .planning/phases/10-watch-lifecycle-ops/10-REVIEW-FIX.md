---
phase: 10
fixed_at: 2026-12-09T21:38:16Z
review_path: .planning/phases/10-watch-lifecycle-ops/10-REVIEW.md
iteration: 1
findings_in_scope: 5
fixed: 5
skipped: 0
status: all_fixed
---

# Phase 10: Code Review Fix Report (incremental review — wake-time permission corroboration)

**Fixed at:** 2026-12-09T21:38:16Z
**Source review:** `.planning/phases/10-watch-lifecycle-ops/10-REVIEW.md`
**Iteration:** 1

**Summary:**
- Findings in scope: 5 (CR-01 blocker, WR-01..WR-04 warnings)
- Fixed: 5
- Skipped: 0

## Verification

Gates ran in the isolated worktree (`.claude/worktrees/rf-10-1210843-1796851385`,
branch `gsd-reviewfix/10-1210843`), then `dev` was fast-forwarded `900fdc1 → dd71f68`
and the worktree/branch/sentinel were removed. The suite was re-run verbatim on the
main checkout AFTER cleanup, so the numbers are reproducible from `dev @ dd71f68`.

- Verbatim command: `env -u PYTHONPATH -u PYTHONHOME /usr/bin/python3 -m pytest tests/ -q`
- Baseline (pre-fix, worktree): **281 passed, 16 skipped**
- Final (post-fix, main checkout on `dev`): **286 passed, 16 skipped** (+5 = the five new regression tests; floor only grew)
- Per-finding RED runs failed first (exit 2 vs 0 / stale key published / `'empty' == 'unconfirmed'` / `KeyError: 'permission_id'` / `2 == 1` GET count), each flipped to green by its minimal fix.

## Fixed Issues

### CR-01: sticky `permission_id` corroborated a later malformed frame
**Files modified:** `plugin/watcher.py`, `tests/test_permission_gate.py`
**RED commit:** `17c3751` — `test_cr01_sticky_permission_id_never_corroborates_later_malformed_frame`
**GREEN commit:** `8c6c6c2`
**Applied fix:** both corroboration sites (SSE dispatch and the arm-time sweep handoff) now
derive the check id ONLY from the current frame/member's own request
(`_cid = request.get("id") if isinstance(request, dict) else None`); `perm_state["permission_id"]`
is never read for corroboration. A malformed frame (no id of its own) escalates fail-closed
instead of being corroborated against the answered gate's confirmed-empty lists (which
suppressed it and advanced the cursor → exit 2 timeout, no wake).

### WR-01: escalation wake published the stale sticky `permission_id`
**Files modified:** `plugin/watcher.py`, `tests/test_permission_gate.py`
**RED commit:** `b2ced7c` — `test_wr01_malformed_frame_wake_omits_stale_permission_id`
**GREEN commit:** `67ba2ae`
**Applied fix:** both escalation wake tails (SSE + arm-time sweep) publish the triggering
request's own id (`request.get("id")`) and omit the key when the frame/member request
carries none. The re-sweep tail is covered by the WR-03 fix (id resolved from the re-sweep hit).

### WR-02: dict body without a `data` key read as confirmed-empty
**Files modified:** `plugin/watcher.py`, `tests/test_permission_gate.py`
**RED commit:** `2c006c9` — `test_wr02_dict_body_without_data_is_unconfirmed_never_empty`
**GREEN commit:** `41fb4ea`
**Applied fix:** `_pending_list_carries_request` no longer defaults a missing `"data"` key to
`[]` (`payload.get("data")` → None → not a list → retry → `"unconfirmed"`). A 2xx dict body
without a list under `"data"` (and a bare list still tolerated) is unreadable per T-10-49 —
never `"empty"`, so it can no longer suppress a wake.

### WR-03: re-sweep wake after suppression lost its `permission_id`
**Files modified:** `plugin/watcher.py`, `tests/test_permission_gate.py`
**RED commit:** `bec24b0` — `test_wr03_resweep_wake_after_suppression_carries_the_remaining_gate_id`
**GREEN commit:** `5f28f01`
**Applied fix:** the re-sweep remaining-gate branch resolves the rid from the re-sweep hit
itself (`_first_pending_permission_request(client, member2)`), sets `perm_state["permission_id"]`
before building the wake, and publishes it — no longer depending on the sticky id that a
preceding corroborated-empty suppression reset to None.

### WR-04: pre-arm corroborated-present gate corroborated twice
**Files modified:** `plugin/watcher.py`, `tests/test_permission_gate.py`
**RED commit:** `5430853` — `test_wr04_pre_arm_present_corroborates_once_no_double_read`
**GREEN commit:** `dd71f68`
**Applied fix:** the pre-arm branch records when its corroboration returned `"present"`
(`pre_arm_present`); the wake-time block skips the re-corroboration entirely in that case.
Closes the redundant 4-GET-per-pre-arm-escalation cost and the flap window where the second
read could suppress a gate just confirmed present. Per the reviewer's guidance the skip is
scoped to `"present"` only; `"unconfirmed"` still re-reads at wake time.

## Deviations (Rule 3)

1. **WR-01 fixed at both escalation tails** (SSE + arm-time sweep); the review cited only the
   SSE site (watcher.py:1984-1993). The sweep tail carried the identical stale-exposure pattern
   (a gate auto-answered from the replay batch before the arm sweep could leave a stale sticky
   id for a malformed handoff); same one-line doctrine applied.
2. **WR-04 RED test pins the defect via GET-count assertions** (global `/permission/request`
   read exactly once; per-session list not re-read at wake time) rather than a timing-dependent
   flap reproduction — the fix removes the second read entirely, which is what closes the flap
   window. The wake contract (exit 0, blocked, `permission_id == "per_1"`, zero POSTs) is
   asserted in the same test.

No other deviations. IN-01..IN-04 and carried-over prior-round findings untouched.

## Untouched (per task constraints)

- `REQUIREMENTS.md`, `ROADMAP.md`, `STATE.md`, `10-VERIFICATION.md`, `10-REVIEW.md`,
  `10-REVIEW-DISPOSITION.md` — not modified.
- `.planning/config.json`, `.planning/state.json`, `.planning/config.json.bak-*`,
  `.planning/research/.cache/`, `.planning/PILOT-TODO.md` — left dirty/untracked exactly as found.
- This report is intentionally NOT committed (orchestrator handles documentation commits).

---

_Fixed: 2026-12-09T21:38:16Z_
_Fixer: the agent (gsd-code-fixer)_
_Iteration: 1_
