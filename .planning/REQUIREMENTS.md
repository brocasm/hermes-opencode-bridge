# Requirements — hermes-opencode-bridge

**Project:** hermes-opencode-bridge
**Defined:** 2026-12-05
**Mode:** MVP (vertical slices)

## v1 Requirements

### Plugin foundation
- [x] **FOUND-01**: Plugin installs via `plugin.yaml` manifest and registers tools/hooks via `register(ctx)` under `~/.hermes/plugins/hermes-opencode-bridge/`
- [x] **FOUND-02**: Runtime config loading from `~/.config/opencode/service.json` (username/password) — never hardcoded
- [x] **FOUND-03**: HTTP client (httpx) with Basic auth against `opencode serve` under `/api` prefix

### Session piloting
- [x] **SESS-01**: List OpenCode sessions via `GET /api/session` and report agent/model/outcome
- [x] **SESS-02**: Detect pending ask-user questions via `session.form.list`
- [x] **SESS-03**: Answer/escalate ask-user questions: reason via OpenViking + active projects, reply via `session.form.reply` `{answer: {field_key: value}}`, escalate to user with sourced recommendation when confidence low
- [x] **SESS-04**: Pilot launched sessions via `event.subscribe` (SSE) — observe session.created/status/idle/execution events

### Launch & GSD piloting
- [x] **LAUNCH-01**: Launch new OpenCode sessions/agents via herdr CLI (TUI) — not pure REST API (bug #6573)
- [x] **LAUNCH-02**: Launch GSD workflows (e.g. `gsd-*` commands) via herdr-launched session; never send slash commands as prompt text
- [x] **LAUNCH-03**: Verify the expected step actually launched (session.outcome / events / explicit state)
- [x] **LAUNCH-04**: If an expected step is missing/stuck, delegate a new OpenCode session via herdr

### Testing
- [x] **TEST-01**: Real tests against the actual local installation (throwaway dir or container), not mocks for core flows — **live-verified 2026-12-05** (quick 261205): herdr launch + `list_sessions` against the real installation; offline suite 64 passed / 8 skipped
- [x] **TEST-02**: Smoke test: launch a session, list sessions, detect+reply to a form — **live-verified 2026-12-05** (quick 261205): pending form from the real `question` tool detected and reply accepted end-to-end

## v2 Requirements

- Daemon/watch mode for continuous monitoring
- Fine-grained GSD phase control (beyond launch/verify/delegate)

## Out of Scope

- Rewriting GSD phases or reimplementing GSD — OpenCode/GSD remains the execution engine
- Bypassing OpenCode's permission/consent system
- tmux-based transport
- Pure-API session launch for subagent-heavy workflows (REST hang bug #6573)

## Traceability

| Requirement | Phase | Status |
|-------------|-------|--------|
| FOUND-01 | Phase 1 | Complete |
| FOUND-02 | Phase 1 | Complete |
| FOUND-03 | Phase 1 | Complete |
| SESS-01 | Phase 2 | Complete |
| SESS-02 | Phase 3 | Complete |
| SESS-03 | Phase 4 | Complete |
| SESS-04 | Phase 5 | Complete |
| LAUNCH-01 | Phase 6 | Complete |
| LAUNCH-02 | Phase 7 | Complete |
| LAUNCH-03 | Phase 7 | Complete |
| LAUNCH-04 | Phase 7 | Complete |
| TEST-01 | Phase 8 | Complete (live-verified 2026-12-05, quick 261205) |
| TEST-02 | Phase 8 | Complete (live-verified 2026-12-05, quick 261205) |
