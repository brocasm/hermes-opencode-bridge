---
phase: 13-wake-classification-correctness
plan: "01"
subsystem: wake-classification
tags: [WAKE-13, TDD, tracer, predicate-unity, offline]
requires: []
provides:
  - "plugin/session_state.py::is_terminal — the single terminal predicate (TERMINAL_OUTCOMES + strict idle > busy)"
  - "watcher._session_done and tools._api_session_status delegate to it (T-13-01 structurally mitigated)"
affects: [plugin/watcher.py, plugin/tools.py, tests/test_watcher.py, tests/test_session_state.py]
tech-stack:
  added: []
  patterns: ["pure stdlib shared module, package-or-script import fallback, TDD RED->GREEN evidence"]
key-files:
  created: [plugin/session_state.py, tests/test_session_state.py]
  modified: [plugin/watcher.py, plugin/tools.py, tests/test_watcher.py]
decisions:
  - "D-01 honoured: ONE pure stdlib module (session_state.py), zero imports, both classifiers delegate; never duplicate the predicate"
  - "OQ2 permissive reading encoded: outcome corroborates but never gates terminality (module docstring cites it)"
  - "No coercion of non-numeric timestamps (session rows carry numeric epoch-ms values)"
metrics:
  duration: "~30 min"
  completed: "2026-12-11"
  tasks_completed: 3
  files_changed: 9
status: complete
actuals:
  tokens: 4822  # chars/4 over realized diff (19288 chars); plan estimate was 70000 (low confidence)
  tasks: 3
  commits: 2  # measured at SUMMARY write (ledger a67524d..be4ea31); +1 docs commit for this SUMMARY
plan_head_before: a67524dd80d56e084db9c6969997f48e07a65804
plan_head_after: be4ea31e4cb3de13e93a1c08773d2310dde9fd42
---

# Phase 13 Plan 01: Terminal Predicate Unity Summary

**WAKE-13 delivered offline:** one pure stdlib predicate (`plugin/session_state.py::is_terminal`, strict `time.idle > time.busy`) that both classifiers (`watcher._session_done`, `tools._api_session_status`) delegate to, ending the hand-kept duplication that produced two false `already in target state` wakes on a re-prompted working session (issue #5 comment 4517). The regression is pinned end-to-end through the offline harness; the 286/16 suite floor is preserved with 14 new named tests on top (300 passed / 16 skipped).

## What was built

| Task | Type | Result | Commit |
|------|------|--------|--------|
| 1 — Tracer: stale-idle non-wake end-to-end | tracer, tdd | `session_state.py` + watcher delegation + W13-2 regression test; RED (ModuleNotFound + false wake exit 0) → GREEN (2 passed) | `0178c8b` |
| 2 — Both classifiers, one predicate | auto, tdd | tools delegation + 10-case matrix + agreement test + W13-3 test; RED (legacy tools rule said `done` on `idle == busy`) → GREEN (12 passed) | `be4ea31` |
| 3 — Consumer + floor + locked contracts | auto, verify-only | All guards green (below); no file changes needed — evidence was committed with Tasks 1–2 | (no code commit; docs commit follows) |

## Must-haves verification (all satisfied, offline evidence)

- **Predicate unity (D-01):** `_session_state.is_terminal(` appears exactly once in `plugin/watcher.py` and once in `plugin/tools.py` (source check exit 0). `test_w13_both_classifiers_agree` green across the full matrix. `plugin/tools.py` does not import `watcher.py` for the predicate — its pre-existing `watcher` imports (registry/pid/process-run only, tools.py:768/819/1802) predate this plan and are untouched.
- **Strict terminality (W13-1):** matrix covers `idle > busy` → True; `idle == busy`, stale idle, missing `busy`, missing `idle`, non-dict/None, non-numeric (no coercion) → False; terminal/non-terminal/absent `outcome` with `idle > busy` → True (OQ2 permissive).
- **Never-ran sessions:** `{"time": {"created": 1}}` and all garbage shapes → False in both classifiers.
- **W13-2 (issue #5 regression):** `test_w13_reprompt_stale_idle_no_false_wake` — arm on `{created:100, busy:500, idle:300}` with no frames → exit 2, one line, `status == "timeout"`, detail not `already in target state`, `stream_opened is True`. RED captured the legacy false wake (exit 0).
- **W13-3:** `test_w13_arm_after_prompt_matches_new_completion` — same stale fixture + one `session.execution.succeeded` frame → exit 0, one line, `status == "done"`, `fired_event == "session.execution.succeeded"`, detail not `already in target state`.
- **Consumer preservation (R6):** `tests/test_launch_session.py` green with no edit — api-mode polling completes on `created:100 / busy:200 → idle:300` (still terminal under the strict rule).
- **Floor (D-07):** baseline 286 passed / 16 skipped (plan-time measurement) → final **300 passed / 16 skipped** (+14 named tests: 1 smoke + 10 matrix + 1 agreement + 2 watcher regressions). No existing test deleted, xfailed, or skipped. Quick suite after each commit: 166 → 167 passed / 8 skipped (watcher + tree_watch + launch_session).
- **Locked contracts:** 12 `ctx.register_tool(` blocks (guard exit 0); `test_exit_payload_matrix` green (exit {0,2,3}, one-line JSON); `plugin/session_state.py` has exactly one `def is_terminal(` and no `sys.exit`/`SystemExit` path; no new route, tool, exit code, daemon, or credential path.
- **D-07 evidence:** `.gsd/tdd-evidence/13-01/` holds `t1-RED.txt`, `t1-GREEN.txt`, `t2-RED.txt`, `t2-GREEN.txt` — each non-empty with its pytest command line and summary line.

## Deviations from Plan

1. **[Task 3 verify-only]** Task 3's `<files>` lists only `.gsd/tdd-evidence/13-01/`, whose four files were committed atomically with Tasks 1 and 2 per the per-task commit protocol. Task 3 therefore produced no file changes and has no individual commit; its verification results are recorded here and in the evidence files.
2. **[Branch namespace]** Commits landed on `gsd/phase-13-wake-classification` per the orchestrator's explicit hard constraint (do not switch/create branches). The executor's default per-agent branch allow-list (`agent-*`) does not apply to this orchestrator-managed branch; the protected-branch check (not main/master/develop) passed.
3. **[State writes owned by orchestrator]** STATE.md and ROADMAP.md were NOT updated by this executor, per explicit instruction — the orchestrator owns those writes. Requirement WAKE-13 marking is likewise left to the orchestrator.
4. **[RED-phase test bug, self-caught]** The first t2-RED capture exposed a bug in the new agreement test itself (`pytest.ParamSet` unpacking), not in the plugin; fixed before re-capturing, and the final `t2-RED.txt` shows the true WAKE-13 divergence (legacy tools rule returning `done` on equal timestamps). No plugin code was changed by this fix.

**No live verification claimed.** AC1/AC3 live samples remain PO-blocked behind Phase-12 human item **E-30** (installed-tree sync + `hermes gateway restart` from a shell outside the gateway process). This plan's gate was the offline criteria (D-10); no live service was touched.

## Known Stubs

None — no hardcoded empty values, placeholders, or unwired data sources in any file created/modified by this plan.

## Threat Flags

None beyond the plan's threat model. T-13-01 (classifier divergence) mitigated exactly as registered (single shared module, two single call sites, agreement test, source-count guard). T-13-SC trivially satisfied: zero imports, zero installs. No new network endpoints, auth paths, file access, or schema changes.

## Self-Check: PASSED

- All created/modified files exist and are non-empty: `plugin/session_state.py`, `tests/test_session_state.py`, 4 evidence files, this SUMMARY.
- Both task commits are ancestors of HEAD: `0178c8b` (Task 1), `be4ea31` (Task 2).
- No unexpected file deletions in either commit (`git show --diff-filter=D` empty); working tree clean apart from the known-dirty `.planning/config.json` (untouched, per instruction).
