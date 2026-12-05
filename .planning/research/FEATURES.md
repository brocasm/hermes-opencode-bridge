# Feature Landscape

**Domain:** Orchestrator plugin for local agent services (Hermes → OpenCode v2 over HTTP)
**Researched:** 2026-12-05

## Table Stakes

Features users expect. Missing = product feels incomplete.

| Feature | Why Expected | Complexity | Notes |
|---------|--------------|------------|-------|
| List OpenCode sessions + detect active/pending questions | Core orchestration; without it Hermes can't see the fleet | Low | `GET /api/session` + form.list polling |
| Answer/escalate ask-user questions | Human-in-the-loop; without it sessions block forever | Med | `session.form.list` → OpenViking reasoning → `session.form.reply` |
| Start new OpenCode sessions (agent/model/reasoning effort) | Core purpose — launch controlled work | Med | HTTP `POST /api/session` + agent/model config |
| Verify launched GSD workflows/steps | Trust: can't claim success without verification | Med | `session.command` + poll status |
| Runtime credential loading (service.json) | Never hardcode credentials | Low | Read `~/.config/opencode/service.json` at runtime |
| HTTP direct transport, no tmux | Specified constraint | Med | Basic auth, `/api` prefix |

## Differentiators

| Feature | Value Proposition | Complexity | Notes |
|---------|-------------------|------------|-------|
| OpenViking-guided reasoning for ask-user answers | Grounded answers with sources, not blind auto-replies | Med | Query active projects/memory; escalate only when low confidence |
| GSD workflow piloting (launch/verify/delegate-if-stuck) | End-to-end GSD monitoring without manual intervention | High | Multi-step state machine; delegate to new session if step fails |
| Decision recording/notes per project | Continuity across runs (OpenViking notes) | Low | Mirror hermes-opencode-plugin pattern |
| Health/stall detection on launched sessions | Catch silently blocked runs | Med | Timeouts, no-progress detection |

## Anti-Features

| Anti-Feature | Why Avoid | What to Do Instead |
|--------------|-----------|-------------------|
| tmux/herdr panes or screen scraping | Fragile, against constraints | HTTP direct |
| Reimplementing GSD internals | Duplicates execution engine | Pilot via session.command |
| Bypassing OpenCode permissions | Against constraints | Stay in API contract |
| Hardcoding passwords | Security | Runtime read from service.json |
| Synchronous wait-for-complete blocking | Freezes Hermes | Async dispatch + verify |
| Auto-answer questions without confidence check | Wrong answers worse than escalation | OpenViking-guided, escalate low confidence |

## Feature Dependencies

```
Auth/config load → List sessions → Detect pending questions → Answer/escalate
                                  → Start new session → Verify launched step → Delegate if stuck
GSD piloting → Start session → Verify step → (failure) → Delegate new session
OpenViking reasoning → Answer questions (requires question detected)
```

## MVP Recommendation

Prioritize:
1. Runtime auth/config loading
2. List sessions + detect pending questions
3. Answer/escalate ask-user questions (OpenViking reasoning)
4. Start new session with chosen agent/model/effort
5. GSD launch + verify (piloting)

Defer: stall/health detection, persistent notes, fancy dashboards.

## Sources

- GitHub: spojchil/codex-session-orchestrator, ralphkrauss/agent-orchestrator, Augani/agent-orchestrator, Techn0logic/opencode-session-agents, agnusdei1207/opencode-orchestrator, awslabs/cli-agent-orchestrator, haroon0x/dsh-orchestrator, evanstern/coda-orchestrator, Kanevry/session-orchestrator (2026)
- Confidence: MEDIUM (web survey, no Context7-verified docs)
