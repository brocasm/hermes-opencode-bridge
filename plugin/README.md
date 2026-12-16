# hermes-opencode-bridge

Python Hermes Agent plugin that orchestrates the local `opencode serve` HTTP API (no tmux).

## Layout
- `plugin.yaml` — manifest (name, version, description)
- `__init__.py` — `register(ctx)` registering 14 tools
- `schemas.py` — tool schema dicts
- `tools.py` — tool handlers (return JSON strings)
- `watcher.py` — OpenCode-native SSE wake waiter with API fallback; the gateway runs it as a background terminal with notify-on-complete — it is not a spawned child process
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

Every registered tool schema uses the `{type, description, parameters: {type, properties, required}}` wrapper (Phase 16, hermes-opencode-bridge issue #16), so `tool_call` arguments are schema-guided — declared properties reach the model instead of an empty-schema placeholder. The registered tool count is unchanged (14).

- `health_check` — GET `/api/session`, returns connectivity/session count.
- `list_sessions` — list OpenCode sessions with agent/outcome metadata.
- `list_pending_forms` — list pending ask-user forms for a session.
- `answer_form` — reply to a pending form (or escalate without POSTing).
- `subscribe_events` — bounded one-shot SSE poll (not a wake waiter).
- `launch_session` — launch an agent (herdr default; REST-native in api mode).
- `watch_session` — arm a gateway-run OpenCode-native wake waiter (done/blocked/stale; optional loop through blocked; watch registry + tree coverage; optional issue #17 silent GET-only poll watchdog).
- `prompt_session` — send a prompt to an existing agent (herdr-first); bounded settle window on state_change_seq, fire-and-forget preserved.
- `cancel_watch` — cancel a watch: marks the registry entry `cancelled` synchronously, then signals only a liveness-probe-confirmed live pid (a dead or recycled pid is never signalled: `alive: false, signalled: false`).
- `list_watches` — reads `registry.json` and reports every registered watch with an `alive` flag per pid probe; dead pids are reported, never hidden.
- `close_session` — close a finished bridge agent tab (OpenCode session untouched).
- `oneshot_session` — launch, wait, extract final answer, close tab.
- `pilot_workflow` — verify a GSD workflow launched / delegate if stuck.
- `read_session_messages` — read a session's messages (transcript) on demand, newest-first and read-only: one GET, synthetic `idle` excluded, text verbatim; optional `last_text_only`, `role` filter and `include_tool_parts`.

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

`answer_form(session_id, form_id, answers, answers_file?, escalate?, recommendation?, reason?)` — POSTs the reply to `/api/session/{session_id}/form/{form_id}/reply` with body `{"answer": answers}`.

Contract:
- `answers_file` (string, optional): path to a UTF-8 JSON file holding the non-empty answers object (Phase 16 file escape hatch, issue #16). Used only when `answers` is absent or empty — an explicit non-empty `answers` wins. Missing, empty, unreadable, invalid-JSON, traversal (`..` component), or symlink paths return the structured error payload with guidance BEFORE any HTTP call; never a silent escalate or auto-answer. `escalate: true` still escalates without reading the file.
- If `escalate` is truthy OR `answers` is missing/empty → returns `{status: escalate, recommendation, reason}` WITHOUT POSTing. Never auto-answers on low confidence.
- Success → `{status: ok, replied: true}`.
- Server rejection → `{status: error, detail, http_status}`.
- Missing `session_id`/`form_id` → `{status: error}`.
- Every return carries `rearm` + `next_action` (WAKE-04): ok → `re-arm-fresh` (arm a fresh `watch_session` to catch done, or read the result via `list_sessions`); escalate → `drop` — never auto-answer (AF-7) and do not re-arm until the user decides (a still-pending form wakes immediately on blocked); error → `drop` — inspect the form and session, then decide explicitly.
- `next_action` is plugin-authored guidance (never server text); for watches, the wake payload's own `rearm` stays authoritative.
- **Multi-select forms — one single string per field:** an OpenCode form field declared as a plain string refuses a list answer with `FormInvalidAnswerError: Expected string for form field: <field>` (E-18, observed 2026-12-07). Send a multi-selection as a single joined string per field, never an array.

Host/port/password via `config.resolve_service()` (see Configuration).

## subscribe_events

`subscribe_events(session_id, max_events?, max_wait_seconds?, event_types?)` — consumes `GET /api/event` SSE stream, filtered to `data.sessionID == session_id`. Returns `{"status": "ok", "count": N, "events": [...], "truncated": bool}` (or `{"status": "error", "detail": ...}`).
- Heartbeat/comment lines (`: ...`) and non-matching frames are skipped server-side; `server.connected` frames carry no `sessionID` and are ignored.
- Bounded: stops at `max_events` (default 20, clamp 1–100) or `max_wait_seconds` (default 5.0, clamp 0.5–60); `truncated` is true when the max was hit.
- Optional `event_types` sent as **repeated** `types` query parameters (`?types=a&types=b`, two-tuple list) — a single joined `types=` value is rejected by OpenCode v2.4.5 with HTTP 400 (09-RESEARCH.md Pitfall 7). With no filter the request is unchanged.
- Live smoke: `HERMES_OPENCODE_LIVE=1 python3 -m pytest tests/test_subscribe_events.py -q -k live` (opt-in). Host/port/password resolved via `config.resolve_service()` (see Configuration).

> **One-shot poll, not a wake (issue #2).** This tool collects events for up to `max_wait_seconds` during the call and then returns — it registers nothing, so nothing re-invokes it between turns. It cannot wake Hermes on `done`/`blocked` by itself. For an event-driven wake use `watch_session` (the gateway-run OpenCode-native SSE waiter + notify-on-complete). Also note `session_id` must be an OpenCode session id (`ses_...`): passing a herdr workspace id (`w14`) yields `count: 0` immediately — resolve the workspace's agent/session first (`herdr agent list` → `agent_session.value`).

## launch_session

Launches a new OpenCode agent via the herdr CLI (TUI mode). Registered as tool `launch_session`.

### Parameters
- `agent_name` (string, required): must match `^[a-z][a-z0-9_-]{0,31}$`.
- `model` (string, optional): best-effort `--model <v>` (exact opencode flag NOT verified).
- `reasoning_effort` (string, optional): best-effort `--reasoning-effort <v>`.
- `agent_args` (array of strings, optional): passed verbatim after `--`. Explicit model/effort params are appended before caller args. Do NOT pass `--prompt` here — it breaks herdr's readiness gate (confirmed live 2026-12-05); use `initial_prompt` instead.
- `readiness_timeout` (integer, ms, default 30000, clamp 1000..300000): mapped to `--timeout`; also bounds the session-id poll window.
- `initial_prompt` (string, optional): first prompt, delivered via `herdr agent prompt` once the TUI is interactive-ready. The OpenCode session only comes into existence after the first prompt, so the session-id poll runs after delivery. Omit for a bare TUI (returns `session_pending: true` + guidance note).
- `cwd` (string, optional): agent working directory (`herdr tab create --cwd`, must exist). Without it the tab inherits the herdr server cwd.

### Prerequisites
- `herdr` on PATH (`shutil.which("herdr")`).
- herdr **server** reachable — probed at runtime via `herdr agent list` (a lightweight CLI call with a 5s timeout). herdr runs as a standalone server, so the CLI works from any process, including Hermes sessions spawned from chat platforms (Discord/Telegram/API) that are NOT inside a herdr pane. `HERDR_ENV=1` is no longer required; when set it is kept as an optional fast-path that skips the probe.
- Probe failure → `{"status":"error","detail":"herdr server not reachable (tried: herdr agent list): ..."}` — never an env complaint.

### Behavior
herdr 0.9.5 RPC envelope parsing: ensure the **shared bridge workspace** (`hermes-bridge`, auto-created once, never closed — see below) → `tab create --workspace <id> --label <agent_name>` (optional `--cwd`) → `agent start` on `result.root_pane.pane_id` → (optional) `agent prompt` with `initial_prompt` → poll `agent get` until `result.agent.agent_session.value` is non-null (the session id appears only after the first prompt is processed; the local model may need 60–90s). Returns JSON: `{"status":"ok","agent_name","workspace_id","tab_id","pane_id","session_id","agent_id","bridge_workspace":true,"interactive_ready","agent_status","session_pending","launch_mode","note"?}` on success; `{"status":"error","detail",...,"workspace_id","tab_id"?}` on any failure (never crashes; close the orphan **tab** via `close_session` — never the shared workspace). Never logs credentials.

### Bridge workspace topology (herdr mode)

All herdr-launched agents live as **named tabs** (label == `agent_name`) inside ONE shared workspace `hermes-bridge` (`HERMES_BRIDGE_WORKSPACE` overrides the label). The workspace is ensured lazily (file-locked double-check, safe under parallel launches) and **never closed by the bridge** — finishing a task closes only its tab (`close_session`, or `oneshot_session` automatically). Tabs whose agent is `idle`/`done` and whose OpenCode session has not been updated for > 24h (`HERMES_IDLE_TAB_TTL_MS`) are garbage-collected opportunistically at each launch/close — token-free; only the herdr tab is closed, the OpenCode session's lifetime stays governed by OpenCode's own config.

### Launch mode: herdr (default) vs api (issue #4)

`HERMES_LAUNCH_MODE` selects how new sessions are launched:

- **`herdr`** (default; unset/invalid → herdr): the TUI flow above. Avoids the OpenCode subagent shell-tool freeze (#6573) and gives a readiness gate + session-id discovery.
- **`api`**: REST-native launch, no herdr at all — `POST /session {"agent", "model"?}` → `POST /session/{id}/prompt {"text": initial_prompt}`. Same JSON contract (`workspace_id`/`tab_id`/`pane_id` are `null`, `launch_mode: "api"`, `api_agent` names the agent actually used, `interactive_ready: true`). Live smoke: `HERMES_API_SMOKE=1 python3 -m pytest tests/test_launch_session.py::test_api_live_smoke -q` (works with herdr off PATH).

Verified-live api-mode facts (2026-12-06) — read before relying on it:

- The session `agent` must be an **existing** OpenCode agent (`HERMES_API_AGENT`, default `build`): an arbitrary label is accepted at creation but the first prompt ends `outcome: failed` with zero tokens. `agent_name` stays a bridge-level label; the response `note` says which agent was used.
- `directory` in the POST body is **silently ignored** — the session inherits the opencode server cwd. `cwd`, `agent_args` and `reasoning_effort` are likewise ignored in api mode, but each is reported in the response `note` (never silently dropped).
- `model` accepts `"<provider>/<id>"` (mapped to `{"id", "providerID"}`) or a bare id.
- Completion signal: a session is done only when `time.idle` is STRICTLY greater than `time.busy` — the terminal predicate is `idle > time.busy`, the SAME shared predicate governing the watch waiter and the tool-side status check. An `idle` equal to or older than the latest `busy`, and a never-run session, are NOT done; a terminal `outcome` (e.g. `outcome: succeeded`) corroborates but never gates terminality. `oneshot_session` in api mode polls exactly this (+ pending forms for `blocked`).

`oneshot_session` honors the same mode: herdr → `agent wait`, then closes its tab (`tab_closed`; `workspace_closed` kept as alias); api → poll loop above, no tab to close (`tab_closed: false`).

## watch_session

`watch_session(session_id?|agent_name?, until?, timeout_ms?, watch_mode?, loop_through_blocked?, watch_id?, tree?, stale_after_ms?, poll?, poll_base_s?, poll_jitter_s?, poll_stagnation_ms?)` — arms a background wake waiter so the orchestrator (Hermes) is woken when a session finishes or blocks. Registered as tool `watch_session`. `launch_session` is fire-and-forget (no wake hook); pair the two:

1. `launch_session(...)` → `{agent_name, session_id}`
2. `watch_session({session_id})` → `{"status":"armed","session_id","agent_name","watch_mode","until","timeout_ms","loop_through_blocked","handle":"watch-<session_id>","pid":null,"command","wake_requires":"terminal(background=true, notify_on_complete=true)","rearm","next_action"}`
3. Run `command` as a gateway **background terminal** with `notify_on_complete=true` → the gateway wakes Hermes when the waiter exits. The gateway's own process timeout must be at least the waiter's `timeout_ms` plus a **5-minute margin**, so the gateway never kills the waiter before its own budget — the 30-minute default `timeout_ms` therefore needs at least a 35-minute gateway process timeout.

### Parameters
- `session_id` (string, optional; **preferred**): OpenCode session id (`ses_...`). In the default `opencode` mode the waiter watches this session directly — no herdr involved.
- `agent_name` (string, optional): agent label from `launch_session`. Resolved to a session id via the OpenCode session list (`list_sessions`, agent/id match); herdr `agent list` is only a fallback. Required only for `watch_mode="herdr"`.
- `watch_mode` (`"opencode"` default | `"herdr"`): `opencode` = OpenCode-native python waiter on the OpenCode SSE stream; `herdr` = legacy `herdr agent wait` waiter (compatibility path for herdr-launched manual agents).
- `until` (array of strings, default `["done", "blocked"]`): statuses to wait for. Valid: `idle | working | blocked | done | unknown | stale`. `stale` (WAKE-11) is OpenCode-mode only — herdr rejects it — and wakes when the session's `time.updated` age exceeds `stale_after_ms`. In herdr mode each becomes a repeat `--until` flag.
- `timeout_ms` (integer, ms, default 1800000, clamp 1000..86400000): waiter timeout; the waiter exits non-zero on timeout. In loop mode it is the TOTAL lifetime of the whole blocked→done arc — no separate loop timeout exists.
- `loop_through_blocked` (boolean, default **false**, per-call — no persistent config): opt in to the bounded-loop arc — the waiter does NOT wake on blocked, waits for form resolution, and emits exactly one wake for the whole blocked→done arc. `watch_mode: "opencode"` only; herdr rejects the flag. See [Loop mode (opt-in)](#loop-mode-opt-in).
- `watch_id` (string, optional): registry key for this watch — charset `^[A-Za-z0-9_-]+$`, default `watch-<session_id>`. The watcher persists its registry entry (pid, session_id, until, status, generation) under `~/.local/state/hermes-opencode-bridge/watches/registry.json` keyed by `watch_id`; the tool threads it into the armed argv as `--watch-id`. A re-arm of the same `watch_id` REPLACES the entry (generation+1) rather than adding a second watch, and the displaced waiter exits as a labeled non-event (status `cancelled`), not a wake. OpenCode mode only — herdr rejects `watch_id`.
- `tree` (boolean, default **false**, per-call — no persistent config): opt in to tree coverage (WAKE-10) — resolve the session's FULL parentID descendant closure at arm time and watch root ∪ descendants (the watcher's `--tree` flag). OpenCode mode only — herdr rejects the flag. See [Tree coverage](#tree-coverage).
- `stale_after_ms` (integer, ms, default 1800000, clamp 1000..86400000): liveness threshold used ONLY when `until` contains `stale` (WAKE-11); threaded into the armed argv as `--stale-after-ms`. OpenCode mode only — herdr rejects `stale`. See [Liveness (stale)](#liveness-stale).
- `poll` (boolean, default false) — **issue #17: silent status-poll watchdog mode**. The SSE stream stays the default and is byte-for-byte unchanged when this flag is absent; with `poll: true` the waiter replaces the SSE subscription with a GET-only status-poll loop — **no LLM call, zero POSTs, nothing auto-answered (AF-7)**. Per-watch parameters (stored in the watch's registry entry, never shared constants): `poll_base_s` (number, default 15.0, clamp 0.05..3600), `poll_jitter_s` (number, default 15.0, clamp 0..3600 — every interval lands in `[base, base+jitter]`, drawn per tick), and `poll_stagnation_ms` (integer, ms, default 1800000, clamp 1000..86400000). Wake rules: a terminal outcome → `done` (exit 0); a pending form or permission confirmed on TWO consecutive readable polls → `blocked` (exit 0, informational only — never auto-answered); stagnation → `stale` (exit 2: outcome null, `time.busy` still set, `time.updated` frozen strictly past the threshold, no active child). A compact fingerprint (outcome, time.busy, time.idle, time.updated, active child count, pending form count, pending permission count) is compared per poll and NOTHING is emitted while it is unchanged, or when a gate appears and disappears within one poll interval. Every poll wake carries an additive `poll` tail (`fingerprint`, `reason`, `poll_count`, `gate_id?`) appended LAST (after `catchup`/`catchup_reason`) — non-poll wakes stay byte-identical. The poll waiter shares the watch registry with the SSE waiter (`"mode": "poll"` / `"mode": "sse"` markers): cross-mode dedup means an SSE watch and a poll watch on the same session id never double-wake. OpenCode mode only — herdr mode, `tree` and `loop_through_blocked` reject the flag with plugin-authored errors.

### Behavior (default: opencode mode)
The tool **returns argv and spawns nothing** — the gateway owns the runtime. It returns `{status:"armed", agent_name, session_id, watch_mode:"opencode", until, timeout_ms, handle:"watch-<session_id>", pid:null, command, wake_requires, rearm, next_action}`. The `command` is `python <plugin>/tools.py watch --session-id <id> --until done,blocked --timeout-ms <ms>` (by file path, not `-m`, so it works from any cwd); the gateway runs it as a background terminal with `notify_on_complete=true`. The waiter (`plugin/watcher.py`) subscribes to `GET /event` with repeated `types` params and exits **0** on a done/blocked match (terminal event, API-fallback check, or arc-end done in loop mode), **2** on timeout, **3** when the session is unreachable. **Token-free while waiting** — plain HTTP, no LLM; the LLM runs only at the wake. The live server sends a `: heartbeat` comment every 15 s; the 25 s read timeout sits above it and a per-line deadline check keeps a quiet stream inside its budget, so `timeout_ms` is honored on quiet streams (exit 2, not 3). Watch lifecycle (WAKE-07/08): every armed watch persists a registry entry under `~/.local/state/hermes-opencode-bridge/watches/` (`registry.json` + `<watch_id>.cursor.json`); `cancel_watch` cancels a watch (registry marked `cancelled` synchronously, then a signal only to a liveness-probe-confirmed live pid) and `list_watches` reports every registered watch with an `alive` flag; re-arming the same `watch_id` replaces the entry and the displaced waiter exits as a labeled non-event. `stale`, `cancelled` and `parent_supervising` are additive status values on exit **2** — the exit codes remain **0/2/3**. See [Cancelling and listing watches](#cancelling-and-listing-watches).

### Loop mode (opt-in)
`loop_through_blocked` (boolean, default **false**, per-call — there is NO persistent config or env switch) changes the wake contract from "wake on the first target state" to **exactly one wake for the whole blocked→done arc**. Set it per `watch_session` call when you want the orchestrator woken once at done, not again at every form block.

- **The arc:** listen → the session blocks (form.created in-stream / API pending form) is recorded as a waypoint — `blocked_reached: true`, `last_status: "blocked"` — and is **not** a wake → the watcher waits for form resolution (`form.replied` / `form.cancelled` / `permission.replied` in-stream, with the read-only API form-poll as fallback; it never answers the form — AF-7) → `last_status: "working"` → keeps listening → **done** is the single wake (exit 0).
- **One wake per arc, never at blocked:** in loop mode a blocked state never wakes the orchestrator; `until` implicitly gains `done` (the tool appends it when missing). Non-loop payloads are unchanged.
- **Single budget:** `timeout_ms` is the TOTAL lifetime of the whole blocked→done arc (D-05) — there is no separate loop timeout knob.
- **Mid-arc expiry (D-06):** if the budget expires while the arc is inside a blocked phase (no done seen), the waiter exits **2** with `status: "timeout"`, `detail: "global timeout mid-arc"`, `last_status: "blocked"`, `blocked_reached: true`, the arc's `form_confirmed`, and `rearm: "drop"`. Its `next_action` says to inspect the session state and decide explicitly — Hermes must NOT re-arm automatically.
- **Already-blocked arming:** arming loop mode on a session that is already blocked enters the arc instead of waking `blocked` immediately — the watcher polls the form API until the pending-form list is confirmed empty, then listens for done under the same budget.
- **Additive keys:** loop-mode results carry `loop_through_blocked`, `last_status`, `blocked_reached` AFTER the contractual field set (single-line JSON, D-04); `form_confirmed` stays additive (D-07). The `rearm` enum is unchanged: `re-arm-fresh | drop`.
- **opencode-only:** `watch_mode: "herdr"` rejects `loop_through_blocked` (`status: "error"`, detail: `loop_through_blocked is only supported in watch_mode='opencode'`).

### Arm-time behavior
`watch_session` checks the session's CURRENT state before it subscribes. If the session is **already done** or **already blocked** (a pending form), the waiter exits **0 immediately** with `detail: "already in target state"` — it never waits for a transition that already happened (issue #5). An already-done session wakes `done` with `rearm: "drop"`; an already-blocked session wakes `blocked` with `rearm: "re-arm-fresh"` and `form_confirmed: true`.

An idle parent is NOT automatically done: when the session is idle but at least one descendant is still ACTIVE — inside the WAKE-10 descendant closure, `time.busy` set, no `time.idle`, no terminal `outcome`, and `time.updated` STRICTLY greater than the parent's `time.idle` — the waiter classifies the wake `parent_supervising` on exit **2** instead of the arm-time done exit. Its `next_action` forbids BOTH re-prompting the parent and re-arming the same watch and points at `tree.children`, so the orchestrator waits on the active child instead. A descendant carrying a terminal `outcome` is never active regardless of timestamps, and zero active children keeps the existing done wake byte-for-byte unchanged.

### Re-arm guidance
The armed return carries `rearm` + `next_action` (WAKE-04): `re-arm-fresh` by default, `drop` when `loop_through_blocked` is on (the arc ends with one wake at done, so no re-arm is expected). The **wake payload's own `rearm` is authoritative** — it overrides the arm-time hint: `drop` means do NOT re-arm (the session is finished or the watch expired); `re-arm-fresh` means answer the pending form first (`list_pending_forms` → `answer_form`) and only then arm a fresh watch. Blindly re-arming a done session is exactly the wake loop this guidance exists to prevent (research Pitfall 5). Both fields are plugin-authored constants — never server text.

### Tree coverage
`tree: true` (the watcher's `--tree` flag) resolves the session's FULL parentID descendant closure at arm time from ONE `GET /api/session` scan — the children route does not exist (negative probe 2026-12-08), the parentID scan IS the mechanism. The root itself is excluded from the descendant set; root ∪ descendants are watched ONCE by the single waiter (no per-session fan-out). Arm time sweeps forms AND permissions across the whole set and names the owning session in `tree.sweep.hit`. `tree.coverage` is `full` (every descendant resolved and swept) or `degraded` (a scan failed — the payload says so; never silently partial). The `tree` payload carries `root`, `resolved`, `coverage`, `fired_session_id`, `sweep` (`checked`, `forms`, `permissions`, `coverage`, `hit`), and — ONLY when at least one child is active — `children`: the active descendants as flat `{id, agent}` descriptors; membership and count are contractual, order is not. OpenCode mode only — herdr rejects the flag.

### Tree coverage suppression (arm boundary)
In tree mode, a member event (not the root) created **before the arm boundary** is dropped without a wake and without advancing the cursor — PROVIDED both the arm-time list scan and the gate sweep parsed (`full`). The arm boundary is the newest `time.updated` observed on the watched set at arm time, clamped to the local clock (`min(high_water, _now_ms())`) and persisted as `tree_arm_high_water` in the watch cursor. The boundary is stamped once per arm and never re-stamped by a reconnect or `session.created` refresh.

**Fail-open conditions:** a degraded session scan, a degraded arm-time sweep, or a missing/zero event timestamp never suppresses — the event reaches the existing (corroborating) path. A permission still present on the pending-list routes still wakes (corroboration per the permission paragraph above); a pre-arm permission is **never auto-answered** (no reply POST — the pre-arm path is GET-only). Root-only watches are unchanged: no suppression branch runs with `--tree` off, and the cursor gains no `tree_arm_high_water` key.

### Liveness (stale)
`--until stale` + `--stale-after-ms` (default 1800000 = 30 min) wakes when the session's `time.updated` age is STRICTLY greater than the threshold. The age comes from `time.updated` only — never event arrival, never SSE heartbeats. Missing `time.updated` falls back to `time.created`; both missing is treated as fresh (no wake). The `stale` payload carries `age_ms`, `threshold_ms`, and `source` (`updated` | `created` | `none`). OpenCode mode only — herdr rejects `stale`.

### Poll watchdog (issue #17)
`poll: true` swaps the SSE subscription for a silent GET-only status-poll loop — same gateway background-terminal + notify-on-complete paradigm, no resident daemon, no LLM call, zero POSTs (AF-7). Per-watch parameters live in the watch's registry entry: `poll_base_s` (default 15.0, clamp 0.05..3600), `poll_jitter_s` (default 15.0, clamp 0..3600; every interval lands in `[base, base+jitter]`, drawn per tick), `poll_stagnation_ms` (default 1800000, clamp 1000..86400000). Wake rules: terminal outcome → `done` (exit 0); a pending form/permission confirmed on TWO consecutive readable polls → `blocked` (exit 0, informational — never auto-answered); stagnation (outcome null, `time.busy` set, `time.updated` frozen strictly past the threshold, no active child) → `stale` (exit 2, the existing stale result shape). Silent by default: a compact fingerprint (outcome, time.busy, time.idle, time.updated, active child count, pending form count, pending permission count) is compared per poll and NOTHING is emitted while it is unchanged, or when a gate appears and disappears within one poll interval. Every poll wake carries an additive `poll` tail `{fingerprint, reason, poll_count, gate_id?}` appended LAST (after `catchup`/`catchup_reason`) — non-poll wakes stay byte-identical. Registry markers `"mode": "poll"` / `"mode": "sse"` drive cross-mode dedup: an SSE watch and a poll watch on the same session id never double-wake (a live sibling on the other mode suppresses the new arm as a labeled `cancelled` non-event). OpenCode mode only — herdr mode, `tree` and `loop_through_blocked` reject the flag with plugin-authored errors; a rejected per-watch parameter value is likewise a plugin-authored `status: error` before any argv or request.

### Permission gates
While waiting, the watcher also watches permission requests; a wake carries `gate: "form" | "permission"`. A permission in the pinned SAFE class is auto-answered with `once` WITHOUT a wake (`auto_answered: "once"`); everything else escalates with `auto_answered: false` and the `permission_id`. `always`/`reject` are PO-only decisions, made via the `answer-permission` CLI — the watcher never applies them. Before ANY reply the watcher re-checks `GET /session/{id}/permission/{requestID}` — a request can self-resolve (E-21). **Corroboration (WAKE-07):** before ANY permission escalation wake the watcher re-reads BOTH pending lists — `GET /session/{id}/permission` and `GET /permission/request` — because a stale or replayed `permission.asked` can arrive after the server already cleared the request. A request present on either list escalates as today; only when BOTH lists are confirmed readable and EMPTY is the wake suppressed (no wake, the persisted cursor advances, the watcher keeps listening); any unreadable route escalates (fail-closed — never a silent suppress). These re-reads are GET-only (no reply POST). **Settle window (issue #8):** before ANY permission escalation wake the watcher sleeps a bounded settle window — `PERMISSION_SETTLE_S` (default 5.0 s, override with the `HERMES_PERMISSION_SETTLE_S` env var, a non-negative finite float; invalid/unset falls back to the default) — so a transient gate that self-resolves between the trigger event and the wake is never surfaced. The sleep is clamped to the remaining watch budget (`timeout_ms` deadline) and re-checks displacement: a deadline passed mid-settle exits 2 as a timeout, a cancelled/replaced watch exits 2 as the `cancelled` non-event — never a late blocked wake. After the window the watcher re-corroborates the frame's OWN request id on BOTH pending lists AND re-reads the form list: gone + no form → suppressed (no wake, cursor advanced, keep listening); a form confirmed pending → blocked FORM wake (`gate: "form"`, `form_confirmed: true`, no `permission_id`); still present or unreadable → fail-closed blocked permission wake as today. The settle is GET-only (zero POSTs on every path) and runs exactly once per escalation wake (including pre-arm gates); the `auto_answered`/`skip` paths never settle. Forms are NEVER auto-answered (AF-7).

### Catch-up
Between the arm-time check and the SSE subscription the waiter does a best-effort catch-up so a transition that already happened is not missed. `catchup` is `log-replay` (events replayed from the persisted cursor via the experimental event-log route), `state-check` (a fresh API state check — the reliable path, used whenever log replay is unavailable, empty, or capped), or `none` (no cursor / nothing to replay). `catchup_reason` explains the choice (`no-cursor`, `replayed`, `empty-log`, `non-sse`, `replay-error`, `capped`). Catch-up is never silent — the payload always says which path ran.

### Cancelling and listing watches
- `cancel_watch` — marks the registry entry `cancelled` synchronously, then signals ONLY a liveness-probe-confirmed live pid; a dead or recycled pid is never signalled (`alive: false, signalled: false`).
- `list_watches` — reads `registry.json` and reports every registered watch with an `alive` flag per pid probe; dead pids are reported, never hidden.
- CLI siblings (NOT registered tools): `answer-permission` and `list-permissions` are subcommands of `tools.py`, dispatched next to `watch`. They are deliberately absent from the tool registry, so the registration count stays at **fourteen**.

The permission CLI publishes a TOTAL exit contract: exit code 0 with exactly one parseable JSON line on success; exit code 3 with exactly one JSON line on ANY error — invalid ids, HTTP rejection, unreachable service, argparse usage errors included (never a usage dump, never exit 2). `always`/`reject` are PO-only decisions; the CLI is never a registered tool.

```sh
python plugin/tools.py list-permissions [--session-id <session-id>]
python plugin/tools.py answer-permission --session-id <session-id> --request-id <request-id> --decision once|always|reject [--message <text>]
```

### Wake payload contract
Every wake is **one line of JSON** (WAKE-06/D-04). The ten contractual keys appear in this fixed essentials-first order: `status, matched, session_id, rearm, fired_event, outcome, form_confirmed, until, detail, next_action` — the D-04 snapshot and the `rearm` decision precede the free-text `detail`, so gateway truncation can never eat them. `rearm` is the two-value enum `re-arm-fresh | drop`; `next_action` is plugin-authored (never server text); `detail` is bounded (300 chars, CR/LF stripped). Loop-mode fields (`loop_through_blocked`, `last_status`, `blocked_reached`) appear only AFTER the contractual ten. The Phase-10 additive tail follows them, in this order: `stale`, `tree`, `parent_last_message`, `parent_last_message_id`, `gate`, `auto_answered`, `permission_id`, `catchup`, `catchup_reason` — `tree` carries `root`, `resolved`, `coverage` (`full` | `degraded`), `fired_session_id`, `children`, and `sweep` (`checked`, `forms`, `permissions`, `coverage`, `hit`); `stale` carries `age_ms`, `threshold_ms`, and `source` (`updated` | `created` | `none`); `parent_last_message` is the parent's newest assistant `type:text` text from `GET /session/{id}/message?order=desc` (synthetic `type: idle` entries and `type: reasoning` parts skipped), at most 600 code points with CR/LF stripped — both enrichment keys ride ONLY parent-supervising wakes and are OMITTED entirely, never fabricated, when the message call fails or returns no text, the wake still emitted exactly once with the same exit code; `gate` is `"form" | "permission"`; `auto_answered` is `"once"` or `false`; `permission_id` names the request when a permission gate escalates; `catchup` is `log-replay | state-check | none` and `catchup_reason` explains it. All nine keys are additive — a wake without them is still a valid contract wake. Under the gateway's default `concise` verbosity only one line plus a failure tail is guaranteed — set `HERMES_BACKGROUND_NOTIFICATIONS=result` (or `all`) when the full payload is wanted.

### Confirmed vs unconfirmed pending form
The `form_confirmed` field disambiguates a `blocked` wake:
- `form_confirmed: true` — a pending form was **seen** (by the API check or an in-stream `form.created` event). Trust it; `list_pending_forms` → `answer_form`.
- `form_confirmed: false` — the form check **failed** (endpoint unreachable after retries). The session is *tentatively* blocked but unconfirmed. **Verify with `list_pending_forms` before answering**; never auto-answer (AF-7). The `next_action` carries this verify-first guidance.

> **Native-waiter-only re-arm rule.** Re-arm **always** via `watch_session`, never an ad-hoc SSE/polling script — the native-waiter-only discipline (issue #5 repro: a hand-rolled poller misses the arm-time state and the transition). The native waiter does the arm-time check, enforces one deadline, and wakes exactly once.

> **Why not herdr?** herdr is only a *launch* workaround (OpenCode #6573 shell-tool freeze with REST-only creation). Watching is an OpenCode-native concern — once OpenCode is patched and launching goes fully REST-native, this watcher keeps working unchanged. `watch_mode="herdr"` remains as an explicit compatibility fallback.

On a `blocked` wake, check the payload's `form_confirmed` first: `true` means a pending form was seen — `list_pending_forms(session_id)` → `answer_form(...)`; `false` means the form check failed — verify with `list_pending_forms` before answering and never auto-answer (AF-7). Answer only after the user/orchestrator decision, then re-arm `watch_session` **only when the wake said `rearm: "re-arm-fresh"`** — `drop` forbids a re-arm. On a `done` wake, read the outcome via `list_sessions` / session messages — or use `oneshot_session` when the answer is wanted in a single tool call.

> **Syntax pitfall (herdr mode only):** `--until` takes ONE status per flag and must be **repeated** per state. `--until done blocked` fails with `unknown option: blocked`. Correct: `--until done --until blocked`.

## Verifying the wake contract

The wake contract is a **deployment** property: a live result from a stale install is meaningless (research Pitfall 6). The install root is a deployment target and is **never edited directly** — the flow is always repo → sync → reload → verify.

1. **Offline suite** (no live flags): `env -u PYTHONPATH .venv/bin/python -m pytest tests/ -x` — the full repo suite; any failure halts the gate. Current baseline: **410 passed, 16 skipped** (the 16 are live opt-ins, see step 2 and 4/5). The project venv is Python **3.14.9**, built from the Hermes toolchain interpreter so it matches the interpreter the gateway runs the plugin with. Always name the interpreter and unset `PYTHONPATH`: the gateway shell exports a 3.14 `site-packages` path, and running `/usr/bin/python3` (3.12) under it dies on `_pydantic_core … unknown location` — an ABI mismatch, not a code bug.
2. **Live watcher suite** (opt-in): `HERMES_OPENCODE_LIVE=1 python3 -m pytest tests/test_watcher.py -x` — the live enum drift guard (`test_live_enum_contains_table`) runs against the real v2.4.5 server resolved from the state file on **port 49374** (never the 4096 fallback). A skipped live node is a gate failure, not a pass.
3. **Deployment gate** — one-way sync, then prove the copy:
   - `rsync -a --exclude '__pycache__' plugin/ "$HOME/.hermes/plugins/hermes-opencode-bridge/"` (tracked repo is the source; the install tree is never the source of truth).
   - `diff -rq plugin/ "$HOME/.hermes/plugins/hermes-opencode-bridge/" -x __pycache__` must print nothing.
   - Tool baseline: `grep -v '^\s*#' plugin/__init__.py | grep -c 'ctx.register_tool('` must be **14** in both the tracked and the installed `__init__.py` (phase 15 (D-01) restores `prompt_session` — supersedes the phase-14 13-tool lock for `read_session_messages` and the phase-10 count; the `watch` / `answer-permission` / `list-permissions` CLI subcommands stay unregistered).
   - Reload (MANUAL human step — never automated by the plugin): `hermes gateway restart` (or a fresh Hermes session), confirmed with `hermes gateway status` — required before any *manual* live orchestration through the agent's tool list and before any live suite is trusted. The pytest runs below use their own interpreters. Notify caveat: `notify_on_complete` fires on ANY exit, so a cancelled or replaced waiter may still deliver a gateway notification — it carries status `cancelled` with `rearm: "drop"` and a no-action `next_action`, and `cancel_watch` already recorded the cancellation synchronously, so a stray notification has no live watch behind it.
4. **Live watcher round-trip** (opt-in): `HERMES_WATCH_OPENCODE_SMOKE=1 python3 -m pytest tests/test_launch_session.py::test_watch_opencode_live_smoke -x` — api-mode launch → `watch_session` arm → run the returned waiter command → exit 0 on a real session reaching done. This is the real-installation proof of the wake chain.
5. **End-to-end smoke** (opt-in): `HERMES_REAL_SMOKE=1 python3 -m pytest tests/test_smoke_e2e.py -x` — a real launch plus an ask-user form against the **installed** copy. It polls `list_pending_forms` directly (never `watch_session`), so it proves the launch/form path and the gateway pairing, not the watcher wake chain (step 4 does that). A skipped smoke is a failure — fix the environment, never record a skip as success.

## prompt_session

`prompt_session(agent_name?|session_id?, prompt, prompt_file?, settle_timeout_ms?)` — send a prompt to an EXISTING bridge agent; registered as tool `prompt_session`. The structured replacement for per-campaign scratch wrappers: the prompt is a JSON string argument passed verbatim as ONE `herdr agent prompt <target> <prompt>` argv token (multi-line/quotes/backticks safe, never shell-interpolated). For a NEW agent use `launch_session(initial_prompt=...)` instead.

**herdr-only** — LAUNCH/RESUME EXCEPTION: herdr first, and the REST API is NOT attempted here (`POST /session/{id}/prompt` historically cannot resume a session blocked on a running shell tool; no proof of a fix in opencode 2.5.1). REST `api` mode is unchanged: `prompt_session` never runs in api mode and api mode carries no settle fields.

### Parameters
- `agent_name` (string, optional): existing agent name (tab label), must match `^[a-z][a-z0-9_-]{0,31}$`.
- `session_id` (string, optional): OpenCode session id (`ses_...`); resolved to the agent via `herdr agent list` when `agent_name` omitted. A strict `ses_...` shape gate runs BEFORE any herdr call.
- At least one of `agent_name` / `session_id` is required.
- `prompt` (string): non-empty; sent verbatim as a single argv token. When absent or empty, `prompt_file` supplies the payload — an explicit non-empty `prompt` wins. **Schema contract note (IN-05):** `PROMPT_SESSION_SCHEMA` keeps `required: ["prompt"]` (D-08 lock — no required-list change sanctioned in phase 16), so omitting `prompt` is intentionally OUTSIDE the schema contract: the `prompt_file` hatch is an advanced escape route reachable only by an orchestrator-driven call that deliberately omits the required argument (a schema-guided model always emits the inline `prompt`). It bypasses schema-required enforcement — NOT the handler's validation (the file path discipline, UTF-8, and cap guards all still apply).
- `prompt_file` (string, optional): path to a UTF-8 file whose entire contents are sent verbatim as the single herdr prompt argv token (Phase 16 file escape hatch, issue #16). The read is synchronous and bounded: missing, empty, unreadable, invalid-UTF-8, traversal (`..` component), symlink, or oversize (> 1 MB) paths return a structured error with ZERO herdr calls.
- `settle_timeout_ms` (integer, default **3000**): the settle-window bound in ms. Positive integer only — bool, float, string, 0 or negative return a structured error BEFORE any herdr call (validated before `shutil.which` and any RPC). Explicit `null` resolves to the default.

### Behavior (bounded settle window — WAKE-14/15/17)
1. Pre-prompt `herdr agent get` captures `state_change_seq_before` (best-effort — may be `null` when the snapshot fails).
2. Exactly one `herdr agent prompt <target> <prompt>` sends the prompt — fire-and-forget preserved (the tool never waits for task completion, only for dispatch observability).
3. Bounded settle loop: poll `herdr agent get <target>` every **250 ms** until `state_change_seq` STRICTLY exceeds `state_change_seq_before` or the deadline expires. The deadline is checked before sleeping and each sleep is clamped to the remaining time (never blocks past the configured bound). Equality is NOT settled; a `null` before-value never settles; poll failures degrade to the timeout path and never raise.

### Response fields
Preserved installed keys — `status, sent, agent_name, session_id, state_change_seq_before, mode ("herdr"), note` — plus additive:
- `state_change_seq_after` — the last observed seq (reported even on timeout).
- `agent_status` — the last observed status string.
- `settled` — true only on a strict seq increase within the window.
- `reason: "settle_timeout"` — added ONLY on the timeout path; timeout never raises an exception.
- `session_id` is additively backfilled from the observed agent payload (`agent_session`) when the caller omitted it; a caller-supplied `session_id` is never overwritten.

### Child enumeration (WAKE-16 — best-effort)
After the settle loop resolves (both settled and timeout paths), exactly ONE read-only `GET /session` scan runs. Fresh children — `outcome` falsy, `parentID` equal to the resolved session id, the parent itself excluded — are returned as `fresh_children: [{id, agent, title}]`, newest `created` first (id-descending tiebreak); a single child is still a one-element array. Zero fresh children, a failed scan, or no resolvable session id → `child_enumeration: "inconclusive"` — never "no delegation", never an error; a scan failure never changes `settled`. When no session id is resolvable the scan does not run at all (zero HTTP requests — never fabricate a scan).

### Residual race & causality (the durable lesson — issue #15)
- **Residual race:** a child may still appear AFTER the window; callers must re-enumerate (`list_sessions` / a fresh GET) before re-prompting — settling is not a guarantee that delegation is complete.
- **Causality note:** settling proves dispatch observability only — ANY agent activity bumps `state_change_seq`, so it is not prompt-specific causality.

### Read-only guarantee (WAKE-18)
One call issues exactly one `herdr agent prompt` (the initial send), N read-only `herdr agent get` polls, and one `GET /session` — zero `POST /session`, zero form replies, no gate auto-answer (AF-7). Pinned by `test_prompt_session_never_posts_to_rest_api` and the phase-15 request-log tests. The `launch_session` / `watch_session` / `answer_form` / `read_session_messages` contracts are unchanged.

## close_session

`close_session(agent_name?|session_id?)` — closure of a finished interactive agent: closes its **tab** in the shared `hermes-bridge` workspace (never the workspace itself). Registered as tool `close_session`. The OpenCode session is NOT deleted — its lifetime is governed by OpenCode's own config; this only removes the herdr TUI tab (and the agent process inside it). Also runs the idle-tab GC (>24h, `HERMES_IDLE_TAB_TTL_MS`) opportunistically.

### Parameters
- `agent_name` (string, optional): tab label == agent_name. 
- `session_id` (string, optional): resolved to the agent via `herdr agent list` when `agent_name` is omitted.

### Behavior
`tab list --workspace <bridge>` → find label == agent_name → `tab close <tab_id>`. Returns `{"status":"ok","closed":bool,"agent_name","session_id","tab_id","gc_closed":[...],"note"?}` — `closed: false` when no matching bridge tab exists (already closed / not bridge-launched).

## oneshot_session

`oneshot_session(prompt, agent_name?, model?, reasoning_effort?, agent_args?, cwd?, timeout_ms?, keep_workspace?)` — runs a task fire-and-forget end-to-end inside ONE tool call and returns the agent's final answer. Registered as tool `oneshot_session`. Use this when you want the answer now; use `launch_session` + `watch_session` for interactive/long-lived agents.

1. `launch_session({agent_name, initial_prompt: prompt, ...})` (agent_name auto-generated `oneshot-<6 digits>` when omitted; any launch failure is returned verbatim, including `workspace_id`/`tab_id` for orphan cleanup).
2. Wait for completion — herdr mode: blocking `herdr agent wait <agent> --until done --until blocked --timeout <ms>`; api mode (`HERMES_LAUNCH_MODE=api`): poll `GET /session/{id}` (+ pending forms).
3. Final status (`herdr agent get` in herdr mode; poll state in api mode):
   - `done` (or unknown after a successful wait) → answer extracted from `GET /session/{id}/message` (last finished assistant *text* part).
   - `blocked` → `result: null` + `pending_forms` (answer separately via `answer_form`).
4. `herdr tab close <tab_id>` (the agent's tab in the shared bridge workspace) unless `keep_workspace: true` (api mode: no tab exists).

Returns `{"status":"ok|blocked|timeout|error","result","agent_name","session_id","workspace_id","tab_id","agent_status","tab_closed","workspace_closed","wait_exit_code","pending_forms"?,...}` (`workspace_closed` is a compat alias of `tab_closed`). On `timeout` the tab is **left open** for inspection (`herdr tab close <id>` to clean up). Never crashes.

Live smoke: `HERMES_ONESHOT_SMOKE=1 python3 -m pytest tests/test_launch_session.py::test_oneshot_live_smoke -q` (opt-in; needs `herdr` on PATH).

## Why herdr for launching (vs the OpenCode API directly)

New sessions are launched through herdr TUIs, not via the OpenCode REST API alone, for two measured reasons:

- **Shell tools freezing (subagent hang bug, upstream OpenCode #6573).** Sessions created REST-only (no interactive TUI driving them) can hang: shell tool calls in subagents freeze and the session never completes. Driving the agent through a herdr TUI pane avoids this class of hang — the agent runs as a real interactive terminal process.
- **Readiness/session-id discovery.** A fresh TUI + `herdr agent prompt` gives a reliable readiness gate (`interactive_ready`) and surfaces the OpenCode session id via `herdr agent get` (`agent_session.value`) only after the first prompt is processed — REST-only creation offers no equivalent signal.

Everything else (listing, forms, events, messages, **wake**) goes through the OpenCode HTTP API directly: `watch_session`'s default waiter consumes the OpenCode SSE stream (`GET /event`) — herdr is used only for launch, status (`agent get/list`), optional wake fallback (`watch_mode="herdr"`), and workspace lifecycle (create/close). The bridge is designed herdr-agnostic: once upstream #6573 is fixed, `HERMES_LAUNCH_MODE=api` removes herdr from launching too, and nothing else depends on it.

Since issue #4, the launch transport is switchable per deployment: `HERMES_LAUNCH_MODE=api` launches REST-natively (see *Launch mode* under `launch_session` above) — default remains herdr until the upstream hang is fixed.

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

`delegate_new_session` (internal helper) derives a slugified `new_agent_name` (`^[a-z][a-z0-9_-]{0,31}$`, suffixed with short uniqueness tag) and calls `launch_session` with `initial_prompt=<plain-text workflow prompt>` (the workflow name is NEVER interpolated as a slash command).

### Caveats
- Live opencode launch flag (`--model`, `--reasoning-effort`, `--prompt` passthrough) is NOT fully verified — herdr/opencode launch not yet smoke-tested end-to-end.
- Live smoke: `HERMES_PILOT_SMOKE=1 python3 -m pytest tests/test_pilot_workflow.py -q -k live` (opt-in).

## read_session_messages

`read_session_messages(session_id, limit?, role?, last_text_only?, include_tool_parts?, full_text?)` — read-only retrieval of one session's messages (transcript); registered as tool `read_session_messages`. Replaces throwaway digest scripts for hand-off: pull a session's newest messages in ONE call, with no side effects. `oneshot_session` and the watcher wake contracts are untouched — this tool shares no state with them.

### Parameters
- `session_id` (string, required): OpenCode session id. A strict shape gate `^ses_[A-Za-z0-9_-]+$` runs BEFORE any request — an invalid shape returns `{"status":"error","detail":...}` with zero requests issued (a herdr workspace id like `w14` is not a session id).
- `limit` (integer, default 5): client-side slice of the returned messages. Must be a positive integer — bool, float, string or ≤0 return a structured error (zero requests); an explicit null resolves to the default 5.
- `role` (string, default `"all"`): one of `assistant` | `user` | `all`. `last_text_only` ignores it. Unknown value → structured error, zero requests.
- `last_text_only` (boolean, default false): return only the newest assistant text (see Behavior).
- `include_tool_parts` (boolean, default false): add a per-message `tool_parts` list in full mode (see Behavior).
- `full_text` (boolean, default true): verbatim vs single-line-safe view (see Behavior).

### Behavior
- Exactly one `GET /session/{id}/message` per call — no query parameters, no pagination, no retry, no polling; the bridge client supplies runtime `service.json` Basic auth. The tool is GET-only: it never aborts, closes, prompts, replies to forms or answers permission replies.
- **Full mode** (`last_text_only: false`, default) returns `{"status":"ok","session_id","messages":[{"id","role","created","text"}],"count"}` — messages newest-first, ordered by `(time.created, id)` descending and stable by message id on equal timestamps. `created` is the entry's nested `time.created` (epoch ms) or `null` when absent — never fabricated. Synthetic `type=="idle"` entries and every non assistant/user type are excluded in all modes. Text parts of one message are concatenated in server order with a single `"\n"` separator, verbatim (no strip, no normalization). An empty session returns `messages: []` and `count: 0`.
- `include_tool_parts: true` adds a per-message `tool_parts` list of `{"name","status"}` objects in server order (`name` from the part; `status` from `state.status` when `state` is an object, else `null`); a message with no tool parts yields `[]`. The key is absent entirely when the flag is false (default).
- `role: "assistant"` returns only assistant messages, `role: "user"` only user messages, `role: "all"` (default) returns exactly the assistant and user rows.
- `last_text_only: true` returns `{"status":"ok","session_id","text","created","message_id"}` for the newest assistant message carrying text — exactly those five keys, text verbatim and untruncated (over 1000 characters when applicable), `created` from nested `time.created`, `message_id` the entry id. It is the newest assistant text even when the session's last message is a user message, an idle row or a tool-only assistant turn. When no assistant text exists it returns exactly `{"status":"empty","session_id"}` — no fabricated `text`/`created`/`message_id`.
- `full_text: true` (default) returns text code-point verbatim — no strip, no whitespace normalization, never truncated. `full_text: false` returns a single-line-safe view with CR, LF, tabs and whitespace runs collapsed to single spaces — never truncated (every word is preserved).
- **Documented limitations** (both, stated explicitly): (a) the single GET reads only the server's default first page — the route paginates, and this tool deliberately never paginates or issues a second GET, so a very long session may have messages beyond the returned page; (b) messages still in the inbox (not yet committed to the session store) are not included.
- Errors: `{"status":"error","detail":…}` for an invalid session id, invalid parameters, or a non-2xx server response; never a crash, never a side effect. Error details carry transport/validation text only, never message content.
