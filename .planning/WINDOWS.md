---
schema_version: 1
open_count: 2
waived_count: 0
fixed_count: 0
total_count: 2
last_updated: 2026-12-09T09:55:12.448Z
---

# Broken Windows Ledger

> Cross-phase defect register. With `workflow.windows_enforce` enabled, `/gsd-ship` blocks while `open_count > 0`.
> Waive with `gsd-tools windows waive <id> "<reason>"` (reason required).
> Mark fixed with `gsd-tools windows fixed <id>`.

| id | phase | kind | file | line | description | status | reason | recorded_at | resolved_at |
|----|-------|------|------|------|-------------|--------|--------|-------------|-------------|
| 1 | 10 | deviation | tests/test_install.py |  | Rule 3 deviation (10-02 Task 2): install-gate tool-count pin moved 10 -> 12 (D-02 locked contract); stale pin blocked Task 3's full-suite verify | open |  | 2026-12-09T09:55:12.379Z |  |
| 2 | 10 | deviation | plugin/watcher.py |  | TDD deviation (10-02 Task 3): unexpected GREEN at RED — behavior shipped by plan Tasks 1-2; investigated per fail-fast rule 1, committed as regression pins, no fabricated RED evidence | open |  | 2026-12-09T09:55:12.448Z |  |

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
  }
]
````
