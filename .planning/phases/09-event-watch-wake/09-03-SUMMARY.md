---
phase: 09-event-watch-wake
plan: "03"
subsystem: api
tags: [opencode, sse, watcher, wake, hermes, loop-arc]

# Dependency graph
requires:
  - phase: 09-event-watch-wake
    provides: "09-01 event-stream subscription + wire format; 09-02 arm-time API check, wake payload contract (status/matched/detail/fired_event/outcome/form_confirmed), rearm enum, exit-code contract"
provides:
  - "Opt-in bounded-loop arc for watch_session: one wake for the whole blocked→done arc (WAKE-05)"
  - "Mid-arc timeout semantics: exit 2 + 'global timeout mid-arc' detail + arc state + rearm drop (D-05/D-06)"
  - "API form-poll fallback (D-08) for arm-time blocked / SSE-close / SSE-error, read-only (AF-7)"
  - "loop_through_blocked parameter contract (schema + README) and default-OFF regression pin"
affects: [09-04, 09-05]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Local arc state dict (never module-level) — loop waypoint tracking per run()"
    - "Additive payload enrichment after the contractual key set (D-04); non-loop payloads byte-identical to 09-02"
    - "Every timeout exit routes through _timeout_result(arc); _build_payload derives maps with a mid-arc special case"
    - "Plugin-authored next_action constants — server text never enters guidance (T-9-02)"

key-files:
  created: []
  modified:
    - plugin/watcher.py
    - plugin/tools.py
    - plugin/schemas.py
    - plugin/README.md
    - tests/test_watcher.py

key-decisions:
  - "D-02 per-call flag, default OFF — no persistent config, no env switch, no module state"
  - "D-05 --timeout-ms is the TOTAL arc lifetime; no separate loop timeout knob"
  - "D-06 mid-arc expiry: exit 2, one wake, rearm drop, inspect-before-deciding next_action"
  - "D-08 in-stream resolution events primary; API form-poll only as fallback (never auto-answer, AF-7)"
  - "RESOLUTION_EVENTS loop-mode only; default _subscription_types() stays byte-identical to 09-01"

patterns-established:
  - "Arc keys (loop_through_blocked/last_status/blocked_reached) attached via _arc_result only when loop mode is on"
  - "Waypoint-not-wake: blocked in loop mode records arc state and continues; done is the only loop-mode wake"

requirements-completed: [WAKE-05]

# Actuals (#2632) — pairs with the plan's estimate (40000 tokens / 3 tasks).
# Same estimateTokens scale (chars/4 over the realized diff), never a harness token count.
actuals:
  tokens: 11482
  tasks: 3
  commits: 3

# Metrics
duration: 17min
completed: 2026-12-07
status: complete

# Commit ledger (measured, #3968)
commits: 3
plan_head_before: 596a2ba3c947d60a2f11f653af4f789a5c3c3e6d
plan_head_after: ddb1a540c77ff09e3958c9836004a07ae2d6fed1

# Coverage metadata (#1602) — one entry per shipped deliverable.
coverage:
  - id: D1
    description: "Opt-in bounded-loop arc: loop_through_blocked flag flows tools→argv→run(); blocked becomes a waypoint (never a wake); resolution events (form.replied/form.cancelled/permission.replied) in-stream; done emits exactly one wake with additive arc keys; herdr rejects the flag as the first statement of its branch"
    requirement: "WAKE-05"
    verification:
      - kind: unit
        ref: "tests/test_watcher.py#test_loop_one_wake_arc"
        status: pass
      - kind: unit
        ref: "tests/test_watcher.py#test_watch_session_loop_flag_reaches_argv"
        status: pass
    human_judgment: false
  - id: D2
    description: "Mid-arc timeout + arm-time blocked resolution: single global budget (D-05); mid-arc expiry exits 2 with 'global timeout mid-arc', arc form_confirmed, rearm drop, inspect-before-deciding next_action (D-06); already-blocked arming and SSE-close/SSE-error blocked matches enter the arc via read-only API form-poll fallback (D-08, AF-7); all three timeout exits route through _timeout_result"
    requirement: "WAKE-05"
    verification:
      - kind: unit
        ref: "tests/test_watcher.py#test_loop_midarc_timeout_drop"
        status: pass
      - kind: unit
        ref: "tests/test_watcher.py#test_loop_arm_blocked_resolution_fallback"
        status: pass
    human_judgment: false
  - id: D3
    description: "Parameter contract + docs + default-OFF regression: WATCH_SESSION_SCHEMA gains loop_through_blocked (boolean, default False, per-call, opencode-only) and timeout_ms whole-arc description (D-05); README gains parameter bullet + 'Loop mode (opt-in)' subsection; default-OFF payload proven byte-identical to 09-02 (no arc keys) and subscription sets pinned against the v2.4.5 fixture enum"
    requirement: "WAKE-05"
    verification:
      - kind: unit
        ref: "tests/test_watcher.py#test_loop_default_off_unchanged"
        status: pass
      - kind: other
        ref: "grep -qi 'whole.*arc' plugin/schemas.py && grep -qi 'one wake' plugin/README.md (acceptance greps)"
        status: pass
    human_judgment: false
---

# Phase 09 Plan 03: Opt-in Bounded-Loop Watch Arc Summary

**watch_session gains an opt-in `loop_through_blocked` mode: blocked becomes a waypoint instead of a wake, form resolution (in-stream events + read-only API poll fallback) bridges the gap, and exactly one wake fires at done under a single global timeout budget — non-loop behavior byte-identical to 09-02.**

## Performance

- **Duration:** 17 min
- **Started:** 2026-12-07T19:09:22Z
- **Completed:** 2026-12-07T19:25:50Z
- **Tasks:** 3
- **Files modified:** 5

## Accomplishments

- Opt-in bounded-loop arc end-to-end: `loop_through_blocked` coerced in `tools.py` (per-call, default OFF), appended to watcher argv, parsed in `main()`; `run()` tracks a LOCAL arc dict (`blocked_reached`/`last_status`/`form_confirmed`); blocked in loop mode records a waypoint and continues; RESOLUTION_EVENTS (`form.replied`/`form.cancelled`/`permission.replied`) subscribed in loop mode only; done is the single wake with additive arc keys (D-04)
- herdr branch rejects the flag as its FIRST statement with the exact detail `loop_through_blocked is only supported in watch_mode='opencode'`; opencode argv appends `--loop-through-blocked` only when true; `until` implicitly gains `done`
- Mid-arc timeout (D-05/D-06): single `--timeout-ms` = TOTAL arc lifetime; expiry inside a blocked phase exits **2** (never 3) with `detail: "global timeout mid-arc"`, arc `form_confirmed`, `rearm: "drop"`, and the plugin-authored `_NEXT_ACTION_MIDARC_TIMEOUT` (inspect before deciding, never auto re-arm; T-9-02: no server text); all three timeout exits route through `_timeout_result(arc)`
- D-08 resolution fallback: `_poll_resolution` waits for a CONFIRMED-empty form list (read-only, AF-7) at arm-time blocked, SSE close, and SSE error; success → `last_status: "working"` and keep listening; expiry → mid-arc timeout exit
- Parameter contract + docs: `WATCH_SESSION_SCHEMA.loop_through_blocked` (boolean, `"default": False`, per-call — no persistent config) + whole-arc `timeout_ms` description; README `loop_through_blocked` bullet + `### Loop mode (opt-in)` subsection (arc, one-wake rule, single budget, mid-arc expiry, already-blocked arming, additive keys, herdr rejection); native-waiter-only / notify-on-complete / form_confirmed sections untouched
- Default-OFF regression pinned: `test_loop_default_off_unchanged` proves the 09-02 payload (blocked wake, re-arm-fresh, NO arc keys) and the subscription-set contracts (default set disjoint from RESOLUTION_EVENTS and equal to 09-01's list; loop set adds exactly the resolution events; all members ∈ v2.4.5 fixture enum)

## Task Commits

Each task was committed atomically:

1. **Task 1: opt-in bounded-loop arc end-to-end (tracer)** — `8c8d753` (feat)
2. **Task 2: mid-arc timeout + arm-time blocked via API form-poll fallback** — `4ccfea8` (feat)
3. **Task 3: parameter contract + docs + default-OFF regression** — `ddb1a54` (docs)

**Plan metadata:** `ca44865` (docs: complete 09-03 plan — SUMMARY + STATE + ROADMAP + REQUIREMENTS)

## Files Created/Modified

- `plugin/watcher.py` — RESOLUTION_EVENTS, `_subscription_types(loop_through_blocked=False)`, LOCAL arc state in `run()`, waypoint-not-wake blocked handling, `_poll_resolution` (D-08 fallback), `_NEXT_ACTION_MIDARC_TIMEOUT`, `_timeout_result`, `_arc_result`, `_build_payload` mid-arc special case, `--loop-through-blocked` flag in `main()`
- `plugin/tools.py` — `watch_session`: flag coercion + `done` append to `until`, herdr FIRST-statement rejection, argv `--loop-through-blocked`, armed return gains `loop_through_blocked`
- `plugin/schemas.py` — `WATCH_SESSION_SCHEMA`: `loop_through_blocked` property (default False) + whole-arc `timeout_ms` description
- `plugin/README.md` — `## watch_session`: signature/armed-response field lists, `loop_through_blocked` parameter bullet, `### Loop mode (opt-in)` subsection
- `tests/test_watcher.py` — fake client `forms_fn` dynamic form list; `test_loop_one_wake_arc`, `test_watch_session_loop_flag_reaches_argv`, `test_loop_midarc_timeout_drop`, `test_loop_arm_blocked_resolution_fallback`, `test_loop_default_off_unchanged` (15 offline tests total)

## Decisions Made

- **D-02** per-call flag, default OFF — no persistent config, no env switch, no module state (arc is a LOCAL dict per `run()`)
- **D-05** `--timeout-ms` = TOTAL arc lifetime; no second knob
- **D-06** mid-arc expiry: exit 2 + one wake + rearm drop + inspect-before-deciding guidance
- **D-08** in-stream resolution events primary; API form-poll fallback only when no event is observed; never answers a form (AF-7)
- **D-01** registry frozen at 10 tools (verified: `ctx.register_tool(` count == 10)
- File-ownership: `tools.py` slice limited to `watch_session` (pre-documented plan deviation — 09-04 keeps the rest of the file)

## Deviations from Plan

None - plan executed exactly as written. The only in-flight corrections were test-side bugs fixed within their task (see Issues Encountered).

## Issues Encountered

1. **Task 1 test draft**: `set(_fixture())` iterated the fixture dict's KEYS (phantom types) — fixed to `set(_fixture()["types"])`; test passed immediately after.
2. **Task 3 test**: `_subscription_types()` returns a sorted LIST, not a set — `set <= list` raised TypeError in `test_loop_default_off_unchanged`; fixed by wrapping both calls in `set()`; 1 passed.

Both were authoring errors inside planned work, resolved in-task; no scope change.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- 09-04 (answer/subscribe tools): ANSWER_SCHEMA and the subscribe schema are deliberately untouched — this plan only extended WATCH_SESSION_SCHEMA.
- 09-05 (live verification): the two LIVE tests in `tests/test_watcher.py` remain opt-in (skipped by default); the offline suite (15 watcher tests, 118 total) is the pre-live gate.
- Known landmine (deferred-items.md, 09-05 owned): `tests/test_smoke_e2e.py` sys.path + stale installed copy of the plugin — repo `plugin/` is intentionally AHEAD of the installed copy; do not sync.

---
*Phase: 09-event-watch-wake*
*Completed: 2026-12-07*

## Self-Check: PASSED

- All 6 expected files exist (5 modified sources + this SUMMARY): FOUND
- All 3 task commits are ancestors of HEAD: 8c8d753, 4ccfea8, ddb1a54 — FOUND
- Ledger-measured commit count `596a2ba..HEAD` = 3 (matches frontmatter `commits: 3`): OK
- Offline verification: `pytest tests/test_watcher.py -x` → 15 passed, 2 skipped in 3.3s (<30s); `pytest tests/ -x` → 118 passed, 14 skipped in 6.4s
- Acceptance greps: RESOLUTION_EVENTS refs 4≥3; loop_through_blocked watcher 23≥4 / tools 9≥3 / schemas 2≥1 / README 6≥2; registry tools 10==10; `def _poll_resolution`==1; `_poll_resolution(` 4≥3; `_NEXT_ACTION_MIDARC_TIMEOUT` 4≥2; `global timeout mid-arc` 1≥1; `def _timeout_result`==1; `whole.*arc` in schemas ✓; `one wake` in README ✓ (3)
- Stub scan: no TODO/FIXME/placeholder patterns in modified files; no tracked-file deletions in any task commit