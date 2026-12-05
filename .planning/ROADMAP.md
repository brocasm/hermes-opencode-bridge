# Roadmap: hermes-opencode-bridge

## Overview

A Python plugin for Hermes Agent that lets Hermes orchestrate OpenCode sessions and GSD workflows end-to-end: launch sessions via herdr CLI (TUI), pilot them via HTTP API (list sessions, detect/answer ask-user questions, subscribe to events), verify GSD steps launched, and delegate new sessions when stuck. Vertical slices, fine granularity (8-12 phases), MVP mode.

## Phases

- [x] **Phase 1: Plugin Foundation** - plugin.yaml manifest, config loading from service.json, httpx Basic-auth client (completed 2026-12-05)
- [x] **Phase 2: Session Listing** - List OpenCode sessions via HTTP API and report agent/model/outcome (completed 2026-12-05)
- [x] **Phase 3: Ask-User Detection** - Detect pending ask-user questions via session.form.list (completed 2026-12-05)
- [x] **Phase 4: Ask-User Answering** - OpenViking-guided reasoning + session.form.reply, with escalation (completed 2026-12-05)
- [x] **Phase 5: Event Subscription** - Pilot launched sessions via event.subscribe (SSE) (completed 2026-12-05)
- [x] **Phase 6: Launch via herdr** - Launch new OpenCode sessions/agents via herdr CLI (TUI) (completed 2026-12-05)
- [x] **Phase 7: GSD Workflow Piloting** - Launch GSD workflows, verify step launched, delegate if stuck (completed 2026-12-05)
- [x] **Phase 8: Real Tests & Smoke** - Real tests against local installation + smoke test launch/list/form-reply (completed 2026-12-05)

## Phase Details

### Phase 1: Plugin Foundation
**Mode:** mvp
**Goal**: Hermes can install and register the plugin with a working, credential-safe HTTP client against opencode serve.
**Depends on**: Nothing (first phase)
**Requirements**: FOUND-01, FOUND-02, FOUND-03
**Success Criteria** (what must be TRUE):
  1. Plugin installs via `plugin.yaml` manifest under `~/.hermes/plugins/hermes-opencode-bridge/` and registers tools/hooks via `register(ctx)`
  2. Runtime config loads username/password from `~/.config/opencode/service.json` — no credentials hardcoded
  3. httpx Basic-auth client can reach `opencode serve` under `/api` prefix
**Plans**: TBD

### Phase 2: Session Listing
**Mode:** mvp
**Goal**: Hermes can see the live fleet of OpenCode sessions.
**Depends on**: Phase 1
**Requirements**: SESS-01
**Success Criteria** (what must be TRUE):
  1. `list_sessions` returns sessions from `GET /api/session` with agent/model/outcome reported per session
  2. Empty fleet returns a clear empty-state result
**Plans**: TBD

### Phase 3: Ask-User Detection
**Mode:** mvp
**Goal**: Hermes can detect pending ask-user questions for a session.
**Depends on**: Phase 1
**Requirements**: SESS-02
**Success Criteria** (what must be TRUE):
  1. `list_pending_forms` returns pending ask-user questions via `session.form.list` for a given session
  2. A session with no pending questions reports zero forms
**Plans**: 1/1 plans complete

Plans:
- [x] 03-01-PLAN.md — list_pending_forms tool + tests + live smoke

### Phase 4: Ask-User Answering
**Mode:** mvp
**Goal**: Hermes can answer ask-user questions with sourced reasoning and escalate when confidence is low.
**Depends on**: Phase 3
**Requirements**: SESS-03
**Success Criteria** (what must be TRUE):
  1. Pending question is answered via `session.form.reply` with `{answer: {field_key: value}}` body
  2. Reasoning is grounded in OpenViking + active projects (sourced recommendation)
  3. Low-confidence questions escalate to the user with the sourced recommendation instead of auto-answering
**Plans**: TBD

### Phase 5: Event Subscription
**Mode:** mvp
**Goal**: Hermes can observe a session's lifecycle via SSE events.
**Depends on**: Phase 2
**Requirements**: SESS-04
**Success Criteria** (what must be TRUE):
  1. `subscribe_events` consumes `event.subscribe` SSE stream
  2. Hermes sees session.created/status/idle/execution events for a launched session
**Plans**: TBD

### Phase 6: Launch via herdr
**Mode:** mvp
**Goal**: Hermes can launch a new OpenCode session/agent via herdr CLI (TUI), not pure REST API.
**Depends on**: Phase 1
**Requirements**: LAUNCH-01
**Success Criteria** (what must be TRUE):
  1. Launch tool spawns an OpenCode session via `herdr` CLI specifying agent/model/reasoning effort
  2. Launched session is reachable — session appears via `session.list`
**Plans**: 1/1 plans complete

Plans:
- [x] 06-01-PLAN.md — launch_session tool + schema + herdr subprocess + tests + README/smoke

### Phase 7: GSD Workflow Piloting
**Mode:** mvp
**Goal**: Hermes can launch a GSD workflow, verify it launched, and delegate a new session if stuck.
**Depends on**: Phase 6, Phase 5
**Requirements**: LAUNCH-02, LAUNCH-03, LAUNCH-04
**Success Criteria** (what must be TRUE):
  1. A GSD workflow is launched via herdr-launched session without sending slash commands as prompt text
  2. Hermes verifies the expected step actually launched (session.outcome / events / state)
  3. If the expected step is missing/stuck, Hermes delegates a new OpenCode session via herdr
**Plans**: TBD

### Phase 8: Real Tests & Smoke
**Mode:** mvp
**Goal**: The plugin is verified against the real local installation.
**Depends on**: Phase 7
**Requirements**: TEST-01, TEST-02
**Success Criteria** (what must be TRUE):
  1. Test suite runs against the actual local OpenCode installation (throwaway dir or container), not mocks for core flows
  2. Smoke test launches a session, lists sessions, and detects+replies to a form end-to-end
**Plans**: 1/1 plans complete
- [x] 08-01-PLAN.md — opt-in smoke e2e test + offline-green suite + README/markers

## Progress

| Phase | Plans Complete | Status | Completed |
|-------|----------------|--------|-----------|
| 1. Plugin Foundation | 1/1 | Complete    | 2026-12-05 |
| 2. Session Listing | 1/1 | Complete    | 2026-12-05 |
| 3. Ask-User Detection | 1/1 | Complete    | 2026-12-05 |
| 4. Ask-User Answering | 1/1 | Complete    | 2026-12-05 |
| 5. Event Subscription | 1/1 | Complete    | 2026-12-05 |
| 6. Launch via herdr | 1/1 | Complete    | 2026-12-05 |
| 7. GSD Workflow Piloting | 1/1 | Complete    | 2026-12-05 |
| 8. Real Tests & Smoke | 1/1 | Complete    | 2026-12-05 |
