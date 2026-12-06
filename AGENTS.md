<!-- GSD:project-start source:PROJECT.md -->

## Project

**hermes-opencode-bridge**

A Python plugin for Hermes Agent that lets Hermes orchestrate OpenCode finely as an external orchestrator: launch new sessions/agents via herdr CLI (TUI mode) and pilot them via HTTP API — list sessions, answer "ask user" questions via OpenViking-guided reasoning, and pilot GSD workflows (launch, verify step launched, delegate a new session if needed).

**Core Value:** Hermes orchestrates OpenCode sessions and GSD workflows end-to-end without manual intervention, escalating to the user with sourced recommendations only when confidence is low.

### Constraints

- **Transport**: launch via herdr CLI (TUI); pilot via HTTP direct; never tmux
- **Auth**: password never hardcoded; runtime read from service.json
- **Model delegation**: sequential (per IDEA.md pre-init rule), fine granularity per task
- **Testing**: real tests against the actual local installation, in throwaway dir or Docker if isolation demands it

<!-- GSD:project-end -->

<!-- GSD:stack-start source:research/STACK.md -->

## Technology Stack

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

# Core (runtime)

# Dev dependencies

## Sources

- OpenCode HTTP API docs (Context7 /anomalyco/opencode): POST /api/session/{sessionID}/command, GET /api/session/{sessionID}/form (list), POST /api/session/{sessionID}/form/{formID}/reply (body `{answer: Record<string, Value>}`)
- Hermes Agent plugin system (Context7 /nousresearch/hermes-agent): four-file plugin layout, `plugin.yaml`, `register(ctx)` wiring `ctx.register_tool` / `ctx.register_hook`
- PROJECT.md constraints (runtime service.json, HTTP-direct, no tmux)

<!-- GSD:stack-end -->

<!-- GSD:conventions-start source:CONVENTIONS.md -->

## Conventions

Conventions not yet established. Will populate as patterns emerge during development.
<!-- GSD:conventions-end -->

<!-- GSD:architecture-start source:ARCHITECTURE.md -->

## Architecture

Architecture not yet mapped. Follow existing patterns found in the codebase.
<!-- GSD:architecture-end -->

<!-- GSD:skills-start source:skills/ -->

## Project Skills

No project skills found. Add skills to any of: `.claude/skills/`, `.agents/skills/`, `.cursor/skills/`, `.github/skills/`, or `.codex/skills/` with a `SKILL.md` index file.
<!-- GSD:skills-end -->

<!-- GSD:workflow-start source:GSD defaults -->

## GSD Workflow Enforcement

Before using Edit, Write, or other file-changing tools, start work through a GSD command so planning artifacts and execution context stay in sync.

Use these entry points:
- `/gsd-fast` for a trivial task inline, with no subagents and no PLAN.md
- `/gsd-quick` for small fixes, doc updates, and ad-hoc tasks
- `/gsd-debug` for investigation and bug fixing
- `/gsd-execute-phase` for planned phase work

Do not make direct repo edits outside a GSD workflow unless the user explicitly asks to bypass it.
<!-- GSD:workflow-end -->

<!-- GSD:profile-start -->

## Developer Profile

> Profile not yet configured. Run `/gsd-profile-user` to generate your developer profile.
> This section is managed by `generate-claude-profile` -- do not edit manually.
<!-- GSD:profile-end -->

## Branching & .planning/ convention

- Work happens on the `dev` branch; `.planning/` (GSD artifacts) is versioned only on `dev`.
- `main` carries shipped code only: `.planning/` is untracked there (removed from the index; `.gitignore` contains `.planning/` on `main`).
- Do not commit `.planning/config.json` model changes or `.bak` backups without an explicit user decision.
