# Project Research Summary

**Project:** hermes-opencode-bridge — v1.1 "Session Wake & Resume"
**Domain:** Python Hermes Agent plugin — generic OpenCode event subscription/watch/wake-up + resume of an existing OpenCode session in a herdr tab by session ID
**Researched:** 2026-12-06
**Confidence:** HIGH (live-verified primary evidence; MEDIUM seam on carried docs-tier claims)

## Executive Summary

hermes-opencode-bridge v1.1 adds two capabilities to the existing plugin: (1) generic OpenCode event subscription/watch/wake-up beyond the current done/blocked-only watcher, and (2) resume of an existing OpenCode session by session ID inside a herdr tab. Expert practice for both — verified against the live installation (OpenCode v2.4.5, herdr 0.9.5) — is: **finite one-shot watcher processes whose exit IS the notification** (gateway `notify_on_complete` is the primary and only wake channel; `hermes chat` CLI injection is excluded), **arm-time initial-state checks** (because `/api/event` is volatile by contract and `form.*`/`permission.*` events are ephemeral with no replay — the root cause of Gitea issue #5), and **declarative resume via herdr argv passthrough** (`herdr agent start … -- --session <ses_id>`) followed by a **hard verification gate** (`agent_session.value == target`), because OpenCode's `-s` flag continues-or-creates silently and the herdr readiness gate times out on busy targets even when the resume completes.

The recommended approach is **extend, do not replace**: zero new Python dependencies (httpx 0.28.1 / pydantic 2.13.4 / stdlib cover everything); the existing `watcher.py` SSE + API-fallback skeleton keeps its shape and gets a corrected event contract; `watch_session` remains the single arm surface (additive params `event_types`, `loop_through_blocked`, `no_arm_wake` — no second arm tool in v1.1); exactly one new tool ships: `resume_sessions` (10 → 11 tools). All locked decisions are honored and research-confirmed: gateway notify-on-complete as the only wake channel; explicit re-arm contract (`next_action: re-arm watch_session(...)` plus a machine-readable `rearm` field: `drop` / `re-arm-after-answer` / `judge`); bounded-loop watcher as an opt-in contract option (default OFF until field evidence); multi-wake via supervisor re-arming one-shot watchers. Issue #5 (initial-state-safe arming) is confirmed in scope — its mechanism already exists in v1.0; v1.1 makes it contractual with regression tests.

Key risks cluster around **silent wake-loss** and **silent wrong-state**: phantom event types (5 of the current 8 `TERMINAL_EVENTS` entries do not exist in the live enum), future-only arming, quiet-stream deadline/error-budget coupling that kills long watches early, the tool-spawned duplicate watcher runtime that can never wake (observed in production 2026-12-06), blind re-arm on done sessions producing wake loops, resume silently creating new sessions, duplicate writers onto live targets, and repo-vs-installed plugin drift. Each has a concrete prevention in PITFALLS.md mapped to a phase; the highest-leverage fixes (real event enum, contractual arm-time check, quiet-stream hardening) all land in Phase 1.

## Key Findings

### Recommended Stack

**Zero new dependencies.** Both features build entirely on the existing foundation; everything new is stdlib (`argparse`, `json`, `time`, `subprocess`, `pathlib`). The watcher's existing SSE + API-fallback + reconnect plumbing is proven live (issues #2/#3) and gets an extended contract, not a replacement. `client.py` and `config.py` require zero changes.

**Core technologies:**
- **Python 3.12.3 + Hermes plugin SDK:** runtime, unchanged four-file layout (`plugin.yaml`, `__init__.py`, `schemas.py`, `tools.py` + `watcher.py`, `client.py`, `config.py`)
- **httpx 0.28.1:** REST + SSE streaming to `opencode serve` — `client.stream("GET", "/event")` already powers `watcher.py`; sync handlers suffice
- **pydantic 2.13.4:** payload validation, unchanged; new schemas follow the existing dict-schema convention
- **herdr CLI 0.9.5** (opencode integration v13 ≥ 5): launch + resume transport; resume = argv passthrough `-- --session <id>` (herdr 0.9.5 has **no native resume verb**)
- **OpenCode server v2.4.5** (PROJECT.md says 2.4.3 — **bump the doc**): authoritative 101-type event enum via live `/openapi.json`; re-dump and diff at every phase start — never trust cached type lists

### Expected Features

**Must have (table stakes — all P1 for v1.1 launch):**
- **TS-1 Corrected event-type set:** replace phantom entries; done = `session.execution.{succeeded,failed,interrupted}` only; blocked = `form.created` / `permission.asked` (in-stream); never `session.idle` (deprecated) and never `session.status` as completion (ephemeral busy/idle indicator — busy-gating only)
- **TS-2 Wake-on-complete delivery:** watcher runs as a gateway background terminal with `notify_on_complete=true`; every exit (0=matched / 2=timeout / 3=error) produces exactly one wake carrying single-line JSON stdout
- **TS-3 Initial-state-safe arming (Gitea issue #5, High/confirmed):** already-done/blocked sessions exit 0 immediately; contractual regression tests; docs state the native-waiter-only re-arm rule
- **TS-4 Re-arm hints:** `next_action` in `watch_session`/`answer_form` returns distinguishing re-arm-fresh vs drop; machine-readable `rearm` field in the wake payload — the loop-prevention guard, not decoration
- **TS-5 `resume_sessions` tool:** ID recovery (strict `^ses_[A-Za-z0-9_-]+$` validation; herdr `agent list` for live panes, OpenCode `GET /api/session` for historical/closed tabs); herdr relaunch in HERDR mode; prompt-existing-session in API mode (unchanged v1.0 behavior)
- **TS-6 Busy/blocked target guard:** prompt-live-first policy; actionable refusals naming state + next action; never spawn a duplicate TUI client onto a live session

**Should have (differentiators — trigger-gated after validation):**
- **D-1 Bounded loop through `blocked`** (one wake for the whole blocked→done arc) — ships as opt-in flag in Phase 1, default OFF, flip default after field evidence
- **D-2 Wake payload enrichment** (`fired_event` + state snapshot) — minimal fields are contractual in Phase 1; deeper enrichment is trigger-based
- **D-3 Watch registry** (dedupe + takeover lock — re-arm REPLACES, never adds) — build the moment re-arm storms are observed
- **D-4 `cancel_watch`** — ship together with D-3, never half-built

**Defer (v2+):**
- **D-5 Multi-session watch** (needs D-3 first; one finite watcher, one wake naming which session changed)
- **D-6 Durable-log catch-up** (`/api/experimental/session/:id/log?after=&follow=` — experimental endpoint; only if missed-event wakes are observed)
- Wake coalescing/batching (largely handled upstream by gateway turn-queueing)
- Daemon/watch-mode tension (AF-1): any daemon design must emit finite wake units through a gateway-owned path — resolve in planning, never assume

**Anti-features (locked exclusions):** resident daemon watchers (wake = process exit); `hermes chat` CLI injection (`-s` is `--skills`; dual-runner collision); phantom event types; future-only ad-hoc SSE scripts (issue #5 root cause); duplicate TUI clients / blind relaunch; gateway-side push registration (not possible from a plugin); auto-answering forms (issue #5 explicit non-goal).

### Architecture Approach

Extend the existing plugin — no new modules in v1.1. `watcher.py` keeps its proven one-shot SSE + API-fallback skeleton and gains a corrected event contract (real enum, in-stream blocked detection, `fired_event`/`state`/`rearm` payload fields, new flags `--events`/`--loop-through-blocked`/`--no-arm-wake`/`--watch-id`); exit codes 0/2/3 stay unchanged because notify-on-complete semantics depend on exit. `watch_session` becomes the single arm surface (Pattern 7 extend-don't-split; the split trigger for a `watch_events` tool is named: D-5 with per-session `until` lists). One new tool `resume_sessions` reuses the existing helper inventory (`_session_id_from_agent`, `_watch_resolve_session_id`, `_create_bridge_tab`, `_herdr_reachable`, and `launch_session`'s argv shape + `agent get` readiness-poll template).

**Major components:**
1. **`watcher.py`** — detached one-shot waiter: arm-time state check → SSE with server-side `types` filter → API-poll fallback → exit 0/2/3 with single-line stdout JSON
2. **`tools.py`** — `watch_session` (extended params + `next_action` + `wake_requires`), `answer_form` (re-arm hint), NEW `resume_sessions` (ID recovery → guard → tab → start → hard-gate verify)
3. **`schemas.py`** — `WATCH_SESSION_SCHEMA` += 3 optional props; NEW `RESUME_SESSIONS_SCHEMA`
4. **`__init__.py`** — one more registration (10 → 11 tools)
5. **`client.py` / `config.py` / `plugin.yaml`** — unchanged (resume branches on existing `resolve_launch_mode()`)

**Operational prerequisite:** repo `plugin/` is currently AHEAD of the installed copy (phase 19/20 WR/IN review fixes missing from `~/.hermes/plugins/`) — sync + `diff -r` clean + reload + tool-count verification is a gate item before any v1.1 live test (Pitfall 9).

### Critical Pitfalls

1. **Phantom/aspirational event vocabulary** — 5/8 `TERMINAL_EVENTS` entries (`session.execution.{done,completed,finished,canceled,cancelled}`) plus 3 extra filters (`session.updated`, `question.{created,asked}`) do not exist in the live 101-type enum; `until=["idle"|"working"]` can never wake. → Real enum only from live `/openapi.json`; bound the `until` vocabulary to implemented match paths; live-enum regression test. **Phase 1**
2. **Future-only arming (issue #5 class) + fail-open form check** — pre-subscription state is invisible (volatile SSE, ephemeral events); `_has_pending_form()` catches all exceptions → an unverifiable block looks absent. → Contractual arm-time check with regression tests (already-done / already-blocked → immediate exit 0); distinguish confirmed-vs-unconfirmed (retry, then exit 3 or `state.confirmed:false`). **Phase 1**
3. **Quiet-stream fragility** — deadline check and error-budget reset only happen on yielded events; `SSE_READ_TIMEOUT_S=10s` vs an unverified ~15s heartbeat → early exit 3 after ~2.5–3 min on silent sessions. → Live heartbeat probe first (≥5 min); decouple liveness from the error budget; check the deadline on the exception path; silent-stream offline tests. **Phase 1**
4. **Duplicate arm runtime** — the tool's detached Popen watcher copy has DEVNULL stdio, is invisible to the gateway, and can never wake (production-observed 2026-12-06: "doublon détaché tué"); only the gateway-run copy wakes. → Single wake-capable runtime; `wake_requires` field in the armed response; one-process-per-watch invariant (`pgrep` count == 1). **Phase 2**
5. **Silent new-session resume + duplicate writers** — OpenCode `-s` continues-or-creates (a wrong ID silently creates a NEW session); the herdr readiness gate times out on busy targets even when resume completes; `herdr agent list` covers live panes only (the dead-session case is exactly when it's empty). → Hard gate `agent_session.value == target` before `status: ok`; OpenCode-first ID recovery for historical sessions; guard-before-relaunch matrix (form-pending → refuse / live-idle → prompt-existing / live-busy → warn-queue-refuse / dead → relaunch). **Phase 3**

Also mapped: blind re-arm on done → wake loop (**Phase 2**, `rearm` field); resident daemon / CLI-injection detours (**Phase 2**, keep locked, document rationale); repo-vs-installed drift / stale plugin loads (**all phases with live tests, anchor Phase 3**); half-built registry risk (**Phase 4**, ship registry+cancel+takeover together).

## Implications for Roadmap

Based on research, suggested phase structure (matches ARCHITECTURE.md's build order; the two v1.1 workstreams are architecturally independent but share `tools.py`/`schemas.py`/`__init__.py`, and the project's sequential-delegation constraint makes sequential execution the right call):

### Phase 1: Watcher Contract Fix (wake reliability + issue #5)
**Rationale:** The wake side is the first domino — TS-2's wake rides on TS-1's matches (a watcher filtered on phantom events never exits on the real transition, so no wake ever lands), and issue #5 is High/confirmed with a live repro. Lowest cost, highest leverage.
**Delivers:** Corrected event enum (phantoms removed; `DONE_EVENTS`/`BLOCKED_EVENTS` sets); in-stream blocked detection (`form.created`/`permission.asked`); new flags (`--events`, `--loop-through-blocked` opt-in default OFF, `--no-arm-wake`, `--watch-id` passthrough); stdout JSON += `fired_event`/`state`/`rearm` (single line, concise-mode survivable); contractual arm-time check with issue #5 regressions; quiet-stream hardening (heartbeat probe, liveness/error decoupling, deadline on exception path); new `tests/test_watcher.py`; live enum re-dump at phase start.
**Addresses:** TS-1, TS-3 (+ D-1 as opt-in flag, D-2 minimal payload fields)
**Avoids:** Pitfalls 1, 2, 3 (+ phantom-type drift, mock-only false confidence, test orphans)

### Phase 2: Tool Surface + Re-Arm Contract
**Rationale:** The tool layer is a thin passthrough of the Phase-1 contract; the re-arm hints need the wake payload's `rearm` field to distinguish drop vs re-arm (the loop-prevention rule). This phase also removes the production-observed duplicate-runtime footgun before mandatory re-arm discipline multiplies arms per session.
**Delivers:** `watch_session` += `event_types`/`loop_through_blocked`/`no_arm_wake` → argv passthrough; `next_action` in `watch_session` + `answer_form` returns; `wake_requires` field (single wake-capable runtime); README triage (`subscribe_events` = in-call poll, `watch_session` = wake) + documented locked exclusions with rationale; `tests/test_answer_form.py` updated; existing suite stays green (issue #5 acceptance criterion).
**Addresses:** TS-2 (delivery contract completion), TS-4, D-2 contractual fields; documents AF-1/AF-2 exclusions
**Avoids:** Pitfalls 4, 5, 6 (+ UX pitfalls: `status: armed` without wake-capability, ambiguous `next_action`)

### Phase 3: `resume_sessions` (TS-5 + TS-6 in one phase)
**Rationale:** TS-5 requires TS-6 — resume is only safe with a target-state guard, and the guard is ~30 lines on existing helpers. Built third because the milestone headline is wake, Phase 3's `next_action` references the settled watch contract, and sequential execution avoids merge friction on the three shared files.
**Delivers:** New `resume_sessions` handler + `RESUME_SESSIONS_SCHEMA` + registration (10 → 11 tools); ID recovery (strict validation; herdr for live, OpenCode for historical/closed tabs); guard matrix (form-pending → refuse with answer_form-first; live-idle → prompt existing agent; live-busy → warn/queue/refuse; dead → relaunch); herdr relaunch with soft-gate + hard verification (`agent_session.value == target`); API-mode prompt branch unchanged; new `tests/test_resume_sessions.py`; live smoke in a throwaway herdr workspace (closed afterward, verified gone); empirical continue-or-create verification; deployment sync + reload gate anchored here.
**Addresses:** TS-5, TS-6, AF-5
**Avoids:** Pitfalls 7, 8, 9 (+ silent new-session fallback, duplicate writers, stale-load false greens)

### Phase 4: P2 Triggers (gated — not scheduled)
**Rationale:** Registry/cancel/multi-session are pileup-responses; building them before pileups are observed adds surface without evidence (FEATURES MVP deferral). Registry + cancel + takeover must ship together, never half-built (a pidfile without cancel/takeover is worse than none).
**Delivers (on trigger):** D-3 watch registry (takeover lock; `--watch-id` key; stdlib pidfile under `~/.local/state/hermes-opencode-bridge/watches/`); D-4 `cancel_watch` (11 → 12 tools; killed run does not produce a spurious wake); D-1 loop-default flip after field evidence; D-5 multi-session watch (split the tool layer into `watch_events` only if semantics diverge — the watcher argv/JSON contract is designed so `watcher.py` stays untouched); D-6 durable-log catch-up only if missed-event wakes are observed.
**Triggers:** observed re-arm storms / orphan watchers (D-3/D-4); real supervised runs stalling at blocked→done arcs (D-1 flip); concurrent multi-session supervision (D-5); field missed-event wakes (D-6).

### Phase Ordering Rationale

- **Wake before resume:** TS-2's wake depends on TS-1's matches; issue #5 is the milestone's High/confirmed issue; the wake side also produces the `rearm` field that Phase 3's `next_action` wording references.
- **Contract before surface:** Phase 1 settles the watcher's argv/JSON contract that Phase 2 passes through — building the tool layer first would mean reworking it.
- **TS-5 + TS-6 bundled:** resume is only safe with guards; splitting them would ship the footgun.
- **Phase 4 trigger-gated:** prevents registry surface before pileups are observed; the `--watch-id` passthrough and pidfile convention leave room without committing.
- **Sequential across phases:** the two workstreams are independent, but shared files + the sequential-delegation constraint make sequential the right call.

### Research Flags

Phases likely needing deeper research during planning:
- **Phase 4:** the only phase that may need `--research-phase` if/when scheduled — D-6's durable-log endpoint is experimental (under-documented, may change without compatibility guarantees); D-3/D-5 lock/takeover semantics are covered by the opencharly reference but need validation against actual pileup behavior.
- **Phase 1 caveat (probes, not docs research):** two execution-time probes must be FIRST tasks — measure the SSE heartbeat cadence/shape on a quiet session (≥5 min), and re-dump the live `/openapi.json` enum + confirm its auth from the server-root base. If probes contradict research assumptions, re-research the event contract before implementing.

Phases with standard patterns (skip research-phase):
- **Phase 1:** event contract live-verified against `/openapi.json` (101 types); the SSE + API-fallback pattern is already in production.
- **Phase 2:** locked decisions + opencharly/Claude-Code reference behaviors fully researched; tool-surface changes are additive params on existing conventions.
- **Phase 3:** resume mechanism live-verified with 3 herdr probes (idle/busy/control); every helper needed exists in the reuse inventory.

## Confidence Assessment

| Area | Confidence | Notes |
|------|------------|-------|
| Stack | HIGH | Live-verified against the production installation (OpenCode v2.4.5 `/openapi.json`: 166 paths / 101-type enum; herdr 0.9.5 argv passthrough + 3 resume probes); provider-tier MEDIUM claims cross-checked empirically |
| Features | MEDIUM | Seam tiers: context7 MEDIUM, cross-checked against the live enum + upstream schema sources + full-text fetches (opencharly recipe, Claude Code sessions docs); the MVP list is well-grounded, but reference behaviors are analogies, not this plugin's field data |
| Architecture | HIGH | Integration synthesis against plugin source read directly (repo + installed copy; divergence documented); build order and Patterns 1–7 grounded in real code |
| Pitfalls | HIGH | Source-verified (specific lines/constants: `TERMINAL_EVENTS`, `SSE_READ_TIMEOUT_S`, `MAX_CONSECUTIVE_ERRORS`, `_has_pending_form`, Popen shape) + production evidence (issue #5 live repro, 2026-12-06 duplicate-runtime incident); 3 items explicitly flagged UNVERIFIED as Phase-1 probes |

**Overall confidence:** HIGH — the two load-bearing claims (event catalog, resume mechanism) were verified empirically against the live installation on 2026-12-06.

### Gaps to Address

- **SSE heartbeat cadence/shape (UNVERIFIED):** FEATURES records ~15s; `SSE_READ_TIMEOUT_S=10s`. Phase 1 first task: ≥5 min live probe on a quiet session; set the read timeout above cadence × ~1.5 or apply the liveness/error-budget decoupling.
- **`/openapi.json` auth from server-root base (UNVERIFIED):** confirm before building the optional event-type validation hardening; exit 3 with a clear message on unknown types is the fallback design.
- **OpenCode `-s` continue-or-create (empirical open item):** the `agent_session.value == target` hard gate is the architectural containment; Phase 3 acceptance must verify resume of a known-dead session restores the same ID with history intact.
- **Server behavior on unknown `types` param values (UNVERIFIED):** may reject or silently narrow the stream — validate caller-supplied `--events` against the live enum at watcher startup.
- **Repo-vs-installed drift:** the installed copy currently lacks the WR/IN fixes; sync + `diff -r` clean + reload + tool-count verification gates any live-test result acceptance.
- **PROJECT.md version drift:** says OpenCode v2.4.3; the server is v2.4.5 — bump the doc; re-dump the enum at every phase start.
- **Gateway process timeout vs watcher `timeout_ms`:** the pairing must be documented in the arm runbook (gateway timeout ≥ watcher timeout + margin), else the wake arrives as error/killed before the watcher's internal deadline.
- **Stale tab-label collision on resume:** close-old vs reuse-pane is an implementer choice (both reuse existing helpers) — decide in Phase 3 planning.

## Sources

### Primary (HIGH confidence)
- **Live OpenCode server `/openapi.json`** (v2.4.5, 166 paths) — 101-type event enum; prompt/wait/fork/push schemas — fetched 2026-12-06
- **Live herdr probes 2026-12-06** (throwaway workspaces w1C/w1D, closed and verified gone) — busy-target gate timeout, idle-target 3s readiness, `argv:["opencode","--session","ses_…"]`, cwd-insensitive resume
- **Plugin source** — repo `plugin/` + installed copy `~/.hermes/plugins/hermes-opencode-bridge/` (read 2026-12-06; divergence documented) — watcher/tools/schemas baseline
- **Production evidence:** Gitea issue #5 live repro (session `ses_db809647fffe3q9Op7ZK6eEAov`, ad-hoc SSE watcher armed 3 min post-idle); 2026-12-06 duplicate-watcher incident ("doublon détaché tué; seul waiter restant proc_222ba01c8fc3")

### Secondary (MEDIUM confidence)
- Context7 `/anomalyco/opencode` (upstream schema sources: `session-event.ts`, `event.ts`, `permission.ts`) — `session.idle` deprecation, ephemeral form/permission events, volatile `/api/event` contract
- Context7 `/nousresearch/hermes-agent` (gateway-internals docs) — `notify_on_complete`, verbosity modes, `admit_internal_event` receipt semantics
- herdr official docs v0.9.5 `session-state.mdx` — native restore semantics (cross-checked against live probes + `herdr integration status` v13)
- opencharly "git-workflow — watch-and-wake" (full recipe text fetched) — ARM wake, STATE-vs-DELTA, lock/takeover, exit-code taxonomy, measured stall-loop hazard
- code.claude.com/docs/en/sessions (full page fetched) — resume-by-ID lookup order, running-session attach/refuse behavior, duplicate-transcript hazard

### Tertiary (LOW confidence)
- modelcontextprotocol.io/extensions/events + LangChain orchestration docs (search snippets) — cursor/at-least-once delivery, wake coalescing windows — needs validation if D-6 is pursued

### Detailed documents
- `.planning/research/STACK.md` (2026-12-06) — event catalog, resume mechanism, integration surface, locked-decision confirmation
- `.planning/research/FEATURES.md` (2026-12-06) — TS/D/AF landscape, dependency graph, MVP deferrals, prioritization matrix
- `.planning/research/ARCHITECTURE.md` (2026-12-06) — build order, Patterns 1–7, reuse inventory, internal boundaries
- `.planning/research/PITFALLS.md` (2026-12-06) — 9 pitfalls with phase mapping, tech-debt patterns, checklists, recovery strategies

---
*Research completed: 2026-12-06*
*Ready for roadmap: yes*
