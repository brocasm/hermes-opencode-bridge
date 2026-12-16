---
phase: quick
plan: 261216-062639-issue17-poll-watchdog
type: execute
wave: 1
depends_on: []
files_modified:
  - plugin/watcher.py
  - plugin/tools.py
  - plugin/schemas.py
  - plugin/README.md
  - tests/test_poll_watch.py
  - .planning/STATE.md
  - .planning/quick/261216-062639-issue17-poll-watchdog/PLAN.md
  - .planning/quick/261216-062639-issue17-poll-watchdog/SUMMARY.md
---

# Quick Task: Silent status-poll watchdog mode (Gitea issue #17)

<objective>
Add an additive, token-free, silent-by-default status-poll watchdog mode to the
existing watch waiter (same gateway background terminal + notify-on-complete
paradigm as the SSE watch, no resident daemon, no LLM call, GET-only direct
HTTP against the session API). The poll waiter shares the existing on-disk
registry so it deduplicates against a live SSE watch on the same session id and
the two modes never double-wake.

Behavior:
- Per-watch parameters: base poll interval + bounded random jitter (both stored
  in the watch's registry entry, never global constants; defaults 15 s base and
  15 s jitter → every interval in [15, 30] s) and a configurable stagnation
  threshold (default 1 800 000 ms).
- Compact state fingerprint per poll: outcome, time.busy, time.idle,
  time.updated, active child count, pending form count, pending permission
  count.
- Emit NOTHING while the fingerprint is unchanged, or when a gate appears then
  disappears within one poll interval.
- Wake exactly once on a material transition: terminal outcome; a form or
  permission gate present on TWO consecutive readable polls; or stagnation
  (outcome null, time.updated frozen past the threshold, busy still set, no
  active child).
- Reuse the existing single-line JSON wake payload (`_build_payload`); append
  the fingerprint and reason as ONE additive tail key `poll` (last key, after
  `catchup`/`catchup_reason`) so non-poll wakes stay byte-identical.

Purpose: Hermes can watch a session without holding an SSE stream or burning
tokens, with bounded detection latency and zero false wakes on transient gates.
Output: working poll mode + tests + README/schema updates, committed locally.
</objective>

<context>
- Work ONLY in `/root/workspace/hermes-opencode-bridge-wt-issue17` (branch
  `issue17-poll-watchdog`, based on origin/dev @ 1367810 which already contains
  the issue #8 settle fix). Never touch other worktrees or
  `~/.hermes/plugins/hermes-opencode-bridge`.
- Codebase pointers verified on the branch:
  - `plugin/watcher.py` (~3156 lines): timing constants ~135-175
    (`POLL_INTERVAL_S=2.0`, `SSE_READ_TIMEOUT_S=25.0`,
    `PERMISSION_SETTLE_S=5.0`, `STALE_POLL_INTERVAL_S=60.0`); `_now_ms()` ~179;
    registry helpers `read_registry`/`write_registry_entry`/
    `update_registry_entry`/`pid_alive`/`_displaced`/`_record_exit` ~397-520;
    `_session_payload` ~1124, `_session_done`/`_match_outcome` ~1135/1216,
    `_resolve_tree_members` ~904, `_active_children` ~963 (pure classifier),
    `_pending_form_state` ~1640, `_pending_permission_state` ~1239;
    `_timeout_result` ~1968; `run` ~2025, `_run_core` ~2063, `_run_watch` ~2093
    (arm write via `write_registry_entry(watch_id, {"pid": os.getpid(),
    "session_id": session_id, ...})` ~2169, generation captured ~2172);
    `_build_payload` ~2965 (contractual ten keys + additive tails, catchup is
    currently last ~3087); `main()` argparse ~3091-3152.
  - `plugin/tools.py` `watch_session` ~586: param validation ~649-740, argv
    construction ~814-829 (`--session-id`, `--watch-id`, optional `--tree`,
    `--until`, `--timeout-ms`, optional `--stale-after-ms`,
    `--loop-through-blocked`), armed JSON response ~830-858.
  - `plugin/schemas.py` `watch_session` tool schema ~130-160 (14-tool explicit
    list tested by `tests/test_schema_shape.py`; do NOT add a new tool, only
    new parameters on `watch_session`).
  - `plugin/session_state.py`: `TERMINAL_OUTCOMES = ("succeeded", "failed",
    "interrupted")`.
  - Tests: `tests/conftest.py` (repo plugin on sys.path, `watches_dir`
    fixture monkeypatching `watcher.WATCHES_DIR`, autouse settle pin);
    `tests/test_permission_gate.py` (self-contained fake httpx client pattern:
    `build_client` monkeypatched on `watcher._client`, `fake.posts` assertions,
    `_one_line(capsys)`); `tests/test_tree_watch.py` /
    `tests/test_registry.py` (`watcher.main([...])` CLI invocation with fake
    client + isolated registry).
  - `plugin/client.py` `build_client()` (httpx against `/api`).
- Reference reads recorded: `/tmp/opencode/agent-skills-planner-issue17.md`,
  `.planning/quick/261215-211713-permission-settle/PLAN.md`,
  `plugin/README.md` watch/payload sections.
- Prior wake-status vocabulary: `_REARM_BY_STATUS` / `_NEXT_ACTION_BY_STATUS`
  already carry `done`, `blocked`, `timeout`, `error`, `cancelled`, `stale`,
  `parent_supervising`. Use existing statuses only (`done`, `blocked`, `stale`,
  `timeout`, `cancelled`, `error`).
</context>

<hard_requirements>
1. New CLI mode on the existing watcher: `--poll` flag selects the poll
   watchdog. New flags `--poll-base-s` (float, default 15.0),
   `--poll-jitter-s` (float, default 15.0), `--poll-stagnation-ms` (int,
   default 1800000). Parameters live on the arm (CLI args + registry entry),
   never as the only source of truth in global constants. Defaults are module
   constants `POLL_BASE_INTERVAL_S = 15.0`, `POLL_JITTER_S = 15.0`,
   `POLL_STAGNATION_MS = 1800000`; clamp base to 0.05..3600 s, jitter to
   0..3600 s, stagnation to 1000..86400000 ms; reject non-finite/negative/bool
   values with a plugin-authored `status: error` detail.
2. `watch_session` tool: add parameters `poll` (bool, default false),
   `poll_base_s` (number, default 15.0), `poll_jitter_s` (number, default
   15.0), `poll_stagnation_ms` (integer, default 1800000). Poll requires
   `watch_mode="opencode"` (reject with `watch_mode="herdr"`), and poll rejects
   `tree=True` and `loop_through_blocked=True` (plugin-authored error details).
   Non-poll argv and non-poll armed JSON keys must remain byte-identical to
   today (add `poll`, `poll_base_s`, `poll_jitter_s`, `poll_stagnation_ms` to
   the armed response ONLY when `poll` is true; when true, argv carries
   `--poll --poll-base-s <f> --poll-jitter-s <f> --poll-stagnation-ms <i>`
   after `--watch-id` and before `--until`). The armed `command` is the same
   `tools.py watch ...` background-terminal command (no new tool, no daemon,
   never herdr, never an LLM invocation); the poll process makes ONLY GET HTTP
   requests and zero POSTs.
3. Registry + dedup: poll arms write the SAME registry (`write_registry_entry`
   under `WATCHES_DIR`) with an additive `"mode": "poll"` field plus
   `poll_base_s`, `poll_jitter_s`, `poll_stagnation_ms`, `until`. Existing SSE
   arms gain an additive `"mode": "sse"` marker (or are treated as SSE when
   `mode` is absent/legacy). Shared rules:
   - Same default `watch_id` (`watch-<session_id>`) re-arm keeps existing
     takeover semantics: generation bump displaces the older waiter, which
     exits 2 as the `cancelled` non-event (existing `_displaced` contract).
   - Cross-mode dedup for DIFFERENT watch_ids on the same session_id: a shared
     helper (e.g. `_live_sibling_watch(session_id, watch_id, mode)`) scans
     `read_registry()` for a live (`pid_alive`) entry with the same
     `session_id`, a different `watch_id`, and a different mode (`"poll"` vs
     non-poll/legacy SSE). Called:
       * at poll arm time before writing its own entry (live SSE sibling →
         exit 2 `cancelled` non-event, no wake, no registry write);
       * at every poll tick before any wake (SSE sibling appeared later →
         suppress wake, exit 2 `cancelled` non-event);
       * once at SSE arm time in `_run_watch` after its arm write (live poll
         sibling → exit 2 `cancelled` non-event, no SSE wake).
   - Result: SSE watch + poll watch armed on the same session id produce at
     most one wake per transition (and in practice one live waiter), never
     two wakes.
4. Poll loop (GET-only, no LLM, no POST, never auto-answers — AF-7 intact):
   - Injectable seams so tests are deterministic with NO real sleeps:
     `_poll_monotonic()` (wraps `time.monotonic()`), `_poll_sleep(seconds)`
     (wraps `time.sleep`), `_poll_interval(base_s, jitter_s)` (uses
     `random.uniform(0, jitter_s)` → returns `base_s + uniform`), wall clock
     via existing `_now_ms()`. Tests monkeypatch these.
   - Deadline = `_poll_monotonic() + max(timeout_ms, 1) / 1000.0`. Every sleep
     is clamped to the remaining budget (`min(interval, max(0, deadline -
     _poll_monotonic()))`); expiry returns `(2, _timeout_result({}))`. Each
     loop iteration checks `_displaced(watch_id, generation)` first.
   - One poll = GET `/session/<id>` (via the existing session fetch semantics),
     ONE GET `/session` scan for descendants reusing `_resolve_tree_members` +
     `_active_children(sessions, members, parent_idle)` for the active child
     count, GET `/session/<id>/form`, GET `/session/<id>/permission` (reuse
     `_FORM_CHECK_ATTEMPTS` bounded retry discipline; unreadable list →
     `None`, never fabricated 0).
   - Fingerprint dict (flat keys, clamped scalar values only, no server free
     text): `outcome`, `time_busy`, `time_idle`, `time_updated`,
     `active_children`, `pending_forms`, `pending_permissions`. Unreadable
     session GET → degraded tick: no wake, no fingerprint change emitted, and
     reset the gate streak (never count unreadable as consecutive presence).
   - First poll runs immediately after arm (no initial sleep); subsequent polls
     sleep `_poll_interval(base_s, jitter_s)` clamped to deadline. Every
     interval is re-drawn in [base, base + jitter]; jitter is per watch.
   - Wake rules (strict priority, first match emits EXACTLY ONE line and
     returns):
     a. Terminal: `fingerprint.outcome` is in
        `session_state.TERMINAL_OUTCOMES` → status `done`, matched `done`,
        outcome = that value, exit 0.
     b. Gate: pending form count > 0 or pending permission count > 0 (form
        wins when both, AF-7 interactive gate outranks permission). Track the
        last gate signature `(gate_class, gate_id)` where `gate_id` is the
        first list item's `"id"` only when it is a bounded safe string (reuse
        existing id validation/`_safe_line`-style length cap; else None).
        Wake ONLY when the same gate signature is confirmed present on TWO
        CONSECUTIVE readable polls (streak >= 2): status `blocked`, matched
        `blocked`, form_confirmed True, `gate` = `"form"` | `"permission"`,
        `permission_id` = gate id only for permission gates, exit 0, zero
        POSTs, no auto-answer. A gate present on poll N and absent on poll
        N+1 resets the streak and emits NOTHING. Unreadable poll resets the
        streak.
     c. Stagnation: outcome null/non-terminal AND `time_busy` truthy AND
        `active_children == 0` AND `time_updated` numeric non-bool. When
        `time_updated` is unchanged across polls, remember `frozen_since_ms =
        _now_ms()` at the first poll observing the frozen condition; once
        `_now_ms() - frozen_since_ms > poll_stagnation_ms` (strictly greater)
        emit status `stale`, matched `stale`, outcome None, exit 2, carrying
        the existing additive `stale` object (`age_ms`, `threshold_ms`,
        `last_updated`, `source: "updated"`). Any change to `time_updated`, a
        non-busy state, a terminal outcome, or an active child resets
        `frozen_since_ms`. Never wake while unchanged/healthy.
     d. Otherwise: emit NOTHING (zero stdout lines, keep listening).
5. Payload: reuse `_build_payload` untouched for existing keys. In
   `_build_payload`, append `payload["poll"] = result["poll"]` LAST (after
   `catchup`/`catchup_reason`) only when present. `result["poll"]` object:
   `{"fingerprint": <7-key dict>, "reason": "terminal"|"gate"|"stagnation",
   "poll_count": <int>}` plus `"gate_id": <safe id or None>` when reason is
   `"gate"`. Wake lines stay single-line compact JSON (`separators=(",",":")`).
   All `detail`/`next_action` text is plugin-authored constants (never server
   text); `rearm`/`next_action` come from the existing status maps.
6. `run()` / `_run_core()` grow keyword args (`poll`, `poll_base_s`,
   `poll_jitter_s`, `poll_stagnation_ms`) and route `poll=True` to the poll
   loop while preserving the generation-guarded `_record_exit` wrapper and all
   existing SSE/replay/tree/stale/loop paths byte-for-byte when `poll=False`.
   No global refactor of watcher.py; additive mode only.
</hard_requirements>

<tasks>

<task type="tdd" tdd="true">
  <name>Task 1 (RED): deterministic falsifiable tests for the six acceptance criteria + params</name>
  <files>tests/test_poll_watch.py</files>
  <behavior>
    Create a new self-contained test module `tests/test_poll_watch.py` with a
    fake GET-only httpx client (records every method/path; configurable
    sequences per route; `posts` list must stay empty), a virtual clock fake
    (monkeypatch `watcher._poll_monotonic`, `watcher._poll_sleep`,
    `watcher._now_ms`, and `watcher._poll_interval`/`random.uniform` where
    needed; `_poll_sleep` advances the virtual clock and raises a test-local
    `BaseException` sentinel `_HorizonReached` once a test horizon is passed so
    runs terminate without real sleeps), and the existing `watches_dir`
    fixture. Monkeypatch `watcher._client.build_client` and (for tool tests)
    `tools._client.build_client` to return the fake; monkeypatch
    `watcher.pid_alive` for registry dedup tests. Use `raising=False` on
    monkeypatched attributes that do not exist yet so RED fails on behavior
    assertions rather than fixture errors. All fake GET seams must drive the
    real code path (`watcher.main([... "--poll" ...])` / `watcher.run`) —
    never test private helpers only.

    Tests (all six issue acceptance criteria + parameter/argv checks):
    1. `test_poll_gate_resolved_within_one_interval_zero_wake_lines`:
       permission list carries `{"id": "per_1"}` on poll 1, empty from poll 2
       on; drive past several jittered intervals without hitting the timeout
       budget (`_HorizonReached`); assert stdout is empty, zero POSTs, and no
       blocked wake ever emitted.
    2. `test_poll_gate_two_consecutive_polls_wakes_once_with_gate_id`:
       permission list carries `{"id": "per_1"}` on two consecutive readable
       polls → exactly ONE output line, exit 0, payload `status=="blocked"`,
       `gate=="permission"`, `permission_id=="per_1"`, `poll.reason=="gate"`,
       `poll.gate_id=="per_1"`, `form_confirmed is True`, zero POSTs, and the
       `poll.fingerprint` carries the 7 required keys
       (`outcome`, `time_busy`, `time_idle`, `time_updated`,
       `active_children`, `pending_forms`, `pending_permissions`). Add the form
       variant in the same test or a sibling test: pending form
       `{"id": "frm_1"}` on two consecutive polls → `gate=="form"`,
       `poll.gate_id=="frm_1"`, no `permission_id`, zero POSTs.
    3. `test_poll_unchanged_fingerprint_ten_minutes_zero_output`: virtual clock
       advances 600 s of polls with an identical session payload (stable
       fingerprint, busy false or stable busy without frozen threshold) and a
       30-min timeout budget; stop at the 10-minute horizon sentinel; assert
       stdout is empty and zero POSTs.
    4. `test_poll_stagnation_frozen_updated_busy_no_children_wakes_once`:
       session outcome null, `time.busy` set, `time.updated` frozen, no
       descendants; `--poll-stagnation-ms 60000`; virtual clock crosses 60 s →
       exactly ONE line, exit 2, `status=="stale"`, `poll.reason=="stagnation"`,
       `poll.fingerprint.time_updated` equals the frozen value, `rearm=="drop"`,
       plus additive `stale` object present. Companion negative assertions:
       before the threshold no output; an active child (descendant in the
       GET /session scan with parentID/time.busy/no time.idle) or busy false or
       a terminal outcome prevents the stagnation wake.
    5. `test_poll_argv_no_llm_get_only_and_jittered_interval`:
       `tools.watch_session({"session_id": "ses_a", "poll": True})` returns
       `status=="armed"`, `poll is True`, defaults `poll_base_s==15.0`,
       `poll_jitter_s==15.0`, `poll_stagnation_ms==1800000`, and `command`
       contains `--poll`, `--poll-base-s`, `--poll-jitter-s`,
       `--poll-stagnation-ms`, and contains no `herdr`/LLM invocation tokens
       (`opencode run`, `herdr`, `prompt`). Running the poll path with the fake
       client asserts every recorded request method is `"GET"` (zero POSTs);
       with deterministic `_poll_interval`/uniform fake, recorded sleep
       arguments are within `[base, base + jitter]` and the registry entry for
       the watch carries `mode=="poll"`, `poll_base_s`, `poll_jitter_s`,
       `poll_stagnation_ms` and the generation. Non-poll `watch_session`
       output keeps its existing key set (no poll keys added).
    6. `test_poll_and_sse_same_session_dedup_at_most_one_wake`:
       (a) pre-seed a live SSE registry entry for the same session_id with a
       DIFFERENT watch_id and alive pid → poll arm exits 2 with one
       `cancelled` non-event line, no blocked/done wake, zero POSTs, no
       registry entry overwritten; (b) pre-seed a live poll entry → an SSE
       arm (`watcher.main(["--session-id", ...])`) exits 2 `cancelled`
       non-event, no SSE wake; (c) same watch_id takeover: poll arm bumps the
       generation over an SSE entry and the displaced SSE path exits
       `cancelled`; (d) an SSE sibling appearing after poll arm (live entry
       written between ticks) makes the next poll tick exit `cancelled`
       non-event with no wake.
    7. `test_poll_param_validation_and_compatibility_rejections`:
       invalid base/jitter/stagnation (negative, NaN/inf, non-numeric, bool)
       → `status: error` with plugin-authored detail and no spawned command;
       `poll=True` with `watch_mode="herdr"`, `tree=True`, or
       `loop_through_blocked=True` → `status: error`; `--poll` with invalid CLI
       float/int values fails cleanly (non-zero or error result, no traceback
       artifact beyond argparse/error semantics).
    Run `python -m pytest tests/test_poll_watch.py -q` and paste the RED
    failure summary (tests fail because poll mode does not exist yet).
  </behavior>
  <action>
    Write the tests above in `tests/test_poll_watch.py`. Keep the fake client
    and clock helpers local to the module (mirror `_PGFakeClient` style from
    `tests/test_permission_gate.py` without importing it). Never use real
    sleeps or wall-clock waits; every loop termination is deadline, wake, or
    the `BaseException` horizon sentinel. Assert on `capsys` lines (single
    line compact JSON), exit codes, zero POSTs (`fake.posts == []`), registry
    contents, and recorded request methods/paths. Run the module and paste the
    RED summary into the final report.
  </action>
  <verify>
    <automated>python -m pytest tests/test_poll_watch.py -q</automated>
  </verify>
  <done>tests/test_poll_watch.py exists with deterministic fakes covering all six acceptance criteria plus params/argv/dedup; new tests fail (RED) against current code for missing poll mode; no existing test file broken.</done>
</task>

<task type="tdd">
  <name>Task 2 (GREEN): implement silent status-poll watchdog mode</name>
  <files>plugin/watcher.py, plugin/tools.py, plugin/schemas.py, plugin/README.md</files>
  <action>
    Implement additively in `plugin/watcher.py`:
    - Add constants `POLL_BASE_INTERVAL_S = 15.0`, `POLL_JITTER_S = 15.0`,
      `POLL_STAGNATION_MS = 1800000` near the timing constants with comments
      describing per-watch parameters (never global-only), GET-only, zero
      LLM/POST, and clamps.
    - Add seams `_poll_monotonic()`, `_poll_sleep(seconds)`,
      `_poll_interval(base_s, jitter_s)` (`base_s + random.uniform(0, jitter_s)`),
      and a bounded pending-list reader returning the list items or None after
      `_FORM_CHECK_ATTEMPTS` GET attempts (reuse the `_pending_form_state` /
      `_pending_permission_state` retry and payload parsing discipline).
    - Add `_live_sibling_watch(session_id, watch_id, mode)` scanning
      `read_registry()` for a live (`pid_alive`) entry with the same
      `session_id`, different `watch_id`, and different mode (`"poll"` vs
      non-poll/legacy). Return the entry or None; never raises. Add the
      additive `"mode": "sse"` field to the SSE arm registry write in
      `_run_watch` and one arm-time dedup check there (live poll sibling →
      return 2, `_mk_result("cancelled", None, ...)` non-event, no wake).
    - Add `_run_poll_watch(session_id, until, timeout_ms, watch_id=None,
      poll_base_s=..., poll_jitter_s=..., poll_stagnation_ms=...)`:
      validate watch_id/session id as today; fail fast on unknown session
      (one GET, 404 → exit 3 error, unreachable → exit 3 error); dedup arm
      check against live SSE sibling; write the registry entry with mode
      `"poll"`, generation, params, until, pid; capture generation into the
      `state` dict for `run()`'s `_record_exit`; implement the poll loop
      exactly per the hard requirements (deadline-clamped jittered sleeps,
      displacement check, per-tick dedup check, GET-only fingerprint read,
      priority terminal → two-consecutive-poll gate → stagnation → silent,
      timeout → `_timeout_result`, single wake result carrying the additive
      `poll` object plus existing `stale`/`gate`/`permission_id` fields as
      specified, plugin-authored detail strings only).
    - Wire `run()` / `_run_core()` keyword args (`poll=False`,
      `poll_base_s=POLL_BASE_INTERVAL_S`, `poll_jitter_s=POLL_JITTER_S`,
      `poll_stagnation_ms=POLL_STAGNATION_MS`) to route `poll=True` to
      `_run_poll_watch` while keeping `poll=False` paths byte-identical and
      keeping the generation-guarded exit record in `run()`.
    - In `_build_payload`, append `payload["poll"] = result["poll"]` LAST
      (after `catchup`/`catchup_reason`) only when `result.get("poll")` is not
      None; do not reorder or alter any existing key.
    - In `main()` argparse add `--poll` (store_true), `--poll-base-s` (float,
      default 15.0), `--poll-jitter-s` (float, default 15.0),
      `--poll-stagnation-ms` (int, default 1800000); pass them to `run()`.
    In `plugin/tools.py` `watch_session`: parse/validate `poll`,
    `poll_base_s`, `poll_jitter_s`, `poll_stagnation_ms` per the hard
    requirements (opencode-only; reject herdr/tree/loop_through_blocked with
    poll using plugin-authored details); when poll is true append
    `--poll`, `--poll-base-s`, `--poll-jitter-s`, `--poll-stagnation-ms` after
    `--watch-id` and before `--until`, and add the four additive keys to the
    armed JSON response plus a token-free GET-only note; when poll is false the
    argv and armed JSON stay byte-identical to today.
    In `plugin/schemas.py`: add the four parameters to the existing
    `watch_session` schema (descriptions covering defaults, clamps,
    opencode-only, GET-only/no-LLM, two-consecutive-poll gate rule, stagnation
    rule, SSE dedup). Do NOT add or remove a tool (14-tool list unchanged).
    In `plugin/README.md`: update the `watch_session` signature line and the
    watcher section with poll mode flags/defaults, fingerprint fields, wake
    rules, dedup, and the additive `poll` payload tail position (last, after
    `catchup_reason`); state the existing SSE default is unchanged.
    Run `python -m pytest tests/test_poll_watch.py -x -q` and paste the GREEN
    summary.
  </action>
  <verify>
    <automated>python -m pytest tests/test_poll_watch.py -x -q</automated>
  </verify>
  <done>All poll tests pass GREEN: transient gate zero wakes, two-consecutive-poll gate wakes once with gate id, unchanged fingerprint silent for ten virtual minutes, stagnation wakes once with status stale exit 2, poll argv GET-only/no-LLM with per-watch jittered interval, SSE+poll dedup at most one wake; non-poll behavior and existing contracts untouched.</done>
</task>

<task type="auto">
  <name>Task 3: full suite, README/STATE row, atomic commits (no push)</name>
  <files>.planning/STATE.md, .planning/quick/261216-062639-issue17-poll-watchdog/SUMMARY.md</files>
  <action>
    - Run the full suite `python -m pytest tests/ -x -q`; paste the summary
      line. Fix any regression before committing (especially
      `tests/test_schema_shape.py`, `tests/test_launch_session.py` watch arm
      assertions, `tests/test_registry.py`, `tests/test_permission_gate.py`,
      `tests/test_tree_watch.py`, `tests/test_watcher.py`). Never weaken an
      existing test to force green; keep non-poll contracts byte-identical.
    - Stage and commit the implementation with the exact message
      `feat(watcher): silent status-poll watchdog mode (#17)` including
      `plugin/watcher.py`, `plugin/tools.py`, `plugin/schemas.py`,
      `plugin/README.md`, `tests/test_poll_watch.py` (and any changed tests).
      Do NOT commit `.planning/config.json` or backups; do NOT push.
    - Write `.planning/quick/261216-062639-issue17-poll-watchdog/SUMMARY.md`
      with: task outcomes, RED evidence, GREEN evidence, full-suite summary
      line, files changed, implementation commit short SHA, poll defaults and
      clamps, dedup semantics, payload key position, deviations (if any).
    - Update `.planning/STATE.md` "Quick Tasks Completed" table with a row:
      id `261216-062639`, description
      `Issue #17: silent status-poll watchdog mode (GET-only, per-watch jittered interval, two-consecutive-poll gate confirm, stagnation wake, SSE dedup)`,
      date `2026-12-16`, commit = implementation commit short SHA, directory =
      `[261216-062639-issue17-poll-watchdog](./quick/261216-062639-issue17-poll-watchdog/)`.
    - Commit the planning artifacts with
      `docs(quick): record issue #17 poll watchdog task` including
      `.planning/STATE.md`, `.planning/quick/261216-062639-issue17-poll-watchdog/PLAN.md`,
      and `.../SUMMARY.md`. No push, no PR, no merge.
    - Final report must include: RED evidence, GREEN evidence, full-suite
      summary line, files changed, both commit SHAs, poll defaults/clamps,
      dedup rule, and any deviations.
  </action>
  <verify>
    <automated>python -m pytest tests/ -x -q</automated>
  </verify>
  <done>Full suite green with pasted summary; implementation commit created with exact required message; SUMMARY.md and STATE.md row written with commit SHA; planning commit created; no push/PR/merge performed.</done>
</task>

</tasks>

<acceptance_criteria>
- [ ] Permission/form gate auto-resolved within one poll interval → zero wake
      lines, zero POSTs (test 1).
- [ ] Form or permission gate present on two consecutive readable polls →
      exactly one blocked wake carrying the gate class and safe gate id;
      zero POSTs; form wins when both present (test 2).
- [ ] Ten virtual minutes with unchanged fingerprint → zero output, zero wake
      (test 3).
- [ ] Outcome null + time.updated frozen past the configurable threshold +
      busy still set + no active child → exactly one stagnation wake
      (`status: stale`, exit 2, additive `stale` + `poll` objects); suppressed
      when busy false, active child present, or terminal outcome (test 4).
- [ ] Poll process makes no LLM request and only GET requests: armed argv from
      `watch_session({poll:true})` carries `--poll` + params, no herdr/LLM
      tokens; fake client records zero POSTs; base/jitter are per-watch
      parameters persisted in the registry and every interval falls in
      [base, base + jitter] (test 5).
- [ ] SSE watch + poll watch armed on same session id → at most one wake per
      transition (cross-mode live-sibling dedup both directions + same-watch-id
      takeover displacement) (test 6).
- [ ] `watch_session` parameter validation and rejections (herdr, tree,
      loop_through_blocked, invalid numeric ranges) behave with plugin-authored
      error details (test 7).
- [ ] `_build_payload` appends `poll` LAST after `catchup_reason`; non-poll
      wakes and non-poll armed JSON stay byte-identical.
- [ ] New module RED → GREEN; full suite `python -m pytest tests/ -x -q` green
      with summary pasted.
- [ ] Commits on `issue17-poll-watchdog`:
      `feat(watcher): silent status-poll watchdog mode (#17)` +
      `docs(quick): record issue #17 poll watchdog task`; no push, no PR, no
      merge.
</acceptance_criteria>

<constraints>
- Work ONLY in `/root/workspace/hermes-opencode-bridge-wt-issue17`; never touch
  other worktrees or `~/.hermes/plugins/hermes-opencode-bridge`.
- TDD order: Task 1 RED first, then Task 2 GREEN; paste evidence both phases.
- Poll transport is GET-only (zero POSTs on every path), no LLM call, no
  resident daemon, no herdr launch path change; reuse the gateway
  background-terminal + notify-on-complete model via the existing `command`.
- Never auto-answer forms or permissions in poll mode (AF-7); gate wakes are
  informational (`blocked`) only.
- No global refactor of `watcher.py`; additive mode only. Existing SSE default
  behavior, argv, registry/cursor semantics, settle window, loop mode, tree
  mode, and payload key order must remain byte-identical when `poll` is not
  set.
- No server-derived text in payload fields (`detail`, `next_action`,
  `poll.gate_id` validated/bounded); reuse existing status maps and
  `_mk_result`/`_build_payload`.
- Tests must be deterministic with injectable fake clocks/clients — no real
  multi-second sleeps.
- Do not push, do not open a PR, do not merge. Do not commit
  `.planning/config.json` or backup files.
</constraints>
