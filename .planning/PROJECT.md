# hermes-opencode-bridge

## What This Is
A Python plugin for Hermes Agent that lets Hermes orchestrate OpenCode finely as an external orchestrator without tmux/herdr panes: list OpenCode sessions, answer "ask user" questions via OpenViking-guided reasoning, start new sessions, and pilot GSD workflows (launch, verify step launched, delegate a new session if needed).

## Core Value
Hermes orchestrates OpenCode sessions and GSD workflows end-to-end without manual intervention, escalating to the user with sourced recommendations only when confidence is low.

## Requirements

### Validated
(None yet — ship to validate)

### Active
- [ ] List OpenCode sessions and detect active/pending questions
- [ ] Read and answer/escalate ask-user questions via OpenViking reasoning
- [ ] Start new OpenCode sessions with chosen agent/model/reasoning effort
- [ ] Launch GSD workflows via session.command and verify launched steps

### Out of Scope
- Rewriting GSD phases or reimplementing GSD — OpenCode/GSD remains execution engine
- Bypassing OpenCode's permission/consent system
- tmux/herdr panes

## Context
- OpenCode runs a shared local background service (`opencode serve`), HTTP API under `/api` prefix, Basic auth (username `opencode`, password read from `~/.config/opencode/service.json` at runtime — never hardcoded)
- OpenCode v2.4.3, empirically validated API contract (2026-12-04)
- Transport: HTTP direct to service (CLI subprocess as fallback for simple one-shot calls, herdr/Linux last resort)
- Ask-user flow: session.form.list → reason via OpenViking + active projects → session.form.reply `{answer: {field_key: value}}`
- GSD piloting: session.command with `{name, text}` — never send slash commands as prompt text

## Constraints
- **Transport**: HTTP direct only; never tmux
- **Auth**: password never hardcoded; runtime read from service.json
- **Model delegation**: sequential (per IDEA.md pre-init rule), fine granularity per task
- **Testing**: real tests against the actual local installation, in throwaway dir or Docker if isolation demands it

## Key Decisions
| Decision | Rationale | Outcome |
|----------|-----------|---------|
| Python plugin for Hermes Agent (brownfield-light skeleton) | Mirrors hermes-opencode-plugin pattern | — Pending |
| HTTP direct transport | No tmux/herdr; validated API | — Pending |
| Hermes = launch/verify/delegate; OpenCode+GSD = execution engine | Keeps GSD internals intact | — Pending |
| Test against real local installation | No fake/mock path for core flows | — Pending |
| Sequential delegation | IDEA.md pre-init rule | — Pending |

## Evolution
This document evolves at phase transitions and milestone boundaries.

---
*Last updated: 2026-12-04 after initialization*
