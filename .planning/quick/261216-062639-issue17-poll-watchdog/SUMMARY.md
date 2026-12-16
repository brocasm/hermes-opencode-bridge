---
phase: quick
plan: 261216-062639-issue17-poll-watchdog
subsystem: watcher
tags: [issue-17, poll-watchdog, watch_session, sse, opencode-wake]

requires:
  - phase: v1.1
    provides: watch_session SSE waiter + registry + wake payload contract
provides:
  - "issue #17: silent GET-only status-poll watchdog mode on watch_session (poll=true)"
  - "cross-mode dedup via registry mode markers (poll/sse) — no double wake"
  - "additive poll tail on every poll wake; schema + README documentation"
affects: [watch_session tool contract, watcher CLI, gateway wake path]

tech-stack:
  added: []
  patterns:
    - "per-watch parameters stored in the registry entry, never shared mutable state"
    - "additive tail keys appended last — non-poll payloads stay byte-identical"

key-files:
  created:
    - tests/test_poll_watch.py
  modified:
    - plugin/watcher.py
    - plugin/tools.py
    - plugin/schemas.py
    - plugin/README.md

decisions:
  - "Poll mode is a separate arm (_run_poll_watch) selected by run(poll=True); the SSE arm is byte-for-byte unchanged when poll is absent."
  - "Gate wakes require TWO consecutive readable polls with the same (class, gate_id) signature — a transient gate never wakes (AF-7: zero POSTs, nothing auto-answered)."
  - "Stagnation wake reuses the existing stale result shape on exit 2 (frozen exit vocabulary, never a new code) and sets matched='stale' so the payload names its match."
  - "Cross-mode dedup: a live sibling watch on the OTHER mode (same session_id, different watch_id) suppresses the new arm as a labelled cancelled non-event; same-watch_id arms remain takeover semantics via generation displacement."

metrics:
  duration: "~70 min"
  completed: "2026-12-16T07:27:07Z"
  tasks_completed: 1
  tasks_total: 1
  files_changed: 5
  commits: 1
  plan_head_before: "1367810"
  plan_head_after: "3d078e17cfe1be831ca1292b38453cd6f554ea59"
status: complete
actuals:
  tokens: 18881    # chars/4 over the realized diff (75525 chars)
  tasks: 1
  commits: 1       # git rev-list --count 1367810..HEAD
---

# Phase quick Plan 261216-062639: Silent status-poll watchdog mode (issue #17) Summary

**One-liner:** Additive GET-only status-poll watchdog on `watch_session` (`poll: true`): per-watch jittered interval + compact fingerprint, wakes exactly once on terminal outcome / two-consecutive-poll gate confirmation / stagnation, additive `poll` tail, registry-level cross-mode dedup against the SSE waiter — zero POSTs, no LLM, silent by default.

## What was built

### Task 1: Poll watchdog mode (single atomic task)

**watcher.py** (additive):
- Per-watch poll constants + clamps (`POLL_BASE_INTERVAL_S=15.0`, `POLL_JITTER_S=15.0`, `POLL_STAGNATION_MS=1800000`; clamps base 0.05..3600 s, jitter 0..3600 s, stagnation 1000..86400000 ms) and the testable seams `_poll_monotonic` / `_poll_sleep` / `_poll_interval`.
- `_run_poll_watch`: mirrors the SSE arm order (validate ids → cross-mode dedup check → registry arm with `"mode": "poll"` + per-watch parameters → displacement check → fail-fast session read), then polls GET-only until one wake fires, the budget expires, or the watch is displaced.
- Wake rules: terminal outcome (session_state strict rule) → `done` exit 0; pending form/permission confirmed on TWO consecutive readable polls → `blocked` exit 0 (informational, never auto-answered — AF-7); stagnation (outcome null, busy set, frozen `time.updated`, no active child, strictly past threshold) → `stale` exit 2 with the existing stale result shape + `matched: "stale"`.
- `_poll_fingerprint` (flat 7 keys, clamped scalars only, None when unreadable — never a fabricated 0), `_poll_gate_id` (bounded safe charset for server-derived ids, T-9-02).
- Cross-mode dedup `_live_sibling_watch(session_id, watch_id, mode)`: shared registry scan for a live (`pid_alive`) entry with the same session_id, different watch_id, other mode (legacy entries without `mode` read as `"sse"`). Checked at poll arm time, before every poll wake, and once at SSE arm time after the arm write.
- `_build_payload`: additive `poll` tail appended LAST (after `catchup`/`catchup_reason`); SSE entries gain the additive `"mode": "sse"` marker; `run()` gained `poll`/`poll_base_s`/`poll_jitter_s`/`poll_stagnation_ms` kwargs; `main()` gained `--poll`, `--poll-base-s`, `--poll-jitter-s`, `--poll-stagnation-ms`.

**tools.py** (additive):
- `_validate_poll_params`: rejects bool/non-numeric/non-finite/out-of-range values with plugin-authored details BEFORE any argv or client work (WR-01 discipline).
- `watch_session`: poll params validated pre-branch; herdr mode, `tree` and `loop_through_blocked` reject `poll` with plugin-authored errors (deterministic, no herdr needed); argv gains `--poll --poll-base-s … --poll-jitter-s … --poll-stagnation-ms …` after `--watch-id` and before `--until` ONLY when poll is on (non-poll argv stays byte-for-byte); armed JSON gains the additive poll keys + AF-7 note on poll arms only.

**schemas.py**: `watch_session` schema gains `poll`, `poll_base_s`, `poll_jitter_s`, `poll_stagnation_ms` (defaults + clamps + full descriptions); no new tool (14-tool list unchanged).

**README.md**: Tools list, signature line, Parameters bullet, and a new "Poll watchdog (issue #17)" section.

**tests/test_poll_watch.py** (7 tests, virtual clock + GET-only fake client recording every POST):
1. Transient gate resolved within one interval → zero wake lines.
2. Gate confirmed on two consecutive polls → `blocked` wake, `gate`/`gate_id`, zero POSTs; form variant asserts `gate=="form"`, no `permission_id`.
3. Unchanged fingerprint over 600 s of polls → zero output, zero POSTs.
4. Stagnation → one `stale` wake, exit 2, additive `stale` object + `poll.reason=="stagnation"`; negatives: before threshold, active child, busy false, terminal outcome.
5. Arm argv token-free GET-only + per-watch jitter + registry entry (`mode`, parameters); CLI `--help` documents the flags.
6. Cross-mode dedup: poll suppressed by live SSE sibling; SSE arm suppressed by live poll sibling; same-watch_id takeover bumps generation with `mode=="poll"`; SSE wake payload has no `poll` key.
7. Parameter validation + compatibility rejections (bool/out-of-range/nan/herdr/tree/loop all plugin-authored errors, zero POSTs).

## Verification

- `pytest tests/` → **458 passed, 16 skipped** (16 skips pre-existing opt-in suites; full suite green after the change).
- `pytest tests/test_schema_shape.py` → 4 passed (14-tool list unchanged).
- Syntax check on watcher.py/tools.py/schemas.py clean.

## Deviations from Plan

None — the plan was executed as written. Two test-side fixes during authoring (documented here for the record, not plan deviations): the fingerprint initially carried `(count, first_id)` tuples instead of counts (fixed to counts, tuples stay local); test fixtures needed real-clock-fresh `time.updated` values because `resolve_tree`'s 24 h age filter runs on `time.time()`, not the virtual clock.

## Known Stubs

None.

## Threat Flags

None — the poll path is GET-only (no new network endpoints, no auth surface, no schema trust-boundary changes beyond the additive documented parameters).

## Self-Check: PASSED

- All 5 created/modified files found on disk.
- Commit 3d078e1 is an ancestor of HEAD.
- Stub scan: no TODO/FIXME/placeholder patterns introduced by this plan.