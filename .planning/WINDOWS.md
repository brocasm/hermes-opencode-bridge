---
schema_version: 1
open_count: 6
waived_count: 0
fixed_count: 0
total_count: 6
last_updated: 2026-12-09T19:45:00.000Z
---

# Broken Windows Ledger

> Cross-phase defect register. With `workflow.windows_enforce` enabled, `/gsd-ship` blocks while `open_count > 0`.
> Waive with `gsd-tools windows waive <id> "<reason>"` (reason required).
> Mark fixed with `gsd-tools windows fixed <id>`.

| id | phase | kind | file | line | description | status | reason | recorded_at | resolved_at |
|----|-------|------|------|------|-------------|--------|--------|-------------|-------------|
| 1 | 10 | deviation | tests/test_install.py |  | Rule 3 deviation (10-02 Task 2): install-gate tool-count pin moved 10 -> 12 (D-02 locked contract); stale pin blocked Task 3's full-suite verify | open |  | 2026-12-09T09:55:12.379Z |  |
| 2 | 10 | deviation | plugin/watcher.py |  | TDD deviation (10-02 Task 3): unexpected GREEN at RED — behavior shipped by plan Tasks 1-2; investigated per fail-fast rule 1, committed as regression pins, no fabricated RED evidence | open |  | 2026-12-09T09:55:12.448Z |  |
| 3 | 10 | deviation | tests/test_watcher.py |  | TDD handling (10-07 Task 2): unexpected GREEN — Task 1 shipped the reader to full spec, nine hardening pins passed on first run; five mutation-verified (all CAUGHT), committed as regression pins, no fabricated RED (evidence .gsd/tdd-evidence/10-07/green-task2-note.json) | open |  | 2026-12-09T14:31:36.904Z |  |
| 4 | 10 | deviation | plugin/watcher.py |  | Rule-1 fix (10-07 Task 1): compact JSON separators in main() stdout — the additive catchup tail pushed the tree-sweep escalation payload to 1024 chars, over the 09-04/WAKE-06 1000-char concise-mode budget; key order/values/single-line semantics unchanged | open |  | 2026-12-09T14:31:36.966Z |  |
| 5 | 10 | deviation | tests/test_watcher.py |  | 10-09 Rule-1 auto-fix: seeded test_replay_permission_asked_uses_permission_engine case (c) with permissions_by_session so Task-1 wake-time corroboration confirms present and the replay escalation is preserved (committed a9b6705) | open |  | 2026-12-09T18:51:55.424Z |  |
| 6 | 10 | deviation | plugin/watcher.py |  | TDD process deviation (10-10, orchestrator-recorded): tasks carried tdd="true" but each task committed as a single feat bundling tests+source (6cb9713/dc5f15e/bc3257f) — no RED→GREEN sequence observed, no .gsd/tdd-evidence/10-10/ records; mechanism newly introduced by those commits (no pre-existing behaviour could satisfy the tests), full suite 269/16 green re-run verbatim at HEAD; no RED fabricated | open |  | 2026-12-09T19:45:00.000Z |  |

````json
[
  {
    "id": 1,
    "kind": "deviation",
    "phase": "10",
    "file": "tests/test_install.py",
    "line": null,
    "description": "Rule 3 deviation (10-02 Task 2): install-gate tool-count pin moved 10 -> 12 (D-02 locked contract); stale pin blocked Task 3's full-suite verify",
    "status": "open",
    "reason": "",
    "recorded_at": "2026-12-09T09:55:12.379Z",
    "resolved_at": null,
    "milestone": "v1.1"
  },
  {
    "id": 2,
    "kind": "deviation",
    "phase": "10",
    "file": "plugin/watcher.py",
    "line": null,
    "description": "TDD deviation (10-02 Task 3): unexpected GREEN at RED — behavior shipped by plan Tasks 1-2; investigated per fail-fast rule 1, committed as regression pins, no fabricated RED evidence",
    "status": "open",
    "reason": "",
    "recorded_at": "2026-12-09T09:55:12.448Z",
    "resolved_at": null,
    "milestone": "v1.1"
  },
  {
    "id": 3,
    "kind": "deviation",
    "phase": "10",
    "file": "tests/test_watcher.py",
    "line": null,
    "description": "TDD handling (10-07 Task 2): unexpected GREEN — Task 1 shipped the reader to full spec, nine hardening pins passed on first run; five mutation-verified (all CAUGHT), committed as regression pins, no fabricated RED (evidence .gsd/tdd-evidence/10-07/green-task2-note.json)",
    "status": "open",
    "reason": "",
    "recorded_at": "2026-12-09T14:31:36.904Z",
    "resolved_at": null,
    "milestone": "v1.1"
  },
  {
    "id": 4,
    "kind": "deviation",
    "phase": "10",
    "file": "plugin/watcher.py",
    "line": null,
    "description": "Rule-1 fix (10-07 Task 1): compact JSON separators in main() stdout — the additive catchup tail pushed the tree-sweep escalation payload to 1024 chars, over the 09-04/WAKE-06 1000-char concise-mode budget; key order/values/single-line semantics unchanged",
    "status": "open",
    "reason": "",
    "recorded_at": "2026-12-09T14:31:36.966Z",
    "resolved_at": null,
    "milestone": "v1.1"
  },
  {
    "id": 5,
    "kind": "deviation",
    "phase": "10",
    "file": "tests/test_watcher.py",
    "line": null,
    "description": "10-09 Rule-1 auto-fix: seeded test_replay_permission_asked_uses_permission_engine case (c) with permissions_by_session so Task-1 wake-time corroboration confirms present and the replay escalation is preserved (committed a9b6705)",
    "status": "open",
    "reason": "",
    "recorded_at": "2026-12-09T18:51:55.424Z",
    "resolved_at": null,
    "milestone": "v1.1"
  },
  {
    "id": 6,
    "kind": "deviation",
    "phase": "10",
    "file": "plugin/watcher.py",
    "line": null,
    "description": "TDD process deviation (10-10, orchestrator-recorded): tasks carried tdd=\"true\" but each task committed as a single feat bundling tests+source (6cb9713/dc5f15e/bc3257f) — no RED→GREEN sequence observed, no .gsd/tdd-evidence/10-10/ records; mechanism newly introduced by those commits (no pre-existing behaviour could satisfy the tests), full suite 269/16 green re-run verbatim at HEAD; no RED fabricated",
    "status": "open",
    "reason": "",
    "recorded_at": "2026-12-09T19:45:00.000Z",
    "resolved_at": null,
    "milestone": "v1.1"
  }
]
````
