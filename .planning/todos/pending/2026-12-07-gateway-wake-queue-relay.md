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
