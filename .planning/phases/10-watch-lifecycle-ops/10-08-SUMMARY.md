---
phase: 10-watch-lifecycle-ops
plan: 08
subsystem: docs
tags: [docs, coverage-ledger, deploy-gate, acceptance, tool-count, phase-10]

# Dependency graph
requires:
  - phase: 09-event-watch-wake
    provides: route ledger (COVERAGE.md), 10-tool watch contract, repo→sync→reload→verify deployment flow
  - phase: 10-watch-lifecycle-ops
    provides: waves 1–7 shipped surface (registry+cursor, takeover/cancel/list, tree coverage, arm-time sweep, stale liveness, permission gates, replay catch-up)
provides:
  - plugin/COVERAGE.md — the plugin's living route-contract ledger (23 data rows, D-12 Phase-10 rows)
  - plugin/README.md — 12-tool watch contract + lifecycle subsections + manual reload step
  - README.md — root 12-tool statement, refreshed test counts, no stopgap reference
  - proven deployment gate — repo ≡ install (diff empty), 12 tools in both trees, offline suite 242/16 green
affects: [phase-gate, verify-work, gateway-reload-human-step, future-doc-sync]

# Actuals (#2632) — chars/4 over the realized diff (4968bce..0553418 = 33113 chars)
actuals:
  tokens: 8278
  tasks: 3
  commits: 2
commits: 2
plan_head_before: 4968bceeb4f2485628ef50abd3ea933f05aa8dbf
plan_head_after: 05534184119c4ce42a26cf3ec54df0f6c22a8350

# Tech tracking
tech-stack:
  added: []
  patterns: [route-ledger-lives-with-plugin, deploy-gate-rerun-after-docs, manual-reload-is-human-step]

key-files:
  created: [plugin/COVERAGE.md]
  modified: [plugin/README.md, README.md]

key-decisions:
  - "10-08: route ledger moved (single git mv, history follows) to plugin/COVERAGE.md — the plugin's living route contract, never a phase capability matrix; permission-reply row flipped OPT-OUT → INTEGRATE (safe-class `once` only, GATE-01/D-10) with 6 D-12 rows + 4 Notes; session abort stays OPT-OUT"
  - "10-08: both READMEs state exactly 12 tools; answer-permission/list-permissions documented as tools.py CLI subcommands (never registered, registry stays twelve); watch lifecycle documented strictly from the shipped-contract inventory"
  - "10-08: gateway reload (hermes gateway restart + hermes gateway status) is the one MANUAL deploy step — documented, never run by the executor; terminated-waiter notify caveat recorded (status cancelled, rearm drop, no live watch behind a stray notification)"
  - "10-08: Task 1 is verification-only (no file changes → no commit); the deploy gate runs BEFORE the docs edits (Task 1) and is RE-RUN after them (Task 3) because docs live under plugin/"

patterns-established:
  - "Route ledger lives with the plugin (plugin/COVERAGE.md) and is never moved back under a phase directory"
  - "Deployment gate (sync → diff empty → count 12 both trees → offline suite) is re-run after any docs edit under plugin/ — the install tree is proven identical at acceptance time"

requirements-completed: [WAKE-08]

# Coverage metadata (#1602)
coverage:
  - id: D1
    description: "Route ledger moved to plugin/COVERAGE.md (git mv, history follows) with D-12 Phase-10 rows: permission reply INTEGRATE (safe-class once only), permission get, pending permission list, global permission request list, event-log replay (best-effort), children resolution negative probe, time.updated liveness input; SPA trap + experimental caveat + route-verification rule Notes; 23 data rows; session abort stays OPT-OUT"
    requirement: WAKE-08
    verification:
      - kind: other
        ref: "Task 2 verify gates V1–V5 (move state, carried rows intact, INTEGRATE flip with no OPT-OUT remnant, new rows + SPA note + abort OPT-OUT, no empty OPT-OUT reason) + 23-data-row audit"
        status: pass
    human_judgment: false
  - id: D2
    description: "plugin/README.md states the 12-tool watch contract: layout line + Tools list (cancel_watch, list_watches), watch_id/tree/stale_after_ms params, until:stale, lifecycle (registry dir, takeover labeling, stale/cancelled on exit 2), Tree coverage / Liveness (stale) / Permission gates / Catch-up / Cancelling and listing watches subsections, additive payload tail, answer_form multi-select single-string rule (E-18, FormInvalidAnswerError verbatim), deploy-gate baseline must be **12**, manual reload + terminated-waiter notify caveat, offline baseline 242/16"
    verification:
      - kind: other
        ref: "Task 3 verify gates V1–V5 (registering 12 tools / no-cancel sentence gone; shipped surfaces incl. --watch-id/--tree/--stale-after-ms + both CLI subcommands; watch_id/tree.sweep/auto_answered/catchup_reason/state-check; FormInvalidAnswerError + single string; hermes gateway restart/status + must be **12**)"
        status: pass
    human_judgment: false
  - id: D3
    description: "Root README.md states 12 tools everywhere it states a count (overview sentence, Tools (12) heading with 12 numbered entries, project-structure annotation), test-count parentheticals refreshed to 242 passed / 16 skipped, no deleted-stopgap asset referenced"
    verification:
      - kind: other
        ref: "Task 3 verify gates V6–V7 (Tools (12) present; no '10 tools'/'Tools (10)'/'registration (10 tools)'/'103 passed, 12 skipped'; stopgap-name scan clean across README.md + plugin/)"
        status: pass
    human_judgment: false
  - id: D4
    description: "Deployment gate proven post-docs: repo → install rsync, diff -rq empty, comment-filtered registration count 12 in BOTH trees, no permission-named registration, full offline suite 242 passed / 16 skipped with every skip attributed to a live opt-in guard"
    verification:
      - kind: other
        ref: "rsync -a --exclude __pycache__ plugin/ $HOME/.hermes/plugins/hermes-opencode-bridge/ && diff -rq plugin/ <install> -x __pycache__ (empty) && count==12 both trees && env -u PYTHONPATH -u PYTHONHOME /usr/bin/python3 -m pytest tests/ -q -rs (exit 0)"
        status: pass
    human_judgment: false
  - id: D5
    description: "The 12-tool registry becomes live in the agent's tool list only after the human gateway reload: hermes gateway restart, confirmed with hermes gateway status, before any manual live orchestration and before any live suite is trusted"
    verification:
      - kind: manual_procedural
        ref: "hermes gateway restart && hermes gateway status — documented in plugin/README.md § Verifying the wake contract step 3; execution is the human step (executor never runs it)"
        status: unknown
    human_judgment: true
    rationale: "Gateway reload is a MANUAL human step by design (plan user_setup, hermes-gateway service); automating it is forbidden, so a human must run and confirm it before any live result is trusted"

duration: 18min
completed: 2026-12-09
status: complete
---

# Phase 10 Plan 08: Watch Lifecycle Docs & Deployment Gate Summary

**Route ledger moved into the plugin with D-12 rows, both READMEs state the shipped 12-tool watch contract, repo ≡ install proven (diff empty, 12 tools both trees, suite 242/16), and the gateway reload recorded as the one manual deploy step.**

## Performance

- **Duration:** 18 min
- **Started:** 2026-12-09T14:44:26Z
- **Completed:** 2026-12-09T15:02:43Z
- **Tasks:** 3 (Task 1 verification-only, no commit; Tasks 2–3 committed)
- **Files modified:** 3 substantive (COVERAGE.md move counts as one pair; plugin/README.md; README.md)

## Accomplishments

- `plugin/COVERAGE.md` now carries the Phase-10 route contracts (D-12): permission reply INTEGRATE for the safe-class `once` path only, permission get/list + global request-list rows, event-log replay as best-effort, children resolution as a negative probe (session-list parentID scan IS the mechanism), `time.updated` as the liveness input, the `200 text/html` SPA trap, and the experimental-endpoint caveat. 23 data rows; session abort stays OPT-OUT.
- `plugin/README.md` states the 12-tool contract end-to-end: `cancel_watch`/`list_watches`, the `watch_id`/`tree`/`stale_after_ms` params, `until: stale`, the lifecycle contract (registry dir, takeover labeling, `stale`/`cancelled` additive on exit 2 — codes stay 0/2/3), four new subsections (Tree coverage, Liveness, Permission gates, Catch-up), the Cancelling-and-listing subsection (CLI siblings explicitly NOT registered), the additive payload tail, the E-18 multi-select single-string rule, and the manual reload with the terminated-waiter notify caveat.
- Root `README.md` publishes twelve tools everywhere, lists both new tools, and carries refreshed counts (242/16) with no stopgap reference.
- Deployment gate green twice: before the docs edits (Task 1) and after them (Task 3) — `diff -rq` empty, count **12** in both trees, offline suite **242 passed / 16 skipped**, exit 0.

## Task 1 evidence (verification-only — ran BEFORE any docs edit)

All steps passed on the repo/install pair as it stood after wave 7:

1. Offline suite (pinned interpreter, clean env): `env -u PYTHONPATH -u PYTHONHOME /usr/bin/python3 -m pytest tests/ -q -rs` → **242 passed, 16 skipped**, exit 0. Re-run for the tracer feedback gate: identical result.
2. One-way rsync repo → `$HOME/.hermes/plugins/hermes-opencode-bridge/` → OK.
3. `diff -rq plugin/ <install> -x __pycache__` → **empty**.
4. Comment-filtered `ctx.register_tool(` count → **12** in BOTH trees; no permission-named tool registered in either.
5. Installed-tree load probe → all 12 phase-10 symbols import (`watcher.resolve_tree/replay_catchup/stale_age_ms/pid_alive/SAFE_CLASS_PINNED/_NEXT_ACTION_PERMISSION_ESCALATION`, `tools.cancel_watch/list_watches/_answer_permission_main/_list_permissions_main`, `schemas.CANCEL_WATCH_SCHEMA/LIST_WATCHES_SCHEMA`); `_REARM_BY_STATUS` contains `stale` + `cancelled`.

Skip attribution (all 16): every `-rs` reason is a live opt-in guard. The plan names six guards (`HERMES_OPENCODE_LIVE`, `HERMES_REAL_SMOKE`, `HERMES_PILOT_SMOKE`, `HERMES_WATCH_OPENCODE_SMOKE`, `HERMES_API_SMOKE`, `HERMES_ONESHOT_SMOKE`); two legacy guards also appear — `HERMES_HERDR_SMOKE` (tests/test_launch_session.py:378) and `HERMES_WATCH_SMOKE` (:1104) — which predate phase 10 (commits `250573b` 2026-12-05, `f265ac5` 2026-12-06) and were part of the accepted 09-05 14-skip baseline. Recorded as attribution, not a gate failure. The remaining skips carry the generic "live test opt-in" reason under the same env-gated guards.

Tracer feedback gate: auto mode active, automated-only verify → re-ran the full `<verify>` end-to-end after Task 1: green → "⚡ Tracer verified end-to-end — expanding".

## Task Commits

1. **Task 1: Acceptance-slice verification** — no commit (verification-only; no file changes; install root is never tracked)
2. **Task 2: Route ledger move + D-12 rows** — `9149c05` (docs)
3. **Task 3: 12-tool contract in both READMEs + manual reload** — `0553418` (docs)

**Plan metadata:** pending (docs: complete plan — SUMMARY/STATE/ROADMAP commit)

Measured from the plan ledger: `git rev-list --count 4968bce..HEAD` = **2**.

## Files Created/Modified

- `plugin/COVERAGE.md` — created by `git mv` from `.planning/phases/09-event-watch-wake/COVERAGE.md` (history follows); +6 D-12 rows, permission-reply row flipped to INTEGRATE, 4-item Notes section; 23 data rows
- `plugin/README.md` — 12-tool layout/Tools list, new watch params + `until: stale`, lifecycle contract, Tree coverage / Liveness / Permission gates / Catch-up / Cancelling-and-listing subsections, additive payload tail, E-18 form rule, deploy baseline **12** + manual reload + notify caveat, baseline 242/16
- `README.md` — overview/heading/structure counts → twelve, `cancel_watch` + `list_watches` entries (renumbered 8–12), test-count parentheticals → 242/16
- `.planning/phases/09-event-watch-wake/COVERAGE.md` — deleted by the move (intentional; the single `git mv` delete is the expected deletion in commit `9149c05`)

## Decisions Made

- Ledger is the plugin's living route contract → it lives at `plugin/COVERAGE.md` and is never moved back under a phase directory (the phase-10 seal gate validates a DIFFERENT path as a capability matrix; no matrix was written).
- Permission-reply row INTEGRATE wording is scoped to GATE-01/D-10 exactly: safe-class `once` auto-answer only; `always`/`reject` PO-only via the CLI; forms never auto-answered (AF-7).
- `answer-permission`/`list-permissions` are documented as `tools.py` CLI subcommands dispatched beside `watch` — explicitly NOT registered, so the published count stays twelve (D-02 one-way lock).
- Task 1 produced no file changes → nothing to commit; the deploy gate is therefore re-run after the docs edits (Task 3) so the acceptance proof post-dates every tracked change.
- No USER-SETUP.md file (no precedent in any phase); the manual reload is recorded here and in `plugin/README.md` § Verifying the wake contract.

## Deviations from Plan

None — plan executed exactly as written. Protocol note (not a deviation): Task 1 is a verification-only task with no file output, so the per-task commit protocol has nothing to stage; its evidence is recorded above and re-proven by Task 3's post-docs gate run.

**Total deviations:** 0 auto-fixed
**Impact on plan:** none.

## Issues Encountered

- The plan's six-guard skip list does not name the two legacy guards (`HERMES_HERDR_SMOKE`, `HERMES_WATCH_SMOKE`). Both predate phase 10 and sit in the accepted 09-05 baseline; attribution recorded in Task 1 evidence rather than treated as a gate failure. No test or environment change was made.

## User Setup Required

**One manual deploy step (never automated, never run by the executor):**

- Run `hermes gateway restart` on the host running the Hermes gateway, then confirm with `hermes gateway status`. The 12-tool registry only becomes live in the agent's tool list after this reload. Required before any manual live orchestration and before any live suite (`HERMES_*_SMOKE` opt-ins) is trusted.
- Notify caveat: `notify_on_complete` fires on ANY exit — a cancelled or replaced waiter may still deliver a notification; it carries status `cancelled`, `rearm: "drop"` and a no-action `next_action`, and `cancel_watch` already recorded the cancellation synchronously, so a stray notification has no live watch behind it.

## Next Phase Readiness

- All eight phase-10 plans are executed; WAKE-08 was already marked Complete in REQUIREMENTS.md (lines 45/111) — no requirement-file change was needed.
- **E-27 remains OPEN** (phase-gate item, tracked in STATE.md Blockers): arming a tree watch on a root whose child has a recent permission must produce NO wake. The phase-end regression gate sources `09-VERIFICATION.md`; E-27 must be driven to closure before the phase gate.
- After the human gateway reload, the live opt-in suites become meaningful (they were deliberately NOT run here).

## Self-Check: PASSED

- Files exist: `plugin/COVERAGE.md`, `plugin/README.md`, `README.md`, this SUMMARY — all FOUND
- Source ledger removed by the move: `.planning/phases/09-event-watch-wake/COVERAGE.md` — gone (single `git mv`, history follows)
- Commits verified ancestors of HEAD: `9149c05` FOUND, `0553418` FOUND
- Ledger measured: `git rev-list --count 4968bce..HEAD` = 2 = frontmatter `commits: 2`; `plan_head_before: 4968bceeb4f2485628ef50abd3ea933f05aa8dbf`, `plan_head_after: 05534184119c4ce42a26cf3ec54df0f6c22a8350`
- Stub scan: clean (docs-only plan; no hardcoded empties, placeholders, or unwired data)
- Threat surface scan: no new code files in the plan diff (4 paths, all docs) — no new network/auth/schema surface; Threat Flags section omitted per plan's T-10-42..47 gates already run
- WINDOWS ledger: no stub, skipped-test, or unrun-verify recorded — no append needed