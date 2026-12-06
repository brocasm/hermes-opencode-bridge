# hermes-opencode-bridge

Python plugin for Hermes Agent that orchestrates OpenCode via HTTP API (no tmux).

## Overview

Launches and pilots OpenCode sessions from Hermes: session listing, ask-user form detection/answering, event subscription, herdr-based agent launch, wake-on-completion watching, and GSD workflow piloting. Built as a Hermes plugin with 8 tools exposed via the `hermes_opencode_bridge` toolset.

**Status**: Milestone v1 complete (8/8 phases, 100%) — all requirements verified live 2026-12-05.

## Architecture

- **Transport**: HTTP API to OpenCode service (port auto-discovered from `~/.local/state/opencode/service.json`)
- **Launch**: herdr TUI workspace + agent (avoids OpenCode bug #6573 with REST-only session creation)
- **Pilotage**: REST endpoints (`session.list`, `session.form.*`, `event.subscribe`)
- **Deployment**: plugin source in repo → installed copy at `~/.hermes/plugins/hermes-opencode-bridge/`

## Plugin source

The plugin source is vendored in `plugin/` — it is the source of truth. The installed copy lives at `~/.hermes/plugins/hermes-opencode-bridge/` and is a deployment of it. Edit in the repo, then redeploy:

```bash
cp plugin/* ~/.hermes/plugins/hermes-opencode-bridge/
hermes plugins enable hermes-opencode-bridge   # tools load on the next session
```

Tests (`tests/`) import from `plugin/` via `tests/conftest.py`.

## Tools (8)

1. **health_check** — service connectivity + session count
2. **list_sessions** — enumerate OpenCode sessions with agent/outcome metadata
3. **list_pending_forms** — detect ask-user forms awaiting response
4. **answer_form** — submit answers to pending forms via `session.form.reply`
5. **subscribe_events** — SSE stream subscription (session lifecycle, form events)
6. **launch_session** — spawn herdr workspace + OpenCode agent with optional initial prompt
7. **watch_session** — arm a background `herdr agent wait` wake (done/blocked) so the gateway wakes Hermes without user intervention (issue #3)
8. **pilot_workflow** / **delegate_new_session** — GSD workflow orchestration

## Test gates

- **Offline suite** (default): `python3 -m pytest tests/ -q` — all live tests skip. Current: 73 passed, 9 skipped.
- **Live smoke test**: set `HERMES_REAL_SMOKE=1`, with `herdr` on PATH (`HERDR_ENV=1` optional — kept as a fast-path; herdr server reachability is probed at runtime):
  ```bash
  HERMES_REAL_SMOKE=1 python3 -m pytest tests/test_smoke_e2e.py -v
  ```
  The smoke test launches a timestamped throwaway herdr agent, lists sessions, polls for a pending form (max 60s), replies via `answer_form`, and terminates the agent in a `finally` block. It FAILS if no form appears within the deadline. It only skips when live env is unavailable (missing env vars or herdr binary).
- The smoke gate is `HERMES_REAL_SMOKE=1` (the older `HERMES_HERDR_SMOKE` name mentioned in early phase docs was never implemented).

`pytest.ini` registers the `smoke` and `live` markers for discovery.

## Project structure

```
hermes-opencode-bridge/
├── plugin/              # Plugin source (source of truth)
│   ├── __init__.py      # Tool registration (8 tools)
│   ├── client.py        # HTTP client + service discovery
│   ├── config.py        # Configuration schema
│   ├── schemas.py       # Pydantic models for tool args
│   └── tools.py         # Tool implementations (~528 lines)
├── tests/               # Offline test suite (73 passed, 9 skipped)
├── .planning/           # GSD planning artifacts (8 phases complete)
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