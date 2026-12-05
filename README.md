# hermes-opencode-bridge

Python plugin for Hermes Agent that orchestrates OpenCode via HTTP API (no tmux).

## Test gates

- Offline suite (default): `python3 -m pytest tests/ -q` — all live tests skip.
- Live smoke test: set `HERMES_REAL_SMOKE=1` and `HERDR_ENV=1`, with `herdr` on PATH:
  `HERMES_REAL_SMOKE=1 HERDR_ENV=1 python3 -m pytest tests/test_smoke_e2e.py -v`
  The smoke test launches a timestamped throwaway herdr agent, lists sessions, polls for a pending form (max 60s), replies via `answer_form`, and terminates the agent in a `finally` block. It FAILS if no form appears within the deadline. It only skips when live env is unavailable (missing env vars or herdr binary).
- Phase 6 live smoke uses `HERMES_HERDR_SMOKE=1` (unchanged).

`pytest.ini` registers the `smoke` and `live` markers for discovery.
