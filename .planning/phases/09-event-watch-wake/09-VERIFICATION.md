---
phase: 09-event-watch-wake
verified: 2026-12-08T07:40:17Z
status: passed
score: 6/6 must-haves verified
covered_files:
  - ".planning/phases/09-event-watch-wake/09-01-PLAN.md"
  - ".planning/phases/09-event-watch-wake/09-01-SUMMARY.md"
  - ".planning/phases/09-event-watch-wake/09-02-PLAN.md"
  - ".planning/phases/09-event-watch-wake/09-02-SUMMARY.md"
  - ".planning/phases/09-event-watch-wake/09-03-PLAN.md"
  - ".planning/phases/09-event-watch-wake/09-03-SUMMARY.md"
  - ".planning/phases/09-event-watch-wake/09-04-PLAN.md"
  - ".planning/phases/09-event-watch-wake/09-04-SUMMARY.md"
  - ".planning/phases/09-event-watch-wake/09-05-PLAN.md"
  - ".planning/phases/09-event-watch-wake/09-05-SUMMARY.md"
  - "plugin/README.md"
  - "plugin/schemas.py"
  - "plugin/tools.py"
  - "plugin/watcher.py"
  - "tests/fixtures/opencode_event_types_v2.4.5.json"
  - "tests/test_launch_session.py"
  - "tests/test_subscribe_events.py"
  - "tests/test_watcher.py"
covered_digest: "v4:sha256:425adbb807d0f4a1b1ffe15db485c1a3f46da2b2eca7bf164927b17baed72b74"
behavior_unverified: 0
overrides_applied: 0
---

# Phase 9: Event Watch & Wake Verification Report

**Phase Goal:** Hermes wakes exactly once per meaningful terminal event on a watched session, via the agreed wake-delivery contract — generalizing the done/blocked-only watcher.
**Verified:** 2026-12-08T07:40:17Z
**Status:** passed
**Re-verification:** No — initial verification (no prior 09-VERIFICATION.md)

> **MVP-mode note (informational, user-approved):** ROADMAP.md marks Phase 9 `Mode: mvp`, but the phase goal is not in `As a …, I want to …, so that …` form (`user-story.validate` → valid=false). Per the developer's explicit decision during verification, **standard goal-backward verification was performed** against the six roadmap success criteria plus all plan must-haves; the format discrepancy is recorded here and does not affect the verdict. Running `/gsd-mvp-phase 9` remains an optional bookkeeping choice.

## Goal Achievement

### Observable Truths

Truths are the six ROADMAP success criteria (the non-negotiable contract). Plan must-haves were merged underneath them (roadmap wording wins on duplicates); each evidence cell cites the plan truths it subsumes.

| # | Truth (roadmap SC) | Status | Evidence |
|---|--------------------|--------|----------|
| 1 | Watchers match only real OpenCode event types (live-verified enum); phantom types removed; `session.idle`/`session.status` never classified as completion; live-enum regression guard (SC1 / WAKE-01; plan 09-01 truths 2–3, 09-05 truth 5) | ✓ VERIFIED | `plugin/watcher.py` L47–66: `DONE_EVENTS={session.execution.succeeded,failed,interrupted}`, `BLOCKED_EVENTS={form.created,permission.asked}`, `RESOLUTION_EVENTS={form.replied,form.cancelled,permission.replied}` (loop-only). Whole-file grep for phantoms (`session.execution.done/completed/finished/canceled/cancelled`, `session.updated`, `question.created/asked`): **zero matches**. Terminal classification is `startswith("session.execution.")` — `session.status`/`session.idle` never complete (the `session.status` entry in `_PILOT_EVENT_TYPES` is a pre-phase-8 pilot_workflow subscribe filter, not a completion classification). Frozen fixture `tests/fixtures/opencode_event_types_v2.4.5.json` verified on disk: count=101, sorted, zero phantoms, all 8 needed types present. `test_event_table_no_phantoms` (L192) asserts runtime tables ⊆ fixture; `test_live_enum_contains_table` (L236) + `test_live_repeated_param_filter_delivers_inert_type` (L248) are env-gated live guards that **ran and passed**: `pytest-live-watcher.log` (2026-12-08 07:03) shows `tests/test_watcher.py ....................` → **20 passed, 0 skipped** against real v2.4.5 on state-file port 49374. |
| 2 | Every watcher exit (0 done / 0 blocked / 2 timeout / 3 error) produces exactly one wake — a single-line JSON stdout — delivered via the gateway background terminal with `notify_on_complete=true`; no resident daemon, no CLI injection (SC2 / WAKE-02; plan 09-02 truths 4–5, 09-04 truths 1–2, 09-05 truths 1–3, 5) | ✓ VERIFIED | `watcher.main()` has exactly **one** `print(json.dumps(...))` (L588) and propagates the run() exit code; `_build_payload` (L524–570) emits one line (probe-measured: 345 chars, no newline). `tools.py` armed return carries `wake_requires: "terminal(background=true, notify_on_complete=true)"` (L635) + file-path argv command (L634); **no spawn in opencode mode** — the only `subprocess.Popen` in the file is the legacy herdr branch (L556), and the opencode branch returns `pid: None` (L633) with an AF-4 no-spawn comment (L614–617). Exit-2-not-3 on quiet streams: `SSE_READ_TIMEOUT_S=25.0` (> 15 s heartbeat, L85), per-line deadline check in `_iter_sse` before skip logic (L307–308) + exception path in `run()` checks deadline before error count (L489–492), `>15` consecutive errors → exit 3 only (L494–495). Pinned by `test_exit_payload_matrix` (L472), `test_tracer_watch_to_wake_one_line` (L140), `test_quiet_stream_deadline` (L427, asserts `code==2`, `code!=3`, exactly one line, status timeout, rearm drop, and `pytest.raises(_DeadlineReached)` for the per-line invariant) — all passing in the offline log (121 passed). Live round-trip through the real waiter: `pytest-watch-smoke.log` → 1 passed (1.56 s). Registry unchanged at 10 tools in BOTH trees (repo + installed); README L131 documents gateway pairing + ≥5-min timeout margin; no daemon/CLI-injection claims (stale-claim grep: 0 hits for `start_new_session=True` outside herdr legacy, `wait-<pid>`, comma-joined). |
| 3 | Arming on an already-done or already-blocked session wakes immediately (arm-time API check → exit 0, stream never opened); pending-form check distinguishes confirmed vs unconfirmed, failing loud and never silently reporting "not blocked" (SC3 / WAKE-03, Gitea issue #5; plan 09-02 truths 1–3) | ✓ VERIFIED | `run()` arm-done branch (L398–401): exit 0, detail "already in target state", `fired_event=None`, one line. Arm-blocked non-loop (L415–418): exit 0, status blocked, `form_confirmed=True`, rearm re-arm-fresh. `_check_api` (L244–267) is **blocked-first**: pending form → `("blocked", True)`; form-check unconfirmed and session not done → `("blocked", False)` loud fail-open (D-07) — never "not blocked"; `_FORM_CHECK_ATTEMPTS=2` (L216), `_pending_form_state` (L219–241) all-fail → `(False, False)`; unconfirmed-blocked `next_action` override routes through `list_pending_forms` and names AF-7 never-auto-answer (L117–121, L538–541). Pinned by `test_arm_already_done_exits_0` (L350), `test_arm_already_blocked_exits_0` (L377), `test_form_check_error_unconfirmed` (L402) — all passing offline. README L155–156 documents arm-time behavior and issue #5. |
| 4 | `watch_session` and `answer_form` return explicit `next_action` guidance (re-arm-fresh vs drop) and the wake payload carries a machine-readable `rearm` field; blind re-arm on a done session cannot create a wake loop (SC4 / WAKE-04; plan 09-04 truths 1, 3, 5) | ✓ VERIFIED | `watcher.py`: `_REARM_BY_STATUS` (L98–103: done→drop, blocked→re-arm-fresh, timeout→drop, error→drop) and plugin-authored `_NEXT_ACTION_BY_STATUS` / `_NEXT_ACTION_UNCONFIRMED_BLOCKED` / `_NEXT_ACTION_MIDARC_TIMEOUT` constants (L107–132) — no server-derived text anywhere in the payload. `tools.py`: armed returns carry rearm+next_action in **both** branches (herdr L572–573; opencode loop-aware L628–630, done-outcome next_action names "do not re-arm"); `_ANSWER_GUIDANCE` map (L379–390: ok→re-arm-fresh + fresh-watch guidance; escalate→drop + never-auto-answer AF-7; error→drop) merged via `_answer_guidance()` at **all 7** `answer_form` return sites (L170–205) — plan said six sites; seven is a superset, every return carries the pair. `list_pending_forms` intentionally gains no guidance fields (recorded in 09-04 SUMMARY, not a gap). Pinned by `test_rearm_guidance` (L704) and `test_answer_form_rearm_guidance` (L814); installed-tree probe confirms `_ANSWER_GUIDANCE` kinds = {ok, escalate, error}. README "Re-arm guidance" section (L158–159): wake payload's `rearm` is authoritative; blind re-arm = Pitfall 5 wake loop. |
| 5 | Opt-in bounded-loop watcher (`loop_through_blocked`, default OFF, per-call only) turns a blocked→resolution→done arc into exactly one done wake; mid-arc timeout exits 2 with arc state and rearm drop; no persistent config/env/module state (SC5 / WAKE-05; plan 09-03 truths 1–7) | ✓ VERIFIED | `schemas.py` L109: `loop_through_blocked` boolean, **default False** (probe-confirmed on installed tree); `timeout_ms` documented as whole-arc lifetime (L108, D-05). `watcher.py`: `run()` keeps the arc in a **local dict** (L383–384 — no module-level mutable state); loop waypoints (blocked/resolution) never wake (L436–451); only the done branch exits 0; every loop timeout goes through `_timeout_result(arc)` (L334–358) with detail "global timeout mid-arc" and rearm drop (D-06); already-blocked arming in loop mode records the waypoint and uses the read-only API fallback `_poll_resolution` (L270–285, AF-7-compliant) instead of waking; `_subscription_types(True)` adds exactly the three resolution types, no-arg call unchanged (L69–78). `tools.py`: loop flag appends `--loop-through-blocked` only when true (L612–613) and ensures "done" in `until` (L525–526); herdr branch **rejects** the flag as its first statement with exact detail `loop_through_blocked is only supported in watch_mode='opencode'` (L539–541, before any probe). Pinned by `test_loop_one_wake_arc` (L518), `test_loop_midarc_timeout_drop` (L598), `test_loop_arm_blocked_resolution_fallback` (L629), `test_loop_default_off_unchanged` (L664), `test_watch_session_loop_flag_reaches_argv` (L564). **Re-ran the core arc test in the verifier's own process**: `pytest tests/test_watcher.py::test_loop_one_wake_arc -p no:cacheprovider -x -q` → **1 passed in 0.11 s, exit 0**. |
| 6 | Wake payload carries `fired_event` + a minimal state snapshot (matched, session_id, outcome, form indicator); contractual key set is fixed and essentials-first; deeper fields are additive only; the single-line JSON survives gateway concise-notification mode (SC6 / WAKE-06; plan 09-04 truth 4) | ✓ VERIFIED | `_build_payload` (L524–570) emits **exactly** the ten contractual keys in order `status, matched, session_id, rearm, fired_event, outcome, form_confirmed, until, detail, next_action` (L552–563); 09-03 arc enrichment (`loop_through_blocked`, `last_status`, `blocked_reached`) is appended only after those ten (L564–569). `detail` bounded by `_safe_line` (300 chars, CR/LF stripped, L167–173). **Installed-tree probe re-run by verifier**: `_build_payload` key order exact match, single line, 345 chars. `test_payload_contract` (L756) pins the order on every exit path. README "Wake payload contract" (L161–162): essentials-first order + concise-mode note (`HERMES_BACKGROUND_NOTIFICATIONS=result|all` — full payload requires `all`, documented). |

**Score:** 6/6 truths verified (0 present-but-behavior-unverified)

Behavior-dependent truths (arm-time wake transitions, quiet-stream deadline exit-2, one-wake-per-arc, fail-open form check) each have a named behavioral test that passes — recorded offline suite log (121 passed / 14 skipped, 2026-12-08), live-watcher log (20 passed / 0 skipped), and a verifier-executed re-run of `test_loop_one_wake_arc`. No truth rests on symbol presence alone.

### Required Artifacts

`gsd_run query verify.artifacts` returned `all_passed=false, passed=0, total=0, artifacts=[]` (exit 1) for all five plans: the plans declare `must_haves.artifacts` as **plain path strings**, while the verb parses the object shape — a verb/plan format mismatch, so Step 4 is reported as *verb-unevaluated* and was completed **manually** at all three levels for every plan-owned file (full source reads + shell probes). All pass.

| Artifact | Expected (plan role) | Exists | Substantive | Wired | Status |
|----------|----------------------|--------|-------------|-------|--------|
| `plugin/watcher.py` | OpenCode-native SSE wake waiter (593 lines) | ✓ | ✓ — real event tables, deadline machinery, arc logic, ten-key payload builder | ✓ — dispatched from `tools.py` `_watch_main`/`__main__`; tested by 20 watcher tests | ✓ VERIFIED |
| `plugin/tools.py` | Tool handlers: watch_session armed contract, answer_form guidance, subscribe repeated params | ✓ | ✓ — armed returns (both modes), 7 guidance sites, `_watch_main` bridge | ✓ — registered in `__init__.py` (10 tools); imports watcher + schemas | ✓ VERIFIED |
| `plugin/schemas.py` | WATCH/ANSWER/SUBSCRIBE schemas with rearm + loop contract | ✓ | ✓ — `loop_through_blocked` default False, whole-arc `timeout_ms`, armed shape documented | ✓ — imported by `tools.py` (L72/74) | ✓ VERIFIED |
| `plugin/README.md` | Single operational contract + verification runbook | ✓ | ✓ — 246 lines; all token gates present (see Spot-Checks); zero stale claims; no credential lines | ✓ — documents tools.py command + watcher payload/exit codes | ✓ VERIFIED |
| `plugin/__init__.py` | Registry frozen at 10 tools (D-01) | ✓ | ✓ — exactly 10 `ctx.register_tool` calls; `watch_session` sole watch tool | ✓ — **not modified by the phase** (absent from `git diff d4b002f..HEAD -- plugin/ tests/`) | ✓ VERIFIED |
| `tests/test_watcher.py` | 20 tests: wire format, arm-time, deadline, loop arc, payload contract, guidance, live enum guards | ✓ | ✓ — strong value assertions (exit codes, exact key order, one-line counts, ⊆-fixture subsets, `pytest.raises(_DeadlineReached)`); no disabled tests, no xfail, no circular expected values | ✓ — collected and passing (18 offline + 2 live) | ✓ VERIFIED |
| `tests/test_subscribe_events.py` | Repeated-`types`-params wire assertion | ✓ | ✓ — `test_event_types_query_param` (L96) captures params, asserts list-of-tuples | ✓ — passing offline | ✓ VERIFIED |
| `tests/test_launch_session.py` | Re-pinned no-spawn contract + live round-trip smoke | ✓ | ✓ — `test_watch_opencode_live_smoke` (L1071, opt-in `HERMES_WATCH_OPENCODE_SMOKE=1`) arms by session_id, runs the real waiter command, verifies exit 0 | ✓ — round-trip log: 1 passed (1.56 s) | ✓ VERIFIED |
| `tests/fixtures/opencode_event_types_v2.4.5.json` | Frozen live-captured enum (101 types) | ✓ | ✓ — count=101, sorted, zero phantoms, all 8 needed types; no credentials | ✓ — loaded by drift guards (`_fixture()` L187–188) | ✓ VERIFIED |

**Deployment gate (09-05 truth 2, re-proved by verifier):** `diff -rq plugin/ ~/.hermes/plugins/hermes-opencode-bridge/ -x __pycache__` → **empty**; `ctx.register_tool` count **10 in both trees**; installed-tree load probe (verifier-run, `.venv/bin/python`): all watcher symbols present (`RESOLUTION_EVENTS`, `_poll_resolution`, `_timeout_result`, `_DeadlineReached`, `_build_payload`, `_subscription_types`, `_pending_form_state`, `DONE_EVENTS`, `BLOCKED_EVENTS`), `_ANSWER_GUIDANCE` = {ok, escalate, error}, `_build_payload` ten-key order exact, single line 345 chars.

### Key Link Verification

`gsd_run query verify.key-links` (literal substring matcher) verified only links whose `to` string appears verbatim in the `from` source: 4/17 across the five plans (exit 1). Every "not found" was investigated manually against the code; **all are matcher false negatives, and all 17 declared links are WIRED**:

| From | To | Via | Verb | Manual | Status |
|------|----|-----|------|--------|--------|
| `plugin/tools.py` | `plugin/watcher.py` | armed argv `[sys.executable, tools.py, 'watch', …]` → `_watch_main` → `watcher.main` | ✓ | ✓ — `tools.py` L1594–1607, L1610–1611 | ✓ WIRED |
| `plugin/watcher.py` | `/api/event` | `_iter_sse` repeated `("types", t)` params | ✗ false negative | ✓ — L302 `client.stream("GET", "/event", params=params, …)`; the httpx client base carries the `/api` prefix, so the wire endpoint **is** `/api/event` (README L142 documents "subscribes to `GET /event`") | ✓ WIRED |
| `tests/test_watcher.py` | `tests/fixtures/opencode_event_types_v2.4.5.json` | drift guard loads frozen enum | ✗ false negative | ✓ — `_fixture()` L187–188 builds the path via pathlib parts; subset assertions L196–198, L534, L560, L671 | ✓ WIRED |
| `plugin/watcher.py` | `plugin/watcher.py` (09-02 ×2) | `_check_api` consumes `_pending_form_state` tuple; `_iter_sse(deadline=)` raises `_DeadlineReached`, caught in `run()` | ✗ same-file matcher limitation | ✓ — 30 cross-references to the linked symbols; full source read confirms the call paths (L219–267, L307–308, L484–487) | ✓ WIRED |
| `plugin/README.md` | `plugin/tools.py` | README documents armed keys + exit codes produced by tools.py | ✗ false negative | ✓ — L142 documents the exact armed return (`handle`, `pid:null`, `wake_requires`, `rearm`, `next_action`) and exit codes 0/2/3; L9 names tools.py | ✓ WIRED |
| `plugin/tools.py` | `plugin/watcher.py` (09-03) | `--loop-through-blocked` argv → flag parse → `run(loop_through_blocked=)` | ✓ | ✓ — `tools.py` L612–613; `watcher.py` L579–582 | ✓ WIRED |
| `plugin/watcher.py` | `plugin/watcher.py` (09-03 ×2) | local arc dict + `_timeout_result(arc)` on every loop timeout; `_poll_resolution` reuses `_pending_form_state` | ✗ same-file | ✓ — L383–384, L334–358, L270–285 | ✓ WIRED |
| `plugin/schemas.py` | `plugin/tools.py` | schemas advertise keys tools.py returns | ✗ false negative | ✓ — `tools.py` L72/74 imports schemas; registered schemas match returns | ✓ WIRED |
| `plugin/watcher.py` | `plugin/watcher.py` (09-04) | `_build_payload` fixed ten-key order, arc keys appended after; `test_payload_contract` pins | ✗ same-file | ✓ — L552–569; test L756 | ✓ WIRED |
| `plugin/schemas.py` | `plugin/tools.py` (09-04) | armed/answer schema descriptions match returns | ✗ false negative | ✓ — see above | ✓ WIRED |
| `plugin/tools.py` | `plugin/schemas.py` (09-04, subscribe) | repeated-params contract | ✓/n-a | ✓ — `tools.py` L237; `test_event_types_query_param` | ✓ WIRED |
| `plugin/README.md` | `plugin/tools.py` (09-05) | documented armed return matches | ✗ false negative | ✓ — L142 | ✓ WIRED |
| `plugin/README.md` | `plugin/watcher.py` | documented payload order, exit codes, arm-time detail, arc fields, 25 s timeout | ✓ | ✓ — README L142 vs watcher L85, L398–401, L350 | ✓ WIRED |
| `plugin/README.md` | Hermes install root | one-way sync + diff gate + reload step documented | ✗ non-file target | ✓ — README L183–187 documents rsync → `diff -rq` → 10-tool gate → `hermes gateway restart` + `status`; deployment gate re-proved (above) | ✓ WIRED |

*(Verb counts: 09-01 1/3, 09-02 0/3, 09-03 1/4, 09-04 1/4, 09-05 1/3 = 4/17; manual re-verification: 17/17 WIRED.)*

### Data-Flow Trace (Level 4)

This is a Python plugin (no UI rendering); the trace runs watcher payload construction → single JSON print → gateway background-terminal wake.

| Artifact | Data variable | Source | Produces real data | Status |
|----------|---------------|--------|--------------------|--------|
| `plugin/watcher.py` wake payload | `status`, `matched`, `fired_event`, `outcome` | live SSE stream (`GET /event`, repeated types params) + arm-time/SSE-close API fallback checks | Yes — exercised by `test_tracer_watch_to_wake_one_line`, live round-trip smoke (1 passed), live enum guard | ✓ FLOWING |
| `plugin/watcher.py` wake payload | `session_id` | event `data.sessionID` (nested `data.form.sessionID` fallback for form events, L146–164) or the CLI `--session-id` argument | Yes — nested-ID test `test_blocked_form_event_nested_session_id` (L312) | ✓ FLOWING |
| `plugin/watcher.py` wake payload | `rearm`, `next_action` | plugin-authored constants `_REARM_BY_STATUS` / `_NEXT_ACTION_*` | **By design constant** — D-03/D-04 mandate plugin-authored guidance, never server-derived text; not a hollow stub | ✓ FLOWING (declared contract) |
| `plugin/tools.py` armed return | `command`, `handle`, `pid: null`, `wake_requires`, `rearm`, `next_action`, `loop_through_blocked` | constructed from session_id + per-call loop flag + guidance constants; existence precheck queries the live API (fail-open) | Yes — `test_watch_session_returns_no_pid_in_opencode_mode` (L330), `test_rearm_guidance` (L704), `test_watch_session_loop_flag_reaches_argv` (L564) | ✓ FLOWING |
| `plugin/tools.py` answer_form | `rearm`, `next_action` | `_ANSWER_GUIDANCE[kind]` per outcome (ok/escalate/error) at all 7 return sites | Yes — `test_answer_form_rearm_guidance` (L814); installed probe confirms map | ✓ FLOWING |
| `tests/fixtures/*.json` | enum types | frozen live capture of v2.4.5 (`/openapi.json`, port 49374) | Yes — drift guards compare runtime tables against it | ✓ FLOWING |

No value in the wake chain ends in a hardcoded literal that pretends to be observed state; the only constants are the contract-guidance fields the locked decisions (D-03, D-04) require to be plugin-authored.

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
|----------|---------|--------|--------|
| Loop arc = one wake (SC5 core invariant) | `env -u PYTHONPATH .venv/bin/python -m pytest tests/test_watcher.py::test_loop_one_wake_arc -p no:cacheprovider -x -q` | **1 passed in 0.11 s**, exit 0 (verifier-executed) | ✓ PASS |
| Offline acceptance suite | recorded log `pytest-offline-final.log` (2026-12-08 06:57) | `121 passed, 14 skipped in 6.57s`; watcher file `..ss................` (18 pass + 2 live-gated skip) | ✓ PASS (log on disk, cited not re-run) |
| Live enum-drift guard | recorded log `pytest-live-watcher.log` (07:03) | `20 passed in 3.57s`, **0 skipped** — both live guards executed against real v2.4.5 | ✓ PASS (log on disk) |
| Watch round-trip (real waiter, arm→run→exit 0) | recorded log `pytest-watch-smoke.log` (07:03) | `1 passed in 1.56s` (≤ 240 s budget) | ✓ PASS (log on disk) |
| Real e2e smoke (launch + ask-user form) | recorded log `pytest-real-smoke.log` (07:04) | `1 passed in 113.35s` (≤ 300 s budget), against synced installed copy | ✓ PASS (log on disk) |
| Deployment sync gate | `diff -rq plugin/ ~/.hermes/plugins/hermes-opencode-bridge/ -x __pycache__` | empty output, exit 0 (verifier re-ran) | ✓ PASS |
| Tool registry freeze | `grep -c 'ctx.register_tool('` both trees | repo 10 / installed 10 | ✓ PASS |
| Installed-tree load | `.venv/bin/python` probe on installed tree | all symbols present; ten-key order exact; single line 345 chars; `_ANSWER_GUIDANCE` {ok, escalate, error}; schema default False/boolean | ✓ PASS |
| Frozen enum fixture | JSON inspection | count=101, sorted, zero phantoms, all 8 needed types | ✓ PASS |
| README contract gates | token greps | all required tokens present (`## Verifying the wake contract`, `49374`, `hermes gateway restart`, `rsync -a --exclude`, `diff -rq`, `notify_on_complete=true` ×3, `wake_requires` ×2, `form_confirmed` ×8, `HERMES_WATCH_OPENCODE_SMOKE`, `loop_through_blocked` ×8); stale claims 0; no credential-like lines | ✓ PASS |

### Probe Execution

No `scripts/` tree and no `probe-*.sh` declarations in any plan or summary (verified by `find` + grep). Step 7c: **N/A** — this phase's probe-equivalent evidence is the pytest acceptance battery above, re-checked on disk.

### Requirements Coverage

| Requirement | Source Plan | Description (abridged) | Status | Evidence |
|-------------|------------|------------------------|--------|----------|
| WAKE-01 | 09-01 | Real event types only; phantoms removed; idle/status never completion; live-enum drift guard | ✓ SATISFIED | Truth 1 (tables L47–66, zero phantom matches, live guard passed 20/0) |
| WAKE-02 | 09-01, 09-02, 09-04, 09-05 | One wake per exit, single-line JSON via gateway notify-on-complete; no daemon/CLI injection | ✓ SATISFIED | Truth 2 (single print L588, wake_requires L635, no-spawn, quiet-stream exit 2) |
| WAKE-03 | 09-02 | Arm-time immediate wake; confirmed vs unconfirmed form check; native-waiter-only docs (Gitea #5) | ✓ SATISFIED | Truth 3 (arm branches L398–418, loud fail-open L244–267, README L155–156) |
| WAKE-04 | 09-04 | Explicit next_action + machine-readable rearm; no wake loop on blind re-arm | ✓ SATISFIED | Truth 4 (constants L98–132, 7 guidance sites, README Re-arm guidance) |
| WAKE-05 | 09-03 | Opt-in bounded loop, default OFF; one wake per blocked→done arc | ✓ SATISFIED | Truth 5 (schema default False, local arc, waypoint/no-wake, verifier re-run PASS) |
| WAKE-06 | 09-04 | fired_event + minimal snapshot; fixed essentials-first key set; additive enrichment; concise-mode survivable | ✓ SATISFIED | Truth 6 (exact ten-key order L552–569, probe-confirmed, README concise note) |

All six WAKE IDs are marked `[x]` in REQUIREMENTS.md with traceability "Complete" (Phase 9). **No orphaned requirements:** WAKE-07/08/09 (cursor/registry, `cancel_watch`, log replay) are explicitly mapped to Phase 10 (Pending) and are out of scope here; every phase-9 requirement is claimed by at least one plan.

**Decision coverage gate** (`check.decision-coverage-verify`, exit 0, non-blocking): `total: 8, honored: 8, not_honored: []` — handler message: *"All trackable CONTEXT.md decisions are honored by shipped artifacts."* Independently confirmed during source reads: D-01 (registry frozen, no new tool), D-02 (per-call flag, default OFF, no persistent state — local arc dict), D-03 (two-value rearm enum), D-04 (minimal snapshot, additive), D-05 (single `--timeout-ms`, no second knob), D-06 (mid-arc timeout → exit 2 + arc state + drop), D-07 (form_confirmed additive, stable status enum, loud fail-open), D-08 (in-stream primary + API fallback retained). Anti-features honored: AF-1 (no daemon), AF-2 (no CLI injection), AF-4 (no duplicate waiter), AF-7 (forms never auto-answered).

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
|------|------|---------|----------|--------|
| — | — | None: debt-marker scan (`TBD/FIXME/XXX`, unreferenced) and warning-marker scan (`TODO/HACK/PLACEHOLDER/not yet implemented/coming soon`) over all 8 phase-modified files returned **zero hits** | — | — |

**Test quality audit** (requirement-linked tests): no disabled tests (no unconditional `skip`, no `xfail`; the only skips are env-gated live opt-ins that were executed and passed under `HERMES_OPENCODE_LIVE=1`); no circular expected-value generation (frames/fixtures built from literals and the frozen on-disk enum; assertions compare against independent constants); assertion strength is behavioral (exit codes, exact payload key order, one-line counts, rearm values, subscription ⊆ fixture, `pytest.raises` on the deadline invariant) — not mere existence/type checks; quantity is adequate (20 watcher tests + wire-format + round-trip + e2e smoke; 121 offline total). No requirement's only proving test is disabled.

**Notes (non-blocking, for the orchestrator):**
1. **Stale ROADMAP bookkeeping:** the phase-9 checkbox (L133) is still `- [ ]` with a "(completed —)" placeholder, and the progress table (L209) says "4/5 | In Progress" while the Plans list and all five SUMMARYs show 5/5 executed. Closure artifacts should reconcile these.
2. **Outstanding operational step (documented, user-owned, does not gate the phase):** before manual live orchestration through the gateway, run `hermes gateway restart` + `hermes gateway status` (README "Verifying the wake contract" item c) so the running gateway loads the synced plugin. The deployed tree is already byte-identical and load-probed; neither live test exercised the gateway's notify delivery itself (the round-trip runs the waiter command directly; the e2e smoke polls `list_pending_forms`), so gateway-side wake delivery remains covered by the platform contract (`notify_on_complete`) rather than by a phase-9 test.
3. **Verb quirks recorded for tooling follow-up (not phase gaps):** `verify.artifacts` returned an empty artifact set (exit 1) because plans declare artifacts as plain strings while the verb parses objects; `verify.key-links` literal matching false-negatived same-file links, pathlib-constructed paths, base-url-joined endpoints, and non-file targets (details in Key Link section — all 17 links manually verified WIRED).
4. `answer_form` has **7** guidance-bearing return sites where the plan recorded six (superset; every site carries the pair). `list_pending_forms` intentionally carries no guidance fields (recorded in 09-04 SUMMARY).
5. `_PILOT_EVENT_TYPES` (tools.py L1234–1239) contains `session.status`, but only as a pilot_workflow subscribe filter; terminal wake classification uses `startswith("session.execution.")` — not a WAKE-01 violation (pre-existing phase-8 surface).

### Human Verification Required

None. Phase 9 is infrastructure/foundation (plugin + tooling); per verification scoping, no artificial manual steps are invented. All behavior-dependent truths are pinned by passing named tests (logs on disk) plus one verifier-executed re-run. The only outstanding action is the **operational** gateway reload noted above (item 2) — a deployment runbook step the README already documents, not a verification gap.

### Gaps Summary

**No gaps.** All six roadmap success criteria are verified present, substantive, wired, and behaviorally exercised; all nine artifacts pass three-level verification; all 17 declared key links are wired (verb false negatives manually resolved with citations); all six requirement IDs are satisfied with no orphans; all 8 locked decisions and the anti-features are honored; acceptance evidence (4 suites, logs on disk) matches the claims exactly; deployment gate re-proved byte-identical with a 10/10 registry freeze in both trees. Phase goal — *Hermes wakes exactly once per meaningful terminal event on a watched session, via the agreed wake-delivery contract* — is achieved in the codebase.

---

_Verified: 2026-12-08T07:40:17Z_
_Verifier: the agent (gsd-verifier)_
