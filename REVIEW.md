---
phase: whole-project
scope: "whole-project (all project)"
reviewed: 2026-12-06T00:00:00Z
depth: standard
files_reviewed: 15
files_reviewed_list:
  - plugin/__init__.py
  - plugin/client.py
  - plugin/config.py
  - plugin/schemas.py
  - plugin/tools.py
  - plugin/watcher.py
  - plugin/plugin.yaml
  - tests/conftest.py
  - tests/test_install.py
  - tests/test_launch_session.py
  - tests/test_subscribe_events.py
  - tests/test_pilot_workflow.py
  - tests/test_client.py
  - tests/test_config.py
  - README.md
  - plugin/README.md
findings:
  critical: 0
  warning: 5
  info: 5
  total: 10
  necessity: 0
status: issues_found
---

# Whole-project: Code Review Report

**Reviewed:** 2026-12-06T00:00:00Z
**Depth:** standard
**Files Reviewed:** 15 (all requested source/config/test/docs files present; none absent)
**Status:** issues_found

## Summary

Reviewed the full hermes-opencode-bridge plugin surface (`plugin/` source of truth) plus tests and docs. Core security posture is mostly sound: credentials are runtime-loaded from service.json, masked in every config `repr()` (`plugin/config.py:72-74,84-86,96-98,117-124`), never hardcoded, and subprocess calls use argv lists (no `shell=True`) with `agent_name` regex-validated before CLI use (`plugin/tools.py:218,578-580,933-935`). HTTP calls centralize through `client.build_client()`.

Main issues: unvalidated `session_id`/`form_id` values are interpolated into REST paths (path-segment injection / unintended endpoint reach); `subscribe_events` can hang indefinitely on a silent-but-open SSE stream because the read timeout is disabled and the deadline is only checked when a line arrives; discovery errors in `watch_session` opencode-mode name resolution are swallowed, producing misleading diagnostics; two tests hardcode the installed `~/.hermes/plugins/...` copy instead of the repo `plugin/` source of truth declared by `conftest.py`; and the READMEs contain stale counts/structure claims that contradict the code.

No Critical (data-loss / auth-bypass / RCE) defect was proven. Necessity was assessed at standard depth (no finding warranted).

## Warnings

### WR-01: Unvalidated session/form identifiers interpolated into URL paths

**File:** `plugin/tools.py:87`, `plugin/tools.py:138`, `plugin/tools.py:486`, `plugin/tools.py:540`, `plugin/tools.py:873`, `plugin/tools.py:1040`; also `plugin/watcher.py:51`, `plugin/watcher.py:68`
**Issue:** `session_id` and `form_id` are accepted as opaque strings and interpolated directly into request paths (`/session/{session_id}/form`, `/session/{session_id}/form/{form_id}/reply`, `/session/{session_id}`, `/session/{session_id}/prompt`, `/session/{session_id}/message`). `watch_session` opencode mode rejects non-`ses_` ids (`plugin/tools.py:304-308,413-417`), but `list_pending_forms`, `answer_form`, `_get_session`, `_last_assistant_text`, and the watcher do not. A crafted value containing `/` or `..` segments (e.g. `../other-endpoint`) can steer the request to an unintended local OpenCode API path. Impact is limited to the already-authenticated local service, but it is a real input-validation gap on a trust boundary (tool arguments).
**Fix:**
```python
_SESSION_ID_RE = re.compile(r"^ses_[A-Za-z0-9_-]+$")
_FORM_ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")

def _validate_id(value: str, name: str, pattern=_SESSION_ID_RE) -> str | None:
    if not isinstance(value, str) or not pattern.match(value):
        return f"{name} has invalid format"
    return None

# in list_pending_forms / answer_form / _get_session / _last_assistant_text:
err = _validate_id(session_id, "session_id")
if err:
    return json.dumps({"status": "error", "detail": err})
# and for answer_form:
err = _validate_id(form_id, "form_id", _FORM_ID_RE)
```
(Apply the same guard in `watcher._session_payload` / `_has_pending_form` or validate before spawning the waiter.)

### WR-02: `subscribe_events` can hang indefinitely on a silent open SSE stream

**File:** `plugin/tools.py:179-209`
**Issue:** The SSE request disables read timeout (`timeout=httpx.Timeout(connect=5.0, read=None, write=None, pool=5.0)`, line 181) and enforces `max_wait_seconds` only inside the `for line in resp.iter_lines()` loop (lines 185-186). If the server keeps the connection open but emits no lines/heartbeats, `iter_lines()` blocks forever and the wall-clock deadline is never re-checked — the tool hangs, holding the HTTP client open. The watcher correctly uses a finite read timeout (`plugin/watcher.py:45,91-93`), so the two code paths are inconsistent.
**Fix:**
```python
with c.stream("GET", "/event", params=query,
              timeout=httpx.Timeout(connect=5.0, read=max_wait, write=5.0, pool=5.0)) as resp:
    resp.raise_for_status()
    deadline = time.time() + max_wait
    for line in resp.iter_lines():
        if time.time() >= deadline or len(events) >= max_events:
            break
        ...
# Keep the outer except to return {"status":"error", ...} on ReadTimeout, and include
# any events collected so far (existing behavior at lines 205-209).
```
(Alternatively loop with short read timeouts and re-check `deadline` on timeout.)

### WR-03: OpenCode/Herdr discovery errors swallowed during watch target resolution

**File:** `plugin/tools.py:312-329`
**Issue:** `_watch_resolve_session_id` catches all exceptions from `list_sessions()` JSON parsing/dispatch (lines 313-316) and from `herdr agent list` (lines 323-326), then falls through to "no OpenCode session found..." (`plugin/tools.py:421-424`). Real failures (service unreachable, auth/config error, herdr probe failure) are masked as a missing session, which misdirects the operator and hides the actionable root cause.
**Fix:**
```python
list_err = None
try:
    listed = json.loads(list_sessions())
except Exception as e:
    listed = {}
    list_err = str(e)
if listed.get("status") == "ok":
    ...
elif listed.get("status") == "error":
    list_err = listed.get("detail") or list_err

herdr_err = None
try:
    agents = _herdr_result(["herdr", "agent", "list"], timeout=10.0)
except Exception as e:
    agents = {}
    herdr_err = str(e)
...
if not resolved_id:
    detail = f"no OpenCode session found for agent_name {agent_name!r}"
    if list_err or herdr_err:
        detail += f" (lookup errors: opencode={list_err!r}, herdr={herdr_err!r})"
    return session_id, agent_name, detail
```

### WR-04: Tests hardcode installed plugin path, bypassing repo source-of-truth

**File:** `tests/test_install.py:4-6`, `tests/test_launch_session.py:7-10`
**Issue:** Both files set `PLUGIN_DIR = Path.home() / ".hermes" / "plugins" / "hermes-opencode-bridge"` and `sys.path.insert(0, str(PLUGIN_DIR))`, importing/running against the installed deployment rather than the repo `plugin/` that `tests/conftest.py:8-12` declares as the source of truth ("Import repo-first so tests always exercise the committed code"). This can (a) test a stale/wrong installed copy, (b) fail in a clean environment with no installed copy, and (c) make repo changes appear untested. Other tests (`test_subscribe_events.py`, `test_pilot_workflow.py`, `test_client.py`, `test_config.py`) correctly rely on conftest.
**Fix:**
```python
# tests/test_install.py / tests/test_launch_session.py
from pathlib import Path
import sys

REPO_PLUGIN_DIR = Path(__file__).resolve().parents[1] / "plugin"
INSTALLED_PLUGIN_DIR = Path.home() / ".hermes" / "plugins" / "hermes-opencode-bridge"
PLUGIN_DIR = REPO_PLUGIN_DIR if REPO_PLUGIN_DIR.is_dir() else INSTALLED_PLUGIN_DIR
sys.path.insert(0, str(PLUGIN_DIR))
```
(Or drop the per-file path entirely and rely on `conftest.py`, keeping only the fallback needed for standalone runs.)

### WR-05: README / plugin README drift from actual implementation

**File:** `README.md:7,43,63-65`, `plugin/README.md:25-31`
**Issue:** Documentation contradicts the code and itself: `README.md:7` claims "9 tools" but the tool list includes `pilot_workflow`/`delegate_new_session` as one bullet while the registry actually exposes 9 tools (`plugin/__init__.py:8-63`) and `delegate_new_session` is not registered; `README.md:63` says "96 passed, 11 skipped" while line 43 says "100 passed, 12 skipped"; `README.md:65` says `tools.py (~528 lines)` but `plugin/tools.py` is 1115 lines; `plugin/README.md:25-27` "## Tools" lists only `health_check` despite 9 registered tools. Stale docs mislead operators and reviewers about surface area and test coverage.
**Fix:** Regenerate the counts/line count from source (`rg -n "def register" plugin/__init__.py`, `wc -l plugin/tools.py`, `pytest` summary) and update both READMEs to list the 9 registered tools accurately; explicitly note `delegate_new_session` is internal (not registered) if it remains unexposed.

## Info

### IN-01: Duplicate/late imports make control flow harder to audit

**File:** `plugin/tools.py:1-17,31-37,155-156,212-216`
**Issue:** `httpx` is imported at top level and re-imported inside `subscribe_events` (line 156); `time` is imported inside `subscribe_events` (line 155) but also at module scope later (line 216), after function definitions that depend on it. The mid-file import block (`os, re, shutil, subprocess, time` at lines 212-216) sits between handlers. This works today but obscures dependencies and raises the risk of `UnboundLocalError`/shadowing during refactors.
**Fix:** Consolidate stdlib/third-party imports at the top of `tools.py`; keep only optional/lazy imports when there is a measured need.

### IN-02: Agent-start failure returns raw stderr to caller

**File:** `plugin/tools.py:686-687`
**Issue:** On `herdr agent start` failure the handler returns `"stderr": r.stderr` alongside `detail`. stderr can contain local paths, environment fragments, or service diagnostics that are unnecessary to expose through the tool contract. The password is not included (it is not passed via argv/env here), but the field widens the leak surface.
**Fix:** Keep `detail` bounded and sanitized; drop the raw `stderr` field or truncate/redact it like other error paths (`(r.stderr or r.stdout or "").strip()[:200]`).

### IN-03: `subscribe_events` event_types not type-validated before join

**File:** `plugin/tools.py:172-176`
**Issue:** `event_types` is used as `",".join(event_types)` without confirming it is a list of strings. A non-string element raises `TypeError`, which is caught and returned as `{"status":"error"}` (line 205-209) — safe but noisy and indistinguishable from transport errors.
**Fix:**
```python
if event_types:
    if not isinstance(event_types, list) or not all(isinstance(t, str) for t in event_types):
        return json.dumps({"status": "error", "detail": "event_types must be a list of strings"})
    query["types"] = ",".join(event_types)
```

### IN-04: Watcher reconnect loop has no backoff on clean SSE close

**File:** `plugin/watcher.py:127-159`
**Issue:** When the SSE stream ends cleanly (no exception), the code does an API check and immediately reconnects (`while` loop continues with no sleep). A server that accepts then closes the stream right away causes a tight reconnect/API-check loop until timeout. The error path has bounded retry + sleep, but the clean-close path does not.
**Fix:**
```python
matched = _check_api(client, session_id, until)
if matched:
    return 0, matched, "api check after SSE close"
time.sleep(min(POLL_INTERVAL_S, max(0.1, deadline - time.monotonic())))  # backoff on clean close
```

### IN-05: `watch_session` opencode-mode accepts any `ses_`-prefixed id without existence precheck

**File:** `plugin/tools.py:413-434`
**Issue:** For an explicit `session_id`, opencode mode only validates the `ses_` prefix then arms the detached waiter. A typoed but well-formed id arms a process that will poll/SSE until timeout (or error after retries) and only then report "session ... not reachable" (see `plugin/watcher.py:116-121`). This is safe but wastes resources and delays feedback compared to the agent_name path, which resolves against live state.
**Fix:** Optionally do a best-effort existence probe (`_get_session(session_id)`) before arming and return a clear error when the session is unknown; keep the current behavior as fallback when the probe itself errors transiently.

---
*Review: whole-project, standard depth, 15 files. No source files modified.*
