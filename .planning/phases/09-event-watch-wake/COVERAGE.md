# API Coverage — OpenCode v2.4.5 REST/SSE

> Full coverage by default. Opt-outs are explicit, reasoned decisions.
> Surface grounded in the plugin's actual client calls (`grep -nE '(get|post|stream)\(' plugin/*.py`, 2026-12-07)
> plus the live OpenAPI document. Rows describe the OpenCode server capability, not a specific plan.

| capability | decision | reason |
|---|---|---|
| event subscribe (`GET /event`, `types` filter) | INTEGRATE | |
| event type enum membership (`types` repeated query param) | INTEGRATE | |
| session list (`GET /session`) | INTEGRATE | |
| session get (`GET /session/{id}`) | INTEGRATE | |
| session create (`POST /session`) | INTEGRATE | |
| session prompt (`POST /session/{id}/prompt`) | INTEGRATE | |
| session messages (`GET /session/{id}/message`) | INTEGRATE | |
| pending form list (`GET /session/{id}/form`) | INTEGRATE | |
| form reply (`POST /session/{id}/form/{form_id}/reply`) | INTEGRATE | |
| session command (`POST /session/{id}/command`) | OPT-OUT | not needed yet — slash commands are never sent as prompt text; a later phase may adopt it |
| session abort (`POST /session/{id}/abort`) | OPT-OUT | not needed this milestone — no cancel requirement in v1.1 |
| session delete / share / revert | OPT-OUT | explicitly out of scope — the plugin never deletes or shares sessions |
| permission reply (`POST /session/{id}/permission/{id}/reply`) | OPT-OUT | not needed — AF-7 forbids auto-approving; blocking stays observation-only |
| file read / write / list endpoints | OPT-OUT | not needed — the plugin orchestrates sessions, it does not edit workspace files |
| provider / model / agent config endpoints | OPT-OUT | not needed — agent selection is a launch parameter, config stays OpenCode-owned |
| TUI control endpoints | OPT-OUT | explicitly out of scope — transport is REST/SSE; no TUI client duplication (AF-4) |
| global config / OpenAPI document (`GET /openapi.json`) | INTEGRATE | read-only, used by the live event-enum drift guard |
