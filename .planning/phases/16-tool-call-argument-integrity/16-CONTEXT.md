# Phase 16: Tool-Call Argument Integrity - Context

**Gathered:** 2026-12-15
**Status:** Ready for planning

<domain>
## Phase Boundary

Tool-call argument integrity for the Hermes↔OpenCode bridge: the model must receive a REAL argument schema for every registered tool so its emitted `arguments` JSON stays valid for long (>500 chars) and non-ASCII (accented) payloads. Root cause (AND-gate, diagnosed in `.planning/debug/toolcall-json-parse-issue16.md`): all 14 plugin schemas in `plugin/schemas.py` use the OpenAI function-result shape (top-level `type/properties/required`) instead of the Hermes registry convention `{"type":"object","description":…,"parameters":{…}}`. The registry only validates `schema['parameters']` when present (`registry.py:792-799`) and projects the schema verbatim (`registry.py:979-992`), so the served definition has no `parameters` key; the Anthropic path then substitutes `_EMPTY_SCHEMA = {"type":"object","properties":{}}` (`anthropic_message_convert.py:21,134`), and the unconstrained model emission degrades on long/non-ASCII payloads — which Hermes's strict `json.loads` refuses without repair (`tool_executor.py:181-192`, detector not fault). Handlers in `plugin/tools.py` are exonerated (never reached). The in-repo remedy: re-shape all 14 schemas (content unchanged, shape only), guard the class with an offline schema-shape regression test, optional `prompt_file`/`answers_file` escape-hatch params for very long payloads, update the `gsd-opencode-pilot` skill fallback section, and open the cross-repo hermes-agent issue documenting the external contributing factors. Depends on nothing new in-repo; consumer of Phase 15 tool surface. Mode: mvp. Requirements: TGATE-01..05 (Gitea issue #16). Out of scope: Hermes core edits (escalation via issue), handler business logic, schema content changes, Voicerouter, merge/push/PR (PO-owned).

</domain>

<spec_lock>
## Requirements (locked via SPEC.md)

**5 requirements are locked.** See `16-SPEC.md` for full requirements, boundaries, and acceptance criteria (ambiguity 0.09, gate ≤ 0.20 passed on locked sources).

Downstream agents MUST read `16-SPEC.md` before planning or implementing. Requirements are not duplicated here.

**In scope (from SPEC.md):**
- Re-shape all 14 schemas in `plugin/schemas.py` to `{"type":"object","description":…,"parameters":{…}}` (content unchanged, shape only)
- Offline schema-shape regression test (every schema has dict `parameters` containing dict `properties`)
- Optional bridge-side file/stdin params (`prompt_file`, `answers_file`) as defense-in-depth
- Skill `gsd-opencode-pilot` fallback-section update (TGATE-04)
- Cross-repo issue on hermes-agent with evidence (TGATE-05 escalation)

**Out of scope (from SPEC.md):**
- Hermes core changes (`/usr/local/lib/hermes-agent/**`) — external repo, PO-owned deploy; escalated via issue, not patched here
- Handler business logic in `plugin/tools.py` — exonerated by diagnosis; behavior must stay identical
- Schema *content* changes (new tools, new params beyond TGATE-03's file/stdin escape hatch) — AF-7 anti-feature (auto-answering forms) stays excluded
- Voicerouter-side fixes — consumer repo, separate concern
- Merge/push/PR — PO-owned (PR #18 precedent)

</spec_lock>

<decisions>
## Implementation Decisions

### Schema re-shape (TGATE-01/02)
- **D-01:** Every schema in `plugin/schemas.py` is re-shaped IN PLACE (same module, same name) to the Hermes registry convention: `{"type": "object", "description": <existing>, "parameters": {"type": "object", "properties": <existing properties>, "required": <existing required>}}`. Content (property names, types, required lists, descriptions) is byte-identical to today — only the wrapper shape changes. Rationale: the diagnosis proved content is already adequate and richly typed; the defect is purely the missing `parameters` wrapper. The registry then validates `parameters` (a real dict), `_definition()` emits the wrapper verbatim, and `convert_tools_to_anthropic` yields a populated `input_schema` instead of `_EMPTY_SCHEMA`. — **Reversibility:** reversible — shape-only change, no published consumer contract beyond the schema itself; reverting restores the old (broken) shape, which is strictly worse.
- **D-02:** `HEALTH_CHECK_SCHEMA` and `SESSION_SCHEMA` have EMPTY `properties`/`required` today. They still get the same wrapper (`parameters: {type: object, properties: {}, required: []}`) — the regression test asserts the shape uniformly across ALL 14 schemas, no per-tool exception. Empty-but-wrapped is valid; the point is that the served definition always carries a `parameters` key.
- **D-03:** The wrapper is applied by hand-editing each literal dict — no runtime normalizer function, no `normalize_tool_schema` import from Hermes (that function exists only for memory-provider tools and is not reachable from the plugin path; importing Hermes internals into the plugin would couple the plugin to an external repo that is explicitly out of scope). 14 hand edits + one offline test is the lowest-risk path. — **Reversibility:** reversible.

### Regression guard (TGATE-01/02)
- **D-04:** The shape regression test is a NEW offline test file (`tests/test_schema_shape.py`) that imports `plugin.schemas`, iterates over the 14 exported `*_SCHEMA` constants, and asserts for each: `isinstance(schema, dict)` AND `schema.get("type") == "object"` AND `isinstance(schema.get("parameters"), dict)` AND `isinstance(schema.get("parameters", {}).get("properties"), dict)`. It also asserts the property keys of `ANSWER_SCHEMA` and `PROMPT_SESSION_SCHEMA` are unchanged from today (content identity lock — a shape re-shape must not silently drop a property). No new dependency; stdlib only; runs offline (no Hermes runtime needed).
- **D-05:** The regression test is a GUARD against recurrence, not a fix for a specific tool: it must fail RED before the re-shape lands (proving the guard catches the defect class) and pass GREEN after. TDD order: write test → RED commit → re-shape schemas → GREEN commit. Evidence under `.gsd/tdd-evidence/16-NN/` (git add -f precedent).
- **D-06:** The regression test enumerates the schema constants by EXPLICIT NAME LIST (the 14 names), not by dir()/introspection magic — an explicit list means adding a 15th tool without the wrapper also fails the test, and the list is auditable in review.

### File/stdin escape hatch (TGATE-03) — optional defense-in-depth
- **D-07:** TGATE-03 is OPTIONAL ("optional bridge-side file/stdin params"). Decision: IMPLEMENT it, because the DoR acceptance criteria explicitly mention it as the mechanism that "removes the scratch-script need" (AC3), and it is the durable replacement for `prompt_agent.py --prompt-file` / `answer_form_safe.py`. Scope: add optional `prompt_file` param to `prompt_session` and optional `answers_file` param to `answer_form`; when present, the handler reads the payload from disk (UTF-8) instead of from the tool_call argument string. When absent, behavior is byte-identical to today. When the path is missing/empty/unreadable, the handler returns the same error style it uses today (error, not silent success).
- **D-08:** The escape hatch adds a SCHEMA property (`prompt_file` / `answers_file`, optional string) — this is the ONE sanctioned content addition (SPEC constraint: "no new params beyond TGATE-03's file/stdin escape hatch"). It does NOT change any existing property, type, or required list. The existing `prompt`/`answers` params stay required-or-optional exactly as today; the file param is an alternative source, mutually exclusive in practice but not enforced (handler prefers explicit param when both present — planner discretion on precedence).
- **D-09:** File reads are synchronous inside the handler; no new concurrency surface. The handler must validate the path with the same discipline as `_validate_generic_id`-style guards (no path traversal into arbitrary filesystem; the file param is a payload source, not a privilege).

### Skill update (TGATE-04)
- **D-10:** The skill file `/root/.hermes/profiles/gsd-pm/skills/gsd/gsd-opencode-pilot/SKILL.md` (OUTSIDE the repo — deliverable but not a repo commit, phase-13 D-09 precedent) gets its fallback section rewritten: the shape-fix + `prompt_file`/`answers_file` params become the canonical path; the scratch-script procedure (`prompt_agent.py --prompt-file`, `answer_form_safe.py`, per-campaign `wrap_*.py`) is marked REMOVED from the active procedure, kept as a historical note only. The issue #16 cross-reference is updated to resolved-with-evidence. Exact lines to touch (verified at HEAD): rule 7 (line 72), rule 9 (line 74), Commands section (lines 92, 112-119). The skill is NOT a repo file — its edit is a separate deliverable, not committed to the bridge repo.
- **D-11:** `prompt_agent.py` / `answer_form_safe.py` scripts themselves are NOT deleted in this phase (they live in the skill's `scripts/` dir, outside the repo); TGATE-04 only removes them from the ACTIVE procedure text. Deletion of the scripts is a follow-up, not a gate.

### Cross-repo escalation (TGATE-05)
- **D-12:** The cross-repo issue on the hermes-agent repo documents the EXTERNAL contributing factors with the file:line evidence from the debug session: (1) `registry.py:792-799` silently passes through schemas lacking a `parameters` key (no rejection); (2) `registry.py:979-992` `_definition()` projects the schema verbatim with no normalization; (3) `anthropic_message_convert.py:21,134` substitutes `_EMPTY_SCHEMA` when `parameters` is absent; (4) `tool_executor.py:181-192` strict parse is the detector, not the fault. The issue is an ESCALATION (documentation + suggestion that the registry reject or normalize unwrapped schemas), NOT a dependency of the bridge fix — the bridge remedy ships independently. Issue creation is via `tools.gitea.issue_write` (MCP through execute); repo slug owner `Grevire`, repo `hermes-agent`.
- **D-13:** The cross-repo issue body must pass the issue-#16 lesson: plain text, no backticks, no comparison signs, progressive shortening on parse failure (skill rule 9). Read every issue back through MCP after creation.

### Suite & TDD discipline (all)
- **D-14:** Suite floor: final `/usr/bin/python3 -m pytest -q` count ≥ 418 passed / 16 skipped baseline PLUS new tests (shape regression + file/stdin tests). No existing passing test deleted, xfailed, or skipped to reach the floor. TDD per the 10-09/10-11 precedent: RED→GREEN commits per task, evidence under `.gsd/tdd-evidence/16-NN/` with `git add -f`.
- **D-15:** Commit hygiene: atomic commits, explicit pathspec, never `git commit -a`, never stage `.planning/config.json`. Work stays on branch `gsd/issues-8-15-16-17`; no checkout/switch/merge/push (PO-owned, PR #18 precedent).

### the agent's Discretion
- Exact test file naming/placement beyond `tests/test_schema_shape.py` (D-04) — planner may split shape vs file/stdin tests across files.
- Precedence between explicit param and file param in the escape hatch (D-08) — planner chooses.
- Path-validation mechanics for the file param within D-09 bounds.
- Whether the shape test asserts exact property-key sets per schema or just structural shape (D-06/D-04) — planner chooses, content identity is the constraint.

### Rejected options & trade-offs
| Option | Why rejected |
|---|---|
| Runtime `normalize_tool_schema` import from Hermes | Couples plugin to external repo (out of scope); function not reachable from plugin path anyway (only memory-provider tools) |
| Delete `prompt_agent.py`/`answer_form_safe.py` scripts in this phase | They live outside the repo (skill scripts dir); TGATE-04 is procedure-text removal only; script deletion is a follow-up |
| Fix only `ANSWER_SCHEMA` + `PROMPT_SESSION_SCHEMA` (the two failing tools) | The defect class is ALL 14 schemas; fixing two leaves 12 silently broken — the regression test guards the class, so all must be re-shaped |
| Patch Hermes core (`registry.py` reject/normalize) | External repo, PO-owned deploy, explicitly out of scope — escalated via cross-repo issue instead |
| Add new tools or change schema content beyond TGATE-03 | AF-7 locked; SPEC constraint: shape-only + sanctioned file/stdin params only |
| Auto-answer forms as a "fallback" | AF-7 locked (anti-feature); escalation path stays user-decided |

### Carried locks (cite — do NOT re-decide)
- Tool count 14 registered (phase-16 baseline, `plugin/__init__.py`); exit codes {0,2,3} (WAKE-02); no resident daemon (AF-1); no auto-answering forms/parent (AF-7); wake = process exit via gateway notify-on-complete; real tests against the actual local installation + runtime `service.json` auth (PROJECT constraints, FOUND-02); skill files outside the repo are deliverables not repo commits (13-CONTEXT D-09).

### Decision Log (auto-resolution — transparent deviation)
No interactive gray-area round was run (PO carte blanche, `--auto` mode). Per `check_spec`, the 5 SPEC-locked requirements (ambiguity 0.09, gate ≤ 0.20, passed on locked sources: 16-SPEC.md + debug session + issue #16 DoR) flow directly into this CONTEXT without re-asking. The remaining HOW items were resolved against the locked sources + a codebase scout (verified at HEAD: 14 schema constants, 14 register_tool calls, no `parameters` key anywhere in schemas.py, registry/anthropic/executor anchors confirmed, skill fallback lines 72/74/92/112-119 located) and logged here for auditability. Todo cross-reference: 7 keyword matches (score 0.6); only "generic tool dispatcher / no throwaway wrapper scripts" is in Phase 16 scope (TGATE-03 scratch-script removal — folded); the other 6 are different capabilities (deferred). A `DISCUSSION-LOG.md` was NOT written separately: the decision log is folded into this file (phase-13 precedent), keeping the commit pathspec to CONTEXT.md only.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Phase scope & requirements
- `.planning/phases/16-tool-call-argument-integrity/16-SPEC.md` — Locked requirements (MUST read before planning): TGATE-01..05, AC1..AC7, boundaries, constraints, edge/prohibition resolutions, ambiguity 0.09
- `.planning/ROADMAP.md` § Phase 16 — goal "Tool-Call Argument Integrity", mode mvp, SC1..SC5, depends on Phase 15 tool surface, out-of-scope
- `.planning/REQUIREMENTS.md` — TGATE-01..05 section + traceability rows (Phase 16, Pending)
- `.planning/PROJECT.md` — wake-delivery contract, anti-features AF-1..AF-7, transport/auth/testing constraints

### Root-cause evidence (verbatim sources — cited, do NOT re-verify)
- `.planning/debug/toolcall-json-parse-issue16.md` — full debug session: AND-gate root cause, file:line evidence, probe results, recommended fix direction (committed ac8491a)
- Gitea #16 — `https://gitea.grevire.dev/Grevire/hermes-opencode-bridge/issues/16` — DoR comment 4587 (symptom, 5 acceptance criteria), comment 4633 (PM kickoff note)

### External contributing factors (read-only evidence — NEVER edit)
- `/usr/local/lib/hermes-agent/tools/registry.py:792-799` — `parameters` validated only when present (silent pass-through of unwrapped schemas)
- `/usr/local/lib/hermes-agent/tools/registry.py:979-992` — `_definition()` projects schema verbatim, no normalization
- `/usr/local/lib/hermes-agent/agent/anthropic_message_convert.py:21,134` — `_EMPTY_SCHEMA` substitution when `parameters` absent
- `/usr/local/lib/hermes-agent/agent/tool_executor.py:181-192` — strict `json.loads` "without repairing or coercing" (detector, not fault)

### Prior phase context (locked decisions — carried, not re-opened)
- `.planning/phases/13-wake-classification-correctness/13-CONTEXT.md` — D-09 (skill files outside repo = deliverables not commits), D-14/D-07 (TDD RED→GREEN precedent, suite floor ratchet, tdd-evidence git add -f)
- `.planning/phases/10-watch-lifecycle-ops/10-CONTEXT.md` — 10-09/10-11 TDD evidence precedent

### Current implementation (anchors — verified at HEAD 2026-12-15; cite, do NOT re-verify)
- `plugin/schemas.py` — 14 `*_SCHEMA` constants at lines 1,22,37,44,58,76,91,103,113,130,139,146,162,175; NONE has a `parameters` key (grep-confirmed)
- `plugin/__init__.py` — 14 `ctx.register_tool(...)` calls at lines 9..88, schemas passed verbatim
- `plugin/tools.py` — `answer_form` handler :179, `prompt_session` handler :1423 (exonerated — never reached on malformed args)
- `tests/` — existing suite floor 418 passed / 16 skipped; named-test candidates `tests/test_answer_form.py`, `tests/test_prompt_session.py`, `tests/test_registry.py`
- `/root/.hermes/profiles/gsd-pm/skills/gsd/gsd-opencode-pilot/SKILL.md` — fallback section: rule 7 (line 72), rule 9 (line 74), Commands (lines 92, 112-119); OUTSIDE the repo (deliverable, not repo commit)

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `plugin/schemas.py` — the 14 schema literals to re-shape (content is already correct; only the `parameters` wrapper is missing)
- `plugin/__init__.py` `register_tool` wiring — schemas are passed verbatim, so a shape fix in `schemas.py` propagates to the served definition with NO change to registration code
- `tests/test_answer_form.py` / `tests/test_prompt_session.py` — existing handler tests that prove content identity (the shape re-shape must not break them)
- `.gsd/tdd-evidence/` RED→GREEN pattern (10-09/10-11 precedent) with `git add -f` documented deviation
- `plugin/tools.py` handler validation style (error-not-silent-success) — the model for the file/stdin param error path (D-07/D-09)

### Established Patterns
- Additive contract evolution: new optional params extend the surface without breaking consumers (file/stdin params ride as optional additions, D-08)
- Plugin-authored, no external-repo coupling: the shape fix is hand-edited literals, not a Hermes normalizer import (D-03)
- Offline suite green by default; named regression tests guard defect classes (D-04/D-05)
- Skill files outside the repo are deliverables, not repo commits (13-CONTEXT D-09)

### Integration Points
- `plugin/schemas.py` — re-shape 14 literals (TGATE-01/02)
- `plugin/__init__.py` — NO change needed (schemas already wired verbatim); verify the 14 register_tool calls still pass the re-shaped schemas
- `plugin/tools.py` `prompt_session`/`answer_form` handlers — add optional `prompt_file`/`answers_file` read path (TGATE-03), behavior identical when absent
- `tests/test_schema_shape.py` — NEW offline regression guard (D-04/D-06)
- `/root/.hermes/profiles/gsd-pm/skills/gsd/gsd-opencode-pilot/SKILL.md` — fallback-section rewrite (TGATE-04, outside repo)
- hermes-agent repo — cross-repo escalation issue (TGATE-05, via MCP `issue_write`)

</code_context>

<specifics>
## Specific Ideas

The fix is shape-only: the schemas are already richly typed (the issue's literal "empty schema" hypothesis is refuted — `ANSWER_SCHEMA` declares 6 typed properties, `PROMPT_SESSION_SCHEMA` declares typed `session_id`/`prompt`). The defect is the missing `parameters` wrapper that the Hermes registry convention expects. Re-shaping restores schema-guided JSON emission, which is what fails today for >500-char and accented strings (short ASCII only succeeds by luck of simple emission). The file/stdin escape hatch is the durable replacement for the scratch-script workarounds (`prompt_agent.py --prompt-file`, `answer_form_safe.py`) — once it ships, the skill's fallback procedure no longer needs them.

The cross-repo issue (TGATE-05) is an ESCALATION documenting that the registry silently accepts unwrapped schemas and the Anthropic path substitutes an empty one — it is NOT a dependency of the bridge fix. The bridge remedy ships independently and is what closes issue #16.

</specifics>

<deferred>
## Deferred Ideas

- **Desktop "Watchers" pane** — deferred PO Q2 (phase 10); no schema change needed.
- **Multi-session watch** — v2; prerequisite registry shipped in phase 10.
- **Gateway-side relay / wake queue** — withdrawn by PO.
- **Delete `prompt_agent.py`/`answer_form_safe.py` scripts** — follow-up, not a gate (D-11): they live outside the repo; TGATE-04 removes them from the active procedure text only.
- **Registry-side rejection/normalization of unwrapped schemas** — escalated via cross-repo issue (TGATE-05), not patched here.
- **Voicerouter-side fixes** — consumer repo, separate concern.

### Reviewed Todos (not folded)
All 7 `todo.match-phase 16` matches (score 0.6, keyword-based) were reviewed; only one is Phase 16 scope:
- "Prevent throwaway wrapper scripts; add generic tool dispatcher" — IN SCOPE: TGATE-03 file/stdin params are the durable replacement for the scratch-script workarounds (folded as D-07).
The other 6 are different capabilities (deferred, not folded):
- "Subscribe to OpenCode events with session watcher and wake-up on fire" — folded into Phase 9 (WAKE-01/02/06), delivered.
- "Resume HERDR OpenCode session by session ID" — belongs to Phase 11 (RESUME-01/02).
- "watch_session: wake immediately when armed after session is already done/blocked" — folded into Phase 9 (WAKE-03), delivered.
- "Desktop watcher status view in plugin" — deferred PO Q2 (10-CONTEXT).
- "Bridge has no way to answer a permission prompt (only forms)" — folded into Phase 10 (GATE-01), delivered.
- "watch_session spawns an untracked waiter, so no wake ever fires" — folded into Phase 10 (WAKE-07/08), delivered.

</deferred>

---

*Phase: 16-Tool-Call Argument Integrity*
*Context gathered: 2026-12-15*