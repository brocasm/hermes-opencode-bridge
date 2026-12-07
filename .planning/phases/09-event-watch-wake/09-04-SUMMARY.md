---
phase: 09-event-watch-wake
plan: 04
subsystem: api
tags: [hermes, opencode, watcher, sse, rearm-guidance, wake-payload, form-reply]

# Dependency graph
requires:
  - phase: 09-event-watch-wake (09-03, wave 3)
    provides: loop-mode watcher (_subscription_types, --loop-through-blocked, arc keys loop_through_blocked/last_status/blocked_reached), armed-return echo shape, _build_payload contractual key set
provides:
  - "Armed watch_session returns carry rearm ('re-arm-fresh' default / 'drop' loop) + plugin-authored next_action in both opencode and herdr branches"
  - "Every answer_form return (ok/escalate/error x6 sites) carries the rearm/next_action pair via _answer_guidance()"
  - "Watcher payload: contractual ten keys in fixed essentials-first order (snapshot + rearm ahead of free-text detail), arc keys appended after"
  - "subscribe_events event_types sent as repeated ('types', t) two-tuple params (comma-join HTTP 400 defect fixed)"
  - "schemas.py + README.md contract docs aligned with the implemented wire format and return shapes"
affects: [09-05 (sync/deploy + live backstop + README final pass), verify-work (validation rows 09-04-01, 09-06-01 now bound)]

# Actuals (#2632) — chars/4 over the realized diff (74d385c..HEAD), never a harness token count.
actuals:
  tokens: 7984
  tasks: 3
  commits: 3
  plan_head_before: 74d385c1b07b70d2ad5eaf53c38ea28a275245e8
  plan_head_after: ba6008119481737bf2397e393c1514d6614446fd

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Guidance-constant pattern: module-level (rearm, next_action) constant maps, merged into returns via a local helper — never server-derived text"
    - "Essentials-first ordered payload: fixed contractual key order; truncation-survivable snapshots precede free-text fields; additive enrichment strictly after"
    - "Repeated query-param serialization: httpx two-tuple list ([('types', t), ...]) instead of a comma-joined value"

key-files:
  created: []
  modified:
    - plugin/tools.py
    - plugin/watcher.py
    - plugin/schemas.py
    - plugin/README.md
    - tests/test_watcher.py
    - tests/test_subscribe_events.py

key-decisions:
  - "rearm/next_action are plugin-authored module constants only (D-03/T-9-08); server text is never interpolated into either field"
  - "Arm-time rearm is a hint; the wake payload's own rearm is authoritative — test_rearm_guidance pins armed->wake agreement (default arm 're-arm-fresh' vs done wake 'drop' + do-not-re-arm)"
  - "Contractual ten keys emitted essentials-first (WAKE-06/D-04): status, matched, session_id, rearm, fired_event, outcome, form_confirmed, until, detail, next_action — gateway concise truncation can never eat the D-04 snapshot"
  - "answer_form pair merged via _answer_guidance(kind) at all six return sites; existing keys/values byte-identical, 200-char detail bound untouched"
  - "event_types -> repeated ('types', t) params; no-filter requests byte-identical (query stays None); wire format pinned by exact list-of-tuples assertion + no-comma assertion"
  - "list_pending_forms intentionally gains no guidance fields (it is a read-only listing, not a wake decision point) — recorded, not a gap"

patterns-established:
  - "Guidance constants next to _WATCH_STATUSES (_ARMED_REARM_*/_NEXT_ACTION_ARMED_*) and _ANSWER_GUIDANCE map — future wake-related tools reuse the vocabulary"
  - "One-line JSON wake with fixed key order + bounded detail (_safe_line 300) is the phase's payload contract"

requirements-completed: [WAKE-04, WAKE-06]

# Coverage metadata (#1602)
coverage:
  - id: D1
    description: "watch_session armed returns carry rearm + next_action (opencode loop-aware, herdr default); opencode mode spawns nothing; done wake of a default-armed watch says drop + do-not-re-arm"
    requirement: WAKE-04
    verification:
      - kind: unit
        ref: "tests/test_watcher.py#test_rearm_guidance"
        status: pass
    human_judgment: false
  - id: D2
    description: "answer_form returns rearm + next_action on every path (ok -> re-arm-fresh; escalate/missing-answers -> drop with never-auto-answer text, no POST; missing-id/400 -> drop); pre-existing answer_form assertions unchanged"
    requirement: WAKE-04
    verification:
      - kind: unit
        ref: "tests/test_watcher.py#test_answer_form_rearm_guidance"
        status: pass
    human_judgment: false
  - id: D3
    description: "Every watcher exit prints exactly one bounded JSON line; ten contractual keys in fixed essentials-first order; loop-mode enrichment only after index 9; done/error paths pinned"
    requirement: WAKE-06
    verification:
      - kind: unit
        ref: "tests/test_watcher.py#test_payload_contract"
        status: pass
    human_judgment: false
  - id: D4
    description: "subscribe_events sends event_types as repeated types params (no comma in any value); schemas + README document the implemented wire format and armed return shape"
    requirement: WAKE-06
    verification:
      - kind: unit
        ref: "tests/test_subscribe_events.py#test_event_types_query_param"
        status: pass
    human_judgment: false

# Metrics
duration: 10min
completed: 2026-12-07
status: complete
---

# Phase 09 Plan 04: Re-Arm Guidance & Payload Contract Summary

**Armed watches and answer_form returns carry plugin-authored rearm/next_action guidance; watcher wakes print one bounded JSON line with the ten contractual keys in essentials-first order; subscribe_events sends repeated types params (comma-join HTTP 400 fixed).**

## Performance

- **Duration:** 10 min
- **Started:** 2026-12-07T19:33:37Z
- **Completed:** 2026-12-07T19:43:30Z
- **Tasks:** 3
- **Files modified:** 6

## Accomplishments

- WAKE-04: `watch_session` armed returns (opencode loop-aware + herdr) and all six `answer_form` returns carry `rearm` ∈ {`re-arm-fresh`, `drop`} plus plugin-authored `next_action`; `test_rearm_guidance` proves the armed guidance and the resulting done wake agree (default arm → done wake `drop` + do-not-re-arm), countermanding the blind-re-arm wake loop (Pitfall 5).
- WAKE-06: `_build_payload` emits the contractual ten keys in the fixed essentials-first order finalized by this plan (snapshot + rearm ahead of free-text `detail`/`next_action`); `test_payload_contract` pins exact ordered key equality on done/loop/error paths, enrichment after index 9, one line < 1000 chars, no raw newline, `rearm` in the two-value enum.
- Adjacent defect fixed: `subscribe_events` `event_types` now serialized as repeated `("types", t)` params — the comma-joined value is HTTP 400 on OpenCode v2.4.5 (research Pitfall 7 / Live-Enum #3-#4, T-9-09); wire-format test updated to the list-of-tuples assertion; schemas.py and README no longer advertise the stale contract.

## Task Commits

Each task was committed atomically:

1. **Task 1 (tracer): re-arm guidance on armed returns + essentials-first payload order** - `18b3cde` (feat)
2. **Task 2: answer_form returns rearm + next_action on every path** - `105bbbd` (feat)
3. **Task 3: subscribe_events repeated types params + contract docs** - `ba60081` (fix)

## Files Created/Modified

- `plugin/tools.py` — armed-constants block (`_ARMED_REARM_DEFAULT/_LOOP`, `_NEXT_ACTION_ARMED_DEFAULT/_LOOP`), `_ANSWER_GUIDANCE` map + `_answer_guidance()` helper merged into all answer_form returns, `rearm`/`next_action` on both armed returns, subscribe_events repeated-param serialization
- `plugin/watcher.py` — `_build_payload` contractual ten keys reordered essentials-first (values, `_safe_line` bounding, arc-key append behavior unchanged)
- `plugin/schemas.py` — event_types description (repeated params + HTTP 400 note), ANSWER_SCHEMA rearm/next_action return contract, subscribe/watch schema descriptions corrected ("gateway-run OpenCode-native waiter"), WATCH_SESSION_SCHEMA armed shape `{handle, pid: null, command, wake_requires, rearm, next_action}` + re-arm rule
- `plugin/README.md` — answer_form guidance bullets, subscribe_events repeated-param wire format, watch_session "Re-arm guidance" + "Wake payload contract" sections
- `tests/test_watcher.py` — `test_rearm_guidance` (09-04-01), `test_payload_contract` (09-06-01), `test_answer_form_rearm_guidance`
- `tests/test_subscribe_events.py` — `test_event_types_query_param` asserts exact list-of-tuples params + no comma-bearing value

## Decisions Made

- Followed the plan as specified; the only judgment calls were wording of the plugin-authored guidance texts (must name both outcomes for the default arm; escalate text must contain "do not" per the test spec and AF-7).
- `list_pending_forms` intentionally gains no guidance fields — it is a read-only listing, not a wake decision point. Recorded so a future verifier does not file it as a gap.

## Deviations from Plan

None - plan executed exactly as written. (No auto-fixes were needed; the full offline suite stayed green at every task boundary: 120 → 121 → 121 passed, 14 skipped throughout, baseline 118 + 3 new tests.)

## Threat Surface

Threat register T-9-08 (server text laundering into guidance), T-9-09 (filter-list smuggling via comma-joined params), T-9-10 (unbounded wake payload / newline injection), T-9-SC (status-vocab drift) — all four mitigations implemented and test-pinned by this plan (D-03 constants-only, repeated-param serialization, one bounded line + `_safe_line` 300, exact key order + vocab unchanged). No new endpoints, auth paths, file access, or trust-boundary schemas introduced.

## Issues Encountered

None.

## Validation Bindings

- `09-04-01` (No wake loop on re-arm of done session) → bound to `tests/test_watcher.py::test_rearm_guidance` (passing).
- `09-06-01` (No newline injection; bounded detail) → bound to `tests/test_watcher.py::test_payload_contract` (passing).
- Live backstop (HERMES_OPENCODE_LIVE=1 subscribe against v2.4.5, repeated-param encoding returning `ok` not HTTP 400) is 09-05's — deliberately NOT run here (opt-in only).

## Next Phase Readiness

- 09-05 owns: repo→install sync (`~/.hermes/plugins/hermes-opencode-bridge/` still holds the pre-phase-9 copy per deferred-items.md #2), README final pass, and the live backstop run.
- Landmines in deferred-items.md (test_smoke_e2e.py sys.path side effect, stale installed copy) remain 09-05's scope — untouched here.
- Registry stays at 10 tools; no dependency added; answer_form's five pre-existing assertions untouched and green.

---
*Phase: 09-event-watch-wake*
*Completed: 2026-12-07*

## Self-Check: PASSED

All task commits (18b3cde, 105bbbd, ba60081) are ancestors of HEAD; all six key files exist; SUMMARY.md exists. Full offline suite green: 121 passed, 14 skipped.
