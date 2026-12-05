---
phase: 02-session-listing
reviewed: 2026-12-05T00:00:00Z
depth: standard
files_reviewed: 5
files_reviewed_list:
  - ~/.hermes/plugins/hermes-opencode-bridge/tools.py
  - ~/.hermes/plugins/hermes-opencode-bridge/schemas.py
  - ~/.hermes/plugins/hermes-opencode-bridge/client.py
  - ~/.hermes/plugins/hermes-opencode-bridge/__init__.py
  - tests/test_list_sessions.py
findings:
  critical: 0
  warning: 2
  info: 2
  total: 4
status: findings
---

# Phase 2: Code Review Report

**Reviewed:** 2026-12-05
**Depth:** standard
**Files Reviewed:** 5
**Status:** findings

## Summary

Phase 2 (session listing) is largely correct: list_sessions handles dict-with-data and bare-array responses, flattens nested model/time objects, validates via pydantic, and returns a structured JSON envelope. No hardcoded credentials. Two warnings and two info items below.

## Warnings

### WR-01: Bare `import schemas` in tools.py breaks when installed as a package

**File:** `~/.hermes/plugins/hermes-opencode-bridge/tools.py`
**Issue:** tools.py does `import schemas as _schemas` without a try/except fallback, unlike the client import which has a relative/direct fallback. In the installed package, a relative-import context without the plugin dir on sys.path will raise ImportError. tests/conftest.py papers over this by inserting PLUGIN_DIR into sys.path, so the installed plugin is never exercised this way.
**Fix:** `try: from . import schemas as _schemas
except ImportError: import schemas as _schemas`

### WR-02: Silently dropping malformed sessions hides data loss

**File:** `~/.hermes/plugins/hermes-opencode-bridge/tools.py` (list_sessions loop)
**Issue:** `except Exception: continue` silently discards any session that fails validation — caller sees `count` smaller than actual but `status: ok`. Should at least report a `skipped` count.
**Fix:** count skipped items and include in the envelope, or surface a warning field.

## Info

### IN-01: Empty-fleet / error envelopes inconsistency
**File:** tools.py
**Issue:** `health_check` uses `data.get("sessions", [])` while `list_sessions` uses `data` — inconsistent payload-shape handling. Minor.

### IN-02: Test coverage gaps
**File:** tests/test_list_sessions.py
**Issue:** No test for the malformed-item-skip path, nor for non-list payload (dict without `data` key). Also `test_http_error` monkeypatches build_client but never uses the raised value — it works but is convoluted.

---
_Reviewed: 2026-12-05_
_Reviewer: the agent (gsd-code-reviewer)_
_Depth: standard_
