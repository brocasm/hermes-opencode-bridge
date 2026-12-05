# hermes-opencode-bridge

Python Hermes Agent plugin that orchestrates the local `opencode serve` HTTP API (no tmux).

## Layout
- `plugin.yaml` — manifest (name, version, description)
- `__init__.py` — `register(ctx)` registering the `health_check` tool
- `schemas.py` — tool schema dicts
- `tools.py` — tool handlers (return JSON strings)
- `config.py` — pydantic config models + `resolve_service()` discovery (state file → config file → env port)
- `client.py` — httpx `Client` (Basic auth `("opencode", password)`)

## Configuration

- **Username**: constant `"opencode"` (service.json has no username field).
- **Password**: read at runtime from a service.json (state file preferred). Never hardcoded; never logged; masked in every `repr()`.
- **Host/port** — `config.resolve_service()` resolution order:
  1. `HERMES_OPENCODE_PORT` env knob (port override).
  2. `~/.local/state/opencode/service.json` — the `opencode serve` state file
     `{"id","version","url":"http://0.0.0.0:<port>","pid","password"}`; wildcard bind hosts
     (`0.0.0.0`, `::`) are rewritten to `127.0.0.1`. Password comes from this file.
  3. `~/.config/opencode/service.json` (hostname/password/env, no port) — last-resort
     fallback using `DEFAULT_PORT` (4096).

## Tools
- `health_check` — GET `/api/session`, returns `{"status": "ok", "session_count": N}` or `{"status": "error", "detail": ...}`.

## Threat note
- service.json on disk is trusted (local file trust); password is never embedded in the plugin or repo.

## list_sessions

- `list_sessions` — GET `/api/session`, returns `{"status": "ok", "count": N, "sessions": [...], "empty": bool}`.
  Each session reports `id`, `agent`, `model_id`, `provider_id`, `outcome`, `title`, `created_ms`, `updated_ms`.
- Empty fleet → `{"status": "ok", "count": 0, "empty": true}` (never an error).
- Unreachable endpoint → `{"status": "error", "detail": ...}`.
- Host/port/password resolved via `config.resolve_service()` (see Configuration); `HERMES_OPENCODE_PORT` overrides the port.
- Phase 2 does NOT paginate: the `cursor` field is ignored; all sessions are returned.

## list_pending_forms

- `list_pending_forms(session_id)` — GET `/api/session/{session_id}/form`, returns
  `{"status": "ok", "count": N, "skipped": M, "forms": [...], "empty": bool}`.
- Each form reports `id`, `session_id`, `title`, `metadata`, `fields`.
- Missing `session_id` → `{"status": "error", "detail": "session_id is required"}`.
- Empty list → `{"status": "ok", "count": 0, "empty": true}`.
- Host/port/password resolved via `config.resolve_service()` (see Configuration).
- Live smoke test: `HERMES_OPENCODE_LIVE=1 python3 -m pytest tests/test_forms.py -q -k live` (opt-in).

## answer_form

`answer_form(session_id, form_id, answers, escalate?, recommendation?, reason?)` — POSTs the reply to `/api/session/{session_id}/form/{form_id}/reply` with body `{"answer": answers}`.

Contract:
- If `escalate` is truthy OR `answers` is missing/empty → returns `{status: escalate, recommendation, reason}` WITHOUT POSTing. Never auto-answers on low confidence.
- Success → `{status: ok, replied: true}`.
- Server rejection → `{status: error, detail, http_status}`.
- Missing `session_id`/`form_id` → `{status: error}`.

Host/port/password via `config.resolve_service()` (see Configuration).

## subscribe_events

`subscribe_events(session_id, max_events?, max_wait_seconds?, event_types?)` — consumes `GET /api/event` SSE stream, filtered to `data.sessionID == session_id`. Returns `{"status": "ok", "count": N, "events": [...], "truncated": bool}` (or `{"status": "error", "detail": ...}`).
- Heartbeat/comment lines (`: ...`) and non-matching frames are skipped server-side; `server.connected` frames carry no `sessionID` and are ignored.
- Bounded: stops at `max_events` (default 20, clamp 1–100) or `max_wait_seconds` (default 5.0, clamp 0.5–60); `truncated` is true when the max was hit.
- Optional `event_types` passed as comma-joined `types=` query param.
- Live smoke: `HERMES_OPENCODE_LIVE=1 python3 -m pytest tests/test_subscribe_events.py -q -k live` (opt-in). Host/port/password resolved via `config.resolve_service()` (see Configuration).

## launch_session

Launches a new OpenCode agent via the herdr CLI (TUI mode). Registered as tool `launch_session`.

### Parameters
- `agent_name` (string, required): must match `^[a-z][a-z0-9_-]{0,31}$`.
- `model` (string, optional): best-effort `--model <v>` (exact opencode flag NOT verified).
- `reasoning_effort` (string, optional): best-effort `--reasoning-effort <v>`.
- `agent_args` (array of strings, optional): passed verbatim after `--`. Explicit model/effort params are appended before caller args. Do NOT pass `--prompt` here — it breaks herdr's readiness gate (confirmed live 2026-12-05); use `initial_prompt` instead.
- `readiness_timeout` (integer, ms, default 30000, clamp 1000..300000): mapped to `--timeout`; also bounds the session-id poll window.
- `initial_prompt` (string, optional): first prompt, delivered via `herdr agent prompt` once the TUI is interactive-ready. The OpenCode session only comes into existence after the first prompt, so the session-id poll runs after delivery. Omit for a bare TUI (returns `session_pending: true` + guidance note).
- `cwd` (string, optional): workspace working directory (`herdr workspace create --cwd`, must exist). Without it the workspace inherits the herdr server cwd.

### Prerequisites
- `herdr` on PATH (`shutil.which("herdr")`).
- `HERDR_ENV=1` environment variable.

### Behavior
herdr 0.9.5 RPC envelope parsing: `workspace create` (a fresh workspace already has 1 tab + 1 pane; optional `--cwd`) → `agent start` on `result.root_pane.pane_id` → (optional) `agent prompt` with `initial_prompt` → poll `agent get` until `result.agent.agent_session.value` is non-null (the session id appears only after the first prompt is processed; the local model may need 60–90s). Returns JSON: `{"status":"ok","agent_name","workspace_id","tab_id","pane_id","session_id","agent_id","interactive_ready","agent_status","session_pending","note"?}` on success; `{"status":"error","detail",...,"workspace_id"?}` on any failure (never crashes; `workspace_id` on failure lets the caller close the orphan workspace). Never logs credentials.

## pilot_workflow

`pilot_workflow(workflow_name, session_id?, agent_name?, delegate_on_stuck?, max_wait_seconds?)` — verifies a herdr-launched GSD workflow actually launched (or delegates a new session if stuck). Registered as tool `pilot_workflow`.

### Parameters
- `workflow_name` (string, required): GSD workflow name; passed as plain-text opaque prompt (never literal slash-command text).
- `session_id` (string, optional): OpenCode session id. Either `session_id` or `agent_name` is required.
- `agent_name` (string, optional): resolved via `list_sessions` to match `agent` or `id`.
- `delegate_on_stuck` (boolean, default false): if stuck and true, spawn a new replacement session via `launch_session`.
- `max_wait_seconds` (number, default 30, clamp 0.5..60): wall-clock deadline.

### Behavior
Filters events via `subscribe_events` (types: `session.status`, `session.execution.{succeeded,failed,interrupted}`). Returns JSON: `{status:"launched", session_id, events, terminal_events}` when any events arrive; `{status:"stuck", session_id, events, delegated, new_session?}` when deadline elapses with no events; `{status:"error", detail}` when session not found or subscribe/parse failure.

`delegate_new_session` (internal helper) derives a slugified `new_agent_name` (`^[a-z][a-z0-9_-]{0,31}$`, suffixed with short uniqueness tag) and calls `launch_session` with `agent_args=["--prompt", <plain-text workflow prompt>]` — the workflow name is NEVER interpolated as a slash command.

### Caveats
- Live opencode launch flag (`--model`, `--reasoning-effort`, `--prompt` passthrough) is NOT fully verified — herdr/opencode launch not yet smoke-tested end-to-end.
- Live smoke: `HERMES_PILOT_SMOKE=1 python3 -m pytest tests/test_pilot_workflow.py -q -k live` (opt-in).
