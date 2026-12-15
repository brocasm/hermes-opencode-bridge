# Roadmap: hermes-opencode-bridge

## Overview

A Python plugin for Hermes Agent that lets Hermes orchestrate OpenCode sessions and GSD workflows end-to-end: launch sessions via herdr CLI (TUI), pilot them via HTTP API (list sessions, detect/answer ask-user questions, subscribe to events), verify GSD steps launched, and delegate new sessions when stuck. Vertical slices, fine granularity (8-12 phases), MVP mode.

## Phases

- [x] **Phase 1: Plugin Foundation** - plugin.yaml manifest, config loading from service.json, httpx Basic-auth client (completed 2026-12-05)
- [x] **Phase 2: Session Listing** - List OpenCode sessions via HTTP API and report agent/model/outcome (completed 2026-12-05)
- [x] **Phase 3: Ask-User Detection** - Detect pending ask-user questions via session.form.list (completed 2026-12-05)
- [x] **Phase 4: Ask-User Answering** - OpenViking-guided reasoning + session.form.reply, with escalation (completed 2026-12-05)
- [x] **Phase 5: Event Subscription** - Pilot launched sessions via event.subscribe (SSE) (completed 2026-12-05)
- [x] **Phase 6: Launch via herdr** - Launch new OpenCode sessions/agents via herdr CLI (TUI) (completed 2026-12-05)
- [x] **Phase 7: GSD Workflow Piloting** - Launch GSD workflows, verify step launched, delegate if stuck (completed 2026-12-05)
- [x] **Phase 8: Real Tests & Smoke** - Real tests against local installation + smoke test launch/list/form-reply (completed 2026-12-05)

## Phase Details

### Phase 1: Plugin Foundation
**Mode:** mvp
**Goal**: Hermes can install and register the plugin with a working, credential-safe HTTP client against opencode serve.
**Depends on**: Nothing (first phase)
**Requirements**: FOUND-01, FOUND-02, FOUND-03
**Success Criteria** (what must be TRUE):
  1. Plugin installs via `plugin.yaml` manifest under `~/.hermes/plugins/hermes-opencode-bridge/` and registers tools/hooks via `register(ctx)`
  2. Runtime config loads username/password from `~/.config/opencode/service.json` — no credentials hardcoded
  3. httpx Basic-auth client can reach `opencode serve` under `/api` prefix
**Plans**: TBD

### Phase 2: Session Listing
**Mode:** mvp
**Goal**: Hermes can see the live fleet of OpenCode sessions.
**Depends on**: Phase 1
**Requirements**: SESS-01
**Success Criteria** (what must be TRUE):
  1. `list_sessions` returns sessions from `GET /api/session` with agent/model/outcome reported per session
  2. Empty fleet returns a clear empty-state result
**Plans**: TBD

### Phase 3: Ask-User Detection
**Mode:** mvp
**Goal**: Hermes can detect pending ask-user questions for a session.
**Depends on**: Phase 1
**Requirements**: SESS-02
**Success Criteria** (what must be TRUE):
  1. `list_pending_forms` returns pending ask-user questions via `session.form.list` for a given session
  2. A session with no pending questions reports zero forms
**Plans**: 1/1 plans complete

Plans:
- [x] 03-01-PLAN.md — list_pending_forms tool + tests + live smoke

### Phase 4: Ask-User Answering
**Mode:** mvp
**Goal**: Hermes can answer ask-user questions with sourced reasoning and escalate when confidence is low.
**Depends on**: Phase 3
**Requirements**: SESS-03
**Success Criteria** (what must be TRUE):
  1. Pending question is answered via `session.form.reply` with `{answer: {field_key: value}}` body
  2. Reasoning is grounded in OpenViking + active projects (sourced recommendation)
  3. Low-confidence questions escalate to the user with the sourced recommendation instead of auto-answering
**Plans**: TBD

### Phase 5: Event Subscription
**Mode:** mvp
**Goal**: Hermes can observe a session's lifecycle via SSE events.
**Depends on**: Phase 2
**Requirements**: SESS-04
**Success Criteria** (what must be TRUE):
  1. `subscribe_events` consumes `event.subscribe` SSE stream
  2. Hermes sees session.created/status/idle/execution events for a launched session
**Plans**: TBD

### Phase 6: Launch via herdr
**Mode:** mvp
**Goal**: Hermes can launch a new OpenCode session/agent via herdr CLI (TUI), not pure REST API.
**Depends on**: Phase 1
**Requirements**: LAUNCH-01
**Success Criteria** (what must be TRUE):
  1. Launch tool spawns an OpenCode session via `herdr` CLI specifying agent/model/reasoning effort
  2. Launched session is reachable — session appears via `session.list`
**Plans**: 1/1 plans complete

Plans:
- [x] 06-01-PLAN.md — launch_session tool + schema + herdr subprocess + tests + README/smoke

### Phase 7: GSD Workflow Piloting
**Mode:** mvp
**Goal**: Hermes can launch a GSD workflow, verify it launched, and delegate a new session if stuck.
**Depends on**: Phase 6, Phase 5
**Requirements**: LAUNCH-02, LAUNCH-03, LAUNCH-04
**Success Criteria** (what must be TRUE):
  1. A GSD workflow is launched via herdr-launched session without sending slash commands as prompt text
  2. Hermes verifies the expected step actually launched (session.outcome / events / state)
  3. If the expected step is missing/stuck, Hermes delegates a new OpenCode session via herdr
**Plans**: TBD

### Phase 8: Real Tests & Smoke
**Mode:** mvp
**Goal**: The plugin is verified against the real local installation.
**Depends on**: Phase 7
**Requirements**: TEST-01, TEST-02
**Success Criteria** (what must be TRUE):
  1. Test suite runs against the actual local OpenCode installation (throwaway dir or container), not mocks for core flows
  2. Smoke test launches a session, lists sessions, and detects+replies to a form end-to-end
**Plans**: 1/1 plans complete
- [x] 08-01-PLAN.md — opt-in smoke e2e test + offline-green suite + README/markers

## Progress

| Phase | Plans Complete | Status | Completed |
|-------|----------------|--------|-----------|
| 1. Plugin Foundation | 1/1 | Complete    | 2026-12-05 |
| 2. Session Listing | 1/1 | Complete    | 2026-12-05 |
| 3. Ask-User Detection | 1/1 | Complete    | 2026-12-05 |
| 4. Ask-User Answering | 1/1 | Complete    | 2026-12-05 |
| 5. Event Subscription | 1/1 | Complete    | 2026-12-05 |
| 6. Launch via herdr | 1/1 | Complete    | 2026-12-05 |
| 7. GSD Workflow Piloting | 1/1 | Complete    | 2026-12-05 |
| 8. Real Tests & Smoke | 1/1 | Complete    | 2026-12-05 |

---

# Roadmap: Milestone v1.1 — Session Wake & Resume

**Goal:** Hermes wakes automatically when subscribed OpenCode events fire on watched sessions, and can resume an existing OpenCode session inside a herdr tab by session ID.

**Mode:** mvp (vertical slices) · **Depends on:** v1.0 complete (archived under `.planning/milestones/archived-20261206-phases/`)

## Phases

- [x] **Phase 9: Event Watch & Wake** - Generic per-session event watch with contractual wake delivery, beyond done/blocked-only (completed 2026-12-08)
- [ ] **Phase 10: Watch Lifecycle Ops** - Cursor-safe watches, registry takeover, cancel_watch, verified log replay, answerable permission gates (completed —)
- [ ] **Phase 11: Session Resume** - resume_sessions by ID, herdr-tab relaunch, prompt-live-first guard (completed —)
- [ ] **Phase 12: Real Tests & Smoke v1.1** - Live verification against the real local installation (completed —)
- [x] **Phase 13: Wake Classification Correctness** - Parent-supervising detection and stale-idle-after-re-prompt fix (completed 2026-12-12)
- [x] **Phase 14: Read-Only Session Messages Tool** - `read_session_messages` tool (GET-only, DOE-01..08; Gitea #10) (completed 2026-12-12)
- [x] **Phase 15: Prompt Settle Window** - `prompt_session` (herdr) returns only after the dispatch is observable (bounded settle window; Gitea #15) (completed 2026-12-15)
- [x] **Phase 16: Tool-Call Argument Integrity** - long/non-ASCII arguments to `prompt_session`/`answer_form` reach the handler intact; bridge-side file/stdin helper removes the scratch-script workaround (Gitea #16) (completed 2026-12-15)

## Phase Details

### Phase 9: Event Watch & Wake
**Mode:** mvp
**Goal:** Hermes wakes exactly once per meaningful terminal event on a watched session, via the agreed wake-delivery contract — generalizing the done/blocked-only watcher.
**Depends on**: v1.0 Phase 5 (Event Subscription), v1.0 Phase 6 (Launch via herdr)
**Requirements**: WAKE-01, WAKE-02, WAKE-03, WAKE-04, WAKE-05, WAKE-06
**Success Criteria** (what must be TRUE):
  1. Watchers match only real OpenCode event types (live enum); phantom types removed; `session.idle`/`session.status` never treated as completion; live-enum regression test guards drift (WAKE-01)
  2. Every watcher exit (0=matched / 2=timeout / 3=error) produces exactly one wake carrying single-line JSON stdout via gateway notify-on-complete; no resident daemon or CLI injection dependency (WAKE-02)
  3. Arming on an already-done or already-blocked session wakes immediately (arm-time API state check → exit 0 on match); pending-form check distinguishes confirmed vs unconfirmed (WAKE-03, Gitea issue #5)
  4. `watch_session` and `answer_form` return explicit `next_action` (re-arm-fresh vs drop); wake payload carries machine-readable `rearm` field; blind re-arm on a done session cannot cause a wake loop (WAKE-04)
  5. Opt-in bounded-loop watcher (`loop_through_blocked`, default OFF): after blocked, waits for form resolution then keeps listening until done or global timeout — one wake for the whole blocked→done arc (WAKE-05)
  6. Wake payload carries `fired_event` + state snapshot; minimal fields contractual; deeper enrichment additive and single-line-JSON survivable in gateway concise mode (WAKE-06)
**Plans**: 5/5 plans complete

Plans:
**Wave 1**
- [x] 09-01-PLAN.md — Real OpenCode event types + single-line wake on one done event (WAKE-01, WAKE-02)

**Wave 2** *(blocked on Wave 1 completion)*
- [x] 09-02-PLAN.md — Arm-time immediate wake + confirmed/unconfirmed form check + quiet-stream deadline (WAKE-03, WAKE-02)

**Wave 3** *(blocked on Wave 2 completion)*
- [x] 09-03-PLAN.md — Opt-in bounded-loop arc: blocked → resolution → done, one wake, mid-arc timeout drop (WAKE-05)

**Wave 4** *(blocked on Wave 3 completion)*
- [x] 09-04-PLAN.md — Re-arm guidance contract + payload contract + subscribe_events repeated-param fix (WAKE-04, WAKE-06)

**Wave 5** *(blocked on Wave 4 completion)*
- [x] 09-05-PLAN.md — Verification & docs gate: README final pass, repo→install sync, 10-tool gate, offline+live acceptance (WAKE-02)

### Phase 10: Watch Lifecycle Ops
**Mode:** mvp
**Goal:** Watches are cursor-safe, deduped, cancellable, and catch-up capable — a re-arm never re-fires a stale event, orphan watchers and re-arm storms are structurally prevented, missed events are recovered, every gate a wake reports (form **or** permission) is answerable, watches cover the full session **tree** (forms live on sub-agent sessions), and **liveness** (staleness via `time.updated` age) is a first-class wake signal.
**Depends on**: v1.1 Phase 9
**Requirements**: WAKE-07, WAKE-08, WAKE-09, WAKE-10 (new), WAKE-11 (new), GATE-01 (new)
**Success Criteria** (what must be TRUE):
  1. **Cursor:** each watch persists a cursor (`(session_id, event-type-set)` → last seen sequence) under `~/.local/state/hermes-opencode-bridge/watches/`; re-arming resumes *after* the cursor, so an event already delivered never re-fires — the stale `permission.asked` re-fire observed on 2026-12-07 cannot recur (WAKE-07)
  2. **Registry replaces, never adds:** re-arming a session takes over its existing watch (`--watch-id` keyed stdlib pidfile); two arms leave exactly one live waiter (WAKE-07)
  3. `cancel_watch` + `list_watches` tools (measured registry 10 → **12**; the earlier "11 → 12" wording was off-by-one); a killed run produces no spurious wake; `cancel_watch` ships together with the registry, never half-built; `list_watches` reads the registry (no desktop pane — PO Q2) (WAKE-08)
  4. Missed events recoverable: after arming, the durable log is read from the persisted cursor for catch-up; **the real route and `after`/`follow` shape are verified against the running service before this criterion is planned** (four probe variants returned `400 InvalidRequestError ["sessionID"]` — no success criterion on an uncalled route); graceful degradation to an API status+form poll when the experimental endpoint is unavailable, stated in the payload (WAKE-09)
  5. **Permission gates answerable:** `list_pending_permissions` (`GET /api/session/{id}/permission` → `{"data":[…]}`) and `answer_permission` (`once`|`always`|`reject`, `always` requiring explicit PO approval); waiter payload carries `gate: "form" | "permission"` so `next_action` names the right tool (GATE-01)
  6. **Tree coverage:** the watch resolves the full parentID descendant tree at arm time (children-resolution route live-verified before planning — no criterion on an uncalled route); it listens to tree members' events (real enum only, WAKE-01) and sweeps their forms and permissions at arm time — a question on a sub-agent session wakes the pilot (field evidence 2026-12-08: form `frm_2548b08ee0016MlQZkMpkbi0aj` on child `ses_dab7cdc71ffeofVhJlbTKvRTUi` while the orchestrator `/form`+`/permission` returned `[]`) (WAKE-10)
  7. **Liveness / stale:** `--until stale --stale-after-ms` (default 30 min) computed from `time.updated` age wakes the pilot on a frozen run with additive status `stale` + exit 2 (single-line JSON) instead of expiring silently (field evidence: 9 h frozen run, zero events, two silent 2 h expirations) (WAKE-11)
**Out of scope:** gateway-side consumer / relay / wake queue (withdrawn: the gateway cannot host a long-lived event consumer nor wake a Hermes session; a wake is a prompt to the existing orchestrator); MQTT; multi-session watch (D-5).
**Plans**: TBD (rewrite notes: `phases/10-watch-lifecycle-ops/10-REWRITE-NOTES.md`)
- [x] 10-09-PLAN.md
- [x] 10-10-PLAN.md
- [x] 10-11-PLAN.md

**Wave 1**
- [x] 10-01-PLAN.md

**Wave 2** *(blocked on Wave 1 completion)*
- [x] 10-02-PLAN.md

**Wave 3** *(blocked on Wave 2 completion)*
- [x] 10-03-PLAN.md

**Wave 4** *(blocked on Wave 3 completion)*
- [x] 10-04-PLAN.md

**Wave 5** *(blocked on Wave 4 completion)*
- [x] 10-05-PLAN.md

**Wave 6** *(blocked on Wave 5 completion)*
- [x] 10-06-PLAN.md

**Wave 7** *(blocked on Wave 6 completion)*
- [x] 10-07-PLAN.md

**Wave 8** *(blocked on Wave 7 completion)*
- [x] 10-08-PLAN.md

### Phase 11: Session Resume
**Mode:** mvp
**Goal:** User can resume an existing OpenCode session by ID inside a herdr tab; API-native mode unchanged.
**Depends on**: v1.0 Phase 6 (Launch via herdr)
**Requirements**: RESUME-01, RESUME-02
**Success Criteria** (what must be TRUE):
  1. `resume_sessions` tool: strict `^ses_[A-Za-z0-9_-]+$` validation; ID recovery via herdr `agent list` (live panes) / `GET /api/session` (historical); HERDR mode relaunches in a herdr tab with resume params (argv passthrough `-- --session <id>`, soft-gate + poll verification); composes with `launch_session`/`oneshot_session` semantics (RESUME-01)
  2. Resume guarded before relaunch: prompt-live-first policy; actionable refusals naming state + next action (form-pending → answer_form first; live-idle → prompt existing agent; live-busy → warn/queue/refuse; dead → relaunch); never spawn a duplicate TUI client onto a live session; hard gate `agent_session.value == target` before `status: ok` (RESUME-02)
**Plans**: TBD

### Phase 12: Real Tests & Smoke v1.1
**Mode:** mvp
**Goal:** v1.1 features verified against the real local installation.
**Depends on**: v1.1 Phases 9–11
**Requirements**: TEST-03
**Success Criteria** (what must be TRUE):
  1. New watcher regression suite green (Gitea issue #5 acceptance criteria)
  2. Resume live smoke in a throwaway herdr workspace (closed afterward, verified gone)
  3. Repo-vs-installed sync + reload + tool-count verification gate before any live-test result is accepted
**Plans**: TBD

### Phase 13: Wake Classification Correctness
**Mode:** mvp
**Goal:** A `done` wake means the supervised work is actually finished — an idle parent with active children is reported as supervision with bounded delegation context, and a stale pre-re-prompt `idle` can no longer be mistaken for completion.
**Depends on**: v1.1 Phases 9–10 (WAKE-06 payload contract, WAKE-10 tree resolution)
**Requirements**: WAKE-12, WAKE-13 (new)
**Success Criteria** (what must be TRUE):
  1. A live parent with at least one active child (busy set, no idle/outcome, `time.updated` after parent idle) produces one wake carrying active child ids/agents in `tree` and a `next_action` that neither re-arms nor re-prompts the parent (WAKE-12, Gitea #9 AC1)
  2. That wake includes `parent_last_message` + `parent_last_message_id`, single-line-safe, <=600 chars, from the newest assistant `type:text` parts on `GET /session/{id}/message?order=desc`; failure omits the fields without changing exit code (WAKE-12, AC2/AC5)
  3. A terminal parent with no active children keeps the pre-change `done` payload byte-for-byte (WAKE-12, AC3)
  4. No new route: tree resolution uses the WAKE-10 `parentID` scan, never `/session/{id}/children` (WAKE-12, AC4)
  5. Re-prompt of a working session does not wake `done` from stale `idle`; both classifiers require `idle > busy` (WAKE-13)
  6. Offline suite stays at or above 286 passed / 16 skipped plus new named tests; one JSON line under `concise`; no duplicate wake when a `--tree` watch is armed (WAKE-12, AC6/AC7; phase-10 criterion 10-D)
  7. Docs updated: `plugin/README.md`, `plugin/COVERAGE.md`, `gsd-opencode-pilot` wake contract, `REQUIREMENTS.md` (WAKE-12, AC8)
**Out of scope:** gateway relay/queue, MQTT, new tools, new exit codes, OpenCode core changes, merge/push.
**Plans**: TBD

### Phase 14: Read-Only Session Messages Tool
**Mode:** mvp
**Goal:** The pilot can retrieve OpenCode session messages on demand through a discoverable read-only bridge tool, replacing ad-hoc throwaway digest scripts for hand-off.
**Depends on**: v1.1 Phase 6 (Launch), Phase 8 (Real Tests); reuses the `GET /session/{id}/message` route already exercised by `oneshot_session`.
**Requirements**: DOE-01 .. DOE-08 (new; Gitea #10)
**Success Criteria** (what must be TRUE):
  1. `read_session_messages` is exposed in the bridge tool catalog via `tool_search` with `session_id` required, `limit` default 5, `role` assistant/user/all, `last_text_only` default false, `include_tool_parts` default false, `full_text` default true; only GET is used (DOE-01, DOE-06, AC1/AC6)
  2. `last_text_only: true` for a finished session returns the final assistant text untruncated (>1000 chars when applicable) with `session_id`/`text`/`created`/`message_id` (DOE-02, AC2)
  3. `last_text_only: false` returns messages newest-first, excludes synthetic `idle` entries by default, and concatenates text parts (DOE-03, AC3)
  4. `include_tool_parts: true` returns tool names and statuses; default omits them (DOE-04, AC4)
  5. Unknown or invalid `session_id` returns a structured error with no crash and no side effect (DOE-05, AC5)
  6. Offline suite stays green with named tests for ordering, concatenation, `last_text_only`, tool parts and errors; `oneshot_session` contract unchanged (DOE-07, AC7/AC8)
  7. `plugin/README.md`, `plugin/COVERAGE.md` and the tool catalog are updated; no new implementation outside the bridge repo (DOE-08, AC8)
**Out of scope:** abort/close/prompt/form/permission-reply operations, OpenCode REST changes, application code, e2e/CI changes, merge (PO-owned).
**Plans**: 4/4 plans complete
- [x] 14-01-PLAN.md
- [x] 14-02-PLAN.md
- [x] 14-03-PLAN.md
- [x] 14-04-PLAN.md

### Phase 15: Prompt Settle Window
**Mode:** mvp
**Goal:** `prompt_session` (herdr mode) returns only after the dispatch is observable — a bounded settle window moves the duplicate-prompt race out of every caller skill and into the bridge (Gitea #15).
**Depends on**: v1.0 Phase 6 (Launch via herdr); reuses `herdr agent get` `state_change_seq` + the bridge `list_sessions` enumeration.
**Requirements**: WAKE-14 .. WAKE-19 (new; prefix `WAKE-` recorded in REQUIREMENTS.md)
**Success Criteria** (what must be TRUE):
  1. After `sent: true`, the tool polls `state_change_seq` until it exceeds `state_change_seq_before` or the bounded timeout expires (WAKE-14)
  2. Response carries `state_change_seq_before`/`_after`, observed `agent_status`, and boolean `settled` (WAKE-15)
  3. A fresh `outcome: null` child at return time is included best-effort (id/agent/title); absence reported as inconclusive, never as "no delegation" (WAKE-16)
  4. Timeout returns the same payload with `settled: false` + reason; never raises; never blocks past the configured bound (default ≤3s; caller-controlled opt-in parameter) (WAKE-17)
  5. Polling is strictly read-only: no duplicate prompt, no session write, no gate answer (WAKE-18)
  6. Docs state the residual race (a child may still appear after the window; callers must re-enumerate before re-prompting); REST `api` mode unchanged; `launch_session`/`watch_session`/`answer_form` contracts untouched (WAKE-19)
**Out of scope:** blanket unconditional sleep (no 8-10s), fire-and-forget removal, auto-answer of permission gates, REST mode changes, PM-side code.
**Plans**: 4/4 plans executed
- [x] 15-01-PLAN.md — Restore prompt_session verbatim from installed tree as 14th tool (WAKE-14, WAKE-15, WAKE-17, WAKE-18, WAKE-19)
- [x] 15-02-PLAN.md — Bounded settle window, timeout degradation and edge pins (WAKE-14, WAKE-15, WAKE-17)
- [x] 15-03-PLAN.md — Fresh-child enumeration, inconclusive degradation and read-only request log (WAKE-16, WAKE-18, WAKE-15)
- [x] 15-04-PLAN.md — Docs, coverage ledger, herdr-only contract test and final gates (WAKE-19, WAKE-18, WAKE-17)

### Phase 16: Tool-Call Argument Integrity
**Mode:** mvp
**Goal:** Long (>500 chars) and non-ASCII (accented) arguments to `prompt_session`/`answer_form` reach the plugin handlers intact through the Hermes tool_call path, and a bridge-side file/stdin helper removes the scratch-script workaround (Gitea #16, DoR comment 4587).
**Depends on**: Phase 15 (prompt_session settle window present as installed); diagnosis artefact `.planning/debug/toolcall-json-parse-issue16.md`.
**Requirements**: TGATE-01 .. TGATE-05 (new; prefix `TGATE-` recorded in REQUIREMENTS.md)
**Success Criteria** (what must be TRUE):
  1. tool_call to `prompt_session` with accented text over 500 chars reaches the agent intact without any scratch file (TGATE-01)
  2. tool_call to `answer_form` with an accented reason consumes the form and `list_pending_forms` returns count 0 (TGATE-02)
  3. Real string parameter schemas and/or a bridge-side file/stdin helper remove the need for the ad-hoc scratch script (TGATE-03)
  4. Skill `gsd-opencode-pilot` fallback section updated; scratch-script workaround removed from active procedure (TGATE-04)
  5. Faulty layer identified with code-location evidence; remedied or escalated cross-repo with that evidence; bridge-side remedy shipped regardless (TGATE-05)
**Out of scope:** Hermes core changes in-repo (cross-repo issue instead), orchestrator GSD logic, Voicerouter code, merge/push/PR (PO-owned).
**Plans**: 3 plans

Plans:
**Wave 1**
- [x] 16-01-PLAN.md — Wrap all 14 tool schemas under parameters + schema-shape and payload-integrity guards (TGATE-01, TGATE-02, TGATE-05)

**Wave 2** *(blocked on Wave 1 completion)*
- [x] 16-02-PLAN.md — prompt_file/answers_file escape hatches with path validation, schema pins and tests (TGATE-01, TGATE-02, TGATE-03)

**Wave 3** *(blocked on Wave 2 completion)*
- [x] 16-03-PLAN.md — Skill fallback rewrite, cross-repo escalation issue, docs and final gates (TGATE-03, TGATE-04, TGATE-05)

## Progress (v1.1)

| Phase | Plans Complete | Status | Completed |
|-------|----------------|--------|-----------|
| 9. Event Watch & Wake | 5/5 | Complete    | 2026-12-08 |
| 10. Watch Lifecycle Ops | 11/11 | In Progress (executed; verification human_needed — live E-27/E-29 pending reload) | — |
| 11. Session Resume | 0/1 | Not started | — |
| 12. Real Tests & Smoke v1.1 | 0/1 | Not started | — |
| 13. Wake Classification Correctness | 4/4 | Complete    | 2026-12-12 |
| 14. Read-Only Session Messages Tool | 4/4 | Complete    | 2026-12-12 |
| 15. Prompt Settle Window | 4/4 | Complete | 2026-12-15 |
| 16. Tool-Call Argument Integrity | 3/3 | Complete | 2026-12-15 |
