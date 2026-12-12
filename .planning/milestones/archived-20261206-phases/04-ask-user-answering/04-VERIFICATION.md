---
phase: 04-ask-user-answering
verified: 2026-12-05T07:57:47Z
status: passed
score: 6/6 must-haves verified
covered_files: [.planning/phases/04-ask-user-answering/04-01-PLAN.md, .planning/phases/04-ask-user-answering/04-01-SUMMARY.md, tests/test_answer_form.py]
covered_digest: "v4:sha256:7ba963ac24cfd69cced291f69c4cfb929fbb61eb19c6a387978ad20d26445abe"
behavior_unverified: 0
overrides_applied: 0
---

# Phase 4: Ask-User Answering Verification Report

**Phase Goal:** Hermes answers pending ask-user questions with sourced reasoning and escalates instead of auto-answering on low confidence.
**Verified:** 2026-12-05T07:57:47Z
**Status:** passed

## Fingerprint caveat

The plugin source files (`~/.hermes/plugins/hermes-opencode-bridge/{tools.py,schemas.py,__init__.py}`) live OUTSIDE the project root, so `verification.fingerprint` cannot include them ("covered file escapes the project root"). The `covered_digest` above therefore covers only PLAN/SUMMARY/tests. Plugin source freshness is confirmed by direct inspection of tools.py (answer_form, line 114), schemas.py (ANSWER_SCHEMA, line 44), __init__.py (register_tool, line 29), and by the passing pytest run.

## Observable Truths

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | answer_form POSTs to /api/session/{session_id}/form/{form_id}/reply with body {answer: answers} | ✓ VERIFIED | tools.py:114; test_success_posts_reply |
| 2 | Handler returns {status: ok, replied: true} on success | ✓ VERIFIED | test_success_posts_reply |
| 3 | Handler returns {status: escalate, recommendation, reason} without POSTing when escalate set or answers missing | ✓ VERIFIED | tools.py:123-131; test_escalate_skips_post + test_missing_answers_escalates |
| 4 | Orchestrator-side sourced recommendation contract; handler never fabricates | ✓ VERIFIED | handler returns caller-supplied recommendation/reason; no OpenViking calls |
| 5 | Server 400 surfaced as status: error with detail, not a crash | ✓ VERIFIED | tools.py:138-146; test_400_surfaces_error (status error + http_status 400) |
| 6 | Missing session_id/form_id/answers returns status: error | ✓ VERIFIED | tools.py:119-121; test_missing_ids_error |

**Score:** 6/6 truths verified

## Required Artifacts

| Artifact | Expected | Status | Details |
|----------|----------|--------|---------|
| schemas.py (ANSWER_SCHEMA) | schema for answer_form | ✓ VERIFIED | ~/.hermes/plugins/.../schemas.py:44 |
| tools.py (answer_form handler) | POST reply handler | ✓ VERIFIED | tools.py:114 |
| __init__.py (register answer_form) | ctx.register_tool | ✓ VERIFIED | __init__.py:29 |
| tests/test_answer_form.py | 5 offline tests + live smoke | ✓ VERIFIED | 5 passed, 1 skipped (live) |
| README.md (answer_form docs) | contract documentation | ✓ VERIFIED | README.md present |

## Key Links

| From | To | Via | Status |
|------|----|-----|--------|
| __init__.py | tools.py | ctx.register_tool("answer_form") | ✓ WIRED |
| tools.py | opencode serve | httpx POST /session/{id}/form/{id}/reply | ✓ WIRED |

## Behavioral Spot-Checks

| Behavior | Command | Result | Status |
|----------|---------|--------|--------|
| Offline test suite | python3 -m pytest tests/test_answer_form.py -q | 5 passed, 1 skipped | ✓ PASS |

## Requirements Coverage

| Requirement | Source Plan | Description | Status |
|-------------|----------|-------------|--------|
| SESS-03 | 04-01-PLAN.md | answer_form | ✓ SATISFIED |

## Anti-Patterns Found

None noted.

## Human Verification Required

None — fully offline-verifiable. Live smoke test (HERMES_OPENCODE_LIVE=1) skipped by default.

---
_Verified: 2026-12-05T07:57:47Z_
_Verifier: the agent (gsd-verifier)_
