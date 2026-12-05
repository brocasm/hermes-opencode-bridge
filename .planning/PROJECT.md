# hermes-opencode-bridge

## What This Is
A Python plugin for Hermes Agent that lets Hermes orchestrate OpenCode finely as an external orchestrator: launch new sessions/agents via herdr CLI (TUI mode) and pilot them via HTTP API — list sessions, answer "ask user" questions via OpenViking-guided reasoning, and pilot GSD workflows (launch, verify step launched, delegate a new session if needed).

## Core Value
Hermes orchestrates OpenCode sessions and GSD workflows end-to-end without manual intervention, escalating to the user with sourced recommendations only when confidence is low.

## Requirements

### Validated
(None yet — ship to validate)

### Active
- [ ] List OpenCode sessions and detect active/pending questions
- [ ] Read and answer/escalate ask-user questions via OpenViking reasoning
- [ ] Launch new OpenCode sessions/agents via herdr (CLI/TUI) with chosen agent/model/reasoning effort
- [ ] Pilot launched sessions via HTTP API: session.list, session.form.list/reply, event.subscribe
- [ ] Launch GSD workflows and verify launched steps

### Out of Scope
- Rewriting GSD phases or reimplementing GSD — OpenCode/GSD remains execution engine
- Bypassing OpenCode's permission/consent system
- Pure-API session launch for subagent-heavy workflows (REST hang bug #6573) — launch via herdr instead

## Context
- OpenCode runs a shared local background service (`opencode serve`), HTTP API under `/api` prefix, Basic auth (username `opencode`, password read from `~/.config/opencode/service.json` at runtime — never hardcoded)
- OpenCode v2.4.3, empirically validated API contract (2026-12-04)
- Transport — split: **launch via herdr CLI (TUI)** (API-launched sessions hang on subagent spawn, bug #6573), **pilot via HTTP direct** (`session.list`, `session.form.list/reply`, `event.subscribe`)
- Ask-user flow: session.form.list → reason via OpenViking + active projects → session.form.reply `{answer: {field_key: value}}`
- GSD piloting: slash commands are never sent as prompt text; launch via herdr and pilot via API. `session.command` is only for basic one-shot calls

## Constraints
- **Transport**: launch via herdr CLI (TUI); pilot via HTTP direct; never tmux
- **Auth**: password never hardcoded; runtime read from service.json
- **Model delegation**: sequential (per IDEA.md pre-init rule), fine granularity per task
- **Testing**: real tests against the actual local installation, in throwaway dir or Docker if isolation demands it

## Key Decisions
| Decision | Rationale | Outcome |
|----------|-----------|---------|
| Python plugin for Hermes Agent (brownfield-light skeleton) | Mirrors hermes-opencode-plugin pattern | — Pending |
| Launch via herdr CLI (TUI), pilot via HTTP direct | API-launched sessions hang on subagent spawn (#6573); TUI unaffected | — Pending |
| Hermes = launch/verify/delegate; OpenCode+GSD = execution engine | Keeps GSD internals intact | — Pending |
| Test against real local installation | No fake/mock path for core flows | — Pending |
| Sequential delegation | IDEA.md pre-init rule | — Pending |

## Evolution
This document evolves at phase transitions and milestone boundaries.

---
*Last updated: 2026-12-05 after transport decision (launch via herdr TUI, pilot via API)*
