---
phase: 14
review: 14-REVIEW.md
titles: json
findings:
  - id: IN-01
    severity: info
    disposition: fixed
    title: "Boolean flags are consumed truthiness-style without type validation"
  - id: IN-02
    severity: info
    disposition: fixed
    title: "`_entry_sort_key` can raise TypeError on a non-string message id"
  - id: IN-03
    severity: info
    disposition: fixed
    title: "Stale metrics in root README — line count and suite count (extended by the WR-02 fix)"
  - id: IN-04
    severity: info
    disposition: fixed
    title: "New `limit` null-resolution behavior is undocumented on the schema/README surfaces"
  - id: WR-01
    severity: warning
    disposition: fixed
    title: "Shipped schema still labels role/last_text_only/include_tool_parts/full_text as \"reserved\" for future plans"
  - id: WR-02
    severity: warning
    disposition: fixed
    title: "`limit: null` is rejected while sibling optional params resolve `null` to defaults"
open: 0
total: 6
recorded: 2026-12-12T14:45:21.199Z
---

# Phase 14: Code Review Disposition

| Finding | Severity | Disposition | Source |
|---------|----------|-------------|--------|
| IN-01 | info | fixed | c7d078c — strict isinstance-bool guards for last_text_only/include_tool_parts/full_text (defaults preserved, zero requests on non-bool) + named tests |
| IN-02 | info | fixed | d4530d4 — str() coercion of message id in _entry_sort_key + named tie-break test |
| IN-03 | info | fixed | 5e1eaf5 — root README metrics refreshed to measured values (tools.py 2230 lines, 373 passed / 16 skipped) |
| IN-04 | info | fixed | 6c8a40b — limit explicit-null-resolves-to-default-5 documented on schemas.py + plugin/README.md |
| WR-01 | warning | fixed | 14-REVIEW-FIX.iter2.md (not in the current review) |
| WR-02 | warning | fixed | 14-REVIEW-FIX.iter2.md (not in the current review) |

Zero-debt triage (PM decision, 2026-12-12): all four Info findings fixed post-verification; final suite 373 passed / 16 skipped / 0 failed; tool registration count 13; no deferred rows.

Dispositions: `open` (recorded, not yet triaged), `fixed`, `skipped`, `deferred`.
Set `deferred` by hand and put the reason in the Source cell; both are preserved. A `|` in the reason is kept as prose and escaped on the next run.
Re-running the gate keeps every row it can. A row the current review no longer reports is kept and its Source cell flagged, so a finding does not leave this record silently. ONE exception: when a finding id is REUSED by a different finding, the earlier decision cannot keep a row — the id is taken — and it is dropped. A RECORDED decision (anything but `open`) is named on the console when that happens; a row still at `open` is replaced silently, because `open` records no decision to lose.
