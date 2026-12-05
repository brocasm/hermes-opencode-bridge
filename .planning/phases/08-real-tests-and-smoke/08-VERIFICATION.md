---
phase: 08-real-tests-and-smoke
verified: 2026-12-05T14:10:03Z
status: passed
score: 5/5 must-haves verified
covered_files: [.planning/phases/08-real-tests-and-smoke/08-01-PLAN.md, tests/test_smoke_e2e.py, pytest.ini]
covered_digest: "v4:sha256:f82ca7d9e46c7b270b5eec1360246cb84235ddea842bdd5eafc0dc670aab1c82"
behavior_unverified: 0
overrides_applied: 0
behavior_unverified_items: []
---

# Phase 8: Real Tests & Smoke — Verification Report

**Phase Goal:** Verify the plugin end-to-end via opt-in live smoke test with offline-green suite.
**Verified:** 2026-12-05T14:10:03Z
**Status:** passed
**Re-verification:** Yes — live smoke executed 2026-12-05 (initial offline verification was 4/5, status human_needed)

## Goal Achievement

### Observable Truths

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | tests/test_smoke_e2e.py exists and skips cleanly when HERMES_REAL_SMOKE is unset | ✓ VERIFIED | Module-level pytestmark skipif; skipped in offline runs |
| 2 | Offline/standard suite passes with the herdr smokes skipped | ✓ VERIFIED | `HERMES_OPENCODE_LIVE=1 pytest tests/ -v` → 69 passed, 3 skipped (the 3 herdr smokes opt-in) |
| 3 | With live env, smoke launches agent, lists sessions, polls for form, replies, terminates in finally | ✓ VERIFIED | `HERMES_REAL_SMOKE=1 HERMES_OPENCODE_LIVE=1 HERDR_ENV=1 pytest tests/test_smoke_e2e.py -v` → **1 passed in 105.24s**. Test asserts: launch_session status ok + workspace_id + session_id; session visible via list_sessions (TEST-01); `assert forms` — a pending form actually appeared within 150s (TEST-02); answer_form reply status ok; workspace closed + `assert not _workspace_remaining` (no leftover) |
| 4 | README documents opt-in gates and live run | ✓ VERIFIED | README.md documents HERMES_REAL_SMOKE=1, HERDR_ENV=1, herdr PATH, run command, failure semantics |
| 5 | pytest markers registered | ✓ VERIFIED | pytest.ini registers smoke + live markers; collection works |

**Score:** 5/5 truths verified

### Required Artifacts

| Artifact | Expected | Status | Details |
|----------|----------|--------|---------|
| tests/test_smoke_e2e.py | opt-in live smoke | ✓ VERIFIED | substantive; skips offline; passes live |
| pytest.ini | markers | ✓ VERIFIED | smoke + live |
| README.md | gate docs | ✓ VERIFIED | documents gates |

### Key Link Verification

| From | To | Via | Status |
|------|----|----|--------|
| tests/test_smoke_e2e.py | tools.launch_session / list_sessions / list_pending_forms / answer_form | plugin tools imported via conftest PLUGIN_DIR sys.path | ✓ VERIFIED |

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
|----------|---------|--------|--------|
| Full suite (live API opt-in) | `HERMES_OPENCODE_LIVE=1 pytest tests/ -v` | 69 passed, 3 skipped | ✓ PASS |
| Live E2E smoke | `HERMES_REAL_SMOKE=1 HERDR_ENV=1 pytest tests/test_smoke_e2e.py -v` | 1 passed in 105.24s | ✓ PASS |
| herdr launch smoke | `HERMES_HERDR_SMOKE=1 HERDR_ENV=1 pytest tests/test_launch_session.py::test_live_smoke` | 1 passed | ✓ PASS |
| pilot workflow smoke | `HERMES_PILOT_SMOKE=1 HERDR_ENV=1 pytest tests/test_pilot_workflow.py::test_live_smoke` | 1 passed | ✓ PASS |
| Combined herdr smokes | `HERMES_HERDR_SMOKE=1 HERMES_PILOT_SMOKE=1 HERDR_ENV=1 pytest ...` | 2 passed in 12.84s | ✓ PASS |

Live environment confirmed available for this run: herdr 0.9.5 on PATH (HERDR_ENV=1), opencode v2.4.5, `opencode serve` reachable via `~/.local/state/opencode/service.json` (port 49374), service.json credentials present.

### Anti-Patterns Found

None blocking. No TBD/FIXME/HACK markers in the new test file.

### Human Verification Required

None outstanding. The live smoke run that previously required human intervention has been executed and passed (2026-12-05).

### Gaps Summary

None. All 5 observable truths verified, including the previously behavior-unverified live E2E smoke (launch → list → poll pending form → answer_form reply → workspace terminate, no leftover).
