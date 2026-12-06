---
phase: 06-launch-via-herdr
plan: 01
status: complete
---

# Phase 6: Launch via herdr — 06-01 Summary

**Goal:** launch_session tool launches OpenCode agents via herdr CLI subprocess.

**Tasks:** 3 (launch_session handler, offline tests, README + reachability + live smoke)

**Commits:** 250573b (feat: launch_session handler + offline tests), 4655c49 (docs: real reachability check offline + env-gated live)

**Tests:** 10 passed, 1 skipped (live smoke opt-in, HERMES_HERDR_SMOKE=1)

**Files:** ~/.hermes/plugins/hermes-opencode-bridge/{schemas.py,tools.py,__init__.py,README.md}, tests/test_launch_session.py

**Verification:** 06-VERIFICATION.md — 6/6 truths VERIFIED (offline).
