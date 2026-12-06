# Phase 6: Launch via herdr — Context

## Auto-answered (autonomous run)
- Infra/CLI phase.
- Deliverable: `launch_session` tool registered via register(ctx): spawns an OpenCode session/agent via `herdr` CLI (TUI mode) with agent/model/reasoning-effort params; launched session reachable via session.list.
- Runtime config from ~/.config/opencode/service.json — never hardcode.
- Plugin source at ~/.hermes/plugins/hermes-opencode-bridge/; tests at tests/test_launch_session.py.
- MVP tracer-first; TDD; live smoke opt-in.
