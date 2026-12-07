---
phase: 09-event-watch-wake
plan: 02
subsystem: plugin-wake
tags: [opencode, sse, wake, watcher, deadline, fail-open, form-confirmed, pytest]

# Dependency graph
requires:
  - phase: 09-01 (wave 1, committed)
    provides: run() -> (exit_code, result_dict), _build_payload one-line JSON, _REARM_BY_STATUS/_NEXT_ACTION_BY_STATUS constant maps, opencode-mode no-spawn arm result (pid null + wake_requires)
provides:
  - Arm-time immediate wake for already-done/already-blocked sessions (WAKE-03, Gitea issue #5)
  - Loud fail-open form check: _pending_form_state (2 attempts -> (False, False)), additive form_confirmed true|false (D-07/D-08, T-9-04)
  - Quiet-stream reliability: SSE_READ_TIMEOUT_S 25.0 > 15s heartbeat, _iter_sse(deadline=) + _DeadlineReached, exit 2 not 3 (Pitfall 2, T-9-06)
  - One-line JSON payload matrix across all four exits (0 done, 0 blocked, 2 timeout, 3 error)
  - README: gateway-owned runtime, native-waiter-only re-arm rule, arm-time + form_confirmed semantics
affects: [09-03 loop mode (arc state slots into the run() blocked branch), 09-04 payload contract + subscribe_events repeated-param fix, 09-05 repo->install sync + tool-count gate + live smoke]

# Actuals (#2632) — estimateTokens scale (chars/4 over THIS plan's files_modified realized diff)
actuals:
  tokens: 8140
  tasks: 3
  commits: 9

commits: 9
plan_head_before: b36b80415e2db74bc4d2c7c1178e66367fd81f35
plan_head_after: e7c4b00a910f0fd944238e9d8d1b242e8ecf4725

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Deadline injected into the SSE iterator and checked per line BEFORE the comment/blank skip, so heartbeat-only streams observe the budget"
    - "Retry-then-unconfirmed form check: 2 attempts, then (has_form=False, confirmed=False) — a failed check is never a silent not-blocked"
    - "Constant maps for rearm/next_action; the unconfirmed-blocked next_action is plugin-authored (no server-text interpolation)"

key-files:
  created: []
  modified:
    - plugin/watcher.py
    - tests/test_watcher.py
    - plugin/README.md

key-decisions:
  - "Blocked-before-done precedence: a pending form outranks the idle marker (a form-suspended session can carry time.idle); a stale form self-corrects on the next re-arm"
  - "Fail-open is loud: a form check that fails on both attempts returns blocked with form_confirmed false + a verify-first next_action, never a silent not-blocked (D-07, T-9-04)"
  - "One deadline knob (D-05): enforced per line (heartbeats included) and on the exception path; exit codes 0/2/3 unchanged"
  - "SSE read timeout 25.0 > 15s heartbeat: a quiet stream stays alive and timeout_ms is honored (exit 2, not 3) (Pitfall 2, T-9-06)"
  - "Tool spawns nothing; gateway owns the runtime (handle watch-<session_id>, pid null, wake_requires notify_on_complete) — README documents the pairing + 5-minute margin"

patterns-established:
  - "Fake-client stream modes: raw_lines (comment-only heartbeats) + stream_exc (ReadTimeout on open) for quiet/silent-stream deadline tests"
  - "Exit-payload matrix test drives all four exit codes and asserts the six contractual keys + rearm enum on each"

requirements-completed: [WAKE-03, WAKE-02]

# Coverage metadata (#1602)
coverage:
  - id: D1
    description: "Arming on an already-done session exits 0 immediately (status done, detail 'already in target state', rearm drop) without opening the SSE stream"
    requirement: WAKE-03
    verification:
      - kind: unit
        ref: "tests/test_watcher.py#test_arm_already_done_exits_0"
        status: pass
    human_judgment: false
  - id: D2
    description: "Arming on an already-blocked session (pending form) exits 0 immediately (status blocked, form_confirmed true, rearm re-arm-fresh) without opening the SSE stream"
    requirement: WAKE-03
    verification:
      - kind: unit
        ref: "tests/test_watcher.py#test_arm_already_blocked_exits_0"
        status: pass
    human_judgment: false
  - id: D3
    description: "A form check that fails on every attempt surfaces as blocked with form_confirmed exactly False + a verify-first next_action naming list_pending_forms (never a silent not-blocked); 2 attempts proven"
    requirement: WAKE-03
    verification:
      - kind: unit
        ref: "tests/test_watcher.py#test_form_check_error_unconfirmed"
        status: pass
    human_judgment: false
  - id: D4
    description: "A quiet (heartbeat-only) or silent stream exits 2 at timeout_ms, never 3 early; read timeout 25.0 > 15s heartbeat; per-line deadline raises _DeadlineReached before a valid event is yielded"
    requirement: WAKE-02
    verification:
      - kind: unit
        ref: "tests/test_watcher.py#test_quiet_stream_deadline"
        status: pass
    human_judgment: false
  - id: D5
    description: "Every exit (0 done, 0 blocked, 2 timeout, 3 error) prints exactly one line of valid JSON with the six contractual keys and a rearm value in {re-arm-fresh, drop}"
    requirement: WAKE-02
    verification:
      - kind: unit
        ref: "tests/test_watcher.py#test_exit_payload_matrix"
        status: pass
    human_judgment: false
  - id: D6
    description: "README states the native-waiter-only re-arm rule, the gateway notify_on_complete pairing with a 5-minute timeout margin, arm-time behavior, and form_confirmed semantics; no detached-spawn claim remains"
    requirement: WAKE-02
    verification:
      - kind: doc-gate
        ref: "plugin/README.md (grep native-waiter-only / notify_on_complete=true / wake_requires / form_confirmed; no start_new_session=True / detached wake waiter)"
        status: pass
    human_judgment: false

# Metrics
duration: 25min
completed: 2026-12-07
status: complete
---

# Phase 09 Plan 02: Arm-Time Wake, Loud Fail-Open & Quiet-Stream Deadline Summary

**The wake contract now holds on the three failure modes the tracer missed: arming on an already-done/already-blocked session wakes immediately (issue #5), a form check that errors surfaces as `blocked` with `form_confirmed: false` instead of a silent "not blocked" (D-07/T-9-04), and a quiet heartbeat-only or silent stream exits 2 at its budget rather than 3 early (Pitfall 2/T-9-06) — with every exit printing exactly one contractual JSON line.**

## Performance

- **Duration:** 25 min
- **Started:** 2026-12-07T18:29:49Z
- **Tasks:** 3
- **Files modified:** 3

## Accomplishments

- `plugin/watcher.py`: `_has_pending_form` replaced by `_pending_form_state(client, session_id) -> (has_form, confirmed)` with `_FORM_CHECK_ATTEMPTS = 2` — after both attempts fail it returns `(False, False)` (unconfirmed), never a silent not-blocked. `_check_api` now returns `(matched, form_confirmed)` with blocked-before-done precedence and a tentative `("blocked", False)` loud fail-open when the form state is unconfirmed and the session is not done. `run()` passes the arm-time `initial` payload into `_check_api`, enriches the result (`outcome`, `form_confirmed`), and an unconfirmed-blocked match gets a plugin-authored verify-first `next_action` naming `list_pending_forms`. Both SSE-close/error fallbacks unpack the tuple and carry the same semantics.
- `plugin/watcher.py` (quiet-stream): `SSE_READ_TIMEOUT_S` 10.0 -> 25.0 (above the verified 15 s heartbeat); new `_DeadlineReached(Exception)`; `_iter_sse(client, types, deadline=None)` checks the deadline at the top of the per-line loop BEFORE the comment/blank skip (so heartbeats observe it); `run()` catches `_DeadlineReached` -> exit 2, and the generic exception branch checks the deadline first -> exit 2 (never 3) with the error counter reset on stream progress. Exit codes 0/2/3 unchanged; one deadline knob (D-05).
- `tests/test_watcher.py`: 5 new offline tests — `test_arm_already_done_exits_0`, `test_arm_already_blocked_exits_0`, `test_form_check_error_unconfirmed` (Task 1); `test_quiet_stream_deadline` (heartbeat-only + silent + per-line past-deadline), `test_exit_payload_matrix` (4 exits x one-line JSON x 6 keys) (Task 2). The fake client gains a `get` router (`/session/<id>`, `/session/<id>/form`), a `stream_opened` flag, `session_exc`/`forms_exc`/`stream_exc`, and `raw_lines` for comment-only streams.
- `plugin/README.md`: `## watch_session` rewritten — the tool returns argv and spawns nothing (gateway owns the runtime), `handle watch-<session_id>` + `pid null` + `wake_requires notify_on_complete=true`, a 5-minute gateway-timeout margin, exit codes 0/2/3, the 15 s heartbeat vs 25 s read timeout, and `timeout_ms` honored on quiet streams. Added "Arm-time behavior", "Confirmed vs unconfirmed pending form", and the "Native-waiter-only re-arm rule". Every detached-spawn claim dropped.
- Full offline suite green: 113 passed, 14 skipped (baseline 108 + 5 new); the watcher file alone is 10 passed / 2 skipped (live opt-in) in ~1 s.

## Task Commits

This plan's task commits (atomic, one per task):

1. **Task 1: Arm-time immediate wake + loud fail-open form check** — `6c1ff31` (feat)
2. **Task 2: Quiet-stream deadline + exit-payload matrix** — `c841eef` (feat)
3. **Task 3: README watch_session rewrite** — `e7c4b00` (docs)

**Shared-branch note:** the `plan_head_before..plan_head_after` range (`b36b804..e7c4b00`) measures **9** commits via the #3968 instrument, but only the 3 above belong to this plan. The other 6 are parallel **orchestrator** `docs:` commits (same `hermes` author) logging live wave-2 observations (SSE-waiter cursor, gateway event-relay, permission-prompt todos) interleaved on the shared `dev` branch. This plan's realized diff is scoped to its `files_modified` (plugin/watcher.py, tests/test_watcher.py, plugin/README.md): 339 insertions / 45 deletions = 32561 chars -> ~8140 tokens (`actuals.tokens`). The orchestrator's `.planning/` docs commits are excluded from that token figure.

**Plan metadata:** committed via `gsd_run query commit` (commit_docs enabled).

## Files Created/Modified

- `plugin/watcher.py` — `_pending_form_state` (retry-then-unconfirmed), `_check_api` tuple return + loud fail-open, arm-time enrichment, `SSE_READ_TIMEOUT_S` 25.0, `_DeadlineReached`, `_iter_sse(deadline=)` per-line check, `run()` deadline handling
- `tests/test_watcher.py` — 5 new offline tests + fake-client `get` router / `stream_opened` / `*_exc` / `raw_lines` helpers
- `plugin/README.md` — `## watch_session` rewritten + 3 stale "detached" mentions corrected + 3 new subsections

(No files created; `plugin/schemas.py` untouched — owned by 09-04.)

## Decisions Made

- Blocked-before-done precedence: a pending form outranks the idle marker (a form-suspended session can carry `time.idle`); a genuinely-finished session with a stale form self-corrects on the next re-arm.
- Fail-open is loud (D-07/T-9-04): a form check failing on both attempts returns `blocked` + `form_confirmed: false` + a verify-first `next_action` — never a silent "not blocked".
- One deadline knob (D-05): the run deadline is enforced per line (heartbeats included) and on the exception path; exit codes 0/2/3 unchanged.
- SSE read timeout 25.0 > 15 s heartbeat (Pitfall 2/T-9-06): a quiet stream stays alive and `timeout_ms` is honored (exit 2, not 3).
- Tool spawns nothing; gateway owns the runtime — README documents the pairing + 5-minute margin and the native-waiter-only re-arm rule (issue #5).

## Deviations from Plan

### Minor adjustment (acceptance-gate satisfaction)

**1. [Task 3] Added a lowercase `native-waiter-only` mention in the re-arm-rule body**
- **Found during:** Task 3 acceptance grep (`grep -c 'native-waiter-only'` is case-sensitive).
- **Issue:** The plan-specified blockquote title is capitalized ("**Native-waiter-only re-arm rule.**"), which the case-sensitive grep does not match.
- **Fix:** Kept the capitalized title and added "the native-waiter-only discipline" in the body prose, satisfying the `>= 1` gate without changing the documented rule.
- **Files modified:** plugin/README.md
- **Committed in:** e7c4b00

No Rule 1-3 auto-fixes were needed: all 5 tests passed on first run and the full suite stayed green. No architectural changes (Rule 4).

## Issues Encountered

- None blocking. The shared `dev` branch interleaved 6 orchestrator `docs:` commits with this plan's 3 task commits; the #3968 `commits:` instrument (rev-list count = 9) reflects the full range, and `actuals.tokens` is scoped to this plan's `files_modified` so the orchestrator's docs are not attributed to this plan.

## User Setup Required

None — no external service configuration required. Live tests are opt-in (`HERMES_OPENCODE_LIVE=1`) and were not run here; the live real-installation wake run is 09-05's (`HERMES_WATCH_OPENCODE_SMOKE=1`).

## Threat Model — Mitigations In Place

- **T-9-04 (Repudiation, fail-open):** mitigated — 2 attempts then `(False, False)` -> `blocked` + `form_confirmed: false` + verify-first `next_action`; `test_form_check_error_unconfirmed` asserts the unconfirmed payload + the 2-attempt retry.
- **T-9-06 (DoS, quiet-stream deadline):** mitigated — `SSE_READ_TIMEOUT_S` 25.0 > 15 s heartbeat, per-line `_DeadlineReached`, exception-path deadline check, heartbeat/`server.connected` never accumulate errors; `test_quiet_stream_deadline` proves exit 2 not 3.
- **T-9-07 (Information disclosure):** mitigated — the unconfirmed-blocked `next_action` is a plugin-authored constant (no exception-text interpolation); the pre-existing unreachable-session detail stays `_safe_line`-bounded (300 chars, CR/LF stripped); no credential read/logged/printed.
- **T-9-SC (Tampering, installs):** mitigated — zero packages installed (stdlib + already-present httpx/pytest); no install task.

No NEW security-relevant surface beyond the plan's threat register (no new endpoints, no auth-path change, no schema/trust-boundary change), so no Threat Flags are raised.

## Next Phase Readiness

- **09-03 (loop mode):** `--loop-through-blocked`, `RESOLUTION_EVENTS`, arc state (`last_status`, `blocked_reached`), mid-arc timeout NOT built here; D-06's mid-arc `rearm: drop` is 09-03's. This plan guarantees one wake per exit for the non-loop paths.
- **09-04 (contract surface):** `next_action`/`rearm` on `answer_form`, the `loop_through_blocked` schema property, `WATCH_SESSION_SCHEMA` wording, the `subscribe_events` repeated-param fix, final payload-contract wording. `plugin/schemas.py` untouched here.
- **09-05 (verification & docs gate):** final README pass, repo->install sync (`diff -rq`), Hermes reload, tool-count gate (registry verified at 10 this plan — D-01), and the live `HERMES_WATCH_OPENCODE_SMOKE=1` / `HERMES_REAL_SMOKE=1` runs. The opt-in live backstop (15 s heartbeat keeps a quiet stream open past the old 10 s timeout) lands there.
- **Landmine (recorded in deferred-items.md, owned by 09-05):** `tests/test_smoke_e2e.py` collection-time `sys.path` insert; the installed plugin copy stays stale until the 09-05 sync. Not touched here.
- Validation map: 09-VALIDATION.md still labels these rows 09-03-01/02/03 and 09-07-01; per the outline plan 09-02 owns them and `validate-phase` re-binds the IDs (no row dropped).

## Self-Check: PASSED

All 3 artifacts exist (plugin/watcher.py, tests/test_watcher.py, plugin/README.md); this plan's commits `6c1ff31`, `c841eef`, `e7c4b00` are ancestors of HEAD; no tracked-file deletions in any task commit; full offline suite green (113 passed, 14 skipped).

---
*Phase: 09-event-watch-wake*
*Completed: 2026-12-07*
