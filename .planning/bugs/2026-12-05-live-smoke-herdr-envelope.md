# BUG REPORT — Live smoke TEST-02 failure: herdr JSON envelope misparsed

- **Date:** 2026-12-05
- **Found by:** Hermes (external pilot) running the phase-8 live smoke
- **Environment:** herdr 0.9.5 (server running, socket `/root/.config/herdr/herdr.sock`), opencode 2.4.x service on a dynamic port, plugin `~/.hermes/plugins/hermes-opencode-bridge/`

## Symptom

```
HERMES_REAL_SMOKE=1 HERDR_ENV=1 python -m pytest tests/test_smoke_e2e.py -v
→ FAILED tests/test_smoke_e2e.py:38
AssertionError: {'status': 'error',
 'detail': 'tab create failed (exit 1): {"error":{"code":"workspace_not_found","message":"workspace cli:workspace:create not found"},"id":"cli:tab:create"}',
 'exit_code': 1}
```

## Root cause (empirically confirmed on herdr 0.9.5)

Every herdr CLI command returns an **RPC envelope**:

```json
{"id": "cli:<command>", "result": { ... }, "type": "<event>"}
```

`launch_session` (`tools.py` L249–313) reads the **top-level `id`** as the resource id:

- `ws.get("id")` → `"cli:workspace:create"` (WRONG) — then passed to `herdr tab create --workspace` → `workspace_not_found` (the exact smoke failure)
- Same wrong pattern for tab (`tab.get("id")`), pane list (`panes.get("id")`), agent start (`agent.get("id")` → `"cli:agent:start"`)

## Correct response shapes (probed live 2026-12-05)

- `herdr workspace create --label X --no-focus` →
  `result.workspace.workspace_id` (e.g. `"wJ"`), `result.tab.tab_id`, `result.root_pane.pane_id`.
  A fresh workspace **already has 1 tab + 1 pane** → the separate `tab create` step in `launch_session` is unnecessary.
- `herdr pane list --workspace wJ` → `result.panes[0].pane_id` (not a bare list, not top-level `id`).
- `herdr agent start <name> --kind opencode --pane <pane> --timeout N [-- args]` →
  `result.agent.{name, pane_id, interactive_ready, agent_status, ...}`.
  The response does **NOT** contain the OpenCode session id: `agent_session` is `null` immediately after start and is populated seconds later.
  → Poll `herdr agent get <name>` until `result.agent.agent_session.value` is non-null; that `ses_...` value is the id required by `list_pending_forms` / `answer_form`.
- `herdr workspace close <ws_id>` → `{"id":"cli:workspace:close","result":{"type":"ok"}}` — verified working cleanup (used to remove probe workspaces).

## Required fixes

1. **`tools.py::launch_session`** — parse the envelope (`result.*`) everywhere. Simplify flow to:
   `workspace create` (optionally `--cwd <dir>`; currently the workspace inherits the herdr server cwd) → `agent start` on `result.root_pane.pane_id` → poll `agent get` for `agent_session.value` → return `{status, agent_name, workspace_id, tab_id, pane_id, session_id}`.
2. **`tests/test_smoke_e2e.py` cleanup (L72)** — `herdr agent terminate` **does not exist** (agent subcommands: `list, get, read, send-keys, prompt, rename, focus, wait, attach, start, explain`). Use `herdr workspace close <workspace_id>` from the launch output instead.
3. **Service discovery (`config.py` / `client.py`)** — default port `4096` is unreachable on this install. The authoritative state file is **`~/.local/state/opencode/service.json`**:
   `{"id","version","url":"http://0.0.0.0:<port>","pid","password"}` (the password field must NEVER be logged or echoed).
   Resolution order: `HERMES_OPENCODE_PORT` env → `url` from `~/.local/state/opencode/service.json` (rewrite `0.0.0.0` → `127.0.0.1`) → password from the same file. Keep `~/.config/opencode/service.json` (hostname/password/env only, **no port**) as last-resort fallback.
4. **Smoke form expectation** — verify `opencode --prompt "..."` (passed via `agent_args` after `--`) keeps the TUI alive and produces a pending form within 60 s. If `--prompt` does not behave that way, fallback: start the TUI bare, then `herdr agent prompt <name> "Ask the user a single question via a pending form."` once `interactive_ready` is true.

## Acceptance criteria

- Offline suite stays green (currently **44 passed / 0 failed / 8 skipped**): `python -m pytest -q`
- Live smoke passes: `HERMES_REAL_SMOKE=1 HERDR_ENV=1 python -m pytest tests/test_smoke_e2e.py -v` → covers **TEST-01** (launch + list) and **TEST-02** (form detect + reply)
- No leftover herdr workspaces after the run (`herdr workspace list`)
- Update `.planning/REQUIREMENTS.md` traceability for TEST-01 / TEST-02; commit the fix

## Note

Plugin source lives only in `~/.hermes/plugins/hermes-opencode-bridge/` (repo tracks tests + planning only). Apply fixes there; vendoring the source into the repo is a separate improvement, out of scope for this fix.