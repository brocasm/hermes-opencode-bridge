---
created: 2026-12-07T16:07:53Z
title: Desktop watcher status view in plugin
area: tooling
severity: major
files:
  - plugin/tools.py
  - plugin/watcher.py
  - plugin/__init__.py
---

## Problem

When a `watch_session` waiter is armed, its state (armed/running/exited, session_id, target agent, `until` conditions, pid/handle, matched event, timeout/error) is only visible via CLI checks (`ps -p <pid>`, logs, or OpenCode session/form API). During GSD orchestration this makes watcher supervision opaque and easy to lose track of (especially after re-arms or immediate exits like issue #5).

User request (2026-12-07, gsd-capture): add a view in the desktop application to display watcher(s) and their state, so watcher status is rendered visually.

## Solution

TBD. Possible direction:
- Expose watcher runtime state from the plugin (in-memory registry and/or persisted state file) with a list/status surface (active + recent watchers, timestamps, session_id, handle/pid, status, exit reason).
- Add a desktop-application plugin view that reads that surface and renders watcher status visually (running/blocked/done/timeout/error, last transition).
- Confirm the desktop app plugin-view contract/API before implementation; this repo currently contains the Hermes Python plugin only (no desktop UI code).
