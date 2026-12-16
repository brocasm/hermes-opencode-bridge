# hermes-opencode-bridge

Python plugin for Hermes Agent that orchestrates OpenCode via HTTP API (no tmux).

## Overview

Launches and pilots OpenCode sessions from Hermes: session listing, ask-user form detection/answering, event subscription, herdr-based agent launch, wake-on-completion watching, one-shot task execution, read-only session transcript retrieval, and GSD workflow piloting. Built as a Hermes plugin with 14 tools exposed via the `hermes_opencode_bridge` toolset.

**Status**: Milestone v1 complete (8/8 phases, 100%) — all requirements verified live 2026-12-05.

## Architecture

- **Transport**: HTTP API to OpenCode service (port auto-discovered from `~/.local/state/opencode/service.json`)
- **Launch**: herdr TUI agent in a named tab of ONE shared bridge workspace `hermes-bridge` (default; tabs closed on completion/`close_session`, idle >24h GC'd, workspace never closed) — a real interactive terminal process, which avoids the OpenCode subagent shell-tool freeze (upstream bug #6573) seen with REST-only session creation, and gives a reliable readiness gate + session-id discovery via `herdr agent get`. `HERMES_LAUNCH_MODE=api` switches to REST-native launch (no herdr; same JSON contract) — see [plugin/README.md](plugin/README.md#launch-mode-herdr-default-vs-api-issue-4) for the verified api-mode caveats (existing-agent requirement, ignored directory knob).
- **Pilotage**: REST endpoints (`session.list`, `session.form.*`, `event.subscribe`)
- **Deployment**: plugin source in repo → installed copy at `~/.hermes/plugins/hermes-opencode-bridge/`

## Plugin source

The plugin source is vendored in `plugin/` — it is the source of truth. The installed copy lives at `~/.hermes/plugins/hermes-opencode-bridge/` and is a deployment of it. Edit in the repo, then redeploy:

```bash
cp plugin/* ~/.hermes/plugins/hermes-opencode-bridge/
hermes plugins enable hermes-opencode-bridge   # tools load on the next session
```

Tests (`tests/`) import from `plugin/` via `tests/conftest.py`.

## Tools (14)

1. **health_check** — service connectivity + session count
2. **list_sessions** — enumerate OpenCode sessions with agent/outcome metadata
3. **list_pending_forms** — detect ask-user forms awaiting response
4. **answer_form** — submit answers to pending forms via `session.form.reply`
5. **subscribe_events** — one-shot bounded SSE poll (NOT a wake; for wake-on-done/blocked use watch_session)
6. **launch_session** — spawn an OpenCode agent in a named tab of the shared `hermes-bridge` herdr workspace (api mode: REST-native) with optional initial prompt
7. **watch_session** — arm a token-free background wake waiter (done/blocked) so the gateway wakes Hermes without user intervention (issues #2/#3). Default `watch_mode=opencode`: detached python waiter on the OpenCode SSE stream (+ API-poll fallback) — herdr-agnostic, token-free while waiting; `watch_mode=herdr` keeps the legacy `herdr agent wait` path. On a blocked wake, check `list_pending_forms` and `answer_form`.
8. **prompt_session** — send a prompt to an existing herdr agent with a bounded settle window on `state_change_seq`; timeout → `settled:false` + `reason:"settle_timeout"`; best-effort fresh-child enumeration; herdr-only, read-only polling; see plugin/README.md
9. **cancel_watch** — cancel a watch: marks the registry entry `cancelled` synchronously, then signals only a liveness-probe-confirmed live pid (a dead or recycled pid is never signalled: `alive: false, signalled: false`)
10. **list_watches** — read the watch registry (`registry.json`) and report every registered watch with an `alive` flag per pid probe; dead pids are reported, never hidden
11. **close_session** — close a finished agent's tab in the shared bridge workspace (OpenCode session untouched; idle >24h tabs GC'd opportunistically)
12. **oneshot_session** — fire-and-forget task in one call: launch → wait done/blocked → extract final answer → close tab (on timeout the tab stays open for inspection)
13. **pilot_workflow** — verify a piloted GSD workflow launched (delegate_new_session is an internal helper, not a registered tool) — GSD workflow orchestration
14. **read_session_messages** — read a session's messages (transcript) on demand, newest-first and read-only: one GET with no query params, `last_text_only` / `role` filter / opt-in `tool_parts`, verbatim or single-line-safe view — never truncates

## Test gates

- **Offline suite** (default): `env -u PYTHONPATH .venv/bin/python -m pytest tests/ -q` — all live tests skip. Current: 445 passed, 16 skipped. The `.venv` is Python 3.14.9 (Hermes toolchain interpreter); see `plugin/README.md` § *Verifying the wake contract* for why the interpreter and `PYTHONPATH` must be pinned.
- **Live smoke test**: set `HERMES_REAL_SMOKE=1`, with `herdr` on PATH (`HERDR_ENV=1` optional — kept as a fast-path; herdr server reachability is probed at runtime):
  ```bash
  HERMES_REAL_SMOKE=1 python3 -m pytest tests/test_smoke_e2e.py -v
  ```
  The smoke test launches a timestamped throwaway herdr agent, lists sessions, polls for a pending form (max 60s), replies via `answer_form`, and terminates the agent in a `finally` block. It FAILS if no form appears within the deadline. It only skips when live env is unavailable (missing env vars or herdr binary).
- The smoke gate is `HERMES_REAL_SMOKE=1` (the older `HERMES_HERDR_SMOKE` name mentioned in early phase docs was never implemented).

`pytest.ini` registers the `smoke` and `live` markers for discovery.

## Tree watch (WAKE-10)

The session tree is watched from **inside the plugin**: `watch_session` with `tree: true`
(the watcher's `--tree` flag) resolves the `parentID` descendant closure from one
`GET /api/session` scan at arm time, then sweeps pending forms **and** permissions across
the root and every descendant — waking `blocked` on the first confirmed gate with the
owning session named additively in `tree.sweep.hit`. The sweep is read-only (it never
answers a form — AF-7), bounded (12-level closure, a per-check retry cap, and a
three-member unconfirmed stop), and its coverage is always stated (`full` | `degraded`),
never silent. The standalone shell/jq sweep stopgap was removed when WAKE-10 shipped, so
exactly one watcher covers the tree and one gate can never wake the pilot twice.

Why the tree: a form lives on the **subagent** session that asked it, so `GET /api/session/<parent>/form` is empty while the parent's TUI shows the question. Why scoped: several projects can run in parallel against the same service — an unscoped sweep woke on a 148-minute-old smoke-test form from another session.

## Project structure

```
hermes-opencode-bridge/
├── plugin/              # Plugin source (source of truth)
│   ├── __init__.py      # Tool registration (14 tools)
│   ├── client.py        # HTTP client + service discovery
│   ├── config.py        # Configuration schema
│   ├── schemas.py       # Pydantic models for tool args
│   ├── tools.py         # Tool implementations (2627 lines)
│   └── watcher.py       # Detached wake waiter (SSE + API fallback)
├── tests/               # Offline test suite (445 passed, 16 skipped)
├── .planning/           # GSD planning artifacts (13 of 16 phases complete)
├── brainstorming/       # Design notes and concept maps
└── pytest.ini           # Test markers: smoke, live
```

## Requirements

- Python 3.14+ (Hermes Agent environment)
- OpenCode v2 service running locally
- herdr 0.9.5+ for session launch (TUI transport)
- Hermes Agent with plugin system enabled

## License

MIT — see [LICENSE](LICENSE). Copyright (c) 2026 Grevire.