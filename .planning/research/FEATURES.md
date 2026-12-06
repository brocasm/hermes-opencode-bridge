# Feature Research

**Domain:** AI agent orchestration bridge — event watch/wake + session resume (hermes-opencode-bridge v1.1 "Session Wake & Resume")
**Researched:** 2026-12-06
**Confidence:** MEDIUM (seam tiers: context7 MEDIUM; websearch MEDIUM after full-text fetch + cross-source verification)

## Deltas vs STACK.md (carry forward, do not re-research)

1. **`session.idle` is DEPRECATED.** STACK.md listed done = `session.execution.{succeeded,failed,interrupted}` + `session.idle`. Context7 (source: `packages/schema/src/session-event.ts`) shows `session.idle` is replaced by the **ephemeral** `session.status` busy/idle/retry indicator, which is explicitly **not a completion signal**. Refined done-set: `session.execution.{succeeded,failed,interrupted}` only (durable, carry `sessionID`; `failed` carries `error`, `interrupted` carries `reason: user|shutdown|superseded|inactivity`). Use `session.status` for **busy-gating**, never for completion.
2. **New discovery — durable replay endpoint exists.** `GET /api/experimental/session/:sessionID/log?after=<seq>&follow=true` returns stored **durable** session events after a sequence number, then continues live with an `EventLog.Synced` marker. This is the catch-up path for the volatile `/api/event` stream (feeds differentiator D-6).
3. **`form.created` / `form.replied` / `form.cancelled` and `permission.asked` are EPHEMERAL** (no replay). A blocked state that existed before you subscribed is invisible to the stream → strengthens the initial-state-check requirement (TS-3): poll `list_pending_forms` at arm time, don't rely on the event alone.
4. **`/api/event` is volatile by contract** (OpenAPI annotation): "a slow consumer overflows and fails the stream, and events during disconnection are missed." Query param `types` filters server-side; stream opens with a `server.connected` envelope and a 15s heartbeat.
5. **Hermes wake timing detail:** a background process finishing **while the launching turn is still running** has its completion queued as the agent's next turn **plus** an immediate one-line `concise` status; otherwise the agent reports the result on the new turn with no separate status line. Injection requires an `admit_internal_event` receipt (a handler returning `None` is NOT acceptance; refused admission refunds claimed batch siblings). Verbosity: `display.background_process_notifications` / `HERMES_BACKGROUND_NOTIFICATIONS` ∈ {concise (default), all, result, error, off}.

## Feature Landscape

### Table Stakes (Users Expect These)

Features users assume exist. Missing these = the bridge cannot do its job (wake a supervisor, resume a session).

| Feature | Why Expected | Complexity | v1.0 Dependency | Notes (concrete expected behavior) |
|---------|--------------|------------|-----------------|-------------------------------------|
| TS-1: Corrected event-type set in watcher | A watcher that subscribes to phantom events never fires; users expect `watch` to actually wake on done/blocked | LOW | `watcher.py` SSE loop + `subscribe_events` types param | Replace TERMINAL_EVENTS (5/8 phantom: `session.execution.{done,completed,finished,canceled,cancelled}`, `session.updated`, `question.created/asked`) with the real enum: done = `session.execution.{succeeded,failed,interrupted}`; blocked = `form.created`, `permission.asked`. Never subscribe `session.idle` (deprecated). Expected: `watch --until done` on a completing session fires exactly once on its terminal execution event; `--until blocked` fires on form.created/permission.asked for that `sessionID`. |
| TS-2: Wake-on-complete delivery (gateway notify-on-complete) | Core value prop: Hermes orchestrates without manual intervention; a watch that produces no wake is broken | LOW–MED | Plugin tool registration + herdr launch path; gateway watcher is Hermes-owned (`run_notifications.py::arm_process_watcher`) | Run watcher as a Hermes background terminal command with `notify_on_complete=true`; **exit IS the notification** (harness constraint: an agent is woken ONLY when a background command completes). Every exit (0=matched / 2=timeout / 3=error) must produce exactly one wake with the single-line JSON payload. Never start with `&`/`nohup`/`disown` — a detached process wakes no one. Locked decision: this is the primary wake path; `hermes chat` injection is excluded. |
| TS-3: Initial-state-safe arming (Gitea issue #5) | Watching an already-done/blocked session must wake immediately, not wait for a future event that will never come | LOW | `watcher.py` `run()`/`_check_api()` initial check; `list_pending_forms` | Mechanism exists in the native watcher; make it contractual: regression test on already-done fake session → immediate exit 0 `matched=true`; same for already-blocked+form → exit 0 with form detail. Docs must state the pairing with notify-on-complete wakes immediately. opencharly equivalent: **ARM wake** (items already needing attention wake at arm; re-arm suppresses the re-wake via `--no-arm-wake`). Ad-hoc future-only SSE scripts are the anti-pattern (see Anti-Features). |
| TS-4: Re-arm hint in tool returns (`next_action`) | Supervisors forget to re-arm after acting on a wake → silence forever; the loop is arm→wake→act→re-arm | LOW | Tool return JSON (`watch_session`, `answer_form`) | Locked decision: `answer_form`/wrapper returns `next_action: re-arm watch_session(...)`. Extend: the hint must distinguish "re-arm fresh" vs "drop this session" (finished/STATE-already-fired sessions must not re-fire — opencharly measured stall-loop hazard). Expected: every `watch_session` return contains an explicit re-arm or drop instruction; every `answer_form` return on a watched session contains the re-arm hint. |
| TS-5: `resume_sessions` tool (resume-by-ID with ID recovery) | The intended v1.1 tool (per `.planning/notes/2026-12-06-herdr-resume-session-relaunch-opencode-id.md`); callers must be able to pick up a session by ID after wake/close | MED | `_session_id_from_agent`, `_watch_resolve_session_id`, `launch_session` (`agent_args` passthrough after `--`), `list_sessions` | Caller passes a `ses_*` ID (validated `^ses_[A-Za-z0-9_-]+$`) or an agent/pane name to recover the ID (`herdr agent list` → `agent_session.value`, or `GET /api/session`). HERDR mode: relaunch `herdr agent start <name> --kind opencode --pane <pane> -- --session <ses_id>` (OpenCode `-s` continues-or-creates — **verify empirically after implementation**). API mode: prompt the existing session (`POST /session/{id}/prompt`). Claude Code equivalent: `--resume <id>` works from any directory with strict single-match lookup; unknown ID → explicit "No conversation found" error, **never** a silent new session. Expected: resume of a known-dead session restores context; resume of unknown ID fails loudly with the ID in the message. |
| TS-6: Busy/blocked target guard with actionable refusal | Resuming over a live target collides; two writers to one session lose messages (Claude Code documented hazard); a prompt is not sent while a session waits on a question | LOW–MED | `session.status` (ephemeral busy/idle/retry), `list_pending_forms`, soft-gate+poll pattern (STACK.md) | Before resume/relaunch, check target state: **live+idle → prompt directly (preferred over duplicate relaunch)**; live+busy → queue/inbox or refuse with guidance; blocked-on-form → `answer_form` first, then resume; not live → relaunch with resume params. Refusals name the state + next action (Claude Code pattern: "session is running in the background, run `claude attach <id>` or stop it first"). Expected: the bridge never spawns a duplicate TUI client for a live session; every refusal is actionable. |

### Differentiators (Competitive Advantage)

| Feature | Value Proposition | Complexity | v1.0 Dependency | Notes (concrete expected behavior) |
|---------|-------------------|------------|-----------------|-------------------------------------|
| D-1: Bounded loop through `blocked` | One wake for the whole blocked→done arc instead of one per transition; supervisor isn't re-pinged mid-resolution | MED | `watcher.py` loop, `answer_form` | Locked decision: on `blocked`, wait for form resolution, keep listening until done/global timeout — no intermediate wake. opencharly STATE-vs-DELTA lesson: done/blocked behave like STATE events — a finished session dropped from continued watching prevents re-fire loops on re-arm. Expected: watching a session that goes busy→blocked→resolved→done produces ONE wake (matched at done or timeout), not three. |
| D-2: Wake payload enrichment (fired event + full state snapshot) | A second change in the same poll window must never be hidden; supervisors act on the wake line alone | LOW | `watcher.py` stdout contract | stdout is already single-line JSON `{status, matched, session_id, until, detail}`; add `fired_event` (which real type matched) + a current-state snapshot of the target (status, pending forms). opencharly: every arm/wake/status line ends with the item's FULL state. Expected: wake JSON answers "what changed AND what is the state now" without a follow-up API call. |
| D-3: Watch registry — dedupe + takeover lock | Re-arms replace the old watch instead of piling up; exactly one watcher per session | MED | none new (pidfile/registry infra) | opencharly lock semantics: lock keyed on watched items+events; arming the same watch twice TAKES OVER the first; re-arm never adds. Measured hazard: unanchored process counting showed 3 "watchers" for 1 real watcher. Expected: re-arm with same (session_id, until) replaces the running watcher; process/registry inspection shows exactly one live watcher per session. |
| D-4: `cancel_watch` | Explicitly abandon a watch (today the watcher only self-terminates; no cancel tool exists) | MED | D-3 registry | opencharly exit-143 pattern (taken over or terminated). Expected: `cancel_watch(session_id)` terminates the registered watcher; the killed run does NOT produce a spurious wake (or produces one clearly marked `cancelled`). |
| D-5: Multi-session watch | Supervisor waits on N sessions with ONE finite watcher — fewer wakes, one budget | MED–HIGH | D-3 registry | opencharly: ONE watch over every item you depend on; narrowing the event set is "the one thing an agent gets wrong" (a narrowed watch sat silent ~40 min on a real stall). Default broad, narrow deliberately with a stated reason. Expected: one wake line names WHICH session changed; per-session `until` lists supported. |
| D-6: Durable-log catch-up for missed events | `/api/event` is volatile by contract (overflow fails the stream; disconnect misses events); the experimental durable session log enables reconnect-and-catch-up instead of re-arming blind | HIGH (experimental endpoint) | `watcher.py` API fallback poll | `GET /api/experimental/session/:sessionID/log?after=<seq>&follow=true` replays stored durable events after a sequence, then goes live (`EventLog.Synced` marker). Only worth building if missed-event wakes are actually observed; the arm-time initial check (TS-3) already covers the common miss. Expected: after a stream drop, the watcher resumes from the last seen sequence and does not re-fire already-reported events. |

### Anti-Features (Commonly Requested, Often Problematic)

| Feature | Why Requested | Why Problematic | Alternative |
|---------|---------------|-----------------|-------------|
| AF-1: Resident daemon watcher ("always-on watch") | Feels like the safest way to never miss an event | Harness constraint: an agent is woken ONLY when a background command COMPLETES — a watcher that never exits gives NO wake. Also: plugins cannot register gateway-side push. **Tension flag:** PROJECT.md v2 backlog lists "daemon/watch mode"; if pursued, the daemon must still emit finite wake units through a gateway-owned path — resolve in phase planning, do not assume a daemon wakes anyone. | Finite watcher run + supervisor re-arm (TS-2 + TS-4); registry (D-3) keeps re-arms from piling up. |
| AF-2: `hermes chat` CLI injection of wake text | Direct path to "deliver the event to the agent" | Locked out: `-s` is `--skills` not `--session`; `-r/--resume` collides with resume semantics; dual-runner collision risk. | Gateway notify-on-complete (TS-2) — the gateway's own `arm_process_watcher` is the only wake producer for plugins. |
| AF-3: Phantom event types (`session.execution.done`, `session.updated`, `question.created/asked`, …) | They sound right; 5/8 of current TERMINAL_EVENTS | They do not exist in the live 101-type enum (verified against `/openapi.json` + upstream schema source). Subscribing to them = a silently-dead watcher. | Real enum only (TS-1); treat the enum in live `openapi.json` as the source of truth, re-verified per OpenCode upgrade. |
| AF-4: Future-only ad-hoc SSE scripts | Quick to write: `curl -N /api/event \| grep …` | They miss state that already existed at arm time (ephemeral events don't replay; the stream is volatile) — the root cause of issue #5. Every ad-hoc script re-introduces the race. | Native watcher with arm-time initial API check (TS-3); never hand-roll a watch. |
| AF-5: Duplicate TUI client / blind relaunch onto a live session | "Just open another pane on it" | Two writers to one session: Claude Code documents message loss when the same session is resumed in two places; herdr relaunch over a live agent risks dual-runner collision. | Prompt-the-existing-live-agent first (TS-6); relaunch only when the target is confirmed dead; `--fork-session`-style copy is out of scope (no OpenCode equivalent verified). |
| AF-6: Gateway-side push registration from the plugin | Would remove the watcher-exit indirection | Not possible: injection requires an `admit_internal_event` receipt owned by the gateway (`run_notifications.py`); a handler returning `None` is not acceptance, and refused admission refunds batch siblings. | notify-on-complete on the gateway's terminal background watcher (TS-2). |
| AF-7: Auto-answering forms on `blocked` wake | "Unattended resolution" sounds like the core value | Issue #5 explicitly lists it as a non-goal; auto-answers bypass user intent and can answer the wrong question with stale context. | `blocked` wake → supervisor (or user via the sourced-recommendation escalation path) decides; `answer_form` remains human/agent-in-the-loop. |

## Feature Dependencies

```
TS-1 event-fix ──requires──> TS-2 wake-on-complete   (watching phantom events never fires)
TS-2 wake ──requires──> TS-3 initial-state-safe arm  (wake must fire even on already-done/blocked)
TS-2 wake + TS-3 ──enhance──> TS-4 re-arm hint       (hint says re-arm fresh vs drop, per arm state)
TS-5 resume ──requires──> TS-6 busy/blocked guard    (resume must not collide with a live target)

D-1 bounded-loop ──requires──> TS-1 + answer_form (v1.0)
D-2 payload ──enhances──> TS-2
D-3 registry/lock ──enhances──> TS-2, TS-4 ; ──requires──> D-4, D-5
D-6 durable catch-up ──enhances──> TS-2 (resilience only)

[AF-1 resident daemon] ──conflicts──> TS-2 wake model (harness: exit IS the notification)
[AF-5 blind relaunch]  ──conflicts──> TS-6 guard / prompt-live-first policy
[AF-7 auto-answer]     ──conflicts──> issue #5 non-goals + answer_form UX
```

### v1.0 Foundation Map (what already exists)

| v1.1 feature | Builds on (v1.0 component) |
|--------------|----------------------------|
| TS-1 | `watcher.py` SSE loop (`data.sessionID` filter, `types` param), `subscribe_events` tool |
| TS-2 | Plugin tool registration (`__init__.py`), herdr launch path, Hermes gateway `arm_process_watcher` (upstream, owned) |
| TS-3 | `watcher.py` `run()` → `_check_api()` initial check, `list_pending_forms` tool |
| TS-4 | Tool return JSON conventions (`watch_session`, `answer_form` schemas in `schemas.py`) |
| TS-5 | `_session_id_from_agent`, `_watch_resolve_session_id`, `launch_session` `agent_args` passthrough, `list_sessions` |
| TS-6 | `session.status` ephemeral event, soft-gate+poll pattern (STACK.md), `list_pending_forms` |
| D-1 | `watcher.py` loop + `answer_form` |
| D-2 | `watcher.py` stdout single-line JSON contract |
| D-3/D-4 | New registry/pidfile infra (no v1.0 predecessor) |
| D-6 | `watcher.py` API-fallback poll (`MAX_CONSECUTIVE_ERRORS=15`, `POLL_INTERVAL_S=2.0`) |

### Dependency Notes

- **TS-2 requires TS-1:** the wake fires on watcher exit; a watcher matched against phantom events never exits on the real transition, so no wake ever lands. Event correction is the true first domino.
- **TS-2 requires TS-3:** issue #5 is the confirmed failure mode of wake-without-initial-check; shipping notify-on-complete on an unsafe arm converts a silent stall into a silent stall *with* a notification that never comes.
- **TS-5 requires TS-6:** resume is only safe with a target-state guard; Claude Code's own history shows the refusal-then-attach pattern had to be added after users hit running-session collisions (pre-v2.1.285 behavior).
- **D-3 before D-5:** multi-session watch without a takeover lock is how watcher pileup starts; registry is the prerequisite.
- **D-1 is independent of TS-5/TS-6** (watch side vs resume side) — the two v1.1 workstreams can proceed in parallel after TS-1/TS-3 land.

## MVP Definition

### Launch With (v1.1)

- [ ] TS-1 Corrected event-type set — without it nothing else wakes; lowest cost, highest leverage
- [ ] TS-2 Wake-on-complete via gateway notify-on-complete — the core value proposition of the milestone
- [ ] TS-3 Initial-state-safe arming + regression tests — closes Gitea issue #5 (High, confirmed); acceptance: already-done and already-blocked fake sessions exit 0 immediately
- [ ] TS-4 `next_action` re-arm hints in `watch_session`/`answer_form` returns — makes the bounded supervision loop survivable for an LLM supervisor
- [ ] TS-5 `resume_sessions` tool with ID recovery — the milestone's second headline feature; intended-tool status confirmed in planning notes
- [ ] TS-6 Busy/blocked target guard — cheap given `session.status`; prevents the duplicate-runner/collision class of failures

### Add After Validation (v1.x)

- [ ] D-2 Wake payload enrichment — trigger: supervisors can't act on bare `matched=true` and need the fired event + state snapshot
- [ ] D-1 Bounded loop through `blocked` — trigger: real supervised runs stall at blocked→done arcs with intermediate-wake confusion
- [ ] D-3 Watch registry (dedupe + takeover) — trigger: multiple watchers observed on one session after re-arm storms
- [ ] D-4 `cancel_watch` — trigger: users/supervisors need to abandon a watch explicitly

### Future Consideration (v2+)

- [ ] D-5 Multi-session watch — defer until single-session watch+registry is proven; needs D-3 first
- [ ] D-6 Durable-log catch-up — experimental endpoint; build only if missed-event wakes are observed in the field
- [ ] Wake coalescing/batching — largely handled upstream: the gateway queues completions arriving during a running turn as the next turn (`admit_internal_event` receipt); revisit only if Hermes changes
- [ ] Resolve the "daemon/watch mode" v2-backlog tension (AF-1): any daemon design must emit finite wake units through a gateway-owned path

## Feature Prioritization Matrix

| Feature | User Value | Implementation Cost | Priority |
|---------|------------|---------------------|----------|
| TS-1 Corrected event types | HIGH | LOW | P1 |
| TS-2 Wake-on-complete (notify-on-complete) | HIGH | LOW–MED | P1 |
| TS-3 Initial-state-safe arming (issue #5) | HIGH | LOW | P1 |
| TS-4 Re-arm hints (`next_action`) | HIGH | LOW | P1 |
| TS-5 `resume_sessions` + ID recovery | HIGH | MED | P1 |
| TS-6 Busy/blocked guard | HIGH | LOW–MED | P1 |
| D-1 Bounded loop through blocked | HIGH | MED | P2 |
| D-2 Wake payload enrichment | MED | LOW | P2 |
| D-3 Watch registry / takeover lock | MED | MED | P2 |
| D-4 `cancel_watch` | MED | MED | P2 |
| D-5 Multi-session watch | MED | MED–HIGH | P3 |
| D-6 Durable-log catch-up | LOW | HIGH | P3 |

**Priority key:**
- P1: Must have for v1.1 launch (the milestone's two headline capabilities: wake + resume)
- P2: Should have, add when field use shows the trigger
- P3: Nice to have, future consideration

## Competitor Feature Analysis

Comparable systems for wake/resume mechanics (not direct competitors — reference implementations):

| Feature | Claude Code | opencharly `gh watch` | OpenCode native / MCP events | Our v1.1 approach |
|---------|-------------|------------------------|-------------------------------|-------------------|
| Resume by ID | `claude --resume <id>` from any dir; strict lookup (current project → all projects, exactly-one match or not-found); name resume with picker on ambiguity | n/a (watches items, not sessions) | `GET /api/session` listing; `-s/--session` continues-or-creates | TS-5: `resume_sessions` with `^ses_` validation; ID recovery via `herdr agent list` → `agent_session.value`; explicit not-found error |
| Running/blocked target | Since v2.1.285: attach + forward CLI prompt as next turn; pre-285: refuse with `claude attach <id>` guidance; prompt NOT sent while session waits on a question (explicit reason) | Lock: a peer watching the same items won't yield → exit 6 (peer-conflict code) | `session.status` busy/idle/retry (ephemeral); forms block via `form.created` | TS-6: prompt-live-first policy; actionable refusal naming state + next action; `answer_form` before resume when blocked |
| Wake mechanism | Background-session completion notices; hooks (`SessionEnd` etc.) | Finite watcher run; **exit IS the notification**; harness wakes on background-command completion | Volatile SSE `/api/event` (overflow fails stream, disconnect misses events) | TS-2: gateway notify-on-complete on watcher exit; every exit code (0/2/3) wakes exactly once |
| Initial-state handling | — | **ARM wake**: items already needing attention wake at arm; `--no-arm-wake` suppresses on re-arm | None on `/api/event` (no replay); durable session log exists (experimental) | TS-3: arm-time API check (`_check_api` + `list_pending_forms`); TS-4 hint distinguishes re-arm-fresh vs drop |
| Event scoping | Hooks receive `session_id`, `transcript_path` | ONE watch, every item; `--events` only to narrow deliberately with a stated reason | `types` query param (server-side filter); `data.sessionID` per event | TS-1: real enum; per-session `data.sessionID==` filter (existing); narrow deliberately, default broad |
| Timeout as wake | — | `--timeout` deadline; TIMEOUT line IS the wake | — | Existing: `--timeout-ms` → exit 2; TS-2 makes the timeout exit wake the supervisor |
| Dedupe / coalescing | — | Single output line carries full state; first match wins; stable event names | MCP events extension pattern: opaque cursor + stable `eventId` → at-least-once with client dedupe; LangChain: events within 5s or during a wake are coalesced | D-2: payload enrichment; gateway turn-queueing handles cross-wake coalescing upstream |
| Duplicate-writer hazard | Documented: two resumes of one session → both write one transcript, messages can be lost; `--fork-session` to separate | Peer lock prevents double-watch | — | AF-5 + TS-6: never relaunch over a live session |

## Sources

- **Context7 `/anomalyco/opencode`** (upstream `dev`-branch source: `packages/schema/src/session-event.ts`, `packages/protocol/src/groups/event.ts`, `packages/protocol/src/groups/session.ts`, `packages/schema/src/permission.ts`, `packages/server/src/handlers/event.ts`) — confidence MEDIUM; cross-checked against live `/openapi.json` (101 event types) in the STACK.md phase
- **Context7 `/nousresearch/hermes-agent`** (`website/docs/developer-guide/gateway-internals.md`, `website/docs/user-guide/messaging/index.md`, `gateway/AGENTS.md`) — confidence MEDIUM; `notify_on_complete`, verbosity modes, `admit_internal_event` receipt semantics
- **opencharly.ai "git-workflow — watch-and-wake"** (full recipe text fetched) — confidence MEDIUM (verified); field-tested arm/wake/act/re-arm protocol, ARM wake, STATE-vs-DELTA, lock/takeover, exit-code taxonomy, measured stall-loop hazard
- **code.claude.com/docs/en/sessions** (full page fetched) — confidence MEDIUM (verified); resume-by-ID lookup order, running-session attach/refuse behavior, prompt-not-sent-while-question-waits, duplicate-transcript hazard, flags-not-restored caveat
- **modelcontextprotocol.io/extensions/events** + **langchain-ai/design-agent orchestration docs** (search snippets) — confidence LOW–MEDIUM; cursor/at-least-once delivery, wake coalescing within 5s windows
- **Local verified:** `.planning/research/STACK.md` (2026-12-06, authoritative stack deltas); Gitea issue #5 (High, confirmed — re-arm safety at any time incl. already done/blocked); `.planning/notes/2026-12-06-herdr-resume-session-relaunch-opencode-id.md` (`resume_sessions` intended-tool design); `plugin/watcher.py` + `plugin/schemas.py` + `plugin/__init__.py` source (10 registered tools, watcher exit codes 0/2/3, no cancel tool, no `resume` symbol in plugin .py)

**Verification notes (per protocol):** negative claims verified — phantom event types confirmed absent from live enum + upstream schema; "no `resume_sessions` tool" confirmed by grep (0 hits in plugin `.py`); "plugins cannot register gateway push" confirmed by Hermes gateway docs (admission is gateway-owned). Open item: OpenCode `-s/--session` continues-or-creates behavior must be verified empirically after TS-5 implementation (flagged in STACK.md and TS-5 notes).

---
*Feature research for: hermes-opencode-bridge v1.1 "Session Wake & Resume" (event watch/wake + session resume)*
*Researched: 2026-12-06*
