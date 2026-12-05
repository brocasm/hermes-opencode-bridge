# Technology Stack

**Project:** hermes-opencode-bridge
**Researched:** 2026-12-05

## Recommended Stack

### Core
| Technology | Version | Purpose | Why |
|------------|---------|---------|-----|
| Python | 3.11+ | Language runtime | Hermes Agent plugins are Python; 3.11+ required for `tomllib`, good typing |
| Hermes Agent plugin SDK | (installed at runtime) | Plugin registration: `plugin.yaml` manifest, `register(ctx)` wiring `ctx.register_tool(...)` and `ctx.register_hook(...)` | Standard four-file layout: `plugin.yaml`, `__init__.py`, `schemas.py`, `tools.py` under `~/.hermes/plugins/<name>/` |
| httpx | 0.27+ (latest 0.28.x) | HTTP transport to OpenCode `opencode serve` (`/api` prefix, Basic auth) | Modern async+sync client; far better than `requests` (timeout defaults, http/2, streaming); sync usage is fine for plugin handlers |
| pydantic | 2.x | Validate service.json config + API payloads/responses | Runtime validation of form replies, session payloads; already the de-facto modern Python standard |
| PyYAML | 6.x | Parse plugin.yaml / service.json reading is JSON actually — JSON via stdlib for service.json | stdlib `json` for service.json |

### Configuration
| Technology | Version | Purpose | Why |
|------------|---------|---------|-----|
| stdlib `json` | — | Read `~/.config/opencode/service.json` at runtime (username/password) | Never hardcode credentials; runtime read per project constraint |
| stdlib `pathlib` | — | Path handling | No need for extra deps |

### Testing
| Technology | Version | Purpose | Why |
|------------|---------|---------|-----|
| pytest | 8.x | Test runner | Standard; real tests against local installation, not mocks (per PROJECT.md constraint) |
| pytest-asyncio | 0.23+ | Async tests (if httpx async client used) | Avoids blocking the event loop |
| `httpx.MockTransport` / `respx` | — | Only for unit tests of request construction; never for core flows | Core flows tested live; mocks only for offline sanity checks |

## Alternatives Considered

| Category | Recommended | Alternative | Why Not |
|----------|-------------|-------------|---------|
| HTTP client | httpx | `requests` | requests is sync-only, no streaming; httpx is modern standard |
| HTTP client | httpx | `aiohttp` | Overkill; plugin handlers are sync |
| Plugin transport | Direct HTTP to `opencode serve` | `opencode` CLI subprocess | CLI fallback reserved for one-shot calls only; HTTP is the primary transport per PROJECT.md |
| Plugin transport | Direct HTTP | tmux/herdr panes | Explicitly out of scope |
| Config | runtime service.json | hardcoded credentials | Hard constraint in PROJECT.md |
| Validation | pydantic 2.x | dataclasses/manual checks | pydantic gives runtime validation for API payloads |
| GSD piloting | `session.command` HTTP API | slash commands in prompt text | Never send slash commands as prompt text (per PROJECT.md) |

## Installation

```bash
# Core (runtime)
pip install httpx pydantic

# Dev dependencies
pip install pytest pytest-asyncio
```

## Sources

- OpenCode HTTP API docs (Context7 /anomalyco/opencode): POST /api/session/{sessionID}/command, GET /api/session/{sessionID}/form (list), POST /api/session/{sessionID}/form/{formID}/reply (body `{answer: Record<string, Value>}`)
- Hermes Agent plugin system (Context7 /nousresearch/hermes-agent): four-file plugin layout, `plugin.yaml`, `register(ctx)` wiring `ctx.register_tool` / `ctx.register_hook`
- PROJECT.md constraints (runtime service.json, HTTP-direct, no tmux)

**Confidence: HIGH** — plugin layout and API contract verified against Context7 docs; version bumps (httpx/pydantic/pytest) are standard current majors, verify at install time.
