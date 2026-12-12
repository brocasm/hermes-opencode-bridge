---
phase: 14
review: 14-REVIEW.md
titles: json
findings:
  - id: IN-01
    severity: info
    disposition: open
    title: "Boolean flags are consumed truthiness-style without type validation"
  - id: IN-02
    severity: info
    disposition: open
    title: "`_entry_sort_key` can raise TypeError on a non-string message id"
  - id: IN-03
    severity: info
    disposition: open
    title: "Stale metrics in root README — line count and suite count (extended by the WR-02 fix)"
  - id: IN-04
    severity: info
    disposition: open
    title: "New `limit` null-resolution behavior is undocumented on the schema/README surfaces"
  - id: WR-01
    severity: warning
    disposition: fixed
    title: "Shipped schema still labels role/last_text_only/include_tool_parts/full_text as \"reserved\" for future plans"
  - id: WR-02
    severity: warning
    disposition: fixed
    title: "`limit: null` is rejected while sibling optional params resolve `null` to defaults"
open: 4
total: 6
recorded: 2026-12-12T14:45:21.199Z
---

# Phase 14: Code Review Disposition

| Finding | Severity | Disposition | Source |
|---------|----------|-------------|--------|
| IN-01 | info | open | - |
| IN-02 | info | open | - |
| IN-03 | info | open | - |
| IN-04 | info | open | - |
| WR-01 | warning | fixed | 14-REVIEW-FIX.iter2.md (not in the current review) |
| WR-02 | warning | fixed | 14-REVIEW-FIX.iter2.md (not in the current review) |

Dispositions: `open` (recorded, not yet triaged), `fixed`, `skipped`, `deferred`.
Set `deferred` by hand and put the reason in the Source cell; both are preserved. A `|` in the reason is kept as prose and escaped on the next run.
Re-running the gate keeps every row it can. A row the current review no longer reports is kept and its Source cell flagged, so a finding does not leave this record silently. ONE exception: when a finding id is REUSED by a different finding, the earlier decision cannot keep a row — the id is taken — and it is dropped. A RECORDED decision (anything but `open`) is named on the console when that happens; a row still at `open` is replaced silently, because `open` records no decision to lose.
