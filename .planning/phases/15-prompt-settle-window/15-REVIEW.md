---
phase: 15-prompt-settle-window
reviewed: 2026-12-15T00:00:00Z
depth: standard
files_reviewed: 8
files_reviewed_list:
  - plugin/tools.py
  - plugin/schemas.py
  - plugin/__init__.py
  - tests/test_prompt_session.py
  - tests/test_install.py
  - README.md
  - plugin/README.md
  - plugin/COVERAGE.md
findings:
  critical: 0
  warning: 3
  info: 2
  total: 5
  necessity: 0
status: issues_found
---

# Phase 15: Code Review Report — Prompt Settle Window

**Reviewed:** 2026-12-15
**Depth:** standard (diff range `9f44d14..569a1fb`, full-file reads of the changed source + suite run)
**Files Reviewed:** 8
**Status:** issues_found

## Summary

Reviewed the phase-15 settle-window implementation end to end: `prompt_session` /
`_fresh_children` in `plugin/tools.py`, the schema addition, tool registration, the
904-line test file, `test_install.py`, and the three docs. Full suite re-run from the
worktree: **410 passed / 16 skipped** — matches the documented ratchet claim. The
WAKE-14..19 core is genuinely implemented: bool-first validation before any herdr
call, single prompt, bounded poll loop with strict-`>` comparison and clamped sleep,
one read-only `GET /session` scan, timeout/inconclusive degradation without raising,
and a documented residual-race note. No watcher import (D-06); no contract changes to
existing tools.

Two live `herdr` CLI probes were run against the real installed binary
(`/root/.local/bin/herdr`, target `nonexistent-probe-xyz`, so no prompt ever landed):

1. Prompt text beginning with `-` (`- hello`, `-v`, `--wait`) is parsed **as verbatim
   TEXT** in all cases — the argv shell-safety/flag-injection concern is unfounded,
   and notably the `--` end-of-options separator is NOT supported by herdr's parser
   ("unknown option: - hello"), so no such hardening is possible or needed.
2. herdr returns **exit code 0 even on error envelopes** (`{"error": {...}}`).
   `_envelope_result` (tools.py:299) correctly rejects envelopes without a `result`
   object, so rc=0 error responses still raise and route to the structured-error /
   timeout paths — handled correctly.

All three warnings are degraded-mode contract violations rather than happy-path bugs;
the happy path is well pinned by tests.

## Critical Issues

None.

## Warnings

### WR-01: Fixed 10 s per-poll subprocess timeout can exceed the settle bound

**File:** `plugin/tools.py:1498` (loop at 1496-1515; bound at 1492)
**Issue:** WAKE-17 and the prohibitions table require the tool to "never block longer
than the configured bound", and `plugin/README.md:246` repeats the claim verbatim
("never blocks past the configured bound"). But each in-window poll runs
`subprocess.run(..., timeout=10.0)` with a fixed 10-second timeout. A hung herdr
server (or slow RPC) makes one poll block up to 10 s while the default window is
3000 ms — the tool then blocks up to ~10 s past its own deadline. The bound only
holds when herdr answers promptly; `test_settle_elapsed_within_bound` measures the
instant-response path and cannot detect this.
**Fix:** clamp the per-poll subprocess timeout to the remaining window:

```python
gr = _herdr_result(
    ["herdr", "agent", "get", target],
    timeout=min(10.0, max(0.05, settle_deadline - time.time())),
)
```

(or amend WAKE-17/README to state the bound excludes herdr-call latency), plus a test
with a poll that outlives the window.

### WR-02: Asymmetric validation of `state_change_seq` — a non-int snapshot silently disables settling for the whole window

**File:** `plugin/tools.py:1477` (capture) vs `plugin/tools.py:1507-1508` (guard)
**Issue:** The settle check defensively validates the polled value (`isinstance(gseq,
int) and not isinstance(gseq, bool)`), but the pre-prompt capture does not:
`before = gagent.get("state_change_seq")` accepts any type. If herdr's payload ever
delivers the seq as a string (e.g. `"7"`), then `gseq > before` raises `TypeError`
inside the `try` at 1497, is silently swallowed by the `except Exception: pass` at
1511-1512 on **every** poll, and the tool never settles even when the seq actually
advanced — every call degrades to `settled: false / reason: settle_timeout` with no
diagnostic, and the response reports `state_change_seq_before: "7"` (raw non-int).
The bool exclusion is also absent on the capture side. herdr output is deserialized
data crossing a trust boundary, so the guard is legitimate — the inconsistency is
the defect.
**Fix:** validate at capture so the documented never-settles path (`before is None`)
is the only degradation:

```python
raw_before = gagent.get("state_change_seq")
if isinstance(raw_before, int) and not isinstance(raw_before, bool):
    before = raw_before
else:
    before = None  # unprovable snapshot → documented never-settles path
```

### WR-03: A degraded-but-successful poll overwrites "last observed" values with `None`, contradicting WAKE-15/D-03

**File:** `plugin/tools.py:1500-1502`
**Issue:** D-03 pins `state_change_seq_after` as "the LAST observed seq (even on
timeout)". The assignments are unconditional: a poll whose envelope parses but whose
agent object lacks the fields (e.g. the agent exited mid-window and `result.agent`
is absent → `gagent = {}` at 1499) sets `last_seq = None` and `last_status = None`,
erasing values genuinely observed on earlier polls (e.g. seq 11). The response then
reports `state_change_seq_after: null` although 11 was observed, understating the
evidence available to the caller. Poll *failures* (exception) correctly keep the
previous values; only this success-with-missing-fields case loses them.
**Fix:** overwrite only when the poll yielded a value:

```python
if gseq is not None:
    last_seq = gseq
st = gagent.get("status") or gagent.get("agent_status")
if st is not None:
    last_status = st
```

## Info

### IN-01: Dead condition — `settled or` at the post-poll deadline check

**File:** `plugin/tools.py:1513`
**Issue:** `settled` can only be set at 1509, which is immediately followed by
`break` at 1510, so by the time 1513 executes `settled` is always `False` — the
`settled or` operand is provably dead (unreachable-true defensive duplication).
Harmless, but it suggests the break-then-check structure is not fully understood or
will drift.
**Fix:** simplify to `if time.time() >= settle_deadline: break`, or keep it and add a
one-line comment stating the invariant (settled breaks inside the try).

### IN-02: Non-numeric `created` silently collapses to 0, degrading the newest-first guarantee without signal

**File:** `plugin/tools.py:1386-1388`
**Issue:** If OpenCode ever ships `created` as a numeric string, every entry
collapses to `created = 0` and the "newest `created` first" guarantee
(plugin/README.md:257) silently degrades to a plain id-descending order — no error,
no marker. Ordering correctness rests entirely on the payload type staying numeric.
**Fix:** tolerate numeric strings cheaply:

```python
if isinstance(created, bool) or not isinstance(created, (int, float)):
    try:
        created = float(created)
    except (TypeError, ValueError):
        created = 0
```

(and pin a numeric-string test), or state the numeric-only assumption in the
docstring.

---

## Necessity (#4100)

Read `/root/.config/opencode/gsd-core/references/necessity-review.md` at standard
depth; `necessity: 0` — no provable impossibility or lapsed requirement found. The
`if not session_id: return []` guard in `_fresh_children` (tools.py:1366) is
duplicated by the caller's guard (tools.py:1550) but is directly exercised by the
unit-test defensive matrix, making it a test seam, not "already-defended-elsewhere";
the `max(0.0, ...)` sleep clamp defends a clock-jump edge that is judgment, not
provable lapse.

## Verification Notes

- Suite re-run from this worktree (`env -u PYTHONPATH`, repo venv): 410 passed /
  16 skipped — matches README.md and the ≥373 ratchet.
- Tool count 14 confirmed (`grep -c 'ctx.register_tool('` on non-comment lines of
  `plugin/__init__.py`); `prompt_session` registered after `watch_session`
  (`plugin/__init__.py:53-56`).
- Read-only guarantee (WAKE-18): exactly one `herdr agent prompt` (tools.py:1482),
  N `herdr agent get` polls, exactly one `GET /session` (tools.py:1556), no
  POST/form/permission route anywhere in the new code; pinned by
  `test_read_only_request_log_settle_window` and
  `test_prompt_session_never_posts_to_rest_api`.
- TDD evidence `.gsd/tdd-evidence/15-01..15-04` reviewed (informational): RED/GREEN
  commit pairs present for all four waves.
- Prohibition sweep: no raise on timeout (structured return at 1539-1540), no
  duplicate prompt, no session write, no gate auto-answer, no contract changes to
  existing tools, api mode untouched — all hold in the reviewed diff.

---

_Reviewed: 2026-12-15_
_Reviewer: the agent (gsd-code-reviewer)_
_Depth: standard_
