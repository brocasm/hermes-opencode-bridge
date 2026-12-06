---
created: 2026-12-06T20:43:00
title: Subscribe to OpenCode events with session watcher and wake-up on fire
area: tooling
severity: minor
files:
  - plugin/tools.py
  - plugin/watcher.py
  - plugin/client.py
  - plugin/schemas.py
  - plugin/__init__.py
  - plugin/README.md
  - tests/
---

## Problem

There is no generic way to subscribe to OpenCode events, arm a watcher on a session, and receive a wake-up when a matching event fires.

Current state:
- `subscribe_events` is a one-shot poll during the tool call (collects events for up to `max_wait_seconds`, then returns). It registers nothing and cannot wake Hermes between turns.
- `watch_session` (opencode mode, default) arms a detached background Python waiter (`python <plugin>/tools.py watch ...`, implemented in `plugin/watcher.py`) that consumes the OpenCode SSE stream filtered to the session and falls back to API polling if the stream drops. It wakes only on terminal `done`/`blocked` (or timeout/error) via gateway notify-on-complete. Legacy `watch_mode=herdr` uses `herdr agent wait`.
- Neither provides a generic "subscribe to these OpenCode event types for this session and wake me when one fires" mechanism.

Wanted: a subscription/watch system for OpenCode events on a session that emits a wake-up when the subscribed event fires (beyond the current done/blocked terminal waiter).

Source: Kirosbr request (2026-12-06) — "Nouveau todo: nouveau system pour s'abonner à des événements opencode pour lancer un watcher sur une sessions et recevoir les wake-up on fired".

## Solution

TBD — define before implementation:
- Subscription shape (which event types/patterns, per session_id, one-shot vs persistent/re-armable).
- Watcher mechanism (extend existing detached Python SSE watcher in `plugin/watcher.py` / `tools.py watch` vs new watcher).
- Wake-up delivery (gateway notify-on-complete on watcher exit, consistent with current `watch_session` contract).
- How this composes with existing `subscribe_events` (poll) and `watch_session` (done/blocked terminal wake).
- Bounds/safety (timeout, max events, dedupe, cancel/cleanup semantics — note: current watcher has no cancel tool and self-terminates).
- Wake delivery / re-arm risk (2026-12-06, Kirosbr question): current model = detached Python watcher exits -> gateway notify-on-complete wakes the originating Hermes session; agent must re-arm after `blocked` (answer_form then watch_session again) => forget risk. For done no re-arm. Consider: (1) keep notify-on-complete as primary (correct session channel; `hermes chat -s` CLI resume is NOT a safe inject into a live gateway session), (2) wake payload must include explicit next action ("re-arm after answer_form"), (3) optional bounded auto-rearm/loop mode in watcher for generic event subscriptions (global timeout, max wakes, dedupe, cancel), (4) prefer gateway-side callback/hook over `hermes chat` CLI if stronger delivery is needed.
