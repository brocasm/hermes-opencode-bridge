---
created: 2026-12-06T20:38:58
title: Resume HERDR OpenCode session by session ID
area: tooling
severity: minor
resolves_phase: 11
files:
  - plugin/tools.py
  - plugin/client.py
  - plugin/schemas.py
  - plugin/__init__.py
  - plugin/README.md
  - tests/
---

## Problem

When HERDR mode is active, there is no path to resume a targeted existing OpenCode session inside a herdr tab. The user needs a "session resume/summary" action that can recover the OpenCode session ID and relaunch/reattach that session in HERDR with the right resume parameters.

Current contrast:
- **HERDR mode**: missing — cannot relaunch an existing OpenCode session in a herdr tab by session ID (resume flow).
- **API-native mode**: workaround exists — send a new prompt directly into the existing session (no herdr tab relaunch needed).

Trigger: resuming an existing OpenCode session (e.g. after interruption / work resumption) when the launch backend is HERDR.

Source note: `.planning/notes/2026-12-06-herdr-resume-session-relaunch-opencode-id.md` (2026-12-06, Kirosbr).

## Solution

TBD — define before implementation:
- What "résumé session" produces (exact command/action and output: OpenCode session ID lookup/source of truth).
- How to relaunch in HERDR with resume params (herdr agent/tab command shape; which params map to OpenCode session resume).
- How this composes with existing `resume_sessions` tool semantics and with `launch_session` / `oneshot_session`.
- API-native path remains unchanged (prompt into existing session).
