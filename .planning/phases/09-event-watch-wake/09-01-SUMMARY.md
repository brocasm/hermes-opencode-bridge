---
phase: 09-event-watch-wake
plan: 01
subsystem: plugin-wake
tags: [opencode, sse, wake, watcher, event-types, pytest, httpx]

# Dependency graph
requires:
  - phase: 08 (prior phases shipped the watch_session tool + herdr bridge)
    provides: watch_session tool shell, client.build_client, gateway background-terminal wake path
provides:
  - Real-type SSE wake waiter (DONE_EVENTS/BLOCKED_EVENTS from the live v2.4.5 enum)
  - Repeated ("types", t) query-param wire format for /api/event subscriptions
  - Single-line JSON wake payload with fired_event + rearm (minimal WAKE-06 prerequisite)
  - watch_session opencode mode returns a gateway-runnable command with pid null (no detached spawn)
  - Frozen 101-type enum fixture + offline/live drift guards
affects: [09-02 arm-time checks + quiet-stream reliability, 09-03 loop mode, 09-04 payload contract + subscribe_events fix, 09-05 sync/deploy + tool-count gate]

# Actuals (#2632) — same estimateTokens scale (chars/4 over the realized diff)
actuals:
  tokens: 9424
  tasks: 3
  commits: 3

commits: 3
plan_head_before: d4b002fddacae0a02c8d140e3024335a0cd695f4
plan_head_after: 4a23109032cba90709489444cbedac8348ce7255

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Repeated query params for multi-value SSE type filters (comma-joined strings are HTTP 400 on v2.4.5)"
    - "Frozen live-enum fixture as offline drift guard + HERMES_OPENCODE_LIVE=1 opt-in live guard"
    - "Plugin-authored constant maps (rearm/next_action) for anything that steers the waking agent"
    - "Repo-first sys.path header in test modules to defeat installed-copy shadowing"

key-files:
  created:
    - tests/test_watcher.py
    - tests/fixtures/opencode_event_types_v2.4.5.json
  modified:
    - plugin/watcher.py
    - plugin/tools.py
    - tests/test_launch_session.py

key-decisions:
  - "status vocabulary unified to done|blocked|timeout|error with matched kept as additive alias (OQ2/A2)"
  - "rearm/next_action are constant maps keyed by status; no server-derived text ever reaches the wake payload (T-9-02)"
  - "opencode mode returns handle watch-<session_id> + pid null + command + wake_requires; Popen confined to the herdr branch (AF-4/Pitfall 3)"
  - "Live tests build the server-root /openapi.json URL explicitly: httpx 0.28.1 merges relative paths under the /api base_url"

patterns-established:
  - "Fake client patched at watcher._client.build_client with params capture for wire-format pinning"
  - "One wake per arc: watcher exits on first match, prints exactly one JSON line"

requirements-completed: [WAKE-01, WAKE-02]

# Coverage metadata (#1602)
coverage:
  - id: D1
    description: "End-to-end tracer: watch_session arm → gateway command → done event → exit 0 → exactly one JSON wake line (status done, fired_event session.execution.succeeded, rearm drop)"
    requirement: WAKE-02
    verification:
      - kind: unit
        ref: "tests/test_watcher.py#test_tracer_watch_to_wake_one_line"
        status: pass
    human_judgment: false
  - id: D2
    description: "Live-verified event tables replace the 8-entry phantom TERMINAL_EVENTS map; SSE filter sent as repeated types params"
    requirement: WAKE-01
    verification:
      - kind: unit
        ref: "tests/test_watcher.py#test_wire_format_repeated_params"
        status: pass
      - kind: unit
        ref: "tests/test_watcher.py#test_event_table_no_phantoms"
        status: pass
    human_judgment: false
  - id: D3
    description: "Frozen 101-type v2.4.5 enum fixture guards the runtime tables offline; live opt-in guards prove the real installation still serves them and that repeated-params filtering delivers an inert listed type (settles OQ6/A4)"
    requirement: WAKE-01
    verification:
      - kind: unit
        ref: "tests/test_watcher.py#test_live_enum_contains_table (HERMES_OPENCODE_LIVE=1)"
        status: pass
      - kind: unit
        ref: "tests/test_watcher.py#test_live_repeated_param_filter_delivers_inert_type (HERMES_OPENCODE_LIVE=1)"
        status: pass
    human_judgment: false
  - id: D4
    description: "watch_session opencode mode spawns nothing: pid null, gateway-runnable command, wake_requires terminal(background=true, notify_on_complete=true)"
    requirement: WAKE-02
    verification:
      - kind: unit
        ref: "tests/test_watcher.py#test_watch_session_returns_no_pid_in_opencode_mode"
        status: pass
    human_judgment: false
  - id: D5
    description: "In-stream form.created with session id nested at data.form.sessionID wakes blocked with form_confirmed true and rearm re-arm-fresh"
    requirement: WAKE-01
    verification:
      - kind: unit
        ref: "tests/test_watcher.py#test_blocked_form_event_nested_session_id"
        status: pass
    human_judgment: false

# Metrics
duration: 15min
completed: 2026-12-07
status: complete
---

# Phase 09 Plan 01: Real-Type SSE Wake Waiter Summary

**Wake waiter rebuilt on the live-verified v2.4.5 event enum: repeated `types` params instead of a rejected comma-joined string, `fired_event`/`rearm` in a single-line JSON wake payload, and `watch_session` opencode mode returning a gateway-runnable command with no detached spawn.**

## Performance

- **Duration:** 15 min
- **Started:** 2026-12-07T18:06:47Z
- **Completed:** 2026-12-07T18:22:07Z
- **Tasks:** 3
- **Files modified:** 5

## Accomplishments

- `plugin/watcher.py`: `DONE_EVENTS` (session.execution.succeeded/failed/interrupted → done) and `BLOCKED_EVENTS` (form.created, permission.asked → blocked) replace the 8-entry phantom table; `_subscription_types()` sorted union; `_iter_sse` sends repeated `("types", t)` params; `_event_session_id` falls back to `data.form.sessionID`; `run()` returns `(exit_code, result_dict)`; `main()` prints exactly one essentials-first JSON line via `_build_payload` with `_safe_line`-bounded detail and constant `rearm`/`next_action` maps (T-9-01/T-9-02 mitigations in place).
- `plugin/tools.py`: `subprocess.Popen` confined to the herdr branch; opencode mode returns `handle watch-<session_id>`, `pid: null`, the gateway command, and `wake_requires terminal(background=true, notify_on_complete=true)` — the duplicate detached waiter runtime is gone (AF-4, Pitfall 3, 2026-12-06 incident). Registry stays at 10 tools (D-01).
- `tests/fixtures/opencode_event_types_v2.4.5.json`: 101 sorted types dumped from the live installation's `/openapi.json` (runtime-resolved Basic auth; no credentials written); `test_event_table_no_phantoms` proves the runtime tables are phantom-free offline.
- Live opt-in guards green against the real v2.4.5 server: enum drift guard passes, and the inert-delivery probe settles research OQ 6 / Assumption A4 — repeated-params filtering delivers a listed non-terminal type (`session.created`) and nothing off-filter except `server.connected`.
- Full offline suite green: 108 passed, 14 skipped; watcher file alone 5 passed offline / 7 passed with `HERMES_OPENCODE_LIVE=1`.

## Task Commits

Each task was committed atomically:

1. **Task 1: End-to-end real-type wake on one done event (tracer)** — `5b5da45` (feat)
2. **Task 2: Frozen 101-type enum fixture + offline and live drift guards** — `d3e678d` (test)
3. **Task 3: Wire-format, nested-sessionID, and arm-return contract tests** — `4a23109` (test)

**Plan metadata:** pending (docs: complete plan)

## Files Created/Modified

- `plugin/watcher.py` — rewritten event tables, repeated-params SSE, `(exit_code, result_dict)` run shape, one-line JSON wake payload
- `plugin/tools.py` — Popen confined to herdr; opencode branch returns no-spawn arm result; docstring updated
- `tests/test_watcher.py` (new) — fake-client helpers + tracer, phantom, wire-format, nested-sessionID, arm-return tests + 2 live opt-in guards
- `tests/fixtures/opencode_event_types_v2.4.5.json` (new) — frozen 101-type live enum snapshot
- `tests/test_launch_session.py` — two opencode-mode arm tests re-pinned to the no-spawn contract (deviation 1)

## Decisions Made

- Unified `status` vocabulary `done|blocked|timeout|error` with `matched` kept as the additive alias (plan decision on 09-RESEARCH.md OQ 2).
- `rearm`/`next_action` are plugin-authored constant maps keyed by status — server-derived text never steers the waking agent (T-9-02).
- Live tests build the server-root `/openapi.json` URL explicitly instead of relying on base_url path merging (deviation 3).
- Did not touch `tests/test_smoke_e2e.py` (out of plan ownership, parallel sessions active); recorded its sys.path landmine in `deferred-items.md` instead.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Two pre-existing tests pinned the removed shared-Popen spawn contract**
- **Found during:** Task 1 (full-suite run after the Popen confinement)
- **Issue:** `tests/test_launch_session.py::test_watch_session_arms_opencode_waiter_by_default` and `::test_watch_session_agent_name_resolved_via_opencode_list` asserted the old `wait-<pid>` handle / spawned pid for opencode mode — behavior this plan deliberately removes.
- **Fix:** Re-pinned both tests to the new contract (handle `watch-<session_id>`, `pid` None, `wake_requires` contains notify_on_complete, argv from `out["command"]`, no Popen call).
- **Files modified:** tests/test_launch_session.py (not in the plan's files_modified)
- **Verification:** full suite green (108 passed)
- **Committed in:** 5b5da45

**2. [Rule 1 - Bug] Stale installed plugin copy shadowed the repo watcher in-suite**
- **Found during:** Task 1 (tracer passed alone, failed in-suite with the old `matched` status vocabulary)
- **Issue:** `tests/test_smoke_e2e.py` inserts the INSTALLED plugin dir on `sys.path` at collection time even when skipped; `import watcher` then resolved to the stale installed copy.
- **Fix:** Added the standard repo-first sys.path header to `tests/test_watcher.py` (same pattern as conftest.py). The smoke file itself was left untouched (out of scope) and the landmine is recorded in `deferred-items.md`.
- **Files modified:** tests/test_watcher.py
- **Verification:** tracer passes in-suite; full suite green
- **Committed in:** 5b5da45

**3. [Rule 1 - Bug] Plan's httpx assumption wrong for the pinned version**
- **Found during:** Task 2 (live enum test authoring)
- **Issue:** The plan says a GET of `/openapi.json` "resolves to the server root, not `/api`"; httpx 0.28.1 actually merges a relative path under the `/api` base_url (`/api/openapi.json` → 404).
- **Fix:** Live tests derive the server root from `client.base_url` and request the absolute root URL (httpx uses absolute URLs as-is, Basic auth preserved). Same intent, version-correct mechanism.
- **Files modified:** tests/test_watcher.py
- **Verification:** `HERMES_OPENCODE_LIVE=1` enum test passes (1 passed)
- **Committed in:** d3e678d

---

**Total deviations:** 3 auto-fixed (3 × Rule 1)
**Impact on plan:** All auto-fixes necessary for correctness; no scope creep. The plan's tracer goal, wire format, payload contract, and drift guards shipped exactly as specified.

## Issues Encountered

- In-suite shadowing by the stale installed copy (deviation 2) — resolved via repo-first header; the installed copy itself stays stale until the 09-05 sync/deploy gate (expected, recorded in deferred-items.md).

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- 09-02 can layer arm-time already-done/blocked checks, `form_confirmed: false` fail-open, and quiet-stream reliability on the new `(exit_code, result_dict)` shape without re-plumbing.
- 09-03 loop mode slots into `run()`'s blocked branch; 09-04 owns the `subscribe_events` repeated-param fix and final payload wording; 09-05 owns schemas.py/README wording, sync/deploy, and the tool-count gate (registry verified at 10 this plan).
- Landmine: `tests/test_smoke_e2e.py` collection-time sys.path insert (see deferred-items.md) — fix alongside the 09-05 installed-copy refresh.

## Self-Check: PASSED

All 7 artifacts exist (5 code/test files + SUMMARY + deferred-items); commits `5b5da45`, `d3e678d`, `4a23109` are ancestors of HEAD; no tracked-file deletions in any task commit.

---
*Phase: 09-event-watch-wake*
*Completed: 2026-12-07*
