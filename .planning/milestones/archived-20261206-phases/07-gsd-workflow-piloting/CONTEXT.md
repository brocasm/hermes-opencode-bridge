# Phase 7: GSD Workflow Piloting — Context

## Auto-answered (autonomous run)
- Infra/API phase.
- Deliverable: tools to pilot GSD workflows launched via Phase 6 herdr-launched sessions: (a) verify step launched (check session state/outcome via list_sessions / events), (b) delegate a new session via herdr if stuck.
- Runtime config from ~/.config/opencode/service.json — never hardcode.
- Plugin source at ~/.hermes/plugins/hermes-opencode-bridge/; tests at tests/test_pilot_workflow.py.
- MVP tracer-first; TDD; live smoke opt-in.
