# Phase 10 — Discussion seed (pre-read for `/gsd-discuss-phase 10`)

Written 2026-12-08 by the pilot from **live evidence during phase 9**. Purpose: make the discuss
step short — the decisions below are already informed by observed failures, so discuss only has to
confirm or amend them, and to settle the two genuinely open PO questions at the end.

## What phase 9 proved (evidence, not opinion)

1. **A re-arm re-fires old events.** Second wake on the same session matched a historical
   `permission.asked` while the session was `busy` and `/permission` returned `{"data":[]}`.
   Dedupe alone cannot fix this — a persisted **cursor** can.
2. **A hung run is invisible to every event-based watch.** Both sessions stopped updating at
   ~21:00 and stayed frozen for 9 h; two 2 h watches expired silently, twice. `busy: true` is a
   stale marker a dead run never clears. A 30-line `time.updated` poller detected it in 25 min.
3. **A suspended session can be revived without relaunching.** `POST /api/session/{id}/prompt` →
   200, `time.updated` advanced, two assistant messages with tool calls followed. No TUI needed.
4. **There is no abort.** `GET`/`POST` on `abort|interrupt|stop|cancel|prompt` → 404 for the first
   four (prompt works via POST on `/prompt` only, as a turn injection).
5. **Permission wakes are unactionable today** — `list_pending_forms` returns 0 on a
   `permission.asked` wake; there is no tool to answer a permission.

## Decisions to confirm in discuss (already drafted in ROADMAP criteria)

- **10-A** cursor persisted per `(session_id, event-type-set)` under
  `~/.local/state/hermes-opencode-bridge/watches/`; registry **replaces** (pidfile keyed by
  `--watch-id`); `cancel_watch` ships with it (11 → 12 tools).
- **10-B** replay from the cursor: **verify the route first** (`event-log` variants returned
  `400 InvalidRequestError ["sessionID"]` on four probes); fall back to status+form poll and say so
  in the payload; never silently miss events.
- **10-C** `list_pending_permissions` + `answer_permission(once|always|reject)`; payload gains
  `gate: "form" | "permission"` so `next_action` names the right tool.
- **10-D (added 2026-12-08, must-have)** **watch the session tree, not just the root.** A form lives
  on the **subagent** session that asked it: `GET /api/session/<orchestrator>/form` returned `[]`
  while a question was displayed in the TUI, and the orchestrator appeared `idle/succeeded`. The
  watch must resolve `parentID` children, watch their events, and sweep their forms at arm time —
  otherwise every mid-wave question is invisible (observed live; see MAIN-COURANTE E-14).
- **WAKE-11 (candidate, likely belongs here)** liveness as a first-class signal:
  `--until stale --stale-after-ms`, computed from `time.updated` age, so a frozen run wakes the
  pilot instead of expiring quietly.

## Decisions settled by the PO (2026-12-08)

- **Q1 — Permission policy: the pilot auto-answers.** `answer_permission(once)` may be applied by
  the pilot without escalation for the known-safe class (read-only inspection, test runs, git
  status/diff/log). Anything destructive or `always` stays PO-only. Rationale: a gate the pilot
  cannot answer turns every permission into a stall (observed 2026-12-07: wake fired, nothing to
  answer, run frozen).
- **Q2 — Desktop "Watchers" pane: deferred, decided by the pilot.** Phase 10 ships the registry plus
  a `list_watches` tool reading it; the visual pane is **not** in phase 10. Reason: the registry is
  the deliverable and it is readable from the logbook and from `list_watches`; a second surface
  (plugin_api + desktop plugin) is maintenance with no new data. It can be added later with no
  schema change — the pane would only read `list_watches`.

## Out of scope (do not re-open)

Gateway relay / `wake_requests` queue (withdrawn: a wake is a prompt to an existing session),
MQTT, multi-session watch (D-5).
