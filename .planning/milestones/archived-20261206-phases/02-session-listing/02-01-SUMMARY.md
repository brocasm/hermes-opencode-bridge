---
phase: 02-session-listing
plan: 01
subsystem: session-listing
tags: [sessions, plugin, list_sessions]
requirements: [SESS-01]
status: complete
commits: 1
plan_head_before: 7145a6e
plan_head_after: acb0e52
---

# Phase 2 Plan 1: Session Listing Summary

`list_sessions` tool returns the live OpenCode fleet with agent/model/outcome per session.

## What was done

- `schemas.py`: added `SessionModel` (pydantic, all fields except `id` optional) + `SESSION_SCHEMA` dict.
- `tools.py`: added `_flatten(raw)` (maps `model.id`→`model_id`, `model.providerID`→`provider_id`, `time.created`→`created_ms`, `time.updated`→`updated_ms`) and `list_sessions()` handler (tolerates `{"data": [...]}` and bare arrays).
- `__init__.py`: registered `list_sessions` alongside `health_check`.
- `tests/test_list_sessions.py`: 5 tests (bare dict, bare array, empty, http error, live smoke).
- Plugin README: documents `list_sessions`, `HERMES_OPENCODE_PORT` knob, no pagination in Phase 2.

## Verification

- Offline: `pytest tests/test_list_sessions.py -q` → 4 passed (+1 skipped offline)
- Live smoke: `HERMES_OPENCODE_LIVE=1 HERMES_OPENCODE_PORT=49374 pytest -k live` → passed
- Live handler returns 50 sessions, status ok.

## Commits

- `acb0e52` — feat(02-01): list_sessions handler + tests

Plugin files live in `~/.hermes/plugins/hermes-opencode-bridge/` (outside the repo); only repo-tracked test file is committed.

## Deviations

None - plan executed as written. One note: plugin files are outside the repo so could not be committed directly; the repo commit carries the tests.

## Self-Check: PASSED
