# Requirements — hermes-opencode-bridge

**Project:** hermes-opencode-bridge
**Defined:** 2026-12-05
**Updated:** 2026-12-09 (phase-10 re-verification green 7/7 — WAKE-07..11 + GATE-01 returned to Complete; #2388 revert condition met)
**Mode:** MVP (vertical slices)

## v1 Requirements

### Plugin foundation
- [x] **FOUND-01**: Plugin installs via `plugin.yaml` manifest and registers tools/hooks via `register(ctx)` under `~/.hermes/plugins/hermes-opencode-bridge/`
- [x] **FOUND-02**: Runtime config loading from `~/.config/opencode/service.json` (username/password) — never hardcoded
- [x] **FOUND-03**: HTTP client (httpx) with Basic auth against `opencode serve` under `/api` prefix

### Session piloting
- [x] **SESS-01**: List OpenCode sessions via `GET /api/session` and report agent/model/outcome
- [x] **SESS-02**: Detect pending ask-user questions via `session.form.list`
- [x] **SESS-03**: Answer/escalate ask-user questions: reason via OpenViking + active projects, reply via `session.form.reply` `{answer: {field_key: value}}`, escalate to user with sourced recommendation when confidence low
- [x] **SESS-04**: Pilot launched sessions via `event.subscribe` (SSE) — observe session.created/status/idle/execution events

### Launch & GSD piloting
- [x] **LAUNCH-01**: Launch new OpenCode sessions/agents via herdr CLI (TUI) — not pure REST API (bug #6573)
- [x] **LAUNCH-02**: Launch GSD workflows (e.g. `gsd-*` commands) via herdr-launched session; never send slash commands as prompt text
- [x] **LAUNCH-03**: Verify the expected step actually launched (session.outcome / events / explicit state)
- [x] **LAUNCH-04**: If an expected step is missing/stuck, delegate a new OpenCode session via herdr

### Testing
- [x] **TEST-01**: Real tests against the actual local installation (throwaway dir or container), not mocks for core flows — **live-verified 2026-12-05** (quick 261205): herdr launch + `list_sessions` against the real installation; offline suite 64 passed / 8 skipped
- [x] **TEST-02**: Smoke test: launch a session, list sessions, detect+reply to a form — **live-verified 2026-12-05** (quick 261205): pending form from the real `question` tool detected and reply accepted end-to-end

## v1.1 Requirements

### Event watch & wake

- [x] **WAKE-01** (TS-1): Watchers match only real OpenCode event types — done = `session.execution.{succeeded,failed,interrupted}`; blocked = `form.created` / `permission.asked` detected in-stream; phantom types removed (`session.execution.{done,completed,finished,canceled,cancelled}`, `session.updated`, `question.{created,asked}`); `session.idle` (deprecated) and `session.status` (ephemeral busy/idle) never treated as completion; a live-enum regression test guards against drift
- [x] **WAKE-02** (TS-2): Every watcher exit (0=matched / 2=timeout / 3=error) produces exactly one wake carrying single-line JSON stdout via notify-on-complete — the watcher runs as a gateway background terminal with `notify_on_complete=true`; no wake path depends on a resident daemon or CLI injection
- [x] **WAKE-03** (TS-3, Gitea issue #5): Arming a watcher on an already-done or already-blocked session wakes immediately (contractual arm-time API state check → exit 0 on match) — regression tests for already-done and already-blocked-with-pending-form; docs state the native-waiter-only re-arm rule; the pending-form check distinguishes confirmed vs unconfirmed (fail-open no longer silently reports "not blocked")
- [x] **WAKE-04** (TS-4): `watch_session` and `answer_form` return an explicit `next_action` (re-arm-fresh vs drop), and the wake payload carries a machine-readable `rearm` field — a blind re-arm on a done session cannot cause a wake loop
- [x] **WAKE-05** (D-1): User can opt into a bounded-loop watcher (`loop_through_blocked`, default OFF): after `blocked`, it waits for form resolution, then keeps listening until `done` or global timeout — one wake for the whole blocked→done arc, no intermediate wake, no forget
- [x] **WAKE-06** (D-2): Wake payload carries `fired_event` + state snapshot — minimal fields contractual in the watcher phase; deeper enrichment additive and single-line-JSON survivable in gateway concise mode

### Watch lifecycle ops (P2 items promoted into v1.1 by user decision 2026-12-07, overriding the research trigger-gate recommendation)

- [x] **WAKE-07** (D-3): A watch persists a **cursor** (`(session_id, event-type-set)` → last seen sequence) and a registry that dedupes and takes over — re-arming a session resumes after the cursor (a delivered event never re-fires) and REPLACES its existing watch, never adds (stdlib pidfile under `~/.local/state/hermes-opencode-bridge/watches/`, keyed by `--watch-id`) — orphan watchers, re-arm storms and stale-event re-fires structurally prevented
- [x] **WAKE-08** (D-4): User can cancel a watch (`cancel_watch` tool, 11 → 12 tools); a killed run does not produce a spurious wake — ships together with WAKE-07, never half-built
- [x] **WAKE-09** (D-6): User can recover missed events by replaying the durable session log from the persisted cursor for catch-up after arming — **the real route and `after`/`follow` shape must be verified against the running service before planning** (the documented `/api/experimental/session/:id/log` returned `400 InvalidRequestError ["sessionID"]` on four probe variants); experimental-endpoint stability caveat documented; graceful degradation to an API status+form poll when the endpoint is unavailable
- [x] **WAKE-10** (new, 2026-12-08, PO decision): Watch covers the **session tree** — resolve parentID descendants at arm time (children-resolution route live-verified before planning, same no-unverified-route rule as WAKE-09), listen to their events (real enum, WAKE-01), and sweep their forms + permissions: forms/permissions live on sub-agent sessions, not the orchestrator (field evidence 2026-12-08: `frm_2548b08ee0016MlQZkMpkbi0aj` on child `ses_dab7cdc71ffeofVhJlbTKvRTUi` while the orchestrator `/form`+`/permission` returned `[]`)
- [x] **WAKE-11** (new, 2026-12-08, PO decision): Liveness as a first-class signal — `--until stale --stale-after-ms` (default 30 min) computed from `time.updated` age; a frozen run wakes the pilot with additive status `stale` + exit 2 (single-line JSON) instead of expiring silently (field evidence: a 9 h frozen run produced zero events; two 2 h watches expired silently)
- [x] **GATE-01** (new, 2026-12-07): Every gate a wake reports is answerable — `list_pending_permissions` (`GET /api/session/{id}/permission`) and `answer_permission` (`once`|`always`|`reject`, `always` requiring explicit PO approval); waiter payload carries `gate: "form" | "permission"` so `next_action` names the right tool (a `permission.asked` wake currently has no answer path). PO decision 2026-12-08 (Q1): the pilot auto-answers `once` only for the known-safe class (read-only inspection, test runs, `git status/diff/log`); `always` and anything destructive stay PO-only — AF-7 (no auto-answering *forms*) unchanged

### Session resume

- [x] **WAKE-12** (new, 2026-12-11, Gitea issue #9, PO decision under carte blanche): A parent session that goes idle while descendants are still active is classified as **parent-supervising**, not `done` — the wake carries an additive signal with the active child ids/agents and a `next_action` that forbids re-prompting/re-arming the parent; the parent's newest assistant message text is attached verbatim (bounded, single-line-safe) when available, with graceful omission on API failure; zero active children preserves the current `done` payload byte-for-byte; tree resolution reuses the WAKE-10 `parentID` scan and never calls `/session/{id}/children` (404 on the installed service)
- [x] **WAKE-13** (new, 2026-12-11, Gitea issues #5/#6 comments): A re-prompted session is not classified `done` from a stale pre-re-prompt `time.idle` — terminal detection requires `time.idle > time.busy` (and a terminal `outcome` where available); a watcher armed after `herdr agent prompt` matches only a NEW completion; both `plugin/watcher.py::_session_done` and `plugin/tools.py::_api_session_status` use the same predicate
- [ ] **RESUME-01** (TS-5): User can resume an existing OpenCode session by ID (`resume_sessions` tool): strict `^ses_[A-Za-z0-9_-]+$` validation; ID recovery via herdr `agent list` (live panes) / `GET /api/session` (historical or closed-tab sessions); HERDR mode relaunches the session in a herdr tab with resume params (argv passthrough `-- --session <id>`, soft-gate + poll verification); API-native mode unchanged (prompt into existing session); composes with `launch_session` / `oneshot_session` semantics
- [ ] **RESUME-02** (TS-6): Resume is guarded before relaunch — prompt-live-first policy; actionable refusals naming state + next action (form-pending → answer_form first; live-idle → prompt existing agent; live-busy → warn/queue/refuse; dead → relaunch); never spawn a duplicate TUI client onto a live session; hard gate `agent_session.value == target` before `status: ok` (contains the `-s` continue-or-create silent-new-session hazard)

### Read-only session message retrieval (Phase 14, Gitea #10)

- [x] **DOE-01** — `read_session_messages` tool exposed in the bridge catalog: `session_id` required, `limit` default 5, `role` assistant/user/all, `last_text_only` default false, `include_tool_parts` default false, `full_text` default true; GET-only.
- [x] **DOE-02** — `last_text_only: true` returns the final assistant text untruncated with `session_id`/`text`/`created`/`message_id`.
- [x] **DOE-03** — Full mode returns messages newest-first, synthetic `idle` entries excluded by default, text parts concatenated.
- [x] **DOE-04** — `include_tool_parts: true` returns tool names and statuses; default omits them.
- [x] **DOE-05** — Unknown/invalid `session_id` returns a structured error, no crash, no side effect.
- [x] **DOE-06** — Only `GET /session/{id}/message` is used; no abort/close/prompt/form/permission reply.
- [x] **DOE-07** — Offline suite green + named tests for ordering, concatenation, last_text_only, tool parts and errors; `oneshot_session` contract unchanged.
- [x] **DOE-08** — `plugin/README.md`, `plugin/COVERAGE.md` and the tool catalog updated; no implementation outside the bridge repo.

### Prompt settle window (Phase 15, Gitea #15 — prefix recorded: `WAKE-14..19`)

- [x] **WAKE-14**: After `sent: true` in herdr mode, `prompt_session` polls `state_change_seq` (via `herdr agent get`) until it exceeds `state_change_seq_before` or the bounded timeout expires.
- [ ] **WAKE-15**: The response carries `state_change_seq_before`, `state_change_seq_after`, the observed `agent_status`, and a boolean `settled`.
- [ ] **WAKE-16**: When a fresh `outcome: null` child exists at return time, its `id`/`agent`/`title` are included (best-effort via the bridge session enumeration); absence is reported as inconclusive, never as "no delegation".
- [x] **WAKE-17**: Timeout returns the same payload with `settled: false` and a reason; it never raises and never blocks past the configured bound (default ≤3s; caller-controlled opt-in parameter, default small).
- [x] **WAKE-18**: Polling is strictly read-only — no duplicate prompt, no session write, no gate answer.
- [x] **WAKE-19**: Docs state the residual race (a child may still appear after the window; callers must re-enumerate before re-prompting). REST `api` mode unchanged; no change to `launch_session`/`watch_session`/`answer_form` contracts.

### Tool-call argument integrity (Phase 16, Gitea #16 — prefix recorded: `TGATE-01..05`)

- [x] **TGATE-01**: A tool_call to `prompt_session` carrying accented text over 500 chars reaches the agent prompt intact, with no scratch file involved (issue acceptance 1).
- [x] **TGATE-02**: A tool_call to `answer_form` with an accented `reason` consumes the form and `list_pending_forms` returns count 0 (issue acceptance 2).
- [ ] **TGATE-03**: Either real string parameter schemas or a bridge-side file/stdin helper removes the need for the ad-hoc scratch-script workaround (issue acceptance 3).
- [ ] **TGATE-04**: Skill `gsd-opencode-pilot` fallback section updated; the scratch-script workaround removed from the active procedure (issue acceptance 4).
- [x] **TGATE-05**: Faulty serialization layer identified with evidence (code location), and remedied in-repo or escalated cross-repo with that evidence; bridge-side remedy shipped regardless (issue acceptance 5 + DoR routing rule).

### Testing

- [ ] **TEST-03**: v1.1 features verified against the real local installation — new watcher regression suite green (issue #5 acceptance criteria), resume live smoke in a throwaway herdr workspace (closed afterward, verified gone), and repo-vs-installed sync + reload + tool-count verification gate before any live-test result is accepted

## v2 Requirements

- Daemon/watch mode for continuous monitoring — reconciliation note: conflicts with the wake constraint (a resident daemon never notifies; wake = process exit); any future daemon must emit finite wake units through a gateway-owned path — resolve in planning, never assume
- Fine-grained GSD phase control (beyond launch/verify/delegate)
- Multi-session watch (D-5) — prerequisite watch registry ships in v1.1 (WAKE-07/08); revisit when concurrent multi-session supervision is observed; split the tool layer into a `watch_events` surface only if per-session semantics diverge
- Wake coalescing/batching — largely handled upstream by gateway turn-queueing; revisit only if supervisor overload is observed
- Bounded-loop default flip (D-1) — v1.1 ships opt-in (WAKE-05); flip the default after field evidence

## Out of Scope

Global (carried from v1.0):

- Rewriting GSD phases or reimplementing GSD — OpenCode/GSD remains the execution engine
- Bypassing OpenCode's permission/consent system
- tmux-based transport
- Pure-API session launch for subagent-heavy workflows (REST hang bug #6573)

v1.1 exclusions (anti-features, locked):

- Resident daemon watchers — wake = process exit; a resident daemon never notifies (AF-1)
- `hermes chat` CLI injection — `-s` is `--skills`, resume is `-r/--resume`; dual-runner collision risk on gateway-served sessions (locked 2026-12-06, Kirosbr; AF-2)
- Phantom/aspirational event types — not in the live 101-type enum (AF-3)
- Future-only ad-hoc SSE scripts — issue #5 root cause; re-arm only via the native waiter (AF-4)
- Duplicate TUI clients / blind relaunch — duplicate-writer hazard, lost messages (AF-5)
- Gateway-side push registration from a plugin — event admission is gateway-owned (`admit_internal_event`), not available to plugins (AF-6)
- Auto-answering pending forms — explicit non-goal of issue #5 (AF-7)

## Traceability

| Requirement | Phase | Status |
|-------------|-------|--------|
| FOUND-01 | Phase 1 | Complete |
| FOUND-02 | Phase 1 | Complete |
| FOUND-03 | Phase 1 | Complete |
| SESS-01 | Phase 2 | Complete |
| SESS-02 | Phase 3 | Complete |
| SESS-03 | Phase 4 | Complete |
| SESS-04 | Phase 5 | Complete |
| LAUNCH-01 | Phase 6 | Complete |
| LAUNCH-02 | Phase 7 | Complete |
| LAUNCH-03 | Phase 7 | Complete |
| LAUNCH-04 | Phase 7 | Complete |
| TEST-01 | Phase 8 | Complete (live-verified 2026-12-05, quick 261205) |
| TEST-02 | Phase 8 | Complete (live-verified 2026-12-05, quick 261205) |
| WAKE-01 | Phase 9 | Complete |
| WAKE-02 | Phase 9 | Complete |
| WAKE-03 | Phase 9 | Complete |
| WAKE-04 | Phase 9 | Complete |
| WAKE-05 | Phase 9 | Complete |
| WAKE-06 | Phase 9 | Complete |
| WAKE-07 | Phase 10 | Complete |
| WAKE-08 | Phase 10 | Complete |
| WAKE-09 | Phase 10 | Complete |
| WAKE-10 | Phase 10 | Complete |
| WAKE-11 | Phase 10 | Complete |
| GATE-01 | Phase 10 | Complete |
| WAKE-12 | Phase 13 | Complete |
| WAKE-13 | Phase 13 | Complete |
| RESUME-01 | Phase 11 | Pending |
| RESUME-02 | Phase 11 | Pending |
| TEST-03 | Phase 12 | Pending |
| DOE-01 | Phase 14 | Complete |
| DOE-02 | Phase 14 | Complete |
| DOE-03 | Phase 14 | Complete |
| DOE-04 | Phase 14 | Complete |
| DOE-05 | Phase 14 | Complete |
| DOE-06 | Phase 14 | Complete |
| DOE-07 | Phase 14 | Complete |
| DOE-08 | Phase 14 | Complete |
| WAKE-14 | Phase 15 | Complete |
| WAKE-15 | Phase 15 | Complete |
| WAKE-16 | Phase 15 | Complete |
| WAKE-17 | Phase 15 | Complete |
| WAKE-18 | Phase 15 | Complete |
| WAKE-19 | Phase 15 | Complete |
| TGATE-01 | Phase 16 | Complete |
| TGATE-02 | Phase 16 | Complete |
| TGATE-03 | Phase 16 | Pending |
| TGATE-04 | Phase 16 | Pending |
| TGATE-05 | Phase 16 | Complete |
