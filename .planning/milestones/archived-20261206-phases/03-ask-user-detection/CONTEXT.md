# Phase 3: Ask-User Detection — Context

## Auto-answered context (autonomous run)
- Infra/HTTP-API phase — no UI, no UX, no user interaction needed.
- Follow Phase 2 pattern: minimal infra CONTEXT, no UI-SPEC, no human checkpoint.
- Deliverable: `list_pending_forms(session_id)` tool registered via register(ctx), + unit tests (MockTransport) + opt-in live smoke (HERMES_OPENCODE_LIVE=1).
- Credentials never hardcoded; runtime config from ~/.config/opencode/service.json.
- Plugin source lives at ~/.hermes/plugins/hermes-opencode-bridge/; tests committed to repo.
