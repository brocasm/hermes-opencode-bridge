---
phase: 10-watch-lifecycle-ops
artifact: code-review disposition
review: 10-REVIEW.md (2026-12-09, depth standard, 7 files, diff base bd67d89)
review_status: issues_found (1 critical / 4 warning / 4 info / 9 total)
---

# Phase 10 — Code Review Disposition

One line per finding (default: open). Fix-now lines are updated with commit SHAs when the fix lands.
Gate note: verification (verifier) runs AFTER CR-01..WR-04 fixes; WAKE-07 / GATE-01 flip only on green verification.

| Finding | Severity | Disposition | Reason / action |
|---|---|---|---|
| CR-01: Sticky `perm_state["permission_id"]` suppresses the fail-closed escalation of frames that carry no id of their own (watcher.py:1967-1976, 2094-2102; T-10-29/T-10-32) | BLOCKER | OPEN → fix-now | Proven live (probe /tmp/opencode/probe_f1.py): a malformed `permission.asked` after a handled gate gets its escalation suppressed AND its cursor advanced (exit 2 timeout, no wake) instead of the blocked fail-closed wake. In the core WAKE-07 domain — blocks the requirement flip. Fix: TDD regression test (probe scenario as pytest) + minimal fix deriving the check id from the frame itself. |
| WR-01: Escalation wake for a malformed frame publishes the previous gate's `permission_id` | WARNING | OPEN → fix-now | Same corroboration path; the escalation guidance would carry a stale id. |
| WR-02: `_pending_list_carries_request` reads a 2xx dict body without a `data` key as a confirmed empty list | WARNING | OPEN → fix-now | Contradicts the fail-closed doctrine (an unreadable/unexpected list shape must not confirm presence). |
| WR-03: After a corroborated-empty arm-time suppression, the re-sweep escalation wake loses its `permission_id` | WARNING | OPEN → fix-now | Escalation guidance is incomplete without the id; same path as WR-01. |
| WR-04: Pre-arm corroborated-present escalations are corroborated twice — redundant GETs and a flap window that can suppress a just-confirmed gate | WARNING | OPEN → fix-now | Race window in the new both-route corroboration (10-09); fix together with CR-01 to keep the corroboration semantics coherent. |
| IN-01: `tree_arm_high_water` is persisted to the cursor but never read | INFO | DEFERRED | Non-behavioral dead-key cleanup; fold into a follow-up phase (no gate impact). |
| IN-02: README's blanket exit contract omits the `--help` carve-out | INFO | DEFERRED | Doc polish (--help keeps exit 0 per 10-11); fold into the next docs pass. |
| IN-03: Pre-arm events are consumed without a cursor advance — deliberate, but every re-delivery re-pays the corroboration GETs | INFO | ACCEPTED | Documented deliberate trade-off; no action. |
| IN-04: Verbatim guidance runner exercises `--message` with `--decision once`, a pairing the CLI ignores | INFO | DEFERRED | Test-fidelity nit; the runner still proves the documented command executes verbatim. |

Fix lane: `gsd-code-fixer` dispatch (default --fix scope = Critical + Warning), TDD discipline per the 10-09/10-10/10-11 precedent, suite floor 281/16 may only grow.

## Carried-over from prior review (disposition cc53a69, 12 findings)

Superseded by gap closure (resolved, per the incremental review's verified-OK list):
- Prior CR-01 (GATE-01 CLI argv) → fixed by 10-11, subprocess-proven.
- Prior CR-02 (escalation on resolved/transient permissions) → fixed by 10-09/10-10 (corroboration + suppression).
- Prior WR-04 (answer cap counted resolved/skipped) → resolved; `answer_count` only on real answers (verified).
- Prior WR-05 (source-scan test enshrining the broken E-28 shape) → replaced by 10-11 behavioural dispatch proof.

Carried over as OPEN — outside the incremental diff scope (unchanged regions), NOT addressed by 10-09/10-10/10-11; to be dispositioned by a follow-up review/fix lane before phase close:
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