---
phase: 261211-wtn
plan: 01
subsystem: tests/smoke-e2e
tags: [smoke-test, cleanup, herdr, issue-7, tdd]
requires: []
provides:
  - "Tab-scoped smoke cleanup contract (tests/test_smoke_cleanup.py Tests A/B/C)"
  - "tests/test_smoke_e2e.py helpers _close_agent_tab / _agent_tab_present"
affects: [tests/test_smoke_e2e.py]
tech-stack:
  added: []
  patterns: [offline-mocked herdr CLI boundary, TDD RED/GREEN evidence]
key-files:
  created:
    - tests/test_smoke_cleanup.py
    - .gsd/tdd-evidence/smoke-tab-close/t1-RED.txt
    - .gsd/tdd-evidence/smoke-tab-close/t1-GREEN.txt
  modified:
    - tests/test_smoke_e2e.py
decisions:
  - "Cleanup goes through the plugin primitive tools.close_session (herdr tab close <tab_id>) — the only close path; no workspace-scoped fallback anywhere"
  - "_agent_tab_present polls herdr tab list until the deadline and fails loud (True = assume leftover) on unparseable output / non-zero rc / exception"
  - "Tests patch through the module object the smoke test imported (smoke_tools), so installed-vs-repo tools.py resolution cannot matter"
  - "fake herdr CLI models workspace list / tab list / tab close / agent list only; agent list returns [] to keep idle-tab GC inert; unmodelled argv returns rc=1 failure envelope + behavioural guard asserts no workspace-scoped call"
metrics:
  duration: "~11 minutes"
  completed: "2026-12-11T22:56:00Z"
status: complete
actuals:
  tokens: 3821        # chars/4 over the realized diff (tests/ + .gsd/, base..HEAD)
  tasks: 2
  commits: 3          # MEASURED rev-list base..HEAD; includes orchestrator docs commit a7fb437 (not executor work)
plan_head_before: f3cb05fa6d156b8b1a92610006f57ace7b6afc58
plan_head_after: 648291a34b9902b573e3ff45f92fa1784ae52493
---

# Phase 261211-wtn Plan 01: Tab-Scoped Smoke Cleanup Summary

**One-liner:** Replaced the destructive workspace-close cleanup in the live smoke test with a tab-scoped close via `tools.close_session` (`herdr tab close <tab_id>`), so a smoke run can only ever remove its own agent tab — the shared `hermes-bridge` workspace (home of every sibling agent, issue #7) is never closed.

## Objective

Issue #7 root cause: `tests/test_smoke_e2e.py` closed the SHARED bridge workspace (`herdr workspace close <workspace_id>` in the test body and again in `finally`). Every agent tab lives in that one workspace, so a smoke run killed every sibling agent and orphaned the smoke executor. The plugin already ships the correct primitive: `tools.close_session` closes exactly one tab and its docstring states the shared bridge workspace is NEVER closed.

## Tasks Completed

| Task | Name | Commit | Files |
|------|------|--------|-------|
| 1 | RED — offline tab-scoped cleanup contract test | `b690640` | tests/test_smoke_cleanup.py, .gsd/tdd-evidence/smoke-tab-close/t1-RED.txt |
| 2 | GREEN — tab-scoped cleanup in tests/test_smoke_e2e.py | `648291a` | tests/test_smoke_e2e.py, .gsd/tdd-evidence/smoke-tab-close/t1-GREEN.txt |

### Task 1 — RED (`b690640`)

Created `tests/test_smoke_cleanup.py` with three behavioural tests importing `_close_agent_tab` / `_agent_tab_present` / `tools as smoke_tools` from the smoke module itself (tests dir prepended to `sys.path`; tests/ has no `__init__.py`, pytest prepend import mode makes the bare name work):

- **Test A** (real `close_session` behind a fake herdr CLI): shared workspace `w18` holds tabs `t-smoke` (label = smoke agent) and `t-other` (label `other-agent`). `_close_agent_tab(agent_name, "sess-1")` returns `{status: ok, closed: true, tab_id: "t-smoke"}`, removes ONLY `t-smoke`, `t-other` survives, zero recorded argv with `argv[1:3] == ["workspace", "close"]`, workspace `w18` still listed, and a behavioural guard rejects any unmodelled argv head.
- **Test B** (leftover helper): `_agent_tab_present` True before close / False after; sibling `other-agent` stays True (never mistaken for the smoke tab).
- **Test C** (payload seam): `_close_agent_tab("hermes-smoke-1")` calls `close_session` exactly once with `{"agent_name": "hermes-smoke-1"}`; with `"sess-1"` adds `"session_id": "sess-1"`.

Fake CLI models `workspace list`, `tab list --workspace`, `tab close`, `agent list` (→ `{"agents": []}` keeps idle-tab GC inert); unmodelled argv → rc=1 failure envelope. Patched via `monkeypatch.setattr(smoke_tools.subprocess, "run", …)` and `smoke_tools.shutil.which` (deterministic + offline; herdr never invoked for real).

**RED evidence** (`.gsd/tdd-evidence/smoke-tab-close/t1-RED.txt`): collection error `ImportError: cannot import name '_agent_tab_present' from 'test_smoke_e2e'` — fails only because the helpers do not exist at HEAD, exactly the expected RED reason.

### Task 2 — GREEN (`648291a`)

In `tests/test_smoke_e2e.py`:

- Deleted `_close_workspace` (misleading docstring "`herdr agent terminate` does not exist — close the workspace instead") and `_workspace_remaining` (`herdr workspace list` probe).
- Added `_close_agent_tab(agent_name, session_id=None) -> dict`: builds `{"agent_name": …}` (+ `"session_id"` only when non-empty), calls `tools.close_session(payload)`, returns `json.loads(...)`. Docstring: closes ONLY the bridge tab whose label equals the agent name via `herdr tab close`; OpenCode session untouched; shared `hermes-bridge` workspace NEVER closed (issue #7 cited); no workspace-close fallback.
- Added `_agent_tab_present(workspace_id, agent_name, timeout=10.0) -> bool`: polls `herdr tab list --workspace <id>` at ~1s cadence until the deadline; True while any tab entry has `label == agent_name`; fails loud (returns True = assume leftover) on unparseable output, non-zero rc or exception — same direction as the old probe; never calls `herdr workspace list` / `herdr workspace close`.
- Test body cleanup block: flag renamed `workspace_closed` → `tab_closed` (declared False at top of try); `close_result = _close_agent_tab(agent_name, session_id)`; asserts `status == "ok"`, `closed is True`, and `not _agent_tab_present(workspace_id, agent_name)` with a message naming the agent and the bridge workspace; then `tab_closed = True`. `workspace_id` capture/assertion kept as the tab-presence scope only — no assertion about the workspace disappearing.
- `finally` safety net: when `tab_closed` is falsy, re-attempts `_close_agent_tab(agent_name, out.get("session_id") …)` inside try/except-pass — never raises, never escalates to a workspace-scoped call; comment states the shared bridge workspace is intentionally left open.
- Live-only skip guard (`HERMES_REAL_SMOKE`), form flow and launch/list/answer assertions untouched.

**GREEN evidence** (`.gsd/tdd-evidence/smoke-tab-close/t1-GREEN.txt`): `3 passed in 2.14s`.

## Verification Results

| Check | Result |
|-------|--------|
| `pytest tests/test_smoke_cleanup.py -q` | **3 passed** (2.14s) |
| `pytest -q` (full offline suite) | **327 passed, 16 skipped in 30.08s** — floor ≥324/16 preserved (+3 = exactly the new tests; skip-floor guard: exactly 16 pre-existing opt-in skips, no mutation) |
| `pytest tests/test_smoke_e2e.py -q -rs` | **1 skipped, 0 failed** (live skip guard intact; never run live — `HERMES_REAL_SMOKE` never set, no live herdr operation, no bridge MCP tool call) |
| Workspace-scoped references in test_smoke_e2e.py | none executable — only docstring prohibition text |
| Evidence files | t1-RED.txt + t1-GREEN.txt non-empty |
| `git status --porcelain` | only pre-existing `.planning/config.json` dirt remains (untouched, never staged) |

## Deviations from Plan

None — plan executed exactly as written. No auto-fixes needed, no Rule 1–4 triggers.

Notes:
- The measured `commits:` count (3) includes orchestrator docs commit `a7fb437` ("file Gitea #11 for smoke workspace-close fix") which landed on the branch between plan creation and execution; executor work is exactly `b690640` (RED) and `648291a` (GREEN).
- Docs artifacts (this SUMMARY, STATE.md, PLAN.md) intentionally NOT committed — orchestrator handles the docs commit afterwards (quick-task constraint). ROADMAP.md not touched (quick task).

## Threat Model Disposition

All four register threats mitigated in-scope: T-wtn-01 (critical, DoS to shared workspace) — every workspace-scoped call removed, Test A proves zero `workspace close` argv + workspace still listed; T-wtn-02 (high, sibling tab tampering) — Tests A/B assert `t-other` survives and label-scoped matching; T-wtn-03 (medium, leftover repudiation) — finally retries tab close without raising, `_agent_tab_present` fails loud; T-wtn-04 (medium, wrong-module monkeypatch) — patching goes through `smoke_tools`, the module the smoke test itself imported. T-wtn-SC: no package installs performed.

## Self-Check: PASSED

- `b690640` ancestor of HEAD ✓, `648291a` ancestor of HEAD ✓
- All 4 key files exist ✓
- Evidence files non-empty ✓
- Suite floor 327/16 (≥324 / ==16) ✓
