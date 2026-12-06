# Architecture Research — v1.1 Session Wake & Resume (Integration)

**Domain:** hermes-opencode-bridge — Python Hermes Agent plugin; generic OpenCode event watch/wake-up + HERDR resume-by-session-ID
**Researched:** 2026-12-06
**Confidence:** **HIGH** on all integration points (primary evidence: plugin source read directly today — repo `plugin/` at 17:40 plus installed copy at `~/.hermes/plugins/hermes-opencode-bridge/`; live-verified claims carried from STACK.md, which ran the empirical protocol). **MEDIUM** on forward-looking design items (registry placement, `/openapi.json` validation fetch) — flagged inline. No new external research was performed: this document is an integration synthesis of the completed STACK.md/FEATURES.md research against the real code.

## Verdict (TL;DR)

1. **Extend, do not replace.** `watcher.py` keeps its proven SSE + API-fallback skeleton; v1.1 changes its **event contract** (real enum, in-stream blocked detection, fired-event payload), not its architecture. `client.py` and `config.py`: **zero changes** (re-confirmed against source).
2. **One arm surface: extend `watch_session`; do NOT add a `watch_events` tool in v1.1.** Additive optional params (`event_types`, `loop_through_blocked`, `no_arm_wake`) on the existing tool. Rationale in Pattern 7 — the locked re-arm contract names `watch_session`, and a second arm tool would duplicate ~80% of the handler (resolution, validation, Popen, response shape) plus create two `next_action` surfaces to maintain.
3. **One new tool: `resume_sessions`** (name per the Kirosbr clarification note + FEATURES TS-5) — herdr relaunch by ID with soft-gate verification; API-native mode prompts the existing session. Register in `__init__.py`: **10 → 11 tools** (a later `cancel_watch` takes it to 12; STACK.md's "12–13" estimate assumed a separate `watch_events` tool, which this research rejects for v1.1).
4. **Registry/state for one-shot watchers: NOT in v1.1** (FEATURES D-3/D-4 are P2, trigger-based). Leave room: a `--watch-id` passthrough flag on the watcher and a pidfile convention under `~/.local/state/hermes-opencode-bridge/` (alongside the existing `hermes-opencode-bridge.lock`).
5. **Build order:** watcher contract fix → tool surface + re-arm hints → resume → P2 triggers. The wake side is the first domino: issue #5 is High/confirmed, and phantom event types silently kill every wake.

## Standard Architecture

### System Overview

```
┌────────────────────────────────────────────────────────────────────────────┐
│ Hermes Agent (orchestrator)                                                │
│  gateway notify-on-complete = the ONLY wake channel (locked decision)      │
│  exit IS the notification — a process that never exits wakes no one        │
└───────▲──────────────────────────────────────────▲─────────────────────────┘
        │ wake on watcher exit (single-line JSON    │ tool calls (10 → 11 tools)
        │ on stdout; HERMES_BACKGROUND_NOTIFS)     │
┌───────┴──────────────────────────┐   ┌────────────┴─────────────────────────┐
│ background watcher process       │   │ plugin/ (hermes-opencode-bridge)     │
│ `python tools.py watch …`        │   │  __init__.py  register(ctx)          │
│  └─ watcher.py run()             │   │  tools.py    handlers (arm/resume)   │
│     SSE  GET /event?types=…      │   │  schemas.py  dict schemas            │
│     + API-poll fallback          │   │  client.py   build_client (/api)     │
│  exit 0=matched / 2=timeout /    │   │  config.py   service discovery,      │
│                  3=error         │   │              launch mode, bridge ws  │
└───────┬──────────────────────────┘   └──────┬──────────────────┬────────────┘
        │ HTTP (Basic auth, /api prefix)      │ herdr CLI         │ HTTP
┌───────▼──────────────────────────┐   ┌──────▼──────────────────▼────────────┐
│ OpenCode serve v2.4.5            │   │ herdr 0.9.5                          │
│  /api/event  (SSE, volatile)     │   │  shared workspace "hermes-bridge":   │
│  /api/session, /form, /message   │   │  one named tab per agent;            │
│  101-type event enum             │   │  `agent start <n> --kind opencode    │
│  (/openapi.json at server root)  │   │   --pane <p> -- --session <ses_id>`  │
└──────────────────────────────────┘   │  = resume (live-verified, 3 probes)  │
                                       └──────────────────────────────────────┘
```

### Component Responsibilities

| Component | Responsibility | v1.1 Role |
|-----------|----------------|-----------|
| `__init__.py` | `register(ctx)` → `ctx.register_tool(...)` for each tool | MODIFIED: register `resume_sessions` (10 → 11) |
| `tools.py` | Tool handlers; herdr argv construction; session-id resolution; bridge workspace/tab topology; `watch` subcommand dispatch (`_watch_main`, `sys.argv[1]=="watch"` → `watcher.main(argv[2:])`) | MODIFIED: `watch_session` params + `next_action`; `answer_form` `next_action`; NEW `resume_sessions` |
| `watcher.py` | Detached token-free SSE waiter: stream `/event` filtered per session, API-poll fallback, arm-time state check, exit 0/2/3, single-line stdout JSON | MODIFIED: real event enum, in-stream blocked, fired-event payload, new flags |
| `schemas.py` | Dict JSON-schema per tool + pydantic models for parsed payloads (`SessionModel`, `FormModel`, `EventModel`) | MODIFIED: `WATCH_SESSION_SCHEMA` += 3 optional props; NEW `RESUME_SESSIONS_SCHEMA` |
| `client.py` | `build_client(port, timeout)` → httpx Basic-auth client on `http://host:port/api` | **UNCHANGED** — covers every new HTTP need (event validation fetch included, via `config.resolve_service` host/port) |
| `config.py` | Service discovery (`resolve_service`), `resolve_launch_mode()`, `resolve_bridge_workspace_label()`, `resolve_idle_tab_ttl_ms()`, `resolve_api_agent()` | **UNCHANGED** — resume branches on the existing `resolve_launch_mode()` |
| `plugin.yaml` | Manifest | **UNCHANGED** — tool registration is code-side |
| Hermes gateway (upstream, owned) | `terminal(background=true, notify_on_complete=true)`; `admit_internal_event` receipt; verbosity modes | Unchanged — the wake channel contract |
| herdr CLI | Launch + resume transport (TUI tabs) | Unchanged binary; resume uses verified argv passthrough |

## Recommended Project Structure

```
plugin/                          # SOURCE OF TRUTH (repo) — edit here, then sync
├── __init__.py                  # MODIFIED (+1 registration)
├── schemas.py                   # MODIFIED (+1 schema, +3 props)
├── tools.py                     # MODIFIED (2 handlers touched, 1 new)
├── watcher.py                   # MODIFIED (contract extension, same skeleton)
├── client.py                    # UNCHANGED
├── config.py                    # UNCHANGED
├── plugin.yaml                  # UNCHANGED
└── README.md                    # MODIFIED (wake contract, re-arm rules, resume flow)

tests/
├── test_watcher.py              # NEW — issue #5 regressions, event contract, payload
├── test_resume_sessions.py      # NEW — ID recovery, guards, soft-gate verify
├── test_answer_form.py          # MODIFIED — next_action assertions
└── (existing suite stays green — issue #5 acceptance criterion)
```

### Structure Rationale

- **No new modules in v1.1.** The watcher contract extension fits inside `watcher.py`'s existing `run()`/`main()`; the resume handler reuses the launch helpers already in `tools.py`. Splitting a `watch_events.py` or `resume.py` now would fragment the handler conventions (every handler in `tools.py`, every schema in `schemas.py`) for ~200 lines of new code. Split triggers are named in Build Order Phase 4.
- **Deployment sync note (observed today):** the repo `plugin/` is AHEAD of the installed copy — the phase 19/20 review fixes (WR-01…05, IN-01…05: id validators, finite SSE read timeout, lookup-error surfacing, clean-close backoff, `_probe_session_exists` fail-open precheck) exist in repo `plugin/tools.py`/`watcher.py` but NOT in `~/.hermes/plugins/`. v1.1 work edits the repo copy; a sync step + live test against the real installation is required (TEST-01/02 constraint: "real tests against the actual local installation").

## Architectural Patterns

### Pattern 1: One-Shot Watcher, Exit-Is-the-Notification

**What:** The watcher is a detached one-shot process. Every exit path (0=matched, 2=timeout, 3=error) produces exactly one gateway notify-on-complete wake carrying the process's single-line stdout JSON. The orchestrator (woken turn) acts, then decides re-arm vs drop.
**When to use:** Always — this is the locked wake model. A resident watcher never exits → never wakes.
**Trade-offs:** One wake per watch means multi-wake lifecycles need either re-arming (forget risk → Pattern 4) or the bounded loop (Pattern 3).

### Pattern 2: Initial-State-Safe Arming (issue #5, contractual)

**What:** `run()` checks API state BEFORE subscribing (`_check_api` → `_session_payload`/`_has_pending_form`); an already-done/blocked session exits 0 immediately with `already in target state`. v1.0 has the mechanism; v1.1 makes it **contractual**: regression tests (already-done fake → immediate exit 0 matched=done; already-blocked → exit 0 with form detail), docs stating the pairing with notify-on-complete wakes immediately, and a `--no-arm-wake` flag for future-only watches (e.g. a pure `--events` subscription where the caller explicitly does not want a status wake at arm).
**When to use:** Default ON for every arm. The ad-hoc future-only SSE script is the anti-pattern (it is the confirmed root cause of issue #5).
**Trade-off:** `--no-arm-wake` shifts the miss risk back to the caller — document it as an expert flag.

### Pattern 3: In-Stream Blocked Detection + Bounded Loop Through Blocked

**What:** Two additive watcher behaviors:
(a) **In-stream blocked:** match `form.created` / `permission.asked` (real v2.4.5 types, `data.sessionID` filter) while the SSE stream is open → exit 0 `blocked`. Today blocked is detected ONLY via API fallback after the stream closes/errors — a session blocking mid-stream is invisible until the stream ends (a real wake-loss window). The fix costs zero extra requests (same server-filtered stream).
(b) **Bounded loop (opt-in flag `--loop-through-blocked`):** on `form.created`, wait for `form.replied`/`form.cancelled` (or poll `GET /session/{id}/form`) → resume listening → exit only on done/timeout. ONE wake for the whole blocked→done arc (FEATURES D-1).
**When to use:** (a) always in v1.1. (b) shipped as a contract option (PROJECT.md active requirement) but **default OFF** until field evidence (FEATURES P2 trigger) — default behavior stays one-wake-per-transition + re-arm hints.
**Trade-off:** Loop mode delays the wake until done — wrong for supervisors who must answer the form promptly. That is exactly why `answer_form` keeps its re-arm hint for the non-loop path.

### Pattern 4: Re-Arm Hint Contract (`next_action` + `rearm` field)

**What:** Re-arm must be hard to forget (locked decision). Three coordinated surfaces:
1. `answer_form` returns `next_action: "re-arm watch_session({session_id}) …"` on ok/escalate (locked contract point 3).
2. `watch_session`'s armed return carries the same guidance (what to do after this watch wakes).
3. The watcher's wake JSON carries a machine-readable `rearm` hint derived from what matched:
   - `matched=blocked` (non-loop) → `rearm: "re-arm-after-answer"` (answer_form first, then re-arm)
   - `matched=done` → `rearm: "drop"` — **critical loop-prevention rule:** a done session re-armed with default `until` re-fires the arm-time check IMMEDIATELY (Pattern 2) → wake → drop → … an opencharly-measured stall loop. The `rearm` field is the guard, not decoration.
   - timeout/error → `rearm: "judge"` (supervisor decides; re-arm is safe because the session is not confirmed terminal)
   - loop mode → no intermediate wake exists, so no intermediate re-arm is ever needed.
**When to use:** Every wake. STATE-vs-DELTA: done/blocked behave like STATE events — a finished session dropped from watching prevents re-fire loops.
**Trade-off:** Without a registry (v1.1), dedupe is supervisor discipline; the hints are the enforcement mechanism.

### Pattern 5: Soft-Gate + Poll Verification (resume)

**What:** `herdr agent start <name> --kind opencode --pane <p> --timeout <ms> -- --session <ses_id>` is the ONLY declarative resume path (herdr 0.9.5 has no resume verb; argv passthrough live-verified: `argv:["opencode","--session","ses_…"]`). The readiness gate passes in ~3s for an IDLE target but TIMES OUT for a busy target even though the resume completes. So: tolerate gate timeout → poll `herdr agent get <name>` until `agent_session.value == target` (bounded deadline). The poll is a **hard gate**, not best-effort: OpenCode `-s` continues-**or-creates-if-missing**, so a wrong id would silently create a NEW session — `agent_session.value == target` is what catches that (FEATURES TS-5 open item, resolved architecturally here; still verify empirically post-implementation).
**When to use:** Every herdr-mode resume. Reuses `launch_session`'s existing readiness-poll shape (`agent get` loop, lines ~852–894 of repo tools.py) — same pattern, different success predicate (`agent_session.value == target` instead of `interactive_ready`).
**Trade-off:** Resume is cwd-insensitive (live-verified), so a fresh tab inherits the server cwd; pass the original cwd when known for workspace consistency.

### Pattern 6: Guard-Before-Relaunch (prompt-live-first, TS-6)

**What:** Before any resume relaunch, classify the target: pending form → REFUSE with `answer_form`-first guidance; live herdr agent on this session (`herdr agent list` scan via `_session_id_from_agent`) → prompt the EXISTING agent (`herdr agent prompt`) or report liveness — NEVER spawn a duplicate TUI client (AF-5: two writers to one session lose messages); busy mid-turn → warn/queue/refuse with actionable detail; not live → relaunch with `-- --session <id>`. Every refusal names the state + next action.
**When to use:** Every resume path, herdr and api.
**Trade-off:** Requires two lookups (OpenCode `GET /session/{id}` + herdr `agent list`) before acting — cheap, and already used by `_gc_idle_bridge_tabs`.

### Pattern 7: Extend-Don't-Split (one arm tool, one watcher module)

**What:** `watch_session` becomes the single "arm a wake on this session" surface. Wake conditions unify as parameters: `until` (status classes done/blocked — existing) + `event_types` (any listed real event type firing on the session wakes — new) + `loop_through_blocked` (arc mode — new) + `no_arm_wake` (Pattern 2 flag — new). `subscribe_events` stays the in-call bounded poller (no registration, no wake); README documents the triage.
**When to use:** v1.1. **Split trigger:** if/when D-5 multi-session watch lands with per-session `until` lists, split the tool layer into `watch_events` — the watcher argv/JSON contract is designed so the tool layer splits WITHOUT touching `watcher.py`.
**Trade-offs:** `WATCH_SESSION_SCHEMA` description grows (already long); the `until`-statuses vs `event_types` vocabularies coexist. Accepted: backward-compatible additive params, one canonical tool for `next_action: re-arm watch_session(...)`, and no duplicated arm plumbing. STACK.md's alternative (separate `watch_events` handler) is rejected for v1.1 on those grounds.

## Data Flow

### Watch Side: arm → wake → act → re-arm

```
orchestrator                tools.py / watcher.py              OpenCode / gateway
    │ watch_session({session_id, until?, event_types?,              │
    │   loop_through_blocked?, no_arm_wake?})                       │
    ├─▶ validate ids (strict ses_ rule) ─ resolve id ──────────────▶│ GET /session (IN-05
    │    build argv: tools.py watch --session-id --until             │  precheck, fail-open)
    │    [--events T1,T2] [--loop-through-blocked] [--no-arm-wake]   │
    │    Popen detached (DEVNULL stdio, start_new_session)           │
    ◀─ {status:armed, handle, pid, command, next_action}            │
    │ run `command` as gateway background terminal                  │
    │   with notify_on_complete=true  ─────────────────────────────▶│
    │                                                          watcher run():
    │                                                            1. arm-time _check_api   ◀─ GET /session/{id}
    │                                                               (already done/blocked → exit 0 now,
    │                                                                unless --no-arm-wake)
    │                                                            2. types filter: default real done-set
    │                                                               {session.execution.succeeded,failed,interrupted}
    │                                                               + blocked-set {form.created,permission.asked}
    │                                                               (phantom entries REMOVED); or caller --events
    │                                                            3. GET /event?types=… loop; per-event
    │                                                               data.sessionID match; match rules:
    │                                                               done-set → exit 0 done
    │                                                               form/permission → exit 0 blocked (IN-STREAM)
    │                                                               event_types member → exit 0 <type>
    │                                                               loop mode: blocked → wait form resolution →
    │                                                                  keep listening (no intermediate exit)
    │                                                            4. stream close/error → API fallback → reconnect
    │                                                               (MAX_CONSECUTIVE_ERRORS=15 → exit 3)
    │                                                            5. deadline → exit 2
    ◀─ wake: single-line stdout JSON injected on process exit ◀──── │
       {status, matched, session_id, until, detail,
        fired_event,            ◀─ NEW: which real type matched
        state:{…},              ◀─ NEW: snapshot (agent_status, pending forms, outcome)
        rearm:"drop"|"re-arm-after-answer"|"judge"}  ◀─ NEW: Pattern 4 guard
    │ act: blocked → list_pending_forms → answer_form (returns
    │   next_action re-arm) → re-arm watch_session
    │ done  → DROP (rearm:"drop"; blind re-arm would re-fire the
    │          arm-time check → wake loop)
```

**SSE filter construction — the concrete change:**

```python
# v1.0 (repo watcher.py run()): 5/8 TERMINAL entries phantom; extra filter
# carries 3 more phantom types — they can never match, silently.
types = list(TERMINAL_EVENTS) + ["session.status", "session.updated",
                                 "question.created", "question.asked"]

# v1.1: real enum only (source of truth: live /openapi.json, 101 types)
DONE_EVENTS    = {"session.execution.succeeded",
                  "session.execution.failed",
                  "session.execution.interrupted"}
BLOCKED_EVENTS = {"form.created", "permission.asked"}
# default filter = DONE_EVENTS | BLOCKED_EVENTS (until-driven)
# with --events T1,T2: filter = caller list (server-side filtered via `types`
#   query param); optional hardening: validate against the live
#   /openapi.json enum once at startup (server-ROOT url, not /api — derived
#   from config.resolve_service host/port) and exit 3 with a clear message on
#   unknown types instead of a silently-dead stream (AF-3 hazard). MEDIUM
#   confidence pending a probe of the endpoint's auth requirement.
# per-session filtering STAYS client-side on data.sessionID (existing).
```

**`session.idle` / `session.status`:** never a completion signal (deprecated/ephemeral per FEATURES delta 1). `session.status` may be used for busy-gating only; the done-set above is final.

### Resume Side: herdr mode (new flow)

```
resume_sessions({session_id? | agent_name?, prompt?, cwd?, readiness_timeout?})
  │
  ├─ mode = config.resolve_launch_mode()          # existing helper
  │
  ├─ api mode (UNCHANGED v1.0 behavior):
  │    prompt required → POST /session/{id}/prompt {"text": prompt}
  │    (resume defaults to starting the agent; resume:false = inbox-only)
  │    → {status, session_id, launch_mode:"api", …}
  │
  └─ herdr mode:
     1. ID recovery: strict _validate_session_id(^ses_[A-Za-z0-9_-]+$), or
        agent_name → `herdr agent list` → _session_id_from_agent (live panes);
        fallback list_sessions / GET /api/session (historical/closed tabs).
        Unknown → LOUD not-found error naming the id (never silently create).
     2. TS-6 guard (Pattern 6): pending form → refuse (answer_form first);
        live agent on target → prompt existing / report liveness; busy → warn
        or refuse; dead → continue.
     3. Tab provisioning: _ensure_bridge_workspace() + _create_bridge_tab()
        (existing). Stale label collision (dead agent's tab still labeled):
        _close_tab the stale tab, or reuse its pane for agent start —
        implementer choice, both reuse existing helpers.
     4. herdr agent start <name> --kind opencode --pane <root_pane>
        --timeout <ms> -- --session <ses_id>
        (launch_session's argv shape + `--session` after `--`; live-verified)
     5. Soft-gate + poll verify (Pattern 5): tolerate gate timeout → poll
        `herdr agent get` until agent_session.value == target (hard gate).
     6. Return launch_session-shaped JSON + resume_mode:"herdr"
        + next_action: arm watch_session(session_id) if a wake is wanted
        (composes with the watch side; watcher is mode-agnostic).
```

**API-native mode is deliberately unchanged** (todo + PROJECT.md): no herdr involvement, prompt into the existing session.

## Recommended Build Order

Dependencies (FEATURES graph): TS-1 → TS-2 → TS-3/TS-4 on the watch side; TS-6 → TS-5 on the resume side; the two sides are architecturally independent ("can proceed in parallel after TS-1/TS-3 land") — but the project's sequential-delegation constraint and the shared files (`tools.py`, `schemas.py`, `__init__.py`) make sequential execution the right call anyway.

| # | Phase | Files | Scope | Depends on |
|---|-------|-------|-------|------------|
| 1 | **Watcher contract fix** | `plugin/watcher.py`, `tests/test_watcher.py` (new) | TS-1 real event enum (remove 5/8 phantom TERMINAL entries + 3 phantom extra filters); in-stream blocked (`form.created`/`permission.asked`); `run()` += `event_types`/`loop_through_blocked`/`no_arm_wake`; stdout JSON += `fired_event`/`state`/`rearm` (single line, concise-mode survivable); argparse += `--events`/`--loop-through-blocked`/`--no-arm-wake`/`--watch-id`; exit codes 0/2/3 UNCHANGED (notify semantics depend on exit). TS-3 regressions: already-done → immediate exit 0; already-blocked → exit 0 with form (issue #5 acceptance). Loop mode shipped opt-in, default OFF. | — (first domino) |
| 2 | **Tool surface + re-arm contract** | `plugin/tools.py`, `plugin/schemas.py`, `tests/test_answer_form.py` | TS-4: `watch_session` += the 3 new params → argv passthrough; `next_action` in `watch_session` + `answer_form` returns; `WATCH_SESSION_SCHEMA` updated (all additive/optional — v1.0 callers see identical behavior); README triage note (`subscribe_events` = in-call poll, `watch_session` = wake). | Phase 1 (passes through its argv flags + payload `rearm` field) |
| 3 | **`resume_sessions`** | `plugin/tools.py`, `plugin/schemas.py`, `plugin/__init__.py`, `tests/test_resume_sessions.py` (new), README | TS-5 + TS-6 in one phase (TS-5 requires TS-6; guard is ~30 lines on existing helpers): new handler + `RESUME_SESSIONS_SCHEMA` + registration (10 → 11). Internal task order: ID recovery → guard → tab → start → verify → response. Live smoke: throwaway herdr workspace probe (STACK pattern), closed afterward. | Phase 2 only for the `next_action` wording (references the settled `watch_session` contract); code paths otherwise independent |
| 4 | **P2 triggers (not scheduled)** | — | D-3/D-4 registry + `cancel_watch` (trigger: observed re-arm storms / orphan watchers → new `plugin/watch_registry.py`, stdlib pidfile under `~/.local/state/hermes-opencode-bridge/watches/<watch_id>.json`, watcher writes at startup, `cancel_watch` kills by pid, `--watch-id` becomes the key); D-5 multi-session (`run(sessions=[...])`, split tool layer into `watch_events` only if semantics diverge); D-6 durable catch-up (`GET /api/experimental/session/:id/log?after=&follow=` — only if missed-event wakes observed); D-1 loop-default flip after field evidence. | Phases 1–3 proven in the field |

**Ordering rationale:**
- **Phase 1 first:** TS-2's wake rides on TS-1's matches — a watcher filtered on phantom events never exits on the real transition, so no wake ever lands. It also closes the root of issue #5 (High, confirmed) and the mid-stream blocked wake-loss window. Lowest cost, highest leverage.
- **Phase 2 second:** the tool layer is a thin passthrough of the Phase-1 contract; the re-arm hints need the wake payload's `rearm` field to distinguish drop vs re-arm (Pattern 4's loop-prevention rule).
- **Phase 3 third:** independently buildable (could precede Phase 2 if resume were prioritized), but the milestone headline is wake, Phase 3's `next_action` references the settled watch contract, and sequential execution avoids merge friction on the three shared files.
- **Phase 4 gated:** registry/cancel/multi-session are pileup-responses; building them before pileups are observed adds surface without evidence (FEATURES MVP deferral).

## Scaling Considerations

This plugin is single-operator, local-process scale — the axes that matter are watcher processes and watched sessions, not users.

| Scale | Architecture Adjustment |
|-------|-------------------------|
| 1 watched session (v1.1 target) | Current design suffices; one detached watcher per wake. |
| A few sessions, re-arm storms | Watcher pileup is the first bottleneck (no registry in v1.1). Mitigation now: `next_action` discipline + `rearm` field. Fix when observed: D-3 takeover registry (re-arm REPLACES the watch for the same session, never adds). |
| N sessions watched concurrently | D-5: `run(session_ids=[...])` with per-event set membership; ONE finite watcher, one wake naming which session changed (fewer wakes, one budget). Do not spawn N watchers. |
| OpenCode upgrade | Re-dump the live `/openapi.json` event enum and diff before trusting any cached type list (STACK dev-tool rule); the watcher's default set is 6 strings — trivial to re-verify. |

**First bottleneck:** watcher pileup on re-arm storms → registry (Phase 4). **Second:** mid-stream blocked visibility → fixed in Phase 1 (in-stream `form.created`).

## Anti-Patterns

### Anti-Pattern 1: Resident daemon watcher
**What people do:** keep a watcher alive to "never miss an event" (PROJECT.md v2 backlog even lists "daemon/watch mode").
**Why it's wrong:** wake = process exit; a process that never exits fires notify-on-complete never. Plugins also cannot register gateway-side push (`admit_internal_event` is gateway-owned; `PUT /api/experimental/push/session/{id}` is a phone bell, not an agent wake).
**Do this instead:** finite watcher run + supervisor re-arm (Patterns 1/4); if a daemon is ever pursued, it must emit finite wake units through a gateway-owned path.

### Anti-Pattern 2: Phantom event types
**What people do:** subscribe `session.execution.{done,completed,finished,canceled,cancelled}`, `session.updated`, `question.{created,asked}` (5/8 of the current `TERMINAL_EVENTS` map + 3 extra filters).
**Why it's wrong:** none exist in the v2.4.5 101-type enum — a silently-dead watcher. `message.*` strings are RPC methods, not bus events. `session.idle` is deprecated; `session.status` is ephemeral and not a completion signal.
**Do this instead:** real enum only (done = `session.execution.{succeeded,failed,interrupted}`; blocked = `form.created`, `permission.asked`); live `/openapi.json` is the source of truth.

### Anti-Pattern 3: Blind relaunch onto a live session
**What people do:** resume by spawning a second TUI client on a session that already has a live agent.
**Why it's wrong:** two writers to one session lose messages (Claude Code documented hazard); herdr dual-runner collision.
**Do this instead:** Pattern 6 — prompt-the-existing-live-agent first; relaunch only when the target is confirmed dead.

### Anti-Pattern 4: Future-only ad-hoc SSE scripts
**What people do:** `curl -N /api/event | grep …` to watch "quickly".
**Why it's wrong:** `/api/event` is volatile (no replay of pre-subscription events; overflow fails the stream) — state that existed at arm time is invisible. This is the confirmed root cause of issue #5.
**Do this instead:** the native watcher with arm-time initial check (Pattern 2), or nothing.

### Anti-Pattern 5: Re-arm without the hint / blind re-arm on done
**What people do:** re-arm `watch_session` after every wake, including `done` wakes.
**Why it's wrong:** with arm-time checking (Pattern 2), re-arming a done session re-fires the immediate wake → stall loop (opencharly-measured hazard).
**Do this instead:** honor the wake payload's `rearm` field: `drop` on done, `re-arm-after-answer` on blocked (non-loop).

### Anti-Pattern 6: Editing the installed copy
**What people do:** patch `~/.hermes/plugins/hermes-opencode-bridge/` directly for a quick fix.
**Why it's wrong:** observed divergence — the installed copy currently LACKS the repo's WR/IN review fixes; edits drift and live tests then validate stale code.
**Do this instead:** edit repo `plugin/`, sync to the install location, test against the real installation (TEST-01/02).

## Integration Points

### File/Function Level — NEW vs MODIFIED vs UNCHANGED

| File | Status | Concrete change |
|------|--------|-----------------|
| `plugin/watcher.py` | **MODIFIED** | Replace phantom `TERMINAL_EVENTS` entries with `DONE_EVENTS`/`BLOCKED_EVENTS` real sets; add in-stream blocked branch in `run()`'s SSE loop (before the deadline check); extend `run(session_id, until, timeout_ms, event_types=None, loop_through_blocked=False, no_arm_wake=False)`; extend `main()` argparse (`--events`, `--loop-through-blocked`, `--no-arm-wake`, `--watch-id`) and stdout JSON (`fired_event`, `state`, `rearm`); loop-mode form-resolution wait. Exit codes 0/2/3 and the `_iter_sse`/`_check_api`/`_session_payload`/`_has_pending_form` skeleton UNCHANGED. |
| `plugin/tools.py` | **MODIFIED + 1 NEW HANDLER** | `watch_session()`: accept `event_types` (list[str], validated like `subscribe_events` does), `loop_through_blocked` (bool), `no_arm_wake` (bool) → append to watcher argv; add `next_action` to the armed return. `answer_form()`: add `next_action` re-arm hint to ok/escalate returns. NEW `resume_sessions()` + private helpers (`_resume_resolve_target`, `_resume_guard`, `_herdr_resume_start` — Pattern 5/6 flows). |
| `plugin/schemas.py` | **MODIFIED** | `WATCH_SESSION_SCHEMA.properties` += `event_types` (array of string), `loop_through_blocked` (boolean, default false), `no_arm_wake` (boolean, default false); description updated for unified wake conditions. NEW `RESUME_SESSIONS_SCHEMA` (dict-schema convention: `session_id`, `agent_name`, `prompt`, `cwd`, `readiness_timeout`; `session_id` or `agent_name` required — enforce in handler like existing tools). |
| `plugin/__init__.py` | **MODIFIED** | One more `ctx.register_tool(name="resume_sessions", toolset="hermes_opencode_bridge", schema=schemas.RESUME_SESSIONS_SCHEMA, handler=tools.resume_sessions)` — 10 → 11 tools. |
| `plugin/client.py` | **UNCHANGED** | `build_client()` covers all new HTTP needs; the optional `/openapi.json` validation fetch derives host/port from `config.resolve_service` (server-root URL, outside the `/api` base). |
| `plugin/config.py` | **UNCHANGED** | `resolve_launch_mode()` (resume branch), `resolve_bridge_workspace_label()`, `resolve_service()` already sufficient. |
| `plugin/plugin.yaml` | **UNCHANGED** | Registration is code-side. |
| `plugin/README.md` | **MODIFIED** | Wake payload format (single-line JSON fields), re-arm rules (drop vs re-arm-after-answer — Pattern 4), resume flow + guard refusals, phantom-type fix note, `subscribe_events` vs `watch_session` triage, `--no-arm-wake` expert flag. |
| `tests/test_watcher.py` | **NEW** | Issue #5 regressions (already-done → immediate exit 0 matched=done; already-blocked → exit 0 + form detail); in-stream blocked on `form.created`; real-enum matching; payload contract (single line, fields present); loop arc = ONE wake; exit 2/3 paths. Offline `httpx.MockTransport` for request construction only; live smoke per TEST-01/02. |
| `tests/test_resume_sessions.py` | **NEW** | ID recovery (strict id / agent_name via herdr / historical via list); guard refusals (form pending, busy, live agent); soft-gate verify success + failure (wrong-id creates-new-session case); api-mode prompt branch; loud not-found. |
| `tests/test_answer_form.py` (+ existing suite) | **MODIFIED** | `next_action` assertions; existing watcher/launch tests stay green (issue #5 acceptance criterion). |

### Reuse Inventory (existing helpers the new code builds on — do not reimplement)

| Helper (repo `plugin/tools.py`) | Used by |
|----------------------------------|---------|
| `_validate_session_id` / `_validate_generic_id` (WR-01) | resume id validation; watch param validation |
| `_session_id_from_agent` | resume ID recovery from `herdr agent list`; guard's live-agent scan |
| `_watch_resolve_session_id` (OpenCode-first, WR-03 error surfacing) | resume `agent_name` → session id fallback path |
| `_herdr_result` / `_envelope_result` / `_herdr_reachable` | all herdr calls in resume (prerequisite probe included) |
| `_get_session` / `_api_session_status` / `list_pending_forms` | TS-6 guard state classification |
| `_probe_session_exists` (IN-05, fail-open) | resume precheck pattern reference |
| `_ensure_bridge_workspace` / `_create_bridge_tab` / `_close_tab` | resume tab provisioning + stale-label cleanup |
| `launch_session`'s agent-start argv shape + `agent get` readiness poll | resume start + soft-gate verify (template, not called) |
| `_launch_session_api` | api-mode resume branch reference (prompt into existing session) |
| `_last_assistant_text` | post-done result reading on a done wake (optional enrichment) |

### Internal Boundaries

| Boundary | Communication | Notes |
|----------|---------------|-------|
| tools.py ↔ watcher.py | argv (file-path invocation `python <plugin>/tools.py watch …`, not `-m`, so it works from any cwd) + single-line stdout JSON + exit codes | The ONLY contract between arm and wake; extend by adding flags/fields, never by changing exit semantics. |
| plugin ↔ Hermes gateway | gateway-owned `terminal(background=true, notify_on_complete=true)`; wake = process exit | Plugin never injects wakes itself (AF-2/AF-6 locked). |
| plugin ↔ herdr | CLI subprocess + JSON envelope parsing (`result.*` — never the top-level `id`) | Resume adds one argv shape (`-- --session <id>`); no new herdr surface. |
| plugin ↔ OpenCode | httpx Basic auth, `/api` prefix | No new endpoints beyond the optional `/openapi.json` enum validation fetch (server root). |

## Open Items

- **OpenCode `-s` continues-or-creates:** verify empirically after Phase 3; the `agent_session.value == target` hard gate is the architectural containment (Pattern 5).
- **`/openapi.json` validation fetch:** confirm the endpoint path/auth from a non-`/api` base before building the optional hardening (MEDIUM confidence).
- **Stale tab label collision on resume:** close-old vs reuse-pane is implementer choice; both reuse existing helpers.
- **PROJECT.md version bump:** says OpenCode v2.4.3; live server is v2.4.5 (STACK.md) — bump the doc and re-dump the enum at Phase 1 start.
- **Deployment sync:** repo `plugin/` is ahead of the installed copy (WR/IN fixes) — sync before any v1.1 live test.

## Sources

- **Local primary (read directly 2026-12-06):** repo `plugin/watcher.py`, `plugin/tools.py`, `plugin/schemas.py`, `plugin/__init__.py`, `plugin/client.py`, `plugin/config.py` (17:40 state, includes WR-01…05/IN-01…05 fixes) + installed copy at `~/.hermes/plugins/hermes-opencode-bridge/` (16:19 state) — divergence documented above. Confidence: HIGH (empirical).
- **`.planning/research/STACK.md` (2026-12-06):** live-verified event catalog (101 types, phantom list), resume mechanism (`agent start -- --session`, 3 live probes), integration-surface table, notify-on-complete contract. Confidence: HIGH (primary/empirical per its protocol).
- **`.planning/research/FEATURES.md` (2026-12-06):** TS-1…TS-6 / D-1…D-6 / AF-1…AF-7 landscape, dependency graph, MVP deferrals, opencharly/Claude-Code reference behaviors. Confidence: MEDIUM (seam tiers) — carried, not re-researched.
- **Todos (`.planning/todos/pending/`, 2026-12-06):** wake-delivery agreed decision (notify-on-complete primary; CLI injection excluded; re-arm hints; bounded-loop option; supervisor re-arm for multi-wake); resume scope (HERDR relaunch in tab, API mode unchanged); issue #5 acceptance criteria (arm-time safety, regression tests, docs, native-waiter-only guidance).
- **`.planning/notes/2026-12-06-herdr-resume-session-relaunch-opencode-id.md`:** `resume_sessions` intended-tool design (Kirosbr clarification: relaunch old session; recover OpenCode session ID first; API mode = prompt existing session).
- **Confidence seam:** `gsd-tools query classify-confidence` → context7 MEDIUM (carried from STACK/FEATURES; no new Context7 queries needed — this document synthesizes local primary sources + completed research). No research-plan fetches were required: all external claims were already cached/verified in the STACK.md phase (digest keys `2fc2873c…`, `219a939f…`, `d31616f1…`, `7d3fb341…`).

---
*Architecture research for: hermes-opencode-bridge v1.1 "Session Wake & Resume" — integration of generic event watch/wake-up + HERDR resume-by-session-ID into the existing plugin*
*Researched: 2026-12-06*
