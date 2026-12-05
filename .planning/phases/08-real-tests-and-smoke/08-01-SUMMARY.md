---
phase: 08-real-tests-and-smoke
plan: 01
status: human_needed
---

# 08-01 Summary

Added opt-in live smoke test `tests/test_smoke_e2e.py` (skips offline, gated by HERMES_REAL_SMOKE=1 + HERDR_ENV=1 + herdr PATH). Registered `smoke`/`live` markers in pytest.ini. README documents gates and run instructions. Offline suite green: 44 passed, 8 skipped. Live run requires real herdr/opencode — pending human verification.
