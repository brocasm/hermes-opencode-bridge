# Phase 4: Ask-User Answering — Research

**Researched:** 2026-12-05
**Domain:** OpenCode HTTP API — session form reply + OpenViking-guided reasoning
**Confidence:** HIGH (reply endpoint + body shape verified via Context7 /anomalyco/opencode; form model verified Phase 3)

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions / Auto-answered context (autonomous run)
- Infra/API phase — no UI.
- Deliverable: `answer_form(session_id, form_id, answers)` tool registered via register(ctx); reasoning via OpenViking-guided search (sourced recommendation); low-confidence escalation path (do NOT auto-answer; return recommendation + escalation flag).
- Runtime config from ~/.config/opencode/service.json — never hardcode creds.
- Plugin source at ~/.hermes/plugins/hermes-opencode-bridge/; tests in tests/test_answer_form.py.
- MVP tracer-first; TDD; live smoke opt-in.

### the agent's Discretion
- (not specified — implement standard pattern)

### Deferred Ideas (OUT OF SCOPE)
- (none)
</user_constraints>

## Summary
Phase 4 adds an `answer_form(session_id, form_id, answers)` tool that POSTs to `/session/{session_id}/form/{form_id}/reply`. The body is `{answer: Record<string, Form.Value>}` where `Form.Value = string | number | boolean | string[]`. OpenViking-guided reasoning runs BEFORE the reply: the handler (or its caller) queries OpenViking for sourced context (memories + active projects) to produce a recommendation and decide whether to auto-answer or escalate. On low confidence, the handler returns the recommendation + escalation flag WITHOUT calling the OpenCode reply endpoint.

**Primary recommendation:** Handler does OpenViking lookup first, builds a confidence-gated flow: high confidence → POST reply; low confidence → return `{status: "escalate", recommendation, ...}` without replying. Keep the HTTP reply and reasoning separable for testability.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Tool registration | Hermes plugin host | — | register(ctx) wiring |
| OpenViking reasoning | Plugin (caller/OpenViking MCP) | OpenViking memory | Sourced recommendation; plugin orchestrates |
| POST reply transport | Plugin (httpx) | opencode serve | HTTP direct per PROJECT.md |
| Escalation flag | Plugin (JSON contract) | Hermes orchestrator | Never auto-answer low-confidence |

## Standard Stack

| Library | Version | Purpose |
|---------|---------|---------|
| httpx | 0.28.1 | POST reply (already installed) |
| pydantic | 2.13.4 | Validate answers (already installed) |

No new packages.

## Package Legitimacy Audit
No new external packages. httpx + pydantic approved in Phase 1.

## Architecture Patterns

### Endpoint ([VERIFIED: Context7 /anomalyco/opencode, 2026-12-05])
- Route: `POST /api/session/{sessionID}/form/{formID}/reply`
- Method: POST, path params `sessionID`, `formID`
- Request body: `{ "answer": Record<string, Form.Value> }` — `Form.Value = string | number | boolean | string[]`
- Response: nothing (empty). Server checks the answer; returns 400 if it doesn't accept it.
- Sibling endpoints (DO NOT implement): `DELETE .../form/{formID}` (dismiss), `GET .../form/{formID}` (Detail), `GET /api/form`.

### Server-side answer validation rules ([CITED: /anomalyco/opencode, specs/v2/push.md])
- Keys must match form field keys.
- `string` fields: value is a string.
- `multiselect`: array of strings.
- Options: send the `value`, or its `label` when there is no value.
- Send typed text only when `custom` is true.
- 400 if the server rejects the answer.

### Answer keying
- `answers` is `{field_key: value}` (Record<string, Form.Value>).
- The `answers` param comes from the caller (skill/orchestrator); the plugin handler passes it through to the body under `answer`.

### OpenViking-guided reasoning
OpenViking is NOT a library import in the plugin — it is accessed via the agent's OpenViking MCP tools (`openviking_search` / `openviking_find`) or via the plugin being orchestrated by Hermes. The plugin should NOT call OpenViking APIs directly (no SDK in the four-file layout). Instead:
- The handler accepts an optional `recommendation`/`confidence`/`escalate` decision as input context OR the plugin returns a `status: "escalate"` contract with the sourced recommendation already computed by the orchestrator.
- Contract: handler returns `{status: "ok", ...}` after a successful reply, or `{status: "escalate", form_id, recommendation, reason}` when confidence is low — the orchestrator decides whether to surface to the user or retry.

### Escalation path
- Caller (orchestrator) performs OpenViking search, builds recommendation + confidence.
- If confidence is low (or caller passes `escalate: true` / omits answers): handler MUST NOT POST. Return JSON `{status: "escalate", form_id, session_id, recommendation, reason}`.
- If confidence is high: handler POSTs, returns `{status: "ok", form_id, replied: true}`.

## Don't Hand-Roll
| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Answer validation | Custom validator | OpenCode server 400 check | Server is authoritative |
| Reasoning | Custom NLP | OpenViking search + orchestrator | Sourced context, not hallucinated |

## Common Pitfalls
### Pitfall 1: Auto-answering low-confidence questions
**What goes wrong:** User is asked something the plugin shouldn't decide.
**Why:** Handler defaults to POST when unsure.
**How to avoid:** Strict confidence gate; default to escalate, not answer.

### Pitfall 2: Wrong answer shape
**What goes wrong:** 400 from server (e.g. multiselect as string, label vs value mismatch).
**How to avoid:** Validate answer types against field types from Phase 3 list; pass `custom`-typed answers only when field has `custom: true`.

### Pitfall 3: Forgetting that reply returns nothing
**What goes wrong:** Handler tries to parse a response body that doesn't exist.
**How to avoid:** Expect empty 200; only check status code / raise_for_status.

## Code Examples

```python
def answer_form(params=None, **kwargs):
    params = params or {}
    session_id = params.get("session_id") or kwargs.get("session_id")
    form_id = params.get("form_id") or kwargs.get("form_id")
    answers = params.get("answers") or kwargs.get("answers")
    escalate = params.get("escalate") or kwargs.get("escalate")
    recommendation = params.get("recommendation") or kwargs.get("recommendation")
    # if escalate or not answers: return escalate contract
    # else: POST /session/{session_id}/form/{form_id}/reply with {"answer": answers}
```

## State of the Art
N/A.

## Assumptions Log
| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | OpenViking is invoked by the orchestrator, not the plugin, rather than being imported inside the plugin | Architecture | Medium — if plugin is expected to call OpenViking directly, design changes |
| A2 | Handler returns an `escalate` contract instead of posting when confidence low | Escalation | Low — matches CONTEXT.md |

## Open Questions (RESOLVED)
1. Should the plugin itself perform the OpenViking search, or stay a thin HTTP client? → RESOLVED: plugin stays thin HTTP client; OpenViking-guided reasoning happens orchestrator-side (caller supplies recommendation/escalate).
2. How does the orchestrator know confidence? → RESOLVED: caller-supplied escalate/recommendation flag (orchestrator-side reasoning)

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest 8.x |
| Config file | tests/ (repo root) |
| Quick run command | `pytest tests/test_answer_form.py -x` |
| Full suite command | `pytest tests/ -x` |

### Phase Requirements → Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| SESS-03 | Reply via session.form.reply | unit | `pytest tests/test_answer_form.py::test_reply_success -x` | ❌ Wave 0 |
| SESS-03 | Escalation returns recommendation, no POST | unit | `pytest tests/test_answer_form.py::test_escalate_no_post -x` | ❌ Wave 0 |
| SESS-03 | 400 handling / error contract | unit | `pytest tests/test_answer_form.py::test_reply_error -x` | ❌ Wave 0 |

### Wave 0 Gaps
- [ ] `tests/test_answer_form.py` — covers SESS-03

## Security Domain

### Applicable ASVS Categories
| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V5 Input Validation | yes | pydantic; server 400 |
| V6 Cryptography | no | — |

## Sources

### Primary (HIGH confidence)
- Context7 /anomalyco/opencode — POST /api/session/{sessionID}/form/{formID}/reply, body `{answer: Record<string, Form.Value>}`, 400 on rejection
- Phase 3 RESEARCH.md — Form.Info shape, Form.Value = string|number|boolean|string[]

### Secondary (MEDIUM confidence)
- /anomalyco/opencode specs/v2/push.md — answer-validation rules (key matching, type-specific values, label-vs-value, custom flag)

## Metadata
**Confidence breakdown:**
- Standard stack: HIGH
- API contract: HIGH
- Escalation boundary: MEDIUM (A1)

**Research date:** 2026-12-05
**Valid until:** 2026-12-19
