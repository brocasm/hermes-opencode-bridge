---
created: 2026-12-07T18:20:00Z
title: Gateway wake queue — SQLite wake_requests + single tracked relay process
area: tooling
severity: major
resolves_phase: 10
files:
  - plugin/store.py
  - plugin/tools.py
  - plugin/watcher.py
  - plugin/relay.py
  - dashboard/plugin_api.py
---

## Decision (2026-12-07, option A)

Wakes must survive the death of the process that produced them. Today the wake is tied to the
lifetime of the waiter (the gateway can only notify on exit of a process **it** launched), so a
dead waiter means a lost wake — and the installed v1.1 waiter also dies on quiet streams.

Chosen design (**A**): the SQLite store becomes a **wake queue**, and a single long-lived
**tracked relay process** per gateway instance consumes it.

```
wake_requests(id PK, target_session_id, reason, payload JSON,
              state queued|delivered|expired, created_at, delivered_at,
              attempts, UNIQUE(target_session_id, reason, state))
```

- **Producers** (watcher, `answer_form` post-reply, a desktop "notify me" action) insert a
  `queued` row, then may exit. The wake no longer depends on the producer staying alive.
- **Consumer**: `plugin/relay.py`, launched once as
  `terminal(background=True, notify=True)` — the only wake path verified to reach Hermes.
  It polls `wake_requests` every ~2 s; on a `queued` row it prints one JSON line
  (`{status:"wake", target_session_id, reason, payload}`), marks the row `delivered`, and
  exits 0 → the gateway notify-on-complete wakes the pilot session → the pilot re-arms the
  relay.
- **Dedupe/takeover**: `UNIQUE(target_session_id, reason, state)` plus "one relay per profile"
  (lock file + pid check). This is the Phase 10 concern that 09-02 explicitly defers here.
- **Expiry**: rows older than `timeout_ms` of their watch (or 24 h default) flip to `expired`
  so a stale wake cannot fire days later.

### Transport rule: the relay polls REST, never SSE (learned live 2026-12-07)

Measured on the installed v1.1: `SSE_READ_TIMEOUT_S = 10` versus the server's 15 s heartbeat
means every quiet stretch raises a read timeout, and `MAX_CONSECUTIVE_ERRORS = 15` turns that
into exit 3 after ~150 s — reproduced three times, including during an active execution
(`proc_1a7b4b7f2c06` died while the session was `working`). The phase 9 fix repairs the
watcher, but the relay must not inherit the same fragility: it polls `GET /session/{id}` and
`GET /session/{id}/form` on an interval and derives done/blocked itself. An SSE stream may
later be added as an accelerator only, with REST polling as the source of truth.

Verified workaround while v1.1 is unfixed: `herdr agent wait <agent> --until done --until
blocked --timeout <ms>` reads the TUI state instead of the SSE stream, so it is immune to this
defect (accepting the known false-positive on subagent spawn).

### Correction: the gateway cannot be the broker — reads come from the durable log

The earlier plan here assumed `plugin_api.py` could subscribe and wake sessions itself. That is
impossible in the way that matters: an event consumer must stay **connected and running
indefinitely**, and the gateway backend is not a lifecycle host for such a loop (it does not
survive reloads, cannot be re-armed by a notify, and would need its own supervision). Worse,
even if it ran, it could only *observe* OpenCode — waking a Hermes session needs the
tracked-process + `notify_on_complete` path, which the gateway cannot trigger for itself. So
a gateway that merely proxies and then asks Hermes to re-arm a watcher every time buys
nothing over today's cycle.

What actually removes the re-arm cycle is **state that survives process death**. Two parts:

1. **Source of truth = OpenCode's own endpoints**, read with `after=<seq>` and `follow=true`
   (`GET /session/event-log`). Not a volatile stream: an interrupted consumer resumes from the
   last sequence number and misses nothing, and there is no live connection to babysit between
   wakes. `GET /event` stays an accelerator only, never the truth.
2. **Wake queue in SQLite** (`wake_requests`, already specified above): a deduplicated,
   idempotent "wake duty" row per `(target_session, reason)`. Whoever observes a terminal
   state writes it; a single tracked relay prints `{wake, target, reason, payload, cursor}` and
   exits, and Hermes re-arms **one** relay — not one watcher per session. That is the only
   place a process is re-armed, and it is re-armed for *any* pending wake, so the cost no
   longer scales with the number of sessions.

Open question to settle before implementing (not guessed): the OpenCode build in use returns
`400 InvalidRequestError … ["sessionID"]` for `GET /session/event-log` even with a valid `ses…`
id, and there is no `openapi.json`. Either the parameter is shaped differently (nested/encoded
path) or the endpoint is gated behind `experimental`, so the exact `after/follow` contract must
be confirmed against the running service (`client.py` + curl) before the relay depends on it.

### Rejected: MQTT

- Hermes has no MQTT client, so a broker would still need a gateway-side bridge — same work,
  plus a process, a port, and a new failure domain.
- The SQLite queue already plays the broker role, and both ends (waiter, `plugin_api`) touch
  it anyway. Hermes' documented pattern is socket/poll as accelerator, polling as truth.
- Revisit only if a second machine must receive wakes; then the queue stays the source of
  truth and a bridge is added, not a new protocol.

### Rejected for now: native consumer inside plugin_api (option B)

`plugin_api.py` runs inside the gateway process, which would remove the re-arm cycle — but no
JSON-RPC "deliver a message/wake to session X" door is documented or verified. Kept as a
stretch goal: if that door exists, the relay is replaced by an in-gateway consumer and the
queue stays unchanged.

### Table creation

Create `wake_requests` in the same commit as `watchers` / `watcher_events` (desktop watcher
view work) so the schema is migrated once, not twice.

### Interim rule until the relay ships (PO, 2026-12-07)

While no gateway-side consumer exists, **every SSE waiter is armed from Hermes itself**:
`watch_session` returns the command with `pid: null`, and the pilot launches it as a tracked
background process (`terminal(background=true, notify_on_complete=true)`), re-arming after
each exit. Never let the plugin spawn the waiter — a detached child's exit notifies nobody.
The relay in this todo replaces exactly that manual re-arm cycle.

### Piloting strategy: prompt the orchestrator, never spawn a step (PO, 2026-12-07)

Hermes acts **only** on the existing OpenCode orchestrator (the herdr-pane session), by sending
it a prompt. It never launches a fresh phase/wave session and never starts an executor itself:
the orchestrator is the one component that knows whether a wave or subagent is already in
flight, so it is the only safe arbiter against duplicates (the 2026-12-07 double-execution is
the counter-example). Hermes' role is steer → observe (exit payloads, commits, `STATE.md`,
tests) → verify. This also sets the shape of the phase 10 relay output: a wake should be a
**prompt for the orchestrator**, not an instruction for Hermes to spawn anything.
