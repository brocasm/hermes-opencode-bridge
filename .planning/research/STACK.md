# Stack Research — v1.1 Session Wake & Resume

**Project:** hermes-opencode-bridge
**Domain:** Python Hermes Agent plugin — (1) generic OpenCode event subscription/watch/wake-up, (2) resume an existing OpenCode session in a herdr tab by session ID
**Researched:** 2026-12-06
**Confidence:** MEDIUM provider-tier; **HIGH practical confidence** — the two load-bearing claims (event catalog, resume mechanism) were verified empirically against the live installation today (primary evidence, see Sources). Supersedes the v1.0 STACK.md (2026-12-05, HIGH) — that baseline is carried forward unchanged in "Core Technologies".

## Verdict (TL;DR)

1. **Zero new Python dependencies.** Both features build entirely on the existing httpx 0.28.1 / pydantic 2.13.4 / stdlib foundation. The detached SSE watcher (`watcher.py`) already has the right plumbing (stream + API fallback + reconnect); it needs an extended event contract, not a replacement.
2. **Event watch:** the live OpenCode v2.4.5 server exposes an authoritative catalog of **101 native event types** via `GET /api/event?types=…` (enum in the server's `/openapi.json`). The current watcher's type filter contains **phantom types** (`session.execution.done/completed/finished/canceled/cancelled`, `session.updated`, `question.created`, `question.asked` — none exist in v2.4.5) and detects `blocked` **only via API fallback after the SSE stream closes** — never mid-stream. Real fix: subscribe `form.created` / `permission.asked` for in-stream blocked detection and use `session.execution.{succeeded,failed,interrupted}` + `session.idle` for done.
3. **Resume:** herdr 0.9.5 has **no native resume verb**. The working path is `herdr agent start <name> --kind opencode --pane <pane> -- --session <ses_id>` (OpenCode CLI `-s` = "Session ID to continue, or to create if it does not exist"). **Live-verified today:** idle target session → readiness gate passes in **3s** (`interactive_ready: true`, `agent_session.value` = target); busy target session → gate **times out** but the resume still completes (soft-gate + poll pattern required). Session-ID recovery: `herdr agent list` → `agent_session.value` (live agents) or `GET /api/session` (historical).
4. **Locked decisions honored:** notify-on-complete stays the primary wake channel; `hermes chat`/`hermes` CLI injection is excluded; multi-wake = supervisor re-arm of one-shot watchers (a plugin cannot register a gateway-side push — the only OpenCode "push" endpoints are experimental phone bells).

## Recommended Stack

### Core Technologies (unchanged from v1.0 — re-verified current 2026-12-06)

| Technology | Version | Purpose | Why Recommended |
|------------|---------|---------|-----------------|
| Python | 3.12.3 (installed) | Plugin runtime | Hermes plugins are Python; unchanged |
| httpx | 0.28.1 (in Hermes runtime) | REST + SSE streaming to `opencode serve` (`/api`, Basic auth) | `client.stream("GET", "/event")` already powers `watcher.py`; sync handlers suffice; no upgrade needed |
| pydantic | 2.13.4 (in Hermes runtime) | Config/payload validation | Existing; unchanged |
| Hermes plugin SDK | runtime | `register(ctx)` → `register_tool` | Existing four-file layout; unchanged |
| herdr CLI | **0.9.5** (opencode integration **v13**, current) | Launch + resume transport (TUI tabs) | Resume command support requires integration ≥5 (herdr docs); v13 installed — verified via `herdr integration status` |
| OpenCode server | **v2.4.5** (PROJECT.md says 2.4.3 — bump) | Event + session API | Contract re-verified today against the live server's `/openapi.json` (166 paths); event surface stable, catalog now authoritative |

### Event-Watch Additions (what must be ADDED — all stdlib/existing deps)

| Item | Version/Source | Purpose | Why |
|------|----------------|---------|-----|
| Real terminal-event set | `session.execution.{started,succeeded,failed,interrupted}`, `session.idle`, `session.status` | done detection | Only these exist in the v2.4.5 enum; the watcher's 8-entry `TERMINAL_EVENTS` map has 5 phantom entries (harmless but misleading — they can never match) |
| In-stream blocked detection | `form.created` (+ `form.replied`, `form.cancelled` for loop mode), `permission.asked` (+ `permission.replied`) | blocked wake **while the SSE stream is open** | Current `_has_pending_form` API check runs only at start / after SSE close / after SSE error — a session blocking mid-stream is invisible until the stream ends. `form.created` closes that gap with zero extra requests |
| Generic subscription filter | `--events <comma-separated types>` on the watcher (any of the 101 enum types) | "subscribe to these event types for this session and wake me when one fires" | The `types` query param is server-side filtered — no client-side waste; per-turn granularity available (`session.step.*`, `session.text.*`, `session.tool.*`) for fine watches |
| Fired-event stdout payload | single-line JSON `{fired_type, session_id, data_summary, watch_id}` on watcher stdout | wake content | notify-on-complete delivers process output to the wake turn (`HERMES_BACKGROUND_NOTIFICATIONS=result/all` carries raw stdout; `concise` default is one line + failure tail) — the JSON must be the process's stdout so the woken turn knows WHAT fired |
| Bounded loop mode | `--loop-through-blocked` (or equivalent): on `form.created` → wait `form.replied/cancelled` (or poll form API) → keep listening until `done`/global timeout | no intermediate wake, no re-arm forgetfulness for the blocked→done lifecycle | Locked contract option (4) from the 2026-12-06 decision |
| Cancel registry (optional) | stdlib pidfile under `~/.local/state/` (or `/tmp`) written by the watcher; `cancel_watch` tool kills by pid | bounds/safety | The todo flags "current watcher has no cancel tool and self-terminates"; multi-session generic watches make orphaned watchers likelier. Keep it stdlib — no new dep |

**Authoritative event catalog source (do not hardcode from memory):** `GET http://<host>:<port>/openapi.json` on the live server → `paths./api/event.get.parameters[types].schema.anyOf[].enum` (101 types as of v2.4.5). Notable real families: `session.*` (lifecycle/execution/step/text/reasoning/tool/compaction/revert/inbox/usage), `form.*`, `permission.*`, `filesystem.changed`, `mcp.status.changed`, `installation.*`, `vcs.branch.updated`, `tui.*`, `experimental.*`. Note: `message.*` strings in the binary are **RPC methods, not event types** — they are not in the enum.

### Resume Additions (what must be ADDED)

| Item | Version/Source | Purpose | Why |
|------|----------------|---------|-----|
| `herdr agent start <name> --kind opencode --pane <id> --timeout <ms> -- --session <ses_id>` | herdr 0.9.5 (argv passthrough verified: `argv:["opencode","--session","ses_…"]`) | Relaunch an existing OpenCode session in a herdr tab | No herdr resume verb exists (`agent` subcommands: list/get/read/send-keys/prompt/rename/focus/wait/attach/start/explain). Agent-arg passthrough is the only declarative path; OpenCode `-s` continues the session (and creates if missing — so **verify** after launch) |
| Soft-gate + verify pattern | plugin logic around the above | Robust resume | Gate passes in 3s for an **idle** target; **times out** for a **busy** target (mid-turn) even though the resume completes (`agent_session.value` set, agent reaches idle). Tool must tolerate gate timeout, then poll `herdr agent list`/`agent get` until `agent_session.value == target`, and check `GET /api/session/{id}` state first (warn/refuse busy-target resume) |
| Session-ID recovery | existing `_session_id_from_agent` (herdr `agent list` → `agent_session.value`, kind=`id`, source=`herdr:opencode`) + `GET /api/session` (OpenCode side, historical/closed tabs) | "résumé session" — find the `ses_…` id | Two sources of truth: herdr (live panes only) and OpenCode (all sessions). For a closed/GC'd tab, OpenCode's list is the only source; match by id, title, or recency |
| Existing-tab preference | `herdr agent list` scan for an agent whose `agent_session.value` == target | Avoid duplicate TUI clients | If the original tab is still alive, "resume" should mean *prompt the existing agent* (`herdr agent prompt <name> <text> --wait --until done --timeout …`) or report liveness — not relaunch a second client on the same session (multi-client works but is confusing; a probe today resumed a session that was live elsewhere and it functioned) |
| Tab/cwd handling | existing `_create_bridge_tab` (`herdr tab create --workspace <bridge> --label <name> --cwd <dir> --no-focus` → `.result.tab` + `.result.root_pane`) | Fresh tab for relaunch | Resume is **cwd-insensitive** (verified: resumed an IntranetFullstack-project session from a hermes-opencode-bridge cwd — session loaded by id). Still pass the original cwd when known (herdr agent list `cwd` of the dead agent, if recorded) for workspace consistency; otherwise inherit |
| API-native path (UNCHANGED) | `POST /api/session/{id}/prompt` body `{text, resume?}` | Resume without herdr | `resume` defaults to starting the agent; `resume:false` = inbox-only (delivered next run). Returns once **queued** — pair with `session.execution.*` events or `POST /api/experimental/session/{id}/wait` (experimental) then `GET /api/session/{id}/message`. This is the v1.0 behavior — no change |

### Supporting Libraries

**None.** No new pip packages for either feature. Stdlib covers everything new: `argparse` (watcher CLI), `json` (fired-event payload), `time`/`subprocess`/`pathlib` (pidfile cancel registry). If a cancel registry is added, use a plain pidfile — not a daemon framework.

### Development Tools

| Tool | Purpose | Notes |
|------|---------|-------|
| pytest + pytest-asyncio (existing) | Offline unit tests | `httpx.MockTransport` for request-construction tests only (existing policy: core flows live) |
| Throwaway herdr workspace probes | Live resume verification | Pattern used today: `workspace create --label <probe> --no-focus` → probe → `workspace close` (both probes cleaned up, verified absent from workspace list). Repeat for resume-tool UAT |
| Live `/openapi.json` dump | Event-contract regression check | Re-dump after any OpenCode upgrade; diff the 101-type enum before trusting cached type lists |

## Installation

```bash
# Nothing to install — v1.1 adds zero dependencies.
# Existing runtime (verify only):
python3 -c "import httpx, pydantic; print(httpx.__version__, pydantic.VERSION)"  # 0.28.1 2.13.4
herdr --version        # 0.9.5
herdr integration status | grep opencode   # current (v13)
opencode --version     # v2.4.5
```

## Alternatives Considered

| Recommended | Alternative | When the alternative is better / why not now |
|-------------|-------------|----------------------------------------------|
| Extend existing `watcher.py` | New watcher process/module | Same SSE+fallback plumbing already proven live (issues #2/#3); a second watcher duplicates reconnect/error/backoff logic. Split only if the generic watcher's loop mode makes `watcher.py` unwieldy |
| `form.created`/`permission.asked` in-stream blocked | Current API-fallback-only blocked detection | Fallback fires only after SSE close/error — misses mid-stream blocks entirely (a real wake-loss window). In-stream events are free (same stream, server-filtered) |
| Supervisor re-arm of one-shot watchers (locked) | Long-lived daemon + gateway-side push | A process that never exits never fires notify-on-complete (wake = process exit); and a Hermes plugin **cannot** register a gateway push (no plugin hook for it; `PUT /api/experimental/push/session/{id}` is a phone "session bell", not an agent wake). One-shot exit + explicit re-arm instruction is the only contract-compliant multi-wake |
| `POST /api/experimental/session/{id}/wait` for done | SSE watcher loop | Server-side wait is simpler ("returns at once when idle") but explicitly **experimental — may change without compatibility guarantees**, and covers only done (no blocked/form). Re-evaluate when it graduates; keep SSE as the contract surface |
| `agent start -- --session` (soft-gate) | Bare launch + `herdr agent send-keys` TUI `/resume` navigation | send-keys drives an opaque TUI (session picker, keybindings, timing) — fragile and untestable offline. `--session` is declarative, argv-verified, and gate-passing for idle targets |
| herdr passive native restore | Active resume | Native restore (`[session] resume_agents_on_restore=true`, resume command `opencode --session <id>`, integration ≥5) fires only on **herdr server restart** — it is disaster recovery, not a user-requested "resume this session" action. The plugin's active path must not depend on a server restart |
| notify-on-complete (locked) | `hermes chat`/`hermes --resume` CLI injection | **Locked exclusion 2026-12-06 (Kirosbr):** `-s` is `--skills`, resume is `-r/--resume`, and CLI on a gateway-served session risks dual-runner collisions. Do not re-open |
| `opencode run -s <id> --format json` | TUI resume in herdr tab | `run` is non-interactive (scripted one-shot) — useful as a future API-mode alternative, but the v1.1 requirement is explicitly "resume **inside a herdr tab**" (TUI surface for the user) |

## What NOT to Use

| Avoid | Why | Use Instead |
|-------|-----|-------------|
| Phantom event types: `session.execution.{done,completed,finished,canceled,cancelled}`, `session.updated`, `question.created`, `question.asked` | Not in the v2.4.5 101-type enum — can never match. The current `TERMINAL_EVENTS` map (5/8 phantom) and the watcher's extra filter list carry them; they silently do nothing | `session.execution.{succeeded,failed,interrupted}`, `session.metadata.updated` (if rename tracking wanted), `form.created`/`form.replied`/`form.cancelled`, `permission.asked`/`permission.replied` |
| `message.*` as event types | Those strings are RPC **methods** (`message.part.updated` etc.), not bus events — absent from the enum | `session.text.*` / `session.step.*` for turn content granularity |
| `hermes chat` / `hermes` CLI as wake delivery | Locked exclusion (dual-runner collision; flag semantics wrong) | notify-on-complete via gateway `terminal(background=true, notify_on_complete=true)` |
| herdr readiness gate as sole success criterion for resume | Gate times out on busy-target resumes (verified) even though resume completes | Soft-gate: tolerate timeout → poll `herdr agent list` until `agent_session.value == target` |
| `POST /api/session` `directory` param | Silently ignored (plugin-verified live 2026-12-06) — session lands in server cwd | `herdr tab create --cwd` for herdr mode; accept server-cwd landing in api mode |
| A watcher that stays resident to "push" events | notify-on-complete fires on process **exit**; a resident daemon never notifies and burns a slot | One-shot exit per wake + supervisor re-arm (locked) |
| tmux | Project constraint (never tmux) | herdr CLI |
| Trusting PROJECT.md's "v2.4.3" event contract | Server is now v2.4.5; catalog re-verified today but versions move | Dump live `/openapi.json` enum at phase start; diff before implementing |

## Stack Patterns by Variant

**If generic multi-event subscription (many wake points):** one-shot watcher per wake (`--events <types>`, exits on first match, prints fired-event JSON) paired with notify-on-complete; after each wake the orchestrator re-arms (supervisor pattern) — make re-arm hard to forget with explicit `next_action: re-arm watch_session(...)` in tool responses (locked contract point 3). Dedupe by `(watch_id, fired_type, session_id, event data id)` in the woken turn.

**If blocked→done task lifecycle (single flow):** bounded loop watcher — listen; on `form.created` switch to form-resolution wait (`form.replied`/`form.cancelled`, or poll `GET /session/{id}/form`); resume listening; exit only on `done`/global timeout. No intermediate wake → no forget risk (locked contract point 4). `answer_form` still returns the re-arm hint for the non-loop path.

**If resume with HERDR mode active:** (1) recover `ses_…` id (herdr agent list if tab alive → prefer prompting the existing agent; else OpenCode `GET /api/session`); (2) check target session state (`GET /session/{id}` — refuse/warn if busy mid-turn); (3) ensure bridge tab (`_create_bridge_tab` pattern); (4) `herdr agent start <name> --kind opencode --pane <root_pane> -- --session <ses_id>`; (5) soft-gate verify `agent_session.value == target`; (6) arm OpenCode-native watcher; (7) return `{status, session_id, agent_name, workspace_id, tab_id, resume_mode:"herdr"}` — same JSON contract shape as `launch_session` (launch_mode field distinguishes).

**If API-native mode:** unchanged — `POST /session/{id}/prompt` (starts agent by default; `resume:false` for inbox-only). No herdr involvement.

**If wake payload matters:** set `HERMES_BACKGROUND_NOTIFICATIONS=result` (or `all`) so the woken turn receives the watcher's raw stdout JSON; keep the watcher's final stdout a **single line** (concise mode truncates to one line + failure tail, so the JSON must survive `concise` too — put the essentials in the first line).

## Version Compatibility

| Component | Version | Compatibility Notes |
|-----------|---------|---------------------|
| herdr | 0.9.5 | opencode integration v13 ≥ 5 required for resume-command support (docs table); `agent start -- --session` passthrough verified live today; envelope `{"id":"cli:<cmd>","result":{…}}` parsing already handled (`_envelope_result`) |
| OpenCode | v2.4.5 | PROJECT.md says 2.4.3 — **bump the doc**; event enum (101 types) + resume/prompt/wait/fork/view endpoints re-verified against live `/openapi.json` today; `POST /session` ignores `directory` (known) |
| httpx | 0.28.1 | SSE streaming (`client.stream`) already in production use in `watcher.py`; sync client fine for all new handlers |
| pydantic | 2.13.4 | No change; new schemas are plain dicts (existing convention in `schemas.py`) with pydantic models only for parsed payloads |
| Python | 3.12.3 | Hermes runtime; no 3.11-only assumptions needed |
| Hermes gateway | installed | `terminal(background=true, notify_on_complete=true)` + `process(action=poll|log|kill, session_id)`; verbosity via `display.background_process_notifications` / `HERMES_BACKGROUND_NOTIFICATIONS`; injection gated by `admit_internal_event` receipt (refused admission refunds batch siblings — watcher exits are cheap to retry) |

## Integration Points (existing plugin files)

| File | Change | Notes |
|------|--------|-------|
| `watcher.py` | ADD `--events` filter, real type catalog (replace phantom `TERMINAL_EVENTS` entries), in-stream `form.created`/`permission.asked` → blocked, fired-event JSON stdout, bounded loop mode, global timeout, optional pidfile | Keep exit codes 0/2/3 (matched/timeout/error) — notify-on-complete semantics depend on exit |
| `tools.py` | ADD `watch_events` handler (or extend `watch_session` with `event_types` + `loop_through_blocked`) and `resume_sessions` handler; ADD `next_action` re-arm hints to `answer_form`/`watch_session` responses; ADD `cancel_watch` (pidfile kill) | Reuse `_watch_resolve_session_id`, `_herdr_result`, `_create_bridge_tab`, `_session_id_from_agent`, `_herdr_reachable` — all exist |
| `schemas.py` | ADD `WATCH_EVENTS_SCHEMA` (or extend `WATCH_SESSION_SCHEMA`), `RESUME_SESSION_SCHEMA`, `CANCEL_WATCH_SCHEMA` | Follow existing dict-schema convention |
| `__init__.py` | REGISTER new tools (10 → 12–13) | `register(ctx)` pattern unchanged |
| `client.py` / `config.py` | NO CHANGE | `build_client` + `resolve_service` (env port → state file → config file) already cover everything; auth untouched |
| `README.md` | Document new contract | Wake payload format, re-arm instruction, resume flow, phantom-type fix |

## Sources

- **Live OpenCode server `/openapi.json`** (v2.4.5, pid 723896, port 49374) — 166 paths; `/api/event` types enum (101); prompt/wait/fork/view/push schemas — fetched 2026-12-06 — **primary/empirical (HIGH)**; supersedes docs-tier claims
- **Live herdr probes 2026-12-06** (throwaway workspaces w1C/w1D, both closed and verified gone): `resume-probe` (busy target → gate timeout, resume completed), `resume-ctrl` (bare → 3s ready), `resume-idle` (idle target → 3s ready, `argv:["opencode","--session","ses_…"]`, `agent_session.value`=target) — **primary/empirical (HIGH)**
- **herdr official docs v0.9.5** `session-state.mdx` (native agent session restore; OpenCode resume command `opencode --session <id>`, integration ≥5; `resume_agents_on_restore` config) — via webfetch — provider tier LOW, **cross-checked against live probes and `herdr integration status` (v13 current)**
- **Context7 `/nousresearch/hermes-agent`** — gateway `terminal(background=true, notify_on_complete=true)` watcher (`run_notifications.py::arm_process_watcher`), verbosity modes, `admit_internal_event` receipt — tier MEDIUM, consistent with the project's already-validated notify-on-complete implementation
- **Context7 `/anomalyco/opencode`** — resolved for docs; live spec used as authority for the event catalog
- **Plugin source** `~/.hermes/plugins/hermes-opencode-bridge/` (watcher.py, tools.py, schemas.py, __init__.py, README.md) — read 2026-12-06; existing-capability baseline
- **Research-store digests** cached under plan keys `2fc2873c…` (event catalog), `219a939f…` (resume semantics), `d31616f1…` (herdr CLI), `7d3fb341…` (gateway wake) — `gsd-tools.cjs query research-store put`, 2026-12-06
- v1.0 STACK.md (2026-12-05, HIGH) — core stack baseline, carried forward unchanged

---
*Stack research for: hermes-opencode-bridge v1.1 (Session Wake & Resume)*
*Researched: 2026-12-06*
