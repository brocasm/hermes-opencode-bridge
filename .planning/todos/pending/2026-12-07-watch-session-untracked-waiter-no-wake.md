---
created: 2026-12-07T17:02:00Z
title: watch_session spawns an untracked waiter, so no wake ever fires
area: tooling
severity: major
resolves_phase: 9
files:
  - plugin/tools.py:500-520
  - plugin/watcher.py:100-176
---

## Status: already planned in phase 9 — no scope change

Both defects reproduced live on 2026-12-07 are **explicit must-haves of phase 9**:

- `09-01-PLAN.md`: *"watch_session in opencode mode spawns no process: it returns status
  armed, pid null, a gateway-runnable command list, and wake_requires naming
  notify_on_complete."*
- `09-02-PLAN.md`: *"SSE_READ_TIMEOUT_S is greater than the 15 s server heartbeat interval,
  and the run deadline is enforced on heartbeat-only iterations and on the exception path, so
  a quiet or silent stream exits 2 at timeout_ms instead of exiting 3 before the budget."*

Dedupe/takeover of two watchers on one session is explicitly deferred to **Phase 10** in
09-02, so phase 10 must not be touched for this.

## Second defect found live: exit 3 on a quiet stream

Installed `plugin/watcher.py` sets `SSE_READ_TIMEOUT_S = 10.0` while the OpenCode server
heartbeats every 15 s. On a quiet session the stream read times out every 10 s, each timeout
counts one error, and after `MAX_CONSECUTIVE_ERRORS = 15` (~150 s) `run()` returns
`3 / "OpenCode event stream unreachable"` — long before `timeout_ms`. Reproduced: a tracked
waiter (`proc_923755732057`) died with exit 3, while an 8 s foreground run of the same command
returned exit 2 (`timeout`) because its deadline landed before the first read timeout.

Consequence: **the installed v1.1 has no reliable wait mechanism at all** — untracked when
spawned by the tool, and short-lived when launched tracked. Until phase 9 executes, the pilot
must re-check manually instead of trusting a waiter.

## Problem

`watch_session` promises a wake (`note`: "pair with notify-on-complete so the gateway wakes
Hermes when it exits"), but it **spawns the waiter itself** and detaches it:

```python
proc = subprocess.Popen(argv, stdin=DEVNULL, stdout=DEVNULL, stderr=DEVNULL,
                        start_new_session=True)
```

`start_new_session=True` puts the waiter in its own session, outside any process the Hermes
gateway tracks. The gateway can only attach notify-on-complete to processes **it** launched,
so no notification is ever delivered: the waiter exits silently and the orchestrator is never
woken. Every "armed" watcher to date was effectively a blind poll, and every wake in the pilot
log actually came from a manual re-check, not from the watcher.

Observed 2026-12-07 (phase 9 pilot): two waiters exited on real transitions (subagent plan
finished, plan-checker finished) with zero wake delivered. `ps -p <pid>` showed them gone and
the session had advanced — the mechanism never reported anything.

## Solution (options, decide before implementing)

1. **`watch_session(spawn=False)`** (preferred): return the `command` only; the caller launches
   it as a gateway-tracked background process (`terminal(background=True, notify=True)`), which
   is the process the gateway can notify on. Keeps wake ownership with the gateway and removes
   the double-spawn.
2. Keep self-spawn, but deliver the wake through the gateway session notifier instead of
   process tracking (needs a supported wake API — none confirmed today).
3. Bounded supervisor inside the gateway (a tracked process that re-arms on `blocked`), per the
   "bounded loop" design already planned for phase 10.

Also mandatory regardless of the option chosen:

- Fix the misleading `note`/docstring in `watch_session` (it currently claims a wake path the
  implementation cannot deliver).
- Do not leave two waiters for one session: if the tool keeps spawning, it must not also hand
  out the command for a second launch.

Verified working alternative (used live 2026-12-07): launching the same command as
`terminal(background=True, notify=True)` yields `notify_on_complete: true` on a tracked
process — that is the only path observed capable of waking Hermes.
