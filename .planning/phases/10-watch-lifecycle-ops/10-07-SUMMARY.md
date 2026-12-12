---
phase: 10-watch-lifecycle-ops
plan: 07
subsystem: infra
tags: [watch, replay, catch-up, log-route, catchup-field, spa-trap, phase-10]

# Dependency graph
requires:
  - phase: 10-01
    provides: "the persisted cursor (`read_cursor`/`write_cursor`, `last_seq`/`last_created`), the skip rule `_cursor_covers` (the dedup authority for the WAKE-09 concurrency edge), `_event_seq`/`_event_created`, and the `watches_dir` test fixture"
  - phase: 10-02
    provides: "`_run_core`/`_run_watch` arm sequence, the displacement-checked SSE loop this plan's `_dispatch` extraction lives in, and the exit-record machinery"
  - phase: 10-03
    provides: "the `watched` membership set (root ∪ descendants) the replay batch is filtered through by the same rules as the stream"
  - phase: 10-04
    provides: "the arm-time tree resolution/sweep ordering the replay batch is consumed BEFORE (a recovered terminal event exits before the stream ever opens)"
  - phase: 10-05
    provides: "the additive payload-tail ordering precedent (`stale` after the ten contractual keys; `catchup`/`catchup_reason` ride after the gate tail) and the unexpected-GREEN/mutation-verification handling precedent"
  - phase: 10-06
    provides: "the check-before-answer permission engine (`_permission_event_request`, `_handle_permission_gate`) recovered `permission.asked` events are dispatched through — no second copy of the rules"
provides:
  - "WAKE-09 / ROADMAP SC4: a re-armed watch recovers missed events by replaying a bounded window of the durable session log (`GET /experimental/session/<id>/log?after=&follow=false`) from its persisted cursor, dispatches them through the SAME rules as in-stream events, and states which catch-up path ran in the additive `catchup`/`catchup_reason` payload tail — never a silent skip"
  - "SPA-trap guard: a `200 text/html` answer is never parsed (content-type checked before any line is read); it degrades to the mandatory state check with `catchup: \"state-check\"`, `catchup_reason: \"non-sse\"`"
  - "Stated degradation on every unavailable path: empty log → `empty-log`; mid-stream/HTTP/JSON failure → `replay-error` with the partial read discarded (no fabricated wake); cap → `capped` with `mode: \"log-replay\"`; cold start → `none`/`no-cursor` with zero log-route requests"
  - "WAKE-09 concurrency edge (T-10-37): the replay batch is consumed to completion BEFORE `/event` opens and every dispatched event advances the persisted cursor, so the identical copy arriving later on the live stream is dropped by `_cursor_covers` — the replayed copy wins, the live copy is dropped; a recovered terminal event exits before the stream opens"
  - "Validation (T-10-36): a replayed entry is dropped unless its `type` is a non-empty string, its session id fullmatches the generic guard AND equals the watched session, and its `durable.seq` is strictly above BOTH the persisted cursor and the replay high-water mark (created-fallback when no seq); non-monotonic streams keep the highest seq seen"
  - "Payload contract additive only: the ten contractual keys keep indices 0-9; `catchup` then `catchup_reason` are appended after the loop enrichment/`tree`/`stale`/gate tail on EVERY wake, clamped to `_CATCHUP_MODES`/`_CATCHUP_REASONS` (T-10-40 — server text can never reach them)"
  - "constraints held: 12 registered tools (tools.py untouched), exit codes frozen at 0/2/3, no new SSE subscription type, no new package, no mutation route, GET-only to the log route"
affects: ["10-08 docs contract (plugin/COVERAGE.md + README.md must document the `catchup`/`catchup_reason` tail and the degradation reasons)", "E-27 (still OPEN — this plan's replay is root-only by design; see Issues Encountered)", "12 deploy gate (the live A2 re-probe result is recorded below)"]

# Actuals (#2632) — chars/4 over the realized diff of the files this plan changed.
actuals:
  tokens: 17887
  tasks: 3
  commits: 5
  plan_head_before: 1570e260b71d0f40eb97e52894e444e45a1126c7
  plan_head_after: 2d8693afb0d3fd76d6138a3c7f405e5f06ce0b59

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "the catch-up arm is MANDATORY and STATED: every wake carries `catchup`/`catchup_reason` (D-12) — an unavailable replay path degrades to the arm-time state check with an enumerated reason, never a silent skip and never a fabricated wake"
    - "one copy of the dispatch rules: `_dispatch(ev)` is the SSE post-filter block extracted verbatim; the replay batch and the live stream share it, so a recovered `permission.asked` runs 10-06's check-before-answer engine and a recovered terminal exits before `/event` opens"
    - "the cursor is the single dedup authority (T-10-37): replay consumed to completion before the stream opens, every dispatched event advances it, the later live copy is dropped by `_cursor_covers`"
    - "bounded GET-only reads (T-10-38/T-10-39): `follow` always `\"false\"`, `REPLAY_READ_TIMEOUT_S`/`REPLAY_DEADLINE_S` (checked per line BEFORE the blank/comment skip)/`REPLAY_MAX_EVENTS`, session id validated before the URL is built, response closed before the live stream opens"
    - "enum-clamped payload tail (T-10-40): `_catchup_tail` renders only `_CATCHUP_MODES`/`_CATCHUP_REASONS` members; junk → `state-check`/`replay-error`, absent → `none`/`no-cursor`"

key-files:
  created: []
  modified:
    - plugin/watcher.py
    - tests/test_watcher.py

key-decisions:
  - "The plan named a `_finish(code, result)` closure and put the arm 'in `_run_core`'; the shipped code has no `_finish` and `_run_core` is the tree fan-out wrapper — the catch-up arm, `_dispatch` and the replay consumption were wired in `_run_watch` (the real SSE loop), at the real return sites (the same correction 10-04/10-05/10-06 documented)."
  - "Ordering in `_run_watch` after the fail-fast session check: catch-up arm → `_dispatch` definition → replay batch consumption → tree refresh/sweep → `/event` opens. A recovered terminal event exits before the stream is ever opened (`stream_opened` stays False)."
  - "The line-1826 error return ('OpenCode event stream unreachable') is wrapped with `_arc_result` so post-arm error exits carry the stated catch-up state (documented refinement of D-12: the wake always states which path ran)."
  - "Test names follow the plan's FIXED `-k` verify patterns: `test_tracer_replay_empty_log_falls_back_to_state_check` and `test_replay_catchup_values_are_clamped_to_enums` carry the `replay`/`tracer_replay` tokens the plan's verify commands select on (plan prose wrote them without the tokens)."
  - "Task 2 hit an unexpected GREEN (Task 1 shipped the full spec, so all nine pins passed on first run): no RED was fabricated; five representative pins were mutation-verified (high-water drop, content-type guard, enum clamp, event cap, follow param — all CAUGHT) and committed as regression pins, the 10-05 Task-3 handling."
  - "Compact JSON separators in `main()`'s stdout line: the tree-sweep escalation payload was already 966 chars before the catchup tail (+49 → 1024 > the 09-04/WAKE-06 1000-char concise-mode budget); compact separators keep every wake inside the budget with key order, values and single-line JSON semantics unchanged."
  - "The permission-engine replay test monkeypatches `watcher.SAFE_CLASS_PINNED = True` + `watcher.SAFE_ACTIONS` because the shipped defaults are deliberately deny-all (10-06's A1-unobserved decision) — the test pins a known-safe class for the duration of one test."
  - "A2 status at execution time (live re-probe, production code): `mode: state-check`, `reason: empty-log`, `entries: 0`, `head_seq: 1196` on `ses_da4f391e0ffe3SyXKRDyuPtEZa` — the route is live and SSE (the head marker parsed), but the store still carries no replayable entries. A2 still unobserved — replay stays best-effort, the state check is the authoritative half; SC4 is delivered as the stated degradation per outline flag #4."

patterns-established:
  - "Degradation vocabulary is closed and plugin-authored: `catchup ∈ {log-replay, state-check, none}`, `catchup_reason ∈ {no-cursor, replayed, empty-log, non-sse, replay-error, capped}` — future reasons require a constant-set edit plus a clamp-test update, never free text"
  - "Replay is root-only by design (`_validate_replayed_event` requires `sid == session_id`): the log route is per-session and the tree membership filter still applies at dispatch, so a replayed child event can never be delivered by this path"

requirements-completed: [WAKE-09]

# Coverage metadata (#1602) — one entry per shipped deliverable.
coverage:
  - id: D1
    description: "Tracer (replay half): a re-arm whose persisted cursor holds last_seq 41 recovers one missed done event from the log route — exit 0, one line, status done, catchup log-replay/replayed, detail names the recovered type, cursor last_seq advanced to 55; the same frame on the live stream produces exactly ONE wake"
    requirement: WAKE-09
    verification:
      - kind: unit
        ref: "tests/test_watcher.py#test_tracer_replay_recovers_missed_done_once"
        status: pass
    human_judgment: false
  - id: D2
    description: "Tracer (degradation half): a 200 text/html log body (SPA shell) parses nothing and degrades to the mandatory state check — state-check/non-sse; an SSE body carrying only log.synced yields empty-log; both wake via the arm-time state check, one line, exit 0"
    requirement: WAKE-09
    verification:
      - kind: unit
        ref: "tests/test_watcher.py#test_tracer_replay_spa_trap_falls_back_to_state_check"
        status: pass
      - kind: unit
        ref: "tests/test_watcher.py#test_tracer_replay_empty_log_falls_back_to_state_check"
        status: pass
    human_judgment: false
  - id: D3
    description: "Cold start: with no cursor file, zero requests are issued to the log route, the watch arms exactly as 10-01 left it, and every wake carries catchup none/no-cursor"
    requirement: WAKE-09
    verification:
      - kind: unit
        ref: "tests/test_watcher.py#test_replay_cold_start_skips_log_route"
        status: pass
    human_judgment: false
  - id: D4
    description: "Validation: malformed JSON, non-dict payloads, non-string types, foreign session ids, seqs at or below the cursor/high-water, and seq-less entries at/below last_created are all dropped with no wake and no cursor advance; non-monotonic streams keep the highest seq; the created-fallback governs when no seq exists"
    requirement: WAKE-09
    verification:
      - kind: unit
        ref: "tests/test_watcher.py#test_replay_drops_malformed_and_foreign_events"
        status: pass
      - kind: unit
        ref: "tests/test_watcher.py#test_replay_drops_non_monotonic_and_covered_sequences"
        status: pass
      - kind: unit
        ref: "tests/test_watcher.py#test_replay_created_fallback_when_seq_absent"
        status: pass
    human_judgment: false
  - id: D5
    description: "Degradation and bounds: a log stream raising MID-iteration (after yielding a valid entry) and an HTTP-error answer both degrade to state-check/replay-error with the partial read discarded (watch arms normally, no fabricated wake); more than REPLAY_MAX_EVENTS entries stop at the cap with reason capped"
    requirement: WAKE-09
    verification:
      - kind: unit
        ref: "tests/test_watcher.py#test_replay_error_degrades_and_arms"
        status: pass
      - kind: unit
        ref: "tests/test_watcher.py#test_replay_cap_bounds_events"
        status: pass
    human_judgment: false
  - id: D6
    description: "Interaction: recovered events run the same rules — a recovered permission.asked goes through 10-06's check-before-answer engine (pinned-safe → one `once` POST, no wake; resolved → zero POSTs, no wake; unreadable → escalate, one blocked wake with gate permission, zero POSTs), and a recovered event whose status is not in `until` is not a wake (cursor still advances)"
    requirement: WAKE-09
    verification:
      - kind: unit
        ref: "tests/test_watcher.py#test_replay_permission_asked_uses_permission_engine"
        status: pass
      - kind: unit
        ref: "tests/test_watcher.py#test_replay_event_outside_until_is_not_a_wake"
        status: pass
    human_judgment: false
  - id: D7
    description: "GET-only bounded request: the log request records method GET with params {'after': <decimal string>, 'follow': 'false'} from the fake's request log; the param builder never emits a bare int or follow true"
    requirement: WAKE-09
    verification:
      - kind: unit
        ref: "tests/test_watcher.py#test_replay_request_is_get_with_after_and_follow_false"
        status: pass
    human_judgment: false
  - id: D8
    description: "Payload contract additive only: list(payload)[:10] equals the ten contractual keys and catchup/catchup_reason sit after the existing tail on EVERY wake; values are clamped to the enum sets (junk → state-check/replay-error, absent → none/no-cursor); the line stays single-line valid JSON within the 1000-char budget"
    requirement: WAKE-09
    verification:
      - kind: unit
        ref: "tests/test_watcher.py#test_catchup_payload_keys_follow_permission_tail"
        status: pass
      - kind: unit
        ref: "tests/test_watcher.py#test_replay_catchup_values_are_clamped_to_enums"
        status: pass
    human_judgment: false
  - id: D9
    description: "Live A2 re-probe through production code (opt-in): the durable-log route is re-probed via replay_catchup — a non-sse answer FAILS (SPA trap), the result must be enum-shaped, an empty store PASSES and is printed; execution-time observation: entries 0, head_seq 1196, reason empty-log → A2 still unobserved"
    requirement: WAKE-09
    verification:
      - kind: integration
        ref: "tests/test_watcher.py#test_live_log_route_probe (HERMES_OPENCODE_LIVE=1: 1 passed, observation {mode: state-check, reason: empty-log, entries: 0, head_seq: 1196})"
        status: pass
    human_judgment: false

# Metrics
duration: ~31min
completed: 2026-12-09
status: complete
---

# Phase 10 Plan 07: WAKE-09 Replay Catch-up Summary

**A re-armed watch replays the durable session log from its persisted cursor (bounded, GET-only, SPA-trap-guarded), recovers missed events exactly once through the shared dispatch rules, and always states which catch-up path ran — `catchup`/`catchup_reason` on every wake, never a silent skip.**

## Performance

- **Duration:** ~31 min
- **Started:** 2026-12-09T13:59:02Z
- **Completed:** 2026-12-09T14:30:00Z
- **Tasks:** 3
- **Files modified:** 2

## Accomplishments

- WAKE-09 / ROADMAP SC4 delivered: replay catch-up from the persisted cursor with the live-verified D-12 route shape (`after` decimal string, `follow=false`, `log.synced` head marker) and the stated-degradation contract (D-12/A2)
- The WAKE-09 concurrency edge is closed structurally: replay consumed to completion before `/event` opens, cursor is the single dedup authority, a recovered terminal event exits before the stream opens
- Assumption A2 re-probed live through production code: the route is up and SSE (head marker seq 1196 parsed) but the store carries zero replayable entries — replay stays best-effort, the state check is the authoritative half
- Phase regression gates green: offline suite 242 passed / 16 skipped (baseline 228/15 + 14 new tests + 1 new opt-in skip), targeted replay command 5 passed, register-tool count 12, exit codes {0, 2, 3}, GET-only to the log route

## Task Commits

Each task was committed atomically:

1. **Task 1 (tracer): RED** — `1a9317e` (test) — 6 failing tracer/contract tests, `RED_EVIDENCE_OK` (`.gsd/tdd-evidence/10-07/red-task1.json` + `.xml`)
2. **Task 1 (tracer): GREEN** — `8de9930` (feat) — replay reader, `_dispatch` extraction, catch-up arm, payload tail, compact-separator budget fix
3. **Task 2: regression pins** — `d8ad971` (test) — nine hardening pins (unexpected GREEN; five mutation-verified, evidence `.gsd/tdd-evidence/10-07/green-task2-note.json`)
4. **Task 3: live probe + gates** — `2d8693a` (test) — `test_live_log_route_probe` (A2 observation recorded above)

**Plan metadata:** (this docs commit)

_Note: the ledger bracket `1570e26..2d8693a` measures 5 commits; one (`088ba87`, docs logbook E-29/pilot) is a parallel-session commit that interleaved before the plan's first commit — the plan itself made the 4 commits above._

## Files Created/Modified

- `plugin/watcher.py` — `REPLAY_READ_TIMEOUT_S`/`REPLAY_DEADLINE_S`/`REPLAY_MAX_EVENTS`, `_CATCHUP_MODES`/`_CATCHUP_REASONS`, `_log_route_params`, `replay_catchup`, `_validate_replayed_event`, `_catchup_tail`; the catch-up arm + `_dispatch` extraction + replay consumption in `_run_watch`; the clamped payload tail in `_build_payload`; compact separators in `main()`
- `tests/test_watcher.py` — fake log-route routing (`log_status`/`log_content_type`/`log_frames`/`log_exc`/`log_requests`/`log_raw`, mid-iteration `_exploding_lines`), `replay_cursor` helper, 14 offline tests (5 tracer/contract + 9 hardening pins), the live A2 probe

## Decisions Made

See frontmatter `key-decisions` — the phantom-`_finish`/`_run_watch` wiring correction (10-04/10-05/10-06 precedent), the consumption ordering, the error-exit wrap, the `-k`-pattern test names, the unexpected-GREEN handling, the compact-separator budget fix, and the deny-all-permission monkeypatch are all recorded there with rationale.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Phantom `_finish` / `_run_core` placement corrected to `_run_watch`**
- **Found during:** Task 1 (RED analysis)
- **Issue:** The plan's action text names a `_finish(code, result)` closure and puts the arm "in `_run_core`"; the shipped code has no `_finish` and `_run_core` is the tree fan-out wrapper — the real arm site and SSE loop are `_run_watch`
- **Fix:** Catch-up arm, `_dispatch` and replay consumption wired in `_run_watch` at the real return sites; replay consumed after the fail-fast session check, before tree refresh/sweep and before `/event` opens
- **Files modified:** plugin/watcher.py
- **Verification:** tracer tests (stream never opens on a recovered terminal; one wake with the stream copy present)
- **Committed in:** `8de9930` (same correction 10-04/10-05/10-06 documented)

**2. [Rule 1 - Bug] 1000-char concise-mode budget collision from the additive tail**
- **Found during:** Task 1 (GREEN full-suite run)
- **Issue:** The tree-sweep permission-escalation payload was already 966 chars before the catchup tail; +49 chars → 1024 > the 09-04/WAKE-06 1000-char budget (`test_arm_time_destructive_permission_blocks_without_post` failed)
- **Fix:** Compact JSON separators (`,`, `:`) in `main()`'s stdout line — key order, values and single-line JSON semantics unchanged, parsers ignore insignificant whitespace; every wake back inside the budget with headroom
- **Files modified:** plugin/watcher.py
- **Verification:** full suite 233 passed (then 242 after Tasks 2-3); no test depends on JSON spacing (grep-verified)
- **Committed in:** `8de9930`

**3. [Rule 1 - Bug] Plan test names adjusted to the plan's own FIXED `-k` verify patterns**
- **Found during:** Task 1
- **Issue:** The plan's verify commands select `tracer_replay`/`replay` tokens, but its prose test names (`test_replay_empty_log_...`, `test_catchup_values_are_clamped_to_enums`) would not match them
- **Fix:** `test_tracer_replay_empty_log_falls_back_to_state_check` and `test_replay_catchup_values_are_clamped_to_enums` — the verify patterns are the plan's contract, the names serve them
- **Files modified:** tests/test_watcher.py
- **Verification:** both `-k` commands pass with the plan's expected counts (5 / 13)
- **Committed in:** `1a9317e`, `d8ad971`

**4. [Rule 1 - Bug] `test_payload_contract` exact-equality cases updated for the unconditional tail**
- **Found during:** Task 1
- **Issue:** Cases (a)/(c) asserted exact ten-key equality; the catchup tail is unconditional on every wake, so exact equality can never hold again
- **Fix:** Prefix assertion `list(payload)[:10]` + explicit `catchup == "none"` / `catchup_reason == "no-cursor"` assertions (the cold-start defaults)
- **Files modified:** tests/test_watcher.py
- **Verification:** contract test green; index-0-9 order still pinned
- **Committed in:** `1a9317e`

**5. [Rule 1 - refinement] Post-arm error exit carries the stated catch-up state**
- **Found during:** Task 1
- **Issue:** The "OpenCode event stream unreachable" error return bypassed the arc, so a post-arm error exit would render the cold-start default instead of the path that actually ran
- **Fix:** Wrapped with `_arc_result` so every exit after the catch-up arm states its catchup/catchup_reason (D-12: never silent about which path ran)
- **Files modified:** plugin/watcher.py
- **Committed in:** `8de9930`

**6. [Handling] Task 2 unexpected GREEN — mutation-verified pins, no fabricated RED**
- **Found during:** Task 2 (RED run)
- **Issue:** Task 1 shipped the reader to full spec, so all nine Task-2 pins passed on first run; a genuine RED was unreachable without removing shipped behavior. (The first RED run's 5 failures were a TEST bug — `replay_cursor` seeded `watch-a` while the tests ran under other watch ids — fixed in the test file before any commit.)
- **Handling:** Five representative pins mutation-verified (high-water drop, content-type guard, enum clamp, event cap, follow param — all CAUGHT, source restored byte-identical); committed as regression pins with the evidence note; the 10-05 Task-3 precedent
- **Committed in:** `d8ad971`

---

**Total deviations:** 5 auto-fixed/refinements (Rule 1) + 1 handling note
**Impact on plan:** All corrections necessary for correctness or contract compliance; no scope creep. The plan's prohibitions all held: no text/html route treated as working, no silent catch-up skip, no non-GET to the log route, no replayed event at/below the cursor.

## Issues Encountered

- **E-27 remains OPEN — this plan does NOT close it, and does not claim to.** E-27 (STATE.md, phase-10 gate criterion from the pilot): a `--tree` watch woke spuriously on a replayed `permission.asked` from an already-terminal CHILD while the arm-time sweep reported clean. This plan's replay is **root-only by design** (`_validate_replayed_event` requires `sid == session_id`), so the replay path cannot deliver a child event; the E-27 defect lives in the live-stream/cursor path in tree mode, which 10-07's `_dispatch` extraction preserves byte-for-byte. The gate criterion (arming a tree watch on a root whose child has a recent permission must produce no wake) is therefore still tracked to closure outside this plan — honest status: not addressed, not fabricated.
- The parallel-session logbook commit `088ba87` interleaved between the ledger write and the plan's first commit; it touched only `.planning/` docs, no impact on the plan's files or measurements (noted in Task Commits).

## User Setup Required

None - no external service configuration required. (The live A2 probe is opt-in: `HERMES_OPENCODE_LIVE=1`.)

## Next Phase Readiness

- 10-08 (docs contract) can document the `catchup`/`catchup_reason` tail and the six degradation reasons from the closed enum sets
- E-27 stays open as a phase-10 gate item on the live-stream/cursor tree path — it needs its own plan or a cursor-path fix outside WAKE-09's root-only replay
- A2's live observation (head marker seq 1196, zero stored entries) is recorded above; if a future live probe ever observes stored entries, the replay half becomes testable end-to-end without code changes

## Self-Check: PASSED

- `.planning/phases/10-watch-lifecycle-ops/10-07-SUMMARY.md` — FOUND
- Commits `1a9317e`, `8de9930`, `d8ad971`, `2d8693a` — all ancestors of HEAD (FOUND)
- `plugin/watcher.py`, `tests/test_watcher.py` — tracked (git ls-files)
- Stub scan: no TODO/FIXME/placeholder patterns in the modified sources

---
*Phase: 10-watch-lifecycle-ops*
*Completed: 2026-12-09*