---
phase: 04-ask-user-answering
plan: 01
status: complete
---

# Plan 04-01: answer_form — Summary

## What was done
- schemas.py: ANSWER_SCHEMA added (session_id/form_id required; answers object; escalate/recommendation/reason optional)
- tools.py: answer_form handler — escalate/missing-answers short-circuit without POST; otherwise POST /session/{session_id}/form/{form_id}/reply with {"answer": answers}; 400 surfaced as status:error with http_status
- __init__.py: registered answer_form via ctx.register_tool
- tests/test_answer_form.py: 5 offline tests (success, escalate-no-post, missing-answers-escalate, missing-ids-error, 400 error) + opt-in live smoke test (skipped offline)
- README.md: answer_form section documents the escalate contract

## Verification
- python3 -m pytest tests/test_answer_form.py -q → 5 passed, 1 skipped
