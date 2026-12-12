---
created: 2026-12-07T19:55:00Z
title: Bridge has no way to answer a permission prompt (only forms)
area: tooling
severity: major
resolves_phase: 10
files:
  - plugin/tools.py
  - plugin/schemas.py
  - plugin/__init__.py
  - tests/test_tools.py
---

## Finding (live, 2026-12-07 19:50)

The SSE waiter woke Hermes on `fired_event: "permission.asked"` for the phase 9 executor.
`next_action` told the pilot to call `list_pending_forms` then `answer_form` — but
`list_pending_forms` returned **0**: a permission is not a form. The bridge exposes no tool to
read or answer permissions, so a wake caused by a permission leaves the pilot with nothing to
act on.

In this instance the permission resolved by itself (`GET /api/session/{id}/permission` →
`{"data":[]}`, session `busy` again), so nothing was lost. If it had stayed pending, the
executor would have stalled with the pilot unable to unblock it — the exact failure the wake
system is supposed to prevent.

## What to build

- `list_pending_permissions(session_id)` → `GET /api/session/{id}/permission` (confirmed
  endpoint, returns `{"data":[...]}`)
- `answer_permission(session_id, permission_id, response)` where `response ∈
  {once, always, reject}` — **never** default to `always` without an explicit policy
- Teach `watch_session`'s payload to distinguish the two gates: `gate: "form" | "permission"`,
  so `next_action` points at the right tool instead of always saying `answer_form`
- Policy guard: an autonomous pilot may answer `once` for a known-safe class (read-only shell,
  test runs) and must escalate `always` / anything destructive to the PO

## Why it is not phase 9

Phase 9 is scoped to the watch/wake contract and is mid-execution. This is an adjacent
capability with its own policy question (auto-approve classes), so it belongs with the phase 10
wake-queue work — a wake that cannot be acted upon is only half a wake.

## API note

The REST surface lives under **`/api`**. Requests to unprefixed paths return the SPA as
`200 text/html`, so "200 OK" is not evidence that an endpoint exists — always check
`content-type: application/json`.
