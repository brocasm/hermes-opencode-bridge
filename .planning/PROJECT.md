# hermes-opencode-bridge

## What This Is
A Python plugin for Hermes Agent that lets Hermes orchestrate OpenCode finely as an external orchestrator: launch new sessions/agents via herdr CLI (TUI mode) and pilot them via HTTP API — list sessions, answer "ask user" questions via OpenViking-guided reasoning, and pilot GSD workflows (launch, verify step launched, delegate a new session if needed).

## Core Value
Hermes orchestrates OpenCode sessions and GSD workflows end-to-end without manual intervention, escalating to the user with sourced recommendations only when confidence is low.

## Current Milestone: v1.1 Session Wake & Resume

**Goal:** Hermes wakes automatically when subscribed OpenCode events fire on watched sessions, and can resume an existing OpenCode session inside a herdr tab by session ID.

**Target features:**
- Generic OpenCode event subscription/watch/wake-up per session (beyond the one-shot `subscribe_events` poll and the done/blocked-only `watch_session`)
- Wake-delivery contract (agreed 2026-12-06, Kirosbr — locked): notify-on-complete primary; explicit re-arm instruction (`next_action: re-arm watch_session(...)`); bounded loop watcher across blocked→done; supervisor re-arm or gateway-side push for multi-wake
- Resume HERDR OpenCode session by session ID (relaunch in a herdr tab with the right resume params); API-native mode unchanged (prompt into existing session)

## Requirements

### Validated
- ✓ List OpenCode sessions and detect active/pending questions — v1.0 (phases 2–3, SESS-01/02)
- ✓ Read and answer/escalate ask-user questions via OpenViking reasoning — v1.0 (phase 4, SESS-03)
- ✓ Launch new OpenCode sessions/agents via herdr (CLI/TUI) with chosen agent/model/reasoning effort — v1.0 (phase 6, LAUNCH-01)
- ✓ Pilot launched sessions via HTTP API: session.list, session.form.list/reply, event.subscribe — v1.0 (phases 5, 7, SESS-04)
- ✓ Launch GSD workflows and verify launched steps; delegate a new session if stuck — v1.0 (phase 7, LAUNCH-02/03/04)

### Active
- [ ] Subscribe to OpenCode events per session and wake Hermes when a subscribed event fires (generic watch system beyond done/blocked terminal wake)
- [ ] Wake delivery follows the agreed contract: notify-on-complete primary, explicit re-arm instruction, bounded loop watcher across blocked→done
- [ ] Resume an existing OpenCode session in a herdr tab by session ID (HERDR mode); API-native mode unchanged

- [ ] Prevent throwaway wrapper scripts: one generic dispatcher (`tools.py call <tool> --json ...`) + skill/README guardrail (no per-call scratch scripts; use Hermes tool or generic entrypoint)

### Out of Scope
- Rewriting GSD phases or reimplementing GSD — OpenCode/GSD remains execution engine
- Bypassing OpenCode's permission/consent system
- Pure-API session launch for subagent-heavy workflows (REST hang bug #6573) — launch via herdr instead
- `hermes chat` CLI injection as a wake-delivery path — `-s` is --skills, resume is `-r/--resume`, and CLI on a gateway-served session risks dual-runner collisions (decision 2026-12-06, Kirosbr)

## Context
- OpenCode runs a shared local background service (`opencode serve`), HTTP API under `/api` prefix, Basic auth (username `opencode`, password read from `~/.config/opencode/service.json` at runtime — never hardcoded)
- OpenCode v2.4.3, empirically validated API contract (2026-12-04)
- Transport — split: **launch via herdr CLI (TUI)** (API-launched sessions hang on subagent spawn, bug #6573), **pilot via HTTP direct** (`session.list`, `session.form.list/reply`, `event.subscribe`)
- Ask-user flow: session.form.list → reason via OpenViking + active projects → session.form.reply `{answer: {field_key: value}}`
- GSD piloting: slash commands are never sent as prompt text; launch via herdr and pilot via API. `session.command` is only for basic one-shot calls
- Wake model (current): detached Python watcher (`plugin/watcher.py`, `tools.py watch`) consumes the SSE stream, wakes via gateway notify-on-complete on terminal `done`/`blocked` only; `subscribe_events` is a one-shot poll. v1.1 generalizes this (see todos 2026-12-06)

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
| Wake delivery via gateway notify-on-complete only; no `hermes chat` CLI injection | `-s`=--skills, resume=`-r/--resume`; dual-runner collision risk on gateway-served sessions (Kirosbr, 2026-12-06) | — Pending |

## Evolution

This document evolves at phase transitions and milestone boundaries.

**After each phase transition** (via `/gsd-transition`):
1. Requirements invalidated? → Move to Out of Scope with reason
2. Requirements validated? → Move to Validated with phase reference
3. New requirements emerged? → Add to Active
4. Decisions to log? → Add to Key Decisions
5. "What This Is" still accurate? → Update if drifted

**After each milestone** (via `/gsd-complete-milestone`):
1. Full review of all sections
2. Core Value check — still the right priority?
3. Audit Out of Scope — reasons still valid?
4. Update Context with current state

---
*Last updated: 2026-12-06 after v1.1 milestone start (Session Wake & Resume)*
