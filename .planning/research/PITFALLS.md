# Pitfalls Research — v1.1 Session Wake & Resume

**Domain:** hermes-opencode-bridge — Python Hermes Agent plugin; adding generic OpenCode event watch/wake-up + HERDR resume-by-session-ID to the existing v1.0 bridge
**Researched:** 2026-12-06
**Confidence:** **HIGH** on integration claims verified directly against plugin source today (`plugin/watcher.py`, `plugin/tools.py`, `plugin/schemas.py` on branch `dev`) and against live production evidence (Gitea issue #5 repro, 2026-12-06 doublon incident). **MEDIUM** on claims carried from STACK.md/FEATURES.md (seam tiers: context7 MEDIUM via `gsd-tools query classify-confidence`). Two items are explicitly **UNVERIFIED** and flagged as phase-1 probe tasks (SSE heartbeat cadence; `/openapi.json` auth from server root).

**Scope note:** this document synthesizes the completed STACK/FEATURES/ARCHITECTURE research into warning signs + prevention + phase mapping, and adds pitfalls the three docs missed (found by reading the current source): the tool-spawned duplicate watcher runtime (Pitfall 4), the quiet-stream deadline/error-budget coupling (Pitfall 3), the `until` vocabulary that cannot wake (Pitfall 1c), and the fail-open form check that can re-create issue #5 (Pitfall 2e). No new external research was performed — all external claims are cached/verified (digest keys `2fc2873c…`, `219a939f…`, `d31616f1…`, `7d3fb341…`).

**Phase numbering** follows ARCHITECTURE.md's recommended build order:
**Phase 1** watcher contract fix → **Phase 2** tool surface + re-arm hints → **Phase 3** `resume_sessions` → **Phase 4** P2 triggers (registry/cancel/multi-session/durable catch-up).

---

## Critical Pitfalls

### Pitfall 1: Phantom and aspirational event vocabulary (silently dead watchers)

**What goes wrong:**
The watcher subscribes to event types that do not exist in the live OpenCode v2.4.5 enum, or accepts wake conditions it can never match. Three distinct forms, all present in the current source:

- **(a) Phantom `TERMINAL_EVENTS` entries:** of the 8 entries in `watcher.py` `TERMINAL_EVENTS`, **5 are phantom** (`session.execution.{done,completed,finished,canceled,cancelled}`) — they can never match; only `{succeeded,failed,interrupted}` are real. The extra SSE filter list carries 3 more phantoms (`session.updated`, `question.created`, `question.asked`). `message.*` strings are RPC methods, not bus events. `session.idle` is deprecated; `session.status` is ephemeral and **not** a completion signal.
- **(b) Unknown types in the `types` query param:** passing a type the server doesn't know may reject or silently narrow the stream request — an unvalidated `--events` list can produce a stream that subscribes to less than the caller asked for (or fails the request outright). Server behavior unverified.
- **(c) Aspirational `until` vocabulary:** `tools.py` `_WATCH_STATUSES = ("idle", "working", "blocked", "done", "unknown")`, but `_check_api()` only ever returns `blocked`/`done`, and the SSE loop only matches `TERMINAL_EVENTS` → status `done`. `session.status` is in the filter but never matched in `run()`. **A watch armed with `until=["idle"]` or `["working"]` can never wake** — it runs to timeout silently. v1.1's generic `event_types` param will make this class of confusion worse unless the vocabulary is bounded and documented.

**Why it happens:**
The event contract was written from memory/intuition ("`session.execution.done` sounds right") instead of the server's actual enum; phantom entries are harmless-looking map keys that never fire, so no error ever surfaces. The `until` vocabulary grew from API-status names (`time.idle`/`time.busy`) that the watcher maps only partially.

**How to avoid:**
1. **Real enum only**, sourced from the live server: dump `GET /openapi.json` → `paths./api/event.get.parameters[types].schema.anyOf[].enum` (101 types as of v2.4.5) at **Phase 1 start** and diff against any cached list. Do not trust PROJECT.md's "v2.4.3".
2. Replace `TERMINAL_EVENTS` with `DONE_EVENTS = {session.execution.succeeded, failed, interrupted}` and `BLOCKED_EVENTS = {form.created, permission.asked}` (in-stream blocked detection). Never subscribe `session.idle`; use `session.status` for busy-gating only (Pitfall 7/8 guards).
3. Validate caller-supplied `--events` types against the live enum at watcher startup (once, server-root URL derived from `config.resolve_service`; **UNVERIFIED: confirm endpoint auth** — MEDIUM); exit 3 with a clear message on unknown types instead of a silently-dead stream.
4. Bound the `until` vocabulary: either restrict to states with a real match path (`done`, `blocked`) or implement explicit match paths for every advertised status; document the mapping table in README.
5. **Live contract regression test:** one test that fetches the live enum and asserts every type in `DONE_EVENTS ∪ BLOCKED_EVENTS ∪ default filter` is a member — this catches both phantom drift and OpenCode upgrades.

**Warning signs:**
- A watcher armed on a session that demonstrably completes never wakes, while `ps` shows it alive ("subscribed" and silence — the issue #5 ad-hoc-script symptom).
- Grep the type filter for `session.execution.done|session.updated|question.` — any hit is a bug.
- Caller passes `until` values not in the implemented match set; tool returns `status: armed` but no wake ever arrives for that status.

**Phase to address:** **Phase 1** (contract fix + live enum test). Phase 2 inherits the bounded vocabulary into `WATCH_SESSION_SCHEMA` description and README triage.

---

### Pitfall 2: Future-only arming — the issue #5 wake-loss class (SSE is not a state snapshot)

**What goes wrong:**
A watcher armed **after** a session is already done/blocked waits forever for a transition that already happened. SSE subscription delivers no replay of pre-subscription events; `/api/event` is volatile by contract (overflow fails the stream; disconnect misses events), and `form.created`/`permission.asked` are ephemeral (no durable replay). **Live repro (Gitea issue #5, High/Confirmed, 2026-12-06):** session `ses_db809647fffe3q9Op7ZK6eEAov` went idle at 20:21:07Z; an ad-hoc SSE-only script armed at 20:24:17Z stayed subscribed indefinitely reporting only `subscribed` — the terminal transition predated subscription, so no wake could ever come. This is the confirmed root cause of the milestone's High-priority issue, and the required outcome is **one supported re-arm path safe to call at any time**.

Five distinct ways this class re-enters the system:

- **(a) Ad-hoc future-only SSE scripts** (`curl -N /api/event | grep …`) used for "quick supervision" — the exact issue #5 failure.
- **(b) Hand-rolling a new watcher** for v1.1 features (e.g. a generic event subscriber written fresh) without the initial API check.
- **(c) `--no-arm-wake` misuse:** the expert flag that suppresses the arm-time wake shifts the miss risk back to the caller — if a supervisor uses it "to avoid noise" on a session that may already be terminal, it re-creates issue #5 by design.
- **(d) Testing against mocks only:** an offline test suite never exercises the real "already terminal at arm time" race.
- **(e) Fail-open form check (source-verified addition):** `watcher.py` `_has_pending_form()` catches **all** exceptions and returns `False`. If the form endpoint errors at arm time, an already-blocked session looks unblocked → the watcher goes SSE-only → and since `form.created` is ephemeral (no replay), a mid-stream block that already happened is invisible — the native watcher silently re-creates the issue #5 stall under API hiccups.

**Why it happens:**
Developers (and LLM supervisors) intuit "subscribe to events" as "watch the session", forgetting the subscription starts *after* the current state. The native watcher already handles this correctly (`run()` → `_check_api()` → exit 0 `already in target state`), but the mechanism is incidental, not contractual — nothing forces future code paths through it.

**How to avoid:**
1. **Native watcher only.** `watch_session` is the single supported arm surface (ARCHITECTURE Pattern 7 — extend, don't add a second tool). README must state: any supervision/re-arm procedure uses the native waiter, never a future-only SSE loop (issue #5 acceptance criterion).
2. **Make the arm-time check contractual (TS-3):** regression tests — fake session already done (`time.idle` after `time.busy`) → immediate exit 0 `matched=done` without any new SSE event; already-blocked with pending form → exit 0 with form detail. These are the issue #5 acceptance criteria; they must land in Phase 1's new `tests/test_watcher.py`.
3. **Tighten the fail-open:** at arm time, distinguish "confirmed not blocked" from "could not confirm" — on form-check error, retry once or twice, then exit 3 with a clear detail (or arm anyway but with `state.confirmed:false` in the wake payload) instead of silently treating an unverifiable block as absent.
4. **Docs:** `watch_session` response/README explicitly state that pairing with notify-on-complete wakes immediately when the session is already in a requested state (issue #5 acceptance criterion).
5. **`--no-arm-wake` documented as expert flag** with the miss-risk warning inline; default ON for every arm.
6. **Non-goal honored:** the waiter never auto-answers forms (issue #5 non-goal; AF-7).

**Warning signs:**
- Watcher output shows `subscribed` and nothing else while the session is already idle/done — check `GET /session/{id}` state against arm time.
- A supervision script exists that is not `watch_session` (grep for hand-rolled `/api/event` consumers in scripts/docs).
- Arm-time logs show form-check errors followed by silent SSE waiting (Pitfall 2e).

**Phase to address:** **Phase 1** (contractual initial-state check + regressions + fail-open tightening). Phase 2 propagates the doc/response wording; Phase 3 composes correctly via `next_action` (arm after resume verification — Pitfall 7).

---

### Pitfall 3: Quiet-stream fragility — deadline and error budget only advance on yielded events (source-verified; heartbeat cadence UNVERIFIED)

**What goes wrong:**
In `watcher.py` `run()`, two things only happen when an event is **yielded** from `_iter_sse`: the deadline check (`if time.monotonic() >= deadline: break`, inside the `for` body) and the error-budget reset (`errors = 0`, first statement of the `for` body). On a **quiet** session (idle or busy-but-no-subscribed-events — the server-side `types` filter delivers *only* the 6 default types), the stream yields nothing for long stretches. Consequences:

- The `SSE_READ_TIMEOUT_S = 10.0` read timeout fires a `ReadTimeout` during any quiet window longer than 10s. FEATURES.md records a **15s heartbeat** — if the real cadence exceeds 10s, *every* quiet window produces a spurious exception.
- Exceptions increment `errors`; `errors` is only reset when a real event is yielded. After `MAX_CONSECUTIVE_ERRORS = 15` consecutive quiet cycles (~2.5–3 min), the watcher exits **3 "OpenCode event stream unreachable"** — long before the requested `timeout_ms` (default 30 min). A long watch on a quiet session **dies early with an error wake**, or — if heartbeats arrive as data events — behavior silently depends on their `sessionID` payload (they fail the `data.sessionID == session_id` filter but still reset `errors` and run the deadline check — unverified which shape the server uses).

**Why it happens:**
The read timeout (10s) was chosen to bound hangs (an IN-fix) without measuring the server's actual keepalive cadence (15s per FEATURES). The event loop's liveness assumptions were never tested against a *silent* session — every existing test/live run had an actively-emitting session.

**How to avoid:**
1. **Phase 1 live probe first:** observe a real quiet session's stream for ≥5 min (tcpdump/`curl -N` or a debug flag) and record the actual keepalive/heartbeat cadence and shape (comment line vs data event). Do not guess.
2. **Decouple liveness from the event budget:** treat any stream liveness signal (comment line, heartbeat, `server.connected`) as "connection alive — do not increment `errors`"; increment only on true connect/read failures with no liveness observed.
3. **Check the deadline on the exception path too** (not only per yielded event), so a quiet stream still honors `timeout_ms` and exits 2 on time.
4. **Set `SSE_READ_TIMEOUT_S` > measured heartbeat interval × ~1.5** (or keep 10s only if heartbeats are provably ≤ ~6s).
5. **Offline test with a silent fake stream:** a mock SSE that yields nothing for N minutes must not exit 3 before the deadline; a test that yields heartbeats-only must survive; a test that yields a terminal event after a quiet period must still match.

**Warning signs:**
- Watchers on idle/quiet sessions exiting 3 with "OpenCode event stream unreachable" after a few minutes, regardless of `timeout_ms`.
- Reconnect churn visible in process/API logs (stream open → timeout → reconnect cycles) during normal supervision.
- v1.1 loop mode (`--loop-through-blocked`, long global timeouts) or multi-hour watches showing early error wakes.

**Phase to address:** **Phase 1** (probe + hardening + silent-stream tests). This is a prerequisite for trustworthy long watches and loop mode; Phase 4's durable catch-up (D-6) is the later resilience upgrade if stream drops remain a field issue.

---

### Pitfall 4: Duplicate arm runtime — the tool-spawned watcher copy can never wake ("armed" ≠ "wakeable"; production-observed)

**What goes wrong:**
`watch_session` (tools.py, verified in source today) does **two things that look like one**: it `subprocess.Popen`s its own detached copy of the watcher (`stdin/stdout/stderr=DEVNULL`, `start_new_session=True`; introduced in `22c6c32`, kept through `f265ac5`) **and** returns `command: argv` for the orchestrator to run as a gateway background process with `notify_on_complete=true`. Only the **gateway-run** copy can ever wake Hermes — wake = process exit observed by the gateway's own process watcher; a Popen'd child of the plugin process with DEVNULL stdio is invisible to the gateway, its stdout is discarded, and its exit notifies no one. The tool returns `status: "armed"` with `note: "…pair with notify-on-complete…"` — an LLM supervisor reading that can believe the watch is live and wake-capable when the only wake-capable process is one the tool did not start.

**This already happened in production (2026-12-06):** the v1.1 pre-work incident record shows `watch_session → status: armed, handle wait-755894`, then **"doublon détaché tué; seul waiter restant proc_222ba01c8fc3 (PID 756084)"** — two watcher processes for one watch, one manually killed because only the gateway-owned one wakes. v1.1 amplifies this: generic `event_types` watches + mandatory re-arm hints mean **more arms per session**, so the silent duplicate multiplies (process-counting confusion — the opencharly-measured "3 watchers for 1 real watcher" hazard in FEATURES D-3) and the pileup arrives *before* the D-3 registry exists.

**Why it happens:**
The Popen was plausibly intended as "the waiter is running now" — but a detached DEVNULL waiter has no wake path, so it is pure waste plus a footgun. The two runtimes were never reconciled, and the tool response doesn't distinguish "process spawned" from "wake registered".

**How to avoid:**
1. **Single wake-capable runtime (recommended Phase 2 decision):** the tool returns `command` + an explicit `wake_requires` field ("run this command via the gateway terminal tool with `background=true, notify_on_complete=true`") and **does not silently Popen**. If a Popen copy is kept for non-gateway contexts, it must be labeled `wake_capable: false` in the response and documented as fire-and-forget bookkeeping only.
2. **One process per watch, verifiable:** after arm + gateway run, exactly one `python …/tools.py watch` process exists for the session. Add a test/inspection step: `pgrep -f "tools.py watch"` count == 1 per armed watch.
3. **Do not "fix" this by making the Popen copy wake-able** — the plugin cannot register gateway-side push (locked; AF-6). Wake stays gateway-owned.
4. README/runbook: the arm→wake procedure is `watch_session(...)` → run returned `command` via gateway background terminal → wake on exit. Never assume the tool's own Popen is the watcher.
5. Coordinate with Pitfall 5 (re-arm hints) and Phase 4 registry (D-3): re-arm REPLACES, never adds — the duplicate-runtime wart makes "exactly one live watcher per session" a measurable invariant.

**Warning signs:**
- Two `python …/tools.py watch` processes (or `wait-*` + `proc_*` handles) for one session.
- `status: armed` returned but no wake arrives and no gateway background process was started — the supervisor trusted the tool's Popen.
- Manual `kill` of "duplicate" watchers appearing in incident notes/commit messages.

**Phase to address:** **Phase 2** (arm surface + response contract + runbook). Phase 1 live tests must be aware: when testing the watcher directly as a background process, that is the gateway-role simulation — don't also leave the tool's Popen copy around.

---

### Pitfall 5: Blind re-arm on a done session → wake loop (STATE-vs-DELTA)

**What goes wrong:**
With initial-state-safe arming (Pitfall 2), re-arming a watch on an **already-done** session re-fires the arm-time check **immediately** → wake → supervisor re-arms again → wake → … an opencharly-measured stall loop. The supervisor treats every wake as "something changed, watch again", not knowing that done/blocked behave like **STATE** events (current condition, re-observable at any arm) while mid-stream matches behave like **DELTA** events (a change that happened once).

**Why it happens:**
The wake payload says "matched" without saying "this is a state you should stop watching". The re-arm decision is left to supervisor judgment, and LLM supervisors default to the safe-looking action (re-arm) rather than the correct one (drop).

**How to avoid:**
1. **Machine-readable `rearm` field in the wake JSON** (ARCHITECTURE Pattern 4 — the guard, not decoration):
   - `matched=done` → `rearm: "drop"` (never re-arm a done session with default `until`)
   - `matched=blocked` (non-loop) → `rearm: "re-arm-after-answer"` (answer_form first, then re-arm)
   - `timeout`/`error` → `rearm: "judge"` (session not confirmed terminal; re-arm is safe)
2. **`next_action` on tool returns** (TS-4, locked decision): `watch_session` armed-return and `answer_form` ok/escalate-return carry explicit re-arm-or-drop instructions. Make re-arm hard to forget — the hint is the enforcement mechanism until the D-3 registry exists.
3. **Dedupe discipline:** woken turns dedupe by `(watch_id, fired_type, session_id)`; a repeated identical wake is a loop signal, not new information.
4. **Regression test:** re-arming a done session produces exactly one immediate wake whose payload says `rearm: "drop"`; the documented procedure then drops, not re-arms.
5. Loop mode (D-1, `--loop-through-blocked`) removes the intermediate-wake variant entirely for the blocked→done arc — shipped opt-in, default OFF (see Technical Debt: contract-vs-default tension below).

**Warning signs:**
- A burst of wakes for the same session within seconds/minutes, each immediately followed by another arm.
- Wake payload lacks a `rearm` field, or the supervisor's turn log shows re-arm after a done wake.
- Gateway wake queue backing up (multiple queued completions for one session).

**Phase to address:** **Phase 2** (payload `rearm` field + `next_action` surfaces + regression). Phase 1 supplies the arm-time check that makes the loop possible; Phase 4 registry makes it structurally impossible (takeover lock).

---

### Pitfall 6: Resident daemons and CLI-injection detours (locked exclusions — keep them locked)

**What goes wrong:**
Two "obvious" designs that break the wake model or the gateway:

- **(a) Resident/always-on watcher** ("so we never miss an event"): wake = process **exit** via gateway notify-on-complete. A watcher that never exits fires notify-on-complete never, burns a process slot, and (with Pitfall 3/4) accumulates silently. Plugins also **cannot register gateway-side push** — injection requires the gateway-owned `admit_internal_event` receipt; a handler returning `None` is not acceptance, and refused admission refunds batch siblings. The only OpenCode "push" endpoints are experimental phone bells, not agent wakes.
- **(b) `hermes chat` / `hermes` CLI injection of wake text**: `-s` is `--skills` (not `--session`), resume is `-r/--resume`, and CLI on a gateway-served session risks dual-runner collisions. **Locked exclusion (Kirosbr, 2026-12-06) — do not re-open.**

**Why it happens:**
Both feel like the most direct path to "deliver the event to the agent". The harness constraint (exit IS the notification) is counterintuitive, and PROJECT.md's v2 backlog even lists "daemon/watch mode", creating pressure to assume a daemon wakes someone.

**How to avoid:**
1. **Finite watcher run + supervisor re-arm** (Patterns 1/4) is the only contract-compliant multi-wake; bounded loop (D-1) covers single-arc lifecycles with one wake.
2. If a daemon is ever pursued (v2 backlog tension, AF-1), it must emit **finite wake units through a gateway-owned path** — resolve in planning, never assume.
3. README documents both exclusions with the rationale (flag semantics; dual-runner collision) so future contributors don't re-litigate.
4. Wake-composition check before any new delivery idea: does the process **exit**? does the **gateway** observe that exit? is admission gateway-owned? If any answer is no, it's not a wake path.

**Warning signs:**
- Design notes proposing "keep the watcher alive" or a watcher without a global timeout.
- Any code/doc path invoking `hermes chat`/`hermes` from the plugin or runbooks.
- Proposal to call OpenCode experimental push endpoints as a wake mechanism.

**Phase to address:** **Phase 2** (contract documentation + README triage). Enforcement is structural (Patterns 1/4 land in Phases 1–2).

---

### Pitfall 7: Resume silently creates a new session (continue-or-create + gate-trust errors + wrong ID-recovery source)

**What goes wrong:**
The herdr resume path is `herdr agent start <name> --kind opencode --pane <p> -- --session <ses_id>` (OpenCode CLI `-s` = "Session ID to continue, **or to create if it does not exist**" — live-verified argv passthrough). Three failure modes compound:

- **(a) Silent new-session fallback:** a wrong/stale/expired session ID doesn't error — OpenCode **creates a new session**. The tool reports success; the caller believes the old context was restored; the actual transcript is empty. The Claude Code equivalent fails loudly ("No conversation found") — the bridge must not be quieter than the reference implementations.
- **(b) Gate-trust errors:** the herdr readiness gate passes in ~3s for an **idle** target but **times out for a busy target even though the resume completes** (live-verified 2026-12-06 probe). Treating gate timeout as failure → false-negative resume, retry → **duplicate writers** (Pitfall 8). Treating gate *success* as resume-verified → misses (a), because the gate doesn't check *which* session the agent loaded.
- **(c) Wrong ID-recovery source:** `herdr agent list` → `agent_session.value` covers **live panes only**. The primary resume scenario — picking up a session whose tab died or was GC'd (>24h idle TTL) — is exactly when herdr's list is **empty**. An implementer who builds ID recovery herdr-first fails the main use case; the OpenCode side (`GET /api/session`) is the only source for historical/closed sessions.

**Why it happens:**
"Resume" conflates three operations (recover ID → verify liveness → relaunch with the right ID), each with its own failure mode. The continue-or-create semantic makes the most dangerous failure the silent one. The readiness gate was designed for launches (where "agent is up" is the goal), not resumes (where "the *right* session is loaded" is the goal).

**How to avoid:**
1. **Strict ID validation** (`^ses_[A-Za-z0-9_-]+$`, reuse `_validate_session_id` — WR-01) before anything else; unknown/invalid → loud error naming the ID (TS-5).
2. **ID recovery order:** explicit `session_id` → verify via `GET /api/session/{id}` (OpenCode is authoritative for history); `agent_name` → `herdr agent list`/`_session_id_from_agent` (live) → fall back to OpenCode list/`_watch_resolve_session_id` (historical). Never rely on herdr alone for ID recovery.
3. **Hard verification gate (Pattern 5):** after `agent start`, tolerate gate timeout → poll `herdr agent get <name>` until **`agent_session.value == target`** (bounded deadline). This predicate is what catches (a) — a wrong ID that created a new session shows a *different* `agent_session.value` and fails the gate. Reuse `launch_session`'s existing `agent get` readiness-poll shape with the different success predicate.
4. **Empirically verify continue-or-create after implementation** (open item from STACK/FEATURES/ARCHITECTURE): resume a known-dead session, assert the returned agent's `agent_session.value` equals the target and the session's message history is intact.
5. **Soft-gate + poll for busy targets:** gate timeout ≠ resume failure; the poll decides. Refuse/warn *before* relaunch on busy targets (Pitfall 8 guard) rather than discovering it at the gate.
6. Resume is **cwd-insensitive** (live-verified) — still pass the original cwd when known (dead agent's recorded `cwd`) for workspace consistency.

**Warning signs:**
- "Resume succeeded" but the agent's session has no prior messages; `agent_session.value` ≠ requested ID.
- Resume of a dead session fails with "agent not found" while the session clearly exists in `GET /api/session` (herdr-only recovery).
- Retry loops after gate timeouts (each retry a potential duplicate writer).

**Phase to address:** **Phase 3** (`resume_sessions`: ID recovery → guard → tab → start → hard-gate verify → response). The `agent_session.value == target` hard gate is the architectural containment for (a); the empirical continue-or-create verification is a Phase 3 acceptance test.

---

### Pitfall 8: Duplicate writers and prompting into a blocked/busy target (no guard before relaunch)

**What goes wrong:**
Relaunching or prompting without classifying the target first:

- **(a) Duplicate writers:** two TUI clients on one session (relaunch onto a live agent, or a retry after a false-negative gate) → **messages lost** (Claude Code documented hazard: two resumes write one transcript); herdr dual-runner collision on the same session.
- **(b) Prompting a blocked session:** a session waiting on an ask-user form does not accept/queue a new prompt meaningfully — the prompt is not sent while a question waits (Claude Code explicit behavior). The supervisor's "resume it" intent must become `answer_form` first, then resume.
- **(c) Busy-target mishandling:** resuming/prompting a mid-turn session without a guard collides with the running turn; the soft-gate pattern (Pitfall 7b) then misreports.

**Why it happens:**
The v1.0 launch path has no resume predecessor — every resume looks like a launch, and `launch_session` happily starts agents without target-state checks (correct for *new* sessions, wrong for *existing* ones). The guard requires two lookups (OpenCode `GET /session/{id}` + herdr `agent list`) that feel optional.

**How to avoid:**
1. **Guard-before-relaunch (Pattern 6 / TS-6), every resume path, herdr and api:**
   - pending form → **REFUSE** with `answer_form`-first guidance (never auto-answer — issue #5 non-goal);
   - live herdr agent on this session (`_session_id_from_agent` scan) → **prompt the existing agent** (`herdr agent prompt`) or report liveness — NEVER spawn a duplicate client;
   - busy mid-turn (`session.status`/API state) → warn/queue/refuse with actionable detail;
   - confirmed dead → relaunch with `-- --session <id>` (Pitfall 7 path).
2. **Every refusal names the state + next action** (Claude Code pattern: "session is running in the background — run `claude attach <id>` or stop it first"). Actionable refusals prevent blind supervisor retries (which cause (a)).
3. **Reuse existing helpers** — do not reimplement: `_get_session`/`_api_session_status`, `list_pending_forms`, `_session_id_from_agent`, `_probe_session_exists` (IN-05 fail-open precheck pattern — but see Pitfall 2e: fail-open is fine for *existence* prechecks, not for blocked-detection at arm time).
4. **Test the guard matrix:** each of the four target states (form-pending / live-idle / live-busy / dead) has a test asserting the correct branch (refuse / prompt-existing / refuse-or-queue / relaunch) — offline for argv construction, live smoke for the dead→relaunch path in a throwaway herdr workspace (create → probe → close, verified gone).

**Warning signs:**
- Two herdr agents/tabs with the same `agent_session.value`.
- Messages missing from a session transcript after a "resume"; interleaved/duplicated user turns.
- Resume refusals in logs without state/action detail (supervisor retrying blindly).

**Phase to address:** **Phase 3** (TS-5 + TS-6 ship together — TS-5 requires TS-6; guard is ~30 lines on existing helpers).

---

### Pitfall 9: Repo-vs-installed drift and stale plugin loads (live tests validate stale code)

**What goes wrong:**
The repo `plugin/` is **AHEAD** of the installed copy `~/.hermes/plugins/hermes-opencode-bridge/` — verified by `diff` today: `watcher.py` and `tools.py` differ; the phase 19/20 review fixes (WR-01…05, IN-01…05: ID validators, finite SSE read timeout, lookup-error surfacing, clean-close backoff, `_probe_session_exists` fail-open precheck) exist in repo but **not** in the install. Two distinct hazards:

- **(a) Editing/testing the wrong copy:** a quick fix patched into `~/.hermes/plugins/` (ARCHITECTURE Anti-Pattern 6) drifts from repo; or worse, a v1.1 **live test runs against the installed copy** and validates pre-fix code — results are meaningless (or misleadingly green).
- **(b) Sync ≠ reload:** Hermes loads the plugin at session/gateway start. After syncing repo→installed, an **existing** Hermes session keeps running the old code. A live smoke in an old session tests stale code even when the files on disk are current. The tool count (10 → 11 after `resume_sessions` registration) is a cheap loaded-version probe.

**Why it happens:**
The plugin's dual location (repo = source of truth, `~/.hermes/plugins/` = runtime) has no automated sync or version stamp; "the file is updated" and "the running agent sees the update" are different facts that are easy to conflate.

**How to avoid:**
1. **Edit repo `plugin/` only.** Never patch the installed copy (Anti-Pattern 6).
2. **Sync step before ANY v1.1 live test:** `rsync`/`cp` repo `plugin/` → `~/.hermes/plugins/hermes-opencode-bridge/`, then `diff -r` to confirm zero differences (today's diff is the baseline — it must become empty and stay empty).
3. **Reload + verify:** restart/reload the Hermes session (or gateway) after sync; verify the running agent sees the new tool count (`resume_sessions` present ⇔ new code loaded). Add this to the phase's verification criteria, not to ad-hoc memory.
4. **TEST-01/02 constraint honored:** real tests against the actual local installation (throwaway dir/herdr workspace for isolation) — after sync+reload, never before.
5. Phase verification checklists include "installed copy == repo copy AND loaded tool count correct" as a gate item (cheap: one `diff -r` + one tool-list assertion).

**Warning signs:**
- A live test fails on code you "just fixed" — check installed copy first.
- `diff -r plugin/ ~/.hermes/plugins/hermes-opencode-bridge/` non-empty at phase start (it is today).
- Tool list in a live session missing `resume_sessions` after a "successful" deploy.

**Phase to address:** **Prevention from Phase 1** (every phase with live tests); **anchor verification in Phase 3** (first new-tool live smoke). Also: re-dump the live `/openapi.json` enum at Phase 1 start (PROJECT.md says v2.4.3, server is v2.4.5 — doc drift is the same class of error).

---

## Technical Debt Patterns

Shortcuts that seem reasonable but create long-term problems.

| Shortcut | Immediate Benefit | Long-term Cost | When Acceptable |
|----------|-------------------|----------------|-----------------|
| No watch registry in v1.1 (D-3/D-4 deferred) | Less surface; ship wake+resume sooner | Watcher pileup on re-arm storms; no `cancel_watch`; dedupe is supervisor discipline only (Pitfall 4/5 amplify) | **Yes — trigger-gated:** build the moment re-arm storms or orphan watchers are *observed* (Phase 4). Ship registry + cancel + takeover **together**, never half-built (a pidfile without cancel/takeover is worse than none: stale locks, false confidence) |
| Extend `watch_session` instead of a new `watch_events` tool | One arm surface, one `next_action` contract, no duplicated handler | `WATCH_SESSION_SCHEMA` description grows; `until`-statuses vs `event_types` vocabularies coexist | **Yes for v1.1.** Split trigger named: D-5 multi-session with per-session `until` lists → split tool layer, watcher argv/JSON contract designed so `watcher.py` stays untouched |
| Keep legacy `watch_mode="herdr"` (`herdr agent wait`) untouched | v1.0 compatibility | Two wake semantics under one tool name (agent-name-based vs session-based); herdr wait has no session-ID resume story | **Yes for v1.1 — never extend it.** Document triage (subscribe_events = poll, watch_session = wake, herdr mode = legacy launch workaround). Do NOT compose `resume_sessions` with herdr-mode watch: after resume, arm **opencode-mode** watch (mode-agnostic, session-based) |
| Fail-open probes (`_probe_session_exists`, `_has_pending_form`) | Never block a flow on a transient API error | Fail-open on the **arm-time blocked check** re-creates issue #5 under API hiccups (Pitfall 2e) | **Existence prechecks: yes** (IN-05 pattern). **Blocked-detection at arm time: no** — distinguish confirmed vs unconfirmed (retry, then exit 3 or mark `state.confirmed:false`) |
| Cached event-type lists across OpenCode upgrades | Fast to implement | Phantom-type class returns silently on the next upgrade (Pitfall 1) | **Never.** Re-dump the live `/openapi.json` enum at every phase start and after every OpenCode upgrade; the live-enum regression test makes drift loud |
| Editing `~/.hermes/plugins/` directly for "quick fixes" | Minutes saved | Drift; live tests validate stale code (Pitfall 9) | **Never.** Repo → sync → reload → verify |
| `until` statuses without a match path (idle/working/unknown) | Vocabulary looks complete | Silently-never-waking watches (Pitfall 1c) | **Never advertise what cannot wake.** Bound the vocabulary to implemented match paths |

## Integration Gotchas

Common mistakes when connecting the new features to the existing surfaces.

| Integration | Common Mistake | Correct Approach |
|-------------|----------------|------------------|
| OpenCode `/api/event` (SSE) | Treating it as a state snapshot; relying on pre-subscription events; trusting it during disconnects | Volatile by contract: arm-time API check (Pitfall 2) + overflow/disconnect handling (Pitfall 3); `types` param filters server-side; per-session filtering stays client-side on `data.sessionID` |
| OpenCode session state | `session.idle` as completion (deprecated); `session.status` as completion (ephemeral busy/idle/retry indicator) | done = durable `session.execution.{succeeded,failed,interrupted}` only; `session.status` for busy-gating (Pitfall 8 guard) |
| OpenCode `/openapi.json` | Trusting cached type lists or PROJECT.md's "v2.4.3" | Server-root URL (outside `/api` base), derived from `config.resolve_service`; re-dump + diff enum per phase/upgrade; **UNVERIFIED: confirm auth requirement from non-`/api` base** before building the optional validation fetch |
| herdr `agent start -- --session` | Expecting a herdr resume verb (none exists in 0.9.5); trusting the readiness gate | Argv passthrough after `--` (live-verified `argv:["opencode","--session","ses_…"]`); soft-gate + poll `agent_session.value == target` (Pattern 5); gate timeout ≠ failure on busy targets |
| herdr `agent list` | Sole source for session-ID recovery | Live panes only — dead/GC'd sessions invisible; OpenCode `GET /api/session` is the historical source (Pitfall 7c) |
| Hermes gateway wake | Resident processes; assuming plugin-side push; `None` return = acceptance | Wake = gateway-observed process **exit** with `notify_on_complete=true`; `admit_internal_event` receipt is gateway-owned; single-line stdout JSON (concise mode truncates to one line + failure tail — put essentials first); gateway process timeout must be ≥ watcher `timeout_ms` + margin, else the gateway kills the watcher before its internal deadline and the wake arrives as an error |
| Installed plugin dir | Edit directly; assume file sync = code reload | Repo → sync → `diff -r` clean → restart/reload Hermes session → verify loaded tool count (Pitfall 9) |
| Bridge workspace | Closing the shared workspace during resume cleanup | **Never close `hermes-bridge`** — close the individual tab (`_close_tab`); idle tabs >24h are GC'd by `_gc_idle_bridge_tabs`; stale tab-label collision on resume → close stale tab or reuse pane (both reuse existing helpers) |
| CLI flag semantics | `hermes -s` (that's `--skills`) confused with `opencode -s` (`--session`) | Documented in both READMEs; the locked CLI-injection exclusion (Pitfall 6b) exists precisely because of this class of confusion |
| Watcher invocation | `python -m tools` / relying on cwd | File-path invocation `python <plugin>/tools.py watch …` (works from any cwd; puts plugin dir on `sys.path[0]` so `import watcher` resolves) — keep this shape for any new watcher flags |

## Performance Traps

Patterns that work at small scale but fail as usage grows (scale = watcher processes and watched sessions, not users).

| Trap | Symptoms | Prevention | When It Breaks |
|------|----------|------------|----------------|
| Watcher pileup on re-arm storms (no registry in v1.1) | Multiple `tools.py watch` processes per session; `pgrep` count > 1; gateway wake queue backlog | `next_action` discipline + `rearm` field now (Pitfall 5); single-runtime arm (Pitfall 4); D-3 takeover registry when observed (Phase 4) | A few re-arms per session — v1.1's mandatory re-arm contract *guarantees* reaching this if hints are ignored |
| Quiet-stream reconnect churn | Stream open → ReadTimeout → reconnect cycles on idle sessions; early exit 3 (Pitfall 3) | Measure heartbeat; liveness ≠ error budget; deadline check on exception path | Any watch longer than ~15 × read-timeout on a silent session (~2.5–3 min today) |
| N watchers for N sessions | Process count grows linearly with supervised sessions | D-5: one finite multi-session watcher, one wake naming which session changed (Phase 4 / P3) | A handful of concurrent supervised sessions |
| Long `timeout_ms` vs gateway kill | Wake arrives as error/killed before the watcher's internal deadline | Gateway background-process timeout ≥ watcher `timeout_ms` + margin; document the pairing in the arm runbook | Any watch near the gateway's own process limit (e.g. the 24h watches used in v1.1 pre-work) |
| Orphaned watchers from tests | `tools.py watch` processes surviving the test suite (no `cancel_watch` until D-4) | Test teardown kills every spawned PID (`proc.terminate()`/`kill` in finally); live tests use throwaway sessions/workspaces, closed after | First test run that crashes mid-suite |

## Security Mistakes

Domain-specific issues beyond general web security.

| Mistake | Risk | Prevention |
|---------|------|------------|
| Relaxing ID validation on new surfaces | `session_id` interpolated into REST paths → path steering (`../`); loose regex lets it through | Keep BOTH validators: strict `^ses_[A-Za-z0-9_-]+$` for public tool params (WR-01), generic `^[A-Za-z0-9_-]+$` for internal helpers (watcher defense-in-depth); resume must use the **strict** one before herdr argv; never relax either |
| Secrets in wake payloads | Watcher stdout JSON is injected into the LLM context (and gateway logs) — credentials, service.json contents, or sensitive form answers would leak into model context | Wake JSON carries event type, session ID, state summary, `rearm` hint — never credentials, never raw form answers with secrets; summarize form *existence/keys*, not sensitive values |
| Token/credential leakage into detached watcher argv | Process list (`ps`) is world-readable on the box; the watcher is deliberately token-free | Keep the token-free design: file-path invocation, no secrets in argv/env of the detached process; auth stays in the plugin's httpx client from `config.resolve_service` at runtime |
| `shell=True` / string-building for herdr argv | Command injection via agent names, IDs, or labels | List-form `subprocess` only (existing convention); validate agent names (`^[a-z][a-z0-9_-]{0,31}$`) and session IDs before argv construction |
| Auto-answering forms to "unblock" flows | Bypasses user intent; answers the wrong question with stale context (issue #5 explicit non-goal; AF-7) | `blocked` wake → supervisor/user decides via the sourced-recommendation escalation path; `answer_form` stays human/agent-in-the-loop |

## UX Pitfalls

The supervisor here is an LLM orchestrator — its "UX" is the tool responses and wake payloads it reads.

| Pitfall | User Impact | Better Approach |
|---------|-------------|-----------------|
| `until` vocabulary that cannot wake (Pitfall 1c) | Supervisor believes a watch is armed and effective; silence forever; false confidence in the whole wake system | Bound vocabulary to implemented match paths; validate at arm time; document the status→match mapping |
| `status: armed` without wake-capability (Pitfall 4) | Supervisor never runs the gateway command; no wake ever; blame lands on "flaky watcher" | Explicit `wake_requires` field in the armed response; runbook in README; one-process-per-watch invariant |
| Wake payload without `fired_event` + state snapshot (D-2) | Supervisor can't act on bare `matched=true`; follow-up API call needed; acts on stale assumptions | Single-line JSON: `{status, matched, session_id, until, detail, fired_event, state:{…}, rearm}` — "what changed AND what is the state now" |
| Missing/ambiguous `next_action` (TS-4) | Re-arm forgotten (silence forever) or blind re-arm on done (wake loop) | Explicit re-arm-or-drop instruction on every `watch_session`/`answer_form` return, derived from the `rearm` field |
| Refusals without state + next action (TS-6) | Supervisor retries blindly → duplicate writers (Pitfall 8) | Every refusal names the target state and the exact next action (`answer_form` first / prompt existing agent / stop it first) |
| Resume success without verification evidence | Supervisor trusts a resume that silently created a new session (Pitfall 7a) | Resume response carries verified `session_id` + `agent_session.value == target` evidence + `resume_mode`; hard gate before `status: ok` |

## "Looks Done But Isn't" Checklist

Things that appear complete but are missing critical pieces.

- [ ] **Event contract:** every subscribed type verified against the **live** `/openapi.json` enum — not just "TERMINAL_EVENTS edited". Verify: live-enum regression test green; zero phantom strings in filter construction.
- [ ] **Initial-state safety:** already-done AND already-blocked arms verified to exit immediately (issue #5 acceptance). Verify: both regression tests exist and pass; fail-open form-check path distinguishes confirmed-vs-unconfirmed (Pitfall 2e).
- [ ] **Quiet-session survival:** watcher proven to survive past `MAX_CONSECUTIVE_ERRORS × SSE_READ_TIMEOUT_S` on a silent session, honoring `timeout_ms` (Pitfall 3). Verify: silent-stream offline test + one live quiet-session probe with measured heartbeat cadence.
- [ ] **Wake path:** the process that wakes is the **gateway-run** copy, and exactly one watcher process exists per armed watch (Pitfall 4). Verify: `pgrep -f "tools.py watch"` count == 1 after arm+gateway-run; armed response carries `wake_requires`.
- [ ] **Re-arm contract:** wake payload carries `rearm`; done wakes say `drop`; blocked wakes say `re-arm-after-answer`; `next_action` present on `watch_session` + `answer_form` returns (Pitfall 5). Verify: unit assertions + one live arm→wake→drop cycle with no loop.
- [ ] **Resume correctness:** resume of a known-dead session restores the **same** session ID (`agent_session.value == target`) with history intact — not a silently created new one (Pitfall 7). Verify: live throwaway-workspace probe, closed afterward and verified gone; unknown-ID resume fails loudly naming the ID.
- [ ] **Resume guards:** all four target states branch correctly (form-pending → refuse+answer_form-first; live-idle → prompt-existing; live-busy → warn/queue/refuse; dead → relaunch) (Pitfall 8). Verify: guard-matrix tests + live dead→relaunch smoke.
- [ ] **Deployment:** installed copy == repo copy (`diff -r` empty) AND the running Hermes session sees the new tool count (Pitfall 9). Verify: sync + reload + tool-list assertion before any live test result is accepted.
- [ ] **Test hygiene:** no orphaned `tools.py watch` processes after the suite (teardown kills every PID); live tests use throwaway herdr workspaces/sessions, cleaned up.
- [ ] **Existing suite green:** v1.0 watcher/launch/form tests still pass (issue #5 acceptance criterion).

## Recovery Strategies

When pitfalls occur despite prevention, how to recover.

| Pitfall | Recovery Cost | Recovery Steps |
|---------|---------------|----------------|
| Issue #5 stall (watcher armed after terminal state) | LOW | Kill any ad-hoc/SSE-only watcher; re-arm via `watch_session` (native, initial-state-safe → immediate wake); confirm the gateway-run copy is the wake path; check `GET /session/{id}` state at arm time |
| Wake loop (blind re-arm on done) | LOW | Stop re-arming; drop the session from supervision; fix the `rearm`/`next_action` handling in the woken turn's logic; verify no queued completions backlog |
| Duplicate writers (two clients on one session) | MEDIUM | Identify both agents (`herdr agent list` → matching `agent_session.value`); close the extra tab/agent; inspect the session transcript for interleaved/lost messages; re-prompt the surviving writer with the corrected context |
| Resume created a new session | LOW–MED | Close the erroneous session/tab; re-recover the ID via OpenCode `GET /api/session` (authoritative); re-run resume; confirm `agent_session.value == target` + history intact; fix the ID source if recovery was herdr-only |
| Repo/installed drift or stale load | LOW | Re-sync repo→installed; `diff -r` clean; restart/reload Hermes session; verify tool count; re-run the live smoke — discard results from the stale run |
| Early exit 3 on quiet session | LOW–MED | Confirm heartbeat cadence probe; raise `SSE_READ_TIMEOUT_S` above cadence × 1.5 or apply the liveness-budget fix (Pitfall 3); re-arm with corrected watcher |
| Orphaned watchers after tests/crashes | LOW | `pgrep -f "tools.py watch"` → kill stray PIDs (no `cancel_watch` until D-4); add teardown to the offending test; note the pileup count as a D-3 trigger signal |

## Pitfall-to-Phase Mapping

How roadmap phases should address these pitfalls (build order per ARCHITECTURE.md).

| Pitfall | Prevention Phase | Verification |
|---------|------------------|--------------|
| 1. Phantom/aspirational event vocabulary | **Phase 1** | Live-enum regression test green; zero phantom strings in filter; `until` vocabulary bounded + documented; enum re-dumped at phase start |
| 2. Future-only arming (issue #5) + fail-open form check | **Phase 1** | Already-done → immediate exit 0 `matched=done`; already-blocked → exit 0 + form detail; form-check error path distinguishes confirmed/unconfirmed; docs state native-waiter-only re-arm; existing suite green |
| 3. Quiet-stream deadline/error coupling | **Phase 1** | Heartbeat cadence measured live; deadline honored on silent streams (exit 2 at `timeout_ms`, not exit 3 early); silent-stream + heartbeat-only offline tests pass |
| 4. Duplicate arm runtime (Popen copy never wakes) | **Phase 2** | Arm response carries `wake_requires`; one-process-per-watch invariant tested (`pgrep` count == 1); README runbook documents gateway-run as the only wake path |
| 5. Blind re-arm on done → wake loop | **Phase 2** | `rearm` field in wake JSON (drop / re-arm-after-answer / judge); `next_action` on `watch_session` + `answer_form`; re-arm-a-done-session regression = exactly one immediate wake + drop instruction |
| 6. Resident daemon / CLI injection detours | **Phase 2** | README documents both locked exclusions with rationale; no daemon/no-timeout watcher in code; no `hermes chat` path anywhere |
| 7. Silent new-session resume + gate/ID-recovery errors | **Phase 3** | Hard gate `agent_session.value == target` before `status: ok`; unknown ID → loud not-found naming the ID; continue-or-create empirically verified on a dead session (history intact); ID recovery falls back to OpenCode for dead sessions |
| 8. Duplicate writers / blocked-busy target prompts | **Phase 3** | Guard-matrix tests (4 states × correct branch); live dead→relaunch smoke in throwaway workspace (closed + verified gone); refusals name state + next action |
| 9. Repo-vs-installed drift / stale load | **All phases with live tests; anchor Phase 3** | `diff -r plugin/ ~/.hermes/plugins/hermes-opencode-bridge/` empty; running session tool count correct (11 after Phase 3); live smokes run only after sync+reload |
| Half-built registry risk | **Phase 4 (gated)** | Registry ships only with cancel + takeover together; trigger = observed pileup/orphans, not schedule |
| Test orphans / mock-only false confidence | **Phases 1–3** | Teardown kills all spawned PIDs; core flows tested live per TEST-01/02; MockTransport limited to request construction |

## Sources

- **Local primary (read directly 2026-12-06, branch `dev`):** `plugin/watcher.py` (`TERMINAL_EVENTS` 5/8 phantom; `run()` deadline/error-budget placement; `_check_api` blocked/done-only; `_has_pending_form` fail-open; `SSE_READ_TIMEOUT_S=10.0` vs `MAX_CONSECUTIVE_ERRORS=15`), `plugin/tools.py` (`watch_session` Popen detached + `command` return, lines ~490–520; `_WATCH_STATUSES` incl. non-matching idle/working/unknown; `_probe_session_exists` IN-05 fail-open; strict vs generic validators), `plugin/schemas.py` (tool descriptions). Confidence: **HIGH** (empirical, this session).
- **Production evidence:** Gitea issue #5 (High/Confirmed — live repro 2026-12-06, session `ses_db809647fffe3q9Op7ZK6eEAov`, ad-hoc SSE watcher armed 3 min post-idle); 2026-12-06 arm incident ("doublon détaché tué; seul waiter restant proc_222ba01c8fc3" — duplicate-runtime observation, Pitfall 4); v1.1 pre-work live probes (busy-target gate timeout, idle-target 3s gate, `argv:["opencode","--session","ses_…"]`, cwd-insensitive resume) via STACK.md.
- **Carried research (not re-researched):** `.planning/research/STACK.md` (2026-12-06, HIGH empirical — 101-type enum, resume mechanism, notify-on-complete contract), `.planning/research/FEATURES.md` (2026-12-06, MEDIUM seam — TS/AF landscape, session.idle deprecation, ephemeral events, volatile `/api/event`, 15s heartbeat, opencharly/Claude-Code reference behaviors), `.planning/research/ARCHITECTURE.md` (2026-12-06, HIGH integration — build order, Patterns 1–7, drift observation, reuse inventory).
- **Todos:** `.planning/todos/pending/2026-12-06-watch-session-initial-state-wake-gitea-issue-5.md` (issue #5 acceptance criteria + non-goals), `2026-12-06-opencode-event-subscription-watch-and-wakeup.md` (agreed wake-delivery contract, locked exclusions), `2026-12-06-resume-herdr-opencode-session-by-session-id.md` (resume scope).
- **Confidence seam:** `gsd-tools query classify-confidence --provider context7` → MEDIUM (carried; no new Context7 queries — integration synthesis of local primary sources + cached digests `2fc2873c…`, `219a939f…`, `d31616f1…`, `7d3fb341…`). No research-plan fetches were required.
- **Unverified items flagged for phase-1 probes:** SSE heartbeat cadence/shape (Pitfall 3); `/openapi.json` auth from server-root base (Pitfall 1b); OpenCode `-s` continue-or-create empirical check (Pitfall 7a, Phase 3).

---
*Pitfalls research for: hermes-opencode-bridge v1.1 "Session Wake & Resume" — generic event watch/wake-up + HERDR resume-by-session-ID*
*Researched: 2026-12-06*
