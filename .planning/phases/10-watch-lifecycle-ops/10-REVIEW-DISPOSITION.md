---
phase: 10
review: 10-REVIEW.md
titles: json
findings:
  - id: CR-01
    severity: critical
    disposition: open
    title: "GATE-01 CLI subcommands (`answer-permission`, `list-permissions`) fail at the real `__main__` dispatch — every invocation exits 2 (E-28, confirmed)"
  - id: CR-02
    severity: critical
    disposition: open
    title: "Permission gate escalates on already-resolved / transient permissions — repeated spurious blocked wakes (E-27/E-29 field evidence)"
  - id: WR-01
    severity: warning
    disposition: open
    title: "Registry/cursor read-modify-write has no file lock — concurrent writers can silently lose entries and spuriously kill a live watch"
  - id: WR-02
    severity: warning
    disposition: open
    title: "`cancel_watch` can mark a *newer* arm's registry entry cancelled"
  - id: WR-03
    severity: warning
    disposition: open
    title: "`cancel_watch` probe-then-SIGTERM is a TOCTOU window — a recycled pid can receive the SIGTERM"
  - id: WR-04
    severity: warning
    disposition: open
    title: "Auto-answer cap counts *resolved/skipped* gates — five transient permissions permanently disable auto-answer for the arc"
  - id: WR-05
    severity: warning
    disposition: open
    title: "Dispatch test enshrines the broken E-28 call shape — static source-text assertion cannot fail on the real defect"
  - id: IN-01
    severity: info
    disposition: open
    title: "In-stream escalation wake hardcodes `auto_answered: False`, erasing an earlier same-arc auto-answer"
  - id: IN-02
    severity: info
    disposition: open
    title: "`_validate_request_id` error message overstates the accepted format"
  - id: IN-03
    severity: info
    disposition: open
    title: "Phantom persisted field — `cursor[\"types\"]` is written and defaulted but never read (necessity: generality without instantiation)"
  - id: IN-04
    severity: info
    disposition: open
    title: "Direct CLI entry never validates `--until` values — an invalid status silently burns the full timeout budget"
  - id: IN-05
    severity: info
    disposition: open
    title: "`test_install.py` asserts registration by fragile indices and never asserts `pilot_workflow`"
open: 12
total: 12
recorded: 2026-12-09T15:39:45.479Z
---

# Phase 10: Code Review Disposition

| Finding | Severity | Disposition | Source |
|---------|----------|-------------|--------|
| CR-01 | critical | open | - |
| CR-02 | critical | open | - |
| WR-01 | warning | open | - |
| WR-02 | warning | open | - |
| WR-03 | warning | open | - |
| WR-04 | warning | open | - |
| WR-05 | warning | open | - |
| IN-01 | info | open | - |
| IN-02 | info | open | - |
| IN-03 | info | open | - |
| IN-04 | info | open | - |
| IN-05 | info | open | - |

Dispositions: `open` (recorded, not yet triaged), `fixed`, `skipped`, `deferred`.
Set `deferred` by hand and put the reason in the Source cell; both are preserved. A `|` in the reason is kept as prose and escaped on the next run.
Re-running the gate keeps every row it can. A row the current review no longer reports is kept and its Source cell flagged, so a finding does not leave this record silently. ONE exception: when a finding id is REUSED by a different finding, the earlier decision cannot keep a row — the id is taken — and it is dropped. A RECORDED decision (anything but `open`) is named on the console when that happens; a row still at `open` is replaced silently, because `open` records no decision to lose.
