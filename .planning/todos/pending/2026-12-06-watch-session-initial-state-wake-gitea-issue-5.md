---
created: 2026-12-06T20:39:05
title: "watch_session: wake immediately when armed after session is already done/blocked"
area: tooling
severity: high
resolves_phase: 9
files:
  - plugin/watcher.py
  - plugin/tools.py
  - tests/
---

## Problem

Gitea issue [#5](https://gitea.grevire.dev/Grevire/hermes-opencode-bridge/issues/5) — Kind/Bug, Priority/High, Reviewed/Confirmed (created 2026-12-06 by Hermes, open).

When a watcher is armed after an OpenCode session has already become idle and produced its final report, a future-events-only SSE watcher cannot wake Hermes because the terminal transition already happened before subscription. SSE subscription is not a state snapshot: events emitted before `GET /event` connects are not replayed to the waiter.

The native bridge watcher is designed to handle this: `plugin/watcher.py` performs an initial API check in `run()` (`_check_api()` / `_session_done()`) and returns `already in target state` with exit code 0 when the session is already `done` or `blocked`. The failure occurred because supervision used an ad-hoc SSE-only script instead of the supported `watch_session` waiter — that script only waited for future `question.*` / `session.execution.*` events and remained subscribed indefinitely after the session was already idle.

Evidence (live reproduction, 2026-12-06): session `ses_db809647fffe3q9Op7ZK6eEAov` (orchestrator-gsd, IntranetFullstack phase 20). Times UTC: `time.busy` 20:16:14.962Z, `time.idle` 20:21:07.227Z, latest `time.updated` 20:21:07.220Z; ad-hoc watcher started 20:24:17Z (PID 669670); at ~20:30:42Z the session remained `outcome: succeeded`, `forms_count: 0`, watcher still running and only reporting `subscribed`. The orchestrator had already produced `20-VERIFICATION.md` and commit `e4a8fd7`, so the idle state predated the re-armed watcher and no new terminal event was expected.

Root cause:
- SSE subscription is not a state snapshot — no replay of pre-subscription events.
- The ad-hoc script had no initial `GET /session/{id}` + `GET /session/{id}/form` check, unlike `plugin/watcher.py:run()` / `_check_api()`.
- Operational guidance must prevent pairing `notify-on-complete` with a future-only waiter when the target may already be terminal.

## Required outcome

Provide one supported re-arm path that is safe to call at any time, including after the session finished.

## Acceptance criteria

- [ ] A regression test arms `watch_session` against a fake session that is already done (`time.idle` after `time.busy`) and asserts immediate exit code 0 / matched `done` without waiting for a new SSE event.
- [ ] Equivalent coverage exists for an already-blocked session with a pending form.
- [ ] `watch_session` response or docs explicitly state that pairing it with `notify-on-complete` wakes immediately when the session is already in a requested state.
- [ ] Any documented supervision/re-arm procedure uses the native `watch_session` waiter, not a future-only SSE loop, or the bridge provides a helper that performs the initial API state check before subscribing.
- [ ] Existing watcher tests remain green.

## Non-goals

- No change to OpenCode event replay semantics.
- No automatic answering of pending forms by the waiter.

## Scope note (milestone v1.1)

Integrated into v1.1 "Session Wake & Resume" scope (user decision, 2026-12-06): the re-arm path must be safe at any time, which composes with the agreed wake-delivery contract (todo `2026-12-06-opencode-event-subscription-watch-and-wakeup.md`). To be mapped to a requirement at the requirements-definition step and covered by the research pitfalls dimension. References: `plugin/watcher.py` (`run`, `_check_api`, `_session_done`), `plugin/tools.py` (`watch_session`).
