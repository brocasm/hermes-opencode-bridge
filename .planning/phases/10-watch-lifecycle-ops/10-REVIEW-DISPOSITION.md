---
phase: 10-watch-lifecycle-ops
artifact: code-review disposition
review: 10-REVIEW.md (2026-12-09, depth standard, 7 files, diff base bd67d89)
review_status: issues_found (1 critical / 4 warning / 4 info / 9 total)
fix_landed: dd71f68 (dev)
suite_after_fix: 286 passed / 16 skipped (verbatim, re-run on dev after worktree cleanup)
---

# Phase 10 — Code Review Disposition

One line per finding (default: open). Fix-now lines updated with commit SHAs when the fix landed.
Gate note: verification (verifier) re-runs AFTER the landed fixes; WAKE-07 / GATE-01 flip only on green verification.

| Finding | Severity | Disposition | Reason / action |
|---|---|---|---|
| CR-01: Sticky `perm_state["permission_id"]` suppresses the fail-closed escalation of frames that carry no id of their own (watcher.py:1967-1976, 2094-2102; T-10-29/T-10-32) | BLOCKER | **FIXED** — RED `17c3751` → GREEN `8c6c6c2` | Regression test `test_cr01_sticky_permission_id_never_corroborates_later_malformed_frame` (probe scenario converted to pytest). Both corroboration sites now derive the check id ONLY from the current frame's own request; the sticky id is never read for corroboration. Malformed frames escalate fail-closed again. |
| WR-01: Escalation wake for a malformed frame publishes the previous gate's `permission_id` | WARNING | **FIXED** — RED `b2ced7c` → GREEN `67ba2ae` | Test `test_wr01_malformed_frame_wake_omits_stale_permission_id`. Both escalation tails publish the triggering request's own id, or omit the key when the frame carries none. Deviation (Rule 3): applied to both tails — review cited only the SSE site, the sweep tail carried the identical pattern. |
| WR-02: `_pending_list_carries_request` reads a 2xx dict body without a `data` key as a confirmed empty list | WARNING | **FIXED** — RED `2c006c9` → GREEN `41fb4ea` | Test `test_wr02_dict_body_without_data_is_unconfirmed_never_empty`. Missing/non-list `data` → `"unconfirmed"` (retry discipline preserved), never `"empty"` — T-10-49 fail-closed doctrine restored. |
| WR-03: After a corroborated-empty arm-time suppression, the re-sweep escalation wake loses its `permission_id` | WARNING | **FIXED** — RED `bec24b0` → GREEN `5f28f01` | Test `test_wr03_resweep_wake_after_suppression_carries_the_remaining_gate_id`. The re-sweep branch resolves the rid from the re-sweep hit itself (`_first_pending_permission_request`) and sets sticky before building the wake. |
| WR-04: Pre-arm corroborated-present escalations are corroborated twice — redundant GETs and a flap window that can suppress a just-confirmed gate | WARNING | **FIXED** — RED `5430853` → GREEN `dd71f68` | Test `test_wr04_pre_arm_present_corroborates_once_no_double_read`. `pre_arm_present` flag skips the wake-time re-corroboration, scoped to `"present"` only (`"unconfirmed"` still re-reads). Deviation (Rule 3): RED pins the defect via GET-count assertions rather than a timing-dependent flap repro, since the fix removes the second read entirely. |
| IN-01: `tree_arm_high_water` is persisted to the cursor but never read | INFO | DEFERRED | Non-behavioral dead-key cleanup; fold into a follow-up phase (no gate impact). |
| IN-02: README's blanket exit contract omits the `--help` carve-out | INFO | DEFERRED | Doc polish (--help keeps exit 0 per 10-11); fold into the next docs pass. |
| IN-03: Pre-arm events are consumed without a cursor advance — deliberate, but every re-delivery re-pays the corroboration GETs | INFO | ACCEPTED | Documented deliberate trade-off; no action. |
| IN-04: Verbatim guidance runner exercises `--message` with `--decision once`, a pairing the CLI ignores | INFO | DEFERRED | Test-fidelity nit; the runner still proves the documented command executes verbatim. |

Fix lane: `gsd-code-fixer` dispatch (default --fix scope = Critical + Warning) — COMPLETE, 5/5, report `10-REVIEW-FIX.md`. TDD per the 10-09/10-10/10-11 precedent; suite floor grew 281/16 → 286/16 (+5 = exactly the five new regression tests). Deviations: 2 (Rule 3), both recorded in `10-REVIEW-FIX.md` above.

## Carried-over from prior review (disposition cc53a69, 12 findings)

Superseded by gap closure (resolved, per the incremental review's verified-OK list):
- Prior CR-01 (GATE-01 CLI argv) → fixed by 10-11, subprocess-proven.
- Prior CR-02 (escalation on resolved/transient permissions) → fixed by 10-09/10-10 (corroboration + suppression).
- Prior WR-04 (answer cap counted resolved/skipped) → resolved; `answer_count` only on real answers (verified).
- Prior WR-05 (source-scan test enshrining the broken E-28 shape) → replaced by 10-11 behavioural dispatch proof.

Carried over as OPEN — outside the incremental diff scope (unchanged regions), NOT addressed by 10-09/10-10/10-11 or by the dd71f68 fix lane; to be dispositioned by a follow-up review/fix lane before phase close:
| Prior finding | Severity | Current status (orchestrator spot-check) |
|---|---|---|
| WR-01: registry/cursor read-modify-write has no file lock | WARNING | STILL PRESENT — no flock/fcntl anywhere in `plugin/watcher.py` |
| WR-02: `cancel_watch` can mark a newer arm's registry entry cancelled | WARNING | carried — `cancel_watch` lives in `plugin/tools.py:748`; re-verify |
| WR-03: `cancel_watch` probe-then-SIGTERM TOCTOU (recycled pid) | WARNING | carried — mark-then-probe design in place; residual window re-verify |
| IN-01: in-stream escalation wake hardcodes `auto_answered: False` | INFO | carried — re-verify |
| IN-02: `_validate_request_id` error message overstates accepted format | INFO | carried — re-verify |
| IN-03: phantom persisted field `cursor["types"]` | INFO | carried — write confirmed at `watcher.py:1839`; read not confirmed |
| IN-04: direct CLI entry never validates `--until` values | INFO | carried — re-verify |
| IN-05: `test_install.py` fragile registration indices, no `pilot_workflow` assertion | INFO | carried — re-verify |