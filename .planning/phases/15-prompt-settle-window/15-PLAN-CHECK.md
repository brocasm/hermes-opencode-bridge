# Phase 15 Plan Check — VERIFICATION PASSED

**Phase:** 15-prompt-settle-window
**Plans checked:** 4 (15-01..15-04, committed 97deee4)
**Checked:** 2026-12-15, worktree hermes-opencode-bridge-wt-issues, HEAD dfd89ea
**Status:** PASS — 0 blocker, 0 warning, 3 info

## Goal-backward coverage

Phase goal (ROADMAP § Phase 15): `prompt_session` (herdr mode) returns only after the dispatch is
observable — bounded settle window moves the duplicate-prompt race into the bridge (Gitea #15).

| Req | Plans claiming it (frontmatter `requirements`) | Covering tasks |
|-----|-----------------------------------------------|----------------|
| WAKE-14 | 15-01, 15-02 | 15-01 T1/T2 (restore + contract tests), 15-02 T1/T2/T3 (settle loop, strict `>`, deadline bound) |
| WAKE-15 | 15-01, 15-02, 15-03 | 15-02 T2/T3 (additive fields both paths), 15-03 T3 (request log proves preserved keys) |
| WAKE-16 | 15-03 | 15-03 T1/T2/T3 (`_fresh_children`, one GET /session, inconclusive degradation) |
| WAKE-17 | 15-01, 15-02, 15-04 | 15-02 T1/T2 (timeout validation, never-raise, elapsed bound), 15-04 T3 (final regression gates) |
| WAKE-18 | 15-01, 15-03, 15-04 | 15-03 T3 (request-log proof), 15-04 T2 (`test_prompt_session_never_posts_to_rest_api`) |
| WAKE-19 | 15-01, 15-04 | 15-04 T1/T2 (plugin+root README, COVERAGE, residual-race wording), 15-01/02/03 (regression floors) |

No requirement is uncovered. Ratchet floors stated and consistent: 373 (measured this check:
`373 passed, 16 skipped in 30.18s` at HEAD dfd89ea) → 385 → 393 → 398 → 405 → 409 → ≥410 passed,
16 skipped; tool count 13 → 14 with index-7 registration and shifted install-test indices planned.

## Decision coverage (15-CONTEXT.md D-01..D-07)

- **D-01** two-commit restoration: 15-01 = verbatim port (T1 RED / T2 GREEN commits, port source
  L1349-1429 read-only, "no renames, no refactors, no settle logic"). Covered.
- **D-02** 3000 ms default, `settle_timeout_ms` bool-first validation before any herdr call, 250 ms
  interval, deadline-before-sleep + clamp: 15-02 T1 test 5 (zero-invocation validation), T2 action
  steps 1/3. Covered.
- **D-03** additive response: 15-02 T1 test 3/T2 step 4 (all 7 installed keys + 3 additive). Covered.
- **D-04** timeout never raises, get-failure → timeout path: 15-02 T3 tests 1-2, both `settled:false`
  payloads. Covered.
- **D-05** single post-settle GET /session scan, inconclusive semantics, array-always (pinned,
  supersedes SPEC object variant within planner discretion): 15-03 T2. Covered.
- **D-06** no watcher import: grep gate 0 in 15-03 T2 and 15-04 T3; `_fresh_children` pure helper in
  tools.py (within D-06 discretion). Covered.
- **D-07** read-only request-log test: 15-03 T3 `test_read_only_request_log_settle_window`
  (exactly 1 prompt, gets only, 1 GET /session, `posts == []`). Covered.

## Prohibition coverage

All 7 SPEC prohibitions appear in every plan's `must_haves.prohibitions` with per-plan
verification (test / judgment / regression / review). Verified in all 4 frontmatter blocks.

## TDD discipline

RED and GREEN are separate commits with explicit pathspecs per task; evidence paths
`.gsd/tdd-evidence/15-01..04/` stated with `git add -f` fallback. 15-02 T3 and 15-03 T3 are
RED→GREEN pairs with `test(...)`/`fix(...)` commit prefixes.

## Dependency / wave ordering

15-01 (wave 1, deps []) → 15-02 (wave 2, dep 15-01) → 15-03 (wave 3, dep 15-02) → 15-04 (wave 4,
dep 15-03). Acyclic, no forward references, wave = max(deps)+1. Harness extends additively across
plans (12 + 8 + 5 + 7 + 4 + 1 = 37 new tests, all additive).

## Structural verification

`verify.plan-structure` on all 4 plans: `valid: true`, 0 errors, 0 warnings, every task has
files/action/verify/done. Baseline notations (`[HEAD=13 EXPECT==14]`) present and consistent with
measured HEAD state (tool count reads 13 at HEAD dfd89ea — B1-false, notation correctly shows
pre-execution state).

## Scope fence

No plan touches api-mode settle, blanket sleep, gate auto-answer, launch/watch/answer_form or
read_session_messages contracts, `.planning/config.json`, `.planning/FOLLOW-UPS.md`,
`.planning/ORCHESTRATION_LOG.md`, or the installed tree. No merge/push/PR. Deferred ideas
(api-mode settle, full closure enumeration, installed-tree sync) are absent — 15-04 explicitly
defers the sync as a PO/deploy item, matching the deferred list.

## Threat model

Unique threat IDs T-15-01..T-15-14 (+ shared T-15-SC), each with disposition and named mitigating
tests. ASVS L1 with `security_block_on: high`: all high-severity threats (T-15-01/05/06/09/13)
have named offline tests.

## Grounding live-verified (this check)

- HEAD dfd89ea on `gsd/issues-8-15-16-17`; plans at 97deee4; only PM journal commits after
  3a3dfec — no code drift, baseline valid.
- `plugin/__init__.py` tool count = 13; `tests/test_install.py:42` asserts 13.
- Repo has no `prompt_session`; `close_session` starts at plugin/tools.py:1349 (seam as planned).
- Installed tree: `def prompt_session` at installed tools.py:1349, `PROMPT_SESSION_SCHEMA` at
  installed schemas.py:91 — port sources exist and are readable.
- `plugin/client.py:23 build_client`, `plugin/watcher.py:951 _active_children`,
  `plugin/watcher.py:892 _resolve_tree_members` — reference anchors correct.
- plugin/README.md L7 "registering 13 tools", L219 "369 passed, 16 skipped", L224
  "must be **13**"; root README.md L7/L29/L76 stale 13 counts — exactly as 15-04 describes.
- Full suite measured: `373 passed, 16 skipped in 30.18s` — baseline claim confirmed.

## Issues

### Info (advisory only — no revision required)

1. **[scope_sanity]** Plan 15-02 Task 2 step 2 marks the pre-capture of `obs_session_id` as
   optional ("no behavior change yet if simpler to defer to Task 3 — either is fine"). This is a
   deliberate deferral pinned by Task 3 tests; harmless because Task 3 owns the behavior. The
   executor should not treat "either is fine" as license to skip the backfill entirely — Task 3
   makes it mandatory.
2. **[task_completeness]** Plan 15-03 Task 3 acknowledges RED tests "may pass immediately" (the
   implementation from Task 2 already satisfies most pins). The `t3-RED.txt` evidence file is still
   required even if green; executor should record the actual result rather than fabricating a RED
   run.
3. **[scope_sanity]** estimate blocks carry `confidence: low` (40-48k tokens/plan, 2-3 tasks each,
   5-7 files). Task/file counts are within thresholds; token figures are uncalibrated but advisory
   only per estimate policy.

## Verdict

**PASS.** All 6 requirements covered by tasks; D-01..D-07 implemented; 7/7 prohibitions in every
plan; TDD RED/GREEN with evidence paths; suite ratchet 373→≥410 verified against the measured
baseline; dependency graph valid waves 1→4; scope fence intact; threat mitigations mapped to named
tests. No blocker or warning. Proceed to `/gsd-execute-phase 15`.
