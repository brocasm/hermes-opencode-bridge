# Phase 13 Plan 04: Documentation of the delivered WAKE-12/WAKE-13 contract (AC8) Summary

**One-liner:** All four AC8 doc targets now state the DELIVERED contract — `parent_supervising` on exit 2 with a no-re-prompt/no-re-arm `next_action`, `tree.children` `{id, agent}` descriptors, the strict `idle > time.busy` predicate on both classifiers, and the bounded omission-only `parent_last_message`/`parent_last_message_id` enrichment — with the out-of-repo pilot skill updated in place and intentionally NOT committed (D-09/D-11).

---
phase: 13-wake-classification-correctness
plan: "04"
subsystem: documentation
tags: [wake-12, wake-13, ac8, documentation, offline]
requires:
  - 13-01 (unified terminal predicate is_terminal — strict idle > busy)
  - 13-02 (parent_supervising classification, tree.children, exit 2, next_action)
  - 13-03 (parent_last_message/parent_last_message_id enrichment, bounds, omission-only)
provides:
  - "plugin/README.md: strict completion predicate, parent_supervising in the status vocabulary, arm-time parent-supervising rule, tree.children field, enrichment in the additive-tail order"
  - "plugin/COVERAGE.md: message-route row records the ?order=desc enrichment use; children row stays OPT-OUT/404"
  - ".planning/REQUIREMENTS.md: WAKE-12/WAKE-13 checked as delivered; traceability rows Complete"
  - "OUT-OF-REPO (intentionally uncommitted, D-09/D-11): /root/.hermes/profiles/gsd-pm/skills/gsd/gsd-opencode-pilot/SKILL.md — rule 7 parent-supervising wake branch + upgraded active-child pitfall"
affects: []
tech-stack:
  added: []
  patterns: [doc-to-source fidelity gate (every documented contract string mechanically checked against plugin/watcher.py), anti-fabrication (no live-verification claim before E-30)]
key-files:
  created:
    - .planning/phases/13-wake-classification-correctness/13-04-SUMMARY.md
  modified:
    - plugin/README.md
    - plugin/COVERAGE.md
    - .planning/REQUIREMENTS.md
    - /root/.hermes/profiles/gsd-pm/skills/gsd/gsd-opencode-pilot/SKILL.md (OUTSIDE the repo — never staged or committed)
decisions:
  - "Documented the DELIVERED additive-tail emission order (stale -> tree -> parent_last_message -> parent_last_message_id -> gate tail) instead of the plan's literal 'after tree and before stale': the source (_build_payload, WAKE-11 comment 'BEFORE tree') emits stale before tree; the plan's anti-fabrication rule (document delivered reality, record the delta) governs. See Delta from plan."
  - "README tail key count updated seven -> nine to match the two delivered enrichment keys."
  - "Pilot skill upgraded in place at its out-of-repo absolute path; pre-existing 'An active child has...' heuristic and stale-idle recovery guidance kept, not deleted."
metrics:
  duration_minutes: 25
  completed: 2026-12-11
  tasks_completed: 3
  files_modified: 4
  tests_added: 0
status: complete
actuals:
  tokens: 4773
  tasks: 3
  commits: 3
  plan_head_before: e2b86c2da77e4b5f02acbd2318488ef221b1793f
  plan_head_after: 21d1c79
requirements-completed: [WAKE-12, WAKE-13]
---

## Accomplishments

Task 1 (tracer) — `plugin/README.md` wake contract, five anchored edits (commit `686d7de`):
1. **api-mode completion signal (:124):** done only when `time.idle` is STRICTLY greater than `time.busy` — terminal predicate `idle > time.busy`, the SAME shared predicate governing the watch waiter (`watcher._session_done` via `session_state.is_terminal`) and the tool-side status check (`tools._api_session_status`); equal/older idle and never-run sessions are not done; terminal `outcome` corroborates but never gates terminality.
2. **Status vocabulary (:148):** `stale`, `cancelled` and `parent_supervising` are additive status values on exit **2**; exit codes remain **0/2/3**.
3. **§Arm-time behavior:** idle parent with ≥1 active descendant (in the WAKE-10 closure, `time.busy` set, no `time.idle`, no terminal `outcome`, `time.updated` strictly after the parent `time.idle`) classifies `parent_supervising` on exit **2** instead of the arm-time done exit; `next_action` forbids BOTH re-prompting and re-arming and points at `tree.children`; terminal-outcome descendant never active; zero active children keep the done wake byte-for-byte.
4. **§Tree coverage:** `children` documented — active descendants as flat `{id, agent}` descriptors, present ONLY when ≥1 child is active; membership and count contractual, order not.
5. **§Wake payload contract:** additive-tail order documented as `stale`, `tree`, `parent_last_message`, `parent_last_message_id`, `gate`, `auto_answered`, `permission_id`, `catchup`, `catchup_reason`; enrichment = newest assistant `type:text` from `GET /session/{id}/message?order=desc` (synthetic `idle` entries and `reasoning` parts skipped), ≤600 code points, CR/LF stripped, OMITTED entirely — never fabricated — on failure, wake still emitted once with the same exit code.

Task 2 — ledger + requirements (commit `21d1c79`):
- `plugin/COVERAGE.md` message-route row (:15) keeps decision `INTEGRATE` and now records the enrichment use (`?order=desc`, `parent_last_message` + `parent_last_message_id`, 600-code-point bound, CR/LF strip, idle/reasoning skip, omission-only — never a retry, never a fabricated value). No new row, no reorder.
- Children-resolution row (:30) byte-identical: `OPT-OUT`, NEGATIVE probe 2026-12-08, parentID scan IS the mechanism (AC4 — no route decision flipped).
- `.planning/REQUIREMENTS.md`: WAKE-12/WAKE-13 bullets checked (text unchanged); traceability rows → `Complete`; RESUME-01/02 and TEST-03 untouched.

Task 3 — out-of-repo pilot skill (NO commit by design, D-09/D-11):
- `/root/.hermes/profiles/gsd-pm/skills/gsd/gsd-opencode-pilot/SKILL.md` rule 7 ("Handle the wake") gained the delivered `parent_supervising` branch: exit 2 + `rearm: drop` means root idle while supervising an active child; enumerate `tree.children` and move the watch to the active child; NEVER re-prompt the root, NEVER re-arm the same watch (AF-7); `parent_last_message`/`parent_last_message_id` (≤600 code points) usable as handoff summary when present, absent means the message call failed and the wake still stands — no re-fetch loop, no inferred text.
- Pitfalls: the pre-existing "An active child has `time.busy` set…" bullet KEPT and upgraded — the bridge now reports the case as `parent_supervising` with `tree.children`, so the operator reads the status instead of inferring it; a plain `done` wake now requires the strict `idle > time.busy` predicate (stale pre-re-prompt idle no longer fires `already done at arm`); stale-idle recovery guidance retained for older installs.

## Intentional uncommitted deliverable (D-09/D-11)

| Path | Status |
|------|--------|
| `/root/.hermes/profiles/gsd-pm/skills/gsd/gsd-opencode-pilot/SKILL.md` | Edited in place; OUTSIDE the worktree; never staged or committed — operator deliverable, recorded here so a later deployment keeps or re-applies it deliberately |

## Delta from plan (source-fidelity, recorded per the anti-fabrication rule)

- **Additive-tail order:** plan action item 5 said to insert the enrichment keys "immediately AFTER `tree` and BEFORE `stale`". The delivered `_build_payload` emits `stale` BEFORE `tree` (WAKE-11 source comment) and the enrichment AFTER `tree` (13-03), so the README now documents the delivered emission order `stale → tree → parent_last_message → parent_last_message_id → gate tail`. All delivered field names match the plan exactly (`parent_supervising`, `tree.children`, `parent_last_message`, `parent_last_message_id`, `idle > time.busy`); the source-presence gate is green (`missing-from-readme: []`, `delivered-in-source` == the three delivered strings).
- **Tail key count:** "All seven keys are additive" → "All nine keys" (two delivered enrichment keys added).
- No other identifier delta between plan and delivered source.

## Verification (all offline — D-10)

| Gate | Result |
|------|--------|
| T1 literals (`parent_supervising`, `idle > time.busy`, `parent_last_message`, `tree.children` in README) | PASS |
| T1 §Arm-time region contains `parent_supervising` | PASS |
| T1 §Wake payload contract region contains `parent_last_message` | PASS |
| T1 source-presence gate (3 delivered strings in watcher.py, 0 missing from README) | PASS |
| T2 COVERAGE ledger (enrichment reason; children row `OPT-OUT` + NEGATIVE probe 2026-12-08 intact) | PASS |
| T2 REQUIREMENTS (2 `Complete` Phase-13 rows; 2 checked WAKE-12/13 bullets) | PASS |
| T2 no code/test file modified | PASS |
| T3 pilot skill (`parent_supervising`, `parent_last_message`, `tree.children`; out-of-repo; heuristic + `time.updated` kept) | PASS |
| Full suite `python3 -m pytest -q` (PYTHONPATH unset) | **324 passed / 16 skipped** — baseline held |
| Scope: `git status` shows only the intended files (+ pre-existing dirty `.planning/config.json`, untouched) | PASS |

No code, test, tool-count (12), exit-code ({0,2,3}) or `done`-payload change: this plan edited documentation only.

## Live-sample hand-off (E-30, D-10)

AC1/AC3 live verification is PO-blocked behind Phase-12 human item **E-30** (installed-tree sync + `hermes gateway restart`). This plan states the contract, never a live sample; no live result is claimed anywhere in the four doc targets. After E-30, the live AC1 (parent-supervising wake on issue-#9-shaped state) and AC3 (byte-compat done payload with zero active children) samples can be captured against the installed service.

## Deviations from Plan

None beyond the recorded source-fidelity delta above (which the plan's own anti-fabrication rule mandates: document the delivered reality, record the delta). No Rule 1/2/3 fixes were needed; no checkpoint was hit; no auth gate occurred.

## Self-Check: PASSED

- All 5 deliverable files exist (3 repo docs + SUMMARY + out-of-repo pilot skill).
- Task commits `686d7de` (task 1) and `21d1c79` (task 2) are ancestors of HEAD; task 3 is intentionally uncommitted (D-09/D-11).
- Stub scan: no TODO/FIXME/placeholder introduced (docs-only plan).
- Full suite 324 passed / 16 skipped after all doc edits.
