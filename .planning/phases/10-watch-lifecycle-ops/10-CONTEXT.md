# Phase 10: Watch Lifecycle Ops - Context

**Gathered:** 2026-12-08
**Status:** Ready for planning

<domain>
## Phase Boundary

Watch lifecycle ops for the Hermes↔OpenCode bridge: cursor-safe watching with registry takeover and cancellation (WAKE-07/08), durable replay catch-up from a live-verified event-log route (WAKE-09), answerable permission gates (GATE-01) — plus two PO additions grounded in field evidence: **session-tree coverage** (WAKE-10: the watch covers the full parentID descendant tree, because forms/permissions live on sub-agent sessions) and **liveness as a first-class signal** (WAKE-11: `--until stale --stale-after-ms` computed from `time.updated` age). Tool count: measured base 10 → **12** at phase end (`cancel_watch` + `list_watches`). Out of scope (PO-withdrawn/settled): gateway-side relay/wake queue, MQTT, multi-session watch (D-5), desktop "Watchers" pane (Q2 — deferred; `list_watches` is its data source). Session resume belongs to Phase 11.

</domain>

<decisions>
## Implementation Decisions

### Scope & requirement IDs
- **D-01:** Tree-watch gets its own requirement ID **WAKE-10** (new, added to REQUIREMENTS.md); liveness gets **WAKE-11** (new). Phase 10 requirements = WAKE-07, WAKE-08, WAKE-09, WAKE-10, WAKE-11, GATE-01. — **Reversibility:** costly — requirement IDs are the traceability anchors: PLAN frontmatter, the REQUIREMENTS traceability table, and verifier cross-references all cite them; renaming post-planning breaks ID accounting.
- **D-02:** Tool-count wording corrected to measured truth: the registry holds **10 tools today** (repo AND installed: answer_form, close_session, health_check, launch_session, list_pending_forms, list_sessions, oneshot_session, pilot_workflow, subscribe_events, watch_session); Phase 10 ships **12** (10 + `cancel_watch` + `list_watches`). The earlier "11 → 12" wording (ROADMAP criterion 3; 09-CONTEXT D-01) was off-by-one against the measured registry. The Phase 12 tool-count gate must expect **12**. — **Reversibility:** one-way — tool count is a published contract (09-CONTEXT D-01); the Phase 12 verification gate and the README document it; a wrong count propagates into live gates.
- **D-03:** No desktop "Watchers" pane in Phase 10 (PO Q2): the registry plus the `list_watches` tool is the deliverable; the pane can be added later with no schema change (it would only read `list_watches`).

### Tree watch (WAKE-10)
- **D-04:** The watch covers the **full recursive descendant tree** via parentID chains (PO: "l'ARBRE"), not just direct children: resolve children at arm time, listen to their events (the same real-event enum as WAKE-01 — no phantom types), and sweep both forms AND permissions on every tree member at arm time. **Prototype exists (E-20, commit `827d5b1`):** `scripts/session_tree.jq` (parentID closure resolver, 12 levels, root excluded, missing `time.updated` = fresh) + `scripts/form_sweep.sh <root_session_id> [interval_s] [max_hours]` (scoped sweep CLI, JSON output) + `tests/test_session_tree_jq.py` — Phase 10 productizes these into `watcher.py`; do not re-invent tree traversal.
- **D-05:** The children-resolution route must be **live-verified against the running service before planning success criteria** (same constraint as the WAKE-09 event-log route): no criterion on a route never called. Fallback if no working children route exists: a session-list scan (`GET /api/session` carries parentID per session — researcher verifies); any degradation is stated in the payload, never silent.
- **D-06:** Field evidence (2026-12-08, MAIN-COURANTE E-14): `GET /api/session/<orchestrator>/form` = `[]` and `/permission` = `[]` while a question was displayed in the TUI; the form `frm_2548b08ee0016MlQZkMpkbi0aj` lived on child session `ses_dab7cdc71ffeofVhJlbTKvRTUi`. A watch rooted only at the orchestrator misses every mid-wave question.

### Liveness / stale (WAKE-11)
- **D-07:** `--until stale` with `--stale-after-ms`, **default 30 min** (PO decision; aligned with the Phase 9 `--timeout-ms` 30-min default), computed from **`time.updated` age** — not from event arrival. A frozen run wakes the pilot instead of expiring silently.
- **D-08:** Stale wake mapping: **additive status value `stale`** carried with **exit code 2** (timeout family; the WAKE-02 exit-code contract 0/2/3 stays unchanged) in the single-line JSON payload. Precedent: Phase 9 added `matched` as an additive alias without breaking the `done|blocked|timeout|error` vocabulary.
- **D-09:** Field evidence (2026-12-07/08): a run frozen ~9 h produced **zero events**; two 2 h watches expired silently; `busy: true` is a stale marker a dead run never clears; a 30-line `time.updated` poller detected the freeze in 25 min.

### Permission gates (GATE-01, PO Q1 settled)
- **D-10:** The pilot **auto-answers `once`** for the known-safe class only: read-only inspection, test runs, `git status/diff/log`. `always` stays PO-only; anything destructive stays PO-only. AF-7 (never auto-answer *forms*) remains in force — Q1 covers *permissions* only.
- **D-11:** The waiter payload gains `gate: "form" | "permission"` so `next_action` names the right tool (`answer_form` vs `answer_permission`).

### Route-verification constraint (PO, locked)
- **D-12:** No success criterion on a route never called. Before planning: (a) the event-log route for WAKE-09 replay — four probe variants returned `400 InvalidRequestError ["sessionID"]`; probe `/api/session/event-log`, nested variants, `after`/`follow`; record the confirmed contract plus the `200 text/html` SPA trap in `plugin/COVERAGE.md`; (b) the children-resolution route for WAKE-10 (D-05). Graceful degradation (API status+form poll) must be stated in the payload — never silently miss events.

### Carried from Phase 9 (09-CONTEXT.md D-01..D-08 — locked, not re-opened)
- Wake = process exit via gateway notify-on-complete; no resident daemon (AF-1).
- Exit codes 0=matched / 2=timeout / 3=error; single-line JSON stdout.
- `rearm: "re-arm-fresh" | "drop"` enum + human-readable `next_action`; payload minimal and additive (`fired_event`, status, `session_id`, outcome, `form_confirmed`).
- `loop_through_blocked` per-call, default OFF; `--timeout-ms` is the total arc budget.
- Dual-path detection: in-stream events primary, API checks fallback; fail-open never silently reports "not blocked".
- Registry/cursor location: `~/.local/state/hermes-opencode-bridge/watches/`, stdlib pidfile keyed by `--watch-id`; the registry **replaces, never adds**.

### the agent's Discretion
- Cursor persistence format (file layout, sequence-vs-timestamp choice) under the watches dir.
- Stale-detection polling cadence and `time.updated` fetch mechanics (researcher/planner pick within live-verified routes).
- Exact JSON field names beyond the contractual vocabulary (`gate`, `stale`, `rearm`, `next_action`, `form_confirmed`, `fired_event`).
- `list_watches` output shape (reads the registry; JSON string per tool convention).

### Folded Todos
- **"Bridge has no way to answer a permission prompt (only forms)"** (`.planning/todos/pending/2026-12-07-permission-prompts-not-answerable.md`) — exactly GATE-01/10-C: `list_pending_permissions` + `answer_permission(once|always|reject)` + the `gate` payload field. Folded into scope.
- **"watch_session spawns an untracked waiter, so no wake ever fires"** (`.planning/todos/pending/2026-12-07-watch-session-untracked-waiter-no-wake.md`) — exactly WAKE-07/08: registry takeover + persisted cursor + `cancel_watch`. Folded into scope.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Phase scope & requirements
- `.planning/ROADMAP.md` — Phase 10 details: goal, 7 success criteria (1–5 original + 6 tree + 7 liveness), requirements mapping (WAKE-07..11, GATE-01)
- `.planning/REQUIREMENTS.md` — § v1.1 Watch lifecycle ops: WAKE-07/08/09/10/11 + GATE-01 full text; § v2 (D-5 multi-session watch) and Out of Scope bound this phase
- `.planning/PROJECT.md` — wake-delivery contract agreed 2026-12-06 (Kirosbr, LOCKED); anti-features AF-1..AF-7 (esp. AF-1 no resident daemon, AF-7 no auto-answering forms)

### Field evidence & rewrite rationale
- `.planning/phases/10-watch-lifecycle-ops/10-DISCUSSION-SEED.md` — 5 live observations from phase 9 execution (stale re-fire, 9 h frozen run, suspend/revive via POST /prompt, no abort route, unanswerable permission wakes) + PO decisions Q1/Q2
- `.planning/phases/10-watch-lifecycle-ops/10-REWRITE-NOTES.md` — revised scope 10-A/10-B/10-C, gateway-relay withdrawal rationale, event-log route 400 history
- `.planning/MAIN-COURANTE.md` — E-14: tree-watch field evidence (form on a child session while the orchestrator reported empty)

### Prior phase context (locked decisions)
- `.planning/phases/09-event-watch-wake/09-CONTEXT.md` — D-01..D-08 (wake-contract vocabulary; its "11 → 12 tools" note is superseded by the measured 10 in D-02 above)
- `.planning/phases/09-event-watch-wake/09-VERIFICATION.md` — what Phase 9 actually delivered (watcher event table, payload contract, deployment gates)

### Current implementation
- `plugin/watcher.py` — SSE waiter: `--until` currently done|blocked only (no stale), no parentID resolution anywhere, exit codes 0/2/3, `_check_api` fallback, single-line JSON stdout
- `plugin/tools.py` — 10 registered tools (watch_session, answer_form, subscribe_events, list_pending_forms, …); the new tools land here (cancel_watch, list_watches, list_pending_permissions, answer_permission)
- `plugin/client.py` — httpx Basic-auth client from `~/.config/opencode/service.json` at runtime (FOUND-02)
- `plugin/COVERAGE.md` — records confirmed route contracts; the event-log route confirmation + `200 text/html` SPA trap land here (10-B)
- `scripts/session_tree.jq` + `scripts/form_sweep.sh` + `tests/test_session_tree_jq.py` — official stopgap assets (E-20, `827d5b1`): tested parentID closure resolver + scoped form/permission sweep; WAKE-10 productizes them into the watcher
- `tests/` — offline suite green by default + opt-in live suites (TEST-01/02 pattern); live-enum drift guard exists (WAKE-01)

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `plugin/watcher.py` — detached SSE waiter with contractual exit codes, `_check_api` fallback polling, session-id validation regex, single-line JSON stdout via `main()`; tree/stale/cursor logic extends `run()`
- `plugin/tools.py` — tool shell patterns (JSON-string returns, strict id validation), herdr bridge helpers, `_api_session_status` mapping
- `plugin/client.py` — `build_client()` with runtime service.json auth; reusable for permission/log probes
- **Tree resolution prototype (E-20, `827d5b1`)** — `scripts/session_tree.jq` resolves the parentID closure (12 levels, root excluded, missing `time.updated` = fresh); `scripts/form_sweep.sh <root_session_id> [interval_s] [max_hours]` sweeps forms/permissions across a scoped project tree (PO correction: the tree of the concerned project, not all agents); covered by `tests/test_session_tree_jq.py`. WAKE-10 must productize these semantics into `watcher.py` (single watch covering the tree) rather than re-implement traversal.

### Established Patterns
- Wake = process exit through gateway notify-on-complete; never a resident daemon (AF-1) — WAKE-11 stale detection must stay inside the finite waiter process
- Registry replaces, never adds (pidfile keyed by `--watch-id`) — cursor + takeover ship together (WAKE-07)
- Offline suite green by default + opt-in live smoke; skip = failure enforced in acceptance gates
- Additive contract evolution: new status/field values extend the vocabulary without breaking existing consumers (Phase 9 `matched` alias precedent)

### Integration Points
- `watch_session` (tools.py) — new params: tree resolution at arm time, `--until stale`, `--stale-after-ms`; flows through to the watcher CLI invocation
- `watcher.py run()` — cursor read/write per `(session_id, event-type-set)`, tree fan-out (children events + arm-time form/permission sweep), stale detection from `time.updated` age
- `tools.py` — new: `cancel_watch`, `list_watches`, `list_pending_permissions`, `answer_permission` (10 → 12 tools)
- Wake payload — additive `gate: "form" | "permission"`, status `stale`; `rearm`/`next_action` guidance per Phase 9 D-03/D-04
- Registry dir `~/.local/state/hermes-opencode-bridge/watches/` — new persistent surface
</code_context>

<specifics>
## Specific Ideas

PO field-evidence anchors (must appear in plan acceptance): form `frm_2548b08ee0016MlQZkMpkbi0aj` on child session `ses_dab7cdc71ffeofVhJlbTKvRTUi` while the orchestrator `/form` and `/permission` returned `[]` (2026-12-08); the 9 h frozen run with zero events and two silent 2 h watch expirations (2026-12-07); the stale `permission.asked` re-fire on re-arm (2026-12-07).

</specifics>

<deferred>
## Deferred Ideas

- **Desktop "Watchers" pane** — PO Q2: deferred out of Phase 10; `list_watches` is its future data source, no schema change needed (`.planning/todos/pending/2026-12-07-desktop-watcher-status-view-in-plugin.md`)
- **Multi-session watch (D-5)** — v2; the prerequisite registry ships in this phase (WAKE-07/08)
- **Gateway-side relay / wake queue** — withdrawn by PO (the gateway cannot host a long-lived consumer nor wake a Hermes session); do not re-open
- **MQTT** — out of scope (no client in Hermes)
- **Generic tool dispatcher** — separate Active requirement, no WAKE mapping (`.planning/todos/pending/2026-12-06-generic-tool-dispatcher-no-throwaway-wrappers.md`)

### Reviewed Todos (not folded)
- **"Subscribe to OpenCode events with session watcher and wake-up on fire"** — folded into Phase 9 (WAKE-01/02/06), delivered; matched Phase 10 by keywords only.
- **"watch_session: wake immediately when armed after session is already done/blocked"** (Gitea issue #5) — folded into Phase 9 (WAKE-03), delivered.
- **"Resume HERDR OpenCode session by session ID"** — belongs to Phase 11 (RESUME-01/02).

</deferred>

---

*Phase: 10-Watch Lifecycle Ops*
*Context gathered: 2026-12-08*
