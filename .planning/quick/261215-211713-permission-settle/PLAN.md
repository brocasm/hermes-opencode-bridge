---
phase: quick
plan: 261215-211713-permission-settle
type: execute
wave: 1
depends_on: []
files_modified:
  - plugin/watcher.py
  - plugin/README.md
  - tests/conftest.py
  - tests/test_permission_gate.py
  - .planning/STATE.md
---

# Quick Task: Permission settle window before wake (Gitea issue #8)

<objective>
Eliminate false/transient blocked permission wakes by adding a bounded settle
window (`PERMISSION_SETTLE_S`, default 5.0 s) before any permission escalation
wake: sleep (bounded by the watch monotonic deadline and displacement), then
re-corroborate pending permission AND pending forms.

- Gate gone (permission corroboration `empty` + form check confirmed empty):
  NO wake, advance cursor, return None (keep listening).
- Gate still present (`present`) or form confirmed pending: wake once as today
  (permission escalation / blocked form path respectively).
- Unconfirmed (permission or form check unreadable/unconfirmed): fail-closed
  blocked wake as today, zero POSTs.
- Deadline passes mid-settle: timeout semantics (exit 2, `status: timeout`),
  never a blocked wake past deadline.
- Displacement mid-settle: `cancelled` non-event (exit 2), matching existing
  semantics.

Purpose: close the TOCTOU window between corroboration and wake, and the
one-route-unreadable fail-closed escalation on a gate that is already gone.
Output: working settle re-check in in-stream `_dispatch` and arm-time sweep
escalation paths, RED→GREEN tests, full suite green, committed.
</objective>

<context>
- Repo worktree: `/root/workspace/hermes-opencode-bridge-wt-issue8-settle`
  (branch `fix/issue8-permission-settle`). Do NOT touch
  `/root/workspace/hermes-opencode-bridge` or `~/.hermes/plugins/hermes-opencode-bridge`.
- Key code: `plugin/watcher.py`
  - Permission constants/timing around `SSE_READ_TIMEOUT_S` (~line 136).
  - `_pending_list_carries_request` (~1334), `_corroborate_permission_pending`
    (~1365, returns `"present"|"empty"|"unconfirmed"`, GET-only, never raises).
  - `_pending_form_state` (~1556, returns `(has_form, confirmed)`).
  - `_handle_permission_gate` (~1447), `_permission_event_request` (~1428),
    `_answer_permission_once` (~1403), `_attach_perm_gate` (~1498).
  - `_run_watch` (~2009): `deadline = time.monotonic() + max(timeout_ms, 1)/1000.0`
    (~2077); `_displaced(watch_id, generation)` (~452); `_dispatch(ev)` (~2138)
    with `permission.asked` branch (~2182-2274): pre-arm branch (~2201-2214),
    gate engine (~2216-2227), initial fast-path corroboration (~2245-2253),
    escalation wake + cursor advance (~2254-2274).
  - Arm-time tree sweep permission handoff (~2373-2455): initial escalation
    corroboration (~2389-2406), escalation wake (~2407-2420), re-sweep
    remaining-gate escalation wake (~2427-2450).
  - `_timeout_result(arc)` (exit 2 timeout), `_arc_result(result, arc)`,
    cancelled result shape: `_mk_result("cancelled", None, "watch cancelled or replaced (no action)")`
    wrapped by `_arc_result(..., arc)` (see ~2567-2569, ~2600-2602).
  - `replay_batch` loop (~2349-2352) returns `_dispatch` tuples directly; SSE
    loop calls `_dispatch` (~2591), returns tuple if not None.
- Tests: `tests/test_permission_gate.py` (self-contained `_PGFakeClient` +
  `_pg_mock`, helpers `_pg_permission_frame`, `_pg_done_frame`,
  `_pg_tree_sessions`, `permission_policy`, `watches_dir`; contract assertions
  use `_one_line(capsys)` and fixed key order). `tests/conftest.py` has
  `watches_dir` fixture and inserts repo `plugin/` first on sys.path.
</context>

<hard_requirements>
1. Module constant `PERMISSION_SETTLE_S = 5.0` (seconds) in `plugin/watcher.py`,
   env-overridable via `HERMES_PERMISSION_SETTLE_S` (non-negative float; invalid
   or unset falls back to the constant). Add a helper `_permission_settle_s()`
   reading the env at call time so tests can monkeypatch the constant. Document
   the knob in `plugin/README.md` config/watcher section and in the constant's
   comment.
2. In the `permission.asked` dispatch escalation path: after the existing
   gate-engine / initial fast-path corroboration and BEFORE emitting the blocked
   permission wake, sleep `PERMISSION_SETTLE_S` bounded by the watch monotonic
   deadline (`min(settle, max(0, deadline - time.monotonic()))`; never sleep past
   deadline), then RE-corroborate via `_corroborate_permission_pending` (only
   the frame's own `request.get("id")`; never the sticky `perm_state` id).
   - `empty` (and form confirmed empty): advance cursor, clear sticky
     `perm_state["permission_id"] = None`, NO wake, return `None`.
   - `present`: wake blocked permission as today (own rid, cursor advanced).
   - `unconfirmed`: fail-closed blocked wake as today, zero POSTs.
   - deadline reached mid-settle: return `(2, _timeout_result(arc))` (status
     timeout) — never a blocked wake past deadline.
   - displaced mid-settle (`_displaced(watch_id, generation)`): return
     `(2, _arc_result(_mk_result("cancelled", None, "watch cancelled or replaced (no action)"), arc))`.
3. Pre-arm interaction: exactly ONE settle re-check before any permission wake
   regardless of `pre_arm_present`; the initial fast-path corroboration stays
   as-is (an initial confirmed-empty fast path may still suppress immediately
   without settling). Freeze existing fallback invariants:
   - Safe-class auto-answer unchanged (settle applies to ESCALATION wake only;
     `auto_answered`/`skip` returns unchanged).
   - AF-7: never auto-answer forms; form wake never POSTs.
   - Zero POSTs on every escalation / settle path (GET-only).
   - Cursor advance semantics preserved (suppressed frame advances cursor;
     wake path advances cursor as today).
   - WAKE-07/WR-01.04/CR-01: corroborate ONLY the frame's own rid; malformed
     frame (no rid) escalates fail-closed as today (no sticky-id fallback, no
     `permission_id` published).
4. Forms: during the settle re-check also read `_pending_form_state`:
   - form confirmed pending (`(True, True)`) → wake blocked form path
     (`status: blocked`, `form_confirmed: True`, `gate: "form"`, no
     `permission_id`, no auto-answer, zero POSTs, cursor advanced).
   - form check unconfirmed (`(False, False)`) → fail-closed blocked wake
     (blocked, exit 0, zero POSTs) — never suppress on unreadable.
   - `form.created` dispatch itself stays lag-free (wakes immediately as today).
5. Apply the same settle re-check helper (same semantics) to the arm-time tree
   sweep permission escalation wake(s): the `outcome == "escalate"` path and
   the re-sweep remaining-permission escalation wake. Deadline expiry there
   returns `(2, _timeout_result(arc))`; displacement returns the cancelled
   non-event; empty suppresses the wake (existing re-sweep-once flow / fall
   through to root check); form pending → blocked form wake (`gate: "form"`,
   `form_confirmed: True`, five-key `tree.sweep` shape preserved); unconfirmed →
   fail-closed blocked permission wake as today.
</hard_requirements>

<tasks>

<task type="tdd" tdd="true">
  <name>Task 1 (RED): settle-window tests + deterministic test seams</name>
  <files>tests/test_permission_gate.py, tests/conftest.py</files>
  <behavior>
    Add RED tests first (they must fail because no settle exists yet), using
    deterministic fake seams — no real multi-second sleeps:
    1. Gate resolves during settle (present on initial corroborate read,
       empty on the settle re-check): NO blocked wake (run ends timeout),
       cursor advanced past the frame, zero POSTs; follow-up done frame wakes
       done with no gate tail.
    2. Gate still present after settle: exactly ONE blocked permission wake
       naming the frame's own rid (`permission_id`), zero POSTs, cursor
       advanced.
    3. Gate present at t0 but form pending at settle re-check: blocked wake
       form path (`status: blocked`, `gate: "form"`, `form_confirmed: True`,
       no `permission_id`, zero POSTs).
    4. Unconfirmed at settle re-check (both pending-list routes raise, or one
       route unreadable): escalates blocked (fail-closed), zero POSTs, exit 0.
    5. Deadline expires during settle (timeout budget shorter than settle
       window): no blocked wake past deadline; exit 2, `status: timeout`
       (timeout semantics preserved).
    6. Displacement during settle: exit 2, `status: cancelled`, no blocked
       wake (existing cancelled non-event shape).
  </behavior>
  <action>
    In `tests/test_permission_gate.py`:
    - Extend `_PGFakeClient` minimally with read-count/sequence seams so a
      route can return present on early reads and empty/pending on later reads:
      e.g. `permission_list_after_reads` (per-session list stops carrying id
      after N reads) and `forms_after_reads` (form endpoint returns items only
      after N reads). Keep existing defaults byte-compatible with all current
      tests. Alternatively use a test-local subclass or state mutation but do
      not add shared-fixture coupling.
    - Add the six tests above (names descriptive, e.g.
      `test_settle_gate_resolves_during_window_no_wake_cursor_advances`,
      `test_settle_still_present_wakes_once_with_own_rid`,
      `test_settle_form_pending_wakes_blocked_form_path`,
      `test_settle_unconfirmed_escalates_fail_closed_zero_posts`,
      `test_settle_deadline_expires_mid_window_no_blocked_wake`,
      `test_settle_displaced_mid_window_cancelled_no_blocked_wake`). Use small
      settle values (monkeypatch `watcher.PERMISSION_SETTLE_S`, e.g. 0.05)
      and short `--timeout-ms` for the deadline test; prefer fake-clock or
      state-change-on-second-read seams over wall-clock races. Assert zero
      POSTs (`fake.posts == []`) on every escalation/form/unconfirmed test,
      and payload key shape via `_one_line`.
    - In `tests/conftest.py`, add an autouse fixture that, when `watcher` is
      importable, monkeypatches `watcher.PERMISSION_SETTLE_S` to a negligible
      value (e.g. `0.0`) and removes `HERMES_PERMISSION_SETTLE_S` from env
      (`raising=False` for the constant so pre-GREEN collection still works).
      This keeps EVERY existing test's timeout budget unaffected by the new
      default 5 s settle. New tests override the constant explicitly.
    - Run `python -m pytest tests/test_permission_gate.py -q` and paste the
      RED failure summary (new settle tests failing; existing tests not
      newly broken for unrelated reasons) into the final report.
  </action>
  <verify>
    <automated>python -m pytest tests/test_permission_gate.py -q</automated>
  </verify>
  <done>New settle tests exist and fail (RED evidence captured); existing permission-gate tests still pass or fail only on the missing settle implementation.</done>
</task>

<task type="tdd">
  <name>Task 2 (GREEN): implement bounded settle re-check in watcher</name>
  <files>plugin/watcher.py, plugin/README.md</files>
  <action>
    Implement in `plugin/watcher.py`:
    - Add `PERMISSION_SETTLE_S = 5.0` near the timing constants with a comment
      documenting the settle window and `HERMES_PERMISSION_SETTLE_S` override;
      add `_permission_settle_s()` parsing a non-negative finite float from the
      env (invalid/unset → `PERMISSION_SETTLE_S`).
    - Add one shared helper (e.g. `_settle_and_recheck_permission(client,
      session_id, request_id, deadline, watch_id, generation)`) that:
      sleeps `min(max(0.0, _permission_settle_s()), max(0.0, deadline - time.monotonic()))`
      when > 0; then checks deadline first (`time.monotonic() >= deadline` →
      `"timeout"`) and displacement (`_displaced(watch_id, generation)` →
      `"cancelled"`); then calls `_corroborate_permission_pending` for the
      frame's own rid and `_pending_form_state(client, session_id)`; returns a
      simple state string: `"empty"` only when permission corroboration is
      `"empty"` AND form check is confirmed empty; `"form"` when form confirmed
      pending; `"present"` when permission corroboration present; `"unconfirmed"`
      when permission corroboration unconfirmed (including invalid/None rid);
      `"form_unconfirmed"` when permission empty but form check unconfirmed.
      READ-ONLY: never POSTs, never raises; no more than existing attempt counts.
    - In `_dispatch` `permission.asked` escalation path: keep pre-arm branch,
      gate engine, initial fast-path corroboration, auto-answered/skip returns,
      and cursor semantics intact. Before the blocked permission wake return
      (~line 2254), run the settle helper EXACTLY ONCE (including when
      `pre_arm_present` is true):
      * `"timeout"` → `return 2, _timeout_result(arc)`
      * `"cancelled"` → `return 2, _arc_result(_mk_result("cancelled", None,
        "watch cancelled or replaced (no action)"), arc)`
      * `"empty"` → `perm_state["permission_id"] = None`, advance cursor +
        write_cursor, `return None` (no wake, keep listening)
      * `"form"` → advance cursor + write_cursor, set
        `tree_state["fired_session_id"]` when tree_state is not None, build
        blocked result with `form_confirmed=True`, `gate="form"` (no
        `permission_id`, no auto-answered, zero POSTs), return `0, _arc_result(_res, arc)`
      * `"present"`, `"unconfirmed"`, `"form_unconfirmed"` → fall through to
        the existing blocked permission escalation wake (fail-closed, zero
        POSTs, frame's own rid or omitted when malformed).
      Do NOT settle on `auto_answered`/`skip` paths (safe-class auto-answer
      unchanged). Never corroborate the sticky id (CR-01/WR-01.04/WAKE-07).
    - Arm-time tree sweep permission paths (~2373-2455): reuse the same helper
      before the initial escalation wake and before the re-sweep
      remaining-permission escalation wake. Preserve existing suppression /
      re-sweep-once flow and five-key `tree.sweep` shape; handle timeout /
      cancelled / form / empty / present / unconfirmed with the same semantics
      (form wake carries `gate="form"`, `form_confirmed=True`; zero POSTs).
    - Update `plugin/README.md` (watcher/config section) documenting
      `PERMISSION_SETTLE_S` (default 5.0 s) and `HERMES_PERMISSION_SETTLE_S`.
    - Run `python -m pytest tests/test_permission_gate.py -x -q` and paste the
      GREEN summary.
  </action>
  <verify>
    <automated>python -m pytest tests/test_permission_gate.py -x -q</automated>
  </verify>
  <done>All permission-gate tests including the six settle tests pass; zero POST assertions hold; existing contracts (safe-class auto-answer, AF-7, fail-closed, CR-01/WR-01.04, WAKE-07) remain green.</done>
</task>

<task type="auto">
  <name>Task 3: full suite, STATE row, atomic commit</name>
  <files>.planning/STATE.md</files>
  <action>
    - Run the full suite: `python -m pytest tests/ -x -q`; paste the summary
      line. Fix any regression before committing (no push, no PR).
    - Stage and commit the implementation with the exact message:
      `fix(watcher): settle permission gates before wake (#8)`
      (include `plugin/watcher.py`, `plugin/README.md`, `tests/conftest.py`,
      `tests/test_permission_gate.py`; do NOT push).
    - Update `.planning/STATE.md` "Quick Tasks Completed" table with a row:
      id `261215-211713`, description
      `Fix issue #8: permission settle window before wake (5s default, bounded by deadline; re-corroborate permission+forms)`,
      date `2026-12-15`, commit = the fix commit short SHA, directory =
      `[261215-211713-permission-settle](./quick/261215-211713-permission-settle/)`.
    - Commit the planning artifacts/STATE row separately (e.g.
      `docs(quick): record issue #8 permission settle task`) including
      `.planning/STATE.md` and `.planning/quick/261215-211713-permission-settle/PLAN.md`.
    - Final report must include: RED evidence, GREEN evidence, full-suite
      summary line, files changed, both commit SHAs (fix SHA prominently),
      `PERMISSION_SETTLE_S` value chosen and why (5.0 s per PO default; env
      override for tuning), deviations (if any).
  </action>
  <verify>
    <automated>python -m pytest tests/ -x -q</automated>
  </verify>
  <done>Full suite green and summary pasted; fix commit created with required message; STATE.md row added with fix SHA; no push/PR performed.</done>
</task>

</tasks>

<acceptance_criteria>
- [ ] `PERMISSION_SETTLE_S = 5.0` exists in `plugin/watcher.py`, env-overridable
      via `HERMES_PERMISSION_SETTLE_S`, documented (constant + README).
- [ ] Settle re-check runs exactly once before every permission escalation wake
      (in-stream `_dispatch` regardless of `pre_arm_present`, plus arm-time
      sweep paths), bounded by the monotonic deadline and displacement-aware.
- [ ] Gate gone + form confirmed empty ⇒ no wake, cursor advanced, keeps
      listening (`return None`).
- [ ] Gate still present ⇒ exactly one blocked permission wake with frame's own
      rid, zero POSTs.
- [ ] Form pending at settle ⇒ blocked form wake (`gate: "form"`,
      `form_confirmed: True`), zero POSTs.
- [ ] Unconfirmed permission or form check at settle ⇒ fail-closed blocked
      wake, zero POSTs (never suppress on unreadable).
- [ ] Deadline expiry mid-settle ⇒ timeout (exit 2) not blocked wake;
      displacement mid-settle ⇒ cancelled (exit 2) non-event.
- [ ] Safe-class auto-answer, AF-7, CR-01/WR-01.04/WAKE-07 cursor/sticky-id
      invariants, `form.created` immediate wake all preserved.
- [ ] Six new tests RED→GREEN; full suite `python -m pytest tests/ -x -q`
      green with summary pasted.
- [ ] Fix commit on `fix/issue8-permission-settle` with message
      `fix(watcher): settle permission gates before wake (#8)`; no push/PR;
      `.planning/STATE.md` quick-tasks row updated with SHA.
</acceptance_criteria>

<constraints>
- Work only in `/root/workspace/hermes-opencode-bridge-wt-issue8-settle`; never
  touch `/root/workspace/hermes-opencode-bridge` or `~/.hermes/plugins/hermes-opencode-bridge`.
- TDD order: RED tests first, then implementation; paste evidence both phases.
- GET-only on escalation/settle paths: zero POSTs (never auto-answer forms;
  never blind-POST). Fail-closed on unreadable.
- Do not alter the D-04 contractual key order; new behavior must not add gate
  tails to wakes without gate involvement.
- Do not push, do not open a PR.
- Existing suite timeouts must stay fast: conftest autouse fixture pins
  `PERMISSION_SETTLE_S` negligible for existing tests; new tests control it
  explicitly.
</constraints>
