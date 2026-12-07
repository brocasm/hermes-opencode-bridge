# Phase 09: Event Watch & Wake — Plan Outline

**Mode:** chunked (outline only — no PLAN.md written yet)
**Phase:** 9 — Event Watch & Wake (milestone v1.1, ROADMAP mode: mvp)
**Requirements in scope:** WAKE-01, WAKE-02, WAKE-03, WAKE-04, WAKE-05, WAKE-06
**Out of scope (locked):** WAKE-07/08/09 (registry, cancel_watch, log replay → Phase 10), RESUME-01/02 (→ Phase 11), anti-features AF-1..AF-7 (no resident daemon, no `hermes chat` CLI injection, no phantom event types, native-waiter-only re-arm, no duplicate TUI clients, no gateway push from the plugin, no auto-answering forms).

## User story (MVP framing)

**As** the waking Hermes orchestrator, **I want** exactly one wake per meaningful terminal event on a watched session — with a machine-readable re-arm rule — **so that** I can act on completions and pending forms without polling or blind re-arms.

> Note: the ROADMAP `**Goal:**` line is outcome-shaped but not in literal user-story form. The story above is a faithful restatement for planning; if exact story form matters for the milestone, regenerate with `/gsd-mvp-phase 9`.

## Scope guard & locked constraints applied

- Tool registry stays at **10 registered tools** (D-01): `watch_session` is extended in place; **no new tool** this phase.
- One wake channel only: gateway background terminal with `notify_on_complete=true`; the tool-spawned detached Popen duplicate is removed (research Pitfall 3, production incident 2026-12-07).
- Real event types only (live 101-type enum, v2.4.5). `types` must be sent as **repeated query params** — comma-joined is HTTP 400 (live-verified).
- Tests: offline suite green by default; real-installation checks behind `HERMES_OPENCODE_LIVE=1` / `HERMES_REAL_SMOKE=1` (PROJECT.md testing constraint).

## Planner decisions on research open questions (carried into plan phase)

| OQ | Decision |
|----|----------|
| OQ 2 (payload `status` vocabulary) | Unify to `done\|blocked\|timeout\|error` per D-07; keep `matched` as additive alias for existing readers. |
| OQ 3 (non-loop timeout/error `rearm`) | `drop` + re-judge `next_action` text (prevents timeout-wake loops); D-06 mid-arc lock honored. |
| OQ 4 (`subscribe_events` comma-join, Pitfall 7) | Folded into 09-04 — same root cause, one-line additive fix with test update. |
| OQ 5 (`watch_session` return after spawn removal) | `handle` = synthetic arm id, `pid: null`, `wake_requires: "gateway notify_on_complete"`; update `WATCH_SESSION_SCHEMA` description + README. |
| OQ 6 / A4 (repeated-param filtering delivers ALL listed types) | Settled by a live probe bound to 09-01 Task 2: `test_live_repeated_param_filter_delivers_inert_type` subscribes `session.created` + one done type via repeated params, induces a new session, and asserts the inert type is delivered (plus no non-subscribed type) under `HERMES_OPENCODE_LIVE=1`. |
| OQ 1 / A1 (tool-count baseline) | Baseline confirmed: 10 registered tools; Phase 9 adds none. Phase 10 baseline arithmetic deferred to Phase 10 planning. |

## Plan outline

| Plan ID | Objective | Wave | Depends On | Requirements |
|---------|-----------|------|------------|--------------|
| 09-01 | **Tracer — real-type SSE waker on one done event, end-to-end.** Frozen enum fixture + live-verified done/blocked type table (phantoms removed), repeated-param `types` wire format in `_iter_sse`, removal of the duplicate detached Popen spawn so the gateway-run copy is the single wake-capable runtime, and a minimal single-line payload carrying `fired_event` + `rearm`. Offline fake-stream test proves exit 0 + exactly one JSON line. | 1 | — | WAKE-01, WAKE-02 |
| 09-02 | **Arm-time state check + loud fail-open + quiet-stream reliability.** Already-done and already-blocked sessions exit 0 immediately (arm-time REST check, Gitea issue #5); pending-form check returns `form_confirmed: true\|false` instead of silently "not blocked" (D-07/D-08), keeping the in-stream `form.created`/`permission.asked` path primary; SSE read timeout > 15 s heartbeat and deadline enforced on the quiet/exception path so exit 3 cannot pre-empt the 30-min budget. Docs state the native-waiter-only re-arm rule. | 2 | 09-01 | WAKE-03, WAKE-02 |
| 09-03 | **Opt-in bounded-loop arc (`loop_through_blocked`, default OFF).** One state machine: listen → blocked → wait form resolution (`form.replied`/`form.cancelled`/`permission.replied` in-stream, API form-poll fallback) → listen → done. Exactly one wake for the whole blocked→done arc; one global `--timeout-ms` budget; mid-arc timeout exits 2 with arc state (`last_status`, `blocked_reached`) and `rearm: "drop"` (D-02/D-05/D-06). | 3 | 09-02 | WAKE-05 |
| 09-04 | **Re-arm guidance contract + payload contract (+ adjacent wire-format fix).** `rearm` ∈ {`re-arm-fresh`,`drop`} and human `next_action` on `watch_session` (armed return) and `answer_form` (ok/escalate), so a blind re-arm on a done session cannot loop; finalize the essentials-first single-line wake payload (`fired_event`, matched status, `session_id`, outcome, `form_confirmed`) survivable in gateway `concise` mode, enrichment additive after; update `WATCH_SESSION_SCHEMA`/`ANSWER_SCHEMA` descriptions; fold in the `subscribe_events` repeated-param fix with its test. | 4 | 09-03 | WAKE-04, WAKE-06 |
| 09-05 | **Verification & docs gate.** README rewrite (native-waiter-only re-arm, gateway `notify_on_complete` pairing, process timeout ≥ watcher timeout + margin, loop parameter); repo→install sync (`diff -rq` clean, excl. `__pycache__`) + Hermes reload + registered-tool-count gate (10); full offline suite green, then opt-in live enum/arm-time tests, the `HERMES_WATCH_OPENCODE_SMOKE=1` watcher round-trip, and the `HERMES_REAL_SMOKE=1` smoke. | 5 | 09-04 | WAKE-02 |

## File ownership by wave (no same-wave overlap)

| Wave | Plan | Files |
|------|------|-------|
| 1 | 09-01 | `plugin/watcher.py`, `plugin/tools.py`, `tests/test_watcher.py` (new), `tests/fixtures/opencode_event_types_v2.4.5.json` (new) |
| 2 | 09-02 | `plugin/watcher.py`, `tests/test_watcher.py`, `plugin/README.md` |
| 3 | 09-03 | `plugin/watcher.py`, `plugin/schemas.py`, `plugin/README.md`, `tests/test_watcher.py` |
| 4 | 09-04 | `plugin/tools.py`, `plugin/watcher.py`, `plugin/schemas.py`, `plugin/README.md`, `tests/test_watcher.py`, `tests/test_subscribe_events.py` |
| 5 | 09-05 | `plugin/README.md` (final pass) + environment gate (no source edits outside docs) |

All waves are sequential because `plugin/watcher.py` and `tests/test_watcher.py` are shared across plans; parallelism would create write conflicts. Each plan carries 2–3 tasks at plan time (fine granularity).

## Coverage audit (pre-plan)

| Source | Item | Plan |
|--------|------|------|
| GOAL / REQ | WAKE-01 real types + drift guard | 09-01 |
| REQ | WAKE-02 one wake per exit via notify-on-complete, no daemon/CLI injection | 09-01 (runtime), 09-02 (reliability), 09-05 (pairing gate) |
| REQ / issue #5 | WAKE-03 arm-time immediate wake, confirmed vs unconfirmed | 09-02 |
| REQ | WAKE-04 `next_action`/`rearm` on tools + payload | 09-04 |
| REQ | WAKE-05 bounded loop, one wake per arc | 09-03 |
| REQ | WAKE-06 payload `fired_event` + snapshot, concise-mode safe | 09-01 (minimal), 09-04 (contract) |
| CONTEXT | D-01..D-08 | D-01→09-01/09-04, D-02→09-03, D-03→09-04, D-04→09-01/09-04, D-05→09-03, D-06→09-03, D-07/D-08→09-02 |
| RESEARCH | Pitfall 2 quiet-stream deadline | 09-02 |
| RESEARCH | Pitfall 7 `subscribe_events` comma-join | 09-04 |

No unplanned item; no deferred idea is planned.

## OUTLINE COMPLETE
