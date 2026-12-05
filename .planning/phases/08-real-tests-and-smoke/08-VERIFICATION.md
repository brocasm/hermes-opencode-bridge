---
phase: 08-real-tests-and-smoke
verified: 2026-12-05T08:37:45Z
status: human_needed
score: 4/5 must-haves verified
covered_files: [.planning/phases/08-real-tests-and-smoke/08-01-PLAN.md, tests/test_smoke_e2e.py, pytest.ini]
covered_digest: "v4:sha256:5c0eae205345a2a9d562626962db6930d6b1f871614578a52e10189782a1ee2b"
behavior_unverified: 1
overrides_applied: 0
behavior_unverified_items:
  - truth: "With HERMES_REAL_SMOKE=1, the smoke test launches a unique timestamped herdr agent, lists sessions, polls for a pending form, replies via answer_form, terminates the agent in finally"
    test: "Run HERMES_REAL_SMOKE=1 HERDR_ENV=1 python3 -m pytest tests/test_smoke_e2e.py -v with herdr and opencode serve available"
    expected: "Test passes; no form within 60s fails the test"
    why_human: "Requires live herdr/opencode services; not exercisable offline"
---

# Phase 8: Real Tests & Smoke — Verification Report

**Phase Goal:** Verify the plugin end-to-end via opt-in live smoke test with offline-green suite.
**Verified:** 2026-12-05T08:37:45Z
**Status:** human_needed
**Re-verification:** No — initial verification

## Goal Achievement

### Observable Truths

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | tests/test_smoke_e2e.py exists and skips cleanly when HERMES_REAL_SMOKE is unset | ✓ VERIFIED | Module-level pytestmark skipif; offline run shows 8 skipped |
| 2 | Offline suite still passes with the smoke test skipped | ✓ VERIFIED | `python3 -m pytest tests/ -q` → 44 passed, 8 skipped |
| 3 | With live env, smoke launches agent, lists sessions, polls for form, replies, terminates in finally | ⚠️ PRESENT_BEHAVIOR_UNVERIFIED | Test file present and wired (imports plugin tools, skipif gate, finally cleanup); not run live — needs herdr/opencode |
| 4 | README documents opt-in gates and live run | ✓ VERIFIED | README.md documents HERMES_REAL_SMOKE=1, HERDR_ENV=1, herdr PATH, run command, failure semantics |
| 5 | pytest markers registered | ✓ VERIFIED | pytest.ini registers smoke + live markers; collection works |

**Score:** 4/5 truths verified (1 present, behavior-unverified)

### Required Artifacts

| Artifact | Expected | Status | Details |
|----------|----------|--------|---------|
| tests/test_smoke_e2e.py | opt-in live smoke | ✓ VERIFIED | substantive; skips offline |
| pytest.ini | markers | ✓ VERIFIED | smoke + live |
| README.md | gate docs | ✓ VERIFIED | documents gates |

### Key Link Verification

| From | To | Via | Status |
|------|----|----|--------|
| tests/test_smoke_e2e.py | tools.launch_session / list_sessions / list_pending_forms / answer_form | plugin tools imported via conftest PLUGIN_DIR sys.path | ✓ VERIFIED |

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
|----------|---------|--------|--------|
| Offline suite | `python3 -m pytest tests/ -q` | 44 passed, 8 skipped | ✓ PASS |
| Smoke collect | `python3 -m pytest tests/test_smoke_e2e.py --collect-only -q` | collected | ✓ PASS |

### Anti-Patterns Found

None blocking. No TBD/FIXME/HACK markers in the new test file.

### Human Verification Required

1. **Live smoke run** — set HERMES_REAL_SMOKE=1 HERDR_ENV=1 with herdr on PATH and opencode serve reachable; run `python3 -m pytest tests/test_smoke_e2e.py -v`. Expect pass (or clear skip with reason if live env unavailable).

### Gaps Summary

None blocking. Live smoke behavior is present and wired but unverified offline — human verification required.
