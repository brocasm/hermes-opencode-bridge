# Requirements — hermes-opencode-bridge

**Project:** hermes-opencode-bridge
**Defined:** 2026-12-05
**Mode:** MVP (vertical slices)

## v1 Requirements

### Plugin foundation
- [ ] **FOUND-01**: Plugin installs via `plugin.yaml` manifest and registers tools/hooks via `register(ctx)` under `~/.hermes/plugins/hermes-opencode-bridge/`
- [ ] **FOUND-02**: Runtime config loading from `~/.config/opencode/service.json` (username/password) — never hardcoded
- [ ] **FOUND-03**: HTTP client (httpx) with Basic auth against `opencode serve` under `/api` prefix

### Session piloting
- [ ] **SESS-01**: List OpenCode sessions via `GET /api/session` and report agent/model/outcome
- [ ] **SESS-02**: Detect pending ask-user questions via `session.form.list`
- [ ] **SESS-03**: Answer/escalate ask-user questions: reason via OpenViking + active projects, reply via `session.form.reply` `{answer: {field_key: value}}`, escalate to user with sourced recommendation when confidence low
- [ ] **SESS-04**: Pilot launched sessions via `event.subscribe` (SSE) — observe session.created/status/idle/execution events

### Launch & GSD piloting
- [ ] **LAUNCH-01**: Launch new OpenCode sessions/agents via herdr CLI (TUI) — not pure REST API (bug #6573)
- [ ] **LAUNCH-02**: Launch GSD workflows (e.g. `gsd-*` commands) via herdr-launched session; never send slash commands as prompt text
- [ ] **LAUNCH-03**: Verify the expected step actually launched (session.outcome / events / explicit state)
- [ ] **LAUNCH-04**: If an expected step is missing/stuck, delegate a new OpenCode session via herdr

### Testing
- [ ] **TEST-01**: Real tests against the actual local installation (throwaway dir or container), not mocks for core flows
- [ ] **TEST-02**: Smoke test: launch a session, list sessions, detect+reply to a form

## v2 Requirements

- Daemon/watch mode for continuous monitoring
- Fine-grained GSD phase control (beyond launch/verify/delegate)

## Out of Scope

- Rewriting GSD phases or reimplementing GSD — OpenCode/GSD remains the execution engine
- Bypassing OpenCode's permission/consent system
- tmux-based transport
- Pure-API session launch for subagent-heavy workflows (REST hang bug #6573)

## Traceability

<!-- Filled by roadmapper -->
