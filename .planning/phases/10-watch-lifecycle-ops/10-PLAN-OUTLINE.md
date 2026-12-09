# Phase 10 — Plan Outline (Watch Lifecycle Ops) — GAP CLOSURE

**Created:** 2026-12-09 (gap-closure re-run; supersedes the 2026-12-08 outline)
**Mode:** gap_closure · **Chunked:** outline-only (no PLAN.md written yet)
**Gap source:** `10-VERIFICATION.md` frontmatter `gaps:` (STATUS `gaps_found`, 5/7 must-haves verified)
**Baseline suite (run verbatim):** `env -u PYTHONPATH -u PYTHONHOME /usr/bin/python3 -m pytest tests/ -q` → 242 passed / 16 skipped (HEAD `d18267f`)
**Requirement IDs these plans must claim:** WAKE-07 (Gap 1) and GATE-01 (Gap 2). WAKE-08/09/10/11 remain claimed by the executed plans 10-01..10-08 and are not re-planned here.
**Execution contract:** TDD RED→GREEN, one commit per task, baseline suite green after every plan; the contractual ten payload keys stay at indices 0–9 and every new field is additive after them.
**Plan IDs continue the sequence:** 10-09, 10-10, 10-11. The eight executed plans (10-01..10-08) are NOT listed — their files exist on disk and a resume check would skip them.

---

## Gap → Plan coverage map

| Gap (verifier) | Missing item | Plan |
|---|---|---|
| Gap 1 — stale-event re-fire not structurally prevented (SC1 / WAKE-07; E-27, E-29) | Wake-time corroboration via both pending-list routes before any escalation wake | 10-09 |
| Gap 1 (same) | Tree-mode suppression of server-re-delivered child events at the cursor/replay path; acceptance test “arm `--tree` on a root whose child has a recent already-answered permission → NO wake, sweep reports permissions: 0” | 10-10 |
| Gap 2 — permission answer path dead on arrival (SC5 / GATE-01; CR-01, WR-05) | `sys.argv[2:]` in both mains; subprocess-level CLI tests against a stubbed HTTP seam; replace the WR-05 source-substring assertion | 10-11 |

## Binding user spec → plan/task map (carried verbatim; non-negotiable)

| Binding item | Where it lands |
|---|---|
| Re-read `GET /api/session/<sid>/permission` AND `GET /api/permission/request` before an escalation wake; both empty → no wake | 10-09 Task 1 (per-session route) + Task 2 (global route; only both-confirmed-empty suppresses) |
| Tree-mode replay suppression + named acceptance test | 10-10 Task 1 (tracer) + Task 2 (mechanism) |
| CLI: `sys.argv[2:]` in both mains; exit 0 + one parseable JSON line on success / 3 on error | 10-11 Task 2 (contract change: error exits 3, supersedes the current `answer-permission` 2 — do not “restore” 2) |
| Subprocess-level tests against a stubbed HTTP seam | 10-11 Task 1 (list-permissions, tracer) + Task 2 (answer-permission paths) |
| Prove by running the exact commands the wake’s `next_action` documents, character for character | 10-11 Task 3 |
| CR-01/CR-02 + WR-05 mandatory; WR/IN items catalogued, planner decides | 10-09/10-10/10-11 below; excluded items listed at the end |

---

## Plan Outline

| Plan ID | Objective | Wave | Depends On | Requirements |
|---|---|---|---|---|
| 10-09 | **Wake-time pending-list corroboration (CR-02 / E-29).** Before any permission escalation wake, re-read BOTH `GET /api/session/<sid>/permission` and `GET /api/permission/request`; a request present on either route → escalate as today; both confirmed empty → no wake (skip, advance cursor, keep listening); any unreadable route → fail-closed escalate. Tracer: a `permission.asked` frame whose single-request GET returns a dict but whose per-session list is empty produces no wake; fold WR-04 (auto-answer cap counts only actual answers, not resolved/skipped gates). | 1 | — | WAKE-07 |
| 10-10 | **Tree-mode stale re-delivery suppression (E-27).** In `--tree` mode, a server-re-delivered child event already terminal/answered before arm time must not reach the escalation dispatch; root-only behavior stays byte-identical and a genuinely pending child gate (corroborated by 10-09) still wakes. Tracer acceptance: arm `--tree` on a root whose child has a recent already-answered permission → NO wake, sweep reports `permissions: 0`; add the E-29 three-replayed-transient regression (zero wakes). | 2 | 10-09 | WAKE-07 |
| 10-11 | **GATE-01 CLI repair (CR-01 / WR-05).** Default `argv` to `sys.argv[2:]` inside both `_answer_permission_main` and `_list_permissions_main`; success = exit 0 with exactly one parseable JSON line, any error = exit 3 (binding-spec contract); subprocess tests spawn `python plugin/tools.py <subcommand> …` against a stub HTTP server via the `HERMES_OPENCODE_PORT` + temp-`HOME` service seam; replace the WR-05 source-substring assertion with behavior proofs; run the exact documented commands from the escalation `next_action` character for character. | 3 | — (wave bumped by test-file overlap) | GATE-01 |

**Plan count: 3.**

---

## Per-plan task sketch (each task = one TDD cycle + one commit)

### 10-09 — Corroborate before escalating (Wave 1)
Files: `plugin/watcher.py`, `tests/test_permission_gate.py`, `plugin/README.md`, `plugin/COVERAGE.md`
1. **Tracer (RED→GREEN).** Extend the escalation path so `permission.asked` corroborates against the per-session list route before emitting the blocked wake; the RED test pins the E-29 shape (single-request GET 200 dict, per-session list `[]` → no wake, process keeps listening, cursor advances).
2. **Global route + fail-closed + WR-04.** Also read `/permission/request`; suppress only when BOTH reads are confirmed empty; any unreadable route escalates (never a silent suppress); the auto-answer cap counts answered ids only. Tests for each branch; no reply POST on any corroboration read.
3. **Docs + gate.** `plugin/README.md` and `plugin/COVERAGE.md` state the corroboration contract (both routes, fail-closed on unreadable, no wake when empty); run the baseline suite verbatim.

### 10-10 — Tree-mode re-delivery suppression (Wave 2, depends 10-09)
Files: `plugin/watcher.py`, `tests/test_tree_watch.py`, `tests/test_permission_gate.py`, `plugin/README.md`
1. **Tracer (RED→GREEN).** The named acceptance test: arm `--tree` on a root whose child carries a recent already-answered permission (arm-time sweep reports `permissions: 0`) → no wake; the waiter times out on its budget with no blocked/escalation payload.
2. **Mechanism.** Establish the pre-arm suppression boundary in cursor state (additive persisted key, e.g. an arm-time high-water/created floor for tree members) so server re-delivery of pre-arm member events is dropped at the dispatch/replay path; root-only mode unchanged; a genuinely pending child gate still wakes.
3. **E-29 regression + contract + docs.** Three consecutive replayed transient `permission.asked` frames in one arc → zero wakes; ten contractual keys unchanged at indices 0–9 with additive fields after; README tree-suppression note; baseline suite verbatim.

### 10-11 — CLI answer path (Wave 3, technical deps none)
Files: `plugin/tools.py`, `tests/test_permission_cli.py` (new), `tests/test_permission_gate.py`, `plugin/README.md`, `plugin/COVERAGE.md`
1. **Tracer (RED→GREEN, subprocess).** `python plugin/tools.py list-permissions --session-id ses_…` against a `http.server` stub wired through a temp `HOME` service.json + `HERMES_OPENCODE_PORT` → exit 0 and exactly one JSON line; today it exits 2 (`unrecognized arguments`), so the RED run reproduces CR-01 at the real entry.
2. **answer-permission + exit contract.** `argv = sys.argv[2:] if argv is None else argv` in BOTH mains; subprocess proofs for pending→answered, 404→resolved, invalid id→error; exit 0 on success, exit 3 on every error (binding spec — update the `_answer_permission_main` docstring that currently promises 2).
3. **WR-05 replacement + exact commands.** Replace `test_cli_dispatch_includes_permission_subcommands` source-substring assertions with callable + subprocess behavior; extract the documented command shapes from `plugin/README.md` / `_NEXT_ACTION_PERMISSION_ESCALATION` and execute them verbatim against the stub; baseline suite verbatim.

---

## Coverage audit (goal-backward)

| Source | Item | Covered by |
|---|---|---|
| GOAL (ROADMAP SC1 / WAKE-07) | “a delivered/stale event never re-fires” on the live tree path | 10-09 (escalation corroboration), 10-10 (re-delivery suppression) |
| GOAL (ROADMAP SC5 / GATE-01) | “every gate a wake reports is answerable” | 10-11 (CLI entry + subprocess proof) |
| REQ WAKE-07 | cursor + registry dedup/takeover, stale re-fires structurally prevented | 10-09, 10-10 |
| REQ GATE-01 | list/answer routes reachable from the documented entry | 10-11 |
| RESEARCH | E-21 check-before-answer, fail-closed matcher, T-10-28/29/30/32/33 invariants must survive | 10-09 Task 2 (no POST on corroboration reads), 10-11 Task 2 (no blind answer) |
| CONTEXT D-10/D-11/AF-7 | `once`-only auto-answer, `gate: "permission"` steering, forms never auto-answered | preserved by 10-09/10-11 (no decision widening) |
| CONTEXT D-12 / tool contract | route ledger stays in `plugin/COVERAGE.md`; tool count stays 12 (no new registered tool) | 10-09/10-10/10-11 doc tasks |
| USER binding spec | all six bullets above | mapped in the binding table |

**Not planned (catalogued in 10-REVIEW / 10-VERIFICATION, deliberately out of gap scope):** WR-01 (registry file lock), WR-02 (cancel generation check), WR-03 (probe/SIGTERM TOCTOU), IN-01 (hardcoded `auto_answered`), IN-02 (error text), IN-03 (phantom `cursor["types"]`), IN-04 (`--until` validation), IN-05 (index-based install assertions). None blocks the two failed SCs; a plan may absorb one only if it is free inside a task already touching that code. WR-04 is the exception — folded into 10-09 Task 2 because it directly lengthens E-29 escalation storms.

---

## Serialization note

All three plans touch `tests/test_permission_gate.py` (10-09/10-10 add escalation/tree tests; 10-11 replaces the WR-05 assertion), and 10-09/10-10 share `plugin/watcher.py`. File overlap forces one plan per wave even though 10-11 has no technical prerequisite. No parallel lanes.

## Files touched (all git-tracked)

`plugin/watcher.py`, `plugin/tools.py`, `plugin/README.md`, `plugin/COVERAGE.md`, `tests/test_permission_gate.py`, `tests/test_tree_watch.py`, `tests/test_permission_cli.py` (new). No new packages. Tracked-path check: `git ls-files` non-empty for every existing path above.

## Detectors

`api-coverage` and `assumption-delta` are re-run per-plan-run over the plan scope. These are internal defect fixes on existing routes with no new external capability and no singular→plural identity change; the 2026-12-08 phase scope returned `detected: false` for both. At OUTLINE stage no detector artifact (`COVERAGE.md`) is written — `plugin/COVERAGE.md` is the route ledger, not the API-matrix path.

## Flags to surface when the PLANs are written

1. **Exit-code contract change (10-11):** error exits move 2 → 3 per the binding spec for `answer-permission`; the docstring and README must be updated in the same task.
2. **Tree suppression mechanism is design intent only:** the per-plan run picks the persisted-key shape under TDD; it must not suppress a corroborated pending gate and must leave root-only behavior byte-identical.
3. **Live field gate remains human:** E-27/E-29 re-observation in the field and the ten-command proof after the gateway reload stay human/UAT items; offline plans prove mechanism only.
4. **No requirement row is flipped by these plans.** WAKE-07/GATE-01 re-complete only after green re-verification (REQUIREMENTS.md rows are `[ ]` / “Gaps Found” at HEAD).

## OUTLINE COMPLETE
