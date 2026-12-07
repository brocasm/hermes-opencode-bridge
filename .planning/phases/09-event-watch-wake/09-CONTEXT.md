# Phase 9: Event Watch & Wake - Context

**Gathered:** 2026-12-07
**Status:** Ready for planning

<domain>
## Phase Boundary

Hermes wakes exactly once per meaningful terminal event on a watched session, via the agreed wake-delivery contract — generalizing the done/blocked-only watcher into a generic per-session event watch. Scope: WAKE-01 through WAKE-06 (event-type correctness, one-wake-per-exit contract, immediate wake on already-done/blocked arming, explicit re-arm instructions, opt-in bounded-loop watcher, contractual wake payload). Registry dedupe/takeover and cancel_watch belong to Phase 10; log-replay recovery to Phase 10; resume to Phase 11.

</domain>

<decisions>
## Implementation Decisions

### Watch surface & loop opt-in
- **D-01:** Extend the existing `watch_session` tool with new optional parameters (loop mode, enriched payload); do NOT create a separate `watch_events` tool in this phase — **Reversibility:** costly — the tool count is a published contract: WAKE-08 (Phase 10) expects `cancel_watch` to take the plugin from 11 to 12 tools, and the Phase 12 tool-count verification gate depends on it; splitting later would touch the tool registry and every call site.
- **D-02:** `loop_through_blocked` opt-in is a per-call parameter on `watch_session` (default OFF, per WAKE-05/D-1); no persistent config, no global hidden state — each watch carries its own decision.

### Wake payload contract
- **D-03:** Machine-readable re-arm guidance is an enum of exactly two values — `rearm: "re-arm-fresh" | "drop"` — plus a human-readable `next_action` text field for the waking Hermes agent (WAKE-04). No structured rearm object.
- **D-04:** Wake payload state snapshot = minimal useful set: `fired_event`, matched status, `session_id`, session outcome, and pending-form indicator (confirmed/unconfirmed). Deeper enrichment is additive only and must survive single-line JSON in gateway concise mode (WAKE-06).

### Timeout & loop policy
- **D-05:** The bounded-loop watcher's global budget reuses the existing `--timeout-ms` parameter (default 30 min) as the total lifetime of the whole blocked→done arc; no separate `--loop-timeout-ms` knob. One parameter, one semantic: watcher process lifetime.
- **D-06:** Global timeout mid-arc produces exit code 2 plus exactly one wake (WAKE-02) carrying the known arc state (last status, whether blocked was reached) and `rearm: "drop"` — no automatic re-arm; Hermes re-arms explicitly only if it decides to. This prevents re-arm loops on structurally long-blocked sessions.

### Unconfirmed blocked & detection
- **D-07:** Unconfirmed pending-form state (fail-open path) surfaces as an additive `form_confirmed: true|false` field on the blocked result; the status enum stays stable (`done|blocked|timeout|error`). Fail-open must never silently report "not blocked" (WAKE-03); when `form_confirmed: false`, Hermes verifies via `list_pending_forms` before answering.
- **D-08:** Blocked detection is dual-path: in-stream `form.created` / `permission.asked` events are the primary detection (WAKE-01), and the API form check remains as fallback (SSE drops, arm-time already-blocked check per WAKE-03). `form_confirmed` covers API-error cases. WAKE-01 removes phantom event types; it does not remove the existing API fallback.

### the agent's Discretion
- Source of truth for the live-enum regression test (WAKE-01): frozen fixture snapshot of the live 101-type enum vs live probe against a running installation — planner/researcher choose within the real-tests constraint.
- Exact JSON field names beyond the contractual vocabulary above (`rearm`, `next_action`, `form_confirmed`, `fired_event`).

### Folded Todos
- **"Subscribe to OpenCode events with session watcher and wake-up on fire"** (`.planning/todos/pending/2026-12-06-opencode-event-subscription-watch-and-wakeup.md`) — generic per-session event watch with contractual wake delivery; this is exactly the Phase 9 goal (WAKE-01/02/06). Folded into scope.
- **"watch_session: wake immediately when armed after session is already done/blocked"** (`.planning/todos/pending/2026-12-06-watch-session-initial-state-wake-gitea-issue-5.md`) — Gitea issue #5 acceptance criteria; maps 1:1 to WAKE-03 (arm-time API state check → exit 0 on match; confirmed vs unconfirmed pending-form distinction). Folded into scope.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Phase scope & requirements
- `.planning/ROADMAP.md` — Phase 9 details: goal, 6 success criteria, requirements mapping (WAKE-01..06)
- `.planning/REQUIREMENTS.md` — § v1.1 Event watch & wake: WAKE-01..WAKE-06 full text; v2 notes (D-1 loop default flip, D-5 multi-session watch) that bound this phase
- `.planning/PROJECT.md` — wake-delivery contract agreed 2026-12-06 (Kirosbr, LOCKED): notify-on-complete primary; explicit re-arm instruction; bounded loop across blocked→done; Out of Scope anti-features AF-1..AF-7 (no resident daemon, no `hermes chat` CLI injection, no phantom event types, native-waiter-only re-arm, no duplicate TUI clients, no gateway-side push from plugin, no auto-answering forms)

### Current implementation (what Phase 9 generalizes/fixes)
- `plugin/watcher.py` — current done/blocked-only waiter: `TERMINAL_EVENTS` map (contains the phantom types WAKE-01 removes: `session.execution.{done,completed,finished,canceled,cancelled}`), subscribed filter types include phantoms (`session.status`, `session.updated`, `question.created`, `question.asked`), `_has_pending_form` fails open returning False (WAKE-03 fix target), exit codes 0/2/3, API fallback `_check_api`, SSE iteration `_iter_sse`
- `plugin/tools.py` — `watch_session` (~l.390, returns `{handle, pid, command, watch_mode}`), `answer_form` (~l.161, needs `next_action`/`rearm` per WAKE-04), `subscribe_events` (~l.200, one-shot poll — stays), `_api_session_status`, ID validation helpers
- `plugin/client.py` — httpx client builder (Basic auth from `~/.config/opencode/service.json` at runtime)

### Issue context
- `.planning/todos/pending/2026-12-06-watch-session-initial-state-wake-gitea-issue-5.md` — Gitea issue #5 acceptance criteria (WAKE-03)
- `.planning/todos/pending/2026-12-06-opencode-event-subscription-watch-and-wakeup.md` — original watch/wake request folded into this phase

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `plugin/watcher.py` — detached SSE waiter with contractual exit codes (0=matched / 2=timeout / 3=error); API-fallback polling; session-id validation regex; single-line JSON stdout already printed by `main()`
- `plugin/tools.py` — `watch_session` tool shell (handle/pid/command return), herdr bridge helpers (not needed this phase but constrain nothing here), `_api_session_status` mapping
- `plugin/client.py` — `build_client()` with runtime service.json auth

### Established Patterns
- Wake = process exit through gateway notify-on-complete; never a resident daemon (AF-1)
- Tools return JSON strings; strict id validation before any API path interpolation (WR-01 defense in depth)
- Tests: offline suite green by default + opt-in live smoke (pytest markers, TEST-01/02 pattern) — Phase 9 regression tests follow the same split; live-enum drift guard must run against the real installation per PROJECT.md testing constraint

### Integration Points
- `watch_session` (tools.py) — new params (`loop_through_blocked`) flow through to the watcher CLI invocation
- `watcher.py run()/main()` — event-type table (phantom removal), loop mode state machine (blocked → wait form resolution → listen until done/timeout), payload fields (`fired_event`, `rearm`, `next_action`, `form_confirmed`, outcome snapshot)
- `answer_form` (tools.py) — must return explicit `next_action` (re-arm-fresh vs drop) per WAKE-04
- Gateway background terminal with `notify_on_complete=true` — the only wake path (WAKE-02)

</code_context>

<specifics>
## Specific Ideas

No specific references beyond the locked wake-delivery contract (PROJECT.md, 2026-12-06) and Gitea issue #5. The user selected all recommended options in the discussion; no "I want it like X" moments.

</specifics>

<deferred>
## Deferred Ideas

None new — discussion stayed within phase scope. v2 items (daemon mode, multi-session watch, wake coalescing, loop default flip) are already tracked in REQUIREMENTS.md § v2 and remain out of this phase.

### Reviewed Todos (not folded)
- **"Resume HERDR OpenCode session by session ID"** (`.planning/todos/pending/2026-12-06-resume-herdr-opencode-session-by-session-id.md`) — belongs to Phase 11 (RESUME-01/02); matched Phase 9 by keywords only.
- **"Prevent throwaway wrapper scripts; add generic tool dispatcher"** (`.planning/todos/pending/2026-12-06-generic-tool-dispatcher-no-throwaway-wrappers.md`) — separate Active requirement in PROJECT.md with no WAKE requirement mapping; not in Phase 9 scope.

</deferred>

---

*Phase: 9-Event Watch & Wake*
*Context gathered: 2026-12-07*
