---
phase: 10-watch-lifecycle-ops
reviewed: 2026-12-09T15:36:15Z
depth: standard
files_reviewed: 13
files_reviewed_list:
  - README.md
  - plugin/COVERAGE.md
  - plugin/README.md
  - plugin/__init__.py
  - plugin/schemas.py
  - plugin/tools.py
  - plugin/watcher.py
  - tests/conftest.py
  - tests/test_install.py
  - tests/test_permission_gate.py
  - tests/test_registry.py
  - tests/test_tree_watch.py
  - tests/test_watcher.py
findings:
  critical: 2
  warning: 5
  info: 5
  total: 12
  necessity: 1
status: issues_found
---

# Phase 10: Code Review Report

**Reviewed:** 2026-12-09T15:36:15Z
**Depth:** standard
**Files Reviewed:** 13
**Status:** issues_found

## Summary

Adversarial review of Phase 10 (watch lifecycle ops: registry + cursor persistence, cancel/list, tree coverage, arm-time sweep, stale liveness, GATE-01 permission gate, replay catch-up) at standard depth over the 13 files in scope. The offline suite was re-run during this review: **242 passed, 16 skipped in 13.7s**, matching the README/plugin-README gate claim exactly (258 collected). The structural contract work (ten-key payload ordering, additive tails, exit-code matrix, generation/displacement discipline, fail-closed matcher) is genuinely solid and well-tested.

Two BLOCKER-class defects were found, one of them empirically reproduced during review. The GATE-01 CLI subcommands `list-permission`/`answer-permission` are broken at the real `__main__` entry — every invocation exits 2 with an argparse "unrecognized arguments" error before any HTTP call (logbook lead E-28, confirmed against source **and** by running the shipped commands). Second, the permission gate escalates on permissions that are already resolved or transient — field-proven three times (logbook leads E-27/E-29) and mechanistically explained by `_permission_request_state` treating any 2xx dict as "pending" with no corroboration, plus fail-closed escalation on unreadable state. Five warnings cover state-dir write races, a cancel TOCTOU window that can SIGTERM an unrelated process, the auto-answer cap counting resolved gates against it, and a test that enshrines the E-28 bug shape.

The necessity rubric (`/root/.config/opencode/gsd-core/references/necessity-review.md`) was read and applied; one necessity finding (IN-03, phantom persisted field) is included with its repository evidence.

Logbook leads E-27/E-28/E-29 (`.planning/MAIN-COURANTE.md` ~640–690) were treated as leads: E-28 **confirmed** from source and by execution; E-27/E-29 **confirmed as observed behavior** with the most probable in-source mechanism identified (offline-proof limits stated on the finding).

## Critical Issues

### CR-01: GATE-01 CLI subcommands (`answer-permission`, `list-permissions`) fail at the real `__main__` dispatch — every invocation exits 2 (E-28, confirmed)

**File:** `plugin/tools.py:1829` and `plugin/tools.py:1911` (defect), `plugin/tools.py:1950-1956` (dispatch site)
**Issue:** The `__main__` dispatch calls `sys.exit(_answer_permission_main())` / `sys.exit(_list_permissions_main())` with **no argv**. Both mains default `argv=None` and call `parser.parse_args(argv)` (`plugin/tools.py:1829`, `plugin/tools.py:1911`), so argparse reads `sys.argv[1:]` — which **still contains the subcommand token** (`answer-permission` / `list-permissions`). Argparse rejects it as an unrecognized positional and exits 2 with a usage error before the id validation, the check-before-answer GET, or any HTTP traffic. The `watch` path avoids this because `_watch_main` explicitly passes `sys.argv[2:]`; the two GATE-01 paths were never given the same treatment. Reproduced during review against the repo tree:

```
$ .venv/bin/python plugin/tools.py list-permissions --session-id ses_x
list-permissions: error: unrecognized arguments: list-permissions   (exit 2)
$ .venv/bin/python plugin/tools.py answer-permission --session-id ses_x --request-id per_1 --decision once
answer-permission: error: unrecognized arguments: answer-permission (exit 2)
```

Every escalation wake produced by the watcher steers the pilot to exactly these commands (`_NEXT_ACTION_PERMISSION_ESCALATION`, `plugin/watcher.py:257`; plugin/README.md:174, 182; COVERAGE.md:21) — the shipped remediation path for every non-safe permission is dead on arrival. Function-level tests pass because they pass explicit argv lists, so the real entry is never exercised (exactly the E-28 diagnosis).
**Fix:**
```python
# plugin/tools.py:1950-1956 — slice the subcommand off at the dispatch site:
if __name__ == "__main__" and len(sys.argv) > 1:
    if sys.argv[1] == "watch":
        sys.exit(_watch_main())
    elif sys.argv[1] == "answer-permission":
        sys.exit(_answer_permission_main(sys.argv[2:]))
    elif sys.argv[1] == "list-permissions":
        sys.exit(_list_permissions_main(sys.argv[2:]))
```
(or, equivalently, `parser.parse_args(sys.argv[2:] if argv is None else argv)` inside both mains). Add a subprocess-level CLI test (`python plugin/tools.py list-permissions --session-id ses_x` → exit code 0 + one JSON line) so the real entry is covered — the phase-10 gate criterion proposed in the logbook ("each wake-documented command is executed as written and returns 0").

### CR-02: Permission gate escalates on already-resolved / transient permissions — repeated spurious blocked wakes (E-27/E-29 field evidence)

**File:** `plugin/watcher.py:963-979` (`_permission_request_state`), `plugin/watcher.py:1026-1067` (`_handle_permission_gate`), `plugin/watcher.py:1739-1771` (escalation wake)
**Issue:** The gate's entire notion of "still pending" is one immediate GET on the single-request route, and that read cannot distinguish a live request from a stored resolved one:
1. `plugin/watcher.py:967-969` — **any 2xx dict body is unconditionally `("pending", body)`**. A request that OpenCode resolved moments ago but still serves as a 200 object is indistinguishable from a live pending request; the body's own state fields are never inspected and the pending LIST routes are never consulted.
2. `plugin/watcher.py:1052-1054` — `unknown` (two failed reads) escalates immediately, fail-closed, with no grace re-read.
3. On the escalation path (`plugin/watcher.py:1757-1771`) the wake is emitted from that single read with no re-verification — although the arm-time sweep exists, **there is no sweep at wake time** (the E-29 proposed fix).

Field evidence matches: E-27 — a tree watch woke immediately on `permission.asked` for a child that was **already terminal**, with the arm-time sweep showing 0 pending permissions; E-29 — **three consecutive** escalation wakes (`per_25b12124…`, `per_25b133d3…`, `per_25b19bac…`) where an immediate re-check showed `/permission/request` `[]` **and** `/session/<id>/permission` `[]`. Consequence in the field: the pilot disabled the SSE watch entirely ("Le `watch` redevient utilisable quand le correctif E-29 sera livré") — the feature's primary real-world path is unusable as shipped. One provable-from-source contributor for the tree case: on a **cold cursor** the replay catch-up is skipped (`plugin/watcher.py`, replay gating requires `last_seq>0 or last_created>0`), so any events the server itself re-delivers on stream connect are dispatched with nothing to dedup them — the cursor skip guard only defends a *re-arm*. Offline caveat: whether the single-request route answers 200-with-stored-body or the state GET fails transiently cannot be distinguished without the live server; both sub-mechanisms route through the same defect above.
**Fix:** corroborate before escalating: on a `pending`/`unknown` state, re-read the pending list (`GET /session/<sid>/permission`, and/or the global `GET /permission/request`) and treat "id absent from a confirmed-empty list" as resolved (E-29's proposed fix); optionally add one bounded grace re-read (e.g. one short-delay second state check) before emitting the escalation wake. State the degraded case honestly (`auto_answered: false`) only when the corroboration itself fails. Add the acceptance tests from the logbook: "a `permission.asked` already resolved at wake time produces no wake"; "arming a tree watch whose child has a recent permission produces no wake".

## Warnings

### WR-01: Registry/cursor read-modify-write has no file lock — concurrent writers can silently lose entries and spuriously kill a live watch

**File:** `plugin/watcher.py:367-400` (`write_registry_entry`, `update_registry_entry`; same pattern in `write_cursor` and `_record_exit`)
**Issue:** Every registry mutation is read → merge in memory → `_atomic_write_json` with **no inter-process lock**. `_atomic_write_json` (`plugin/watcher.py:332-349`) guarantees a parseable file, not lost-update safety: two concurrent writers each read the pre-merge registry and the second `os.replace` erases the first writer's entry. A lost arm write makes the stored entry **absent**, and `_displaced` (`plugin/watcher.py:430-432`) treats an absent entry as displaced — so the live waiter spuriously exits 2 as a labeled `cancelled` non-event, silently dropping an armed watch. A lost `_record_exit` similarly erases a real exit status. The codebase already has the correct pattern (`fcntl` lock with double-check in `tools._ensure_bridge_workspace`); the state dir should use it too.
**Fix:** Wrap registry/cursor read-modify-write in an `fcntl.flock` on a lock file under the watches dir (same double-check pattern as the bridge workspace ensure), or serialize all registry writes through a single helper that takes the lock.

### WR-02: `cancel_watch` can mark a *newer* arm's registry entry cancelled

**File:** `plugin/tools.py:770-784`
**Issue:** `cancel_watch` reads the entry (`plugin/tools.py:770-771`), then unconditionally merges `status: "cancelled"` via `update_registry_entry` (`plugin/tools.py:780-784`) with no generation check between read and write. If a re-arm of the same `watch_id` lands in that window (its `write_registry_entry` bumps generation and rewrites status `armed`), the cancel mark is then merged **onto the fresh arm's entry** — the new, live waiter observes `status == "cancelled"` at its same generation on the next displacement check (`plugin/watcher.py:439`) and exits as a non-event. The mark-before-signal design is correct for the pid being cancelled; the window just needs a generation guard.
**Fix:** Capture `generation` with the entry read and only apply the cancelled merge when the stored generation still matches (re-read inside the update); otherwise return `not_found`/`already_superseded`. Combined with WR-01's lock this becomes airtight.

### WR-03: `cancel_watch` probe-then-SIGTERM is a TOCTOU window — a recycled pid can receive the SIGTERM

**File:** `plugin/tools.py:785-794`
**Issue:** The liveness probe (`pid_alive`, `plugin/tools.py:787`) and the signal (`os.kill(pid, SIGTERM)`, `plugin/tools.py:791`) are two separate steps; between them the waiter can exit and the OS can recycle the pid to an unrelated process, which then receives the SIGTERM. The stated prohibition ("a recycled pid must never receive a signal", plugin/README.md:34, 180) is only probabilistically met — the probe shrinks the window but does not close it.
**Fix:** Before signalling, verify identity, not just liveness: read `/proc/<pid>/cmdline` and require it to match the watcher invocation (`.../tools.py watch --session-id <id> --watch-id <watch_id>...`) before sending SIGTERM; bail with `alive: true, signalled: false, note: identity-mismatch` otherwise. (Signal-then-verify identities at registry-write time is a second layer worth recording.)

### WR-04: Auto-answer cap counts *resolved/skipped* gates — five transient permissions permanently disable auto-answer for the arc

**File:** `plugin/watcher.py:1041-1049`
**Issue:** In `_handle_permission_gate` the cap check (`len(answered) >= _PERMISSION_MAX_AUTO_ANSWERS`, line 1043) runs **before** the state check, and the `resolved → skip` path **adds the id to `answered`** (line 1049). `answered` therefore conflates "answered" with "handled". Five permission.asked events in one arc that were all already resolved — a realistic count given the field-proven transients (E-29: three in quick succession on one session) — exhaust the cap, after which a genuine safe pending request escalates instead of being auto-answered. The cap's purpose (bound auto-answers, T-10-33) is undermined by counting never-answered gates against it.
**Fix:** Keep two sets: `answered` (actual `once` POSTs issued, capped at 5) and `seen` (handled ids, dedup only, uncapped). Move the cap check after the state check, or check `len(actual_answered)`.

### WR-05: Dispatch test enshrines the broken E-28 call shape — static source-text assertion cannot fail on the real defect

**File:** `tests/test_permission_gate.py:689-696`
**Issue:** `test_cli_dispatch_includes_permission_subcommands` asserts that `tools.py` source **contains the substrings** `"_answer_permission_main()"` and `"_list_permissions_main()"` — i.e. it pins the exact argument-less call that constitutes CR-01 as the *expected* shape, and can never detect the dispatch bug (it passed while every real invocation failed). There is no subprocess-level CLI test anywhere in the suite, which is precisely why E-28 shipped through a green gate.
**Fix:** Replace with a subprocess test (see CR-01's fix): run `sys.executable plugin/tools.py list-permissions --session-id <id>` (and `answer-permission`) against a fake/pending-free service, assert exit 0 and one parseable JSON line, and drop the source-text assertions (or invert them to assert the corrected `sys.argv[2:]` dispatch).

## Info

### IN-01: In-stream escalation wake hardcodes `auto_answered: False`, erasing an earlier same-arc auto-answer

**File:** `plugin/watcher.py:1766-1770`
**Issue:** The escalation wake sets `_res["auto_answered"] = False` unconditionally, while `perm_state["auto_answered"]` may already be `"once"` from a safe gate auto-answered earlier in the same arc (the done-wake path correctly consults it via `_attach_perm_gate`, `plugin/watcher.py:1070-1082`). The wake therefore loses the audit trail of the earlier answer.
**Fix:** Use `perm_state.get("auto_answered", False)` at `plugin/watcher.py:1767` (or call `_attach_perm_gate` on the escalation result).

### IN-02: `_validate_request_id` error message overstates the accepted format

**File:** `plugin/tools.py:62-68`
**Issue:** The regex `^per[A-Za-z0-9_-]*$` accepts the bare prefix (`per`, `per-`), but the error text says "expected per_<id>" — a cosmetic mismatch that can send a caller chasing a format that was actually accepted.
**Fix:** Reword to "expected an id starting with `per`".

### IN-03: Phantom persisted field — `cursor["types"]` is written and defaulted but never read (necessity: generality without instantiation)

**File:** `plugin/watcher.py:1668` (write), `plugin/watcher.py:501` (default)
**Category:** necessity
**Issue:** Every arm persists `cursor["types"] = sorted(until)` and the cold-start default carries `types: []`, but **no code path ever reads the field** — `grep -n '"types"' plugin/watcher.py` shows only the two writes/defaults plus the unrelated SSE `("types", t)` query params (line 1270); tests only assert it is echoed. It is state persisted for a consumer that does not exist, and it is also semantically misleading: it stores *until statuses* (`done`, `blocked`), not the SSE event types the name suggests.
**Fix:** Either drop the field from the cursor payload (and its test assertions) or rename it `until` to match its content; if a future resume path needs it, add the consumer in the same change.

### IN-04: Direct CLI entry never validates `--until` values — an invalid status silently burns the full timeout budget

**File:** `plugin/watcher.py:2246-2267` (`main` argparse), and `run()` (no membership guard)
**Issue:** `tools.watch_session` validates `until` against `_WATCH_STATUSES`, but the CLI entry (`main`) accepts any comma-split string (argparse has no `choices`, default `"done,blocked"`), and `run()` only validates `stale_after_ms`. A typo like `--until don,blocked` arms, matches nothing, and exits 2 after the full `timeout_ms` as an ordinary timeout — indistinguishable from a genuine wait.
**Fix:** Validate in `run()` (single choke point both entries share): any value outside `_WATCH_STATUSES` → exit 3 with an error payload naming the offending status.

### IN-05: `test_install.py` asserts registration by fragile indices and never asserts `pilot_workflow`

**File:** `tests/test_install.py:20-72`
**Issue:** The test asserts `calls[0..4, 6..10]` by position, skips index 5 (`launch_session`), and never asserts `calls[11]` (`pilot_workflow`) — the 12-tool contract is held together only by the bare `len(calls) == 12` (line 37). Any reordering of `__init__.py` registration breaks the test with a confusing off-by-one, while a swapped handler could still pass at index 11.
**Fix:** Assert by name against a single collected list: `names = [c["name"] for c in calls]; assert names == [ ...12 expected in order... ]` and separately assert every handler is callable.

---

_Reviewed: 2026-12-09T15:36:15Z_
_Reviewer: the agent (gsd-code-reviewer)_
_Depth: standard_
