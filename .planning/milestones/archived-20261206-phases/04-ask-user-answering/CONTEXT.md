# Phase 4: Ask-User Answering — Context

## Auto-answered (autonomous run)
- Infra/API phase — no UI.
- Deliverable: `answer_form(session_id, form_id, answers)` tool registered via register(ctx); reasoning via OpenViking-guided search (sourced recommendation); low-confidence escalation path (do NOT auto-answer; return recommendation + escalation flag).
- Runtime config from ~/.config/opencode/service.json — never hardcode creds.
- Plugin source at ~/.hermes/plugins/hermes-opencode-bridge/; tests in tests/test_answer_form.py.
- MVP tracer-first; TDD; live smoke opt-in.
