# Phase 5: Event Subscription — Research

**Researched:** 2026-12-05
**Domain:** OpenCode HTTP API — SSE event stream subscription
**Confidence:** HIGH (endpoint/event shapes verified via Context7 /anomalyco/opencode)

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions / Auto-answered context (autonomous run)
- Infra/API phase — no UI.
- Deliverable: `subscribe_events(session_id)` tool registered via register(ctx) consuming OpenCode's event.subscribe SSE stream; Hermes sees session.created/status/idle/execution events.
- Runtime config from ~/.config/opencode/service.json — never hardcode.
- Plugin source at ~/.hermes/plugins/hermes-opencode-bridge/; tests at tests/test_subscribe_events.py.
- MVP tracer-first; TDD; live smoke opt-in.

### Deferred Ideas (OUT OF SCOPE)
- (none)
</user_constraints>

## Summary

Phase 5 adds `subscribe_events(session_id)` which opens the SSE stream at `GET /api/event` (event.subscribe), parses `data: {json}\n\n` frames, filters for events matching the session, and returns them as a bounded JSON payload. The stream is long-lived and must never hang the plugin call — the handler must read a bounded number of events (or a bounded wall-clock window) then return what it received.

**Primary recommendation:** Add an SSE consumer in tools.py using httpx stream + manual SSE parse, bounded by max_events and max_wait_seconds, with MockTransport unit tests (not live) and opt-in live smoke.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Tool registration | Hermes plugin host | — | register(ctx) |
| GET /api/event SSE transport | Plugin (httpx) | opencode serve | HTTP direct |
| SSE frame parsing | Plugin | — | tolerant parse |
| Event filtering | Plugin | — | by session_id |

## Standard Stack

| Library | Version | Purpose |
|---------|---------|---------|
| httpx | 0.28.x (already installed) | SSE stream via `client.stream("GET", ...)` with iter_lines / iter_text |
| pydantic | 2.x (already installed) | Optional event envelope validation |

No new packages.

## Package Legitimacy Audit

No new external packages.

## Architecture Patterns

### Endpoint (verified via Context7 /anomalyco/opencode)
- Route: `GET /api/event`
- Method: GET
- Success: `text/event-stream` (SSE), content `data: <json>\n\n` frames
- Headers: `Cache-Control: no-cache, no-transform`, `X-Accel-Buffering: no`, `X-Content-Type-Options: nosniff`
- First frame: `server.connected` (`data: {"id":...,"type":"server.connected","data":{"stream":<id>}}`)
- Heartbeat: `: heartbeat` comment line every 15 seconds
- Volatile by contract: "a slow consumer overflows and fails the stream, and events during disconnection are missed" — DO NOT block longer than necessary.
- Query param `types` (optional): filters event types (ctx.query.types).

### Event frame format
- `data: {"id": EventID, "type": <string>, "created": <number>, "data": <payload>}` (durable events also have `metadata?`, `durable?`, `location?`)
- Heartbeat comment lines start with `:` — skip.
- Blank line terminates a frame.

### Event types (verified via Context7)
- `session.created` — durable; `data` includes `sessionID`, `projectID`, `location`, `slug`, optional `title`, `parentID`, `agent`, `model`, `metadata`, `permissions`, `version`.
- `session.status` — ephemeral; `data: { sessionID, status: { type: "idle" } | { type: "busy" } | { type: "retry", attempt, message, next, action? } }`. No "waiting" status.
- `session.execution.succeeded` / `session.execution.failed` / `session.execution.interrupted` — durable; `data: { sessionID, ... }`; terminal events. The only idle outcome values: "succeeded" | "failed" | "interrupted".
- Legacy `session.idle` is deprecated, not emitted, only carries sessionID.
- `server.connected` — synthetic first frame, synthetic `data.stream`.
- Form events: `form.created` / `form.replied` / `form.cancelled` also streamed.

### Tool handler pattern (mirrors tools.py)
```python
def subscribe_events(params=None, **kwargs):
    params = params or {}
    session_id = params.get("session_id") or kwargs.get("session_id")
    max_events = int(params.get("max_events", 20))
    max_wait = float(params.get("max_wait_seconds", 5.0))
    if not session_id:
        return json.dumps({"status": "error", "detail": "session_id is required"})
    events = []
    try:
        with _client.build_client() as c:
            with c.stream("GET", "/event", timeout=max_wait) as resp:
                resp.raise_for_status()
                deadline = time.time() + max_wait
                for line in resp.iter_lines():
                    if len(events) >= max_events or time.time() >= deadline:
                        break
                    if not line or line.startswith(":"):
                        continue
                    if line.startswith("data: "):
                        try:
                            ev = json.loads(line[6:])
                        except Exception:
                            continue
                        # filter to session
                        data = ev.get("data", {})
                        if data.get("sessionID") == session_id:
                            events.append(ev)
    except httpx.HTTPError as e:
        return json.dumps({"status": "error", "detail": str(e), "events": events})
    return json.dumps({"status": "ok", "count": len(events), "events": events, "truncated": len(events) >= max_events})
```
Note: connect-level timeout on a long-lived stream must be short (the stream never ends); use a short connect timeout and a per-read/deadline bound instead. Default httpx client timeout in client.py (10.0) must NOT apply to the body read — pass per-request timeout or read with a deadline.

### Test strategy
- Unit tests: `tests/test_subscribe_events.py` with `httpx.MockTransport` feeding a canned SSE body (server.connected frame + a few session.created/session.status/execution frames + heartbeat comments + a discarded frame for a different session). Assert: parses N events, filters by session_id, skips heartbeats, returns truncated flag, error path on 4xx.
- Live smoke: `HERMES_OPENCODE_LIVE=1` opt-in; open stream, expect at least server.connected frame, then close cleanly.

## Don't Hand-Roll
| Problem | Don't Build | Use Instead |
|---------|-------------|-------------|
| SSE frame parsing | own line-splitting parser | iter_lines + `data:` prefix check (thin parse is fine; no SSE lib needed) |
| Streaming HTTP | own socket code | httpx stream context manager |

## Common Pitfalls
- **Long-lived stream hangs plugin call**: client timeout too long, no read deadline → handler hangs. Bound with max_events + wall-clock deadline, close promptly.
- **Connection drops**: stream may fail mid-read; return partial events with status ok + truncated, not an error.
- **Slow consumer overflow**: server disconnects if consumer is slow — keep read loop tight.
- **Filter mismatch**: events have sessionID inside data, not top-level; filter on data.sessionID. `server.connected` has no sessionID — skip.
- **Heartbeat noise**: lines starting with `:` must be skipped.
- **Timeout semantics**: httpx timeout covers whole request body read — set connect timeout short, rely on deadline loop; or use `timeout=None` for body and break via deadline.

## Code Examples

See handler pattern above.

## Assumptions Log

| # | Claim | Section | Risk |
|---|-------|---------|------|
| A1 | `types` query filter exists but untested in plugin | Architecture | Might not accept multiple values — verify live |
| A2 | Default `max_events=20`, `max_wait=5s` | Summary | Tunable per use; confirm in discussion |

## Open Questions
1. Should subscribe_events block until at least one event or return whatever it got? Recommend: return whatever it got (bounded read).
2. Should `types` query be passed to filter server-side? Recommend: pass `types=session.created,session.status,session.execution.succeeded,...` to reduce stream noise.

## Environment Availability
No new external dependencies — httpx + pydantic already installed. Phase 8 validates live.

## Validation Architecture

| Test Type | Command |
|-----------|---------|
| Unit (MockTransport) | `pytest tests/test_subscribe_events.py -x` |

## Security Domain
Low risk — read-only SSE subscription over already-authenticated local service; no input beyond session_id.

## Sources
- [CITED: github.com/anomalyco/opencode packages/server/src/handlers/event.ts, packages/server/src/event-feed.ts, packages/protocol/src/groups/event.ts] - route, framing, volatile-stream contract
- [CITED: packages/schema/src/session-event.ts, session-status-event.ts] - event shapes
