# Phase 10 — Plan Outline (Watch Lifecycle Ops)

**Created:** 2026-12-08
**Mode:** mvp · **TRACER_MODE:** on · **REVERSIBILITY_GATES:** on · **Granularity:** fine · **Chunked:** outline-only (no PLAN.md written yet)
**Requirements (all 6 must be covered):** WAKE-07, WAKE-08, WAKE-09, WAKE-10, WAKE-11, GATE-01
**Tool contract:** 10 registered today (verified: `grep -v '^\s*#' plugin/__init__.py | grep -c 'ctx.register_tool('` → 10) → **12** at phase end (D-02, one-way).

---

## Coverage Map — ROADMAP success criteria → plan

| ROADMAP SC | Requirement | Plan(s) | Carried by |
|---|---|---|---|
| SC1 cursor: re-arm resumes after the cursor, delivered event never re-fires | WAKE-07 | 10-01 | cursor file + skip guard |
| SC2 registry replaces, never adds: two arms → one live waiter | WAKE-07 | 10-02 | generation + takeover |
| SC3 `cancel_watch` + `list_watches`, 10 → 12, no spurious wake | WAKE-08 | 10-02 (ships), 10-08 (count gate) | registered tools + deploy gate |
| SC4 missed events recoverable (verified route, stated degradation) | WAKE-09 | 10-07 | bounded log replay + `catchup` |
| SC5 permission gates answerable (`gate: "form" \| "permission"`) | GATE-01 | 10-06 | safe-class `once` + escalation |
| SC6 tree coverage (arm-time closure, events, form+permission sweep) | WAKE-10 | 10-03 (events), 10-04 (sweep) | ported resolver + stopgap deletion |
| SC7 liveness/stale (`--until stale --stale-after-ms`, status `stale`, exit 2) | WAKE-11 | 10-05 | independent stale poller |

---

## Plan Outline

| Plan ID | Objective | Wave | Depends On | Requirements |
|---|---|---|---|---|
| 10-01 | Per-watch registry entry + cursor: arm records `pid`/`session_id`/`until`/`generation` under `~/.local/state/hermes-opencode-bridge/watches/`, advances a cursor on each accepted event, and a re-arm resumes *after* it — tracer: one done event delivered exactly once across two arms of the same `watch_id` | 1 | — | WAKE-07 |
| 10-02 | Registry takeover + the two new registered tools: re-arm replaces the entry (generation+1) and the displaced waiter exits as additive status `cancelled` / exit 2 / `rearm: drop`; `cancel_watch` (mark + liveness-probe-then-SIGTERM) and `list_watches` (registry JSON with `alive` per pid) take the plugin 10 → **12** tools | 2 | 10-01 | WAKE-07, WAKE-08 |
| 10-03 | Tree event coverage: pure-Python parentID closure in `watcher.py` ported from `scripts/session_tree.jq` (12 levels, root excluded, `time.updated` freshness, no jq) + SSE fan-out filtered to root ∪ descendants + re-resolution on reconnect and root `session.created` — tracer: a done event on a child session wakes the root watch | 3 | 10-02 | WAKE-10 |
| 10-04 | Tree arm-time gate sweep: forms AND permissions on root + every descendant, blocked wake naming the owning session (E-14 regression: `frm_2548b08ee0016MlQZkMpkbi0aj` on `ses_dab7cdc71ffeofVhJlbTKvRTUi` while the root reports `[]`), degraded `tree.coverage` stated in the payload; delete `scripts/session_tree.jq`, `scripts/form_sweep.sh`, `tests/test_session_tree_jq.py` (E-19/E-20 role-split) | 4 | 10-03 | WAKE-10 |
| 10-05 | Liveness: `--until stale` + `--stale-after-ms` (default 1800000) wake additively as status `stale` on exit 2 from `time.updated` age, polled on its own cadence decoupled from the SSE error budget — tracer: a frozen fixture crossing the threshold yields exactly one single-line stale wake with plugin-authored `next_action` | 5 | 10-02 | WAKE-11 |
| 10-06 | Answerable permission gates: in-stream/swept `permission.asked` → check-before-answer (`GET /session/{id}/permission/{rid}`, 404 = gone) → safe-class `once` reply (204) with no wake; non-safe and any `always` wake PO-only with `gate: "permission"` steering `next_action`; `gate: "form"` keeps `answer_form` (AF-7 forms never auto-answered); `answer-permission`/`list-permissions` CLI subcommands (not registered — count stays 12) | 6 | 10-04, 10-05 | GATE-01 |
| 10-07 | Missed-event catch-up: bounded durable-log replay from the persisted cursor (`GET /api/experimental/session/{id}/log?after=<last_seq>&follow=false`, content-type guarded against the `200 text/html` SPA trap), additive `catchup: "log-replay" \| "state-check" \| "none"` in the payload, never silent; opt-in live route probe (`-k log_route`) | 7 | 10-01 | WAKE-09 |
| 10-08 | Documentation + deploy/acceptance gate: move the route ledger from `.planning/phases/09-event-watch-wake/COVERAGE.md` to `plugin/COVERAGE.md` with the D-12 rows (permission reply flipped to INTEGRATE for safe-class `once`; log replay best-effort; children route NEGATIVE; SPA trap; `time.updated`), README 12-tool contract + new watch params/gates + multi-select joined-string note (E-18), then full offline suite + live opt-ins + repo→installed `diff -rq` + tool-count = 12 | 8 | 10-01, 10-02, 10-03, 10-04, 10-05, 10-06, 10-07 | WAKE-08 |

**Plan count: 8.**

---

## Serialization note (why every wave is sequential)

Every plan except 10-08 edits `plugin/watcher.py`, and 10-01/10-02/10-05/10-06/10-07 also edit `plugin/tools.py`; 10-01/10-02/10-05/10-06 edit `plugin/schemas.py`. File overlap forces one plan per wave — no parallel lanes in this phase. `depends_on` lists only technical prerequisites; the wave numbers already encode the file-conflict bumping.

## Files touched (all git-tracked or explicitly new)

`plugin/watcher.py`, `plugin/tools.py`, `plugin/__init__.py`, `plugin/schemas.py`, `plugin/README.md`, `plugin/COVERAGE.md` (new — move target), `scripts/session_tree.jq` (delete), `scripts/form_sweep.sh` (delete), `tests/test_session_tree_jq.py` (delete), `tests/test_watcher.py` (extend), `tests/test_registry.py` (new), `tests/test_tree_watch.py` (new), `tests/test_permission_gate.py` (new). No new packages (10-RESEARCH §Standard Stack: stdlib + existing httpx/pytest only).

## Phase-level artifacts the plans must declare

- New registered tools: `cancel_watch`, `list_watches` (→ 12 total).
- New CLI subcommands (not registered): `answer-permission`, `list-permissions` (mirror the existing `watch` dispatch).
- New watcher flags: `--watch-id`, `--tree`, `--stale-after-ms`; `--until` gains `stale`.
- New tools.py params on `watch_session`: `watch_id`, `tree`, `stale_after_ms`.
- New payload additive fields (after the contractual ten): `gate`, `catchup`, `tree`, `auto_answered`, `permission_id`; new status values `stale`, `cancelled` (exit 2 only).
- New persistent surface: `~/.local/state/hermes-opencode-bridge/watches/registry.json` + `<watch_id>.cursor.json`.
- New Python symbols: `resolve_tree` (closure port), `pid_alive`, registry read/write helpers, `is_safe_class`, safe-class answer helper, `replay_catchup`, `stale_age_ms`.
- Deletions: `scripts/session_tree.jq`, `scripts/form_sweep.sh`, `tests/test_session_tree_jq.py`; `plugin/COVERAGE.md` is a move (source deleted at the old `.planning/phases/09-event-watch-wake/` path).

---

## Fallback edge allocation (13/13 — none dropped)

Per `specless_probe_fallback` (no SPEC.md; all 13 probe edges `unresolved`), each edge becomes an **explicit flagged assumption** in the owning plan's `must_haves`, never auto-resolved by backstop.

| # | Edge (verbatim gist) | Requirement | Plan that must author it |
|---|---|---|---|
| 1 | adjacency: two watches with equal `(session_id, event-type-set)` — merge, collide, or separate? | WAKE-07 | 10-01 |
| 2 | empty: registry empty / single-element / null cursor | WAKE-07 | 10-01 |
| 3 | ordering: equal sequences — is resume order specified and stable? | WAKE-07 | 10-01 |
| 4 | unclassified — cancel during active SSE stream / cancel of already-dead pid / concurrent cancels | WAKE-08 | 10-02 |
| 5 | concurrency: replay interrupted or parallel with a live waiter — what is guaranteed? | WAKE-09 | 10-07 |
| 6 | unclassified — cycle in parentID chain / root session also watched separately / descendant created mid-watch | WAKE-10 | 10-03 (closure+mid-watch), 10-04 (root-also-watched role-split) |
| 7 | boundary: exactly at `stale-after-ms` threshold — and one step either side | WAKE-11 | 10-05 |
| 8 | precision: clock source for `time.updated` age — monotonic vs wall, timezone, missing `time.updated` default | WAKE-11 | 10-05 |
| 9 | adjacency: permission arriving same tick as a form on the same session | GATE-01 | 10-06 |
| 10 | empty: zero pending permissions at arm time | GATE-01 | 10-06 |
| 11 | encoding: `requestID`/`action` string comparison — exact bytes vs normalized | GATE-01 | 10-06 |
| 12 | ordering: multiple pending permissions — which is answered first, is it stable? | GATE-01 | 10-06 |
| 13 | concurrency: two actors answer the same `requestID` (E-21 self-resolved race) | GATE-01 | 10-06 |

## Planned prohibitions (descriptor-less, `must_haves.prohibitions`, never auto-dismissed)

- **10-01:** never re-fire an event already covered by the cursor; never write registry/cursor files outside `~/.local/state/hermes-opencode-bridge/watches/`.
- **10-02:** never signal a pid before an `os.kill(pid, 0)` liveness probe; never let two arms leave two live waiters.
- **10-03:** never include another project's sessions in the closure; never watch the root twice in the sweep set (E-19 role-split).
- **10-04:** never leave `form_sweep.sh`/`session_tree.jq` alive once the tree watch ships (double-wake hazard).
- **10-05:** never infer staleness from event arrival or SSE heartbeats (only `time.updated` age); never introduce a new exit code beyond 0/2/3.
- **10-06:** never auto-answer a form (AF-7); never send `always` or `reject` automatically; never reply without check-before-answer.
- **10-07:** never treat `200 text/html` as a working route; never skip catch-up silently when replay is unavailable.
- **10-08:** never publish a tool count other than 12; never accept a live result before repo→installed sync + reload.

---

## Flags to surface when the PLANs are written

1. **MVP user-story shape:** the ROADMAP Phase 10 Goal is a long prose sentence, not `As a / I want to / so that`. Each PLAN.md will derive a user story from that Goal (not invent scope); per `planner-mvp-mode.md` this deviates from a `/gsd-mvp-phase`-supplied story — surface it to the user at plan-write time rather than blocking this outline.
2. **A5 / D-02 (one-way):** GATE-01 ships without a 13th/14th registered tool (waiter-internal safe-class answer + `answer-permission`/`list-permissions` CLI subcommands). Needs PO confirmation when 10-06 is written; re-opening D-02 is a PO decision, not an executor's.
3. **A1:** safe-class `action`/`resources` values are unobserved — 10-06 carries the field-verification task; matcher stays fail-closed until pinned.
4. **A2 / Open Q6:** replay store unobserved (`log.synced` only). 10-07 plans best-effort replay + mandatory state-check catch-up; ROADMAP SC4 wording is delivered as "recoverable with stated degradation", not as guaranteed stored replay.
5. **COVERAGE.md location:** move to `plugin/COVERAGE.md` (10-CONTEXT's reference) and DELETE the old `.planning/phases/09-event-watch-wake/` copy. Do **not** place the route ledger at `.planning/phases/10-watch-lifecycle-ops/COVERAGE.md` — the api-coverage seal gate validates that exact path as an API matrix.
6. **api-coverage detector:** ran on the phase scope → `{"detected": false}` (real negative, 6480-char scope). No matrix is required and the seal gate will not block on a missing matrix; 10-08's route ledger is a route-contract ledger, not an API-coverage matrix.
7. **assumption-delta scan:** `{"detected": false}` → no identity-model checkpoint.
8. **Human deploy step:** `hermes gateway restart` + `status` (carried from 09-05) is required before the 12-tool registration is live; 10-08 declares it as a user step and gates acceptance on it.

## OUTLINE COMPLETE
