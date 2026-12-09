---
phase: 10-watch-lifecycle-ops
verified: 2026-12-09T16:02:21Z
status: gaps_found
score: 5/7 must-haves verified
covered_files:
  - ".planning/phases/10-watch-lifecycle-ops/10-01-PLAN.md"
  - ".planning/phases/10-watch-lifecycle-ops/10-01-SUMMARY.md"
  - ".planning/phases/10-watch-lifecycle-ops/10-02-PLAN.md"
  - ".planning/phases/10-watch-lifecycle-ops/10-02-SUMMARY.md"
  - ".planning/phases/10-watch-lifecycle-ops/10-03-PLAN.md"
  - ".planning/phases/10-watch-lifecycle-ops/10-03-SUMMARY.md"
  - ".planning/phases/10-watch-lifecycle-ops/10-04-PLAN.md"
  - ".planning/phases/10-watch-lifecycle-ops/10-04-SUMMARY.md"
  - ".planning/phases/10-watch-lifecycle-ops/10-05-PLAN.md"
  - ".planning/phases/10-watch-lifecycle-ops/10-05-SUMMARY.md"
  - ".planning/phases/10-watch-lifecycle-ops/10-06-PLAN.md"
  - ".planning/phases/10-watch-lifecycle-ops/10-06-SUMMARY.md"
  - ".planning/phases/10-watch-lifecycle-ops/10-07-PLAN.md"
  - ".planning/phases/10-watch-lifecycle-ops/10-07-SUMMARY.md"
  - ".planning/phases/10-watch-lifecycle-ops/10-08-PLAN.md"
  - ".planning/phases/10-watch-lifecycle-ops/10-08-SUMMARY.md"
  - "README.md"
  - "plugin/COVERAGE.md"
  - "plugin/README.md"
  - "plugin/__init__.py"
  - "plugin/schemas.py"
  - "plugin/tools.py"
  - "plugin/watcher.py"
  - "tests/test_permission_gate.py"
  - "tests/test_registry.py"
  - "tests/test_tree_watch.py"
  - "tests/test_watcher.py"
covered_digest: "v4:sha256:bc39be725da5f4b6eda40261f832ad05a25fe66da386e4f86d1544fec58af0e7"
behavior_unverified: 0
overrides_applied: 0
gaps:
  - truth: "Cursor-safe watches: a re-arm resumes after the persisted cursor and a delivered/stale event never re-fires (SC1 / WAKE-07; 10-01 prohibition: 'Never re-fire an event already covered by the persisted cursor')"
    status: failed
    reason: "Live field evidence contradicts the clause. E-27 (STATE.md Blockers, OPEN): a --tree watch woke immediately on a replayed permission.asked from an already-terminal child while the arm-time sweep reported permissions: 0 — the WAKE-07 cursor did not suppress server-re-delivered events in tree mode (cold cursor = no dedup authority on stream connect). E-29 (MAIN-COURANTE): three consecutive escalation wakes on already-resolved transient permissions; the pilot disabled the SSE watch until E-29 is fixed. The pilot's phase-gate criterion (b4e0dc3): arming a tree watch on a root whose child has a recent permission must produce NO wake — NOT satisfied at HEAD cc53a69. Offline suite is green, but no test exercises the live tree-mode re-delivery path."
    artifacts:
      - path: "plugin/watcher.py"
        issue: "_permission_request_state (L950-979) treats any 2xx dict body as 'pending' with no pending-list corroboration (CR-02); escalation wake (L1739-1771) emits from that single read with no wake-time sweep; replay/cursor path re-dispatches server-re-delivered events on a cold cursor (E-27 contributor per 10-REVIEW CR-02)"
    missing:
      - "Wake-time corroboration (E-29 fix): re-read the pending list route(s) (GET /session/<sid>/permission and/or GET /permission/request) before emitting an escalation wake; a permission.asked already resolved at wake time must produce no wake — acceptance test required"
      - "E-27 closure: tree-mode suppression of server-re-delivered child events at the cursor/replay path; acceptance test 'arming a tree watch whose child has a recent permission produces no wake'"
  - truth: "Every gate a wake reports (form or permission) is answerable (SC5 / GATE-01)"
    status: failed
    reason: "CR-01 independently reproduced at HEAD: both GATE-01 CLI subcommands exit 2 with argparse 'unrecognized arguments' (empty stdout) before any HTTP — the __main__ dispatch (tools.py L1950-1956) calls _answer_permission_main()/_list_permissions_main() with no argv, so parse_args reads sys.argv[1:] which still contains the subcommand token (the watch path is correct: _watch_main passes sys.argv[2:]). Every escalation wake steers the pilot to exactly these dead commands (_NEXT_ACTION_PERMISSION_ESCALATION, watcher.py L256+; plugin/README.md; COVERAGE.md). CR-02: the gate escalates on already-resolved/transient permissions (E-27/E-29 field-proven). WR-05: the only dispatch test (test_permission_gate.py L689-696) asserts source text containing the broken no-argv call shape, so the green 242-test suite cannot detect the defect — no subprocess-level CLI test exists."
    artifacts:
      - path: "plugin/tools.py"
        issue: "L1829/L1911 parse_args(argv) with argv=None reads sys.argv[1:] incl. the subcommand token; L1950-1956 dispatch passes no argv to either main"
      - path: "tests/test_permission_gate.py"
        issue: "test_cli_dispatch_includes_permission_subcommands enshrines the broken call shape (asserts '_answer_permission_main()' substring); never exercises the real entry"
    missing:
      - "Fix the dispatch to pass sys.argv[2:] (or parse_args(sys.argv[2:]) inside both mains); add subprocess-level CLI tests for both subcommands (exit 0 + one parseable JSON line against a pending-free service); replace the WR-05 source-text assertions"
human_verification:
  - test: "Gateway reload: run `hermes gateway restart` on the host running the Hermes gateway, then confirm with `hermes gateway status`"
    expected: "The 12-tool registry (incl. cancel_watch + list_watches) becomes live in the agent's tool list; only after this reload may any live result be trusted"
    why_human: "Manual deploy step by design (10-08 user_setup; D5 manual_procedural, status unknown, human_judgment true); automating it is forbidden and the executor never ran it"
  - test: "A1 safe-class field observation: observe a live permission.asked event's real action/resources values, then pin SAFE_CLASS_PINNED=True with the observed SAFE_ACTIONS allowlist"
    expected: "The safe-class auto-answer path (decision 'once' only) becomes active; until pinned, every permission escalates (shipped deny-all default is legitimate per 10-06 Task 2, but leaves GATE-01 auto-answer inert in production)"
    why_human: "The real safe-class values were never observed on a live service (assumption A1); a fabricated allowlist is invalid — pinning requires field observation no offline test can supply"
  - test: "WAKE-09 live recovery: after the gateway reload and real session activity, re-probe the durable log route (HERMES_OPENCODE_LIVE=1, pytest tests/test_watcher.py -k live_log_route_probe) on a session with stored log entries"
    expected: "catchup log-replay/recovered observed end-to-end; the execution-time re-probe found the route live+SSE but the store carried 0 replayable entries (A2 unobserved: entries 0, head_seq 1196), so replay recovery is proven offline only"
    why_human: "Requires a live service with durable log entries; the offline fake-log tests exercise the mechanism, but no production store has ever carried a replayable entry"
  - test: "Live opt-in suites (HERMES_OPENCODE_LIVE / HERMES_REAL_SMOKE / HERMES_PILOT_SMOKE / HERMES_WATCH_OPENCODE_SMOKE / HERMES_API_SMOKE / HERMES_ONESHOT_SMOKE + legacy HERMES_HERDR_SMOKE / HERMES_WATCH_SMOKE): run after the gateway reload"
    expected: "All 16 skips resolve to passes against the real installation (TEST-03 is Phase-12 scope; recorded here as a deployment-gate dependency)"
    why_human: "Deliberately NOT run at phase end — live results are untrustworthy before the human reload; all 16 skip reasons were verified as env-gated opt-in guards"
---

# Phase 10: Watch Lifecycle Ops Verification Report

**Phase Goal:** Watches are cursor-safe, deduped, cancellable, and catch-up capable — a re-arm never re-fires a stale event, orphan watchers and re-arm storms are structurally prevented, missed events are recovered, every gate a wake reports (form **or** permission) is answerable, watches cover the full session **tree** (forms live on sub-agent sessions), and **liveness** (staleness via `time.updated` age) is a first-class wake signal.
**Verified:** 2026-12-09T16:02:21Z
**Status:** gaps_found
**Re-verification:** No — initial verification (no prior 10-VERIFICATION.md)

## Goal Achievement

### Observable Truths

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | Cursor-safe: each watch persists a cursor under the watches dir; re-arming resumes after it — a delivered/stale event never re-fires (SC1 / WAKE-07) | ✗ FAILED | Offline: cursor tests green in the 242/16 suite (`test_tracer_cursor_one_event_two_arms`, `test_cursor_equal_seq_skipped_in_arrival_order`, `test_cursor_roundtrip_persists_seq`, `test_cursor_corrupt_file_starts_cold`). **Live contradiction:** E-27 (tree watch woke on a replayed `permission.asked` from an already-terminal child; arm-time sweep reported `permissions: 0`; STATE.md Blockers, OPEN) and E-29 (three consecutive spurious escalation wakes on resolved transients; pilot disabled the SSE watch). The pilot gate criterion (no wake when a tree child has a recent permission) is NOT satisfied. Mechanism confirmed in source: any-2xx-dict → pending (watcher.py L967-969), no wake-time sweep, cold-cursor re-delivery undispatched-guarded. Violates 10-01's own prohibition "Never re-fire an event already covered by the persisted cursor" on the live tree path. |
| 2 | Registry replaces, never adds: re-arming takes over the existing watch; two arms leave exactly one live waiter (SC2 / WAKE-07) | ✓ VERIFIED | `test_takeover_second_arm_displaces_first` (test_registry.py L91), `test_tracer_takeover_displaced_exits_cancelled` (test_watcher.py L1394), `test_cancel_during_stream_exits_cancelled_no_done` (L1438) — all green in the suite run; generation-guarded `_record_exit` + `_displaced` read in source. Robustness warnings WR-01 (no file lock on registry read-modify-write) and WR-02 (cancel TOCTOU) do not fail the criterion but are recorded under Anti-Patterns. |
| 3 | `cancel_watch` + `list_watches` ship (10 → 12 tools); a killed run produces no spurious wake (SC3 / WAKE-08) | ✓ VERIFIED | Independently re-measured: comment-filtered `ctx.register_tool(` count = **12** in BOTH repo and installed trees; `diff -rq plugin/ <install> -x __pycache__` **empty**; installed-tree load probe **OK** (cancel_watch/list_watches/_answer_permission_main/_list_permissions_main + CANCEL_WATCH_SCHEMA/LIST_WATCHES_SCHEMA import; `_REARM_BY_STATUS` contains `stale`+`cancelled`). Tests green: `test_cancel_watch_marks_and_signals`, `test_cancel_watch_dead_pid_no_signal`, `test_cancel_watch_unknown_id_not_found`, `test_cancel_watch_rejects_path_steering`, `test_list_watches_reports_alive`, `test_concurrent_cancel_idempotent`. Live activation awaits the human gateway reload (human item 1). |
| 4 | Missed events recoverable: durable-log replay from the persisted cursor with live-verified route shape; degradation stated in the payload (SC4 / WAKE-09) | ✓ VERIFIED | 14 replay tests green (tracer recovery-once `test_tracer_replay_recovers_missed_done_once`, SPA trap → state-check/non-sse, cold start zero log-route requests, malformed/foreign/covered drops, mid-stream degradation + cap, GET-only `after`/`follow=false`, enum-clamped tail, payload ordering after the ten contractual keys). Constants confirmed: `REPLAY_READ_TIMEOUT_S=8.0`, `REPLAY_DEADLINE_S=5.0`, `REPLAY_MAX_EVENTS=200`. Route live-verified before planning (D-12) + execution-time A2 re-probe (live+SSE, entries 0, head_seq 1196). Root-only replay is documented by design (`_validate_replayed_event` requires `sid == session_id`). Live end-to-end recovery unobserved → human item 3. |
| 5 | Every gate a wake reports (form or permission) is answerable (SC5 / GATE-01) | ✗ FAILED | **CR-01 reproduced at HEAD** (verifier-run, pinned interpreter): `python3 plugin/tools.py answer-permission …` → exit **2**, empty stdout, `error: unrecognized arguments: answer-permission`; same for `list-permissions`. Failure precedes id validation, the check-before-answer GET and all HTTP. The escalation `next_action` names exactly these commands. **CR-02:** `_permission_request_state` maps any 2xx dict → pending with no list-route corroboration → resolved/transient permissions escalate (E-27/E-29). The engine core is sound and well-tested (30 permission-gate tests green: 404-skip, unknown-never-blind-post, fail-closed matcher, cap, AF-7 no-form-auto-answer), and `SAFE_CLASS_PINNED=False` deny-all is a legitimate documented A1 outcome — but the documented answer path is dead on arrival, so "answerable" fails. WR-05: the dispatch test enshrines the broken shape; the suite cannot catch it. |
| 6 | Tree coverage: full parentID descendant closure resolved at arm time; tree events listened; members' forms+permissions swept (SC6 / WAKE-10) | ✓ VERIFIED | `resolve_tree` + `watched` membership + `_sweep_tree_gates` + tree event filter in source; 26 tree tests green (test_tree_watch.py); constants confirmed (`TREE_MAX_LEVELS=12`, `TREE_MAX_AGE_MS=24h`); children-resolution route live-verified before planning; field evidence 2026-12-08 (form on child session). The E-27 observation itself confirms the coverage mechanism works (`resolved: 8`, `coverage: "full"`) — its spurious-wake defect is the cursor/replay path, attributed under Truth 1. |
| 7 | Liveness: `--until stale --stale-after-ms` wakes on a frozen run with additive status `stale` + exit 2 (SC7 / WAKE-11) | ✓ VERIFIED | Stale tests green (`test_tracer_stale_frozen_session_wakes_once`, boundary exact/one-under/one-over, `test_stale_cancelled_watch_never_stale_wakes`, until-vocabulary tests); defaults confirmed in source (1800000 = 30 min, range 1000..86400000, `STALE_POLL_INTERVAL_S=60.0`, strictly-greater comparison); `_REARM_BY_STATUS` contains `stale` (installed-tree load probe); exit codes remain 0/2/3 with `stale`/`cancelled` additive on 2. |

**Score:** 5/7 truths verified (0 present-behavior-unverified; 2 failed on reproduced defects + live field evidence)

### Required Artifacts

`gsd_run query verify.artifacts` returned `total=0` for all eight plans (verb non-conclusive against these plans' frontmatter — exit 1 with empty artifacts despite `must_haves.artifacts` being declared at e.g. 10-01-PLAN.md L38), so Levels 1–3 were evaluated manually:

| Artifact | Expected | Status | Details |
|----------|----------|--------|---------|
| `plugin/watcher.py` | registry+cursor, takeover, tree, sweep, stale, permission engine, replay | ✓ VERIFIED | Substantive (all constants/symbols confirmed at source lines above); WIRED (registered via tools `_watch_main`; 137 tests across 4 files exercise it) |
| `plugin/tools.py` | cancel_watch/list_watches handlers + 3 CLI subcommands | ✓ VERIFIED (partial runtime defect) | WIRED for watch + handlers; **CR-01**: the two permission CLI entry points are broken at `__main__` (exit 2 reproduced) |
| `plugin/schemas.py` | CANCEL_WATCH_SCHEMA, LIST_WATCHES_SCHEMA, watch_id/tree/stale_after_ms params | ✓ VERIFIED | Load probe OK; watch_id wiring manual-confirmed (tools.py L605/L681 `params.get("watch_id", …)`) |
| `plugin/__init__.py` | 12 registrations, no permission-named tool | ✓ VERIFIED | Count 12 both trees; no permission-named registration |
| `plugin/COVERAGE.md` | route ledger moved (git mv), D-12 rows, 23 data rows | ✓ VERIFIED | Exists; 25 pipe lines = 23 data rows + header/separator; phase-09 copy deleted by the move |
| `plugin/README.md` | 12-tool contract, lifecycle subsections, manual reload | ✓ VERIFIED | cancel_watch/list_watches + baseline **12** + CLI-subcommand-not-registered statements confirmed |
| `README.md` | twelve tools, refreshed counts, no stopgap reference | ✓ VERIFIED | "Tools (12)" heading, overview count, registration annotation confirmed; stopgap-name scan clean |
| `tests/test_registry.py` (13), `tests/test_tree_watch.py` (26), `tests/test_permission_gate.py` (30), `tests/test_watcher.py` (68) | behavioral suites for the phase surface | ✓ VERIFIED | All green in the pinned suite run; WR-05 caveat on the dispatch test noted |

### Key Link Verification

`gsd_run query verify.key-links` ran per plan (10-01 sample: 1/3 verified, 2 heuristic false negatives — "Target not referenced in source"). Both false negatives were manually refuted; the verb's direction-literal matching is not authoritative here:

| From | To | Via | Status | Details |
|------|----|-----|--------|---------|
| `plugin/tools.py` watch_session | `plugin/watcher.py` main/run | argv `--watch-id` → `_watch_main` passes `sys.argv[2:]` | ✓ WIRED | verb-verified; the watch path slices argv correctly |
| `plugin/schemas.py` watch_id | `plugin/tools.py` params.get | WATCH_SESSION_SCHEMA.properties.watch_id → L605/L681 | ✓ WIRED (manual) | verb false negative refuted by source |
| `plugin/watcher.py` WATCHES_DIR | `tests/` watches_dir fixture | conftest.py L37 `monkeypatch.setattr(watcher, "WATCHES_DIR", p)` | ✓ WIRED (manual) | verb false negative (direction inverted for a test link); fixture used 21+80+17 times |
| escalation `next_action` | `tools.py` CLI answer commands | `_NEXT_ACTION_PERMISSION_ESCALATION` names list-permissions/answer-permission | ✗ NOT_WIRED at runtime | source-wired, but both named commands exit 2 (CR-01) — the remediation path is dead on arrival |
| `tools.cancel_watch` | registry write | read → cancelled merge → probe-gated SIGTERM | ✓ WIRED | tests green (WR-02/WR-03 TOCTOU warnings recorded) |
| `replay_catchup` | persisted cursor | read_cursor → `_cursor_covers` dedup | ✓ WIRED | tests green; root-only by design |
| `_handle_permission_gate` | `_permission_request_state` | check-before-answer (E-21) | ✓ WIRED (weak) | wired but any-2xx-dict → pending (CR-02) |
| `_sweep_tree_gates` | `resolve_tree` members | root-first-then-sorted member sweep | ✓ WIRED | 10-04 tests green |

### Data-Flow Trace (Level 4)

| Artifact | Data Variable | Source | Produces Real Data | Status |
|----------|---------------|--------|--------------------|--------|
| watcher state/exit payloads | session events, time.updated, permission state | live OpenCode HTTP (`GET /event`, `/session`, `/permission*`, experimental `/log`) | Yes — A2 execution-time probe observed real server data (head_seq 1196); E-27/E-28/E-29 field observations are live-service behavior | ✓ FLOWING |
| registry/cursor files | watch entries, last_seq | real state-dir files under `~/.local/state/hermes-opencode-bridge/watches/` | Yes — disk state, atomic writes | ✓ FLOWING |
| escalation `next_action` | `_NEXT_ACTION_PERMISSION_ESCALATION` | plugin-authored constant (T-9-02: never server text) | By design static — intentional, not a stub | ✓ FLOWING (by contract) |
| catchup tail | `catchup`/`catchup_reason` | enum-clamped plugin vocabulary over observed replay outcomes | Yes — clamped to `_CATCHUP_MODES`/`_CATCHUP_REASONS` | ✓ FLOWING |

No value chains end in a mock in production paths; test fakes are confined to `tests/`.

### Behavioral Spot-Checks

Full workspace suite run **once** (per constraint); named tests proven by enumeration + the green run; the phase-end regression gate sources prior-phase test files from `09-VERIFICATION.md` (`tests/test_launch_session.py`, `tests/test_subscribe_events.py`, `tests/test_watcher.py`) — all subsumed by the `tests/` run.

| Behavior | Command | Result | Status |
|----------|---------|--------|--------|
| Offline suite (pinned interpreter, clean env) | `env -u PYTHONPATH -u PYTHONHOME /usr/bin/python3 -m pytest tests/ -q` | **242 passed, 16 skipped** in 13.89s, exit 0 — matches every SUMMARY/review claim | ✓ PASS |
| CR-01 repro: answer-permission | `env -u … /usr/bin/python3 plugin/tools.py answer-permission --session-id ses_FAKE… --request-id per_FAKE… --decision once` | exit **2**, stdout empty, `error: unrecognized arguments` | ✗ FAIL (reproduces CR-01; fails before any HTTP — no mutation risk) |
| CR-01 repro: list-permissions | same, `list-permissions --session-id ses_FAKE…` | exit **2**, stdout empty, `error: unrecognized arguments` | ✗ FAIL (reproduces CR-01) |
| Tool count both trees | comment-filtered `grep -c 'ctx.register_tool('` | 12 / 12 | ✓ PASS |
| Repo ≡ install | `diff -rq plugin/ <install> -x __pycache__` | empty | ✓ PASS |
| Installed-tree load probe | import watcher/tools/schemas from install path; 12 phase-10 symbols + `_REARM_BY_STATUS[stale,cancelled]` | **OK** | ✓ PASS |
| Stopgap deletion | `git ls-files -- scripts/session_tree.jq scripts/form_sweep.sh tests/test_session_tree_jq.py` | empty; no references in README/plugin | ✓ PASS |
| Debt-marker scan | grep TBD/FIXME/XXX/TODO/HACK/placeholder over changed sources | clean | ✓ PASS |

### Probe Execution

No probes declared or conventional: `find scripts -path '*/tests/probe-*.sh'` → none (the stopgap scripts were deleted by 10-04). Step not applicable.

### Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
|-------------|------------|-------------|--------|----------|
| WAKE-07 | 10-01, 10-02 | cursor + registry dedup/takeover; stale-event re-fires structurally prevented | ✗ BLOCKED | Takeover/cursor half ✓ (tests green, Truth 2); re-fire prevention ✗ — E-27/E-29 live contradiction + reproduced mechanism (Truth 1, Gap 1). REQUIREMENTS.md marks it [x]/Complete — **the traceability row overstates reality**. |
| WAKE-08 | 10-02, 10-08 | cancel_watch tool, 10 → 12 tools, no spurious wake on kill | ✓ SATISFIED | Count 12 both trees (independent), diff empty, load probe OK, cancel tests green. |
| WAKE-09 | 10-07 | replay from persisted cursor; route shape live-verified pre-planning; graceful degradation stated | ✓ SATISFIED | 14 tests green; degradation vocabulary closed+clamped; A2 re-probe recorded; live recovery pending (human item 3). |
| WAKE-10 | 10-03, 10-04 | tree coverage: descendants resolved at arm, events listened, forms+permissions swept | ✓ SATISFIED | 26 tree tests green; constants confirmed; route live-verified pre-planning; E-27 caveat tracked under WAKE-07. |
| WAKE-11 | 10-05 | `--until stale` liveness wake, additive status, exit 2 | ✓ SATISFIED | Stale tests green; defaults/bounds confirmed; `_REARM_BY_STATUS` probed. |
| GATE-01 | 10-06 | every reported gate answerable; list/answer routes; gate field; safe-class once auto-answer | ✗ BLOCKED | CR-01 reproduced (answer path dead at the documented entry); CR-02 (spurious escalation on resolved transients); engine core tested but inert until A1 pinning (human item 2). REQUIREMENTS.md [x] overstates reality. |
| Orphaned requirements | — | REQUIREMENTS.md maps exactly WAKE-07..11 + GATE-01 to Phase 10 | none | All six claimed by plans 10-01..10-08 (mapping: 10-01/02→WAKE-07/08, 10-03/04→WAKE-10, 10-05→WAKE-11, 10-06→GATE-01, 10-07→WAKE-09, 10-08→docs/WAKE-08). TEST-03 belongs to Phase 12 (Pending) — out of scope. |

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
|------|------|---------|----------|--------|
| `plugin/tools.py` | 1829, 1911, 1950-1956 | `parse_args(argv=None)` reads sys.argv[1:] incl. subcommand token; dispatch passes no argv (CR-01) | 🛑 Blocker | Both GATE-01 CLI commands exit 2 before HTTP — escalation remediation dead on arrival (Gap 2) |
| `plugin/watcher.py` | 967-969, 1739-1771 | any-2xx-dict → pending, no list-route corroboration, no wake-time sweep (CR-02) | 🛑 Blocker | Spurious escalation wakes on resolved/transient permissions — E-27/E-29, pilot disabled the watch (Gap 1) |
| `tests/test_permission_gate.py` | 689-696 | Source-text assertion enshrines the broken no-argv call shape (WR-05) | ⚠️ Warning | Green suite structurally cannot detect CR-01; no subprocess CLI test exists |
| `plugin/watcher.py` | 367-400, 332-349 | Registry/cursor read-modify-write without file lock (WR-01) | ⚠️ Warning | Concurrent writers can lose entries; absent entry → spurious displaced exit |
| `plugin/tools.py` | 770-784 | cancel_watch merges cancelled without generation check (WR-02) | ⚠️ Warning | Can mark a newer arm's entry cancelled |
| `plugin/tools.py` | 785-794 | probe-then-SIGTERM TOCTOU; recycled pid can be signalled (WR-03) | ⚠️ Warning | "recycled pid never signalled" only probabilistically met |
| `plugin/watcher.py` | 1041-1049 | Auto-answer cap counts resolved/skipped gates (WR-04) | ⚠️ Warning | Five transients permanently disable auto-answer for the arc |
| `plugin/watcher.py` | 1766-1770 | Escalation wake hardcodes `auto_answered: False` (IN-01) | ℹ️ Info | Loses same-arc auto-answer audit trail |
| `plugin/tools.py` | 62-68 | `_validate_request_id` error text overstates format (IN-02) | ℹ️ Info | Cosmetic |
| `plugin/watcher.py` | 1668, 501 | Phantom persisted field `cursor["types"]` — written, never read (IN-03, necessity) | ℹ️ Info | State persisted for a nonexistent consumer; semantically misleading |
| `plugin/watcher.py` | 2246-2267 | CLI entry never validates `--until` values (IN-04) | ℹ️ Info | Typo burns full timeout indistinguishably |
| `tests/test_install.py` | 20-72 | Registration asserted by fragile indices; `pilot_workflow` never asserted (IN-05) | ℹ️ Info | 12-tool contract held only by `len(calls) == 12` |

Debt-marker gate: clean — no unreferenced TBD/FIXME/XXX in any phase-modified file.

### Review Disposition Cross-Check

`10-REVIEW-DISPOSITION.md` records all 12 findings (CR-01/02, WR-01..05, IN-01..05) as **open** at phase end (2026-12-09T15:39:45Z). Independent confirmation by this verifier: **CR-01 reproduced by execution** (exit 2, both subcommands, pinned interpreter); **CR-02 mechanism confirmed in source** (watcher.py L967-969) with field evidence E-27/E-29; **WR-05 confirmed** (test asserts the `"_answer_permission_main()"` substring — the broken shape). No code changes post-date the review (HEAD `cc53a69` and ancestors since `bd67d89` are docs-only). The two critical findings are therefore live at the verified commit.

### MVP Mode Note

ROADMAP Phase 10 carries `Mode: mvp`, but `gsd_run query user-story.validate --story "<phase goal>" --pick valid` → **false** (the goal is prose, not `As a … I want … so that …`). This discrepancy was known at plan time (10-REWRITE-NOTES outline flag #1; each PLAN derives a per-plan `<user_story>` from the goal). Per the orchestrator's explicit task (verify must_haves against the ROADMAP SCs and produce a verdict), standard goal-backward verification was executed; no User Flow Coverage section is produced. If strict MVP UAT framing is desired, reformat the phase goal via `/gsd-mvp-phase 10`.

### Human Verification Required

### 1. Gateway reload (manual deploy step)

**Test:** Run `hermes gateway restart` on the Hermes gateway host, then `hermes gateway status`.
**Expected:** The 12-tool registry (incl. `cancel_watch` + `list_watches`) becomes live in the agent's tool list.
**Why human:** Forbidden to automate; the executor never ran it (10-08 D5 `manual_procedural`, status unknown). Required before any live result is trusted.

### 2. A1 safe-class field observation → pin SAFE_CLASS

**Test:** Observe a live `permission.asked` event's real `action`/`resources` values; pin `SAFE_CLASS_PINNED=True` with the observed `SAFE_ACTIONS` allowlist.
**Expected:** Safe-class `once` auto-answer becomes active; today every permission escalates (legitimate deny-all default per 10-06 Task 2, but GATE-01 auto-answer is inert in production).
**Why human:** A fabricated allowlist is invalid (T-10-28 fail-closed); only field observation can pin the class.

### 3. WAKE-09 live recovery observation

**Test:** After reload + real session activity, re-probe the durable log route (`HERMES_OPENCODE_LIVE=1`, `-k live_log_route_probe`) on a session with stored entries.
**Expected:** `catchup: log-replay` / `recovered` end-to-end. Execution-time probe: route live+SSE but 0 replayable entries (A2 unobserved).
**Why human:** Needs a live service with durable log entries; offline proves the mechanism only.

### 4. Live opt-in suites after reload

**Test:** Run the eight env-gated smoke guards (six named in 10-08 + two legacy).
**Expected:** All 16 skips resolve to passes against the real installation (TEST-03 / Phase-12 scope).
**Why human:** Live results are untrustworthy before the human reload; suites were deliberately not run.

### Gaps Summary

Two gaps block goal achievement, and they share one root cause: **event ≠ state** in the permission-gate/cursor path.

1. **Stale-event re-fire is not structurally prevented (SC1 / WAKE-07).** The cursor defends a *re-arm*, but server-re-delivered events on a cold cursor dispatch undeduped, and the escalation wake fires from a single uncorroborated state read. Field-proven three times (E-29) plus the tree-mode case (E-27); the pilot's phase-gate criterion is unsatisfied and the pilot has disabled the SSE watch in the field. Fix: wake-time list-route corroboration + tree-mode re-delivery suppression, each with the acceptance tests named in Gap 1.
2. **The permission answer path is dead on arrival (SC5 / GATE-01).** The documented `list-permissions`/`answer-permission` commands exit 2 at the real `__main__` entry (reproduced), while every escalation wake steers the pilot to them; the only test covering the dispatch enshrines the broken shape (WR-05). Fix: slice `sys.argv[2:]` at the dispatch, add subprocess-level CLI tests, replace WR-05's source-text assertions.

Neither gap is deferred to a later phase (Phases 11–12 are Resume and live-smoke scope; E-27/E-28/E-29 are tracked as Phase-10 gate items in STATE.md). WAKE-07 and GATE-01 rows in REQUIREMENTS.md ([x]/Complete) overstate reality until these close. Five of seven success criteria are verified; the phase is **not** gate-ready.

---

_Verified: 2026-12-09T16:02:21Z
_Verifier: the agent (gsd-verifier)_
