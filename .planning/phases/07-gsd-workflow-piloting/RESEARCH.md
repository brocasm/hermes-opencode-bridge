# Phase 7: GSD Workflow Piloting — Research

**Researched:** 2026-12-05
**Domain:** Orchestration of herdr-launched OpenCode sessions (GSD workflows): verify step launched + delegate when stuck
**Confidence:** HIGH (patterns mirror Phases 5/6; verified against installed plugin code)

<user_constraints>
## User Constraints (from CONTEXT.md)

### Auto-answered context (autonomous run)
- Infra/API phase.
- Deliverable: tools to pilot GSD workflows launched via Phase 6 herdr-launched sessions: (a) verify step launched (check session state/outcome via list_sessions / events), (b) delegate a new session via herdr if stuck.
- Runtime config from ~/.config/opencode/service.json — never hardcode.
- Plugin source at ~/.hermes/plugins/hermes-opencode-bridge/; tests at tests/test_pilot_workflow.py.
- MVP tracer-first; TDD; live smoke opt-in.

### Deferred Ideas (OUT OF SCOPE)
- (none)
</user_constraints>

## Summary

Phase 7 adds `pilot_workflow(session_id / agent_name, expected_step, timeout)` and (optionally) a delegate path. The pilot tool takes a Phase 6-launched session (identified by herdr agent_id or opencode session_id), calls `list_sessions` + `subscribe_events` to verify the expected step actually launched (e.g. the session reaches `busy`/`succeeded`/`failed` status or the expected event fires), and returns a structured verdict. If the step is missing or stuck (timeout window elapses with no matching terminal event / no session found / no busy→idle transition), the orchestrator delegates a new OpenCode session via Phase 6 `launch_session`. GSD workflows are passed as plain prompt text (e.g. `"Run gsd-plan-phase --phase 7"` equivalents), NEVER as literal slash commands in the prompt text — the orchestrator passes the workflow as a prompt message; the agent interprets intent.

**Primary recommendation:** Add `pilot_workflow` tool to tools.py that composes existing `list_sessions` + `subscribe_events` primitives; return `{status: launched|stuck|error, session_id, events, outcome}`. A separate small `delegate_session` handler (or reuse of launch_session) spawns the replacement.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Tool registration | Hermes plugin host | — | register(ctx) |
| Workflow launch (prompt text) | Plugin (subprocess via herdr) | herdr/opencode | Phase 6 launch_session |
| Step verification | Plugin (HTTP compose) | opencode serve | reuse Phase 2/5 |
| Stuck detection | Plugin | — | wall-clock deadline + event filter |
| Delegation | Plugin (subprocess) | herdr | reuse Phase 6 launch_session |

## Standard Stack

| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| stdlib subprocess | — | herdr CLI invocation | already used in Phase 6 |
| httpx | 0.28.x (existing) | session list + SSE subscribe | reuse Phase 5 |
| pydantic | 2.x (existing) | event/session envelopes | reuse |
| pytest | 8.x (existing) | tests | existing suite |

No new packages.

## Package Legitimacy Audit

No new external packages.

## Architecture Patterns

### Pilot flow
1. Input: `session_id` (or agent_name resolved to session_id via `list_sessions`/herdr agent list), `expected_step` (string, e.g. "verify step launched"), `timeout_seconds` (default 30).
2. Call `list_sessions()` → find session by id → check `outcome`/state.
3. Call `subscribe_events(session_id, max_wait_seconds=timeout)` → collect `session.status` / `session.execution.succeeded` / `failed` / `interrupted` events.
4. Verdict:
   - `launched` — session exists AND (terminal execution event seen OR expected event type seen).
   - `stuck` — no terminal event before deadline AND no busy→idle transition.
   - `error` — session not found / transport error.
5. On `stuck`, orchestrator decides to delegate: call `launch_session(agent_name=<new>, agent_args=[...], model=..., reasoning_effort=...)` with the new prompt/workflow as agent_args, return new session id.

### GSD workflow launch (LAUNCH-02)
- Workflow text is passed as agent_args / prompt message, not slash command. Example: `agent_args=["--prompt", "Run GSD plan-phase for phase 7"]` (exact opencode flag NOT verified this session — pass through as opaque agent_args; do not hardcode flags).
- Never send `/gsd-plan-phase` literally as the prompt text. The Phase 6 tool already supports passthrough `agent_args`; Phase 7 reuses this.

### Stuck detection
- Use Phase 5's `subscribe_events` with a deadline; check for terminal events (`session.execution.succeeded` / `failed` / `interrupted`) and for `session.status` transitions.
- "Expected step launched": for GSD piloting, the expected step is "the agent is alive and processed the workflow command" — best proxy is `session.status` showing `busy` then transition, or any durable event for the session. Idle/done is NOT proof of job completion (Phase 6 pitfall).

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Session state check | hand-rolled polling | `list_sessions` + `subscribe_events` (existing) | reuses Phase 2/5 code |
| New session spawn | new herdr invocation | Phase 6 `launch_session` | reuse tested path |
| Stuck detection | custom timeout/poll loop | bounded `subscribe_events` deadline | reuse Phase 5 |

## Common Pitfalls
1. **Verifying only at launch-time**: launch returns once agent is ready; actual step completion takes time — must subscribe/poll for terminal state.
2. **Idle ≠ done**: `session.status.idle` means ready for input, not job complete — do not treat as proof of success.
3. **Slash-command prompt leakage**: passing `/gsd-...` in the prompt text violates LAUNCH-02; workflow must be plain-text prompt.
4. **Filtering events by wrong key**: filter on `data.sessionID`, not top-level; `server.connected` has no sessionID.
5. **Event stream hangs**: must bound with max_events + wall-clock deadline (Phase 5 pattern).
6. **Delegation storm**: delegating a new session for every stuck signal can loop — require explicit orchestrator decision and surface the verdict to the caller.
7. **Session id vs agent name**: herdr agent names (`^[a-z][a-z0-9_-]{0,31}$`) differ from opencode session ids; resolve one to the other (herdr agent list → session via list_sessions).
8. **Session not found**: list_sessions may show empty fleet; do not assume a prior launch succeeded — return structured error.

## Code Examples

```python
def pilot_workflow(params=None, **kwargs):
    params = params or {}
    session_id = params.get("session_id") or kwargs.get("session_id")
    timeout = float(params.get("timeout_seconds", 30.0))
    events_raw = json.loads(subscribe_events({"session_id": session_id,
                                              "max_wait_seconds": timeout,
                                              "event_types": ["session.status",
                                                                "session.execution.succeeded",
                                                                "session.execution.failed",
                                                                "session.execution.interrupted"]}))
    sessions = json.loads(list_sessions())
    match = next((s for s in sessions.get("sessions", []) if s.get("id") == session_id), None)
    terminal = [e for e in events_raw.get("events", []) if e.get("type","").startswith("session.execution.")]
    if not match and not terminal:
        return json.dumps({"status": "error", "detail": "session not found"})
    status = "launched" if terminal or (events_raw.get("count",0) > 0) else "stuck"
    return json.dumps({"status": status, "session_id": session_id,
                       "terminal_events": terminal, "events": events_raw.get("events", [])})
```

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| herdr CLI | launch/delegate | ✓ (in PATH) | — | — |
| HERDR_ENV=1 | launch | ✗ in this shell | — | runtime check |
| opencode serve | list_sessions/subscribe | assumed | — | structured error |

## Validation Architecture

| Test Type | Command |
|-----------|---------|
| Unit (monkeypatch launch_session + list_sessions + subscribe_events) | `pytest tests/test_pilot_workflow.py -x` |

**Test map:**
- LAUNCH-02: workflow passed as plain prompt arg (agent_args passthrough) — unit test asserts launch called with workflow text in agent_args (not slash command)
- LAUNCH-03: pilot_workflow returns `launched` on terminal event; `stuck` on timeout — unit tests with canned events
- LAUNCH-04: on stuck, delegation calls launch_session with new agent_name + workflow prompt — unit test with monkeypatched launch_session

### Wave 0 Gaps
- tests/test_pilot_workflow.py — covers LAUNCH-02/03/04

## Security Domain

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V5 Input Validation | yes | validate session_id/agent_name regex, timeout bounds |
| V2 Auth | — | runtime service.json (Phase 1) |

## Sources
- Phase 5/6 RESEARCH.md and tools.py (verified this session)

## Metadata
**Confidence breakdown:**
- Patterns: HIGH — mirrors Phase 5/6 verified patterns
- OpenCode launch flags: LOW — passthrough, do not hardcode
**Research date:** 2026-12-05
**Valid until:** 30 days
