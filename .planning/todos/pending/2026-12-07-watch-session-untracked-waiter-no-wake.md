---
created: 2026-12-07T17:02:00Z
title: watch_session spawns an untracked waiter, so no wake ever fires
area: tooling
severity: blocker
files:
  - plugin/tools.py:500-520
  - plugin/watcher.py:100-176
---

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
