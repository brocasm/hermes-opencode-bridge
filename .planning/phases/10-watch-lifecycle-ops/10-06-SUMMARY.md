---
phase: 10-watch-lifecycle-ops
plan: 06
subsystem: infra
tags: [watch, permission-gate, safe-class, auto-answer, check-before-answer, cli, phase-10]

# Dependency graph
requires:
  - phase: 10-02
    provides: "generation-guarded registry takeover + `_record_exit`, the labeled `cancelled` non-event, and the 12-tool one-way lock this plan must not break"
  - phase: 10-04
    provides: "the arm-time tree sweep (`_sweep_tree_gates`, the five-key `tree.sweep` shape, `_pending_permission_state`, root-first-then-sorted member order) that this plan's permission branch hands off to — the read-only sweep becomes answer-then-re-sweep for a permission hit"
  - phase: 10-05
    provides: "the `_run_watch` main loop, `_now_ms()` wall-clock helper, and the additive payload-tail ordering (`stale` rides after the ten contractual keys; the gate tail rides after `tree`/`stale`)"
provides:
  - "GATE-01 / ROADMAP SC5: a permission gate a wake reports is now answerable. A `permission.asked` of the pinned safe class is checked (`GET /session/<sid>/permission/<rid>`) then auto-answered `once` with exactly one POST — no wake — and the run's terminal wake carries the additive tail `gate: \"permission\"`, `auto_answered: \"once\"`, `permission_id`"
  - "Fail-closed safe-class matcher: `SAFE_CLASS_PINNED = False` and `SAFE_ACTIONS = {}` at HEAD deny EVERY request shape (byte-for-byte exact action+resources, no normalization); unknown/truncated/non-list/missing/unreadable all escalate with zero POSTs"
  - "E-21 check-before-answer: a 404 check marks the gate resolved (no POST, no wake); a POST answering 404/409 is resolved-elsewhere (skip, no retry); a duplicate request id is answered at most once per arc; the per-arc cap `_PERMISSION_MAX_AUTO_ANSWERS = 5` escalates the sixth instead of answering"
  - "Arm-time tree permission handoff: a tree sweep hitting a descendant permission evaluates the safe class — a safe one is auto-answered `once` (one POST, no wake) and the sweep re-runs once; a non-safe one escalates `blocked` with `gate: \"permission\"`/`auto_answered: False` and zero POSTs; a form hit keeps 10-04's behaviour byte-for-byte (AF-7)"
  - "CLI surfaces, not registered tools: `tools._answer_permission_main` (`--session-id`/`--request-id`/`--decision once|always|reject`/`--message`, check-before-answer, exit 0/2/3) and `tools._list_permissions_main` (optional `--session-id`; global `GET /permission/request` otherwise), reachable through the widened `sys.argv[1]` dispatch beside `watch`; `plugin/__init__.py` still registers exactly 12 tools"
  - "constraints held: registry stays 12 tools, no new exit code (0/2/3 only), no new SSE subscription type (`permission.asked` already in `BLOCKED_EVENTS`), no new HTTP route beyond the two live-verified permission routes, no new package, the ten contractual payload keys keep indices 0-9"
affects: ["10-07 cursor/replay E-27 owner (the gate tail is additive; a resolved-elsewhere gate never advances the cursor or the error budget)", "10-08 docs contract (plugin/README.md + COVERAGE.md must document the `gate`/`auto_answered`/`permission_id` tail and the `answer-permission`/`list-permissions` CLI subcommands)", "12 deploy gate"]

# Actuals (#2632) — chars/4 over the realized diff of the files this plan changed.
actuals:
  tokens: 22803
  tasks: 3
  commits: 4
  plan_head_before: 81ad08881068d1b3c93f2707864bb2cf536c4363
  plan_head_after: 70a133f359887f75f3d98eca51b41d11beee2e73

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "the safe-class policy is deliberately UNPINNED and fail-closed: `SAFE_CLASS_PINNED = False` + `SAFE_ACTIONS = {}` ship the MECHANISM without committing to any breadth; flipping the pin is a separate POLICY decision gated on a live observation (A1), recorded here rather than inferred"
    - "check-before-answer is mandatory at every POST site (E-21): a GET on the request state precedes the reply POST, so a gate already resolved by another actor is skipped, never re-answered; the reply body is exactly `{\"decision\": \"once\"}` for the waiter (one key, `additionalProperties: false`)"
    - "action comparison is EXACT byte equality (case-sensitive, no strip/casefold/normalization) so normalizing can never widen the allowlist; the request id must fullmatch `^per[A-Za-z0-9_-]*$` before it is interpolated into the reply URL (T-10-29 path-steering guard)"
    - "additive-only payload growth: `gate` / `auto_answered` / `permission_id` ride AFTER the ten contractual keys, after loop-mode enrichment, after `tree` and after `stale`; a wake with no gate involvement carries none of the three keys; single line, valid JSON"
    - "the arm-time permission branch supersedes 10-04's read-only sweep guidance for a PERMISSION hit only (a FORM hit stays byte-for-byte read-only); the `tree.sweep` key set is never mutated — a re-pass replaces the dict wholesale with a freshly computed one"

key-files:
  created:
    - tests/test_permission_gate.py
  modified:
    - plugin/watcher.py
    - plugin/tools.py
    - plugin/schemas.py
    - tests/test_watcher.py
    - tests/test_tree_watch.py

key-decisions:
  - "A1 (safe-class live values) is UNOBSERVED: the env-gated field-verification test ran with `HERMES_OPENCODE_LIVE=1` and found NO pending permission request to observe, so `SAFE_ACTIONS` stays `{}` and `SAFE_CLASS_PINNED` stays `False` — outcome (b). A fabricated allowlist is invalid; the matcher is fail-closed and every permission escalates until a real observation is transcribed."
  - "Check-before-answer at every POST site (E-21): a 404 on the state GET means resolved-elsewhere (no POST, no wake, one skip recorded); a POST answering 404/409 is also resolved-elsewhere (no retry). The waiter never blind-posts."
  - "The waiter's decision is the literal `once` and nothing else; `always` and `reject` are PO-only and reachable ONLY through the `answer-permission` CLI (which carries a plugin-authored note that `always` persists project allow rules and `reject` also rejects sibling requests). AF-7 (no auto-answering forms) is untouched."
  - "Per-arc cap `_PERMISSION_MAX_AUTO_ANSWERS = 5`: past the cap the waiter escalates instead of answering, so an auto-answer storm cannot hot-loop; a duplicate request id in the same arc is answered at most once (shared `answered` set)."
  - "The arm-time permission handoff supersedes 10-04's read-only sweep guidance for a permission hit: a safe descendant permission is now answered `once` and the sweep re-runs once (a still-pending form or another permission is then reported); a destructive one escalates with zero POSTs. A FORM hit keeps 10-04 byte-for-byte."
  - "The plan named a `_finish(code, result)` closure and put the arm-time branch 'in `_run_core`'; the shipped code has no `_finish` and the real arm site is `_run_watch` — the handoff was wired at the real return sites, preserving intent (the same correction 10-04/10-05 documented)."
  - "CLI subcommands, not a 13th tool: `answer-permission`/`list-permissions` widen the `sys.argv[1]` dispatch beside `watch`; `plugin/__init__.py` is untouched and the registered-tool count stays 12 (D-02 one-way lock)."

patterns-established:
  - "Permission ids are validated (`^per[A-Za-z0-9_-]*$`) before interpolation into any REST path, mirroring the watcher's pattern and tightened path-safe (no `/`, `..`, whitespace, query/fragment) — T-10-29"
  - "Every escalation test asserts `fake.permission_posts == []` AND `fake.posts == []`, so a denied gate is provably POST-free across both permission and form reply routes"
  - "The self-contained `_PGFakeClient` mirrors the live service: a reply POST removes the answered request, so a re-sweep sees it gone; per-session permission/form lists + a global `/permission/request` route back the arm-time and CLI tests without a live service"

requirements-completed: [GATE-01]

# Coverage metadata (#1602) — one entry per shipped deliverable.
coverage:
  - id: D1
    description: "Tracer (safe half): a `permission.asked` of the pinned safe class is checked then auto-answered `once` (exactly one POST, body `{\"decision\":\"once\"}`), the watch does NOT exit on the answer, and the terminal done wake is one line, exit 0, carrying `gate: \"permission\"`, `auto_answered: \"once\"`, `permission_id`"
    requirement: GATE-01
    verification:
      - kind: unit
        ref: "tests/test_permission_gate.py#test_tracer_safe_permission_auto_answer_once_then_done_wake"
        status: pass
    human_judgment: false
  - id: D2
    description: "Tracer (negative half): a destructive/malformed/unknown permission produces ZERO POSTs and one escalation wake — exit 0, `status: blocked`, `gate: \"permission\"`, `auto_answered: false`, `next_action == _NEXT_ACTION_PERMISSION_ESCALATION`, detail with no id and no server text"
    requirement: GATE-01
    verification:
      - kind: unit
        ref: "tests/test_permission_gate.py#test_tracer_destructive_permission_escalates_without_post"
      - kind: unit
        ref: "tests/test_permission_gate.py#test_tracer_malformed_permission_frame_escalates_without_post"
        status: pass
    human_judgment: false
  - id: D3
    description: "Fail-closed matcher: `SAFE_CLASS_PINNED = False` denies every shape (including a value that would match a pinned allowlist); pinned, exact action+resources is the only safe pair — unknown action, non-list/mixed resources, `truncated: True`, missing action/resources all deny (byte-for-byte, no normalization)"
    requirement: GATE-01
    verification:
      - kind: unit
        ref: "tests/test_permission_gate.py#test_matcher_fail_closed_when_unpinned"
      - kind: unit
        ref: "tests/test_permission_gate.py#test_matcher_allows_exact_pinned_action_and_resources"
      - kind: unit
        ref: "tests/test_permission_gate.py#test_matcher_denies_unknown_action"
      - kind: unit
        ref: "tests/test_permission_gate.py#test_matcher_denies_nonlist_or_mixed_resources"
      - kind: unit
        ref: "tests/test_permission_gate.py#test_matcher_denies_truncated_request"
        status: pass
    human_judgment: false
  - id: D4
    description: "E-21 check-before-answer: a 404 state GET marks the gate resolved (no POST, no wake); an unreadable/`unknown` state never blind-posts; a POST answering 404/409 is resolved-elsewhere (skip, no retry)"
    requirement: GATE-01
    verification:
      - kind: unit
        ref: "tests/test_permission_gate.py#test_check_before_answer_404_skips_without_post"
      - kind: unit
        ref: "tests/test_permission_gate.py#test_check_before_answer_unknown_state_never_blind_posts"
      - kind: unit
        ref: "tests/test_permission_gate.py#test_concurrency_resolved_elsewhere_post_404_skipped"
        status: pass
    human_judgment: false
  - id: D5
    description: "AF-7 intact: a `form.created` gate wakes `blocked` with `gate: \"form\"` and ZERO POSTs against any permission or form reply route; `answer_form` remains the only form surface; a form on the same member as a permission wins the wake and the permission is never POSTed"
    requirement: GATE-01
    verification:
      - kind: unit
        ref: "tests/test_permission_gate.py#test_forms_never_auto_answered"
      - kind: unit
        ref: "tests/test_permission_gate.py#test_arm_time_form_wins_over_permission_on_one_member"
        status: pass
    human_judgment: false
  - id: D6
    description: "Arm-time tree permission handoff: a safe descendant permission is auto-answered `once` (one POST, no wake) and the sweep re-runs once; a destructive one escalates `blocked` with zero POSTs and `tree.sweep.hit` unchanged in shape; an empty `\"data\": []` list arms normally with no `gate` key"
    requirement: GATE-01
    verification:
      - kind: unit
        ref: "tests/test_permission_gate.py#test_arm_time_safe_permission_auto_answered_without_wake"
      - kind: unit
        ref: "tests/test_permission_gate.py#test_arm_time_destructive_permission_blocks_without_post"
      - kind: unit
        ref: "tests/test_permission_gate.py#test_empty_permission_lists_arm_normally"
        status: pass
    human_judgment: false
  - id: D7
    description: "CLI `answer-permission`: validates both ids before interpolation, checks current state first (404 = resolved, no POST), forwards `message` only for `reject`, prints one JSON object, exit 0/2/3; an invalid `--decision` is an argparse error with no client built"
    requirement: GATE-01
    verification:
      - kind: unit
        ref: "tests/test_permission_gate.py#test_cli_answer_permission_once_posts_decision"
      - kind: unit
        ref: "tests/test_permission_gate.py#test_cli_answer_permission_reject_forwards_message"
      - kind: unit
        ref: "tests/test_permission_gate.py#test_cli_answer_permission_always_body_and_note"
      - kind: unit
        ref: "tests/test_permission_gate.py#test_cli_answer_permission_invalid_decision_rejected"
      - kind: unit
        ref: "tests/test_permission_gate.py#test_cli_answer_permission_rejects_path_steering_ids"
      - kind: unit
        ref: "tests/test_permission_gate.py#test_cli_answer_permission_check_before_answer_resolved"
        status: pass
    human_judgment: false
  - id: D8
    description: "CLI `list-permissions`: no `--session-id` hits the global `/permission/request`, with it hits the per-session list; both print `{status, count, permissions, empty}` and never raise; the dispatch names both subcommands beside `watch` without registering a tool"
    requirement: GATE-01
    verification:
      - kind: unit
        ref: "tests/test_permission_gate.py#test_cli_list_permissions_global_and_session"
      - kind: unit
        ref: "tests/test_permission_gate.py#test_cli_dispatch_includes_permission_subcommands"
        status: pass
    human_judgment: false
  - id: D9
    description: "Allocated edges: encoding (reply body is exactly one key `decision: once`), ordering/cap (five answered, the sixth escalates with zero POST), concurrency (a duplicate request id posts at most once; a resolved-elsewhere POST is skipped), adjacency (a form AND a safe permission on the same member at arm time count both, the wake names the form, zero permission POSTs)"
    requirement: GATE-01
    verification:
      - kind: unit
        ref: "tests/test_permission_gate.py#test_encoding_reply_body_decision_once_only"
      - kind: unit
        ref: "tests/test_permission_gate.py#test_ordering_multiple_pending_answer_cap_escalates_sixth"
      - kind: unit
        ref: "tests/test_permission_gate.py#test_auto_answer_duplicate_frame_posts_once"
      - kind: unit
        ref: "tests/test_permission_gate.py#test_adjacency_form_and_permission_same_tick"
        status: pass
    human_judgment: false
  - id: D10
    description: "Payload contract additive only: the ten contractual keys stay at indices 0-9 in fixed order; `gate`/`auto_answered`/`permission_id`, when present, each sit at an index greater than `tree` and `stale`; a no-gate wake carries none of the three; single line, valid JSON"
    requirement: GATE-01
    verification:
      - kind: unit
        ref: "tests/test_permission_gate.py#test_gate_payload_permission_escalation_tail"
      - kind: unit
        ref: "tests/test_watcher.py#test_permission_gate_payload_after_sortie_keys"
      - kind: unit
        ref: "tests/test_watcher.py#test_payload_contract"
        status: pass
    human_judgment: false
  - id: D11
    description: "No new registered tool (registry stays 12), no new exit code (0/2/3 only), no new SSE subscription type (`permission.asked` already in `BLOCKED_EVENTS`), no new HTTP route beyond the two live-verified permission routes, no new package"
    requirement: GATE-01
    verification:
      - kind: other
        ref: "python -c 'register_tool count == 12 and answer-permission/list-permissions present in tools.py and no answer_permission/list_pending_permissions tool registered' (Task-3 verify #2) — exits 0"
        status: pass
    human_judgment: false
  - id: D12
    description: "A1 field verification: the env-gated live test observes pending-permission `action`/`resources` without asserting values and skips cleanly when none are pending; with no observation the pin stays off and the matcher is fail-closed (outcome b)"
    requirement: GATE-01
    verification:
      - kind: unit
        ref: "tests/test_permission_gate.py#test_field_verify_safe_class_observation (HERMES_OPENCODE_LIVE=1 → clean skip: 'no pending permission request to observe (A1 still unobserved)')"
      - kind: other
        ref: "python -c 'watcher.SAFE_CLASS_PINNED is False and len(watcher.SAFE_ACTIONS)==0 and is_safe_class(...) is False' — exits 0 (Task-2 verify #4)"
        status: pass
    human_judgment: false

# Metrics
duration: 35min
completed: 2026-12-09
status: complete
---

# Phase 10 Plan 06: Watch Lifecycle Ops — Permission Gate Answering Summary

**Every gate a wake reports is now answerable: a `permission.asked` of the pinned safe class is checked (`GET /session/<sid>/permission/<rid>`) then auto-answered `once` with exactly one POST — no wake — and the run's terminal wake carries the additive tail `gate: "permission"` / `auto_answered: "once"` / `permission_id`; every destructive, unknown, truncated or unreadable gate escalates with ZERO POSTs, and `answer-permission`/`list-permissions` ship as CLI subcommands while the registry stays exactly 12 tools.**

## Performance

- **Duration:** ~35 min (commit span 14:01–14:35)
- **Completed:** 2026-12-09
- **Tasks:** 3 (all `tdd="true"`, Task 1 = tracer)
- **Files modified:** 5 (`plugin/watcher.py`, `plugin/tools.py`, `plugin/schemas.py`, `tests/test_watcher.py`, `tests/test_tree_watch.py`) + 1 created (`tests/test_permission_gate.py`)

## Accomplishments

- A pinned-safe permission on a watched session is answered `once` after a check-before-answer and produces NO gate wake; the run's terminal wake carries `gate: "permission"` + `auto_answered: "once"` + `permission_id`.
- The safe-class matcher is fail-closed at HEAD: `SAFE_CLASS_PINNED = False` and `SAFE_ACTIONS = {}` deny every request shape; unknown/truncated/non-list/missing/unreadable all escalate with zero POSTs.
- E-21 check-before-answer at every POST site: a 404 state GET is resolved-elsewhere (no POST, no wake); a POST answering 404/409 is skipped (no retry); a duplicate request id posts at most once; the per-arc cap (5) escalates the sixth.
- Arm-time tree handoff: a safe descendant permission is auto-answered `once` and the sweep re-runs once; a destructive one escalates with zero POSTs; a form hit keeps 10-04 byte-for-byte (AF-7).
- `answer-permission` / `list-permissions` CLI subcommands (check-before-answer, path-safe id validation, PO-only notes for `always`/`reject`) beside the `watch` dispatch — no 13th registered tool.
- Constraints held: registry stays 12 tools, exit codes stay 0/2/3, `_subscription_types()` untouched, the ten contractual payload keys keep indices 0-9.

## Task Commits

Each task was committed atomically (explicit file lists; `.planning/` noise never staged):

1. **Task 1: permission-gate engine + wake wiring (tracer, `tdd="true"`)** — `a598a4b` (test RED: created `tests/test_permission_gate.py` + extended the watcher fakes) → `6ef7bcd` (feat GREEN: `_PERMISSION_ID_RE`, `_validate_permission_id`, `SAFE_CLASS_PINNED=False`, `SAFE_ACTIONS={}`, `_PERMISSION_MAX_AUTO_ANSWERS=5`, `is_safe_class`, `_permission_request_state`, `_answer_permission_once`, `_handle_permission_gate`, `_attach_perm_gate`, `_NEXT_ACTION_PERMISSION_ESCALATION`, SSE wiring, payload gate tail)
2. **Task 2: arm-time tree permission handoff + matcher tests + A1 field verify (`tdd="true"`)** — `2c50570` (feat: `_first_pending_permission_request`, `_record_auto_answer` registry audit, arm-time permission handoff in `_run_watch`, 5 matcher + 4 arm_time/empty_permission tests, env-gated field_verify, payload gate-tail ordering; updated 10-04's `test_sweep_permission_on_descendant` to the GATE-01 contract)
3. **Task 3: CLI answer/list surfaces + encoding/ordering/concurrency/adjacency edges + AF-7 + 12-tool gates (`tdd="true"`)** — `70a133f` (feat: `_answer_permission_main`, `_list_permissions_main`, `_validate_request_id`, widened dispatch, `WATCH_SESSION_SCHEMA` description; 8 CLI tests + 5 allocated edges + 2 keyword-targeted tests)

**Plan metadata:** the docs commit that writes this SUMMARY + STATE.md + ROADMAP.md follows this file.

## Files Created/Modified

- `tests/test_permission_gate.py` (CREATED) — self-contained `_PGFakeClient`/`_PGResp`/`_pg_mock`/`_cli_mock`, frame helpers, the `permission_policy` fixture, the tracer + matcher + arm_time + empty_permission + field_verify + CLI + edge tests (30 tests total).
- `plugin/watcher.py` — the permission engine (policy constants, `is_safe_class`, `_permission_request_state`, `_answer_permission_once`, `_permission_event_request`, `_handle_permission_gate`, `_attach_perm_gate`, `_NEXT_ACTION_PERMISSION_ESCALATION`), the SSE consumer wiring (permission.asked checked/answered before blocked dispatch), `_first_pending_permission_request` + `_record_auto_answer` (registry `last_auto_answer` audit, best-effort), the arm-time permission handoff in `_run_watch`, and the additive payload gate tail after `tree`/`stale`.
- `plugin/tools.py` — `_validate_request_id` (`^per[A-Za-z0-9_-]*$` path-safe), `_answer_permission_main` (argparse, check-before-answer, once/always/reject, PO-only notes, exit 0/2/3), `_list_permissions_main` (global/per-session list), and the widened `sys.argv[1]` dispatch (watch / answer-permission / list-permissions).
- `plugin/schemas.py` — `WATCH_SESSION_SCHEMA` description extended (no new property) to document the gate tail, PO-only `always`, and the CLI answer/list paths.
- `tests/test_watcher.py` — `test_permission_gate_payload_after_sortie_keys` (gate tail after the ten contractual keys / `tree` / `stale`); the pre-existing `_FakeWatcherClient`/`_mock_watcher` extended in Task 1.
- `tests/test_tree_watch.py` — `test_sweep_permission_on_descendant` updated to the GATE-01 escalation contract (the plan's `<behavior>` required it; the file was not in the plan's `files_modified` list — see Deviations).

## Decisions Made

- **A1 unobserved → fail-closed (outcome b).** The env-gated field-verification test ran with `HERMES_OPENCODE_LIVE=1` and found NO pending permission request to observe. `SAFE_ACTIONS` stays `{}` and `SAFE_CLASS_PINNED` stays `False`; the matcher denies everything and every permission escalates. Rationale: the acceptance is either (a) a pinned allowlist with transcribed literals or (b) an explicit "A1 unobserved — fail-closed" declaration; a fabricated allowlist is invalid. Shipping the mechanism commits nothing about breadth.
- **Check-before-answer at every POST site (E-21).** A GET on the request state precedes the reply POST; a 404 is resolved-elsewhere (skip, no wake), and a POST answering 404/409 is also resolved-elsewhere (no retry). Rationale: a gate another actor already resolved must never be re-answered or blind-posted.
- **The waiter's decision is the literal `once`.** `always` and `reject` are PO-only and reachable ONLY through the `answer-permission` CLI, which carries a plugin-authored note (`always` persists project allow rules; `reject` also rejects sibling requests). Rationale: the route's `always`/`reject` side effects must only be triggered by a human/PO, never by the waiter.
- **Per-arc cap + dedupe.** `_PERMISSION_MAX_AUTO_ANSWERS = 5`; past the cap the waiter escalates instead of answering; a duplicate request id in the same arc posts at most once (shared `answered` set). Rationale: an auto-answer storm cannot hot-loop, and the same snapshot always yields the same answer set.
- **Exact byte equality, path-safe ids.** Action comparison is case-sensitive with no normalization; the request id must fullmatch `^per[A-Za-z0-9_-]*$` before interpolation. Rationale: normalizing can never widen the allowlist, and a bad id can never steer a GET/POST to an unintended endpoint (T-10-29).
- **Arm-time handoff supersedes 10-04's read-only guidance for a permission hit only.** A safe descendant permission is now answered `once` and the sweep re-runs once; a destructive one escalates with zero POSTs; a FORM hit stays byte-for-byte read-only. Rationale: the plan's `<behavior>` required it; the `tree.sweep` key set is never mutated (a re-pass replaces the dict wholesale).
- **CLI subcommands, not a 13th tool.** `answer-permission`/`list-permissions` widen the dispatch beside `watch`; `plugin/__init__.py` is untouched. Rationale: the D-02 one-way 12-tool lock.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Plan named a `_finish(code, result)` closure and put the arm-time branch "in `_run_core`"; neither exists at the named site**
- **Found during:** Task 2 (arm-time handoff)
- **Issue:** The plan's `<action>` referenced a `_finish(code, result)` closure and located the arm-time permission branch "in `_run_core`". The shipped 10-03/10-04/10-05 code has no `_finish` — `_run_core` is a thin tree wrapper and the real arm/return sites live in `_run_watch` (the same correction 10-04 and 10-05 documented).
- **Fix:** Wired the wake/exit and the arm-time permission handoff at the real return sites in `_run_watch`, preserving the plan's intent.
- **Files modified:** `plugin/watcher.py`
- **Verification:** arm_time + empty_permission + matcher tests pass; full offline suite green.
- **Committed in:** `2c50570` (Task 2)

**2. [Rule 3 - Blocking] `tests/test_tree_watch.py` was touched although it is not in the plan's `files_modified` list**
- **Found during:** Task 2
- **Issue:** 10-04's `test_sweep_permission_on_descendant` asserted the OLD read-only sweep contract (a permission hit blocks with zero POSTs and no answer path). GATE-01 changes that contract for a permission hit, so the test had to be updated or it would fail.
- **Fix:** Updated `test_sweep_permission_on_descendant` to the GATE-01 escalation contract. The plan's own Task-2 `<behavior>` required this update, so the file list omission is a plan gap, not scope creep.
- **Files modified:** `tests/test_tree_watch.py`
- **Verification:** `tests/test_tree_watch.py` green; full offline suite green.
- **Committed in:** `2c50570` (Task 2)

---

**Total deviations:** 2 auto-fixed (1 Rule 1, 1 Rule 3)
**Impact on plan:** Neither changes behaviour beyond the plan's stated intent; both are necessary to place the feature at the real code site and keep the 10-04 sweep test consistent with the new contract.

## Issues Encountered

**A1 field verification observed nothing (outcome b).** `HERMES_OPENCODE_LIVE=1 pytest -k field_verify -rs` skipped cleanly with "no pending permission request to observe (A1 still unobserved)". This is the plan-accepted non-pass outcome: the pin stays off, `SAFE_ACTIONS` stays `{}`, and the matcher is fail-closed. No allowlist was fabricated. The pin/allowlist guard (Task-2 verify #4) exits 0 with `pinned: False allowlist size: 0 deny-all default: True`.

**Suite count moved 198 → 228.** Pre-10-06 baseline was 198 passed / 14 skipped. Task 1 added 5 tracer/check tests, Task 2 added 10 (5 matcher + 4 arm_time/empty + 1 ordering) plus 1 env-gated skip (field_verify), Task 3 added 15 (8 CLI + 5 edges + 2 keyword-targeted). Final offline: **228 passed / 15 skipped / 0 failed**. The 14→15 skip is the field_verify env-gate, exactly as predicted.

**Real watcher registry untouched.** All tests isolate state through the `watches_dir` fixture; the live registry was never read, written or deleted. No live gateway interaction was required beyond the single opt-in field-verify probe (which found no pending request).

**E-27 stays OPEN and owned by 10-07.** This plan's gate tail is additive and a resolved-elsewhere gate never advances the cursor or the SSE error budget, but the tree-watch replay false positive (a spurious wake from a replayed historical `permission.asked`) is a cursor/replay concern owned by 10-07. Do not read this plan's `complete` status as closing E-27.

## User Setup Required

None — no external service configuration required. No package installed, no new env var. `answer-permission`/`list-permissions` are CLI subcommands of the existing `plugin/tools.py` and need no setup. (Flipping `SAFE_CLASS_PINNED`/populating `SAFE_ACTIONS` is a future POLICY decision gated on a real A1 observation, not a setup step.)

## Next Phase Readiness

- GATE-01 / ROADMAP SC5 satisfied: every gate a wake reports is answerable — `gate: "form" | "permission"` on the wake payload, `next_action` naming the right surface, and the `answer-permission`/`list-permissions` CLI for permission gates.
- 10-07 (cursor/replay) still owns E-27; this plan's gate tail is additive and isolated from the cursor/error budget.
- 10-08 (docs contract) must document the `gate`/`auto_answered`/`permission_id` tail in `plugin/COVERAGE.md` and the `answer-permission`/`list-permissions` CLI subcommands in `plugin/README.md`.
- The safe-class allowlist remains UNPINNED (fail-closed). A future plan/PO decision may pin it once a real live permission observation is transcribed; until then every permission escalates to the PO.

---
*Phase: 10-watch-lifecycle-ops*
*Completed: 2026-12-09*