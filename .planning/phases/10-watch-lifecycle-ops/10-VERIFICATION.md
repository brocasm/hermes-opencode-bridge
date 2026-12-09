---
phase: 10-watch-lifecycle-ops
verified: 2026-12-09T21:52:53Z
status: human_needed
score: 7/7 must-haves verified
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
  - ".planning/phases/10-watch-lifecycle-ops/10-09-PLAN.md"
  - ".planning/phases/10-watch-lifecycle-ops/10-09-SUMMARY.md"
  - ".planning/phases/10-watch-lifecycle-ops/10-10-PLAN.md"
  - ".planning/phases/10-watch-lifecycle-ops/10-10-SUMMARY.md"
  - ".planning/phases/10-watch-lifecycle-ops/10-11-PLAN.md"
  - ".planning/phases/10-watch-lifecycle-ops/10-11-SUMMARY.md"
  - "README.md"
  - "plugin/COVERAGE.md"
  - "plugin/README.md"
  - "plugin/__init__.py"
  - "plugin/schemas.py"
  - "plugin/tools.py"
  - "plugin/watcher.py"
  - "tests/test_permission_cli.py"
  - "tests/test_permission_gate.py"
  - "tests/test_registry.py"
  - "tests/test_tree_watch.py"
  - "tests/test_watcher.py"
covered_digest: "v4:sha256:80f0cd46a189d9a4a802f3ba2f177e7e756808baa47e5c499266436e3e4f13ad"
behavior_unverified: 0
overrides_applied: 0
re_verification:
  previous_status: gaps_found
  previous_score: 5/7
  gaps_closed:
    - "Cursor-safe watches: a re-arm resumes after the persisted cursor and a delivered/stale event never re-fires (SC1 / WAKE-07) — closed by 10-09 wake-time pending-list corroboration + 10-10 tree-mode arm-boundary suppression, each with the named acceptance tests; review regressions CR-01/WR-01..04 fixed at dd71f68 with RED→GREEN pairs"
    - "Every gate a wake reports (form or permission) is answerable (SC5 / GATE-01) — closed by 10-11: __main__ dispatch passes sys.argv[2:] to both permission mains, total 0/3 exit contract, 12 subprocess CLI tests, WR-05 source-scan replaced by behavioural dispatch proof; verifier re-reproduction at the real entry now exits 3 + one parseable JSON line instead of exit 2 'unrecognized arguments'"
  gaps_remaining: []
  regressions: []
advisory:
  - finding: "Carried-over review findings remain open (registry/cursor read-modify-write without file lock; cancel_watch TOCTOU; in-stream escalation hardcodes auto_answered False; _validate_request_id message; phantom cursor['types']; CLI --until validation; test_install.py fragile indices; new-round IN-01 tree_arm_high_water persisted-but-unread cursor key deferred, IN-02 README --help carve-out, IN-03 deliberate pre-arm corroboration re-reads, IN-04 verbatim runner --message pairing)"
    category: other
    reason: "Dispositioned by 10-REVIEW-DISPOSITION.md (DEFERRED/ACCEPTED/STILL PRESENT), outside the gap-closure scope; none blocks a phase-10 success criterion; to be dispositioned by a follow-up review/fix lane before phase close"
    evidence_status: "none provided (warnings/info tier, no gate impact)"
human_verification:
  - test: "Gateway reload: sync the installed plugin tree from dev HEAD (the install tree currently DIFFERS from the repo in plugin/watcher.py, plugin/tools.py, plugin/README.md, plugin/COVERAGE.md — the gap-closure fixes are not installed), then run `hermes gateway restart` on the Hermes gateway host from a shell OUTSIDE the gateway process (E-30: in-gateway attempts are blocked by the Hermes guard), then confirm with `hermes gateway status`"
    expected: "The 12-tool registry (incl. cancel_watch + list_watches) and the gap-closure fixes become live; only after this reload may any live result be trusted"
    why_human: "Manual deploy step by design (10-08 D5 manual_procedural); automating/attempting it from inside the gateway is forbidden and was proven blocked (E-30)"
  - test: "A1 safe-class field observation: observe a live permission.asked event's real action/resources values, then pin SAFE_CLASS_PINNED=True with the observed SAFE_ACTIONS allowlist (currently False at watcher.py L1006 — every permission escalates)"
    expected: "The safe-class auto-answer path (decision 'once' only) becomes active; until pinned, the deny-all default is legitimate but GATE-01 auto-answer is inert in production"
    why_human: "The real safe-class values were never observed on a live service (assumption A1); a fabricated allowlist is invalid — pinning requires field observation no offline test can supply"
  - test: "WAKE-09 live recovery: after the gateway reload and real session activity, re-probe the durable log route (HERMES_OPENCODE_LIVE=1, pytest tests/test_watcher.py -k live_log_route_probe) on a session with stored log entries"
    expected: "catchup log-replay/recovered observed end-to-end; the execution-time re-probe found the route live+SSE but the store carried 0 replayable entries (A2 unobserved), so replay recovery is proven offline only"
    why_human: "Requires a live service with durable log entries; the offline fake-log tests exercise the mechanism, but no production store has ever carried a replayable entry"
  - test: "E-27/E-29 live gate-criterion re-observation: after the reload, arm a tree watch on a root whose child has a recent permission and confirm NO wake; observe that a permission.asked already resolved at wake time produces no escalation wake"
    expected: "The pilot's phase-gate criterion (MAIN-COURANTE b4e0dc3) and the E-29 no-wake-on-resolved criterion hold on the live service; the mechanism is CLOSED offline (named acceptance tests green), live re-observation is the remaining evidence"
    why_human: "The prior live contradictions (E-27/E-29) were observed on pre-fix code; the fix is offline-proven but no live watch has run against it yet — and the gateway reload precedes it"
  - test: "Live opt-in suites (HERMES_OPENCODE_LIVE / HERMES_REAL_SMOKE / HERMES_PILOT_SMOKE / HERMES_WATCH_OPENCODE_SMOKE / HERMES_API_SMOKE / HERMES_ONESHOT_SMOKE + legacy HERMES_HERDR_SMOKE / HERMES_WATCH_SMOKE): run after the gateway reload"
    expected: "All 16 skips resolve to passes against the real installation (TEST-03 is Phase-12 scope; recorded here as a deployment-gate dependency)"
    why_human: "Deliberately NOT run at phase end — live results are untrustworthy before the human reload; all 16 skip reasons were verified as env-gated opt-in guards"
---

# Phase 10: Watch Lifecycle Ops Verification Report

**Phase Goal:** Watches are cursor-safe, deduped, cancellable, and catch-up capable — a re-arm never re-fires a stale event, orphan watchers and re-arm storms are structurally prevented, missed events are recovered, every gate a wake reports (form **or** permission) is answerable, watches cover the full session **tree** (forms live on sub-agent sessions), and **liveness** (staleness via `time.updated` age) is a first-class wake signal.
**Verified:** 2026-12-09T21:52:53Z
**Status:** human_needed
**Re-verification:** Yes — after gap closure (prior verdict gaps_found, 5/7; both gaps re-verified CLOSED below)

## Goal Achievement

### Observable Truths

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | Cursor-safe: each watch persists a cursor; re-arming resumes after it — a delivered/stale event never re-fires (SC1 / WAKE-07) | ✓ VERIFIED | **Gap 1 CLOSED.** Two structural mechanisms landed: (a) **wake-time corroboration** (10-09): `_corroborate_permission_pending` / `_pending_list_carries_request` (watcher.py L1077-1140) re-read BOTH pending-list routes (`GET /session/<sid>/permission` + `GET /permission/request`) before any escalation wake — `"empty"` only when both routes are confirmed-readable and lack the id (suppress wake, advance cursor, keep listening), `"unconfirmed"` on any unreadable route (fail CLOSED, escalate), GET-only, never POSTs; wired into the in-stream `_dispatch` (L1943-1995) and the arm-time tree sweep (L2110-2130). (b) **tree-mode arm-boundary suppression** (10-10): `_tree_member_pre_arm` (L705-745) drops member events created strictly before the arm boundary before the cursor guard/gate dispatch; boundary stamped once per arm clamped to the local clock (L821), persisted as cursor `tree_arm_high_water` (L2085), coverage-gated fail-open (degraded scan/sweep never suppress), root-only byte-identical. Named acceptance tests green (run by name + in the 286-suite): `test_tracer_tree_arm_with_pre_arm_child_permission_no_wake` (the pilot's E-27 gate criterion), `test_e29_three_pre_arm_child_permissions_zero_wakes`, `test_e29_root_only_transient_permissions_corroboration_zero_blocked_wakes`, `test_stale_child_done_frame_pre_arm_no_wake`, `test_corroboration_both_empty_suppresses`, `test_arm_time_corroboration_suppresses_resolved_between_sweep_and_wake`. Incremental-review regressions in this path (CR-01 sticky permission_id, WR-01..04) fixed at `dd71f68` with RED→GREEN pairs and dedicated regression tests (`test_cr01_sticky_permission_id_never_corroborates_later_malformed_frame`, `test_wr01..wr04_*`), all green. Live field re-observation of E-27/E-29 remains pending → human item 4. |
| 2 | Registry replaces, never adds: two arms leave exactly one live waiter (SC2 / WAKE-07) | ✓ VERIFIED | Quick regression: `test_takeover_second_arm_displaces_first`, `test_tracer_takeover_displaced_exits_cancelled`, `test_cancel_during_stream_exits_cancelled_no_done` green in the 286-suite; generation-guarded `_record_exit` unchanged. Carried warnings (no file lock on read-modify-write; cancel TOCTOU) do not fail the criterion — recorded under Anti-Patterns/Advisory. |
| 3 | `cancel_watch` + `list_watches` ship (10 → 12 tools); a killed run produces no spurious wake (SC3 / WAKE-08) | ✓ VERIFIED | Tool count re-measured at HEAD `5b94366`: comment-filtered `ctx.register_tool(` = **12**. Cancel/list tests green in the suite. **Note:** the installed tree now DIFFERS from the repo (watcher.py, tools.py, README.md, COVERAGE.md) because the gap-closure commits post-date the last sync — sync + reload is human item 1 (Phase-12/TEST-03 scope for the sync gate). |
| 4 | Missed events recoverable: durable-log replay from the persisted cursor with live-verified route shape; degradation stated in the payload (SC4 / WAKE-09) | ✓ VERIFIED | Quick regression: all 14 replay tests green in the 286-suite; constants (`REPLAY_READ_TIMEOUT_S=8.0`, `REPLAY_DEADLINE_S=5.0`, `REPLAY_MAX_EVENTS=200`) and root-only-by-design replay unchanged. Live end-to-end recovery still unobserved → human item 3. |
| 5 | Every gate a wake reports (form or permission) is answerable (SC5 / GATE-01) | ✓ VERIFIED | **Gap 2 CLOSED.** 10-11 fixed the real-entry dispatch: `__main__` passes `sys.argv[2:]` into both permission mains (tools.py L1976-1984) and each main defaults `argv` the same way (L1853, L1937), so argparse never sees the subcommand token; total exit contract 0/3 via a parser `error()` override (one JSON line + SystemExit 3; `--help` keeps 0). **Verifier re-reproduction at HEAD** (pinned interpreter, dead port 59999 via `HERMES_OPENCODE_PORT`): `answer-permission …` and `list-permissions …` now exit **3** with exactly one parseable JSON line (`status: error`, connection refused) — the pre-fix exit 2 `unrecognized arguments` + empty stdout is gone, proving flag parsing succeeds at the real entry. 12 subprocess tests in `tests/test_permission_cli.py` green (temp-HOME service.json + ephemeral-port `ThreadingHTTPServer` stub, Basic-auth recording, password-leak guard): exit 0 + one JSON line on success, E-21 404 → `resolved`/zero POSTs, usage errors and unreachable service → 3, invalid/path-steering ids → 3 before any HTTP, plus **verbatim execution** of every README CLI line and the `_NEXT_ACTION_PERMISSION_ESCALATION` flag sequence. WR-05 replaced: `test_cli_subcommands_dispatch_without_a_source_scan` (test_permission_gate.py L1155) proves callable behaviour, no source-text substring. Escalation `next_action` now names working commands. `SAFE_CLASS_PINNED=False` (L1006) remains a legitimate documented deny-all pending A1 → human item 2. |
| 6 | Tree coverage: full parentID descendant closure at arm time; tree events listened; members' forms+permissions swept (SC6 / WAKE-10) | ✓ VERIFIED | Quick regression: 26 tree tests green in the 286-suite; `resolve_tree`/`watched`/`_sweep_tree_gates`/tree event filter unchanged; the new arm-boundary stamping (10-10) is additive on the same membership set. Constants (`TREE_MAX_LEVELS=12`, `TREE_MAX_AGE_MS=24h`) confirmed. |
| 7 | Liveness: `--until stale --stale-after-ms` wakes on a frozen run with additive status `stale` + exit 2 (SC7 / WAKE-11) | ✓ VERIFIED | Quick regression: stale tests green in the 286-suite; defaults/bounds (`1800000`, range 1000..86400000, `STALE_POLL_INTERVAL_S=60.0`) and `_REARM_BY_STATUS[stale]` unchanged; exit codes stay {0,2,3}. |

**Score:** 7/7 truths verified (0 present-behavior-unverified; both prior gaps closed with named acceptance tests + reviewer regressions; live-service confirmation remains human-gated behind the gateway reload)

### Advisory (New Scope, Unevidenced)

| # | Finding | Category | Why Advisory |
|---|---------|----------|--------------|
| 1 | Carried-over review findings open: registry/cursor read-modify-write without file lock (old WR-01), cancel_watch mark-then-probe TOCTOU (old WR-02/03), in-stream escalation hardcodes `auto_answered: False` (old IN-01), `_validate_request_id` message overstates format (old IN-02), phantom persisted `cursor["types"]` (old IN-03), CLI never validates `--until` (old IN-04), `test_install.py` fragile registration indices (old IN-05); new-round IN-01 (`tree_arm_high_water` persisted but never read — DEFERRED), IN-02 (README `--help` carve-out — DEFERRED), IN-03 (pre-arm re-delivery re-pays corroboration GETs — ACCEPTED deliberate), IN-04 (verbatim runner `--message`+`--decision once` pairing — DEFERRED) | other | Dispositioned in `10-REVIEW-DISPOSITION.md` as DEFERRED/ACCEPTED/STILL-PRESENT outside the gap-closure scope; none maps to a phase-10 success criterion; follow-up review/fix lane to disposition before phase close |

### Required Artifacts

`gsd_run query verify.artifacts` is non-conclusive against these plans' frontmatter (as in the prior round), so Levels 1–4 were evaluated manually:

| Artifact | Expected | Status | Details |
|----------|----------|--------|---------|
| `plugin/watcher.py` | registry+cursor, takeover, tree, sweep, stale, permission engine, replay, corroboration, arm-boundary suppression | ✓ VERIFIED | All symbols/constants confirmed at source lines above; WIRED (registered via tools `_watch_main`; 150+ tests across 5 files exercise it); data FLOWING (live HTTP + state-dir files) |
| `plugin/tools.py` | cancel_watch/list_watches handlers + 3 working CLI subcommands | ✓ VERIFIED | Dispatch now passes `sys.argv[2:]` (L1976-1984); verifier reproduction exits 3+JSON (not 2); 12 subprocess tests green |
| `plugin/schemas.py` | CANCEL_WATCH_SCHEMA, LIST_WATCHES_SCHEMA, watch_id/tree/stale_after_ms params | ✓ VERIFIED | Unchanged since prior round; load probe OK previously; untouched by gap-closure plans |
| `plugin/__init__.py` | 12 registrations, no permission-named tool | ✓ VERIFIED | Count re-measured 12 at HEAD |
| `plugin/COVERAGE.md` | route ledger incl. both pending-list routes (rows 27/28 per 10-09) | ✓ VERIFIED | Exists; corroboration contract documented |
| `plugin/README.md` | 12-tool contract, corroboration + suppression + CLI docs | ✓ VERIFIED | Corroboration/suppression/CLI blocks documented; verbatim-execution tests pin docs↔CLI parity |
| `README.md` | twelve tools, refreshed counts | ✓ VERIFIED | Unchanged since prior round |
| `tests/test_registry.py`, `tests/test_tree_watch.py`, `tests/test_permission_gate.py`, `tests/test_permission_cli.py` (new), `tests/test_watcher.py` | behavioral suites for the phase surface | ✓ VERIFIED | All green in the pinned 286-suite; WR-05 source-scan test replaced by behavioural proof |

### Key Link Verification

| From | To | Via | Status | Details |
|------|----|-----|--------|---------|
| `_dispatch` permission.asked escalate branch | `_corroborate_permission_pending` | in-stream wake-time corroboration (10-09) | ✓ WIRED | watcher.py L1988-1995; CR-01 own-id discipline (`_cid` from the frame only); WR-04 skip when pre-arm already corroborated "present" |
| arm-time tree sweep escalate branch | `_corroborate_permission_pending` | sweep handoff corroboration (10-09) | ✓ WIRED | watcher.py L2110-2130; WR-01 publishes the member's own id; WR-03 re-sweep resolves rid from the re-sweep hit |
| `_dispatch` membership filter | `_tree_member_pre_arm` | pre-arm drop before cursor guard/gate engine (10-10) | ✓ WIRED | watcher.py L1906-1930; pre-arm permissions corroborated GET-only, never auto-answered |
| `_refresh_tree_members` / `_run_watch` | cursor `tree_arm_high_water` | stamp-once + persist before sweep (10-10) | ✓ WIRED | L821 (clamped stamp), L2085 (persist); never raised on reconnect/session.created (test green) |
| `__main__` dispatch | `_answer_permission_main` / `_list_permissions_main` | `sys.argv[2:]` tail (10-11) | ✓ WIRED | tools.py L1976-1984 + in-function defaults L1853/L1937; subprocess-proven |
| escalation `next_action` | `tools.py` CLI answer commands | `_NEXT_ACTION_PERMISSION_ESCALATION` names working commands | ✓ WIRED (was NOT_WIRED) | commands now execute verbatim at the real entry (10-11 verbatim tests + verifier reproduction) |
| `tools.cancel_watch` | registry write | read → cancelled merge → probe-gated SIGTERM | ✓ WIRED | tests green; carried TOCTOU warnings recorded (Advisory) |
| `replay_catchup` | persisted cursor | read_cursor → `_cursor_covers` dedup | ✓ WIRED | tests green; root-only by design |
| `plugin/watcher.py` WATCHES_DIR | `tests/` watches_dir fixture | conftest monkeypatch | ✓ WIRED (manual) | used by all registry/cursor tests incl. the new acceptance tests |

### Data-Flow Trace (Level 4)

| Artifact | Data Variable | Source | Produces Real Data | Status |
|----------|---------------|--------|--------------------|--------|
| watcher state/exit payloads | session events, time.updated, permission state | live OpenCode HTTP (`GET /event`, `/session`, `/permission*`, experimental `/log`) | Yes — A2 execution-time probe observed real server data (head_seq 1196); E-27/E-28/E-29 were live-service observations | ✓ FLOWING |
| corroboration reads | pending-list route bodies | `GET /session/<sid>/permission` + `GET /permission/request` (both live-verified INTEGRATE rows) | Yes — real route shapes; fail-closed on unreadable bodies (WR-02: dict without `data` → unconfirmed, never empty) | ✓ FLOWING |
| registry/cursor files (incl. `tree_arm_high_water`) | watch entries, last_seq, arm boundary | real state-dir files under `~/.local/state/hermes-opencode-bridge/watches/` | Yes — disk state, atomic writes | ✓ FLOWING |
| escalation `next_action` | `_NEXT_ACTION_PERMISSION_ESCALATION` | plugin-authored constant (T-9-02: never server text) | By design static — intentional, and now backed by working CLI commands | ✓ FLOWING (by contract) |
| catchup tail | `catchup`/`catchup_reason` | enum-clamped plugin vocabulary over observed replay outcomes | Yes — clamped to `_CATCHUP_MODES`/`_CATCHUP_REASONS` | ✓ FLOWING |

No value chains end in a mock in production paths; test fakes/stubs are confined to `tests/` (the CLI subprocess harness uses an ephemeral-port stub by design, per 10-11 isolation prohibition).

### Behavioral Spot-Checks

Full workspace suite run **once** (per constraint); named tests proven by enumeration + targeted named runs; the phase-09 regression gate files were re-run as a subset.

| Behavior | Command | Result | Status |
|----------|---------|--------|--------|
| Offline suite (pinned interpreter, clean env) | `env -u PYTHONPATH -u PYTHONHOME /usr/bin/python3 -m pytest tests/ -q` | **286 passed, 16 skipped** in 27.08s, exit 0 — matches the disposition claim (baseline 281/16 + exactly the 5 review regression tests; 242/16 at the prior verification) | ✓ PASS |
| Gap-1 acceptance tests (named) | `pytest tests/test_tree_watch.py::test_tracer_tree_arm_with_pre_arm_child_permission_no_wake tests/test_tree_watch.py::test_e29_three_pre_arm_child_permissions_zero_wakes tests/test_tree_watch.py::test_stale_child_done_frame_pre_arm_no_wake tests/test_permission_cli.py -q` | **15 passed** in 9.77s (3 tree acceptance + 12 CLI subprocess) | ✓ PASS |
| Gap-2 repro: answer-permission at the real entry | `env -u … HERMES_OPENCODE_PORT=59999 /usr/bin/python3 plugin/tools.py answer-permission --session-id ses_FAKE… --request-id per_FAKE… --decision once` | exit **3**, exactly one parseable JSON line (`status: error`, connection refused) — pre-fix: exit 2, empty stdout, `unrecognized arguments` | ✓ PASS (CR-01 closed) |
| Gap-2 repro: list-permissions at the real entry | same, `list-permissions --session-id ses_FAKE…` | exit **3**, one JSON line — pre-fix: exit 2 | ✓ PASS (CR-01 closed) |
| Phase-09 regression gate | `pytest tests/test_launch_session.py tests/test_subscribe_events.py tests/test_watcher.py -q` | **133 passed, 9 skipped** — green, no regressions | ✓ PASS |
| Tool count both trees | comment-filtered `grep -c 'ctx.register_tool('` | 12 | ✓ PASS |
| Installed-tree sync | `diff -rq plugin/ ~/.hermes/plugins/hermes-opencode-bridge/ -x __pycache__` | 4 files DIFFER (watcher.py, tools.py, README.md, COVERAGE.md) — gap-closure fixes not yet installed; sync is Phase-12/TEST-03 scope, reload is human item 1 | ⚠️ Expected staleness (deploy gate) |
| Debt-marker scan | grep TBD/FIXME/XXX/TODO/HACK/placeholder over changed sources | clean — the only "placeholder" hits are `tests/test_permission_cli.py` docstrings describing the verbatim-runner's own token substitution (test infrastructure, not debt) | ✓ PASS |

### Probe Execution

No probes declared or conventional: `find scripts -path '*/tests/probe-*.sh'` → none. Step not applicable.

### Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
|-------------|------------|-------------|--------|----------|
| WAKE-07 | 10-01, 10-02, 10-09, 10-10 | cursor + registry dedup/takeover; stale-event re-fires structurally prevented | ✓ SATISFIED | Takeover/cursor ✓ (Truth 2); re-fire prevention ✓ — corroboration + arm-boundary suppression with named acceptance tests (Truth 1). REQUIREMENTS.md traceability currently reads "Gaps Found" (reverted per #2388, commit `2da830d`); per the plans' own prohibition the row re-completes only after THIS green re-verification — orchestrator action. Live re-observation pending (human item 4). |
| WAKE-08 | 10-02, 10-08 | cancel_watch tool, 10 → 12 tools, no spurious wake on kill | ✓ SATISFIED | Count 12 re-measured at HEAD; cancel tests green. |
| WAKE-09 | 10-07 | replay from persisted cursor; route shape live-verified pre-planning; graceful degradation stated | ✓ SATISFIED | 14 tests green; degradation vocabulary closed+clamped; live recovery pending (human item 3). |
| WAKE-10 | 10-03, 10-04 | tree coverage: descendants resolved at arm, events listened, forms+permissions swept | ✓ SATISFIED | 26 tree tests green; constants confirmed; arm-boundary suppression additive (Truth 1/6). |
| WAKE-11 | 10-05 | `--until stale` liveness wake, additive status, exit 2 | ✓ SATISFIED | Stale tests green; defaults/bounds confirmed. |
| GATE-01 | 10-06, 10-11 | every reported gate answerable; list/answer routes; gate field; safe-class once auto-answer | ✓ SATISFIED | CLI dead-on-arrival CLOSED (10-11, verifier-reproduced); spurious escalation on resolved transients CLOSED (10-09 corroboration); engine core green; auto-answer inert until A1 pinning (human item 2) — legitimate documented default. REQUIREMENTS.md row re-completes after this verdict (orchestrator action). |
| Orphaned requirements | — | REQUIREMENTS.md maps exactly WAKE-07..11 + GATE-01 to Phase 10 | none | All six claimed (10-01/02→WAKE-07/08, 10-03/04→WAKE-10, 10-05→WAKE-11, 10-06→GATE-01, 10-07→WAKE-09, 10-08 docs/WAKE-08, 10-09/10-10→WAKE-07 gap closure, 10-11→GATE-01 gap closure). TEST-03 belongs to Phase 12 (Pending) — out of scope. |

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
|------|------|---------|----------|--------|
| `plugin/watcher.py` | registry/cursor read-modify-write sites | No file lock (carried old WR-01) | ⚠️ Warning | Concurrent writers can lose entries — dispositioned STILL PRESENT, follow-up lane |
| `plugin/tools.py` | cancel_watch (~L748-794) | Mark-then-probe TOCTOU; recycled pid window (carried old WR-02/03) | ⚠️ Warning | "Recycled pid never signalled" only probabilistically met — carried |
| `plugin/watcher.py` | in-stream escalation tail | Hardcodes `auto_answered: False` (carried old IN-01) | ℹ️ Info | Audit-trail nit — carried |
| `plugin/watcher.py` | cursor write (~L2085) | `tree_arm_high_water` persisted but never read back (new IN-01) | ℹ️ Info | DEFERRED per disposition; non-behavioral dead-key cleanup |
| `plugin/tools.py` | `_validate_request_id` | Error text overstates format (carried old IN-02) | ℹ️ Info | Cosmetic |
| `plugin/watcher.py` | cursor `types` field | Phantom persisted field, written never read (carried old IN-03) | ℹ️ Info | Semantically misleading |
| `plugin/watcher.py` | CLI entry | `--until` values never validated (carried old IN-04) | ℹ️ Info | Typo burns full timeout |
| `tests/test_install.py` | L20-72 | Fragile registration indices; `pilot_workflow` unasserted (carried old IN-05) | ℹ️ Info | 12-tool contract held by count only |

Debt-marker gate: clean — no unreferenced TBD/FIXME/XXX in any phase-modified file. The prior-round blockers (tools.py argv dispatch; watcher.py uncorroborated escalation) are RESOLVED and no longer listed.

### Review Cross-Check

- Incremental review `10-REVIEW.md` (7 files, base `bd67d89`): 1 critical (CR-01 sticky permission_id suppressing fail-closed escalation on malformed frames) + 4 warnings + 4 info. **All five critical/warning findings FIXED** with TDD RED→GREEN pairs, landed at `dd71f68`, report `10-REVIEW-FIX.md`, disposition `10-REVIEW-DISPOSITION.md` (committed `5b94366`, current HEAD). Suite floor grew 281/16 → 286/16 (+5 = exactly the five new regression tests) — independently confirmed by this verifier's verbatim run.
- Prior-round findings: CR-01 (argv) fixed by 10-11 (subprocess-proven + verifier-reproduced); CR-02 (spurious escalation) fixed by 10-09/10-10; old WR-04 (answer cap) resolved via `answer_count`; old WR-05 (source-scan test) replaced by behavioural proof.
- Carried-over old WR-01..03 / IN-01..05 remain OPEN outside the gap-closure diff scope — dispositioned for a follow-up lane, no gate impact (Advisory).

### MVP Mode Note

ROADMAP Phase 10 carries `Mode: mvp`, but the phase goal is prose, not an `As a … I want … so that …` user story (`user-story.validate` → false, as in the prior round). Per the orchestrator's explicit instruction and the prior-report precedent, standard goal-backward verification was executed against the ROADMAP SCs; no User Flow Coverage section is produced. Each gap-closure plan derived its own MVP user story. If strict MVP UAT framing is desired, reformat via `/gsd-mvp-phase 10`.

### Human Verification Required

### 1. Installed-tree sync + gateway reload (manual deploy step)

**Test:** Sync the installed plugin tree from dev HEAD (4 files currently differ — the gap-closure fixes are NOT installed), then run `hermes gateway restart` from a shell outside the gateway process (E-30 proved in-gateway attempts are blocked by the Hermes guard), then `hermes gateway status`.
**Expected:** The 12-tool registry and the gap-closure fixes go live; only after this may any live result be trusted.
**Why human:** Forbidden to automate; prepared pane `w17:p1` awaits a human shell.

### 2. A1 safe-class field observation → pin SAFE_CLASS

**Test:** Observe a live `permission.asked` event's real `action`/`resources` values; pin `SAFE_CLASS_PINNED=True` with the observed `SAFE_ACTIONS` allowlist.
**Expected:** Safe-class `once` auto-answer becomes active; today every permission escalates (legitimate deny-all default, `SAFE_CLASS_PINNED=False` at watcher.py L1006).
**Why human:** A fabricated allowlist is invalid (fail-closed T-10-28); only field observation can pin the class.

### 3. WAKE-09 live recovery observation

**Test:** After reload + real session activity, re-probe the durable log route (`HERMES_OPENCODE_LIVE=1`, `-k live_log_route_probe`) on a session with stored entries.
**Expected:** `catchup: log-replay` / `recovered` end-to-end (execution-time probe: route live+SSE, 0 replayable entries — A2 unobserved).
**Why human:** Needs a live service with durable log entries; offline proves the mechanism only.

### 4. E-27/E-29 live gate-criterion re-observation

**Test:** After reload, arm a tree watch on a root whose child has a recent permission → confirm NO wake; confirm a `permission.asked` resolved at wake time produces no escalation wake.
**Expected:** The pilot's phase-gate criterion (MAIN-COURANTE `b4e0dc3`) and the E-29 criterion hold live; the mechanism is CLOSED offline (named acceptance tests green).
**Why human:** The prior live contradictions were observed on pre-fix code; no live watch has run against the fix yet, and the reload precedes it.

### 5. Live opt-in suites after reload

**Test:** Run the eight env-gated smoke guards (six named in 10-08 + two legacy).
**Expected:** All 16 skips resolve to passes against the real installation (TEST-03 / Phase-12 scope).
**Why human:** Live results are untrustworthy before the human reload; suites were deliberately not run.

### Gaps Summary

No gaps block goal achievement. Both prior gaps are closed with independent evidence:

1. **SC1 / WAKE-07 (stale-event re-fire):** wake-time two-route corroboration (10-09) + tree-mode arm-boundary suppression (10-10), each with the acceptance tests the prior report demanded; the incremental review's regressions in this exact path (CR-01 sticky id, WR-01..04) were fixed TDD-first at `dd71f68` and are covered by five dedicated regression tests (suite 286/16, independently re-run). The E-27/E-29 live re-observation remains human-gated behind the gateway reload (item 4).
2. **SC5 / GATE-01 (answer path dead on arrival):** the dispatch now passes `sys.argv[2:]` (10-11); the verifier re-reproduced both subcommands at the real entry — exit 3 + one parseable JSON line instead of exit 2 + empty stdout — and 12 subprocess tests prove the 0/3 contract, E-21 discipline, isolation and verbatim doc/guidance execution; WR-05's source-scan test is replaced by behavioural proof.

Remaining items are deployment/human-gated (gateway reload + installed-tree sync, A1 pinning, A2 live recovery, live suites) and carried-over review warnings dispositioned for a follow-up lane — none is a phase-10 must-have failure. WAKE-07 and GATE-01 rows in REQUIREMENTS.md ("Gaps Found", reverted per #2388) may be flipped to Complete now that re-verification is green — orchestrator action.

---

_Verified: 2026-12-09T21:52:53Z
_Verifier: the agent (gsd-verifier)_