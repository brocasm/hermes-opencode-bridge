# Phase 3: Ask-User Detection — Research

**Researched:** 2026-12-05
**Domain:** OpenCode HTTP API — session form listing + Hermes plugin tool wiring
**Confidence:** HIGH (API shape verified via Context7 /anomalyco/opencode, 2026-12-05)

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions / Auto-answered context (autonomous run)
- Infra/HTTP-API phase — no UI, no UX, no human interaction needed.
- Follow Phase 2 pattern: minimal infra CONTEXT, no UI-SPEC, no human checkpoint.
- Deliverable: `list_pending_forms(session_id)` tool registered via register(ctx), + unit tests (MockTransport) + opt-in live smoke (HERMES_OPENCODE_LIVE=1).
- Credentials never hardcoded; runtime config from ~/.config/opencode/service.json.
- Plugin source lives at ~/.hermes/plugins/hermes-opencode-bridge/; tests committed to repo.

### the agent's Discretion
- (none — minimal context file)

### Deferred Ideas (OUT OF SCOPE)
- (none)
</user_constraints>

## Summary

Phase 3 adds a `list_pending_forms(session_id)` tool that calls `GET /api/session/{sessionID}/form` and returns the list of pending forms (ask-user questions) for a session. The endpoint returns `{ data: Form.Info[] }` (Form.Info: `{ id, sessionID, title, metadata?, fields }`, fields = array of field objects with `key`, `type` ("boolean" | "number" | "integer" | "string" | "multiselect" | "external"), optional `title`, `description`, `required`, `hidden`, `when`, `default`, `options`, etc.). Mirrors Phase 2's `list_sessions` pattern: pydantic model, tolerant parsing, status/error JSON contract, MockTransport unit tests, HERMES_OPENCODE_LIVE=1 opt-in live smoke.

**Primary recommendation:** Add `FormInfoModel` (id, session_id, title, metadata, fields as list of dicts) in schemas.py, a `list_pending_forms(params, **kwargs)` handler in tools.py taking `session_id` from params, register in `__init__.py`.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Tool registration | Hermes plugin host | — | register(ctx) wiring |
| GET /session/{id}/form transport | Plugin (httpx) | opencode serve | HTTP direct per PROJECT.md |
| Response parsing | Plugin (pydantic) | — | Validate shape |

## Standard Stack

| Library | Version | Purpose |
|---------|---------|---------|
| httpx | 0.28.1 | GET /session/{id}/form (already installed) |
| pydantic | 2.13.4 | FormInfoModel (already installed) |

**No new packages.**

## Package Legitimacy Audit

No new external packages. httpx + pydantic already approved in Phase 1.

## Architecture Patterns

### Endpoint (verified via Context7, /anomalyco/opencode)

- Route: `GET /api/session/{sessionID}/form`
- Method: GET, path param `sessionID` (string)
- Success (200): `{ "data": Form.Info[] }`
- Errors: SessionNotFoundError
- Sibling endpoints (DO NOT implement in Phase 3): `POST /api/session/{sessionID}/form/{formID}/reply`, `DELETE .../form/{formID}`, `GET /api/session/{sessionID}/form/{formID}` (Form.Detail), `GET /api/form` (all forms for location).

### Form.Info shape ([CITED: /anomalyco/opencode, packages/schema/src/form.ts, packages/core/.../session/form.md])

```ts
Form.Info = { id: ID; sessionID: string; title: string; metadata?: Metadata(Record<string, unknown>); fields: Form.Fields }
Form.Fields = Form.Field[]
```

Field types (`Form.Field`):
- `Form.BooleanField`: `{ key; title?; description?; required?; hidden?; when?: Form.When[]; type: "boolean"; default?: boolean }`
- `Form.IntegerField`: `{ key; ...; type: "integer"; minimum?; maximum?; default?: number }`
- `Form.NumberField`: `{ key; ...; type: "number"; minimum?; maximum?; default?: number }`
- `Form.MultiselectField`: `{ key; ...; type: "multiselect"; options: Form.Option[]; minItems?; maxItems?; custom?; default?: string[] }`
- `Form.ExternalField`: `{ key; type: "external"; url: string; title?; description? }`
- `Form.StringField`: `{ key; title?; description?; required?; hidden?; when?; type: "string"; format?; minLength?; maxLength?; pattern?; placeholder?; default?; options?; custom? }`

`Form.Option`: `{ value: string; label: string; description?: string }`
`Form.When`: `{ key: string; op: "eq" | "neq"; value: string | number | boolean }`
`Form.State` (only in Detail, not Info): `{ status: "pending" } | { status: "answered"; answer: Record<string, Form.Value> } | { status: "cancelled"; message?: string }`
`Form.Value`: `string | number | boolean | string[]`
`Form.Detail` (only in GET single form): `{ id, sessionID, title, metadata?, fields, state: Form.State }`

### Recommended pydantic model (schemas.py)

```python
class FormModel(BaseModel):
    id: str
    session_id: str
    title: str
    metadata: dict | None = None
    fields: list[dict] = []  # keep fields loose; types are heterogeneous

FORM_SCHEMA = {
    "type": "object",
    "properties": {"session_id": {"type": "string", "description": "OpenCode session id"}},
    "required": ["session_id"],
    "description": "List pending ask-user forms for a session: GET /api/session/{session_id}/form",
}
```

### Tool handler (tools.py)

```python
def list_pending_forms(params=None, **kwargs):
    session_id = (params or {}).get("session_id")
    if not session_id:
        return json.dumps({"status": "error", "detail": "session_id is required"})
    try:
        with _client.build_client() as c:
            resp = c.get(f"/session/{session_id}/form")
            resp.raise_for_status()
            payload = resp.json()
            items = payload.get("data", []) if isinstance(payload, dict) else payload
            forms = []
            skipped = 0
            for raw in items or []:
                try:
                    forms.append(_schemas.FormModel.model_validate({
                        "id": raw.get("id"),
                        "session_id": raw.get("sessionID") or session_id,
                        "title": raw.get("title", ""),
                        "metadata": raw.get("metadata"),
                        "fields": raw.get("fields", []) or [],
                    }))
                except Exception:
                    skipped += 1
            return json.dumps({"status": "ok", "count": len(forms), "skipped": skipped,
                               "forms": [f.model_dump() for f in forms],
                               "empty": len(forms) == 0})
    except httpx.HTTPError as e:
        return json.dumps({"status": "error", "detail": str(e)})
    except Exception as e:
        return json.dumps({"status": "error", "detail": f"unexpected: {e}"})
```

### Empty-state handling

- `data: []` (or missing `data`) → `{"status":"ok","count":0,"forms":[],"empty":true}`. Never 500.
- Missing `session_id` → `{"status":"error","detail":"session_id is required"}`.
- 404 / SessionNotFoundError → HTTPError branch → `{"status":"error","detail":...}`.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead |
|---------|-------------|-------------|
| Field-type dispatch | Custom parser per field type | Keep `fields: list[dict]` loose; Phase 4 interprets semantics |
| HTTP transport | raw urllib | httpx (Phase 1) |

## Common Pitfalls

1. **Wrong response shape** — `{"data": [...]}` not bare array; be tolerant like Phase 2. [CITED]
2. **sessionID naming** — response uses `sessionID` (camelCase), not `session_id`. Map via flatten helper. [CITED]
3. **fields is heterogeneous** — don't write a strict pydantic Field union in Phase 3; loose list[dict] avoids rejecting valid forms. Per-field semantics belong to Phase 4.
4. **Port mismatch** — HERMES_OPENCODE_PORT (default 4096) likely wrong for live service (Phase 2 noted 49374). Document; don't hide.
5. **404 vs empty** — missing session returns SessionNotFoundError; distinguish from empty list (both are non-error but different agents should react).

## Code Examples

(see Architecture Patterns — handler + model)

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | Live service returns the documented `{ data: Form.Info[] }` shape | Architecture Patterns | Live smoke may need adaptation; run before finalizing |
| A2 | `sessionID` absent from Info on some responses | Common Pitfalls | Defensive `or session_id` fallback handles it |

## Open Questions

1. Confirm no live form endpoints were reachable to verify the shape — Phase 3's live smoke test (HERMES_OPENCODE_LIVE=1) should capture this; if it fails, record the actual payload.
2. Should list_pending_forms accept an optional metadata filter? No — defer.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| opencode serve (live) | live smoke | ✓ | 2.4.3 on 127.0.0.1:49374 | — |
| httpx | transport | ✓ | 0.28.1 | — |
| pydantic | models | ✓ | 2.13.4 | — |

## Validation Architecture

nyquist_validation absent → enabled.

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest 8.x (mirrors Phase 2) |
| Quick run | `python -m pytest tests/test_list_pending_forms.py -x -q` |

### Phase Requirements → Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| SESS-02 | list_pending_forms returns pending forms for a session | unit (MockTransport) | `python -m pytest tests/test_list_pending_forms.py -x -q` | ❌ Wave 0 |
| SESS-02 | Empty session → empty:true | unit | same | ❌ Wave 0 |
| SESS-02 | live smoke (HERMES_OPENCODE_LIVE=1) | live | same + `-k live` | ❌ Wave 0 |

### Wave 0 Gaps
- `tests/test_list_pending_forms.py` — covers SESS-02

## Security Domain

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V5 Input Validation | yes | session_id required; pydantic validation |
| V2 Auth | yes | Basic auth via httpx using password from service.json — never in code [VERIFIED Phase 1] |

## Sources

### Primary (HIGH confidence)
- Context7 /anomalyco/opencode — GET /api/session/{sessionID}/form, Form.Info shape, sibling endpoints [CITED]
- Live httpx client pattern in Phase 1/2 [VERIFIED this session]

### Secondary
- `~/.hermes/plugins/hermes-opencode-bridge/{client.py,schemas.py,tools.py}` — Phase 1/2 patterns [VERIFIED]

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — unchanged from Phase 2
- Architecture: HIGH — direct mirror of Phase 2
- Pitfalls: HIGH — verified via Context7 docs

**Research date:** 2026-12-05
**Valid until:** 2026-12-19
