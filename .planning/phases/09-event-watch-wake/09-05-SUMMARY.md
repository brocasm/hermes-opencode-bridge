---
phase: 09-event-watch-wake
plan: 05
subsystem: api
tags: [hermes, opencode, watcher, deployment-sync, acceptance-run, live-smoke, readme]

# Dependency graph
requires:
  - phase: 09-event-watch-wake (09-04, wave 4)
    provides: final ten-key payload contract, _ANSWER_GUIDANCE on answer_form, subscribe_events repeated-param wire format — the runtime this plan verifies and documents
provides:
  - "Operational wake contract stated once in plugin/README.md: gateway pairing (notify_on_complete=true, process timeout ≥ watcher timeout + margin), native-waiter-only re-arm, loop opt-in, arm-time behavior, form_confirmed semantics, ten-key payload order"
  - "Deployment gate proven: one-way repo→install rsync with diff -rq empty, 10-tool registry frozen in both trees, installed-tree load probe green (RESOLUTION_EVENTS/_poll_resolution/_timeout_result/_DeadlineReached/_build_payload/_ANSWER_GUIDANCE)"
  - "Acceptance evidence: offline 121 passed/14 skipped; live watcher 20 passed with zero skips; watch round-trip 1 passed (api launch → arm → waiter exit 0 on done); real e2e smoke 1 passed in 113.35 s against the synced installed copy"
affects: [phase-9 closure (verify_phase_goal, phase.complete), phase-10 (watch lifecycle ops build on this gate), phase-12 (real tests reuse the four-suite acceptance pattern)]

# Actuals (#2632) — chars/4 over the realized diff (plan_head_before..after), never a harness token count.
actuals:
  tokens: 600
  tasks: 3
  commits: 2
  plan_head_before: 74e66a74cb462df0899598a60fdfa762082c5a79
  plan_head_after: 30e7373279dcff50709ef93569cb8a797c014762

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Deploy gate as code: one-way rsync → diff -rq → tool-count grep → installed-tree load probe; the install root is a deployment target, never edited directly"
    - "Four-suite acceptance run with env-gated opt-ins (offline → live watcher → watch round-trip → real smoke); a skip counts as failure, never as success"

key-files:
  created: []
  modified:
    - plugin/README.md
    - .planning/phases/09-event-watch-wake/deferred-items.md

key-decisions:
  - "Install root is deployment-only: repo → sync → reload → verify (Pitfall 6); gateway reload (hermes gateway restart + status) remains the outstanding human step before manual live orchestration"
  - "Acceptance treats env-gated skips as failures across all four suites; all green on 2026-12-08 against the synced deployment"
  - "tests/test_smoke_e2e.py collection-time sys.path shadowing is inert post-sync (installed copy byte-identical to repo); the structural fix stays a future test-hygiene option"

patterns-established:
  - "The README '## Verifying the wake contract' runbook (offline → live enum → deploy gate → e2e smoke → watch round-trip) is the phase's reproducible verification entry point"

requirements-completed: [WAKE-02]

# Coverage metadata (#1602)
coverage:
  - id: D1
    description: "Full offline suite green from the repository root — waves 1–4 compose (121 passed, 14 skipped, exit 0)"
    requirement: WAKE-02
    verification:
      - kind: unit
        ref: "python3 -m pytest tests/ -x"
        status: pass
    human_judgment: false
  - id: D2
    description: "Live watcher suite runs with zero skips against the real v2.4.5 server on the state-file port 49374, including the enum drift guard (20 passed)"
    requirement: WAKE-02
    verification:
      - kind: live
        ref: "tests/test_watcher.py#test_live_enum_contains_table"
        status: pass
    human_judgment: false
  - id: D3
    description: "Real-installation proof of the wake chain: api launch → watch_session arm → returned waiter command exits 0 on a real done session (1 passed, not skipped, 1.56 s ≤ 240 s)"
    requirement: WAKE-02
    verification:
      - kind: live
        ref: "tests/test_launch_session.py#test_watch_opencode_live_smoke"
        status: pass
    human_judgment: false
  - id: D4
    description: "End-to-end smoke against the synced installed copy: real launch + ask-user form via list_pending_forms (1 passed, not skipped, 113.35 s ≤ 300 s)"
    requirement: WAKE-02
    verification:
      - kind: live
        ref: "tests/test_smoke_e2e.py"
        status: pass
    human_judgment: false
  - id: D5
    description: "Deployment gate: diff -rq repo↔install empty, 10 ctx.register_tool in both __init__.py trees, installed-tree load probe OK (phase-9 symbols + guidance constants present)"
    requirement: WAKE-02
    verification:
      - kind: scripted
        ref: "plugin/README.md '## Verifying the wake contract' item (c)"
        status: pass
    human_judgment: false
---

# Plan 09-05 Summary — Verification & Docs Gate (Wave 5/5, Phase 9)

## Context

Phase 9 closes with its verification and documentation gate: waves 1–4 built the runtime (real event types, arm-time wake, loud fail-open, quiet-stream deadline, bounded loop, re-arm/payload contract); this plan makes the result operational and provable — one coherent README contract, the deployment gate the research demands (Pitfall 6), and the four-suite acceptance run against the real local installation.

**Execution mode (disclosed):** Task 1 (README final pass) and Task 2 (rsync + gates + deferred-items resolutions) were executed by the predecessor executor session, which was suspended mid-Task-3 and later purged by an OpenCode service restart. Per explicit user direction after the restart, the orchestrator completed the plan **inline** (no new executor session created): Task 1/Task 2 artifacts were re-verified, Task 3 was executed in full, and this SUMMARY plus STATE/ROADMAP updates form the single metadata commit.

## What Changed

### Task 1 — README final pass (predecessor commit `30e7373`, re-verified)
- `plugin/README.md` rewritten as one coherent wake contract: gateway pairing (`notify_on_complete=true`, process timeout ≥ watcher timeout + 5 min margin), native-waiter-only re-arm blockquote, per-call `loop_through_blocked`, ten-key payload order, arm-time behavior, `form_confirmed` semantics, guidance-aware blocked-wake paragraph.
- New `## Verifying the wake contract` runbook: (a) offline suite; (b) live watcher suite on the state-file port 49374 (not 4096); (c) deployment gate (rsync → `diff -rq` → 10-tool grep → `hermes gateway restart` + `hermes gateway status`); (d) `HERMES_REAL_SMOKE=1` e2e; (e) `HERMES_WATCH_OPENCODE_SMOKE=1` watch round-trip.
- Stale claims removed with HEAD baselines: `start_new_session=True` → 0, `comma-joined` → 0.
- Orchestrator re-verification: the plan's automated token gate passes (`## Verifying the wake contract`, `49374`, `hermes gateway restart`, `rsync -a --exclude`, `diff -rq`, `notify_on_complete=true`, `wake_requires`, `form_confirmed`, `HERMES_WATCH_OPENCODE_SMOKE` all present) → **TASK1_GATE_OK**.

### Task 2 — Environment gate (predecessor rsync, re-verified by orchestrator)
- One-way sync `rsync -a --exclude '__pycache__' plugin/ → $HOME/.hermes/plugins/hermes-opencode-bridge/` applied; post-sync `diff -rq` **empty** (SYNC_OK).
- Tool registry: `grep -c 'ctx.register_tool('` = **10** in repo `plugin/__init__.py` AND installed `__init__.py` (frozen per D-01 — verified, never added).
- Installed-tree load probe (fresh interpreter, `sys.path` → install root): `RESOLUTION_EVENTS`, `_poll_resolution`, `_timeout_result`, `_DeadlineReached`, `_build_payload` (watcher) + `_ANSWER_GUIDANCE` (tools) all present → **INSTALLED_LOAD_PROBE_OK**.
- `deferred-items.md`: both landmines recorded RESOLVED — (1) `tests/test_smoke_e2e.py` collection-time sys.path shadowing is inert post-sync (installed copy byte-identical to repo; structural fix remains a future test-hygiene option); (2) installed copy no longer stale. The file's uncommitted resolution edits are included in this plan's metadata commit.
- Outstanding human step (documented, not blocking): `hermes gateway restart` + `hermes gateway status` so the running gateway loads the synced plugin before manual live orchestration.

### Task 3 — Acceptance run (executed inline by the orchestrator, 2026-12-08)
Four suites, sequential, skip = failure per each `<fails_when>`:

| # | Suite | Command | Result | Exit |
|---|-------|---------|--------|------|
| 1 | Offline | `python3 -m pytest tests/ -x` | **121 passed, 14 skipped** in 6.57 s (baseline match) | 0 |
| 2 | Live watcher | `HERMES_OPENCODE_LIVE=1 python3 -m pytest tests/test_watcher.py -x` | **20 passed, 0 skipped** in 3.57 s | 0 |
| 3 | Watch round-trip | `HERMES_WATCH_OPENCODE_SMOKE=1 python3 -m pytest tests/test_launch_session.py::test_watch_opencode_live_smoke -x` | **1 passed** in 1.56 s (≤ 240 s, not skipped) | 0 |
| 4 | Real e2e smoke | `HERMES_REAL_SMOKE=1 python3 -m pytest tests/test_smoke_e2e.py -x -q` | **1 passed** in 113.35 s (≤ 300 s, not skipped) | 0 |

- Additional plan verify: standalone enum guard `HERMES_OPENCODE_LIVE=1 python3 -m pytest tests/test_watcher.py::test_live_enum_contains_table -x` → **1 passed** in 0.19 s.
- Server: state-file port **49374** (HTTP 200 at `/`), not the legacy 4096 fallback. herdr on PATH (`/root/.local/bin/herdr`) for the e2e smoke.
- Suite 2's 20 passed = the 18 watcher nodes that also run offline + the 2 env-gated live nodes that skip offline — confirming the live enum guard ran live with **zero skips** (the plan's skip=failure gate).
- Suite 3 is the automated real-installation proof of WAKE-02/WAKE-03's live dimension (api launch → arm → waiter exit 0 on done); suite 4 proves the launch/form path and gateway pairing against the synced copy (it polls `list_pending_forms`, never calls `watch_session` — per the corrected W-2 notes).

## Verification

- Offline suite green (waves 1–4 compose); live suites green against the real v2.4.5 installation; deployment gate green (sync + tool count + load probe); README contract tokens gated OK.
- REQUIREMENTS.md: WAKE-01..WAKE-06 all `[x]` + traceability Complete (WAKE-02's checkbox was committed by an earlier wave; confirmed present — no change needed).
- Logs: `/root/.hermes/cache/scratch/opencode/pytest-{offline-final,live-watcher,watch-smoke,real-smoke}.log`.

## Deviations

1. **Process (disclosed):** the plan was completed inline by the orchestrator after the OpenCode service restart purged the suspended predecessor executor session, per explicit user direction ("Termine 09-05 uniquement… ne cree pas de nouvelle session"). Task 1/Task 2 work products (commit `30e7373`, rsync, deferred-items resolutions) were produced by the predecessor and re-verified, not redone.
2. **No code deviations:** Task 3 changed no source files (acceptance only); no threat-model changes (T-9-11 sync-gate integrity and T-9-12 credential hygiene mitigations verified by the gates above; no credentials logged — port probe and test output contain none).

## Self-Check: PASSED

- [x] Task commit `30e7373` is an ancestor of HEAD (verified `git merge-base --is-ancestor`); this SUMMARY + STATE + ROADMAP + deferred-items form the single metadata commit (explicit `--files` scoping; parallel sessions untouched).
- [x] Key files exist: `plugin/README.md` (contract-token gate re-verified), `deferred-items.md` (both resolutions recorded).
- [x] All four acceptance suites green with zero live skips (skip = failure enforced); offline baseline preserved (121/14).
- [x] Deployment gate: `diff -rq` empty, 10/10 tools in both trees, installed-load probe OK.
- [x] Registry frozen at 10 tools (D-01) — verified, not added.
- [x] Never-commit files untouched: `.planning/config.json`, `.planning/state.json`, `config.json.bak-*`, `research/.cache/` left as found.