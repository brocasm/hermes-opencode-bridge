---
phase: 16-tool-call-argument-integrity
plan: 01
subsystem: plugin-tooling
tags: [hermes-plugin, opencode, schema, tool-call, json, unicode, tdd]

# Dependency graph
requires:
  - phase: 15
    provides: prompt_session/answer_form handlers and offline test harness (repo-first import, FakeHerdr)
provides:
  - "All 14 exported tool schemas wrapped in a real parameters object ({type, description, parameters}) so Hermes' registry projects a real argument schema instead of an empty one"
  - "Offline shape-regression guard suite (tests/test_schema_shape.py) pinning the 14-name list, wrapper shape, and ANSWER/PROMPT_SESSION content identity"
  - "Payload-integrity tests proving >500-code-point accented prompt and accented reason survive JSON round-trip and reach handlers intact"
affects: [phase-16, TGATE-01, TGATE-02, TGATE-05, gsd-opencode-pilot skill procedure]

actuals:
  tokens: 11420    # chars/4 over the realized diff (45678 chars, excl. .planning/.gsd)
  tasks: 2
  commits: 2       # MEASURED: git rev-list --count 49722b1..1c0551d
  plan_head_before: 49722b1767f5aeb97ad7d617573dc2d7034a260a
  plan_head_after: 1c0551ddf153808659b35506aca54ac3d8a2cced

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Tool schemas follow Hermes registry convention: top-level {type, description, parameters:{type, properties, required}}; content lives under parameters"
    - "Shape guards are offline/stdlib-only tests reading schemas module directly (repo-first import harness)"

key-files:
  created:
    - tests/test_schema_shape.py
  modified:
    - plugin/schemas.py
    - tests/test_prompt_session.py
    - tests/test_answer_form.py
    - tests/test_read_session_messages.py

key-decisions:
  - "Re-shape all 14 schema literals in place with byte-identical content under parameters (D-01/D-02/D-04); no runtime normalizer, no pydantic changes, plugin/__init__.py untouched"
  - "Integrity tests assert the schema-exposes-argument guard FIRST so they fail RED at HEAD with KeyError 'parameters' (plan-required 5 failed / 1 passed)"
  - "Evidence files staged with git add -f (.gsd/ is gitignored; documented precedent from phases 13/15)"

patterns-established:
  - "TDD evidence files at .gsd/tdd-evidence/<phase>-<plan>/t<N>-RED.txt / t<N>-GREEN.txt with CMD/DATE/TARGET/EXPECTED header lines"

requirements-completed: [TGATE-01, TGATE-02, TGATE-05]

coverage:
  - id: D1
    description: "All 14 tool schemas carry a parameters wrapper with original content (incl. the 3 empty schemas)"
    verification:
      - kind: unit
        ref: "tests/test_schema_shape.py#test_all_14_schemas_have_parameters_wrapper"
        status: pass
      - kind: unit
        ref: "tests/test_schema_shape.py#test_14_name_list_is_exact"
        status: pass
    human_judgment: false
  - id: D2
    description: "ANSWER_SCHEMA and PROMPT_SESSION_SCHEMA content pinned byte-identical after re-shape"
    verification:
      - kind: unit
        ref: "tests/test_schema_shape.py#test_answer_schema_content_identity"
        status: pass
      - kind: unit
        ref: "tests/test_schema_shape.py#test_prompt_session_schema_content_identity"
        status: pass
    human_judgment: false
  - id: D3
    description: ">500-code-point accented prompt survives JSON round-trip and reaches herdr argv byte-exact; empty/null prompts still rejected"
    requirement: TGATE-01
    verification:
      - kind: unit
        ref: "tests/test_prompt_session.py#test_prompt_integrity_long_accented_payload_roundtrip"
        status: pass
    human_judgment: false
  - id: D4
    description: "Accented answer_form reason consumes the pending form; list_pending_forms then reports count 0"
    requirement: TGATE-02
    verification:
      - kind: unit
        ref: "tests/test_answer_form.py#test_answer_form_accented_reason_consumes_form_and_pending_count_zero"
        status: pass
    human_judgment: false
  - id: D5
    description: "Faulty serialization layer identified (registry parameters projection) and remedied in-repo via the wrapper"
    requirement: TGATE-05
    verification:
      - kind: other
        ref: ".planning/debug/toolcall-json-parse-issue16.md (committed ac8491a) + plugin/schemas.py re-shape (1c0551d)"
        status: pass
    human_judgment: false

duration: 5min
completed: 2026-12-15
status: complete
---

# Phase 16 Plan 01: Tool-Call Argument Integrity Summary

**All 14 Hermes tool schemas re-shaped in place to wrap their properties/required under a real `parameters` object (byte-identical content), fixing the root cause of malformed-JSON tool args on long/non-ASCII payloads (issue #16), guarded by a new offline shape suite and two payload-integrity tests.**

## Performance

- **Duration:** ~5 min
- **Started:** 2026-12-15T15:12:34Z
- **Completed:** 2026-12-15T15:17:15Z
- **Tasks:** 2
- **Files modified:** 6 (plugin/schemas.py, 4 test files, evidence)

## Accomplishments
- RED→GREEN TDD: new failing guards first (5 failed / 1 passed at HEAD, evidence committed), then the re-shape flipped all 6 to passing (6 passed selection).
- Full offline suite: **424 passed / 16 skipped** (baseline 418/16 + 6 new tests; no test removed, xfailed, or skipped).
- Content identity verified programmatically: every schema's description/properties/required is byte-identical to the pre-fix version; only nesting changed.
- Tool registration untouched: 14 `ctx.register_tool(` calls in plugin/__init__.py; no normalizer (`normalize_tool_schema` count 0); `parameters` occurrences in plugin/schemas.py = 14.
- TGATE-01/02 payload integrity proven offline: >500-code-point accented+emoji prompt round-trips through json.dumps(ensure_ascii=True) and reaches the herdr argv token byte-exact; accented answer_form reason consumes the form (count 1→0).

## Task Commits

1. **Task 1: RED — schema-shape regression guard + payload-integrity probes** — `175e475` (test)
2. **Task 2: GREEN — wrap all 14 tool schemas in parameters object** — `1c0551d` (fix)

## Files Created/Modified
- `tests/test_schema_shape.py` (created) — 4 offline tests: wrapper shape for all 14, exact 14-name list, content-identity locks for ANSWER_SCHEMA and PROMPT_SESSION_SCHEMA; explicit SCHEMA_NAMES tuple, repo-first import harness.
- `plugin/schemas.py` — all 14 `*_SCHEMA` literals re-shaped in place to `{type, description, parameters:{type, properties, required}}`; pydantic models and HEALTH_CHECK_SCHEMA position unchanged; no imports added.
- `tests/test_prompt_session.py` — new `test_prompt_integrity_long_accented_payload_roundtrip`; shape assertions in `test_schema_declares_prompt_session_contract` and `test_settle_schema_exposes_default_3000` moved under `parameters` with identical pins.
- `tests/test_answer_form.py` — new `test_answer_form_accented_reason_consumes_form_and_pending_count_zero` with stateful `_mock_form_client` (POST records {path,json} and clears pending; GET returns {"data": pending}); `import schemas` added; existing `_mock_post` untouched.
- `tests/test_read_session_messages.py` — `test_schema_declares_doe01_parameters` assertions moved under `parameters` with identical key/default pins.
- `.gsd/tdd-evidence/16-01/t1-RED.txt`, `.gsd/tdd-evidence/16-01/t2-GREEN.txt` — TDD evidence (staged with `git add -f`).

## Decisions Made
- Re-shape in place, content byte-identical (D-01/D-02/D-04) — verified by loading old (HEAD) and new schemas.py and comparing description/properties/required per schema.
- Integrity tests lead with the schema-exposes-argument assertion so RED fails on `KeyError: 'parameters'` (substantive, not collection errors) — matches plan's 5 failed / 1 passed expectation exactly.
- Empty schemas (HEALTH_CHECK, SESSION, LIST_WATCHES) get the same wrapper with `"properties": {}`, `"required": []` — no per-tool exception.

## Deviations from Plan

**1. [Process note — dispatch-sanctioned] Non-agent-* commit branch**
- The executor skill bundle's per-commit HEAD assertion rejects branches outside the `agent-*`/`worktree-agent-*` namespace. Dispatch explicitly overrides: ISOLATION=none, commits on the pinned PO-owned branch `gsd/issues-8-15-16-17`. Precedent exists (prior phase commits on this branch). No switch/merge/push performed.

**2. [Process note] Evidence files staged with `git add -f`**
- `.gsd/tdd-evidence/` is gitignored; committing TDD evidence requires force-add (documented precedent from phases 13/15). No `.planning/config.json` or `.planning/state.json` staged.

---

**Total deviations:** 2 process notes (both dispatch-sanctioned; no code deviations)
**Impact on plan:** None — plan executed exactly as written for all code/test content.

## Issues Encountered
None. RED selection matched the plan's expectation exactly (5 failed / 1 passed) on the first run after adding the schema-guard-first assertions to the two integrity tests.

## Known Stubs
None.

## Next Phase Readiness
- Schema shape fix ships; TGATE-03/04 (scratch-script workaround removal from `gsd-opencode-pilot` procedure) remain open for a follow-up plan.
- Live verification (real Hermes registry projecting the parameters schema to Anthropic conversion) is UAT-side; offline guards prove shape and payload integrity.

## Self-Check: PASSED

All created/modified files exist; task commits `175e475` and `1c0551d` are ancestors of HEAD; suite counts verified (RED 5 failed/1 passed; GREEN selection 6 passed; full suite 424 passed/16 skipped).

---
*Phase: 16-tool-call-argument-integrity*
*Completed: 2026-12-15*
