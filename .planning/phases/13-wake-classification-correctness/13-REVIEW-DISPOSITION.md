---
phase: 13
review: 13-REVIEW.md
titles: json
findings:
  - id: WR-01
    severity: warning
    disposition: open
    title: "Shared terminal predicate accepts `bool` as a numeric timestamp — asymmetric with every other numeric guard in the phase"
  - id: IN-01
    severity: info
    disposition: open
    title: "`TERMINAL_OUTCOMES` is dead in production and duplicated in `watcher._match_outcome`"
  - id: IN-02
    severity: info
    disposition: open
    title: "`_api_session_status` docstring claims a `blocked` mapping the function cannot produce"
  - id: IN-03
    severity: info
    disposition: open
    title: "Unreachable guard `if not text:` in `_parent_last_message`"
  - id: IN-04
    severity: info
    disposition: open
    title: "`updated` type tolerance differs between `_tree_high_water` and `resolve_tree`/`_active_children`"
  - id: IN-05
    severity: info
    disposition: open
    title: "Concise-budget trim measures escaped-JSON length while the enrichment cap counts code points"
open: 6
total: 6
recorded: 2026-12-11T23:56:43.414Z
---

# Phase 13: Code Review Disposition

| Finding | Severity | Disposition | Source |
|---------|----------|-------------|--------|
| WR-01 | warning | open | - |
| IN-01 | info | open | - |
| IN-02 | info | open | - |
| IN-03 | info | open | - |
| IN-04 | info | open | - |
| IN-05 | info | open | - |

Dispositions: `open` (recorded, not yet triaged), `fixed`, `skipped`, `deferred`.
Set `deferred` by hand and put the reason in the Source cell; both are preserved. A `|` in the reason is kept as prose and escaped on the next run.
Re-running the gate keeps every row it can. A row the current review no longer reports is kept and its Source cell flagged, so a finding does not leave this record silently. ONE exception: when a finding id is REUSED by a different finding, the earlier decision cannot keep a row — the id is taken — and it is dropped. A RECORDED decision (anything but `open`) is named on the console when that happens; a row still at `open` is replaced silently, because `open` records no decision to lose.
