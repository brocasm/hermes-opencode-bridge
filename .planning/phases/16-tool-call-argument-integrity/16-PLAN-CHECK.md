---
phase: 16
verdict: PASS
checked_at: 2026-12-15
revision: 2
plans:
  - 16-01-PLAN.md
  - 16-02-PLAN.md
  - 16-03-PLAN.md
counts:
  block: 0
  warning: 0
  info: 8
prior_verdicts:
  - revision: 1
    verdict: REVISE
    blockers: 0
    warnings: 2
    resolved_by_commit: 0f14a21
---

# Phase 16 Plan Check — Tool-Call Argument Integrity (iteration 2, PASS)

## Revision-2 re-verification

Planner revision 1 (`0f14a21`) addressed both REVISE warnings. Re-checked the changed
sections against live code state and re-ran the mechanical gates:

- **W1 (16-01 T1 RED expectation) — RESOLVED.** `<behavior>`, `<action>` (EXPECTED line),
  `<acceptance_criteria>` and `<done>` now all state 5 failed / 1 passed with
  `test_14_name_list_is_exact` passing at HEAD because it pins the D-06 name list, not
  shape. The `<fails_when>` now requires the selection to *not* show "5 failed / 1 passed"
  — consistent and accurate against the verified baseline (all 14 constants exist at HEAD).
- **W2 (16-02 T1 RED expectation) — RESOLVED.** All five statements now agree: 8 of the 10
  new tests fail at the post-16-01 tree; the 2 explicit-precedence pins
  (`test_prompt_explicit_wins_over_prompt_file`, `test_explicit_answers_wins_over_answers_file`)
  pass at RED because the current handlers prefer explicit prompt/answers and ignore unknown
  keys (verified: tools.py:183/:1442), guarding D-08 precedence through GREEN. The
  `<fails_when>` reads "10 failed / 2 passed" over the 12 selected tests (8 new + 2 updated
  content-identity fail; 2 precedence pass) — arithmetically consistent with the plan's own
  test list and the verified handler behavior.
- **-k selection alignment (info 6) — RESOLVED.** 16-01 T1 `<action>` and `<verify>` now use
  the same selection string.
- **Key-link kwarg (info 1) — RESOLVED.** 16-01 key_link now reads
  `ctx.register_tool(..., schema=SCHEMA)` (line 52), matching plugin/__init__.py.
- **Projection deviation (info 2) — RESOLVED.** Explicitly recorded at 16-01 line 130.
- **Whitespace path-vs-content ambiguity (info 7) — RESOLVED.** 16-02 lines 201 and 206 now
  separate path-level whitespace rejection from whitespace-only file *content* handled by
  the existing `prompt.strip()` guard / JSON non-object checks.
- **16-03 D-15 (revision request) — RESOLVED.** Commit-hygiene clause in the objective
  (line 91), mirroring 16-01/16-02.
- **MCP tool names (info 3) — RESOLVED.** Now `tools.gitea.list_issues` (line 180) and
  `tools.gitea.issue_read` (line 190), matching the catalog.
- **SKILL.md verify note (info 8) — RESOLVED.** The `<fails_when>` now points to the
  substantive one-file-commit guard (line 155).

Re-run gates at 0f14a21:

- `verify.plan-structure`: 16-01 valid=true (1 pre-existing R4 warning, 2 tasks), 16-02
  valid=true (0 warnings, 2 tasks), 16-03 valid=true (1 pre-existing R4 warning, 3 tasks).
- `check.decision-coverage-plan` vs 16-CONTEXT.md: **passed=true, 15/15** decisions covered.
- No regression sweep needed beyond spot checks: commit 0f14a21 touched only the three
  PLAN.md files and this report; every baseline verified in iteration 1 (14 register_tool
  calls, 0 `parameters` keys in schemas.py, 418 passed/16 skipped suite, skill token counts
  0/0/0, README/COVERAGE 0 mentions) is untouched by the revision.

## Iteration-1 record (superseded verdict: REVISE)

### Verification evidence (live, at HEAD)

- Baseline suite run for real: `env -u PYTHONPATH /usr/bin/python3 -m pytest tests/ -q`
  → **418 passed, 16 skipped** (434 collected, 33 s). Ratchet arithmetic verified: 418+6=424
  (16-01 floor), 424+10=434 (16-02/16-03 floor). Floors stated in all three plans are exact.
- `plugin/__init__.py`: exactly **14** `ctx.register_tool(` calls; kwarg is `schema=schemas.X`.
- `plugin/schemas.py`: 14 `*_SCHEMA` constants, none carries a `parameters` key;
  `grep -c parameters` = 0, `prompt_file|answers_file` = 0, `normalize_tool_schema` = 0 —
  every `[HEAD=...]` baseline notation in the plans is accurate.
- Shape-coupled assertion inventory complete: only `tests/test_prompt_session.py`
  (:153-164 contract, :433-444 settle) and `tests/test_read_session_messages.py`
  (:123-134) read `schema["properties"]/["required"]` at top level;
  `tests/test_install.py:25-63` is identity-only (`schema is schemas.X`), unaffected.
- Handler anchors: `answer_form` tools.py:179 (escalate short-circuit :194), `prompt_session`
  tools.py:1423 (guard :1443, settle :1456-1470), `_validate_generic_id` :53-57,
  `_answer_guidance` :414 (keys rearm/next_action), `list_pending_forms` :138
  (count/empty), `_herdr_result` :313.
- Skill anchors verified in
  `/root/.hermes/profiles/gsd-pm/skills/gsd/gsd-opencode-pilot/SKILL.md`: rule 7 = line 72,
  rule 9 = line 74, step 4 = line 92, Commands ≈110-119; token counts at HEAD:
  prompt_file=0, answers_file=0, REMOVED=0, prompt_agent.py=6, answer_form_safe.py=1.
- README/COVERAGE anchors verified (tool bullets ~30/34, answer_form ~64-66, tool baseline
  ~225, prompt_session ~230-246; COVERAGE rows :14/:17, Notes :33); both files mention
  neither file param yet.
- MCP surface: `tools.gitea.issue_write`, `tools.gitea.list_issues`, `tools.gitea.issue_read`
  exist; `gsd-tools query commit` verb exists.
- Estimate check `--calibrated`: 16-01 52% / 16-02 56% / 16-03 36% of budget, none over,
  confidence low (0 calibration samples).

### Resolved warnings (iteration 1)

- W1 — 16-01 T1 claimed "6 new tests fail at HEAD"; `test_14_name_list_is_exact` passes
  (name-existence pin, not shape). Fixed in 0f14a21.
- W2 — 16-02 T1 claimed "all 10 new tests fail"; the 2 explicit-precedence tests pass at
  the post-16-01 tree (handlers already ignore unknown keys). Fixed in 0f14a21.

### Advisories (info, carried — none requires revision)

1. [scope_sanity] Estimates carry confidence=low (0 calibration samples); ratios 52%/56%/36%
   within budget — figures are not yet project-calibrated.
2. [task_completeness] `.gsd/tdd-evidence/` is git-tracked (13-01 precedent), not gitignored
   — `git add -f` unnecessary but harmless; "documented deviation" framing is stale.
3. [task_completeness] 16-02 T2 mixed wording on whitespace handling — clarified in
   revision 1 (line 201/206).
4. [task_completeness] 16-02 T1 test-1 wording "difference in UTF-8 byte length matches
   payload.encode" is loose; executor-level, intent unambiguous (byte identity).
5. [dependency_correctness] 16-03 T1 evidence `diff -u` via `/tmp/skill-before-16-03.md` —
   throwaway copy outside the repo; acceptable, diff is committed as evidence.
6. [verify format] 16-03 T2 read-back JSON: plan already provides a fallback shape if the
   MCP result cannot be written verbatim — good.
7. [task_completeness] 16-01 T1 empty/null-prompt rejection is bundled inside the prompt
   integrity test to keep the new-test count at 6 — intentional, documented.
8. [task_completeness] 16-03 T1 verify "SKILL.md absent from git status" is trivially true
   (file outside repo); the fails_when now names the substantive guard.

### Dimensions

| Dimension | Result |
|---|---|
| 1 Requirement coverage (TGATE-01..05, 7 ACs, 5 ROADMAP SCs) | PASS — every TGATE in ≥1 plan `requirements`; no PROJECT.md requirement silently dropped |
| 2 Task completeness | PASS — all tasks have files/action/verify/done; every automated gate has `<fails_when>`; all `[HEAD=...]` baselines live-verified |
| 3 Dependency correctness | PASS — waves 1→2→3, depends_on exact, no cycles |
| 3b Undeclared coupling | N/A — no same-wave pairs |
| 4 Key links planned | PASS — test→schema pins, handler→argv/POST recordings, file-param wiring task-implemented |
| 5 Scope sanity | PASS — 2/2/3 tasks, 5/5/5 files/plan, ≤56% token budget |
| 6 must_haves derivation | PASS — user-observable truths, consistent artifacts/key_links |
| 7 Context compliance | PASS — D-01..D-15 all honored (15/15 decision-coverage gate re-run at revision 1); no deferred ideas implemented |
| 7b Scope reduction | PASS — no v1/v2/stub language; escape hatch implemented |
| 8 Nyquist (8a-8g) | PASS — fails_when on every gate, run-as-is commands, measured counts with provenance |
| 9 Cross-plan contracts | PASS — 16-02 extends 16-01's pins deliberately, wave-ordered |
| 10 AGENTS.md compliance | PASS — GSD entry points, explicit pathspecs, no merge/push |
| 11 Research resolution | PASS — debug artefact diagnosed; open questions resolved |
| 12 Pattern compliance | PASS — analogs correct; shape-coupled inventory complete |
| Verify command format sanity | PASS — no anchor/count red flags |
| Verify command path resolvability | PASS — all targets exist |

### Final verdict

**PASS** — 0 blockers, 0 warnings, 8 carried advisories. Plans verified.
Run `/gsd-execute-phase 16` to proceed.
