---
status: diagnosed
trigger: "Gitea issue Grevire/hermes-opencode-bridge#16 (comment 4587): tool_call to bridge tools prompt_session / answer_form fails with 'invalid JSON' on long (>500 chars) or non-ASCII string arguments; short ASCII values succeed. Diagnose-only, no code changes."
created: 2026-12-15T00:00:00Z
updated: 2026-12-15T00:00:00Z
---

## Current Focus

hypothesis: (CONFIRMED, AND-gate with 2 contributing causes) (1) The bridge plugin declares its tool schemas in the wrong SHAPE for the Hermes tool registry — OpenAI function-result form `{type, properties, required, description}` at top level instead of the registry convention `{type: "object", parameters: {type, properties, required}, description}` — so `registry._definition()` serves the model a function definition with NO `parameters` key and the Anthropic conversion substitutes `_EMPTY_SCHEMA`; the model therefore emits the tool-call arguments string with zero schema constraint, which degrades to malformed JSON on long/non-ASCII payloads. (2) Hermes `_parse_tool_arguments` does strict `json.loads` "without repairing or coercing" and refuses the call with "Tool arguments must be a valid JSON object; tool was not executed." — the plugin handler is never reached.
test: static code-path trace + two read-only probes (json.loads capacity; registry projection replication on the plugin's real ANSWER_SCHEMA).
expecting: probe shows projected function keys lack `parameters`; conversion code path yields `_EMPTY_SCHEMA`.
next_action: return ROOT CAUSE FOUND diagnosis with fix direction (schemas are adequate in content, wrong in shape → wrap in `parameters`; optional file/stdin escape hatch for very long payloads).

## Symptoms

expected: tool_call to bridge tools prompt_session / answer_form delivers long (>500 chars) or non-ASCII (accented) string arguments to the plugin handlers intact.
actual: Hermes reports "invalid JSON" BEFORE the tool executes; short ASCII values succeed. Observed 2026-12-13 on Voicerouter Phase 3 campaign (3 answer_form failures, 2 prompt_session failures).
errors: "Tool arguments must be a valid JSON object; tool was not executed." (agent/tool_executor.py:190 — wording matches the reported "invalid JSON").
reproduction: any tool_call to prompt_session/answer_form whose arguments string is long or contains accented/non-ASCII characters; fails deterministically at the parse boundary, before the handler.
started: surfaced 2026-12-13 (Voicerouter Phase 3 campaign); schemas have had the wrong shape since the plugin's first tool registration.

## Eliminated

- hypothesis: "Bridge tools declare an EMPTY schema, so the dispatcher mis-serializes nested/non-ASCII strings" (issue hypothesis, literal form)
  evidence: plugin/schemas.py:44-56 (ANSWER_SCHEMA) and :91-101 (PROMPT_SESSION_SCHEMA) declare full typed properties with descriptions; registration passes them verbatim (plugin/__init__.py:31, :55).
  timestamp: 2026-12-15
- hypothesis: "Hermes core mangles/truncates plugin schema descriptions or property metadata on the way to the model"
  evidence: registry.get_definitions/_definition (tools/registry.py:954-992) does a plain spread `{**entry.schema, "name"}` with dynamic-override merge only; schema_sanitizer (tools/schema_sanitizer.py) only fixes specific shapes (bare `{type:object}`, nullable unions, bad property KEYS) and never truncates description text or non-ASCII content.
  timestamp: 2026-12-15
- hypothesis: "tool_executor or callers perform string surgery on raw_arguments before json.loads (compression marker pruning, scope probe)"
  evidence: only pre-parse transformation is `_unwrap_tool_search_call`, which returns immediately for any name ≠ tool_search (agent/tool_executor.py:~407-411); the `_PRUNED_TOOL_ARGUMENTS_ERROR` path (tool_executor.py:644, 716-727) runs AFTER a successful parse, scanning parsed args for compression markers — it never touches raw_arguments.
  timestamp: 2026-12-15
- hypothesis: "Bridge handlers (answer_form/prompt_session) drop or mis-parse long/non-ASCII args via params/**kwargs"
  evidence: the parse error fires before dispatch (tool_executor.py:458 `args, parse_error = _parse_tool_arguments(...)` → blocked result, no handler invocation); handlers (plugin/tools.py:179, :1423) read plain keys and are never reached.
  timestamp: 2026-12-15
- hypothesis: "Hermes's dispatcher json.loads cannot handle >500 chars or accents"
  evidence: probe 1 — `json.loads` on a 962-char accented JSON object (é/à/ü, quotes, backticks) parses fine; `_parse_tool_arguments` is a plain `json.loads` (tool_executor.py:181-192). The emitted bytes must themselves be malformed.
  timestamp: 2026-12-15

## Evidence

- timestamp: 2026-12-15
  checked: plugin/schemas.py (full read, 187 lines)
  found: ANSWER_SCHEMA (:44-56) and PROMPT_SESSION_SCHEMA (:91-101) are rich, typed, non-empty — but shaped as OpenAI function-result schemas (`type/properties/required/description` at TOP level, no `parameters` wrapper).
  implication: issue hypothesis "empty schema" refuted literally; schema content is adequate, shape is the suspect.
- timestamp: 2026-12-15
  checked: plugin/__init__.py registration + hermes_cli/plugins_context.py:302-345 (real ctx.register_tool impl)
  found: plugin ctx.register_tool passes `schema` VERBATIM to `registry.register` — no re-wrapping, no normalization for plugin tools (contrast: memory-provider schemas DO get `normalize_tool_schema`, plugin_validate.py:285).
  implication: whatever shape the plugin declares is what the registry stores.
- timestamp: 2026-12-15
  checked: tools/registry.py register() validation (:792-799)
  found: `params = schema.get("parameters"); if params is not None and not isinstance(params, dict): raise` — validation only fires IF a `parameters` key exists; a schema without it passes silently.
  implication: wrong-shaped registration is never rejected — no gate exists for this class.
- timestamp: 2026-12-15
  checked: core tool schemas for the expected shape
  found: builtin tools wrap in `parameters` (tools/annotate_preview_tool.py:60, tools/browser_cdp_tool.py:475, tools/browser_dialog_tool.py:32, …); consumers assume it (tools/arg_validation.py:30 `entry.schema.get("parameters")`, tools/arg_coercion.py:28).
  implication: Hermes registry convention = `{type:"object", parameters:{...}, description}`; plugin schemas deviate.
- timestamp: 2026-12-15
  checked: registry._definition() projection (tools/registry.py:979-992) — replicated on the plugin's real ANSWER_SCHEMA
  found: served definition is `{"type":"function","function":{type, properties, required, description, name}}` — function keys `[description, name, properties, required, type]`, NO `parameters` key.
  implication: the model-visible tool definition carries no argument schema on OpenAI-format paths.
- timestamp: 2026-12-15
  checked: Anthropic conversion (agent/anthropic_message_convert.py:124-139, :161)
  found: `"input_schema": _normalize_tool_input_schema(fn.get("parameters") or {})` — missing `parameters` → `{}` (falsy) → `_normalize_tool_input_schema` returns `dict(_EMPTY_SCHEMA)` where `_EMPTY_SCHEMA = {"type":"object","properties":{}}` (:21).
  implication: on the Anthropic path the model receives a literally EMPTY input_schema for answer_form/prompt_session; the property names/types/descriptions inside the schema body are never delivered.
- timestamp: 2026-12-15
  checked: parse + block boundary (agent/tool_executor.py:181-192, :458, :644, :716-727)
  found: strict `json.loads(raw_arguments)` with no repair/coercion; on JSONDecodeError returns the exact reported error; tool is blocked before scope/pre-hooks/dispatch. `_PRUNED_TOOL_ARGUMENTS_ERROR` path is post-parse only.
  implication: failure layer = model-emission/dispatch boundary, upstream of the plugin; detector is Hermes, fault is (a) the unconstrained emission caused by (b) the bridge's wrong-shaped schema.
- timestamp: 2026-12-15
  checked: probe 1 — json.loads capacity
  found: 962-char accented JSON object parses fine (PROBE1 OK).
  implication: the arguments STRING the model emitted must be malformed (unescaped quotes/newlines) — classic unconstrained-emission degradation on long/non-ASCII payloads, which also explains why short ASCII succeeds.
- timestamp: 2026-12-15
  checked: /root/.hermes logs + state DBs + session dir for the parse error or the raw emitted arguments
  found: no persisted occurrence of "must be a valid JSON object"; the parse error is returned to the model transiently (blocked tool result), not logged; "answer_form" only appears in unrelated cache/ledger files.
  implication: no direct capture of the malformed emission is available locally; root cause rests on the verified code-path chain (projection → empty schema → unconstrained emission → strict parse), which is sufficient.
- timestamp: 2026-12-15
  checked: hermes_cli/plugin_validate.py RecordingContext (:259-262) and NoopPluginContext (plugins/plugin_loader.py:350-356)
  found: validation probe records tool NAMES only; no schema-shape check anywhere in the plugin pipeline.
  implication: "why not caught" — no existing gate (test/lint/validate/registration) checks that a plugin tool schema carries a `parameters` object.

## Resolution

root_cause: AND-gate, two contributing causes: (1) [code — bridge plugin] all 14 plugin tool schemas in plugin/schemas.py use the OpenAI function-RESULT shape (properties/required at top level) instead of the Hermes registry convention `{"type":"object","parameters":{...},"description":...}`; because registry.register() only validates `parameters` when present (tools/registry.py:792-799) and _definition() projects the schema verbatim (tools/registry.py:979-992), the served definition has no `parameters`, and agent/anthropic_message_convert.py:161 substitutes `_EMPTY_SCHEMA` ({"type":"object","properties":{}}) — the model gets NO argument schema for prompt_session/answer_form. (2) [environment — model/provider emission] with an empty argument schema, the model's arguments string is unconstrained and degrades to malformed JSON on long (>500 chars) or non-ASCII payloads; Hermes's strict no-repair json.loads (agent/tool_executor.py:181-192) then refuses the call with "Tool arguments must be a valid JSON object; tool was not executed." Short ASCII succeeds because simple unconstrained emissions stay valid JSON.
fix: (not applied — diagnose-only) re-shape every schema in plugin/schemas.py to the registry convention by moving type/properties/required under a `parameters` object (content unchanged — it is already adequate); add an offline regression test asserting every registered plugin schema has a dict `parameters` with dict `properties`; optionally add file/stdin-style params (e.g. prompt_file / answers_file) to prompt_session and answer_form as an escape hatch so very long payloads never travel through the tool_call arguments string.
verification: code-path chain verified by direct file reads and a projection-replication probe; json.loads capacity probe rules out parser limitation; no runtime capture of the malformed emission exists locally (error is transient, not logged).
files_changed: []
