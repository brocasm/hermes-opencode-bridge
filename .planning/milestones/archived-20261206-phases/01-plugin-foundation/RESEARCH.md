# Phase 1: Plugin Foundation — Research

**Researched:** 2026-12-05
**Domain:** Python Hermes Agent plugin + httpx client for OpenCode v2 HTTP API
**Confidence:** HIGH

## Summary

Phase 1 scaffolds a four-file Hermes Agent plugin under `~/.hermes/plugins/hermes-opencode-bridge/` and wires it to a credential-safe httpx client against the local `opencode serve` service. Hermes plugin layout is documented via Context7 (4-file layout, `register(ctx)`, `ctx.register_tool`/`ctx.register_hook`). OpenCode is v2.4.3; API contract verified 2026-12-04: `http://127.0.0.1:<port>/api/...` with Basic auth. service.json contains `hostname`, `password`, `env` — no username field; username is the constant `opencode` per PROJECT.md.

**Primary recommendation:** Build the plugin as a minimal working skeleton: `plugin.yaml`, `__init__.py` (registers a health-check tool only), `schemas.py`, `tools.py`, plus `config.py` (pydantic model for service.json) and `client.py` (httpx.Client with Basic auth). Verify against a live `opencode serve`.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|-----------------|-----------|
| Plugin manifest/registration | Hermes plugin host | — | Hermes Agent loads plugin.yaml and calls register(ctx) at startup |
| service.json loading | Plugin (Python) | — | Runtime read; never hardcode; pydantic validation |
| HTTP client | Plugin (Python) | OpenCode serve | httpx with Basic auth, /api prefix |
| Credentials | service.json (secret store) | — | Never in code |

## Standard Stack

### Core
| Library | Version | Purpose | Why |
|---------|---------|---------|-----|
| Python | 3.11+ (env has 3.12) | Runtime | Hermes plugins are Python; 3.11+ for typing |
| httpx | 0.28.1 (installed) | HTTP transport | Modern; sync fine for handlers; timeouts |
| pydantic | 2.13.4 (installed) | service.json validation | Runtime validation standard |

### Supporting
| Library | Version | Purpose | When to use |
|---------|---------|---------|-------------|
| stdlib `json`, `pathlib` | stdlib | Config read | — |
| PyYAML | 6.x | Plugin manifest parsing (Hermes side, not the plugin) | — |

**Installation:**
```bash
pip install httpx pydantic
```

**Version verification:** `npm view` N/A (Python). Confirmed via `pip show`: httpx 0.28.1, pydantic 2.13.4 (2026-12-05).

## Package Legitimacy Audit

No new external packages beyond httpx + pydantic (both already installed). `[VERIFIED: installed via pip show]`.

## Architecture Patterns

### System Architecture Diagram

```
~/.hermes/plugins/hermes-opencode-bridge/
  plugin.yaml ──────────► Hermes Agent loader
  __init__.py register(ctx) ─► ctx.register_tool/register_hook
  schemas.py  ◄── schema dicts
  tools.py    ─► handler(params) → returns JSON string
  config.py   ◄── reads ~/.config/opencode/service.json (pydantic)
  client.py   ─► httpx.Client(base_url="http://127.0.0.1:<port>/api", auth=("opencode", pw))
```

### Pattern 1: Plugin layout + register(ctx)
[VERIFIED: Context7 /nousresearch/hermes-agent]
```python
def register(ctx):
    ctx.register_tool(
        name="list_sessions",
        toolset="hermes_opencode_bridge",
        schema=schemas.LIST_SESSIONS,
        handler=tools.list_sessions,
    )
```
Handler signature: `handler(params, **kwargs) -> str` (JSON string is the convention).
Valid hook events: `pre_tool_call`, `post_tool_call`, `pre_llm_call`, `post_llm_call`, `on_session_start`, `on_session_end`, `kanban_task_claimed/completed/blocked`.

### Pattern 2: service.json (runtime read)
[VERIFIED: inspection of live file, 2026-12-05]
```json
{
  "hostname": "0.0.0.0",
  "password": "...",
  "env": { "OLLAMA_API_KEY": "..." }
}
```
Note: **no `username` field**. Username is the constant `"opencode"` per PROJECT.md. The `hostname` is 0.0.0.0 — for a local client, connect to `127.0.0.1` (or discover port; service.json has no port either — the port must be discovered or passed via config). Flag as a known gap.

### pydantic model
```python
from pydantic import BaseModel
class ServiceConfig(BaseModel):
    hostname: str
    password: str
    env: dict[str, str] = {}
```

### Anti-Patterns to Avoid
- Hardcoded password — forbidden
- Storing service.json in repo or committing it — forbidden
- Spawning `opencode` CLI for piloting — constraint violation
- Sending slash commands as prompt text — never

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Config validation | manual dict checks | pydantic | standard validation |
| HTTP client | raw `urllib` | httpx | timeouts, auth, streaming |
| Plugin manifest | custom loader | plugin.yaml + register(ctx) | standard Hermes contract |

## Common Pitfalls

### Pitfall 1: service.json has no port/username
**What goes wrong:** Client can't know where/how to connect
**Why:** service.json has `hostname` + `password` + `env` only
**How to avoid:** Hard-code constant username `opencode`; pass host/port via plugin config or CLI; document discovery gap
**Warning signs:** connection refused; auth errors

### Pitfall 2: Basic auth header format
**What goes wrong:** 401 from opencode serve
**Why:** Wrong auth encoding or wrong path prefix
**How to avoid:** Use `httpx.Client(base_url=..., auth=("opencode", pw))`; routes under `/api` prefix
**Warning signs:** 401/403 responses

### Pitfall 3: Tool handlers must return JSON strings
**What goes wrong:** Hermes can't parse handler output
**How to avoid:** `json.dumps({...})` in every handler

### Pitfall 4: Plugin path errors
**What goes wrong:** Hermes fails to load plugin; silent skip
**How to avoid:** Verify install via `hermes plugins list` and a health-tool call

## Code Examples

```python
# Source: Context7 /nousresearch/hermes-agent (plugins doc)
def register(ctx):
    ctx.register_tool(name="health_check", toolset="hermes_opencode_bridge",
                      schema={...}, handler=tools.health_check)
```

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| opencode serve | Phase 1 client | ✓ (`/root/.opencode/bin/opencode`) | v2.4.3 | — |
| herdr CLI | (later phases) | ✓ (`/root/.local/bin/herdr`) | — | — |
| httpx | client | ✓ | 0.28.1 | — |
| pydantic | config | ✓ | 2.13.4 | — |
| Python | runtime | ✓ | 3.12 | 3.11+ per stack |

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest 8.x |
| Config file | none yet — create in Wave 0 |
| Quick run command | `pytest tests/ -x` |
| Full suite command | `pytest tests/` |

### Phase Requirements → Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| FOUND-01 | plugin loads + registers | integration | `pytest tests/test_install.py -x` | ❌ Wave 0 |
| FOUND-02 | service.json loads | unit | `pytest tests/test_config.py -x` | ❌ Wave 0 |
| FOUND-03 | client reaches /api | integration | `pytest tests/test_client.py -x` | ❌ Wave 0 |

### Sampling Rate
- Per task commit: `pytest tests/ -x`
- Per wave merge: full suite
- Phase gate: full suite green

### Wave 0 Gaps
- `tests/test_config.py`, `tests/test_client.py`, `tests/test_install.py`
- `tests/conftest.py` with fixtures

## Security Domain

### Applicable ASVS Categories
| ASVS Category | Applies | Standard Control |
|-------------|---------|-----------------|
| V2 Authentication | yes | Basic auth from service.json, never hardcoded |
| V5 Input Validation | yes | pydantic on service.json and API payloads |

### Known Threat Patterns for this stack
| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Credential leak (env/file committed) | Information disclosure | service.json in ~/.config, never in repo |
| Auth bypass | Elevation | Basic auth mandatory; verify 401 behavior |

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | service.json has no port/username; client must get port via config | Pitfalls | Client can't connect; plugin needs a config knob |

## Open Questions

1. **Where does the plugin learn the port / base URL?** service.json has no port; PROJECT.md says `opencode serve` runs on a shared local port.
   - Recommendation: add `base_url` (or port) to plugin config at load time; pass explicitly to the client. Document in plan.

## Sources

### Primary (HIGH)
- Context7 /nousresearch/hermes-agent — plugins/index.md, plugins.md, hooks.md (plugin layout, register_tool, register_hook)
- Live inspection: service.json structure; pip show httpx/pydantic

### Secondary (MEDIUM)
- PROJECT.md / STACK.md (2026-12-05)

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — pip show + Context7
- Architecture: HIGH — Context7 plugin docs
- Pitfalls: MEDIUM — port gap inferred

**Research date:** 2026-12-05
**Valid until:** 2026-12-19
