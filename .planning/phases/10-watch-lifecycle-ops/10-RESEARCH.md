# Phase 10: Watch Lifecycle Ops - Research

**Researched:** 2026-12-08
**Domain:** Watch lifecycle operations for the Hermes↔OpenCode bridge — registry/cursor/takeover (WAKE-07/08), durable replay catch-up (WAKE-09), session-tree watching (WAKE-10), liveness/stale signal (WAKE-11), answerable permission gates (GATE-01)
**Confidence:** HIGH for the in-repo baseline and live-route contracts (probed against the running service 2026-12-08); MEDIUM for log-replay store behavior and the safe-class permission matcher (flagged in Assumptions Log)

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions (verbatim — 10-CONTEXT.md `## Implementation Decisions`)

- **D-01:** Tree-watch gets its own requirement ID **WAKE-10** (new, added to REQUIREMENTS.md); liveness gets **WAKE-11** (new). Phase 10 requirements = WAKE-07, WAKE-08, WAKE-09, WAKE-10, WAKE-11, GATE-01. — **Reversibility:** costly — requirement IDs are the traceability anchors: PLAN frontmatter, the REQUIREMENTS traceability table, and verifier cross-references all cite them; renaming post-planning breaks ID accounting.
- **D-02:** Tool-count wording corrected to measured truth: the registry holds **10 tools today** (repo AND installed: answer_form, close_session, health_check, launch_session, list_pending_forms, list_sessions, oneshot_session, pilot_workflow, subscribe_events, watch_session); Phase 10 ships **12** (10 + `cancel_watch` + `list_watches`). The earlier "11 → 12" wording (ROADMAP criterion 3; 09-CONTEXT D-01) was off-by-one against the measured registry. The Phase 12 tool-count gate must expect **12**. — **Reversibility:** one-way — tool count is a published contract (09-CONTEXT D-01); the Phase 12 verification gate and the README document it; a wrong count propagates into live gates.
- **D-03:** No desktop "Watchers" pane in Phase 10 (PO Q2): the registry plus the `list_watches` tool is the deliverable; the pane can be added later with no schema change (it would only read `list_watches`).

#### Tree watch (WAKE-10)
- **D-04:** The watch covers the **full recursive descendant tree** via parentID chains (PO: "l'ARBRE"), not just direct children: resolve children at arm time, listen to their events (the same real-event enum as WAKE-01 — no phantom types), and sweep both forms AND permissions on every tree member at arm time. **Prototype exists (E-20, commit `827d5b1`):** `scripts/session_tree.jq` (parentID closure resolver, 12 levels, root excluded, missing `time.updated` = fresh) + `scripts/form_sweep.sh <root_session_id> [interval_s] [max_hours]` (scoped sweep CLI, JSON output) + `tests/test_session_tree_jq.py` — Phase 10 productizes these into `watcher.py`; do not re-invent tree traversal.
- **D-05:** The children-resolution route must be **live-verified against the running service before planning success criteria** (same constraint as the WAKE-09 event-log route): no criterion on a route never called. Fallback if no working children route exists: a session-list scan (`GET /api/session` carries parentID per session — researcher verifies); any degradation is stated in the payload, never silent.
- **D-06:** Field evidence (2026-12-08, MAIN-COURANTE E-14): `GET /api/session/<orchestrator>/form` = `[]` and `/permission` = `[]` while a question was displayed in the TUI; the form `frm_2548b08ee0016MlQZkMpkbi0aj` lived on child session `ses_dab7cdc71ffeofVhJlbTKvRTUi`. A watch rooted only at the orchestrator misses every mid-wave question.

#### Liveness / stale (WAKE-11)
- **D-07:** `--until stale` with `--stale-after-ms`, **default 30 min** (PO decision; aligned with the Phase 9 `--timeout-ms` 30-min default), computed from **`time.updated` age** — not from event arrival. A frozen run wakes the pilot instead of expiring silently.
- **D-08:** Stale wake mapping: **additive status value `stale`** carried with **exit code 2** (timeout family; the WAKE-02 exit-code contract 0/2/3 stays unchanged) in the single-line JSON payload. Precedent: Phase 9 added `matched` as an additive alias without breaking the `done|blocked|timeout|error` vocabulary.
- **D-09:** Field evidence (2026-12-07/08): a run frozen ~9 h produced **zero events**; two 2 h watches expired silently; `busy: true` is a stale marker a dead run never clears; a 30-line `time.updated` poller detected the freeze in 25 min.

#### Permission gates (GATE-01, PO Q1 settled)
- **D-10:** The pilot **auto-answers `once`** for the known-safe class only: read-only inspection, test runs, `git status/diff/log`. `always` stays PO-only; anything destructive stays PO-only. AF-7 (never auto-answer *forms*) remains in force — Q1 covers *permissions* only.
- **D-11:** The waiter payload gains `gate: "form" | "permission"` so `next_action` names the right tool (`answer_form` vs `answer_permission`).

#### Route-verification constraint (PO, locked)
- **D-12:** No success criterion on a route never called. Before planning: (a) the event-log route for WAKE-09 replay — four probe variants returned `400 InvalidRequestError ["sessionID"]`; probe `/api/session/event-log`, nested variants, `after`/`follow`; record the confirmed contract plus the `200 text/html` SPA trap in `plugin/COVERAGE.md`; (b) the children-resolution route for WAKE-10 (D-05). Graceful degradation (API status+form poll) must be stated in the payload — never silently miss events.

#### Carried from Phase 9 (09-CONTEXT.md D-01..D-08 — locked, not re-opened)
- Wake = process exit via gateway notify-on-complete; no resident daemon (AF-1).
- Exit codes 0=matched / 2=timeout / 3=error; single-line JSON stdout.
- `rearm: "re-arm-fresh" | "drop"` enum + human-readable `next_action`; payload minimal and additive (`fired_event`, status, `session_id`, outcome, `form_confirmed`).
- `loop_through_blocked` per-call, default OFF; `--timeout-ms` is the total arc budget.
- Dual-path detection: in-stream events primary, API checks fallback; fail-open never silently reports "not blocked".
- Registry/cursor location: `~/.local/state/hermes-opencode-bridge/watches/`, stdlib pidfile keyed by `--watch-id`; the registry **replaces, never adds**.

### the agent's Discretion (verbatim)
- Cursor persistence format (file layout, sequence-vs-timestamp choice) under the watches dir.
- Stale-detection polling cadence and `time.updated` fetch mechanics (researcher/planner pick within live-verified routes).
- Exact JSON field names beyond the contractual vocabulary (`gate`, `stale`, `rearm`, `next_action`, `form_confirmed`, `fired_event`).
- `list_watches` output shape (reads the registry; JSON string per tool convention).

### Deferred Ideas (OUT OF SCOPE) (verbatim)
- **Desktop "Watchers" pane** — PO Q2: deferred out of Phase 10; `list_watches` is its future data source, no schema change needed.
- **Multi-session watch (D-5)** — v2; the prerequisite registry ships in this phase (WAKE-07/08).
- **Gateway-side relay / wake queue** — withdrawn by PO (the gateway cannot host a long-lived consumer nor wake a Hermes session); do not re-open.
- **MQTT** — out of scope (no client in Hermes).
- **Generic tool dispatcher** — separate Active requirement, no WAKE mapping.
- **Resume HERDR OpenCode session by session ID** — belongs to Phase 11 (RESUME-01/02).
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description (REQUIREMENTS.md § v1.1) | Research Support |
|----|--------------------------------------|------------------|
| WAKE-07 | Watch persists a cursor `(session_id, event-type-set)` → last seen sequence + a registry that dedupes and takes over; re-arm resumes after the cursor (a delivered event never re-fires) and REPLACES its existing watch, never adds (stdlib pidfile under `~/.local/state/hermes-opencode-bridge/watches/`, keyed by `--watch-id`) | Pattern 1 (registry+pidfile) + Pattern 2 (cursor) below; live-verified `seq` source: `log.synced` marker + `durable.seq` envelope field |
| WAKE-08 | `cancel_watch` tool; a killed run does not produce a spurious wake; ships together with WAKE-07, never half-built | Pattern 1 (cancel via registry pid + labeled non-event exit); tool count locked at 12 (D-02) — see Tool Count Reconciliation |
| WAKE-09 | Recover missed events by replaying the durable session log from the persisted cursor; real route + `after`/`follow` shape verified against the running service BEFORE planning; graceful degradation to API status+form poll when unavailable | Live Route Verification §1: route CONFIRMED `GET /api/experimental/session/{id}/log?after=&follow=` (200 SSE, `log.synced`+seq); caveat: no stored entries observed in probes → replay best-effort, state-check catch-up stated in payload |
| WAKE-10 | Watch covers the session tree — resolve parentID descendants at arm time (children route live-verified), listen to their events (real enum), sweep forms + permissions; field evidence E-14 | Live Route Verification §2: NO children route exists (404/400 all variants) → D-05 fallback (session-list scan, `parentID` present) IS the verified mechanism; Pattern 3 (productize `session_tree.jq` semantics); E-19 role-split rule |
| WAKE-11 | Liveness: `--until stale --stale-after-ms` (default 30 min) from `time.updated` age; frozen run wakes pilot with additive status `stale` + exit 2 | `time.updated` verified present in session list+detail (live probe); Pattern 4 (in-waiter stale poller; heartbeats prove server liveness, NOT session liveness) |
| GATE-01 | Every gate a wake reports is answerable — `list_pending_permissions` + `answer_permission` (`once`\|`always`\|`reject`, `always` PO-only); payload carries `gate: "form"\|"permission"`; safe class auto-answered `once`, AF-7 unchanged | Live Route Verification §3: permission routes + reply contract confirmed (live openapi + Context7); Tool Count Reconciliation: deliver WITHOUT 13th/14th registered tool (waiter-internal safe-class answer + CLI subcommand surface); Pattern 5 |
</phase_requirements>

## Summary

Phase 10 productizes the watch layer that Phase 9 left deliberately minimal. The Phase 9 waiter (`plugin/watcher.py`) is a single-session SSE watcher with a ten-key payload and exit codes 0/2/3; it has no persistence (every arm starts cold), no tree coverage (E-14: forms live on sub-agent sessions), no liveness signal (D-09: a 9 h frozen run expired two 2 h watches silently), and no permission answer path (GATE-01). Phase 10 adds five capabilities on top of that frozen contract: a watch registry + cursor under `~/.local/state/hermes-opencode-bridge/watches/` (WAKE-07/08), durable-log replay catch-up with stated degradation (WAKE-09), tree-wide event coverage + arm-time form/permission sweep (WAKE-10), a `time.updated`-age stale wake (WAKE-11), and answerable permission gates with a safe-class auto-answer (GATE-01).

The decisive pre-planning work (D-12) is done: every route the phase depends on was probed against the running service (127.0.0.1:49374, OpenCode v2.4.5) on 2026-12-08. The event-log route **exists** — `GET /api/experimental/session/{sessionID}/log` with `after`/`follow` query params, confirmed via the authenticated root `/openapi.json` (166 paths) and live SSE probes — but replay probes returned only the `log.synced` marker (current head seq) with **no stored entries**, so replay must be best-effort with state-check catch-up as the reliable path, stated in the payload. The children route **does not exist** (all variants 404/400), so the D-05 fallback — a `GET /api/session` scan carrying `parentID` per session — is the verified tree-resolution mechanism (orchestrator closure measured at 20 sessions). The permission surface is fully confirmed: `GET /session/{id}/permission` → `{"data":[]}`, and `POST /session/{id}/permission/{requestID}/reply` with body `{decision: "once"|"always"|"reject", message?}` (204 on success; `always` persists project rules, `reject` also rejects sibling pending requests — corroborated by Context7). The `200 text/html` SPA trap is real: non-`/api` paths (e.g. `/doc`) return the app shell with 200, so route probes must check content-type, not just status.

The one genuine planning tension is the tool count. D-02 locks **12** registered tools (10 measured + `cancel_watch` + `list_watches`), while GATE-01's text names `list_pending_permissions` and `answer_permission` — and 10-CONTEXT's own code-context bullet lists four new tools while writing "(10 → 12 tools)". E-20 records the PO explicitly refusing a 13th tool for `form_sweep` to protect exactly this count. **Recommendation (respects D-02, do not plan 13/14):** deliver GATE-01 with (a) in-stream `permission.asked` detection + tree arm-time permission sweep, (b) a waiter-internal safe-class auto-answer `once` via the verified reply route (check-before-answer per E-21), (c) non-safe gates waking with `gate: "permission"` + PO-escalation `next_action`, and (d) the manual/PO-approved answer + listing surfaces as `tools.py` **CLI subcommands** (the same pattern as the existing `watch` subcommand) — callable through the gateway terminal, not registered tools. This is recorded as assumption A5 for PO confirmation.

**Primary recommendation:** Extend `watcher.py` (registry+cursor+takeover, tree closure ported from `session_tree.jq`, stale poller, gate handling, replay attempt) and `tools.py` (new params + `cancel_watch`/`list_watches` registered tools + permission CLI subcommands), keeping the Phase 9 payload/exit-code contract additive-only, and retire `scripts/form_sweep.sh` + its test when WAKE-10 ships (E-19/E-20: the stopgap must not double-watch the tree).

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Watch registry + pidfile + takeover | Watcher process (writes own entry) + `cancel_watch`/`list_watches` tool handlers (read/signal) | — | Files under `~/.local/state/hermes-opencode-bridge/watches/` are the shared state; the gateway owns process lifetime (AF-1: no daemon) |
| Cursor persistence + no-re-fire | Watcher process | — | Only the consumer of the SSE stream can know what it delivered; cursor advances on event acceptance |
| Tree resolution (parentID closure) | Watcher process at arm time | `tools.py watch_session` (passes root id) | Closure computed from `GET /api/session` inside the finite waiter; no children route exists (verified) |
| Arm-time form/permission sweep (tree) | Watcher process | — | Replaces `form_sweep.sh` stopgap; sweep happens in-process before/while streaming |
| Stale detection (`time.updated` age) | Watcher process | — | Must stay inside the finite waiter (AF-1); polls `GET /session/{id}` independently of SSE heartbeats |
| Durable replay catch-up | Watcher process at arm time | — | One bounded attempt on `GET /experimental/session/{id}/log?after=<cursor>&follow=false`, then state-check fallback |
| Permission safe-class auto-answer | Watcher process (in-stream/sweep) | CLI subcommand (PO-approved manual answer) | Only the waiter sees `permission.asked` in-stream; the CLI subcommand keeps the registered count at 12 |
| Wake payload (`gate`, `stale`, auto-answer record) | Watcher process (`_build_payload`) | — | Single-line JSON stdout is the contractual wake channel (WAKE-02/06) |
| Tool registration (12 tools) | `plugin/__init__.py register(ctx)` | `plugin/schemas.py` (schemas) | Exactly 10 registered today; +2 (`cancel_watch`, `list_watches`) = 12 (D-02) |

## Standard Stack

**No new packages.** Phase 10 is entirely stdlib + existing dependencies. This is a feature-completion phase, not a dependency phase.

### Core (already installed — verified 2026-12-08)
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| Python (stdlib) | 3.12.3 (system) / 3.14.9 (project venv) | `json`, `pathlib`, `re`, `time`, `argparse`, `os` (pidfile/signal), `tempfile` (atomic writes) | Bridge runtime; both interpreters run the offline suite green (128 passed/14 skipped, verified this session) |
| httpx | 0.28.1 | HTTP/SSE transport (`plugin/client.py build_client`) | Existing transport; streaming used by `_iter_sse` and the log-replay probe |
| pytest | 9.0.3 (system) / 9.2.0 (venv) | Test runner | Existing; markers `smoke`+`live` in `pytest.ini` |

### Supporting (already installed)
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| pydantic | 2.13.4 | Config/payload validation | Existing (`plugin/schemas.py` patterns); no new validation deps needed |
| jq | 1.7 | Stopgap tree resolver | **Only until WAKE-10 ships** — the productized resolver must be pure Python (no jq dependency); `scripts/session_tree.jq` + test are deleted on delivery (form_sweep.sh header: "when 10-D ships, delete this script and its test") |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| stdlib JSON registry files | SQLite (stdlib `sqlite3`) | SQLite adds locking/WAL complexity for a ≤ dozens-of-watches registry; JSON + atomic rename is simpler and greppable. Revisit only if concurrent writers beyond one gateway host appear |
| `os.kill(pid, 0)` liveness probe | `psutil` | psutil is a new dependency for one syscall; stdlib suffices |
| CLI subcommand for permission answers | 13th/14th registered tools | **Violates D-02 (locked, one-way)** — see Tool Count Reconciliation |

**Installation:** none required.

**Version verification:** all versions above observed on the target machine this session (`/usr/bin/python3 --version` → 3.12.3; `pytest --version` → 9.0.3; venv → 3.14.9 / pytest 9.2.0; `httpx 0.28.1 | pydantic 2.13.4` imported clean; `jq-1.7`; `herdr 0.9.5`; `curl 8.5.0`). No registry installs, so no publish-date check applies.

## Package Legitimacy Audit

**Not applicable** — Phase 10 installs no external packages (no `pip install`, no new npm/pypi/cargo deps). The two new registered tools (`cancel_watch`, `list_watches`) are handler functions in the existing plugin, not packages. If the planner later adds a dependency, run the Package Legitimacy Gate before install.

## Live Route Verification (D-12) — 2026-12-08, service 127.0.0.1:49374 (OpenCode v2.4.5)

All probes were READ-ONLY GETs via `plugin/client.py build_client()` (runtime `service.json` auth; never hardcoded). The permission **reply** route was confirmed from the live OpenAPI document + Context7 but **never called** (mission constraint: no answers sent during research).

### 1. Event-log route (WAKE-09) — CONFIRMED, with a replay caveat

**Confirmed contract** [VERIFIED: live probe 2026-12-08 + authenticated root `/openapi.json`]:
- `GET /api/experimental/session/{sessionID}/log` → **200 `text/event-stream`**.
- OpenAPI parameters: `after` (query, string — *"Only return events after this sequence number."*), `follow` (query, enum `["true","false"]` — *"Set to true to keep the stream open and send live events after the stored ones."*).
- First stream event: `{"type":"log.synced","aggregateID":"<ses_id>","seq":<N>}` — the current head sequence (observed seq 235→257 on a child session, 3131 on the orchestrator root within minutes).
- `follow=true` keeps the stream open (probe held it past the read window); `follow=false`/omitted closes after the marker.

**Negative variants** [VERIFIED: live probe 2026-12-08] — the historical `400 InvalidRequestError ["sessionID"]` comes from a *different* route:
- `/api/session/{id}/event-log` → 404; `/api/session/{id}/log` → 404; `/api/session/{id}/events` → 404
- `/api/session/event-log?sessionID=<ses_…>` → **400** `{"_tag":"InvalidRequestError","message":"Expected a string starting with \"ses\"\n  at [\"sessionID\"]","kind":"Params"}` (this is the route the earlier probes hit)
- `/api/experimental/session/log?sessionID=` → 404; `/api/experimental/event-log?sessionID=` → 404

**Replay caveat (planning-critical):** `after=0/1/100/230/235/256` (child) and `after=0/1/100` (root) all returned **only** the `log.synced` marker — **no stored historical entries were observed** on either session [VERIFIED: live probe 2026-12-08]. Either the log store is empty/rotated on v2.4.5, or stored replay requires conditions not yet observed. **Design consequence:** WAKE-09 replay is best-effort — attempt it bounded from the cursor, treat zero entries as "no replayable events", and ALWAYS combine with arm-time state catch-up (session state + tree form/permission sweep). The catch-up mode must be stated in the payload (additive field, e.g. `catchup: "log-replay" | "state-check" | "none"`). This is the graceful-degradation path D-12/10-B locked; ROADMAP SC4's "read the durable log from the persisted cursor" carries a risk the planner must encode (see Open Questions #1). Document the experimental-endpoint stability caveat (`/api/experimental/*`; openapi info: *"Experimental HttpApi surface for selected instance routes."*).

### 2. Children-resolution route (WAKE-10) — DOES NOT EXIST; fallback verified

[VERIFIED: live probe 2026-12-08]
- `/api/session/{id}/children` → 404; `/api/session/{id}/descendants` → 404; `/api/session/children/{id}` → 404
- `/api/session/children?sessionID=<valid ses_ id>` → 400 (same `InvalidRequestError ["sessionID"]` — the route validates a param it never accepts in a working form)
- Authenticated root `/openapi.json` (166 paths): **no** path contains `child`, `subagent`, `parent`, or `tree` (only `/api/worktree`, `/api/worktree/refresh`)
- **Fallback (D-05) verified:** `GET /api/session` returns `{"data":[…]}` where every item carries `parentID` (observed: 50 sessions, 28 with `parentID`; item keys `agent, cost, id, location, model, parentID, projectID, time, title, tokens`). Orchestrator `ses_db04294b6ffeglb5WOyAiZgQZe` closure measured at **20 direct children, closure_total 20** (BFS over the list) — matches E-19's "clôture de l'orchestrateur = 20 sessions".

**Design consequence:** the session-list scan IS the tree mechanism (not a degraded fallback). Productize `scripts/session_tree.jq` semantics in pure Python over this payload. No success criterion may cite a children route.

### 3. Permission routes (GATE-01) — CONFIRMED (read-only; reply never sent)

[VERIFIED: live probe 2026-12-08 + authenticated root `/openapi.json` + Context7 `/anomalyco/opencode`]
- `GET /api/session/{id}/permission` → 200 `{"data":[]}` (live, empty at probe time)
- `GET /api/permission/request` → 200 `{"location":{"directory":"/root"},"data":[]}` (global pending list, location-keyed)
- `GET /api/session/{id}/permission/{requestID}` → exists (get single request)
- `POST /api/session/{id}/permission/{requestID}/reply` → operationId `session.permission.reply`; body `{decision: Permission.Reply, message?: string|null}`, `required: ["decision"]`, `additionalProperties: false`; `Permission.Reply` enum **`["once","always","reject"]`**; `Permission.ID` pattern **`^per`**; success 204 NoContent; errors `SessionNotFoundError`, `PermissionNotFoundError` [CITED: github.com/anomalyco/opencode `specs/v2/push.md`, `services/site/src/docs/content/permissions.mdx`, `packages/protocol/src/groups/permission.ts`]
- **Semantics (Context7, corroborates live schema):** `once` approves only the pending request; `always` **stores save patterns for the project** (persistent rule change — hence PO-only per D-10); `reject` also rejects other pending requests from the same assistant message; *"Don't approve a request whose `truncated` is `true` without fetching the full version first"* (note: no `truncated` field appears in the v2.4.5 `Permission.Request` schema — guard defensively anyway).
- `permission.asked` event `data` **is** the request object: `{id, sessionID, action, resources[], save?, metadata?, source?, message?}` (required `id, sessionID, action, resources`) [VERIFIED: live openapi schema `permission.asked`] — the watcher can evaluate the safe class from the event itself, no extra API call.
- Event enum (live openapi): **101 types**, permission-related: `session.permissions`, `permission.asked`, `permission.replied`; no log-related event types. Matches the Phase 9 frozen fixture.

### 4. The `200 text/html` SPA trap + openapi auth (D-12 recording item)

[VERIFIED: live probe 2026-12-08]
- Root `/openapi.json` **without** Basic auth → 401 `{"_tag":"UnauthorizedError",…}`; **with** auth → 200 (166 paths). `/api/openapi.json` → 404 (the spec lives at the root, not under `/api`).
- `/doc` → **200 `text/html`** (the SPA app shell). Non-`/api` paths can answer 200 with HTML — **status code alone never proves a JSON API route**; probes and the watcher's replay reader must check `content-type` and parse the JSON/SSE envelope. This is the trap D-12 requires recording in COVERAGE.md.

### 5. COVERAGE.md updates required by D-12 (planner task)

The living coverage doc is at `.planning/phases/09-event-watch-wake/COVERAGE.md` (**not** `plugin/COVERAGE.md` as 10-CONTEXT references — see Open Questions #5). Required updates:
- Flip the permission-reply row: currently `| permission reply (POST /session/{id}/permission/{id}/reply) | OPT-OUT | not needed — AF-7 forbids auto-approving; blocking stays observation-only |` [VERIFIED: .planning/phases/09-event-watch-wake/COVERAGE.md:21] → INTEGRATE for the **safe-class `once`** path only (GATE-01/D-10); AF-7 (forms) unchanged.
- Add rows: `event log replay (GET /api/experimental/session/{id}/log)` INTEGRATE-best-effort (caveat §1); `children route` NEGATIVE (use session-list scan); `GET /api/permission/request` available; SPA trap note; `time.updated` liveness input.
- The `session abort (POST /session/{id}/abort)` row stays OPT-OUT (D-SEED observation 4: no abort route works; Phase 11 owns resume).

## Architecture Patterns

### System Architecture Diagram

```
                        ┌────────────────────────── gateway (owns process lifetime) ──────────────────────────┐
                        │  terminal(background=true, notify_on_complete=true)                                 │
                        │        │ runs command, wakes Hermes on exit (AF-1: no daemon)                       │
                        ▼        ▼                                                                            │
  watch_session tool ──► tools.py watch argv ──► watcher.py run()  [FINITE PROCESS]                          │
  (+watch_id/tree/         │  --session-id --until --timeout-ms        │                                       │
   stale_after_ms params)  │  --watch-id --tree --stale-after-ms       │                                       │
                           ▼                                           ▼                                       │
                  registry dir ~/.local/state/hermes-opencode-bridge/watches/    OpenCode service (127.0.0.1:49374)
                  ┌────────────────────────────────────────┐        ┌──────────────────────────────────────────┤
                  │ registry.json (watch_id → entry)       │        │ GET /session (parentID → tree closure)   │
                  │  pid, session_id, tree_root, until,    │◄──────►│ GET /session/{id} (time.updated → stale) │
                  │  generation, status                   │  read/  │ GET /session/{id}/form    ┐ arm sweep    │
                  │ <watch_id>.cursor.json                │  write  │ GET /session/{id}/permission┘ (tree+root) │
                  │  last_seq, last_created, types        │        │ GET /event?types=… (SSE, tree fan-out)   │
                  └────────────────────────────────────────┘        │ GET /experimental/session/{id}/log        │
                        ▲                                           │   ?after=<cursor>&follow=false (replay)   │
                  cancel_watch / list_watches tools                 │ POST /session/{id}/permission/{rid}/reply │
                  (read registry; os.kill SIGTERM)                  │   {decision:"once"} SAFE-CLASS ONLY       │
                                                                    └──────────────────────────────────────────┘
                       exit: 0 matched | 2 timeout/stale | 3 error  → one single-line JSON wake payload
                       payload += gate, catchup, tree coverage, auto-answer record (additive)
```

### Recommended Project Structure (changes only)

```
plugin/
├── watcher.py        # EXTEND: registry+cursor+takeover, tree closure, stale poller,
│                     #         gate handling, replay attempt, CLI args (--watch-id/--tree/
│                     #         --stale-after-ms); keeps 0/2/3 + ten-key payload additive
├── tools.py          # EXTEND: watch_session new params→argv; REGISTER cancel_watch,
│                     #         list_watches (10→12); ADD CLI subcommands answer-permission,
│                     #         list-permissions (NOT registered — D-02 count stays 12)
├── __init__.py       # EXTEND: +2 register_tool (cancel_watch, list_watches) → 12 total
├── schemas.py        # EXTEND: CANCEL_WATCH_SCHEMA, LIST_WATCHES_SCHEMA; watch_session
│                     #         schema += watch_id/tree/stale_after_ms
├── client.py         # UNCHANGED (build_client reused for permission/log probes)
└── COVERAGE.md       # NEW LOCATION (move from .planning/phases/09-…/COVERAGE.md) + D-12 rows
scripts/
├── session_tree.jq   # DELETE on WAKE-10 delivery (semantics productized into watcher.py)
└── form_sweep.sh     # DELETE on WAKE-10 delivery (E-19: must not double-watch the tree)
tests/
├── test_session_tree_jq.py  # DELETE with the script (port its 7 cases to Python tree tests)
├── test_watcher.py    # EXTEND: cursor/registry/takeover/stale/gate/replay unit tests
└── (new) test_registry.py / test_tree_watch.py / test_permission_gate.py  # Wave 0
```

### Pattern 1: Registry + pidfile takeover (WAKE-07/08)

**What:** One JSON registry per watches dir, keyed by `--watch-id`; each entry carries the watcher's pid, session_id, tree root, until set, a `generation` counter, and status. The watcher writes its own entry at startup (generation = existing+1, atomic tmp+rename). A re-arm with the same watch-id **replaces** the entry (ROADMAP SC2: "two arms leave exactly one live waiter"); the displaced watcher detects the generation/pid mismatch on its next tick and exits as a **labeled non-event** (additive status `cancelled`, exit 2, `rearm: "drop"`, plugin-authored next_action "Watch cancelled or replaced — no action; do not re-arm"). `cancel_watch` marks the entry cancelled + `os.kill(pid, SIGTERM)`; `list_watches` reads the registry → JSON string (tool convention). Liveness of a recorded pid via `os.kill(pid, 0)`.

**When to use:** always — registry ships with cursor (WAKE-07 "never half-built", WAKE-08).

**"No spurious wake" semantics:** the gateway's `notify_on_complete` fires on ANY process exit, so a killed/replaced watcher still delivers a wake — the contract prevents it from being *spurious* by labeling it (status `cancelled`, `rearm: drop`, next_action "no action"). A SIGKILLed watcher prints nothing; the registry already records cancellation synchronously in `cancel_watch`'s return, so any stray gateway notification has no live watch behind it. Exit codes stay 0/2/3 (WAKE-02; D-08 precedent: additive status, unchanged codes).

**Registry location** [VERIFIED: .planning/REQUIREMENTS.md:44]: *"stdlib pidfile under `~/.local/state/hermes-opencode-bridge/watches/`, keyed by `--watch-id`"* — quote verbatim from WAKE-07.

### Pattern 2: Cursor persistence + no-re-fire (WAKE-07/09)

**What:** Per-watch cursor file `<watch_id>.cursor.json`: `{last_seq, last_created, types}`. The `seq` source is the event envelope's `durable.seq` (Phase 9 finding #6) or the log route's `log.synced.seq`; when absent, fall back to `created` (epoch ms). On each accepted event: if `durable.seq ≤ last_seq` (or `created ≤ last_created` when no seq) → **skip** (already delivered); else process + advance cursor (atomic write). Re-arm resumes AFTER the cursor → the 2026-12-07 stale `permission.asked` re-fire cannot recur (ROADMAP SC1). Cursor key is `(session_id, event-type-set)` per WAKE-07; for tree watches, one cursor per watch-id covering the tree member set (events from any member advance it; the type-set is the subscription union).

**When to use:** every watch; the cursor is what makes re-arm idempotent.

### Pattern 3: Tree closure productization (WAKE-10)

**What:** Port `scripts/session_tree.jq` semantics to pure Python in `watcher.py` (no jq dependency): BFS over `GET /api/session` `parentID` map from the root, **12-level cap**, **root excluded from the sweep set** (the SSE watch covers the root — E-19 role-split: *"deux veilles ne doivent jamais couvrir la même surface"*), **freshness filter** on `time.updated` age (stopgap used 24 h: `MAX_AGE_MS=$(( 24 * 3600 * 1000 ))` [VERIFIED: scripts/form_sweep.sh:34]; missing `time.updated` = fresh [VERIFIED: scripts/session_tree.jq:21 `(($now - (.time.updated // $now)) <= $max_age_ms)`]). SSE event fan-out: filter `data.sessionID ∈ {root ∪ descendants}` (reuse `_event_session_id`, incl. the `data.form.sessionID` fallback). Re-resolve the tree on each SSE reconnect cycle + on `session.created` for the root (children born mid-run). Arm-time sweep: `GET /form` AND `GET /permission` for root + every descendant; pending → wake `blocked` with `gate` naming the owning session. Degradation: session-list fetch failure → root-only watch, payload states coverage (additive, e.g. `tree: {resolved: N, coverage: "full"|"root-only"|"degraded"}`) — never silent (D-05).

**Port the 7 resolver tests** [VERIFIED: tests/test_session_tree_jq.py:56-86]: recursion (`assert ids == {"ses_childA", "ses_grandA"}`), root exclusion, cross-project isolation (`assert ids.isdisjoint({"ses_rootB", "ses_childB", "ses_orphan"})`), age filter, unknown root (`assert run_resolver(sessions(), "ses_does_not_exist") == set()`), missing `parentID`/`time.updated` tolerance. Delete `scripts/session_tree.jq`, `scripts/form_sweep.sh`, and `tests/test_session_tree_jq.py` on delivery (form_sweep.sh header: *"Status: STOPGAP for phase 10 requirement 10-D (WAKE-10). Phase 10 must make this unnecessary … when 10-D ships, delete this script and its test."* [VERIFIED: scripts/form_sweep.sh:4-5]).

### Pattern 4: Liveness / stale (WAKE-11)

**What:** `--until stale` (additive to the until vocabulary; `tools.py _WATCH_STATUSES` gains `"stale"`) + `--stale-after-ms` (default **1800000** = 30 min, D-07). Inside the finite waiter, poll `GET /session/{id}` on a stale-check cadence (recommend 60 s; discretion) **independent of the SSE stream** — heartbeats prove *server* liveness, not *session* liveness (D-09: a frozen session still heartbeats; `busy: true` is a stale marker a dead run never clears). Age = `now_ms − time.updated`; when `age > stale_after_ms` → exit **2**, payload `status: "stale"` (additive, D-08), `detail: "no update for N min (frozen?)"`, `rearm: "drop"` (recommend — a frozen session won't benefit from re-arm; discretion), plugin-authored `next_action` ("Session frozen: time.updated age N min. Inspect (list_sessions / messages); decide whether to resume (Phase 11) or escalate."). `time.updated` verified present in session list items and detail [VERIFIED: live probe 2026-12-08: `"time":{"created":…,"updated":…,"busy":…}`]. Tree staleness: root-only for v1 (recommend; a frozen subagent under a live root is a Phase 11+/extension concern — state the choice).

### Pattern 5: Permission gates (GATE-01) — see Tool Count Reconciliation

**What:** (a) In-stream `permission.asked` (already in `BLOCKED_EVENTS`) + arm-time tree permission sweep detect gates. (b) **Safe-class auto-answer:** evaluate `data.action`/`resources`/`metadata` against a conservative allowlist (read-only inspection, test runs, `git status/diff/log` — D-10); **check-before-answer** first (`GET /session/{id}/permission/{requestID}` — E-21: permissions self-resolve; a blind reply risks `PermissionNotFoundError`); if still pending AND safe → `POST …/reply {"decision":"once"}` (204), record in the registry/cursor audit trail + additive payload fields (`gate: "permission"`, `auto_answered: true`, `permission_id`, `action`), continue waiting (the run unblocks — no wake for the safe class). (c) **Non-safe / unknown → wake** `blocked` with `gate: "permission"`, plugin-authored `next_action` = PO escalation (never auto-answer; `always`/destructive PO-only). (d) **AF-7 invariant:** forms are NEVER auto-answered — `gate: "form"` keeps the Phase 9 `answer_form` path. (e) Manual/PO-approved answers + pending-permission listing: `tools.py` **CLI subcommands** (`answer-permission --session-id … --request-id … --decision once|always|reject`, `list-permissions`), mirroring the existing `watch` subcommand dispatch [VERIFIED: plugin/tools.py:1610-1611 `if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "watch":`] — callable via the gateway terminal, **not registered** (count stays 12).

**Safe-class matcher discipline:** no live permission request existed at probe time, so the actual `action`/`resources`/`metadata` values for the safe class are UNOBSERVED (assumption A1). The matcher must be an exact-match allowlist on `action` + resource patterns; **anything unrecognized → PO escalation** (fail-closed). A field-verification task belongs in the plan (observe one real safe-class permission, pin the matcher values).

### Pattern 6: Durable replay attempt + graceful degradation (WAKE-09)

**What:** At arm time, if a cursor exists: bounded attempt on `GET /experimental/session/{id}/log?after=<cursor.last_seq>&follow=false` (verify `content-type: text/event-stream`, parse `log.synced` + any entries; never block past a few seconds). Entries with `seq > last_seq` and `created > last_created` are delivered exactly once (then cursor advances). Zero entries (the observed live behavior) or any error (404/400/timeout) → fall back to **state-check catch-up**: arm-time API checks (session done/blocked + tree form/permission sweep — Patterns 3/5). Payload states the mode additively (`catchup: "log-replay" | "state-check" | "none"`). Document the experimental-stability caveat in COVERAGE.md. **Never silently miss events** (D-12): the state-check fallback is mandatory, not optional.

### Anti-Patterns to Avoid

- **Two watches on one surface (E-19):** SSE watch + `form_sweep.sh` stopgap both covering the tree double-waked the pilot on the same form. When WAKE-10 ships, DELETE the stopgap script + test; one watcher per concern with a persisted cursor is the whole design.
- **Blind re-answer on an event (E-21):** `permission.asked` can self-resolve before you act; check `GET /permission/{requestID}` before any reply.
- **Auto-answering forms (AF-7):** Q1 covers *permissions* only; `gate: "form"` never auto-answers.
- **`always` outside PO approval:** `always` persists project allow-rules (Context7) — a persistent permission change; D-10 locks it PO-only.
- **Trusting status 200 as "route works" (SPA trap):** check `content-type` + JSON/SSE envelope; `/doc`-style paths answer 200 HTML.
- **Comma-joined `types` (Phase 9):** repeated `("types", t)` tuples only; a comma-joined value is HTTP 400 on v2.4.5 [VERIFIED: plugin/watcher.py:301 `params = [("types", t) for t in types] if types else []`].
- **Heartbeats as session liveness:** SSE `: heartbeat` / `server.connected` prove the stream is alive, not the session; stale detection must poll `time.updated`.
- **Registry races:** atomic writes (tmp + `os.replace`); one writer per watch-id enforced by generation/takeover.
- **Path-steering ids:** validate `session_id` (`^[A-Za-z0-9_-]+$` generic [VERIFIED: plugin/watcher.py:137], strict `ses_` public), `requestID` (`^per` per live `Permission.ID`), and sanitize `watch_id` before using it as a registry filename.
- **New exit codes:** D-08 keeps 0/2/3; `stale`/`cancelled` are additive *status values* on exit 2, never code 4.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Tree traversal | A new closure algorithm | Productize `scripts/session_tree.jq` semantics (12 levels, root excluded, age filter) — D-04: "do not re-invent tree traversal" | The jq resolver is field-tested (7 tests, E-17/E-19 real runs); port it, don't redesign it |
| SSE parsing / stream liveness | A new stream reader | Extend `_iter_sse` (per-line deadline check, heartbeat-as-liveness, `_DeadlineReached`) | Phase 9 fixed the quiet-stream/deadline coupling; regression here re-opens Pitfall 2 |
| Auth/config discovery | Hardcoded or new credential path | `plugin/client.py build_client()` + `config.resolve_service` (FOUND-02) | Runtime `service.json` read is a locked constraint; probes used it successfully |
| Payload shaping | A new envelope | Extend `_build_payload` (essentials-first ten keys, additive enrichment after) | Gateway concise mode = one line; truncation must never eat contractual keys |
| Permission reply HTTP call | A new client | Reuse `build_client`; reply body `{decision, message?}` per verified contract | httpx client already handles Basic auth + base_url |
| Process liveness | `psutil`/subprocess `ps` | `os.kill(pid, 0)` probe + registry generation | Stdlib suffices; one syscall |
| Atomic file writes | Manual open/write | `tempfile` + `os.replace` in the watches dir | Corruption of the registry = lost takeover state |

**Key insight:** Phase 10 is a *productization* phase — the hard semantics (tree closure, wake contract, SSE liveness) already exist as tested code or verified routes. The failure mode to avoid is re-deriving them; the planner should task "port X from Y" with the existing tests as the acceptance oracle.

## Tool Count Reconciliation (the 12-tool question — mission-critical)

**Measured baseline:** exactly **10** `ctx.register_tool` calls in `plugin/__init__.py` [VERIFIED: plugin/__init__.py:9-69 — names: `health_check`, `list_sessions`, `list_pending_forms`, `answer_form`, `subscribe_events`, `launch_session`, `watch_session`, `close_session`, `oneshot_session`, `pilot_workflow`]. D-02 lists the same 10 and locks **12** at phase end (10 + `cancel_watch` + `list_watches`); the Phase 12 gate must expect 12.

**The tension:** GATE-01's requirement text names `list_pending_permissions` and `answer_permission`; 10-CONTEXT's code-context bullet lists four new tools (`cancel_watch`, `list_watches`, `list_pending_permissions`, `answer_permission`) while writing "(10 → 12 tools)" — internally inconsistent. E-20 records the PO refusing a 13th tool for `form_sweep` precisely to protect the 10→12 count [VERIFIED: .planning/MAIN-COURANTE.md E-20: "passer un 13ᵉ outil maintenant ferait bouger le compte 10 → 12 que la phase 10 doit précisément corriger"]. D-02 is marked **one-way** (reversibility: one-way).

**Finding:** GATE-01's three deliverable behaviors — permission *detection*, safe-class *auto-answer*, PO *escalation* — do **not** require new registered tools:
1. **Detection** = in-stream `permission.asked` (already in `BLOCKED_EVENTS`) + arm-time tree permission sweep (Pattern 3/5). No tool needed.
2. **Safe-class auto-answer** = waiter-internal `POST …/reply {"decision":"once"}` (Pattern 5) — the mission's suggested mechanism; the only component that sees the event in-stream is the waiter. D-10's "auto-answer `once` for the known-safe class" is satisfied without escalation; the payload records `auto_answered` for transparency (audit trail in the registry/cursor file).
3. **PO escalation** = wake with `gate: "permission"` + plugin-authored escalation `next_action`. The answer/listing surfaces for PO-approved (`always`) or manual answers exist as `tools.py` **CLI subcommands** (Pattern 5e), callable through the gateway terminal — the same pattern as the existing `watch` subcommand — keeping the registered count at 12.

**Recommendation (respects D-02; do NOT plan 13/14 registered tools):** register exactly `cancel_watch` + `list_watches` (→ 12). Deliver `list_pending_permissions`/`answer_permission` functionality via waiter-internal auto-answer + CLI subcommands. **D-11 reconciliation:** `gate: "form"` → `next_action` names `answer_form` (registered tool ✓); `gate: "permission"` → `next_action` names the escalation path + the `answer-permission` CLI surface (a real, callable path — D-11's intent "names the right tool" is honored as "names the right answer path"). This resolves the D-11-vs-D-02 tension in favor of the one-way lock; **record it for PO confirmation (assumption A5)** — if the PO insists on registered `answer_permission`, D-02 must be explicitly re-opened (it is not this researcher's call).

## In-Repo Baseline (verified values — cite these, don't re-derive)

**`plugin/watcher.py`** (the Phase 9 contract Phase 10 extends additively):
- Event tables [VERIFIED: plugin/watcher.py:47-66]: `DONE_EVENTS = {"session.execution.succeeded": "done", "session.execution.failed": "done", "session.execution.interrupted": "done"}`; `BLOCKED_EVENTS = {"form.created": "blocked", "permission.asked": "blocked"}`; `RESOLUTION_EVENTS = {"form.replied", "form.cancelled", "permission.replied"}` (loop-mode only).
- Constants [VERIFIED: plugin/watcher.py:85-86]: `SSE_READ_TIMEOUT_S = 25.0`; `MAX_CONSECUTIVE_ERRORS = 15`.
- Rearm map [VERIFIED: plugin/watcher.py:98-103]: `_REARM_BY_STATUS = {"done": "drop", "blocked": "re-arm-fresh", "timeout": "drop", "error": "drop"}` — Phase 10 adds `stale`/`cancelled` members (discretion: both `drop`).
- Id guard [VERIFIED: plugin/watcher.py:137]: `_GENERIC_ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")`.
- Exit codes [VERIFIED: plugin/watcher.py:366]: *"Exit codes: 0 matched, 2 timeout, 3 error."*
- Payload ten keys, essentials-first [VERIFIED: plugin/watcher.py:552-563]: `status, matched, session_id, rearm, fired_event, outcome, form_confirmed, until, detail, next_action` (loop enrichment appended after). Phase 10 additive fields (`gate`, `catchup`, `tree`, `auto_answered`, stale detail) go AFTER this set.
- CLI [VERIFIED: plugin/watcher.py:575-582]: `--session-id` (required), `--until` (default `"done,blocked"`), `--timeout-ms` (default 1800000), `--loop-through-blocked` (store_true). Phase 10 adds `--watch-id`, `--tree`, `--stale-after-ms` (default 1800000).
- `_event_session_id` [VERIFIED: plugin/watcher.py:146-164]: `data.sessionID` with `data.form.sessionID` fallback — reuse for tree fan-out filtering.

**`plugin/tools.py`:**
- Until vocabulary [VERIFIED: plugin/tools.py:351-352]: `_WATCH_STATUSES = ("idle", "working", "blocked", "done", "unknown")`; `_WATCH_DEFAULT_STATUSES = ["done", "blocked"]` — Phase 10 adds `"stale"` (and validates against it; invalid-until error pattern at tools.py:512-516).
- Armed argv [VERIFIED: plugin/tools.py:608-613]: `argv = [sys.executable, str(Path(__file__).resolve()), "watch", "--session-id", session_id, "--until", ",".join(until), "--timeout-ms", str(timeout_ms)]` (+ `--loop-through-blocked` when true). Phase 10 appends `--watch-id`, `--tree`, `--stale-after-ms`.
- Armed return [VERIFIED: plugin/tools.py:632-635]: `"handle": f"watch-{session_id}"`, `"pid": None`, `"wake_requires": "terminal(background=true, notify_on_complete=true)"` — opencode mode spawns NOTHING (AF-4; duplicate-waiter incident 2026-12-06). `handle`/`watch_id` default alignment: recommend `watch_id = f"watch-{session_id}"` (discretion).
- `_api_session_status` [VERIFIED: plugin/tools.py:721-734]: done = `time.idle` set after `time.busy` — unchanged by Phase 10.
- CLI dispatch [VERIFIED: plugin/tools.py:1610-1611]: `watch` subcommand pattern the permission subcommands mirror.

**`plugin/client.py`** [VERIFIED: plugin/client.py:23-29]: `build_client(port=None, timeout=10.0)` → `httpx.Client(base_url=f"http://{svc.host}:{svc.port}/api", auth=(AUTH_USERNAME, svc.password), …)`; resolution order in `config.resolve_service`: `HERMES_OPENCODE_PORT` env → `~/.local/state/opencode/service.json` url (0.0.0.0→127.0.0.1) → `~/.config/opencode/service.json` fallback.

**Stopgap assets (delete on WAKE-10 delivery):** `scripts/session_tree.jq` (closure: `reduce range(0; 12)` BFS, `map(select(.id != $root))`, age filter — [VERIFIED: scripts/session_tree.jq:14-21]); `scripts/form_sweep.sh` (usage `form_sweep.sh <root_session_id> [interval_s] [max_hours]`, exit 0/2/3, 24 h `MAX_AGE_MS` — [VERIFIED: scripts/form_sweep.sh:14-15,34]); `tests/test_session_tree_jq.py` (7 tests — [VERIFIED: tests/test_session_tree_jq.py:56-86]).

**Test infra:** `pytest.ini` [VERIFIED: pytest.ini:2-4]: markers `smoke` (HERMES_REAL_SMOKE=1) + `live`. `tests/conftest.py` [VERIFIED: tests/conftest.py:8-11]: repo-first plugin import (`REPO_PLUGIN_DIR` preferred over `~/.hermes/plugins/…`) + `fixture_service`. Live opt-ins verified in tests: `HERMES_OPENCODE_LIVE=1` (test_watcher.py:214, test_answer_form.py:66, test_forms.py:64, test_client.py:51, test_list_sessions.py:65, test_subscribe_events.py:121), `HERMES_WATCH_OPENCODE_SMOKE=1` (test_launch_session.py:1076), `HERMES_REAL_SMOKE=1` (test_smoke_e2e.py:17), `HERMES_PILOT_SMOKE=1` (test_pilot_workflow.py:75). Offline suite state this session: **128 passed / 14 skipped** (~6.5 s) on BOTH interpreters.

**Config gates:** `.planning/config.json` [VERIFIED: .planning/config.json:27,52-54]: `"nyquist_validation": true`, `"security_enforcement": true`, `"security_asvs_level": 1`, `"security_block_on": "high"`; `"commit_docs": true` (line 3) — but this research task commits nothing (mission constraint).

## Common Pitfalls

### Pitfall 1: Double-wake from overlapping watch surfaces (E-19)
**What goes wrong:** The SSE watch and the tree sweep (or a leftover `form_sweep.sh`) both cover the same gate → the pilot wakes twice and may answer twice.
**Why it happens:** E-19 observed exactly this on form "Discuter P10"; notifications queue between turns, so the second wake arrives "after the fact".
**How to avoid:** E-19 role-split rule: one watcher per surface; the productized tree watch owns root+descendants; DELETE the stopgap script+test on delivery; registry takeover guarantees one live waiter per watch-id.
**Warning signs:** two wakes for one form; `list_watches` showing two live entries for one session.

### Pitfall 2: Blind answer on a self-resolved permission (E-21)
**What goes wrong:** `permission.asked` fires, the watcher replies, but the permission already self-resolved → `PermissionNotFoundError` (404) or a wrong-target reply.
**How to avoid:** check-before-answer (`GET /session/{id}/permission/{requestID}`) before any reply; treat 404 as "gone, skip".
**Warning signs:** reply errors in the audit trail; E-21's observed `permission.asked` wake with `/permission` → `[]`.

### Pitfall 3: Trusting status 200 on a wrong route (SPA trap)
**What goes wrong:** A probe/replay reader treats `200 text/html` (app shell) as a working JSON route and parses garbage.
**How to avoid:** check `content-type` + envelope shape; the replay reader expects `text/event-stream` + `log.synced`/JSON `data:` lines.
**Warning signs:** HTML doctype in a "successful" probe (D-12 recording item).

### Pitfall 4: Comma-joined event types (Phase 9, inherited)
**What goes wrong:** `types=a,b,c` → HTTP 400 on v2.4.5.
**How to avoid:** repeated `("types", t)` tuples [VERIFIED: plugin/watcher.py:301]; tree fan-out filters client-side, it does NOT change the subscription types.
**Warning signs:** 400 `InvalidRequestError` on `/event`.

### Pitfall 5: Deadline/error-budget coupling vs the 15 s heartbeat (Phase 9, inherited)
**What goes wrong:** A quiet stream aborts reconnect churn or escalates to exit 3.
**How to avoid:** keep `SSE_READ_TIMEOUT_S = 25.0`, per-line deadline check, `_DeadlineReached`, heartbeat/connected = liveness not errors. Phase 10's stale poller adds a NEW independent cadence — do not couple it to the SSE error budget.
**Warning signs:** exit 3 on a quiet-but-alive session.

### Pitfall 6: Repo-vs-installed drift + gateway reload (Phase 9, inherited)
**What goes wrong:** Live tests pass against the repo but the installed plugin (`~/.hermes/plugins/hermes-opencode-bridge/`) is stale; the 12-tool registration needs a gateway reload to take effect.
**How to avoid:** deploy gate: repo→sync→`diff -rq`→reload (`hermes gateway restart` + `status`)→tool-count verification (expect **12**) before accepting live results (TEST-03 pattern; 09-05 left the reload as the outstanding human step).
**Warning signs:** `list_watches`/`cancel_watch` missing after "install".

### Pitfall 7: Multi-select form fields reject arrays (E-18, doc item)
**What goes wrong:** A `type: string` + `custom: true` form field refuses an array (`FormInvalidAnswerError: Expected string for form field: q0`).
**How to avoid:** send multi-select answers as ONE joined string; document in `answer_form` (E-18 directive: "à documenter dans `answer_form` (phase 10)").
**Warning signs:** `FormInvalidAnswerError` on a multi-select reply.

### Pitfall 8: Registry corruption / stale pids
**What goes wrong:** A crashed watcher leaves a dead pid in the registry; `cancel_watch` signals a recycled pid; concurrent writers corrupt the JSON.
**How to avoid:** `os.kill(pid, 0)` liveness probe before signalling; atomic tmp+`os.replace` writes; generation counter for takeover; `list_watches` reports `alive: false` for dead pids.
**Warning signs:** `cancel_watch` "succeeds" but the watcher lives; unparseable registry JSON.

## Code Examples

### Registry entry + atomic write (Pattern 1) — recommended shape (discretion field names)
```python
# Source: design grounded in WAKE-07 [VERIFIED: .planning/REQUIREMENTS.md:44] + D-02
# Registry: ~/.local/state/hermes-opencode-bridge/watches/registry.json
# Entry (per watch_id): atomic tmp + os.replace; generation guards takeover.
import json, os, tempfile, time
from pathlib import Path

WATCHES_DIR = Path.home() / ".local" / "state" / "hermes-opencode-bridge" / "watches"

def write_registry_entry(watch_id: str, entry: dict) -> None:
    WATCHES_DIR.mkdir(parents=True, exist_ok=True)
    reg_path = WATCHES_DIR / "registry.json"
    reg = {}
    if reg_path.is_file():
        try:
            reg = json.loads(reg_path.read_text())
        except Exception:
            reg = {}  # corrupt → rebuild (logged in production; never silent here)
    entry = dict(entry, generation=int(reg.get(watch_id, {}).get("generation", 0)) + 1,
                 armed_at=int(time.time() * 1000))
    reg[watch_id] = entry
    fd, tmp = tempfile.mkstemp(dir=str(WATCHES_DIR), suffix=".tmp")
    with os.fdopen(fd, "w") as f:
        json.dump(reg, f)
    os.replace(tmp, reg_path)  # atomic

def pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)  # liveness probe only — no signal delivered for 0
        return True
    except (ProcessLookupError, PermissionError, OSError):
        return False
```

### Tree closure — Python port of session_tree.jq semantics (Pattern 3)
```python
# Source: ported from scripts/session_tree.jq [VERIFIED: scripts/session_tree.jq:14-21]
# 12-level BFS, root excluded, freshness filter, missing time.updated = fresh.
MAX_LEVELS = 12

def resolve_tree(sessions: list[dict], root: str, now_ms: int, max_age_ms: int) -> set[str]:
    kids: dict = {}
    for s in sessions:
        if s.get("parentID"):
            kids.setdefault(s["parentID"], []).append(s["id"])
    seen: set[str] = set()
    frontier = list(kids.get(root, []))
    for _ in range(MAX_LEVELS):           # jq: reduce range(0; 12)
        nxt = []
        for sid in frontier:
            if sid in seen:
                continue
            seen.add(sid)
            nxt.extend(kids.get(sid, []))
        frontier = nxt
    seen.discard(root)                     # jq: map(select(.id != $root)) — E-19 role-split
    by_id = {s["id"]: s for s in sessions if isinstance(s.get("id"), str)}
    fresh = set()
    for sid in seen:
        t = (by_id.get(sid) or {}).get("time") or {}
        updated = t.get("updated", now_ms)  # jq: (.time.updated // $now) — missing = fresh
        if (now_ms - updated) <= max_age_ms:
            fresh.add(sid)
    return fresh
```

### Safe-class permission matcher + check-before-answer (Pattern 5)
```python
# Source: contract [VERIFIED: live openapi 2026-12-08 + Context7 /anomalyco/opencode]
# Matcher values are UNOBSERVED live (A1) — conservative exact allowlist, fail closed.
SAFE_ACTIONS = {  # DISCRETION: pin after one field-observed safe permission (plan task)
    "read", "git status", "git diff", "git log", "test",
}

def is_safe_class(req: dict) -> bool:
    action = str(req.get("action") or "")
    resources = req.get("resources") or []
    # Conservative: exact action match + no unexpected resource shapes; unknown → False.
    return action in SAFE_ACTIONS and all(isinstance(r, str) for r in resources)

async def answer_safe_permission(client, session_id: str, req: dict) -> dict:
    rid = req["id"]
    # E-21 guard: re-check pending BEFORE replying (permissions self-resolve).
    chk = client.get(f"/session/{session_id}/permission/{rid}")
    if chk.status_code == 404:
        return {"answered": False, "reason": "already-resolved"}
    if not is_safe_class(req):
        return {"answered": False, "reason": "not-safe-class → escalate (PO-only)"}
    r = client.post(f"/session/{session_id}/permission/{rid}/reply",
                    json={"decision": "once"})   # D-10: once only; always = PO-only
    return {"answered": r.status_code == 204, "permission_id": rid,
            "action": req.get("action")}
```

### Stale check (Pattern 4) — additive status, exit 2
```python
# Source: D-07/D-08 [locked]; time.updated verified live 2026-12-08
def stale_age_ms(session: dict, now_ms: int) -> int:
    t = session.get("time") or {}
    return now_ms - int(t.get("updated") or t.get("created") or now_ms)

# In run(): when "stale" in until and age > stale_after_ms (default 1800000):
#   return 2, {"status": "stale", "matched": None, "detail": f"no update for {age_min} min",
#              "rearm": "drop", "next_action": <plugin-authored frozen-session guidance>}
# _build_payload adds "stale" to the status vocabulary additively (D-08 precedent: matched).
```

### Replay attempt + degradation (Pattern 6)
```python
# Source: [VERIFIED: live probe 2026-12-08] route GET /api/experimental/session/{id}/log
# after=<seq> (string), follow=false → 200 text/event-stream; first event log.synced+seq.
# CAVEAT: no stored entries observed in probes (A2) → best-effort + state-check fallback.
def replay_catchup(client, session_id: str, after_seq: int, deadline) -> dict:
    try:
        with client.stream("GET", f"/experimental/session/{session_id}/log",
                           params={"after": str(after_seq), "follow": "false"},
                           timeout=httpx.Timeout(connect=5.0, read=8.0, write=None, pool=5.0)) as r:
            if "text/event-stream" not in r.headers.get("content-type", ""):
                return {"mode": "state-check", "reason": "non-SSE response"}  # SPA trap guard
            entries = 0
            for line in r.iter_lines():  # bounded by deadline
                if line.startswith("data: "):
                    ev = json.loads(line[6:])
                    if ev.get("type") == "log.synced":
                        head_seq = ev.get("seq")
                    else:
                        entries += 1  # deliver exactly once, then advance cursor
        return {"mode": "log-replay" if entries else "state-check",
                "entries": entries, "head_seq": head_seq}
    except Exception:
        return {"mode": "state-check", "reason": "replay unavailable"}  # never silent (D-12)
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Event-log route unknown (4× `400 InvalidRequestError ["sessionID"]`) | `GET /api/experimental/session/{id}/log?after=&follow=` CONFIRMED (200 SSE, `log.synced`+seq; openapi-documented) | probed 2026-12-08 | WAKE-09 can plan against a verified route; replay store behavior still needs field confirmation (A2) |
| Children route assumed | NO children route exists (404/400 all variants; openapi has none) | probed 2026-12-08 | D-05 fallback (session-list scan, `parentID`) is THE mechanism, not a degradation |
| Permission surface OPT-OUT (AF-7 observation-only) | Permission reply INTEGRATE for safe-class `once` (COVERAGE.md:21 flipped) | GATE-01 / PO Q1 2026-12-08 | Gates become answerable; `always` stays PO-only (persists project rules) |
| Tool count "11 → 12" | Measured 10 → **12** (10 + cancel_watch + list_watches) | D-02 2026-12-08 | Phase 12 gate expects 12; GATE-01 must not add registered tools |
| Watch = stateless single-session SSE | Watch = registry+cursor+tree+liveness+gates | Phase 10 | Additive-only evolution of the Phase 9 payload/exit contract |

**Deprecated/outdated:**
- `scripts/form_sweep.sh` + `scripts/session_tree.jq` + `tests/test_session_tree_jq.py`: stopgaps deleted on WAKE-10 delivery (form_sweep.sh:4-5; E-20).
- 09-CONTEXT's "11 → 12 tools" note: superseded by measured 10 (D-02).
- COVERAGE.md permission-reply OPT-OUT row: superseded for safe-class `once` (GATE-01).

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | The safe-class permission `action`/`resources`/`metadata` values (read-only inspection, test runs, git status/diff/log) can be matched by a conservative exact allowlist | Pattern 5 | No live permission existed at probe time; if real values differ, the matcher misses safe gates (fail-closed → extra PO escalations, no unsafe auto-answer). Mitigation: field-verification task pins values before the auto-answer ships |
| A2 | The experimental log route can replay stored events (`after=<seq>` returns entries) | Live Route §1 / Pattern 6 | Probes returned only `log.synced` — if replay never works, WAKE-09 degrades to state-check catch-up permanently (ROADMAP SC4 wording at risk). Mitigation: Wave 0 live re-probe on an active session; degradation stated in payload regardless |
| A3 | `watch_id` defaults to `watch-<session_id>` (aligning with the existing `handle`) | Pattern 1 | Discretion choice; if the PO wants explicit ids, `--watch-id` overrides. Low risk |
| A4 | `stale` and `cancelled` map to `rearm: "drop"` + exit 2 | Patterns 1/4 | D-08 locks `stale`=exit 2 + additive status; the `rearm` value is discretion. If the PO wants re-arm-fresh on stale, it's a constant-map change. Low risk |
| A5 | GATE-01 delivers without 13th/14th registered tools (waiter-internal safe-class answer + CLI subcommands), honoring D-02's locked 12 | Tool Count Reconciliation | If the PO insists on registered `answer_permission`/`list_pending_permissions`, D-02 must be re-opened (one-way lock) and the Phase 12 gate re-numbered. **Planner/PO must confirm** |
| A6 | Tree re-resolution cadence (on SSE reconnect + on root `session.created`) catches mid-run children | Pattern 3 | Children born between re-resolutions are missed until the next cycle; acceptable for v1 (multi-session watch is v2/D-5). Low risk |
| A7 | Stale-check cadence 60 s is sufficient granularity for a 30-min default threshold | Pattern 4 | D-09's field poller detected a freeze in 25 min at ~30 s; 60 s adds ≤ 60 s detection lag. Low risk |
| A8 | The gateway's `notify_on_complete` delivers a labeled wake for a SIGTERM'd/cancelled watcher (not a silent kill, not a false event) | Pattern 1 | Phase 9 left gateway-side notify delivery untested; if the gateway suppresses or garbles killed-process notifications, the "no spurious wake" label may not reach the pilot. Mitigation: live UAT check of cancel_watch in the plan |

## Open Questions (RESOLVED)

Each question below is resolved by the plan that encodes its recommendation; the recommendation text is left as written for traceability.

1. **Does the experimental log route store replayable entries at all?** Probes (after=0/1/100/230/235/256 on child seq 257; after=0/1/100 on root seq 3131) returned only `log.synced`. *What we know:* route + params confirmed (openapi + live 200 SSE). *What's unclear:* whether stored replay works on v2.4.5 under any condition. *Recommendation:* Wave 0 live task re-probes on a session with fresh activity; if still empty, plan WAKE-09 as state-check catch-up with the log attempt as best-effort (D-12 degradation, stated in payload) and record the caveat in COVERAGE.md. **RESOLVED:** 10-07-PLAN.md Task 3 ships the env-gated live re-probe `test_live_log_route_probe` (`-k log_route`, `HERMES_OPENCODE_LIVE=1`) that prints the observed mode/reason for A2's current status, while wakers 1-2 make the log read bounded and best-effort and the state-check catch-up the authoritative half, stating which path ran in `catchup`/`catchup_reason`; 10-08-PLAN.md records the caveat in `plugin/COVERAGE.md`. No success criterion depends on stored-entry replay.
2. **What are the real safe-class permission values?** No pending permission existed at probe time; `Permission.Request.action` is a free string. *Recommendation:* field-verification task (observe one read-only/test/git permission, pin `SAFE_ACTIONS`); matcher fail-closed until then (A1). **RESOLVED:** 10-06-PLAN.md Task 2 adds the live opt-in field-verification task (`-k field_verify`) that observes and transcribes real `action`/`resources`, and ships `SAFE_CLASS_PINNED = False` with an empty `SAFE_ACTIONS` so `is_safe_class` denies everything until a genuine observation is pinned (A1).
3. **`truncated` permission requests:** Context7 docs warn "Don't approve a request whose `truncated` is `true` without fetching the full version", but the v2.4.5 `Permission.Request` schema has no `truncated` field. *Recommendation:* defensive guard (if a `truncated` key ever appears, fetch full version first); note the doc-vs-version divergence in COVERAGE.md. **RESOLVED:** 10-06-PLAN.md Task 2's `is_safe_class` denies any request carrying `truncated: True` (no full-version fetch path exists in v2.4.5, so denial is the only fail-closed route), asserted by `test_matcher_denies_truncated_request`; the doc-vs-version divergence is a `plugin/COVERAGE.md` row owned by 10-08-PLAN.md.
4. **Gateway notify behavior on killed watchers:** does `notify_on_complete` fire on SIGTERM, and what does concise mode deliver? *Recommendation:* live UAT check within the cancel_watch plan task (A8). **RESOLVED:** gateway-side notify delivery is outside plugin control (carried from Phase 9), so it is documented and kept manual rather than guessed: 10-08-PLAN.md Task 3 states in both READMEs that `notify_on_complete` may fire for a cancelled or replaced waiter and that such a wake carries `status: "cancelled"`, `rearm: "drop"` and a no-action `next_action`, and 10-VALIDATION.md keeps it a manual-only row (A8).
5. **COVERAGE.md location:** 10-CONTEXT references `plugin/COVERAGE.md`; the actual file is `.planning/phases/09-event-watch-wake/COVERAGE.md`. *Recommendation:* move to `plugin/COVERAGE.md` (living doc next to the code it covers) and update the D-12 rows there; planner decides, but flag the reference fix. **RESOLVED:** 10-08-PLAN.md Task 1 performs the `git mv` to `plugin/COVERAGE.md`, updates the D-12 rows there, and its verify asserts the file is tracked at the new path and no copy remains under `.planning/phases/09-event-watch-wake/`.
6. **ROADMAP SC4 wording risk:** "missed events recoverable — durable log read from the persisted cursor" presumes working replay (A2). If replay is unavailable, the planner should either re-scope SC4 to state-check catch-up (with PO nod) or keep the log attempt + stated degradation as the delivered behavior. Do NOT plan a criterion on unverified replay behavior (D-12). **RESOLVED:** no plan encodes SC4 as stored-entry replay — 10-07-PLAN.md delivers the bounded log attempt plus the mandatory state-check catch-up with the degradation stated in `catchup`/`catchup_reason`, so the criterion is met by the fallback that always runs (D-12). Any re-wording of ROADMAP SC4 itself remains a PO decision outside plan scope.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| OpenCode service (127.0.0.1:49374) | All live probes/tests, WAKE-09/10 route verification | ✓ | v2.4.5 (phase-9 baseline; openapi info.version "0.0.1" = HttpApi surface label) | — |
| Python (system) | Test runner, watcher runtime | ✓ | 3.12.3 | venv 3.14.9 (also green) |
| Python venv (project) | Pinned interpreter (E-13) | ✓ | 3.14.9 | system 3.12.3 |
| pytest | Validation Architecture | ✓ | 9.0.3 (system) / 9.2.0 (venv) | — |
| httpx | Client transport | ✓ | 0.28.1 | — |
| pydantic | Schemas/config | ✓ | 2.13.4 | — |
| jq | Stopgap resolver only | ✓ | 1.7 | Removed on WAKE-10 delivery (pure-Python resolver) |
| herdr | Launch workaround / legacy watch mode | ✓ | 0.9.5 | — |
| curl | form_sweep.sh stopgap | ✓ | 8.5.0 | Removed on WAKE-10 delivery |

**Missing dependencies with no fallback:** none.
**Outstanding human step (carried from Phase 9, 09-05):** `hermes gateway restart` + `status` reload before the 12-tool registration takes effect live; the Phase 12 tool-count gate depends on it.

## Validation Architecture

> Mandatory: `workflow.nyquist_validation: true` [VERIFIED: .planning/config.json:27].

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest 9.0.3 (system py3.12.3) — primary; 9.2.0 (venv py3.14.9) equally green (verified 2026-12-08: 128 passed/14 skipped both) |
| Config file | `pytest.ini` (markers `smoke`, `live`) [VERIFIED: pytest.ini:2-4] |
| Quick run command | `env -u PYTHONPATH -u PYTHONHOME /usr/bin/python3 -m pytest tests/test_watcher.py -x -q` |
| Full suite command | `env -u PYTHONPATH -u PYTHONHOME /usr/bin/python3 -m pytest tests/ -q` (offline default; ~6.5 s) |
| Live opt-in | `HERMES_OPENCODE_LIVE=1` (watcher/forms/client/list/subscribe guards), `HERMES_REAL_SMOKE=1` (e2e), `HERMES_PILOT_SMOKE=1` (pilot), `HERMES_WATCH_OPENCODE_SMOKE=1` (watch round-trip) — all verified present in tests/ |
| Conftest | `tests/conftest.py` — repo-first plugin import (`REPO_PLUGIN_DIR` over installed) + `fixture_service` [VERIFIED: tests/conftest.py:8-18] |

### Phase Requirements → Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|--------------|
| WAKE-07 | Cursor: delivered event never re-fires on re-arm (seq/created guard) | unit | `… -m pytest tests/test_watcher.py -k cursor -x -q` | ❌ Wave 0 (extend test_watcher.py or new tests/test_registry.py) |
| WAKE-07 | Registry takeover: two arms → one live waiter; displaced watcher exits labeled non-event | unit | `… -m pytest tests/test_registry.py -k takeover -x -q` | ❌ Wave 0 |
| WAKE-08 | `cancel_watch`: registry mark + SIGTERM; no spurious event wake | unit | `… -m pytest tests/test_registry.py -k cancel -x -q` | ❌ Wave 0 |
| WAKE-08 | `list_watches`: reads registry → JSON string, `alive` via pid probe | unit | `… -m pytest tests/test_registry.py -k list_watches -x -q` | ❌ Wave 0 |
| WAKE-09 | Replay attempt bounded + degradation stated in payload (`catchup` field) | unit (MockTransport) | `… -m pytest tests/test_watcher.py -k replay -x -q` | ❌ Wave 0 |
| WAKE-09 | Live log-route probe (after/follow, log.synced, content-type) | live (opt-in) | `HERMES_OPENCODE_LIVE=1 … -m pytest tests/ -k log_route -q` | ❌ Wave 0 |
| WAKE-10 | Tree closure Python port: 7 cases (recursion, root-excl, isolation, age, unknown-root, missing fields) | unit | `… -m pytest tests/test_tree_watch.py -x -q` | ❌ Wave 0 (port tests/test_session_tree_jq.py:56-86) |
| WAKE-10 | Arm-time sweep: forms AND permissions across root+descendants; E-14 regression (form on child) | unit + live | `… -m pytest tests/test_tree_watch.py -k sweep -x -q` | ❌ Wave 0 |
| WAKE-10 | Role-split: no double-wake (stopgap deleted; one watcher per surface) | unit | `… -m pytest tests/test_tree_watch.py -k no_double -x -q` | ❌ Wave 0 |
| WAKE-11 | Stale: `time.updated` age > threshold → status `stale` + exit 2; default 1800000 | unit (fake clock) | `… -m pytest tests/test_watcher.py -k stale -x -q` | ❌ Wave 0 |
| WAKE-11 | `--until stale` vocabulary accepted by tools.py validation | unit | `… -m pytest tests/test_watcher.py -k until_stale -x -q` | ❌ Wave 0 |
| GATE-01 | Safe-class matcher: allowlist hit/miss, fail-closed on unknown | unit | `… -m pytest tests/test_permission_gate.py -k matcher -x -q` | ❌ Wave 0 |
| GATE-01 | Auto-answer `once` via reply route (MockTransport request construction; 204 handling) | unit | `… -m pytest tests/test_permission_gate.py -k auto_answer -x -q` | ❌ Wave 0 |
| GATE-01 | Check-before-answer (E-21 self-resolved → skip, no reply) | unit | `… -m pytest tests/test_permission_gate.py -k check_before -x -q` | ❌ Wave 0 |
| GATE-01 | Non-safe → wake `gate: "permission"` + escalation; NO auto-answer; AF-7 forms never auto-answered | unit | `… -m pytest tests/test_permission_gate.py -k escalate -x -q` | ❌ Wave 0 |
| GATE-01 | Payload `gate` field + `next_action` naming (form → answer_form; permission → escalation/CLI) | unit | `… -m pytest tests/test_watcher.py -k gate_payload -x -q` | ❌ Wave 0 |
| (deploy) | Tool count = 12 after sync+reload (Phase 12 gate anticipates) | live/manual | `hermes gateway restart && <tool-count check>` | ❌ Phase 12 (TEST-03) |

### Sampling Rate
- **Per task commit:** `env -u PYTHONPATH -u PYTHONHOME /usr/bin/python3 -m pytest tests/test_watcher.py tests/test_registry.py tests/test_tree_watch.py tests/test_permission_gate.py -x -q` (fast, offline)
- **Per wave merge:** `env -u PYTHONPATH -u PYTHONHOME /usr/bin/python3 -m pytest tests/ -q` (full offline suite; skip = failure enforced per Phase 9 acceptance)
- **Phase gate:** full suite green + live opt-ins (`HERMES_OPENCODE_LIVE=1`, watch round-trip) + repo-vs-installed `diff -rq` + sync/reload + **tool-count = 12** verification before any live-test result is accepted (TEST-03 pattern).

### Wave 0 Gaps
- [ ] `tests/test_registry.py` — registry/pidfile/takeover/cancel/list fixtures (tmp_path watches dir) — covers WAKE-07/08
- [ ] `tests/test_tree_watch.py` — port the 7 `session_tree.jq` cases to the Python resolver + sweep/role-split — covers WAKE-10
- [ ] `tests/test_permission_gate.py` — safe-class matcher, MockTransport reply construction, check-before-answer, escalation — covers GATE-01
- [ ] `tests/test_watcher.py` extensions — cursor no-re-fire, stale (fake clock), replay degradation, `gate` payload — covers WAKE-07/09/11 + GATE-01 payload
- [ ] Fake-clock / fake-`time.updated` fixture (stale + cursor age tests must not sleep)
- [ ] Live log-route probe test (opt-in `HERMES_OPENCODE_LIVE=1`) — Wave 0 re-probe of A2
- [ ] No framework install needed (pytest 9 present both interpreters)

## Security Domain

> `security_enforcement: true`, `security_asvs_level: 1`, `security_block_on: "high"` [VERIFIED: .planning/config.json:52-54].

### Applicable ASVS Categories (L1)
| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | No (no new auth surface) | Basic auth to localhost service unchanged (FOUND-02); service.json password runtime-read, never logged |
| V3 Session Management | No | N/A — plugin holds no user sessions |
| V4 Access Control | **Yes** | Permission auto-answer restricted to safe-class allowlist (D-10); `always`/destructive PO-only; AF-7 forms never auto-answered; registry ops confined to the watches dir |
| V5 Input Validation | **Yes** | `session_id` generic `^[A-Za-z0-9_-]+$` [VERIFIED: plugin/watcher.py:137] + strict `ses_` public validator; `requestID` `^per` (live `Permission.ID`); `watch_id` sanitized before registry-filename use (path-traversal guard); `until` vocabulary validated (tools.py:512-516 pattern) |
| V6 Cryptography | No (no new crypto) | Basic auth over localhost HTTP — known limitation, unchanged from Phase 1; no new secrets |

### Known Threat Patterns for This Stack
| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Path steering via session/request/watch ids into URL or registry filenames | Tampering | Generic + strict validators before interpolation; sanitize watch_id; no id ever reaches a path unvalidated |
| Credential leakage via wake payload / logs | Information Disclosure | Payload carries no secrets (`_safe_line` bounds free text); service.json password never logged; probes used `config.resolve_service` |
| Double-answer race (two watchers/actors on one gate) | Repudiation | Registry takeover (one live waiter per watch-id); E-19 role-split; check-before-answer; audit trail of auto-answers in registry/cursor file |
| Stale/wrong-target auto-answer | Repudiation / Spoofing | E-21 check-before-answer (`GET …/permission/{requestID}`; 404 = gone); fail-closed matcher; safe-class `once` only |
| Persistent permission change via `always` | Elevation of Privilege | `always` PO-only (persists project allow-rules per Context7); waiter never sends `always` |
| Registry file corruption / pid recycling | Denial of Service / Spoofing | Atomic tmp+`os.replace`; `os.kill(pid,0)` liveness probe; generation counter; `list_watches` reports dead pids |
| Truncated permission request approved blind | Elevation of Privilege | Defensive guard: fetch full version if a `truncated` key appears (A3/Open Q3) |
| SSE stream abuse (quiet-stream exit-3 escalation) | Denial of Service | Phase 9 invariants kept: `SSE_READ_TIMEOUT_S=25.0`, per-line deadline, heartbeat=liveness; stale poller decoupled from error budget |

**Block-on-high:** any HIGH finding above unmitigated blocks the phase (config `security_block_on: "high"`). The two highest-risk items are the safe-class matcher (A1 — fail-closed until field-verified) and the `always`-persistence boundary (PO-only, enforced in code + tests).

## Sources

### Primary (HIGH confidence — live-verified this session)
- Live OpenCode service 127.0.0.1:49374 (v2.4.5): authenticated root `/openapi.json` (166 paths), route probes (event-log variants, children variants, permission/form/session-list/log routes), `time.updated` shape, event enum (101 types) — 2026-12-08
- `plugin/watcher.py`, `plugin/tools.py`, `plugin/__init__.py`, `plugin/client.py`, `plugin/schemas.py` — current implementation baseline (read this session)
- `.planning/REQUIREMENTS.md`, `.planning/phases/10-watch-lifecycle-ops/10-CONTEXT.md`, `.planning/ROADMAP.md`, `.planning/STATE.md`, `.planning/config.json`, `.planning/MAIN-COURANTE.md` (E-14/E-17/E-18/E-19/E-20/E-21), `.planning/phases/09-event-watch-wake/COVERAGE.md`, `09-RESEARCH.md`, `09-VERIFICATION.md`
- `scripts/session_tree.jq`, `scripts/form_sweep.sh`, `tests/test_session_tree_jq.py`, `tests/conftest.py`, `pytest.ini`
- Test suite execution: 128 passed / 14 skipped on system py3.12.3 AND venv py3.14.9 (2026-12-08)

### Secondary (MEDIUM confidence — authoritative external docs)
- Context7 `/anomalyco/opencode`: `specs/v2/push.md`, `services/site/src/docs/content/permissions.mdx`, `packages/protocol/src/groups/permission.ts`, `packages/core/src/permission.ts` — permission reply contract (`once`/`always`/`reject`, 204, `always` persists rules, `reject` rejects siblings, `truncated` caveat), `GET /api/permission/request` location-keyed listing

### Tertiary (LOW confidence — flagged for validation)
- (none — all phase-critical claims are primary or secondary; unknowns are in the Assumptions Log, not sourced as fact)

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — no new packages; all versions observed on-target this session
- Architecture: HIGH — in-repo baseline read verbatim; route contracts live-verified; patterns grounded in Phase 9's proven contract
- Route verification (D-12): HIGH for existence/shape; MEDIUM for log-replay store behavior (A2)
- Pitfalls: HIGH — field evidence (E-14/17/18/19/20/21) + Phase 9 regression history
- GATE-01 matcher values: LOW→MEDIUM (A1 — fail-closed until field-verified)

**Research date:** 2026-12-08
**Valid until:** 2027-01-07 (30 days, stable in-repo baseline) — EXCEPT experimental-route facts (A2/A3, §1): re-verify after any OpenCode upgrade or within 7 days if a live gate depends on them.
