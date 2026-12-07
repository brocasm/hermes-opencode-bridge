---
created: 2026-12-07T16:07:53Z
title: Desktop watcher status view in plugin
area: tooling
severity: major
files:
  - plugin/tools.py
  - plugin/watcher.py
  - plugin/store.py
  - dashboard/manifest.json
  - dashboard/plugin_api.py
  - desktop/plugin.js
---

## Problem

When a `watch_session` waiter is armed, its state (armed/running/exited, session_id,
target agent, `until` conditions, pid/handle, matched event, timeout/error) is only
visible via CLI checks (`ps -p <pid>`, logs, or OpenCode session/form API). During GSD
orchestration this makes watcher supervision opaque and easy to lose track of
(especially after re-arms, or after immediate exits like issue #5).

User request (2026-12-07, gsd-capture): add a view in the desktop application to display
watcher(s) and their state, so watcher status is rendered visually.

## Solution (design frozen 2026-12-07)

Feasible natively: the Hermes Desktop app ships a Desktop Plugin SDK with a
**unified package** mode — a single plugin folder carries both halves:

```
~/.hermes/plugins/hermes-opencode-bridge/
├── plugin.yaml                 # agent half (existing: launch_session, watch_session, ...)
├── dashboard/
│   ├── manifest.json           # { "name": "hermes-opencode-bridge", "api": "plugin_api.py" }
│   └── plugin_api.py           # routes mounted at /api/plugins/hermes-opencode-bridge/
└── desktop/
    └── plugin.js               # desktop half: pane + ctx.rest, hot-reloaded on save
```

The Electron main process copies `desktop/` into `$HERMES_HOME/desktop-plugins/<id>/`
(marker `.hermes-package.json`, no symlinks, < 64 MB). `plugin_api.py` runs **inside the
gateway process** and may import the package's own handlers.

### Storage — SQLite (decided), not JSON

Concurrent writers make a flat JSON file the wrong primitive: the gateway
(`watch_session` / `plugin_api`) and the detached waiter (`watcher.py`) both write, and
the desktop pane polls. `sqlite3` is stdlib (no dependency), run in **WAL** so reads never
block writes and a crash cannot leave a torn file.

Path: `$HERMES_HOME/state/hermes-opencode-bridge/watchers.db` (data lives outside the code
folder). `$HERMES_HOME/state/` already exists.

```sql
CREATE TABLE watchers (
  handle TEXT PRIMARY KEY,     -- wait-<pid>
  pid INTEGER,
  agent_name TEXT,
  session_id TEXT,
  watch_mode TEXT,             -- opencode | herdr
  until TEXT,                  -- JSON array
  timeout_ms INTEGER,
  status TEXT,                 -- armed | matched_done | matched_blocked | timeout | error | stopped | gone
  matched TEXT,                -- null | done | blocked
  detail TEXT,
  source TEXT,                 -- hermes | ui
  armed_at INTEGER,
  updated_at INTEGER,
  ended_at INTEGER
);
CREATE TABLE watcher_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  handle TEXT, ts INTEGER, event TEXT, detail TEXT
);
```

`gone` is **derived at read time** (PID dead but no terminal event recorded), never written
by the store. Housekeeping on the next arm: delete rows older than 7 days or beyond 200
rows.

### Pane (decided: right pane, `placement: 'right'`, ~280px)

List of active + recent watchers: status badge with colour, age, session, last event,
`sourced` (hermes/ui). Row actions:
- **Ouvrir la session** — navigate to the OpenCode session / herdr pane.
- **Copier la ré-arm command** — text of `watch_session`-equivalent command (no side effect).
- **Arrêter** — POST `/watchers/{handle}/stop` → SIGTERM on the PID, status `stopped`, with
  confirmation.

### Re-arm stays in Hermes (decided: no UI re-arm)

`POST /rearm` is explicitly out of scope for this MVP. Reason (verified, not assumed):
`broadcast_plugin_event(id, event, payload)` only reaches **desktop windows connected to
the gateway**; it does not deliver a notify-on-complete wake to the Hermes session that
pilots the work. A UI-side re-arm would therefore restart the waiter while silently leaving
the orchestrator unwoken — the exact false-supervision failure this view exists to prevent.
Copying the command keeps the agent in control; the real re-arm/loop mechanism belongs to
the phase 10 wake work (`cancel_watch` + bounded loop).

### API surface (`plugin_api.py`)

- `GET /watchers` — list + `ps -p` reconciliation → effective status (`gone` when the PID is
  dead and no terminal event was recorded).
- `POST /watchers/{handle}/stop` — SIGTERM, write `stopped` + event, idempotent.
- `GET /watchers/{handle}/rearm-command` — plain text command, no execution.
- `GET /watchers/{handle}/events` — audit trail for the detail view.

Polling from `ctx.rest('/watchers')` every ~3 s. No socket: the detached waiter cannot push
events (it lives outside the gateway process), so the pane treats the socket as unavailable
by design and polls instead.

### Verification notes

- Desktop half hot-reloads on save; `plugin_api.py` is imported by the gateway → a gateway
  restart is required before the routes serve (plugin stays in `plugins.enabled`).
- Unified-package dev loop: link the checkout into `plugins/` (`ln -s`) so the copy re-syncs
  by content on every save; `hermes plugins doctor <path-or-id>` reports a stale copy.
- Both halves default to disabled in Capabilities → Plugins; enabling is a user action and
  the Python backend is gated separately by `plugins.enabled`.
