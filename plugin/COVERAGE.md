# API Coverage — OpenCode v2.4.5 REST/SSE

> Full coverage by default. Opt-outs are explicit, reasoned decisions.
> Surface grounded in the plugin's actual client calls (`grep -nE '(get|post|stream)\(' plugin/*.py`, 2026-12-07)
> plus the live OpenAPI document. Rows describe the OpenCode server capability, not a specific plan.

| capability | decision | reason |
|---|---|---|
| event subscribe (`GET /event`, `types` filter) | INTEGRATE | |
| event type enum membership (`types` repeated query param) | INTEGRATE | |
| session list (`GET /session`) | INTEGRATE | `prompt_session` (phase 15, WAKE-16) runs exactly one read-only GET after the settle loop resolves (settled or timeout): parentID match against the resolved session id with outcome-falsy fresh children → `fresh_children` [{id, agent, title}]; zero matches, a failed GET, or no resolvable session id → `child_enumeration: "inconclusive"` (never "no delegation", never an error); never writes |
| session get (`GET /session/{id}`) | INTEGRATE | |
| session create (`POST /session`) | INTEGRATE | |
| session prompt (`POST /session/{id}/prompt`) | INTEGRATE | `prompt_session` (phase 15) uses the herdr-first resume exception and never calls this REST prompt route (herdr-only; launch/resume exception — the route historically cannot resume a session blocked on a running shell tool); pinned by `test_prompt_session_never_posts_to_rest_api` |
| session messages (`GET /session/{id}/message`) | INTEGRATE | parent-supervising wake enrichment (WAKE-12/13-03): reads the parent's newest assistant `type:text` parts with `?order=desc` to populate `parent_last_message` + `parent_last_message_id` — bounded to 600 code points with CR/LF stripped, synthetic `idle` entries and `reasoning` parts skipped, omission-only on failure (never a retry, never a fabricated value). Also `read_session_messages` (phase 14, DOE-01..DOE-08): exactly one GET with no query params, client-side newest-first sort by (time.created, id), synthetic idle and non assistant/user types excluded, text verbatim with opt-in `tool_parts` ({name, status} from `state.status`) and `role` filtering, and `last_text_only` returning the newest assistant text untruncated (structured empty when none) — GET-only, never writes, no pagination, no retry. |
| pending form list (`GET /session/{id}/form`) | INTEGRATE | |
| form reply (`POST /session/{id}/form/{form_id}/reply`) | INTEGRATE | |
| session command (`POST /session/{id}/command`) | OPT-OUT | not needed yet — slash commands are never sent as prompt text; a later phase may adopt it |
| session abort (`POST /session/{id}/abort`) | OPT-OUT | not needed this milestone — no cancel requirement in v1.1 |
| session delete / share / revert | OPT-OUT | explicitly out of scope — the plugin never deletes or shares sessions |
| permission reply (`POST /session/{id}/permission/{id}/reply`) | INTEGRATE | GATE-01/D-10: the pilot auto-answers `once` for the pinned safe class only; `always`/`reject` stay PO-only via the answer-permission CLI; forms are never auto-answered (AF-7) |
| file read / write / list endpoints | OPT-OUT | not needed — the plugin orchestrates sessions, it does not edit workspace files |
| provider / model / agent config endpoints | OPT-OUT | not needed — agent selection is a launch parameter, config stays OpenCode-owned |
| TUI control endpoints | OPT-OUT | explicitly out of scope — transport is REST/SSE; no TUI client duplication (AF-4) |
| global config / OpenAPI document (`GET /openapi.json`) | INTEGRATE | read-only, used by the live event-enum drift guard |
| permission get (`GET /session/{id}/permission/{requestID}`) | INTEGRATE | check-before-answer before any reply — a request can self-resolve (E-21) |
| pending permission list (`GET /session/{id}/permission`) | INTEGRATE | surfaces a permission gate; `{"data":[…]}` — an empty list is a CONFIRMED empty, a failed GET is unconfirmed; re-read before ANY permission escalation wake (WAKE-07 corroboration) — both this list and the global list must be confirmed empty to suppress the wake, any unreadable route escalates, GET-only |
| global permission request list (`GET /api/permission/request`) | INTEGRATE | location-keyed pending list behind the `list-permissions` CLI subcommand when no session id is given; also re-read before ANY permission escalation wake (WAKE-07 corroboration) — a request present here escalates, both lists confirmed empty suppresses the wake, any unreadable route escalates, GET-only |
| event log replay (`GET /api/experimental/session/{id}/log?after=&follow=false`) | INTEGRATE | best-effort catch-up only — probes returned `log.synced` alone (A2); the state-check catch-up is the reliable path, stated in the payload |
| children resolution (`GET /session/{id}/children` and variants) | OPT-OUT | NEGATIVE probe 2026-12-08 — no such route exists; descendants come from the `GET /api/session` parentID scan, which IS the mechanism (not a degradation) |
| session liveness input (`session.time.updated`) | INTEGRATE | staleness age for `--until stale` — never event arrival, never an SSE heartbeat |

## Notes

- **SPA trap:** a non-`/api` path can answer `200 text/html` with the HTML app shell — the status code alone never proves a JSON/SSE route. Check `content-type` and parse the envelope; the replay reader enforces this.
- **Experimental stability caveat:** `/api/experimental/*` is not a stability contract. Every use of the event-log route degrades to the state-check catch-up path and says so via the additive `catchup` field.
- **Route-verification rule:** no criterion on a route never called — every row above was probed live on 2026-12-08 against OpenCode v2.4.5.
- This ledger is the plugin's living route contract, not a phase capability matrix — it is never moved back under a phase directory.
- **Permission CLI entry contract (10-11):** both permission subcommands are reachable from `tools.py` at the real `__main__` dispatch — exit 0 + exactly one parseable JSON line on success, exit code 3 + one JSON line on any error (invalid ids, HTTP rejection, unreachable service, usage errors included). Proven by subprocess tests (`tests/test_permission_cli.py`) against a stubbed HTTP seam on an ephemeral port — never by source-text assertions (the WR-05 defect).
- **File payload params (Phase 16, issue #16):** `prompt_file` (prompt_session) and `answers_file` (answer_form) are local UTF-8 file reads inside the handler — no new OpenCode REST route is added, the session prompt and form reply route decisions above are unchanged, and explicit argument params win over file params.
