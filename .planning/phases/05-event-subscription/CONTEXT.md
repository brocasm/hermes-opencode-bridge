# Phase 5: Event Subscription — Context

## Auto-answered (autonomous run)
- Infra/API phase — no UI.
- Deliverable: `subscribe_events(session_id)` tool registered via register(ctx) consuming OpenCode's event.subscribe SSE stream; Hermes sees session.created/status/idle/execution events.
- Runtime config from ~/.config/opencode/service.json — never hardcode.
- Plugin source at ~/.hermes/plugins/hermes-opencode-bridge/; tests at tests/test_subscribe_events.py.
- MVP tracer-first; TDD; live smoke opt-in.
