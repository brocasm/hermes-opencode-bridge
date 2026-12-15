---
phase: 15-prompt-settle-window
verified: 2026-12-15T10:16:18Z
status: passed
score: 6/6 must-haves verified
covered_files: [".planning/phases/15-prompt-settle-window/15-01-PLAN.md", ".planning/phases/15-prompt-settle-window/15-01-SUMMARY.md", ".planning/phases/15-prompt-settle-window/15-02-PLAN.md", ".planning/phases/15-prompt-settle-window/15-02-SUMMARY.md", ".planning/phases/15-prompt-settle-window/15-03-PLAN.md", ".planning/phases/15-prompt-settle-window/15-03-SUMMARY.md", ".planning/phases/15-prompt-settle-window/15-04-PLAN.md", ".planning/phases/15-prompt-settle-window/15-04-SUMMARY.md", ".planning/phases/15-prompt-settle-window/COVERAGE.md", "plugin/README.md", "plugin/__init__.py", "plugin/schemas.py", "plugin/tools.py", "tests/test_prompt_session.py"]
covered_digest: "v4:sha256:b83d89b8d5853d5a74d90a3190eb1ff5db8f9682dbecfea95261188ac8877afa"
behavior_unverified: 0
overrides_applied: 0
---

# Phase 15: Prompt Settle Window Verification Report

**Phase Goal:** `prompt_session` (herdr) returns only after the dispatch is observable — bounded settle window (Gitea #15).
**Verified:** 2026-12-15T10:16:18Z
**Status:** passed
**Re-verification:** No — initial verification

## Goal Achievement

### Observable Truths (ROADMAP Success Criteria / WAKE-14..19)

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 (WAKE-14) | Polls `state_change_seq` until it strictly exceeds `state_change_seq_before` or bounded timeout expires | ✓ VERIFIED | `plugin/tools.py:1492-1515` — `settle_deadline = time.time() + settle_timeout_ms/1000.0`; strict `>` at :1507-1508 (`gseq > before`, int-not-bool guarded); deadline checked before sleep (:1513); sleep clamped to remaining time at 250ms (:1515); `before=None` never settles (:1507). Tests: `test_settle_success_seq_advances`, `test_settle_timeout_never_bumps`, `test_settle_adjacency_seq_equal_is_not_settled`, `test_settle_before_none_never_settles`, `test_settle_elapsed_within_bound`, `test_settle_poll_count_bounded_by_deadline` (tests/test_prompt_session.py:305-477) — all pass in suite run. |
| 2 (WAKE-15) | Response carries `state_change_seq_before`/`_after`, `agent_status`, `settled` on both paths, additive | ✓ VERIFIED | `plugin/tools.py:1517-1540` — single response dict built after the loop, so both settled and timeout paths carry `state_change_seq_before`, `state_change_seq_after`, `agent_status`, `settled` (+ `reason: "settle_timeout"` only when unsettled). Superset of the installed-tree keys (`status, sent, agent_name, session_id, state_change_seq_before, mode, note` verified in `/root/.hermes/plugins/hermes-opencode-bridge/tools.py`) — additive, installed tree untouched. Test: `test_settle_response_fields_both_paths` (:345). Caller-supplied `session_id` never overwritten (:1522). |
| 3 (WAKE-16) | Fresh `outcome:null` child included best-effort (id/agent/title); absence = inconclusive, never "no delegation" | ✓ VERIFIED | `_fresh_children` pure classifier `plugin/tools.py:1349-1394` (single-level parentID match, falsy-outcome filter, `{id, agent, title}` only, created-desc sort); exactly ONE `GET /session` after the settle loop (:1554-1558); failure/no-session-id/zero-fresh → `child_enumeration: "inconclusive"` (:1550-1564). No watcher import in prompt_session path (watcher imports live at :768/:819/:2263 — all outside :1349-1565; D-06 ✓). Tests: `test_child_scan_runs_once_after_settle_loop` (:806), `test_child_scan_failure_does_not_affect_settled` (:753). |
| 4 (WAKE-17) | Timeout → `settled:false` + `reason`, never raises; default ≤3s; caller opt-in `settle_timeout_ms` | ✓ VERIFIED | Default 3000 (:1433-1436); bool-first positive-int validation BEFORE any herdr call (:1430-1442, precedes `shutil.which("herdr")` at :1451); poll exceptions swallowed → timeout path (:1511-1512); `reason: "settle_timeout"` (:1539-1540); no raise on any settle path. Schema exposes default 3000 (plugin/schemas.py:97). Tests: `test_settle_timeout_validation_rejects_invalid_values_before_herdr` (:390), `test_settle_timeout_never_bumps` (:328), `test_settle_schema_exposes_default_3000` (:409), `test_settle_get_failure_mid_poll_takes_timeout_path` (:477). |
| 5 (WAKE-18) | Polling strictly read-only: no duplicate prompt, no session write, no gate answer | ✓ VERIFIED | Exactly one `herdr agent prompt` call (:1482); only HTTP verb issued is `c.get("/session")` (:1556); no form/permission route anywhere in the function. Request-log proof test: `test_read_only_request_log_settle_window` (tests/test_prompt_session.py:777) asserts the only HTTP request is the single read-only GET /session (:880 comment). |
| 6 (WAKE-19) | Docs state residual race; REST api mode unchanged; launch/watch/answer contracts untouched | ✓ VERIFIED | Residual race documented: `plugin/README.md:259-260` ("Residual race & causality — issue #15", re-enumerate before re-prompting) + response `note` (:1533-1534) + schema description (schemas.py:100). Contract-preservation: `git diff origin/dev...HEAD -- plugin/tools.py` shows a SINGLE hunk (`@@ -1346,6 +1346,225 @@`) — all changes are additive after `launch_session`; `__init__.py` diff is a pure `register_tool` block addition; `schemas.py` diff is additive. Gate 3 contract-regression slice: 242 passed / 10 skipped (.gsd/tdd-evidence/15-04/t3-gates.txt), re-confirmed by full suite. |

**Score:** 6/6 truths verified (0 present-behavior-unverified)

### Required Artifacts

| Artifact | Expected | Status | Details |
|----------|----------|--------|---------|
| `plugin/tools.py` | prompt_session + _fresh_children | ✓ VERIFIED | :1349-1565, substantive (219 added lines), wired via register |
| `plugin/schemas.py` | PROMPT_SESSION_SCHEMA | ✓ VERIFIED | :91-100, includes settle_timeout_ms (default 3000) |
| `plugin/__init__.py` | 14th tool registration | ✓ VERIFIED | :53-56; `grep -c 'ctx.register_tool('` = 14 |
| `tests/test_prompt_session.py` | contract tests | ✓ VERIFIED | 37 test functions incl. settle/timeout/read-only/child-scan proofs |
| `plugin/README.md` | residual race + settle docs | ✓ VERIFIED | :257-260; gate 4 docs parity clean |
| `.gsd/tdd-evidence/15-01..15-04/` | RED/GREEN proofs | ✓ VERIFIED | t1-RED/t2-GREEN per plan; 15-04 t3-gates.txt (tool count 14, suite 410/16, contract slice 242/10, docs parity) |

### Key Link Verification

| From | To | Via | Status |
|------|----|-----|--------|
| `__init__.py` register | `tools.prompt_session` | handler= at :56 | WIRED |
| `prompt_session` | `_fresh_children` | called at :1558 | WIRED |
| `prompt_session` | `_client.build_client()` | GET /session at :1555-1556 | WIRED |
| `schemas.PROMPT_SESSION_SCHEMA` | register | schema= at :55 | WIRED |

### Data-Flow Trace (Level 4)

| Artifact | Data Variable | Source | Produces Real Data | Status |
|----------|---------------|--------|--------------------|--------|
| settle response | `state_change_seq_before/after` | live `herdr agent get` subprocess (:1475, :1498) | Yes — no static fallback | ✓ FLOWING |
| `fresh_children` | GET /session via runtime service.json client (:1555-1558) | Yes — real HTTP scan; failure degrades to `inconclusive`, never fabricated | ✓ FLOWING |

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
|----------|---------|--------|--------|
| Full suite | `python3 -m pytest -q` | 410 passed, 16 skipped in 32.44s (verifier run, matches expected floor) | ✓ PASS |
| Tool count | `grep -c 'ctx.register_tool(' plugin/__init__.py` | 14 | ✓ PASS |
| Named settle tests enumerated | grep tests/test_prompt_session.py | 12 settle/timeout/child-scan test functions present and passing within suite run | ✓ PASS |

### Requirements Coverage

| Requirement | Source Plan | Status | Evidence |
|-------------|------------|--------|----------|
| WAKE-14 | 15-01, 15-02 | ✓ SATISFIED | Truth 1 |
| WAKE-15 | 15-01, 15-03 | ✓ SATISFIED | Truth 2 |
| WAKE-16 | 15-03 | ✓ SATISFIED | Truth 3 |
| WAKE-17 | 15-01, 15-02 | ✓ SATISFIED | Truth 4 |
| WAKE-18 | 15-01, 15-03, 15-04 | ✓ SATISFIED | Truth 5 |
| WAKE-19 | 15-01, 15-04 | ✓ SATISFIED | Truth 6 |

No orphaned requirements: REQUIREMENTS.md WAKE-14..19 all claimed by plans.

### Prohibitions (7/7)

| Prohibition | Status | Evidence |
|-------------|--------|----------|
| MUST NOT raise on timeout | ✓ | Poll/scan try-except (:1511, :1559); tests assert no exception |
| MUST NOT block past bound | ✓ | Deadline check + clamped sleep (:1513-1515); `test_settle_elapsed_within_bound` |
| MUST NOT duplicate prompt | ✓ | Single prompt call (:1482); request-log test |
| MUST NOT write to session | ✓ | Only `c.get("/session")` (:1556); request-log test asserts zero POST |
| MUST NOT auto-answer gates | ✓ | No form/permission code path in function (judgment) |
| MUST NOT change launch/watch/answer contracts | ✓ | Single additive hunk in tools.py diff; contract slice 242 passed |
| MUST NOT change REST api mode | ✓ | prompt_session is herdr-only; api paths untouched (diff judgment) |

### Anti-Patterns Found

None. No TBD/FIXME/XXX markers in phase-modified code; no stub patterns — the settle loop, classifier, and response assembly are fully implemented.

### Human Verification Required

None.

### Gaps Summary

None. Phase goal achieved: `prompt_session` returns only after the dispatch is observable, bounded by `settle_timeout_ms` (default 3000ms), degrades gracefully on every failure path, stays strictly read-only, and the phase added the 14th tool without touching any existing contract.

---

_Verified: 2026-12-15T10:16:18Z_
_Verifier: the agent (gsd-verifier)_
