# Phase 8: Real Tests & Smoke — Context

## Auto-answered (autonomous run)
- Infra/test phase.
- Deliverable: a smoke test that launches a session, lists sessions, and detects+replies to a form end-to-end against the real local installation; tests run against the actual local OpenCode installation (throwaway dir or container if isolation demands it), not mocks for core flows.
- Runtime config from ~/.config/opencode/service.json — never hardcode.
- Plugin source at ~/.hermes/plugins/hermes-opencode-bridge/; tests at tests/test_smoke_e2e.py.
- MVP tracer-first; opt-in live smoke. Offline path must still pass (skipped live).
