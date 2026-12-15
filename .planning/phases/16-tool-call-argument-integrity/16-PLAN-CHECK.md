---
phase: 16
verdict: REVISE
checked_at: 2026-12-15
plans:
  - 16-01-PLAN.md
  - 16-02-PLAN.md
  - 16-03-PLAN.md
counts:
  block: 0
  warning: 2
  info: 8
---

# Phase 16 Plan Check — Tool-Call Argument Integrity

Goal-backward verification of 3 plans (waves 1→2→3, depends_on [16-01] / [16-02]) against
`16-SPEC.md` (TGATE-01..05, 7 ACs, 6 prohibitions), `16-CONTEXT.md` (D-01..D-15 locked),
`.planning/REQUIREMENTS.md` (TGATE-01..05 Pending), `.planning/ROADMAP.md` Phase 16 section
(5 success criteria), and `.planning/debug/toolcall-json-parse-issue16.md`.

## Verification evidence (live, at HEAD)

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
- Handler anchors: `answer_form` tools.py:179 (escalate short-circuit :194
  `if escalate or not answers`), `prompt_session` tools.py:1423 (guard :1443,
  settle :1456-1470), `_validate_generic_id` :53-57, `_answer_guidance` :414 (keys
  rearm/next_action), `list_pending_forms` :138 (returns count/empty), `_herdr_result` :313.
- Skill anchors verified in `/root/.hermes/profiles/gsd-pm/skills/gsd/gsd-opencode-pilot/SKILL.md`:
  rule 7 = line 72, rule 9 = line 74 (issue #16 fallback + both scratch scripts), step 4 = line 92,
  Commands ≈110-119; token counts at HEAD: prompt_file=0, answers_file=0, REMOVED=0,
  prompt_agent.py=6, answer_form_safe.py=1 — matches 16-03 grounding exactly.
- README/COVERAGE anchors verified (tool bullets ~30/34, answer_form ~64-66, tool
  baseline ~225, prompt_session ~230-246; COVERAGE rows :14/:17, Notes :33); both files
  mention neither file param yet (0/0).
- MCP surface: `tools.gitea.issue_write`, `tools.gitea.list_issues`, `tools.gitea.issue_read`
  exist; `gsd-tools query commit` verb exists.
- Estimate check `--calibrated`: 16-01 52% / 16-02 56% / 16-03 36% of budget, none over,
  confidence low (0 calibration samples).

## Findings

### WARNING

**W1 — [verification_derivation] RED expectations must match observable behavior (16-01 T1)**
- Plan: 16-01-PLAN.md, task 1, lines 152/185/189
- Evidence: `test_14_name_list_is_exact` (16-01-PLAN.md:152) asserts only that the 14 names
  exist as exported `*_SCHEMA` constants — true at HEAD (verified). Lines 185 and 189 claim
  "Each new test fails at HEAD on missing parameters" / "6 new tests exist and fail".
  The RED evidence file will show **5 failed / 1 passed**, contradicting the stated
  acceptance and risking the executor halting the TDD tracer as "broken RED".
- Required change: correct the expectation to "5 fail / `test_14_name_list_is_exact`
  passes at HEAD (it pins D-06 naming, not shape)" in <behavior>, <acceptance_criteria>
  and <done>; keep the fails_when (selection exits non-zero) as is — it is already accurate.

**W2 — [verification_derivation] RED expectations must match observable behavior (16-02 T1)**
- Plan: 16-02-PLAN.md, task 1, lines 142/180/184
- Evidence: `test_prompt_explicit_wins_over_prompt_file` and
  `test_explicit_answers_wins_over_answers_file` PASS against the post-16-01 tree — the
  current handlers already prefer the explicit `prompt`/`answers` args and silently ignore
  unknown keys (verified: tools.py:183, :1442), so explicit-args-present tests succeed
  without any file-reading code. Line 142 claims "All 10 new tests fail…"; line 180 "Every
  new test fails"; line 184 "10 new named tests exist and fail". RED evidence will show
  **8 failed / 2 passed**.
- Required change: correct the expectation to "8 fail / the 2 explicit-precedence pins
  pass at RED (they guard D-08 precedence through GREEN)" in <behavior>,
  <acceptance_criteria> and <done>. Alternatively move the two precedence tests to the
  GREEN commit if the planner prefers an all-RED task 1 — either route satisfies the
  property; the current contradiction does not.

### INFO

1. **[key_links_planned]** 16-01 key_link `to: plugin/__init__.py` describes the wiring as
   `ctx.register_tool(..., parameters=SCHEMA)` — the actual kwarg is `schema=SCHEMA`
   (plugin/__init__.py:9-14). Cosmetic link-description slip.
2. **[requirement_coverage]** SPEC AC1 says "when projected through `registry._definition()`";
   the planned test asserts the schema dicts directly instead of invoking the (external)
   registry. Verbatim projection is evidenced in the debug artefact, so the substance is
   equivalent — state the deviation explicitly in the plan.
3. **[dependency_correctness]** 16-03 T2 names MCP tools `issue_list` / `issue_get`; catalog
   names are `tools.gitea.list_issues` / `tools.gitea.issue_read`. The plan already hedges
   "(or search)"/"(or equivalent read tool)" — executor resolves.
4. **[scope_sanity]** estimate confidence is low on all three plans (0 calibration samples);
   ratios 52%/56%/36% are well within budget — figures are not yet project-calibrated.
5. **[task_completeness]** `.gsd/tdd-evidence/` is git-tracked (13-01 precedent), not
   gitignored — `git add -f` is unnecessary but harmless; the "documented deviation from
   .gitignore" framing is stale.
6. **[task_completeness]** 16-01 T1: the `-k` selection in <action> differs slightly from the
   one in <verify> (e.g. `integrity` vs `prompt_integrity`); both cover all 6 new tests.
7. **[task_completeness]** 16-02 T2: mixed wording — "whitespace-only file content passes the
   read and then fails the existing `prompt.strip()` guard" — requires the reader to note
   that the PATH-level whitespace rejection is separate from content whitespace; both are
   covered, but the sentence is easy to mis-read.
8. **[task_completeness]** 16-03 T1 verify "SKILL.md absent from `git status`" is trivially
   true (the file lives outside the repo); the real guard is verify #4 (HEAD commit contains
   only the diff file).

## Dimensions

| Dimension | Result |
|---|---|
| 1 Requirement coverage (TGATE-01..05, 7 ACs, 5 ROADMAP SCs) | PASS — every TGATE in ≥1 plan `requirements`; 16-01:01/02/05, 16-02:01/02/03, 16-03:03/04/05; no PROJECT.md requirement silently dropped (RESUME/TEST-03 are other phases) |
| 2 Task completeness | PASS (W1/W2 are expectation-wording) — all `auto`/`tdd` tasks have files/action/verify/done; every automated gate has a `<fails_when>`; all `[HEAD=...]` baselines verified live and accurate |
| 3 Dependency correctness | PASS — waves 1→2→3, depends_on exact, no cycles, no forward refs |
| 3b Undeclared coupling | N/A — no same-wave pairs |
| 4 Key links planned | PASS (info 1) — test→schema pins, handler→argv/POST recordings, schema↔handler file-param wiring all task-implemented |
| 5 Scope sanity | PASS — 2/2/3 tasks, 5/5/5 files/plan, ≤56% token budget |
| 6 must_haves derivation | PASS — truths user-observable (argv token byte-identity, pending count 0, floors), artifacts+key_links consistent |
| 7 Context compliance | PASS — D-01..D-15 all honored at full scope; no deferred ideas implemented; discretion areas exercised within bounds |
| 7b Scope reduction | PASS — no v1/v2/stub language; escape hatch implemented, not deferred |
| 8 Nyquist (8a-8g) | PASS — every automated gate has fails_when + run-as-is command (`env -u PYTHONPATH /usr/bin/python3`), measured counts with provenance, no swallowed-error comparisons, no `^`-anchored tree output |
| 9 Cross-plan contracts | PASS — 16-02 extends (not conflicts with) 16-01's shape pins, declared via wave ordering |
| 10 AGENTS.md compliance | PASS — GSD entry points, explicit-pathspec commits, no merge/push, branch respected |
| 11 Research resolution | PASS — debug artefact marked diagnosed; open questions resolved in CONTEXT.md |
| 12 Pattern compliance | PASS — analogs used correctly; `test_registry.py` correctly NOT used as shape analog; shape-coupled inventory complete (live grep) |
| Verify command format sanity | PASS — no anchor/count red flags; hard-coded counts carry measured provenance |
| Verify command path resolvability | PASS — all targets exist (files, grep tokens, gsd verbs, MCP tools) |

## Minimum revision set (REVISE)

1. 16-01-PLAN.md task 1: fix RED expectation wording (lines 185/189) — `test_14_name_list_is_exact` passes at HEAD.
2. 16-02-PLAN.md task 1: fix RED expectation wording (lines 142/180/184) — the two explicit-precedence tests pass at RED.

No blocker. Both fixes are expectation corrections; no task, requirement, decision or
prohibition changes.
