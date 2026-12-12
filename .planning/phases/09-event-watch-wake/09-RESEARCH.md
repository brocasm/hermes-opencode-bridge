# Phase 9: Event Watch & Wake - Research

**Researched:** 2026-12-07
**Domain:** OpenCode SSE event watching, wake delivery via Hermes gateway notify-on-complete, Python plugin runtime
**Confidence:** HIGH (live-probe verified against the running OpenCode v2.4.5 installation; zero external-package research needed)

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

#### Watch surface & loop opt-in
- **D-01:** Extend the existing `watch_session` tool with new optional parameters (loop mode, enriched payload); do NOT create a separate `watch_events` tool in this phase — **Reversibility:** costly — the tool count is a published contract: WAKE-08 (Phase 10) expects `cancel_watch` to take the plugin from 11 to 12 tools, and the Phase 12 tool-count verification gate depends on it; splitting later would touch the tool registry and every call site.
- **D-02:** `loop_through_blocked` opt-in is a per-call parameter on `watch_session` (default OFF, per WAKE-05/D-1); no persistent config, no global hidden state — each watch carries its own decision.

#### Wake payload contract
- **D-03:** Machine-readable re-arm guidance is an enum of exactly two values — `rearm: "re-arm-fresh" | "drop"` — plus a human-readable `next_action` text field for the waking Hermes agent (WAKE-04). No structured rearm object.
- **D-04:** Wake payload state snapshot = minimal useful set: `fired_event`, matched status, `session_id`, session outcome, and pending-form indicator (confirmed/unconfirmed). Deeper enrichment is additive only and must survive single-line JSON in gateway concise mode (WAKE-06).

#### Timeout & loop policy
- **D-05:** The bounded-loop watcher's global budget reuses the existing `--timeout-ms` parameter (default 30 min) as the total lifetime of the whole blocked→done arc; no separate `--loop-timeout-ms` knob. One parameter, one semantic: watcher process lifetime.
- **D-06:** Global timeout mid-arc produces exit code 2 plus exactly one wake (WAKE-02) carrying the known arc state (last status, whether blocked was reached) and `rearm: "drop"` — no automatic re-arm; Hermes re-arms explicitly only if it decides to. This prevents re-arm loops on structurally long-blocked sessions.

#### Unconfirmed blocked & detection
- **D-07:** Unconfirmed pending-form state (fail-open path) surfaces as an additive `form_confirmed: true|false` field on the blocked result; the status enum stays stable (`done|blocked|timeout|error`). Fail-open must never silently report "not blocked" (WAKE-03); when `form_confirmed: false`, Hermes verifies via `list_pending_forms` before answering.
- **D-08:** Blocked detection is dual-path: in-stream `form.created` / `permission.asked` events are the primary detection (WAKE-01), and the API form check remains as fallback (SSE drops, arm-time already-blocked check per WAKE-03). `form_confirmed` covers API-error cases. WAKE-01 removes phantom event types; it does not remove the existing API fallback.

#### Folded Todos
- **"Subscribe to OpenCode events with session watcher and wake-up on fire"** (`.planning/todos/pending/2026-12-06-opencode-event-subscription-watch-and-wakeup.md`) — generic per-session event watch with contractual wake delivery; this is exactly the Phase 9 goal (WAKE-01/02/06). Folded into scope.
- **"watch_session: wake immediately when armed after session is already done/blocked"** (`.planning/todos/pending/2026-12-06-watch-session-initial-state-wake-gitea-issue-5.md`) — Gitea issue #5 acceptance criteria; maps 1:1 to WAKE-03 (arm-time API state check → exit 0 on match; confirmed vs unconfirmed pending-form distinction). Folded into scope.

### the agent's Discretion
- Source of truth for the live-enum regression test (WAKE-01): frozen fixture snapshot of the live 101-type enum vs live probe against a running installation — planner/researcher choose within the real-tests constraint.
- Exact JSON field names beyond the contractual vocabulary above (`rearm`, `next_action`, `form_confirmed`, `fired_event`).

### Deferred Ideas (OUT OF SCOPE)
- None new — discussion stayed within phase scope. v2 items (daemon mode, multi-session watch, wake coalescing, loop default flip) are already tracked in REQUIREMENTS.md § v2 and remain out of this phase.
- Registry dedupe/takeover (WAKE-07), `cancel_watch` (WAKE-08), durable-log replay (WAKE-09) = Phase 10. Session resume = Phase 11.
- **"Resume HERDR OpenCode session by session ID"** — belongs to Phase 11 (RESUME-01/02); matched Phase 9 by keywords only.
- **"Prevent throwaway wrapper scripts; add generic tool dispatcher"** — separate Active requirement in PROJECT.md with no WAKE requirement mapping; not in Phase 9 scope.
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| WAKE-01 | Watchers match only real OpenCode event types — done = `session.execution.{succeeded,failed,interrupted}`; blocked = `form.created`/`permission.asked` in-stream; phantom types removed; `session.idle`/`session.status` never completion; live-enum regression test guards drift | Live enum dump (101 types) + phantom-absence proof + **NEW finding: comma-joined `types` is rejected HTTP 400 by v2.4.5 — repeated query params (array form) is the only working multi-type wire format** (§ Live-Enum Findings). Regression-test design in § Validation Architecture. |
| WAKE-02 | Every watcher exit (0/2/3) produces exactly one wake via notify-on-complete; watcher runs as gateway background terminal; no resident daemon / CLI injection | Gateway mode semantics verified via official Hermes docs (§ Gateway Wake Contract); duplicate-runtime pitfall + single-wake-capable-runtime fix (§ Pitfall 3). |
| WAKE-03 | Arm-time API state check → immediate exit 0 on already-done/blocked; regressions; docs state native-waiter-only rule; form check distinguishes confirmed vs unconfirmed | Arm-time check already in repo (watcher.py:137-146, quoted § In-Repo Baseline) but **missing from the installed copy** (drift, § Pitfall 6); fail-open target `_has_pending_form` quoted (watcher.py:80-91); D-07 `form_confirmed` design. |
| WAKE-04 | `watch_session` + `answer_form` return explicit `next_action`; wake payload carries machine-readable `rearm`; blind re-arm on done cannot loop | Current return shapes quoted (tools.py:508-521, 186); D-03 two-value enum constraint; recommended rearm mapping table (§ Pattern 4) — timeout/error mapping is an open question (D-06 locks mid-arc only). |
| WAKE-05 | Opt-in bounded-loop watcher (`loop_through_blocked`, default OFF): blocked → wait resolution → keep listening until done/global timeout; one wake per arc | Loop state-machine design (§ Pattern 3) using live-verified resolution events `form.replied`/`form.cancelled`/`permission.replied` + API form-poll fallback (D-08); single global budget (D-05). |
| WAKE-06 | Wake payload carries `fired_event` + state snapshot; minimal fields contractual; deeper enrichment additive; single-line JSON survivable in gateway concise mode | Concise-mode truncation semantics verified (§ Gateway Wake Contract) → essentials-first single-line rule; payload field table + examples (§ Code Examples); event payload schemas live-verified (§ Live-Enum Findings). |
</phase_requirements>

## Summary

Phase 9 generalizes the existing done/blocked watcher (`plugin/watcher.py`) into a contractual per-session event watch with exactly-one-wake delivery. This research re-verified the whole domain **live against the running OpenCode v2.4.5 installation** (port 49374, state-file service) and against official gateway docs, and it surfaced one finding that upgrades WAKE-01 from cosmetic cleanup to **correctness-critical**: the live server strictly validates the SSE `types` query parameter against its 101-type enum, and the current watcher's comma-joined type list (which contains 7 phantom types) is rejected outright with **HTTP 400 `InvalidRequestError`**. The watcher's SSE stream therefore never opens on v2.4.5; it degrades to API-polling and exits 3 ("OpenCode event stream unreachable") after ~16 error cycles (~30-50 s), long before the 30-min default timeout. The working wire format is **repeated query parameters** (`types=a&types=b`), which the OpenAPI schema confirms via an `array` branch — verified live (stream opens, subscribed `permission.asked` delivered as the 5th of 6 listed types).

Second verified finding: the SSE heartbeat is a `: heartbeat` comment line on a **15-second tick** (upstream handler source `Stream.tick("15 seconds")` + live observation), while `SSE_READ_TIMEOUT_S = 10.0` — shorter than the heartbeat. Combined with the deadline check living only inside the yielded-event loop body (watcher.py:160-161) and comment lines being silently skipped (watcher.py:113), quiet-session behavior is pathological: either perpetual 12-second reconnect churn (real types) or — with the current 400ing list — guaranteed exit 3. The fix set (read timeout > heartbeat × 1.5, deadline enforcement on the exception path and per quiet cycle, liveness decoupled from the error budget) is prescribed by PITFALLS.md pitfall 3 and is a prerequisite for WAKE-02's "every exit produces exactly one wake" to hold in practice.

The gateway wake channel is fully documented and needs no new code: `terminal(background=true, notify_on_complete=true)` triggers a new agent turn on process exit; default `concise` mode delivers one line + a failure tail, so the wake JSON must stay single-line with essentials first (WAKE-06/D-04). The plugin-side architectural fix is to stop spawning the detached duplicate waiter (tools.py:503-505, DEVNULL stdio — it can never wake; production incident 2026-12-06) so the gateway-run copy is the single wake-capable runtime (WAKE-02). Zero new packages are required; all work is Python stdlib + existing httpx/pydantic/pytest.

**Primary recommendation:** Implement WAKE-01 as a two-part fix (real-type table **and** repeated-param wire format in `_iter_sse`), pair it with the quiet-stream deadline/heartbeat fix, remove the duplicate Popen spawn, add `form_confirmed` + `rearm`/`next_action` to the single-line payload, and build `tests/test_watcher.py` (offline fake-stream unit tests + opt-in live enum guard) before touching live behavior.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Event-type correctness (WAKE-01) | Plugin runtime (`watcher.py` type table) | OpenCode server (live `/openapi.json` enum = source of truth) | Client table must mirror the server contract; the live-enum regression test is the bridge between the two tiers. |
| Wake delivery (WAKE-02) | Hermes gateway (external runtime, `notify_on_complete`) | Watcher exit codes + single-line stdout | Gateway owns the wake turn; the watcher owns exactly-one-exit semantics. No plugin-side daemon (AF-1). |
| Arm-time state check (WAKE-03) | Plugin runtime (`watcher.run()` initial check) | OpenCode REST API (`GET /session/{id}`, `GET /session/{id}/form`) | done/blocked are STATE (re-observable at any arm), so the check belongs at arm time, not only in-stream (DELTA). |
| Re-arm guidance (WAKE-04) | Plugin tool returns (`tools.py`) + wake payload (`watcher.main()`) | LLM supervisor (consumer of `next_action`) | Machine-readable enum + human text; enforcement is advisory-until-registry (Phase 10 makes it structural). |
| Bounded loop (WAKE-05) | Plugin runtime (`watcher.run()` state machine) | — | One process, one global budget (D-05), one wake for the whole arc (D-1). |
| Payload contract (WAKE-06) | Plugin runtime (`watcher.main()` stdout) | Gateway concise-mode transport | Single-line JSON with essentials first survives both `concise` and `result` notification modes. |

All tiers are the plugin/backend tier — this phase adds no browser, CDN, database, or frontend surface.

## Standard Stack

**Zero new packages this phase.** Everything below is already installed and used by the plugin; versions probed live on 2026-12-07.

### Core (existing, no installation)
| Library | Version (installed) | Purpose | Why Standard |
|---------|---------|---------|--------------|
| Python (stdlib) | 3.12.3 | `json`, `time`, `re`, `argparse`, `subprocess` — watcher runtime, payload serialization, ID validation | Project floor is 3.11+ (PROJECT.md); no external need. |
| httpx | 0.28.1 | SSE streaming (`client.stream("GET", "/event", params=…)`) + REST fallback | Already the plugin's transport (`plugin/client.py build_client`); supports list-valued query params (repeated keys) natively. |
| pydantic | 2.13.4 | Tool schema models (`plugin/schemas.py EventModel` etc.) | Existing; schemas stay dict-JSON as today. |

### Supporting (existing)
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| pytest | 9.0.3 | Offline suite + opt-in live tests | Per-task and phase-gate verification; markers/env opt-ins per `pytest.ini`. |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| Repeated query params for `types` | Comma-joined string | **Rejected — live-verified HTTP 400 on v2.4.5** (§ Live-Enum Findings). Not a tradeoff; a hard constraint. |
| Watcher-side SSE daemon / long-poll service | Gateway `notify_on_complete` | Rejected by locked wake-delivery contract (AF-1 no resident daemon; WAKE-02). |
| Frozen-fixture-only enum guard | Live-probe-only enum guard | Recommend **both**: fixture for the offline suite's speed, live probe (opt-in `HERMES_OPENCODE_LIVE=1`) for the real-installation drift guard required by PROJECT.md. Discretion area — planner confirms. |

**Installation:** none — no `pip install` / `npm install` in this phase.

**Version verification:** installed versions probed via `python3 -c "import httpx, pydantic, pytest; …"` on 2026-12-07 (output above). No new packages → no registry lookup needed.

## Package Legitimacy Audit

> Not applicable — this phase installs **no external packages** (zero-install stack above). Existing dependencies (httpx, pydantic, pytest) were verified present via import probe, not registry.

## Architecture Patterns

### System Architecture Diagram

```
Hermes agent (LLM, gateway-owned turn)
  │ ① watch_session({session_id, loop_through_blocked?, until?, timeout_ms?})   [plugin tool, tools.py]
  │      → returns {command, wake_requires, session_id, until, timeout_ms, …}
  │      (NO detached duplicate spawn — gateway copy is the only runtime, WAKE-02)
  ▼
Gateway background terminal:  terminal(background=true, notify_on_complete=true)
  │ ② runs  python <plugin>/tools.py watch --session-id <id> --until done,blocked
  │          [--loop-through-blocked] --timeout-ms <ms>          (gateway timeout ≥ watcher timeout + margin)
  ▼
Watcher subprocess (plugin/watcher.py) — THE single wake-capable runtime
  │ ③ arm-time check:  GET /session/{id}  +  GET /session/{id}/form
  │      already-done / already-blocked → exit 0 immediately (WAKE-03, issue #5)
  │ ④ SSE subscribe:   GET /api/event?types=<repeated params, REAL types only>   (WAKE-01)
  │      ├─ session.execution.{succeeded,failed,interrupted}          → done
  │      ├─ form.created / permission.asked                           → blocked
  │      ├─ loop mode ON: form.replied / form.cancelled / permission.replied
  │      │     → resolution observed → keep listening for done (NO intermediate wake)
  │      └─ liveness: server.connected data event + ": heartbeat" comments (15 s tick)
  │           deadline enforced EVERY cycle incl. quiet/exception paths (not only on yielded events)
  │ ⑤ SSE drop/error → API fallback poll (GET /session/{id}, GET /session/{id}/form)   (D-08)
  ▼
exit 0 (matched done|blocked)  |  exit 2 (timeout, incl. mid-arc D-06)  |  exit 3 (error)   — exactly once
  │ ⑥ single-line JSON stdout: {status, matched, session_id, until, detail, fired_event,
  │      outcome, form_confirmed, rearm, next_action}        (WAKE-04/06; D-03/04/07)
  ▼
Gateway wake turn (notify_on_complete; concise mode = one line + failure tail → essentials FIRST)
  │ ⑦ Hermes follows next_action:
  │      done            → rearm "drop"  (never re-arm; read result via list_sessions/messages)
  │      blocked         → list_pending_forms → answer_form (verify first if form_confirmed=false)
  │                        → then re-arm ("re-arm-fresh")
  │      timeout mid-arc → rearm "drop" (D-06; explicit re-judgment only)
  ▼
OpenCode server v2.4.5 (127.0.0.1:49374, Basic auth from state file at runtime)   ←→   Hermes gateway
```

### Recommended Project Structure (changes only)

```
plugin/
├── watcher.py      # event table (real types), wire format fix, loop state machine,
│                   # quiet-stream deadline/heartbeat handling, payload fields
├── tools.py        # watch_session: loop param → CLI flag, remove duplicate spawn,
│                   # next_action/rearm on returns; answer_form: next_action/rearm;
│                   # subscribe_events: comma-join → repeated params (adjacent fix)
├── schemas.py      # WATCH_SESSION_SCHEMA + loop_through_blocked; ANSWER_SCHEMA docs
└── README.md       # native-waiter-only re-arm rule; notify-on-complete pairing;
                    # gateway timeout ≥ watcher timeout + margin
tests/
└── test_watcher.py # NEW — offline fake-stream unit tests + opt-in live enum guard
```

### Pattern 1: Real-Type Table + Repeated-Param Wire Format (WAKE-01)

**What:** Two coupled fixes. (a) Replace the `TERMINAL_EVENTS` map with live-verified sets: done = `session.execution.{succeeded,failed,interrupted}`, blocked-in-stream = `form.created` / `permission.asked`; loop mode additionally subscribes `form.replied`, `form.cancelled`, `permission.replied`. Drop every phantom (`session.execution.{done,completed,finished,canceled,cancelled}`, `session.updated`, `question.{created,asked}`). Never treat `session.idle` (deprecated) or `session.status` (ephemeral busy/idle/retry) as completion. (b) Send `types` as **repeated query params**, never comma-joined.

**When to use:** Always — the current comma-joined list is 400-rejected by v2.4.5, so the SSE stream is dead until both parts land.

**Example:** see § Code Examples (httpx `params=[("types", t) for t in types]`).

### Pattern 2: Arm-Time State Check + Confirmed/Unconfirmed Form Check (WAKE-03, D-07/D-08)

**What:** At arm time (already present in repo, watcher.py:137-146), check `GET /session/{id}` (done rule: `time.idle` set and `time.busy > time.created`) and `GET /session/{id}/form` (blocked rule: non-empty list) → exit 0 immediately on match. Tighten `_has_pending_form` (watcher.py:80-91, currently `except Exception: return False`): on form-check error, retry once or twice; if still erroring, the blocked result carries `form_confirmed: false` — never a silent "not blocked". In-stream `form.created`/`permission.asked` matches are confirmed (`form_confirmed: true`) by definition; the API-error case is what `form_confirmed: false` covers (D-08).

**Why:** done/blocked behave like STATE events — re-observable at any arm — so arming after the transition must still wake (issue #5); and fail-open must be *loud* (additive field), not silent (D-07).

### Pattern 3: Bounded-Loop State Machine (WAKE-05, D-02/D-05/D-06)

**What:** `loop_through_blocked` (per-call, default OFF) turns the watcher into a one-wake arc machine: listen → on blocked, wait for form resolution (`form.replied`/`form.cancelled`/`permission.replied` in-stream, or poll `GET /session/{id}/form` until empty as fallback) → resume listening for done → exit 0 at done, or exit 2 at the **single global** `--timeout-ms` deadline wherever the arc is, carrying arc state (`last_status`, `blocked_reached`) + `rearm: "drop"` (D-06). No intermediate wake; no separate loop-timeout knob.

**Skeleton:** see § Code Examples.

### Pattern 4: rearm/next_action Guard Mapping (WAKE-04, D-03)

**What:** Every wake payload and tool return carries `rearm` ∈ {`"re-arm-fresh"`, `"drop"`} + human `next_action` text. Recommended mapping (planner may adjust within the locked enum; mid-arc timeout is locked by D-06):

| Outcome | `rearm` | `next_action` (gist) |
|---------|---------|----------------------|
| matched `done` | `drop` | Session finished (outcome=…); do not re-arm; read result. |
| matched `blocked` (non-loop) | `re-arm-fresh` | Answer the pending form first (`list_pending_forms` → `answer_form`; verify first if `form_confirmed=false`), then re-arm. |
| timeout, mid-arc (loop) | `drop` | **Locked by D-06** — no auto re-arm; explicit re-judgment only. |
| timeout, non-loop | `drop` (recommended — prevents timeout-wake loops; PITFALLS.md suggested "judge", which D-03's two-value enum folds into drop + re-judge text) | Watch expired without reaching target; inspect session and decide explicitly. |
| error (exit 3) | `drop` (recommended) | Session unreachable; fix connectivity/ID first, then re-arm deliberately. |

`answer_form` ok-return → `next_action`: "form answered; re-arm the watch to catch done, or check `list_sessions` if completion expected" (`rearm: "re-arm-fresh"` guidance). Escalate-return → "escalated to user; do NOT auto-answer (AF-7); re-arm after the user decides".

### Anti-Patterns to Avoid
- **Phantom event types** — silently-dead or 400-rejected watchers; the live enum is the only catalog (re-dump per phase; never trust cached lists).
- **Comma-joined `types`** — hard 400 on v2.4.5 (verified). Repeated params only.
- **Future-only arming** — SSE has no replay; arm-time API check is mandatory (issue #5).
- **Fail-open silence** — `except Exception: return False` on the form check re-creates issue #5; use `form_confirmed: false`.
- **Blind re-arm on done** — wake loop; `rearm: "drop"` + `next_action` guard it (Pitfall 5).
- **Duplicate detached runtime** — the tool-spawned Popen copy (DEVNULL stdio) can never wake; it is process-counting confusion (Pitfall 4, production incident).
- **`session.idle`/`session.status` as completion** — deprecated/ephemeral respectively; never wake on them.
- **Resident daemon / `hermes chat` CLI injection** — AF-1/AF-2 (locked wake-delivery contract).
- **Multi-line or bloated wake JSON** — gateway concise mode truncates; essentials first, single line.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Authoritative event catalog | Hardcoded lists from memory/docs | Live `GET /openapi.json` enum + regression guard test | Catalog drifts (this phase: 101 types verified live; phantoms proven absent). |
| Wake delivery | Daemon, poller, webhook, CLI injection | Gateway `terminal(background=true, notify_on_complete=true)` | Locked contract (AF-1/AF-2); gateway owns turn-queueing and exactly-once wake. |
| SSE parsing | Custom HTTP/1.1 chunk parser | httpx `client.stream(...).iter_lines()` (existing `_iter_sse`) | Already handles chunked SSE; only comment-line/deadline handling needs fixing. |
| Auth/config resolution | New service.json reader | Existing `plugin/client.py build_client` + `plugin/config.py resolve_service` | Runtime secret read, wildcard-bind rewrite already correct; password never hardcoded/logged (project constraint). |
| Form answering | Auto-answer logic | Existing `answer_form` flow + human/orchestrator decision | AF-7: no auto-answering forms; escalation path exists. |
| ID validation | New sanitizers | Existing `_GENERIC_ID_RE` / `_validate_session_id` / `_validate_form_id` (WR-01 defense in depth) | Path-steering rejection already implemented; extend to new params only. |
| Multi-type event filtering | Client-side post-filter of full stream | Server-side `types` repeated-param filter | Full-stream subscription wastes bandwidth and re-introduces the sessionID-filter deadline bug; server filter is exact (verified delivery). |

**Key insight:** every hard part of this phase (event catalog, wake transport, auth, SSE transport) already has a verified existing solution; the phase's work is *correctness* (real types, wire format, deadline enforcement, arm-time check, payload contract), not new infrastructure.

## Live-Enum Findings (verified 2026-12-07 against opencode v2.4.5, 127.0.0.1:49374)

These are the authoritative facts WAKE-01 must encode. All from live probes this session (`/tmp/opencode-openapi.json` dump, curl probes A–G, 66-s stream observation).

1. **The enum has exactly 101 types** at `paths./api/event.get.parameters[name=types].schema.anyOf` — matching the milestone research count. [VERIFIED: live /openapi.json dump 2026-12-07]
2. **`types` parameter schema is `anyOf` of three branches** (verbatim structure): `[{"type":"string","enum":[…101 types…]}`, `{"type":"string","pattern":"^rpc\\.[\\s\\S]*?$"}`, `{"type":"array","items":{"anyOf":[enum, rpc-pattern]}}`. → Single type = plain string; **multiple types = array (repeated query params)**; `rpc.*` prefix also allowed. Comma-joined strings match no branch. [VERIFIED: live /openapi.json 2026-12-07]
3. **Comma-joined → HTTP 400**: `GET /api/event?types=a,b,c` returns `{"_tag":"InvalidRequestError","message":"Expected \"location.shutdown\" | …","kind":"Query"}`. Probed with the watcher's exact 12-type list, a real-types-only list, and a 3-type list — **all 400**. [VERIFIED: live probes A/B/C 2026-12-07]
4. **Repeated params → HTTP 200 stream**: `?types=session.execution.succeeded&types=session.execution.failed&types=session.execution.interrupted&types=form.created&types=permission.asked&types=session.status` opens the SSE stream; a subscribed `permission.asked` (5th of 6) was delivered live while no non-subscribed type appeared. [VERIFIED: live probes D/D2 + 66-s observation 2026-12-07] (All-value membership semantics: strong evidence; definitive confirmation = Wave-0 live test, Assumption A4.)
5. **Phantom types confirmed ABSENT from the 101-type enum**: `session.execution.done`, `session.execution.completed`, `session.execution.finished`, `session.execution.canceled`, `session.execution.cancelled`, `session.updated`, `question.created`, `question.asked`. Real done set: `session.execution.succeeded`, `session.execution.failed`, `session.execution.interrupted` (+ `session.execution.started`, not a completion). Real in-stream blocked: `form.created`, `permission.asked`. Loop-resolution: `form.replied`, `form.cancelled`, `permission.replied` — all present. `session.idle` present (deprecated); `session.status` present (payload `data.status` ∈ idle|retry|busy-shaped union — ephemeral). [VERIFIED: live enum dump 2026-12-07]
6. **Event envelope** (all V2Event schemas): `{id, created (epoch ms), metadata?, type, durable?{aggregateID,seq,version}, location?{directory}, data}`. `data.sessionID` is required on execution/form-resolution/permission events; `form.created` nests it: `data.form.sessionID` (`Form.Info_1` requires `id, sessionID, title, fields`). [VERIFIED: live /openapi.json schemas 2026-12-07]
7. **Outcome data**: `session.execution.succeeded` → `data:{sessionID}`; `session.execution.failed` → `data:{sessionID, error}` with `Session.StructuredError = {type, message, status?, response?{body}, retryAfterMs?}`; `session.execution.interrupted` → `data:{sessionID, reason}` with `reason ∈ ["user","shutdown","superseded","inactivity"]`. [VERIFIED: live /openapi.json 2026-12-07]
8. **Session state shape**: `GET /session/{id}` → `{data: Session.Info}`; `time = {created, updated (required); busy, idle, viewed, archived (OPTIONAL)}`; `outcome` optional enum `["succeeded","failed","interrupted"]`. The done rule (`time.idle` set AND `time.busy > time.created`) tolerates missing busy/idle via `.get` defaults — keep that tolerance. [VERIFIED: live /openapi.json 2026-12-07]
9. **Pending forms**: `GET /session/{id}/form` → `{data: [Form.Info]}`; non-empty list = blocked (confirmed). [VERIFIED: live /openapi.json 2026-12-07]
10. **Stream framing**: on connect the server always sends `data: {"id":"evt_…","type":"server.connected","data":{"stream":"<uuid>"}}` (no sessionID), then `: heartbeat` comment lines on a **15-second tick** (upstream source `Stream.tick("15 seconds")`; live-observed ~4-6 beats/66 s). Stream is volatile by contract: "a slow consumer overflows and fails the stream, and events during disconnection are missed" (upstream OpenAPI annotation). [VERIFIED: live observation 2026-12-07] + [CITED: github.com/anomalyco/opencode@dev packages/server/src/handlers/event.ts via Context7 /anomalyco/opencode]

## In-Repo Baseline (read this session; quoted for provenance)

- `TERMINAL_EVENTS` — [VERIFIED: plugin/watcher.py:34-43]:
  ```python
  TERMINAL_EVENTS = {
      "session.execution.succeeded": "done",
      "session.execution.done": "done",
      "session.execution.completed": "done",
      "session.execution.finished": "done",
      "session.execution.failed": "done",
      "session.execution.interrupted": "done",
      "session.execution.canceled": "done",
      "session.execution.cancelled": "done",
  }
  ```
  8 entries; **5 phantoms** (`done`, `completed`, `finished`, `canceled`, `cancelled` — absent from live enum). Real: `succeeded`, `failed`, `interrupted`.
- Constants — [VERIFIED: plugin/watcher.py:45-47]: `POLL_INTERVAL_S = 2.0`, `SSE_READ_TIMEOUT_S = 10.0`, `MAX_CONSECUTIVE_ERRORS = 15`.
- Exit codes — [VERIFIED: plugin/watcher.py:16-17]: "Exit codes: 0 = matched an ``until`` state, 2 = timeout, 3 = error (session not found / unreachable after retries)."
- Subscription list — [VERIFIED: plugin/watcher.py:132-133]: `types = list(TERMINAL_EVENTS) + ["session.status", "session.updated", "question.created", "question.asked"]` → 12 types, **7 phantoms** (`session.updated`, `question.created`, `question.asked` + the 5 execution phantoms); comma-joined at [VERIFIED: plugin/watcher.py:107]: `query = {"types": ",".join(types)} if types else {}` → **400 on v2.4.5** (§ Live-Enum Findings #3).
- Fail-open form check — [VERIFIED: plugin/watcher.py:80-91]: `_has_pending_form` ends with `except Exception:` / `return False` (WAKE-03 fix target).
- Arm-time check (exists in repo) — [VERIFIED: plugin/watcher.py:137-146]: initial `_session_payload` (unreachable → exit 3), then `matched = _check_api(client, session_id, until)` → `return 0, matched, "already in target state"`.
- Done rule — [VERIFIED: plugin/watcher.py:72-77]: `return bool(t.get("idle") and t.get("busy", 0) > t.get("created", 0))`; same rule in `tools._api_session_status` [VERIFIED: plugin/tools.py:614-615].
- Deadline/error-budget coupling — [VERIFIED: plugin/watcher.py:148-181]: `errors = 0` only on yielded events (l.151); deadline check `if time.monotonic() >= deadline: break` inside the yielded-event body (l.160-161), **after** the sessionID filter (l.152-154) — `server.connected` (no sessionID) never reaches it; comment-line heartbeats are skipped in `_iter_sse` (l.113: `if not line or line.startswith(":") or not line.startswith("data: "): continue`) and never yield.
- Wake stdout contract — [VERIFIED: plugin/watcher.py:193-195]: `print(json.dumps({"status": "matched" if code == 0 else "timeout" if code == 2 else "error", "matched": matched, "session_id": args.session_id, "until": until, "detail": detail}))`; CLI defaults [VERIFIED: plugin/watcher.py:186-189]: `--until` default `"done,blocked"`, `--timeout-ms` default `1800000`.
- Duplicate spawn — [VERIFIED: plugin/tools.py:503-505]: `proc = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)`; return includes [VERIFIED: plugin/tools.py:515-517]: `"handle": f"wait-{proc.pid}", "pid": proc.pid, "command": argv`; the docstring's documented flow (tools.py:398-401) already says to run `command` "as a background process with notify-on-complete (the Hermes gateway mechanism)" — the Popen copy is the redundant duplicate (Pitfall 4).
- Until vocabulary — [VERIFIED: plugin/tools.py:338-339]: `_WATCH_STATUSES = ("idle", "working", "blocked", "done", "unknown")`, `_WATCH_DEFAULT_STATUSES = ["done", "blocked"]`; timeout clamp [VERIFIED: plugin/tools.py:452]: `timeout_ms = max(1000, min(86400000, timeout_ms))`.
- `answer_form` returns (no `next_action` yet) — [VERIFIED: plugin/tools.py:186]: `{"status": "ok", "session_id": session_id, "form_id": form_id, "replied": True}`; escalate return l.175-181; error returns l.193-197 (detail truncated to 200 chars, l.190).
- `subscribe_events` comma-join (same bug, adjacent tool) — [VERIFIED: plugin/tools.py:224]: `query["types"] = ",".join(event_types)`.
- Schemas — [VERIFIED: plugin/schemas.py:101-112]: `WATCH_SESSION_SCHEMA` properties = `agent_name`, `session_id`, `watch_mode` (default `"opencode"`), `until` (default `["done", "blocked"]`), `timeout_ms` (default `1800000`); [VERIFIED: plugin/schemas.py:44-56]: `ANSWER_SCHEMA` properties = `session_id`, `form_id`, `answers`, `escalate`, `recommendation`, `reason`.
- Tool registry count — [VERIFIED: plugin/__init__.py, grep -c 2026-12-07]: **10** `ctx.register_tool` calls (health_check, list_sessions, list_pending_forms, answer_form, subscribe_events, launch_session, watch_session, close_session, oneshot_session, pilot_workflow). `delegate_new_session` exists in tools.py (l.1443) but is **NOT registered** → D-01's "11 to 12 tools" arithmetic does not match the observed registry (Assumption A1 / Open Question 1).
- Watcher CLI entry — [VERIFIED: plugin/tools.py:1476-1493]: `tools.py watch …` → `_watch_main()` → `watcher.main(sys.argv[2:])`; invoked by file path (not `-m`) so it works from any cwd.
- Test infra — [VERIFIED: tests/conftest.py:1-16 (repo-first plugin import + `fixture_service`), pytest.ini (markers `smoke` opt-in `HERMES_REAL_SMOKE=1`, `live`), tests/test_subscribe_events.py:7-33 (`_mock_stream`/`_frame` monkeypatch pattern), live opt-ins via env: `HERMES_OPENCODE_LIVE=1` (test_answer_form/test_client/test_forms/test_list_sessions/test_subscribe_events), `HERMES_PILOT_SMOKE=1` (test_pilot_workflow), `HERMES_REAL_SMOKE=1`+herdr (test_smoke_e2e, incl. the `FORM_PROMPT` pattern that forces an ask-user form live)]. **No `tests/test_watcher.py` exists yet** (Wave-0 gap).
- Repo-vs-installed drift — [VERIFIED: `diff -rq plugin/ ~/.hermes/plugins/hermes-opencode-bridge/ -x __pycache__`, 2026-12-07]: `README.md`, `tools.py`, `watcher.py` differ — repo is AHEAD (WR/IN review fixes present in repo, absent in install). Sync + reload + tool-count gate required before live tests (Pitfall 6).
- Config — [VERIFIED: .planning/config.json read 2026-12-07]: `workflow.nyquist_validation: true`, `commit_docs: true`, `workflow.research/plan_check/verifier: true`, `human_verify_mode: "end-of-phase"`. No top-level `security` key found → security enforcement treated as enabled (absent = enabled per researcher protocol).

## Gateway Wake Contract (verified via official Hermes docs)

[CITED: hermes-agent official docs via Context7 /nousresearch/hermes-agent — website/docs/developer-guide/gateway-internals.md, website/docs/user-guide/messaging/index.md, website/docs/reference/tools-reference.md]

- `terminal(background=true, notify_on_complete=true)` starts a gateway watcher that detects completion and **triggers a new agent turn** — this is the wake (WAKE-02's only channel).
- Verbosity `display.background_process_notifications` (config.yaml) / `HERMES_BACKGROUND_NOTIFICATIONS` (env): `concise` (**default**; "one line, failures append an output tail"), `all` (running updates + final raw output), `result` (final raw output only, regardless of exit code), `error` (final raw output only on non-zero exit), `off` (no watcher messages; completions no longer wake).
- If the process finishes **while the launching turn is still running**, the completion is queued as the agent's next turn and the one-line `concise` status arrives immediately; otherwise the finished process "starts a new agent turn and the agent reports the result itself".
- **Design consequence (WAKE-06/D-04):** under default `concise`, only one line + a failure tail is guaranteed → the wake JSON must be single-line with the essentials (status, matched, session_id, rearm) FIRST and enrichment additive after. Under `result` mode the full raw stdout is delivered. Milestone research recommends `HERMES_BACKGROUND_NOTIFICATIONS=result` (or `all`) for the bridge host so the full payload arrives — operational config note for docs.
- The `terminal` tool also supports `heartbeat=N` (min 60 s) periodic output notifications for long bounded jobs — **not needed** here (wake-on-exit is the contract); do not conflate with the SSE `: heartbeat`.
- **Operational rule:** the gateway background-terminal process timeout must be ≥ watcher `--timeout-ms` + margin, or the wake arrives as killed/error instead of the watcher's own exit-2 payload. Docs must state this (WAKE-02/WAKE-03 doc criteria).

## Common Pitfalls

### Pitfall 1: Phantom event types are now *rejected*, not just dead (WAKE-01 — upgraded severity)
**What goes wrong:** The watcher's 12-type comma-joined subscription gets HTTP 400 `InvalidRequestError` on v2.4.5 → SSE never opens → `raise_for_status` exception each cycle → `errors` climbs to 15 with no yield to reset it → exit 3 "OpenCode event stream unreachable" after ~30-50 s, regardless of `timeout_ms`. Only the API fallback works during that window.
**Why it happens:** Strict server-side enum validation of `types` (schema branch 1 = single string enum; comma-joined strings match nothing) + 7 phantom entries in the repo's list.
**How to avoid:** WAKE-01 real-type table + repeated-param wire format; live-enum regression test (fixture + opt-in probe).
**Warning signs:** Any wake with `detail` containing "OpenCode event stream unreachable" shortly after arming; `curl -w "%{http_code}"` probes returning 400 on `/api/event?types=…`.
[VERIFIED: live probes A/B/C 2026-12-07 + plugin/watcher.py:107,132-133,170-173]

### Pitfall 2: Quiet-stream deadline/error-budget coupling vs the 15-s heartbeat
**What goes wrong:** With real types but `SSE_READ_TIMEOUT_S = 10.0` < 15-s heartbeat: every quiet window > 10 s raises `ReadTimeout` → reconnect → `server.connected` resets `errors` → repeat every ~12 s forever (churn); meanwhile the deadline check (inside the yielded-event body, after the sessionID filter) never runs on a quiet stream → `timeout_ms` can be ignored on idle sessions. With comment-line heartbeats skipped in `_iter_sse`, liveness never reaches the budget logic at all.
**Why it happens:** PITFALLS.md pitfall 3, now with the heartbeat cadence **verified at 15 s** (was UNVERIFIED in milestone research): deadline + error reset only advance on yielded, session-matched events.
**How to avoid:** (a) `SSE_READ_TIMEOUT_S` > 15 × ~1.5 → recommend 25.0; (b) enforce the deadline on the exception path and per quiet cycle (restructure `run()` so the `while` condition or a per-line check sees monotonic time regardless of yields); (c) treat `server.connected` + `: heartbeat` as liveness (do not count toward `errors`); (d) offline tests with a silent fake stream and a heartbeats-only fake stream.
**Warning signs:** watcher process age > `timeout_ms` on an idle session; reconnect churn in logs; exit 3 on quiet sessions.
[VERIFIED: plugin/watcher.py:46,113,148-181 + live observation 2026-12-07] + [CITED: github.com/anomalyco/opencode@dev packages/server/src/handlers/event.ts (`Stream.tick("15 seconds")`) via Context7] + [CITED: .planning/research/PITFALLS.md § Pitfall 3]

### Pitfall 3: Duplicate arm runtime — the tool-spawned copy can never wake
**What goes wrong:** `watch_session` Popen-spawns a detached waiter (DEVNULL stdio, `start_new_session=True`) AND returns `command` for the gateway to run with notify-on-complete. Only the gateway-owned copy wakes; the spawned copy is invisible, unkillable-by-gateway, and piles up. Production incident 2026-12-06: "doublon détaché tué; seul waiter restant proc_222ba01c8fc3 (PID 756084)". v1.1 amplifies this (more arms per session: loop mode, re-arm hints) **before** the Phase-10 registry exists.
**How to avoid:** WAKE-02 fix — remove the Popen spawn in opencode mode; return `command` + `wake_requires` ("run via `terminal(background=true, notify_on_complete=true)`"); planner adjusts the `handle`/`pid` return semantics + schema description. Keep herdr mode (`herdr agent wait`) as-is (legacy, out of the WAKE-02 opencode path).
**Warning signs:** two watcher processes for one watch; `ps` showing `tools.py watch` PPID≠gateway; incident notes mentioning manual kills.
[CITED: .planning/research/PITFALLS.md § Pitfall 4] + [VERIFIED: plugin/tools.py:398-401,503-505,515-521]

### Pitfall 4: Future-only arming + fail-open form check (issue #5 regression risk)
**What goes wrong:** Arming after the transition waits forever for an event that already happened (SSE is volatile, no replay; `form.created`/`permission.asked` are ephemeral). The repo already has the arm-time check (watcher.py:137-146) but the **installed copy lacks it** (drift, Pitfall 6) — and `_has_pending_form`'s `except Exception: return False` can silently report "not blocked" when the form endpoint errors, re-creating issue #5 through the fallback path.
**How to avoid:** WAKE-03: keep the arm-time check; tighten fail-open to retry-then-`form_confirmed: false` (D-07); regression tests for already-done and already-blocked-with-pending-form; docs state the native-waiter-only re-arm rule (never an ad-hoc SSE script — the issue #5 repro was exactly that).
**Warning signs:** watcher armed on a finished session that never wakes; blocked wakes with no pending form found by `list_pending_forms`.
[CITED: .planning/research/PITFALLS.md § Pitfall 2 / issue #5 repro] + [VERIFIED: plugin/watcher.py:80-91,137-146]

### Pitfall 5: Blind re-arm on done → wake loop
**What goes wrong:** With arm-time checking, re-arming a done session re-fires immediately → wake → supervisor re-arms → … (opencharly-measured stall loop). LLM supervisors default to the safe-looking action (re-arm).
**How to avoid:** WAKE-04: `rearm` enum (D-03) + `next_action` on every wake and tool return; regression test: re-arm on done → exactly one immediate wake whose payload says `rearm: "drop"`. Phase 10's registry makes it structural; until then the hint IS the enforcement.
**Warning signs:** wake payload without `rearm`; supervisor turn logs showing re-arm after a done wake.
[CITED: .planning/research/PITFALLS.md § Pitfall 5]

### Pitfall 6: Repo-vs-installed drift (still true today)
**What goes wrong:** Live tests against `~/.hermes/plugins/hermes-opencode-bridge/` exercise the OLD code (no arm-time check, phantom types, fail-open) while the repo is fixed → false confidence or false failures. Verified 2026-12-07: `tools.py`, `watcher.py`, `README.md` differ (repo ahead).
**How to avoid:** Phase-gate sequence: sync repo→install → `diff -r` clean (excluding `__pycache__`) → gateway/plugin reload → tool-count gate → then live tests.
**Warning signs:** live behavior not matching repo code; `diff -rq` noise in gate checks.
[VERIFIED: diff -rq 2026-12-07] + [CITED: .planning/research/PITFALLS.md § drift]

### Pitfall 7 (adjacent): `subscribe_events` has the same comma-join 400 bug
**What goes wrong:** `tools.py:224` `query["types"] = ",".join(event_types)` → any `event_types` filter on v2.4.5 returns HTTP error → tool returns `{"status":"error",…}`. Not a WAKE requirement, but same root cause and a one-line fix (repeated params); leaving it known-broken invites drift complaints.
**Recommendation:** planner decides whether to fold the one-line fix into Phase 9 (additive, no contract change) — flagged, not mandated.
[VERIFIED: plugin/tools.py:218-224 + live probe A/B 2026-12-07]

## Code Examples

### 1. Repeated-param `types` wire format (the WAKE-01 fix)

```python
# Live-verified 2026-12-07 against opencode v2.4.5:
#   comma-joined "types=a,b"      -> HTTP 400 InvalidRequestError (kind=Query)
#   repeated  "types=a&types=b"   -> HTTP 200, stream opens, subscribed types delivered
# Schema: types anyOf [ string-enum(101) | string ^rpc\. | ARRAY of (enum|rpc) ]
DONE_EVENTS = {
    "session.execution.succeeded": "done",
    "session.execution.failed": "done",
    "session.execution.interrupted": "done",
}
BLOCKED_EVENTS = {
    "form.created": "blocked",        # sessionID nested: data.form.sessionID
    "permission.asked": "blocked",    # sessionID: data.sessionID
}
RESOLUTION_EVENTS = {"form.replied", "form.cancelled", "permission.replied"}  # loop mode only

types = sorted(set(DONE_EVENTS) | set(BLOCKED_EVENTS)
               | (RESOLUTION_EVENTS if loop_through_blocked else set()))
query = [("types", t) for t in types]   # httpx serializes lists as repeated keys
with client.stream("GET", "/event", params=query,
                   timeout=httpx.Timeout(connect=5.0, read=25.0, write=None, pool=5.0)) as resp:
    ...
```
Note: `form.created` carries the session id at `data.form.sessionID` (not `data.sessionID`) — the sessionID filter must special-case it. [VERIFIED: live /openapi.json Form.Info_1 schema 2026-12-07]

### 2. Wake payload skeleton (single line, essentials first; WAKE-06/D-03/D-04/D-07)

```json
{"status":"done","matched":"done","session_id":"ses_abc123","until":["done","blocked"],"detail":"event session.execution.succeeded","fired_event":"session.execution.succeeded","outcome":"succeeded","form_confirmed":true,"rearm":"drop","next_action":"Session finished (outcome=succeeded). Do not re-arm; read the result via list_sessions or session messages."}
```
Mid-arc timeout (D-06; `last_status`/`blocked_reached` names are proposed — beyond contractual vocabulary = discretion):
```json
{"status":"timeout","matched":null,"session_id":"ses_abc123","until":["done"],"detail":"global timeout mid-arc","fired_event":null,"last_status":"blocked","blocked_reached":true,"outcome":null,"form_confirmed":true,"rearm":"drop","next_action":"Watch expired (global budget) after the session reached blocked; no done seen. Do not auto re-arm — inspect the session and decide explicitly."}
```
Rules: one line (no raw `\n` in any field — sanitize/truncate `detail`); contractual fields always present: `status`, `matched`, `session_id`, `until`, `detail`, `fired_event`, `outcome`, `form_confirmed`, `rearm`, `next_action`; additive enrichment after them. `status` vocabulary per D-07: `done|blocked|timeout|error` (see Open Question 2 — current code prints `matched|timeout|error` + separate `matched` field).

### 3. Loop-mode state machine (WAKE-05; D-02/D-05/D-06)

```python
# Proposed shape for watcher.run(..., loop_through_blocked=False)
deadline = time.monotonic() + max(timeout_ms, 1) / 1000.0   # ONE global budget (D-05)
arc = {"blocked_reached": False, "last_status": None}
# arm-time check first (WAKE-03) — already-done/blocked -> exit 0 immediately
while time.monotonic() < deadline:            # deadline enforced EVERY outer cycle,
    for ev in iter_events(types, deadline):   # incl. quiet-stream/exception paths:
        #   iter_events checks monotonic deadline per line AND on ReadTimeout,
        #   treats server.connected + ": heartbeat" as liveness (no error count)
        if ev.sessionID != session_id: continue
        if ev.type in DONE_EVENTS:   return 0, "done", payload(fired_event=ev.type, rearm="drop")
        if ev.type in BLOCKED_EVENTS and not loop_through_blocked:
            arc.update(blocked_reached=True, last_status="blocked")
            return 0, "blocked", payload(fired_event=ev.type, rearm="re-arm-fresh",
                                         next_action="answer form first, then re-arm")
        if ev.type in BLOCKED_EVENTS:                      # loop mode:
            arc.update(blocked_reached=True, last_status="blocked")
            wait_for_resolution(session_id, deadline)     # form.replied/cancelled or
                                                          # permission.replied in-stream,
            arc["last_status"] = "working"                # or poll GET /session/{id}/form
                                                          # until empty (D-08 fallback).
                                                          # NO wake emitted here (D-1).
            continue                                     # keep listening for done
        if time.monotonic() >= deadline: break
# global deadline hit anywhere in the arc (D-06):
return 2, None, payload(status="timeout", arc_state=arc, rearm="drop")
```

### 4. Offline fake-SSE test pattern (existing infra, tests/test_subscribe_events.py:7-33)

```python
# monkeypatch the client builder; feed canned SSE lines — no live server needed
class FakeResp:
    def raise_for_status(self): pass
    def iter_lines(self): yield from lines
class FakeStream:
    def __enter__(self): return FakeResp()
    def __exit__(self, *a): return False
class FakeClient:
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def stream(self, method, path, params=None, timeout=None):
        self.last_params = params          # assert repeated-param format here
        return FakeStream()
monkeypatch.setattr(watcher._client, "build_client", lambda **kw: FakeClient())

def frame(session_id, etype, **data):      # envelope shape live-verified 2026-12-07
    return "data: " + json.dumps({"id": "ev1", "created": 1, "type": etype,
                                  "data": {"sessionID": session_id, **data}})
# quiet-stream tests: yield ": heartbeat\n\n" only, never a data event,
# and assert run() still exits 2 at the deadline (Pitfall 2 regression).
```

### 5. Live-enum regression probe (WAKE-01 drift guard, opt-in)

```bash
# Password read from the state file at runtime — NEVER hardcoded/logged (project constraint)
PW=$(python3 -c "import json;print(json.load(open('$HOME/.local/state/opencode/service.json'))['password'])")
curl -s -u "opencode:$PW" http://127.0.0.1:49374/openapi.json | python3 -c '
import json, sys
spec = json.load(sys.stdin)
p = [x for x in spec["paths"]["/api/event"]["get"]["parameters"] if x["name"] == "types"][0]
enum = next(a["enum"] for a in p["schema"]["anyOf"] if a.get("type") == "string" and "enum" in a)
assert len(enum) == 101, f"enum drift: {len(enum)} types (was 101 on 2026-12-07)"
for t in ("session.execution.succeeded", "session.execution.failed",
          "session.execution.interrupted", "form.created", "permission.asked"):
    assert t in enum, f"required type vanished: {t}"
print("live enum OK:", len(enum), "types")'
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Phantom event types trusted from docs/memory (`session.execution.done` etc.) | Live `/openapi.json` enum is the only catalog (101 types, v2.4.5); regression guard per phase | verified 2026-12-07 | WAKE-01 table; drift guard test. |
| Comma-joined `types` query param | Repeated query params (array branch); server strictly validates → 400 otherwise | strict validation observed live 2026-12-07 (v2.4.5) | Wire-format fix in `_iter_sse` + `subscribe_events`; without it SSE is dead. |
| Heartbeat cadence "UNVERIFIED ~15 s" (milestone research) | 15-s `: heartbeat` tick — upstream source `Stream.tick("15 seconds")` + live observation | resolved 2026-12-07 | `SSE_READ_TIMEOUT_S` must exceed 15 s (recommend 25 s). |
| Future-only arming (ad-hoc SSE scripts) | Native-waiter-only + contractual arm-time state check (issue #5) | Gitea issue #5, 2026-12-06 | WAKE-03; docs rule. |
| Supervisor-judgment re-arm | Machine-readable `rearm` enum + `next_action` (STATE-vs-DELTA lesson, opencharly) | milestone research 2026-12-06 | WAKE-04; wake-loop guard. |
| Tool-spawned detached waiter + gateway copy (duplicate) | Single wake-capable runtime = gateway background terminal | incident 2026-12-06 | WAKE-02; spawn removal. |

**Deprecated/outdated:** `session.idle` (deprecated upstream; never completion), `session.status` (ephemeral busy/idle/retry; never completion), comma-joined types (rejected), `hermes chat -s` CLI injection for wakes (AF-2; `-s` is `--skills` — dual-runner collision).

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | Tool-count baseline: D-01 says `cancel_watch` takes the plugin "from 11 to 12 tools", but the registry holds **10** registered tools (`delegate_new_session` exists in tools.py:1443 but is unregistered). The "11" may assume a registration this phase or Phase 10 must add, or the CONTEXT count is off by one. | User Constraints (D-01), In-Repo Baseline | Phase-12 tool-count gate misalignment; planner should confirm the intended baseline before Phase 10. |
| A2 | D-07 "the status enum stays stable (`done\|blocked\|timeout\|error`)" is read as: unify the wake `status` field to `done|blocked|timeout|error`. Current code prints `status ∈ matched|timeout|error` + separate `matched` field (watcher.py:193-195). | Code Examples §2, Open Questions | Payload-contract ambiguity; either reading satisfies D-07's literal enum if `matched` carries done/blocked — planner picks one and documents it. |
| A3 | rearm mapping for **non-loop** timeout and error exits is not locked by any decision (D-06 locks mid-arc only). Research recommends `drop` + re-judge `next_action` text for both. | Pattern 4 | A wrong mapping could permit timeout-wake loops (mitigated by next_action text either way). |
| A4 | Repeated-param array filtering delivers **all** listed types (not first/last-only). Evidence: live delivery of the 5th-of-6 subscribed type with no extras; schema array branch; handler passes `ctx.query.types` to `feed.subscribe`. The `EventFeed.subscribe` implementation itself was not source-read. | Live-Enum Findings #4 | If filtering were narrower, blocked detection could silently miss types — Wave-0 live test (subscribe 2 types, generate an inert `session.created`) settles it definitively. |
| A5 | Gateway host runs `HERMES_BACKGROUND_NOTIFICATIONS=result` (or `all`) so full watcher stdout reaches the wake turn; default `concise` guarantees only one line + failure tail. | Gateway Wake Contract | Under `concise` only, enrichment after the first line may be truncated → essentials-first ordering is mandatory regardless (already designed in). |

## Open Questions

1. **Tool-count baseline (A1):** Is `delegate_new_session` expected to be registered before Phase 10 (making 11→12 correct), or is D-01's count aspirational? Planner to confirm with the user/orchestrator; does not block Phase 9 implementation (D-01 only forbids ADDING a tool).
2. **Wake `status` vocabulary (A2):** Unify to `done|blocked|timeout|error` (D-07 literal) or keep `matched|timeout|error` + `matched`? Consumer is the LLM agent (no programmatic parser) → unification is low-risk. Recommendation: unify; keep `matched` as an additive alias for backward compat with existing docs.
3. **rearm for non-loop timeout/error (A3):** Confirm recommended `drop` + re-judge text, or prefer `re-arm-fresh` for timeout when the session is confirmed still-working (payload would need an extra state field — discretion).
4. **Fold the `subscribe_events` comma-join fix (Pitfall 7) into Phase 9?** One-line additive fix, same root cause; not a WAKE requirement. Recommendation: yes, with a test.
5. **`watch_session` return shape after spawn removal (Pitfall 3):** `handle`/`pid` semantics change (no spawned process). Options: `handle` = synthetic arm id, `pid` = null, plus `wake_requires` string; update `WATCH_SESSION_SCHEMA` description + README. Planner decides exact shape.
6. **Wave-0 definitive multi-type filter probe (A4):** executor runs the inert `session.created` delivery test on the live server during test authoring.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| OpenCode server (live) | WAKE-01 enum guard, WAKE-03 live regressions, all live tests | ✓ | v2.4.5 @ `http://127.0.0.1:49374` (state file `~/.local/state/opencode/service.json`, pid 140053; Basic auth user `opencode`, password from state file at runtime) | — |
| OpenCode CLI | version checks / manual probes | ✓ | v2.4.5 (`/root/.opencode/bin/opencode`, compiled ELF) | — |
| Python | plugin runtime, tests | ✓ | 3.12.3 (project floor 3.11+) | — |
| pytest | test suite | ✓ | 9.0.3 | — |
| httpx | SSE/REST client | ✓ | 0.28.1 | — |
| pydantic | schema models | ✓ | 2.13.4 | — |
| herdr | launch/oneshot flows (NOT the watcher) | ✓ | 0.9.5 | — |
| Hermes gateway | wake delivery (notify-on-complete) | ✓ | host environment (this agent runs inside it) | executor can simulate via `terminal(background=true, notify_on_complete=true)` |

**Missing dependencies with no fallback:** none.
**Missing dependencies with fallback:** none.
**Note:** plugin connection resolution order is `HERMES_OPENCODE_PORT` env → state-file url (wildcard `0.0.0.0` rewritten to `127.0.0.1`) → `~/.config/opencode/service.json` fallback (`DEFAULT_PORT=4096`) [VERIFIED: plugin/config.py, milestone research read 2026-12-06]. A second server instance answers on `100.144.94.151:4096` (tailscale); `127.0.0.1:4096` refuses connections — live tests must target the state-file port (49374), not the legacy default.

## Validation Architecture

> `workflow.nyquist_validation: true` [VERIFIED: .planning/config.json read 2026-12-07] — section required.

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest 9.0.3 (installed) |
| Config file | `pytest.ini` (markers: `smoke` opt-in `HERMES_REAL_SMOKE=1`; `live`) — exists |
| Quick run command | `python3 -m pytest tests/test_watcher.py -x` (offline, < 30 s) |
| Full suite command | `python3 -m pytest tests/ -x` (offline default; live tests skip without env opt-in) |
| Live opt-in | `HERMES_OPENCODE_LIVE=1 python3 -m pytest tests/test_watcher.py -x` (established pattern: test_answer_form/test_client/test_forms/test_list_sessions/test_subscribe_events) |
| Conftest | `tests/conftest.py` — repo-first plugin import (`plugin/` preferred over installed copy) + `fixture_service` tmp service.json |

### Phase Requirements → Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| WAKE-01 | Type table contains only live-enum types; no phantoms; `session.idle`/`session.status` never completion | unit (offline) | `pytest tests/test_watcher.py::test_event_table_no_phantoms -x` | ❌ Wave 0 (`tests/test_watcher.py` new) |
| WAKE-01 | `types` sent as repeated params, not comma-joined | unit (offline, assert `FakeClient.last_params`) | `pytest tests/test_watcher.py::test_wire_format_repeated_params -x` | ❌ Wave 0 |
| WAKE-01 | Live enum ⊇ watcher table; done/blocked sets match catalog (drift guard vs REAL installation) | live (opt-in) | `HERMES_OPENCODE_LIVE=1 pytest tests/test_watcher.py::test_live_enum_contains_table -x` | ❌ Wave 0 |
| WAKE-02 | Exit-code → payload matrix: 0/2/3 each emit exactly one single-line JSON wake; payload parses; essentials first | unit (offline) | `pytest tests/test_watcher.py::test_exit_payload_matrix -x` | ❌ Wave 0 |
| WAKE-02 | Gateway pairing (notify-on-complete, timeout ≥ watcher+margin) documented; no daemon/CLI-injection path | doc review + live smoke | manual gate + `HERMES_REAL_SMOKE=1 pytest tests/test_smoke_e2e.py` (extended) | ⚠️ docs task; smoke exists |
| WAKE-03 | Arm on already-done → immediate exit 0 matched done | unit + live | `pytest tests/test_watcher.py::test_arm_already_done_exits_0 -x` | ❌ Wave 0 |
| WAKE-03 | Arm on already-blocked (pending form) → immediate exit 0 blocked, `form_confirmed: true` | unit + live | `pytest tests/test_watcher.py::test_arm_already_blocked_exits_0 -x` | ❌ Wave 0 |
| WAKE-03 | Form-check API error → `form_confirmed: false`, never silent "not blocked" | unit (offline, fake client raises) | `pytest tests/test_watcher.py::test_form_check_error_unconfirmed -x` | ❌ Wave 0 |
| WAKE-04 | `watch_session` + `answer_form` returns carry `next_action`; done wake carries `rearm: "drop"`; re-arm-on-done regression = exactly one immediate drop-wake | unit (offline) | `pytest tests/test_watcher.py::test_rearm_guidance -x` | ❌ Wave 0 |
| WAKE-05 | Loop arc busy→blocked→resolved→done = ONE exit-0 wake at done; default OFF unchanged | unit (offline fake stream) | `pytest tests/test_watcher.py::test_loop_one_wake_arc -x` | ❌ Wave 0 |
| WAKE-05 | Mid-arc global timeout → exit 2 + arc state + `rearm: "drop"` (D-06) | unit (offline) | `pytest tests/test_watcher.py::test_loop_midarc_timeout_drop -x` | ❌ Wave 0 |
| WAKE-06 | Payload has `fired_event` + snapshot fields; single line; no raw newlines; additive enrichment order | unit (offline) | `pytest tests/test_watcher.py::test_payload_contract -x` | ❌ Wave 0 |
| (P2) | Quiet stream (heartbeats only / silent) honors deadline; no exit-3 churn; error budget decoupled from liveness | unit (offline fake streams) | `pytest tests/test_watcher.py::test_quiet_stream_deadline -x` | ❌ Wave 0 |

### Sampling Rate
- **Per task commit:** `python3 -m pytest tests/test_watcher.py -x` (offline quick)
- **Per wave merge:** `python3 -m pytest tests/ -x` (full offline suite green)
- **Phase gate:** offline suite green + live enum guard + live arm-time regressions (`HERMES_OPENCODE_LIVE=1`) + repo→install sync with `diff -rq` clean + plugin reload + tool-count gate (baseline per Open Question 1) — then `/gsd-verify-work`.

### Wave 0 Gaps
- [ ] `tests/test_watcher.py` — NEW file; covers WAKE-01..06 + Pitfall-2 regressions (map above).
- [ ] `tests/fixtures/opencode_event_types_v2.4.5.json` (proposed) — frozen 101-type enum snapshot for the offline drift guard; live probe test remains the real-installation guard per PROJECT.md.
- [ ] No framework installs needed (pytest 9.0.3 present).
- [ ] Live-test env contract: `HERMES_OPENCODE_LIVE=1` + state-file server on 49374 (NOT legacy 4096 default — see Environment note).

## Security Domain

> No explicit `security` config key found in `.planning/config.json` → enforcement treated as enabled (absent = enabled). ASVS level per milestone context: L1; block-on high.

### Applicable ASVS Categories
| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V1 Application Security Config/Testing | yes | Offline+live test gates; tool-count gate; install-sync `diff -r` gate (Pitfall 6). |
| V2 Authentication | no change | Existing Basic auth from state file at runtime; password never hardcoded/logged (project constraint, reaffirmed in live-probe commands above). |
| V3 Session Management | no | OpenCode sessions are the watched objects, not an app auth session. |
| V4 Access Control | yes | Wake payload must never carry credentials; `detail` fields bounded/truncated (existing pattern: answer_form truncates response text to 200 chars, tools.py:190). |
| V5 Input Validation | yes | Existing id regex validators (`_GENERIC_ID_RE` = `^[A-Za-z0-9_-]+$`, watcher.py:52; `_validate_session_id`/`_validate_form_id`); `until` vocabulary validation (tools.py:442-446); NEW: `loop_through_blocked` bool coercion; `types` whitelist is now server-enforced (400) — client regression guard keeps the table honest (WAKE-01); single-line JSON sanitization (no raw newlines in `detail`/`outcome`/`next_action`). |
| V6 Cryptography | no | No crypto surface. |
| V9 Communications | no change | SSE + Basic auth over localhost/state-file config; unchanged. |
| V14 Config & Build Integrity | yes | service.json resolution order (env → state file → fallback); wildcard-bind rewrite to 127.0.0.1; repo→install sync integrity gate. |

### Known Threat Patterns for This Stack
| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Phantom/typo-squatted event types → silently-dead watcher | Tampering (silent failure) | Live-enum regression guard (fixture + opt-in probe), WAKE-01. |
| Untrusted SSE data (huge/malformed JSON, newline injection) | DoS / payload bloat / transcript injection | Existing parse guards (`json.loads` try/except, isinstance checks); NEW: bounded `detail`, single-line enforcement, truncate enrichment. |
| Duplicate detached runtimes → process confusion, unkillable zombies | Repudiation | Single wake-capable runtime (Pitfall 3 fix); Phase-10 registry makes it structural. |
| Timeout bypass on quiet streams → zombie waiters | DoS | Deadline enforced per cycle incl. exception path (Pitfall 2 fix). |
| Credential leakage via logs/wake payloads | Information Disclosure | Runtime state-file read only; no password logging; payload excludes auth material. |
| Server-derived text steering the supervisor (e.g., form title echoed into `next_action`) | Prompt injection | `next_action`/`rearm` are plugin-authored constants per outcome; server-derived content stays in bounded `detail` only. |

## Sources

### Primary (HIGH confidence — verified this session)
- Live OpenCode v2.4.5 server @ `127.0.0.1:49374` (state file `~/.local/state/opencode/service.json`): `/openapi.json` dump (166 paths; 101-type `types` enum; V2Event schemas; `Session.Info` time/outcome; form endpoints), probes A–G (400 on comma-join; 200 + delivery on repeated params), 66-s SSE observation (`server.connected`, `: heartbeat` ~15 s, real `permission.asked` payloads with `data.sessionID` + `location.directory`).
- `plugin/watcher.py` (full read), `plugin/tools.py` (ranges 161-270, 336-345, 390-524, 602-619, 1475-1493), `plugin/schemas.py` (40-129), `plugin/__init__.py` (registration count), `tests/conftest.py`, `pytest.ini`, `tests/test_subscribe_events.py`, `tests/test_smoke_e2e.py` (FORM_PROMPT pattern), `.planning/config.json`, `.planning/REQUIREMENTS.md:33-46`, `.planning/ROADMAP.md` (Phase 9), `.planning/phases/09-event-watch-wake/09-CONTEXT.md` (full), `diff -rq plugin/ ~/.hermes/plugins/hermes-opencode-bridge/`.

### Secondary (MEDIUM confidence — official docs via Context7 / in-repo research)
- Context7 `/anomalyco/opencode`: `packages/server/src/handlers/event.ts` (handler source: `feed.subscribe(ctx.query.types)`, `server.connected` framing, `Stream.tick("15 seconds")` heartbeat, volatile-by-contract annotation); `packages/protocol/src/groups/event.ts`; client docs (`types` as `string[]`, `server.connected` always included).
- Context7 `/nousresearch/hermes-agent`: `website/docs/developer-guide/gateway-internals.md`, `website/docs/user-guide/messaging/index.md`, `website/docs/reference/tools-reference.md` (notify_on_complete wake semantics; concise/all/result/error/off modes; turn-queueing nuance; terminal heartbeat=N).
- `.planning/research/{SUMMARY,STACK,FEATURES,ARCHITECTURE,PITFALLS}.md` (milestone research 2026-12-06): pitfalls 1-6 + drift + issue #5 repro + production incident 2026-12-06; D-1..D-6 feature rationale. (Grep/read this session; narrative claims cited, discrete values re-verified against source files above.)
- `.planning/todos/pending/2026-12-06-watch-session-initial-state-wake-gitea-issue-5.md` (issue #5 acceptance criteria — via CONTEXT.md folded-todo mapping).

### Tertiary (LOW confidence — flagged for validation)
- None. All Phase-9-critical claims are primary-verified or official-doc-cited. Assumption A4 (array-filter semantics) is the only inferred behavioral claim → Wave-0 live test.

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — zero new packages; installed versions probed live.
- Architecture: HIGH — wake contract from official gateway docs; event catalog + wire format + payload schemas from live server probes; patterns cross-checked against milestone research.
- Pitfalls: HIGH — every pitfall re-verified against source files and/or live probes this session; heartbeat cadence upgraded from UNVERIFIED (milestone research) to verified 15 s.

**Research date:** 2026-12-07
**Valid until:** 2027-01-07 (30 days — stable APIs) — BUT re-dump the live enum at every phase start (milestone rule: never trust cached event lists); the 400-validation behavior is version-specific (observed on v2.4.5).
