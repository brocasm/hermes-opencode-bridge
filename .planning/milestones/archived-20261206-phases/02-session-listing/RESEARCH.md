# Phase 2: Session Listing — Research

**Researched:** 2026-12-05
**Domain:** OpenCode HTTP API session listing + Hermes Agent tool wiring
**Confidence:** HIGH (live API probed 2026-12-05)

## Summary

Phase 2 adds a `list_sessions` tool to the Phase 1 health-check plugin. The live endpoint `GET /api/session` returns a JSON object `{"data": [...], "cursor": ...}` (NOT a bare array). Per-session fields observed: `id`, `parentID?`, `projectID`, `agent?`, `model{id,providerID,variant}?`, `cost`, `tokens{input,output,reasoning,cache{read,write}}`, `time{created,updated,busy,idle?,viewed?}`, `title?`, `outcome?` ("succeeded" etc.), `permissions?`, `location{directory}`. `agent`, `model`, `outcome` are present on ~94%/98%/88% of sessions — must be optional in pydantic.

**Primary recommendation:** Add a `Session` pydantic model mirroring the subset of fields the tool reports (id, agent, model, outcome, title, time), return `{"status": "ok", "count": N, "sessions": [...]}`; empty fleet returns `{"status": "ok", "count": 0, "sessions": [], "empty": true}`.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Tool registration | Hermes plugin host | — | register(ctx) wiring |
| GET /api/session transport | Plugin (httpx) | opencode serve | HTTP direct per PROJECT.md |
| Response parsing | Plugin (pydantic) | — | Validate shape, never trust raw JSON |

## Standard Stack

| Library | Version | Purpose | Why |
|---------|---------|---------|-----|
| httpx | 0.28.1 | GET /session | Already installed; sync handlers |
| pydantic | 2.13.4 | Session model | Already installed |

**No new packages.**

## Package Legitimacy Audit

No new external packages — httpx + pydantic already approved in Phase 1. [VERIFIED: pip show / live curl]

## Architecture Patterns

### Response shape (live-verified, 2026-12-05)

```json
{
  "data": [
    {
      "id": "ses_dbae4d9b5ffeMDLmy13RsHTy06",
      "parentID": "ses_dbaf9efc9ffeQP6GsjcINk7zdQ",
      "projectID": "ed3222f0bd1fe7bf61004b31683f139e66a3b09e",
      "agent": "gsd-phase-researcher",
      "model": {"id": "inkling-2-mini", "providerID": "cachyos", "variant": "default"},
      "cost": 0,
      "tokens": {"input": 58860, "output": 438, "reasoning": 0, "cache": {"read": 227011, "write": 0}},
      "time": {"created": 1796455736915, "updated": 1796455765195, "busy": 1796455737395},
      "title": "Research phase 2 session listing",
      "permissions": [],
      "location": {"directory": "/root/workspace/hermes-opencode-bridge"}
    }
  ],
  "cursor": "..."
}
```

Note: `parentID`, `outcome`, `title`, `permissions`, `agent`, `model` are absent on some sessions (live data: id/projectID/cost/tokens/time/location = 50/50, title 46/50, agent 47/50, model 49/50, outcome 44/50). Treat all except `id` as optional.

### Recommended pydantic model (schemas.py addition)

```python
class SessionModel(BaseModel):
    id: str
    agent: str | None = None
    model_id: str | None = None
    provider_id: str | None = None
    outcome: str | None = None
    title: str | None = None
    created_ms: int | None = None
    updated_ms: int | None = None
```

Mapping: `model.id` → `model_id`, `model.providerID` → `provider_id`, `time.created` → `created_ms`, etc. Keep the raw `data` payload available for debugging.

### Tool handler (tools.py addition, following health_check pattern)

```python
def list_sessions(params=None, **kwargs):
    try:
        with _client.build_client() as c:
            resp = c.get("/session")
            resp.raise_for_status()
            payload = resp.json()
            items = payload.get("data", []) if isinstance(payload, dict) else payload
            sessions = [SessionModel.model_validate(_flatten(s)) for s in items]
            return json.dumps({"status": "ok", "count": len(sessions),
                               "sessions": [s.model_dump() for s in sessions],
                               "empty": len(sessions) == 0})
    except httpx.HTTPError as e:
        return json.dumps({"status": "error", "detail": str(e)})
```

### Empty-state handling

- `data: []` → return `{"status": "ok", "count": 0, "sessions": [], "empty": true}`. Never 500.
- Do NOT treat missing `data` as error — some endpoints return bare arrays or dicts with `sessions` key; be tolerant (health_check already does this).
- Distinguish "no sessions" from "endpoint unreachable" (HTTP error) so the agent can react to both.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead |
|---------|-------------|-------------|
| Session parsing | Manual dict traversal / fragile key digging | pydantic model + model_dump |
| HTTP transport | Raw urllib/requests | httpx (already wired) |

## Common Pitfalls

1. **Wrong response shape**: `data` is a nested object, not a bare list — health_check already handles this defensively; reuse that pattern. [VERIFIED live]
2. **Optional fields**: `agent`/`model`/`outcome`/`title` can be absent — pydantic must not require them. [VERIFIED live]
3. **Port mismatch**: phase 1 defaults to port 4096 which is wrong for the running service (live instance is on 49374; 100.144.94.151:4096 is a remote netbird service). `HERMES_OPENCODE_PORT` env knob already exists; the tool will silently fail against the wrong port. Document this; consider reading `hostname` from service.json is NOT supported (API is on loopback).
4. **Pagination**: `cursor` field exists; for Phase 2 list all (50 observed) without pagination — note as follow-up for large fleets.
5. **Re-running register()**: Phase 1 `__init__.py` only registers `health_check`; add a second `ctx.register_tool(...)` for `list_sessions` (same import pattern).

## Code Examples

See Architecture Patterns above.

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | `GET /api/session` pagination/cursor semantics | Common Pitfalls | May need pagination for large fleets |
| A2 | `outcome` values beyond "succeeded" (e.g. "failed"/"cancelled") | Standard Stack | Report as-is; no enum needed yet |

## Open Questions

1. Should `list_sessions` support filtering (e.g. by projectID)? Defer to Phase 3/4.
2. Confirm HERMES_OPENCODE_PORT is set in the target environment; Phase 1 documented the default 4096 as unverified.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| opencode serve (live) | list_sessions | ✓ | 2.4.3 on 127.0.0.1:49374 | — |
| httpx | list_sessions | ✓ | 0.28.1 | — |
| pydantic | list_sessions | ✓ | 2.13.4 | — |

## Validation Architecture

nyquist_validation absent → treated as enabled.

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest 8.x (none installed yet; Phase 8 owns real tests) |
| Quick run | none yet |

### Phase Requirements → Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| SESS-01 | list_sessions returns sessions with agent/model/outcome | live smoke | `python -c "..."` (Phase 8 formal test) | ❌ Wave 0 |

Manual smoke: invoke the tool handler against the live service and assert `status == "ok"`.

## Security Domain

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V5 Input Validation | yes | pydantic validation; no user input in Phase 2 (no params) |
| V2 Auth | yes | Basic auth via httpx using password from service.json — never in code [VERIFIED Phase 1] |

## Sources

### Primary (HIGH confidence)
- Live curl against `http://127.0.0.1:49374/api/session` (2026-12-05) — response shape, field presence counts, cursor. [VERIFIED]
- `~/.hermes/plugins/hermes-opencode-bridge/{__init__.py,tools.py,schemas.py,client.py}` — Phase 1 patterns. [VERIFIED]
- OpenCode HTTP API docs (Context7 /anomalyco/opencode) — via Phase 1 research. [CITED]

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH - live API probed
- Architecture: HIGH - mirrors Phase 1
- Pitfalls: HIGH - verified against live data

**Research date:** 2026-12-05
**Valid until:** 2026-12-19
