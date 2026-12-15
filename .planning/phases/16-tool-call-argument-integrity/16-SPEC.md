# Phase 16: Tool-Call Argument Integrity — Specification

**Created:** 2026-12-15
**Ambiguity score:** 0.09 (gate: ≤ 0.20)
**Requirements:** 5 locked (TGATE-01..05)
**Mode:** --auto (PO carte blanche, 2026-12-15)

## Goal

Tool-call arguments to `prompt_session` and `answer_form` — including accented text over 500 chars — survive the model→Hermes→plugin path intact and as valid JSON, without any scratch-file or scratch-script workaround, and a permanent regression test prevents schema-shape regressions.

## Background

Observed 2026-12-13 (Voicerouter Phase 3): 3 `answer_form` + 2 `prompt_session` tool_calls failed with `Invalid tool arguments` whenever args were long (>500 chars) or non-ASCII. Short ASCII succeeded.

Root cause (debug session `.planning/debug/toolcall-json-parse-issue16.md`, AND-gate of two contributing causes):

1. **[in-repo — bridge plugin]** All 14 schemas in `plugin/schemas.py` use the OpenAI *function-result* shape (`type`/`properties`/`required` at top level) instead of the Hermes registry convention `{"type":"object","parameters":{...},"description":...}`. `registry.register()` validates `schema['parameters']` only *when present* (`/usr/local/lib/hermes-agent/tools/registry.py:792-799`), so the wrong shape registers silently; `_definition()` projects it verbatim (`registry.py:979-992`) — the served definition has **no `parameters` key**, and the Anthropic conversion substitutes `_EMPTY_SCHEMA = {"type":"object","properties":{}}` (`agent/anthropic_message_convert.py:161,21,134`). The model receives **no argument schema**.
2. **[model emission]** With an empty argument schema, emitted tool-call argument strings are unconstrained and degrade to malformed JSON on long/non-ASCII payloads; Hermes's strict `json.loads` (`agent/tool_executor.py:181-192`) then refuses the call before any dispatch.

Plugin handlers (`plugin/tools.py:179`, `:1423`) are exonerated. Schema *content* is richly typed — the issue's literal "empty schema" hypothesis is refuted; the defect is purely *shape*. No existing gate catches this (registry validation skips absent `parameters`; `plugin_validate.py`'s RecordingContext records tool names only).

Workarounds today: `scripts/prompt_agent.py --prompt-file` and `answer_form_safe.py`, plus per-campaign `wrap_*.py` scratch importlib scripts — documented in skill `gsd-opencode-pilot` (rules 7/9, Commands section) and banned in practice.

## Requirements

1. **TGATE-01 — prompt_session integrity**: A `tool_call` to `prompt_session` carrying accented text over 500 chars reaches the agent prompt intact, with no scratch file involved.
   - Current: schema served without `parameters` → `_EMPTY_SCHEMA` → malformed emission on long/accented payloads; workarounds required.
   - Target: schemas re-shaped to the Hermes registry convention so the model receives a real argument schema and schema-guided emission keeps long/accented payloads valid; exact string identity at the handler.
   - Acceptance: offline test constructs a ≥500-char accented prompt (e.g. repeated French/emoji mix), serializes it as the model would, parses it through the same JSON path, and asserts handler-received `prompt` equals the original byte-for-byte (code-point equality on UTF-8 str). Live check optional: one real tool_call through Hermes.

2. **TGATE-02 — answer_form integrity**: A `tool_call` to `answer_form` with an accented `reason` consumes the form and `list_pending_forms` returns count 0.
   - Current: same failure class on `answer_form` (3 observed failures 2026-12-13); form left pending.
   - Target: `ANSWER_SCHEMA` re-shaped under `parameters`; accented-reason answer_form call consumes the form in one shot.
   - Acceptance: offline test with accented reason (≥500 chars variant + short variant) → form consumed → `list_pending_forms` count 0.

3. **TGATE-03 — no scratch-script dependency**: Either the real string parameter schemas (TGATE-01/02) or a bridge-side file/stdin helper removes the need for the ad-hoc scratch-script workaround.
   - Current: `prompt_agent.py --prompt-file`, `answer_form_safe.py`, per-campaign `wrap_*.py` scratch importlib scripts.
   - Target: shape fix is the primary remedy; optional defense-in-depth `prompt_file` param on `prompt_session` and `answers_file` param on `answer_form` that read payloads from disk (payload never travels through the tool_call arguments string).
   - Acceptance: offline test exercises the file/stdin params (if implemented) and proves payload identity; skill procedure no longer requires the scratch script.

4. **TGATE-04 — skill procedure updated**: Skill `gsd-opencode-pilot` fallback section updated; the scratch-script workaround removed from the active procedure.
   - Current: skill at `/root/.hermes/profiles/gsd-pm/skills/gsd/gsd-opencode-pilot/SKILL.md` documents `prompt_agent.py --prompt-file` / `answer_form_safe.py` fallbacks and `wrap_*.py` handling (rules 7/9, Commands).
   - Target: fallback section describes the shape-fix + file/stdin params as the canonical path; scratch-script procedure marked removed (kept as historical note only).
   - Acceptance: skill file diff shows scratch-script workaround removed from the active procedure; issue #16 cross-reference updated to resolved-with-evidence.

5. **TGATE-05 — root cause identified and remedied/escalated**: Faulty serialization layer identified with evidence (code location), and remedied in-repo or escalated cross-repo with that evidence.
   - Current: diagnosis complete (`.planning/debug/toolcall-json-parse-issue16.md`) with file:line evidence; in-repo schema shape is the primary fault; external contributing factors documented (registry silent pass-through `registry.py:792-799,979-992`; `_EMPTY_SCHEMA` substitution `anthropic_message_convert.py:161`; strict-parse detector `tool_executor.py:181-192`).
   - Target: in-repo remedy shipped (schema re-shape + regression test); cross-repo issue opened in the hermes-agent repo describing the external contributing factors (silent pass-through of unwrapped schemas, empty-schema substitution) with the same evidence — escalation, not a dependency of the bridge fix.
   - Acceptance: debug artefact committed; cross-repo issue created with evidence paths; bridge regression test green.

## Boundaries

**In scope:**
- Re-shape all 14 schemas in `plugin/schemas.py` to `{"type":"object","description":...,"parameters":{...}}` (content unchanged, shape only).
- Offline schema-shape regression test (every schema has dict `parameters` containing dict `properties`).
- Optional bridge-side file/stdin params (`prompt_file`, `answers_file`) as defense-in-depth.
- Skill `gsd-opencode-pilot` fallback-section update (TGATE-04).
- Cross-repo issue on hermes-agent with evidence (TGATE-05 escalation).

**Out of scope:**
- Hermes core changes (`/usr/local/lib/hermes-agent/**`) — external repo, PO-owned deploy; escalated via issue, not patched here.
- Handler business logic in `plugin/tools.py` — exonerated by diagnosis; behavior must stay identical.
- Schema *content* changes (new tools, new params beyond TGATE-03's file/stdin escape hatch) — AF-7 anti-feature (auto-answering forms) stays excluded.
- Voicerouter-side fixes — consumer repo, separate concern.
- Merge/push/PR — PO-owned (PR #18 precedent).

## Constraints

- Repo-local changes only for the fix; Hermes core is referenced by path but never edited.
- TDD discipline: RED commit per failing test first, then GREEN.
- Suite ratchet: final `/usr/bin/python3 -m pytest -q` count ≥ 418 passed / 16 skipped baseline + new tests.
- Atomic commits, explicit pathspec, never `git commit -a`, never stage `.planning/config.json`.
- `.gsd/tdd-evidence/` may need `git add -f` (documented precedent; record in SUMMARY).

## Acceptance Criteria

- [ ] Every schema in `plugin/schemas.py` serves a dict `parameters` with dict `properties` when projected through `registry._definition()` (regression test, offline).
- [ ] A ≥500-char accented `prompt_session` payload arrives at the handler intact (byte/code-point identity), no scratch file.
- [ ] An accented `answer_form` reason consumes the form; `list_pending_forms` returns count 0.
- [ ] File/stdin params (if implemented) deliver payload identity for long payloads.
- [ ] Skill `gsd-opencode-pilot` fallback section updated; scratch-script workaround removed from active procedure.
- [ ] Cross-repo issue opened with evidence paths (TGATE-05).
- [ ] Suite ratchet held: ≥ 418 passed / 16 skipped + new tests, 0 failed.

## Edge Coverage

**Coverage:** 7/10 resolved · 0 unresolved · 3 backstop

| Category | Requirement | Status | Resolution / Reason |
|----------|-------------|--------|---------------------|
| empty | TGATE-01 | ✅ covered | Empty/null prompt is rejected by existing handler validation (unchanged); shape fix does not alter validation. AC1 tests non-empty only. |
| encoding | TGATE-01 | ✅ covered | Length = Python `len(str)` code points; identity = exact UTF-8 string equality after JSON round-trip. AC1 encodes this. |
| concurrency | TGATE-01 | 🧪 backstop | One prompt per tool_call; parallel calls are independent invocations with no shared state in the shape fix. Backstop: existing parallel-dispatch tests (Phase 15 settle window) must stay green. |
| boundary | TGATE-02 | ✅ covered | Boundary = pending count exactly 0 after successful answer_form; tested directly in AC2 offline test. |
| precision | TGATE-02 | ⛔ dismissed | No numeric computation, rounding or tie-breaking in this requirement — N/A. Reason: form answer is a string/object payload; precision loss impossible by construction. |
| empty | TGATE-03 | ✅ covered | File/stdin params must reject missing/empty file paths with the same handler-validation style as today (error, not silent success). Covered by TGATE-03 acceptance test. |
| encoding | TGATE-03 | ✅ covered | Same code-point/UTF-8 identity contract as TGATE-01, applied to file-read payloads. |
| concurrency | TGATE-03 | 🧪 backstop | File reads are synchronous within the handler; no new concurrency surface. Backstop: full offline suite green. |
| unclassified | TGATE-04 | ✅ covered | Manual-review item scoped by AC5 (skill diff review); resolution recorded in SUMMARY. |
| unclassified | TGATE-05 | ✅ covered | Resolution = debug artefact committed + cross-repo issue link recorded in SUMMARY. |

## Prohibitions (must-NOT)

**Coverage:** 6/6 resolved · 0 unresolved

| Prohibition (must-NOT statement) | Requirement | Status | Verification / Reason |
|----------------------------------|-------------|--------|------------------------|
| MUST NOT edit files under `/usr/local/lib/hermes-agent/**` | TGATE-05 | resolved | judgment — external repo; escalation via issue only |
| MUST NOT change schema content (property names, types, required lists) — shape only | TGATE-01..03 | resolved | test — existing handler tests + new shape test prove content identity |
| MUST NOT break the offline suite (418 passed / 16 skipped ratchet) | all | resolved | test — `/usr/bin/python3 -m pytest -q` ratchet gate |
| MUST NOT add auto-answering or new tool behavior beyond file/stdin escape hatch | TGATE-03 | resolved | judgment — AF-7 anti-feature excluded in REQUIREMENTS.md |
| MUST NOT stage `.planning/config.json` or use `git commit -a` | all | resolved | judgment — commit hygiene rule; verified per-commit |
| MUST NOT merge/push/create PRs | all | resolved | judgment — PO-owned (PR #18 precedent) |

## Ambiguity Report

| Dimension          | Score | Min  | Status | Notes                              |
|--------------------|-------|------|--------|------------------------------------|
| Goal Clarity       | 0.90  | 0.75 | ✓      | Measurable: intact delivery of long/accented payloads |
| Boundary Clarity   | 0.85  | 0.70 | ✓      | In/out-of-scope explicit; Hermes core excluded |
| Constraint Clarity | 0.75  | 0.65 | ✓      | TDD, ratchet, commit hygiene, repo-local |
| Acceptance Criteria| 0.95  | 0.70 | ✓      | 5 falsifiable criteria from DoR comment 4587 |
| **Ambiguity**      | 0.09  | ≤0.20| ✓      |                                  |

Status: ✓ = met minimum, ⚠ = below minimum (planner treats as assumption)

## Interview Log

| Round | Perspective     | Question summary              | Decision locked                         |
|-------|-----------------|-------------------------------|------------------------------------------|
| 1     | Researcher      | Where does the failure surface vs originate? | Detector = `tool_executor.py` strict parse; fault = schema shape (AND-gate) — from debug session, auto-selected |
| 2     | Simplifier      | Minimal root-cause fix?       | Re-shape schemas only (content already adequate); file/stdin params optional defense-in-depth — auto-selected from debugger's recommended direction |
| 3     | Boundary Keeper | Hermes core in scope?         | No — external repo, escalate cross-repo with evidence; bridge remedy independent — auto-selected (issue AC5 wording) |
| 3     | Boundary Keeper | Workaround removal in scope?  | Yes — TGATE-04 skill update is an acceptance criterion, not optional — from DoR |

---

*Phase: 16-tool-call-argument-integrity*
*Spec created: 2026-12-15*
*Next step: /gsd-discuss-phase 16 — implementation decisions (how to build what's specified above)*