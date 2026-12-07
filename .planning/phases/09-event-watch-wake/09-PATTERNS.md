# Phase 09: Event Watch & Wake — Pattern Map

**Mapped:** 2026-12-07
**Files analyzed:** 6 (4 modified, 2 new)
**Analogs found:** 5 / 6

All analog paths below verified git-tracked via `git ls-files` (2026-12-07, branch `dev`). No install/runtime mirror paths are named.

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|-------------------|------|-----------|----------------|---------------|
| `plugin/watcher.py` (modify) | service — detached CLI wake-waiter runtime | event-driven (SSE stream) + polling fallback (REST) | itself — current done/blocked-only waiter; preserve-vs-replace annotated per excerpt | exact (self) |
| `plugin/tools.py` (modify) | controller — plugin tool handler surface | request-response | itself — `watch_session` / `answer_form` / `subscribe_events` handlers | exact (self) |
| `plugin/schemas.py` (modify) | model — JSON-schema dicts for tool params | transform (contract/validation) | itself — `WATCH_SESSION_SCHEMA` / `ANSWER_SCHEMA` / `SUBSCRIBE_EVENTS_SCHEMA` | exact (self) |
| `plugin/README.md` (modify) | config / docs | n/a (documentation) | itself — per-tool section pattern (intro + pairing steps → Parameters → Behavior → live-smoke line) | exact (self) |
| `tests/test_watcher.py` (new) | test | event-driven (fake SSE stream) + request-response (fake REST for API-fallback paths) | `tests/test_subscribe_events.py` (fake-stream monkeypatch + `_frame` + live opt-in); `tests/test_answer_form.py` (`_mock_post` for API-error paths); `tests/conftest.py` (repo-first import) | strong (role + data flow) |
| `tests/fixtures/opencode_event_types_v2.4.5.json` (new, proposed) | test fixture / config | n/a (static snapshot of live enum) | — none (no `tests/fixtures/` dir; no JSON-fixture precedent in repo) | no analog |

---

## Pattern Assignments

### `plugin/watcher.py` (service, event-driven) — MODIFY

The file being generalized IS the analog. Below: what to **keep** (contract structure) vs what to **replace** (phantom table, comma-join, fail-open, deadline coupling), with WAKE/decision mapping.

**Module docstring — exit-code contract** (lines 16–17, KEEP; extend for loop mode + payload):
```python
Exit codes: 0 = matched an ``until`` state, 2 = timeout, 3 = error
(session not found / unreachable after retries).
```

**Import pattern — try/except relative import** (lines 23–32, KEEP; `watcher._client` is the monkeypatch target for tests):
```python
import argparse
import json
import re
import sys
import time

try:
    from . import client as _client
except ImportError:  # direct import / script run
    import client as _client
```

**Event table — REPLACE** (lines 34–43; 5 phantoms to remove per WAKE-01; real done set = `session.execution.{succeeded,failed,interrupted}`):
```python
TERMINAL_EVENTS = {
    "session.execution.succeeded": "done",
    "session.execution.done": "done",        # PHANTOM — absent from live 101-type enum
    "session.execution.completed": "done",   # PHANTOM
    "session.execution.finished": "done",    # PHANTOM
    "session.execution.failed": "done",
    "session.execution.interrupted": "done",
    "session.execution.canceled": "done",    # PHANTOM
    "session.execution.cancelled": "done",   # PHANTOM
}
```
Replace with RESEARCH §Code Examples 1 shape: `DONE_EVENTS` (3 real types) + `BLOCKED_EVENTS` (`form.created`, `permission.asked`) + `RESOLUTION_EVENTS` (`form.replied`, `form.cancelled`, `permission.replied`, loop mode only).

**Constants — MODIFY** (lines 45–47; `SSE_READ_TIMEOUT_S` 10.0 < 15-s heartbeat → recommend 25.0 per Pitfall 2):
```python
POLL_INTERVAL_S = 2.0
SSE_READ_TIMEOUT_S = 10.0
MAX_CONSECUTIVE_ERRORS = 15
```

**ID validation defense-in-depth** (lines 49–58, KEEP — WR-01; extend to new params only):
```python
_GENERIC_ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")

def _validate_session_id_generic(session_id) -> str | None:
    if not isinstance(session_id, str) or not _GENERIC_ID_RE.match(session_id):
        return f"session_id {session_id!r} has invalid format"
    return None
```

**Done rule** (lines 72–77, KEEP — mirrors `tools._api_session_status`, see Shared Patterns):
```python
def _session_done(session):
    """Done = time.idle set after time.busy (same rule as tools._api_session_status)."""
    if not isinstance(session, dict):
        return False
    t = session.get("time") if isinstance(session.get("time"), dict) else {}
    return bool(t.get("idle") and t.get("busy", 0) > t.get("created", 0))
```

**Fail-open form check — REPLACE** (lines 80–91; WAKE-03/D-07 target: `except Exception: return False` must become retry-then-`form_confirmed: false`, never silent "not blocked"):
```python
def _has_pending_form(client, session_id):
    bad = _validate_session_id_generic(session_id)
    if bad:
        return False
    try:
        resp = client.get(f"/session/{session_id}/form")
        resp.raise_for_status()
        payload = resp.json()
        items = payload.get("data", []) if isinstance(payload, dict) else payload
        return bool(items)
    except Exception:
        return False          # ← WAKE-03 fix target: loud, not silent
```

**SSE iterator — REPLACE wire format** (lines 103–120; WAKE-01: comma-join at l.107 is HTTP-400-rejected by v2.4.5 → repeated params; comment-line skip at l.113 must instead surface `: heartbeat` as liveness per Pitfall 2):
```python
def _iter_sse(client, types):
    """Yield parsed SSE events (dicts with type/data) for the given types."""
    import httpx

    query = {"types": ",".join(types)} if types else {}   # ← 400 on v2.4.5; use [("types", t) for t in types]
    with client.stream("GET", "/event", params=query,
                       timeout=httpx.Timeout(connect=5.0, read=SSE_READ_TIMEOUT_S,
                                             write=None, pool=5.0)) as resp:
        resp.raise_for_status()
        for line in resp.iter_lines():
            if not line or line.startswith(":") or not line.startswith("data: "):
                continue                                   # ← heartbeats skipped; liveness lost
            ...
```

**Arm-time state check** (lines 136–146, KEEP — WAKE-03/issue #5; exists in repo, MISSING from installed copy — drift, Pitfall 6):
```python
        # Fail fast on an unknown session id instead of waiting forever.
        try:
            initial = _session_payload(client, session_id)
        except Exception as e:
            return 3, None, f"session {session_id} not reachable: {e}"
        if initial is None:
            return 3, None, f"session {session_id} not found"

        matched = _check_api(client, session_id, until)
        if matched:
            return 0, matched, "already in target state"
```

**Watch loop — RESTRUCTURE** (lines 148–181; Pitfall 2: deadline check l.160–161 lives inside the yielded-event body AFTER the sessionID filter l.152–154, and `errors = 0` resets only on yielded events l.151 → quiet stream ignores deadline and churns. Fix: enforce deadline every outer cycle incl. exception path; `server.connected` + heartbeats = liveness, not errors. Loop-mode arc machine skeleton in RESEARCH §Code Examples 3):
```python
        while time.monotonic() < deadline:
            try:
                for ev in _iter_sse(client, types):
                    errors = 0
                    data = ev.get("data") if isinstance(ev.get("data"), dict) else {}
                    if data.get("sessionID") != session_id:
                        continue
                    etype = str(ev.get("type") or "")
                    if etype in TERMINAL_EVENTS:
                        status = TERMINAL_EVENTS[etype]
                        if status in until:
                            return 0, status, f"event {etype}"
                    if time.monotonic() >= deadline:
                        break
                ...
            except Exception:
                errors += 1
                if errors > MAX_CONSECUTIVE_ERRORS:
                    return 3, None, "OpenCode event stream unreachable"
                ...
    return 2, None, "timeout"
```
Note: `form.created` nests the session id at `data.form.sessionID` (live-verified) — the sessionID filter must special-case it. Current filter `data.get("sessionID")` would drop it.

**CLI + single-line JSON stdout — EXTEND** (lines 184–196; WAKE-04/06 payload target. Current fields: `status ∈ matched|timeout|error` + `matched`; D-07 vocabulary is `done|blocked|timeout|error` — Assumption A2, planner picks and documents. New contractual fields: `fired_event`, `outcome`, `form_confirmed`, `rearm`, `next_action`; essentials first, one line, no raw newlines):
```python
def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--session-id", required=True)
    parser.add_argument("--until", default="done,blocked",
                        help="comma-separated statuses (done,blocked,...)")
    parser.add_argument("--timeout-ms", type=int, default=1800000)
    args = parser.parse_args(argv)
    until = [u.strip() for u in str(args.until).split(",") if u.strip()]
    code, matched, detail = run(args.session_id, until, args.timeout_ms)
    print(json.dumps({"status": "matched" if code == 0 else "timeout" if code == 2 else "error",
                      "matched": matched, "session_id": args.session_id,
                      "until": until, "detail": detail}))
    return code
```
The `run()` return tuple `(code, matched, detail)` must grow to carry `fired_event` / `form_confirmed` / arc state — RESEARCH §Code Examples 2–3 show the proposed payload builder. New CLI flag: `--loop-through-blocked` (D-02/D-05: no separate loop-timeout knob; `--timeout-ms` is the whole-arc budget).

---

### `plugin/tools.py` (controller, request-response) — MODIFY

**Import pattern** (lines 1–18, KEEP):
```python
"""Tool handlers for hermes-opencode-bridge."""
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import httpx

try:
    from . import client as _client
    from . import config as _config
except ImportError:
    import client as _client
    import config as _config
```

**ID validation helpers** (lines 21–53, KEEP — strict `ses_` at public tool boundary, generic internally):
```python
_SESSION_ID_RE = re.compile(r"^ses_[A-Za-z0-9_-]+$")
_GENERIC_ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")

def _validate_session_id(value) -> str | None:
    """Return an error detail if `value` is not a well-formed OpenCode session id."""
    if not isinstance(value, str) or not _SESSION_ID_RE.match(value):
        return (f"session_id {value!r} has invalid format "
                "(expected ses_<id>; a herdr workspace/tab/pane id is not one; "
                "pass a ses_... id or agent_name)")
    return None
```

**`answer_form` — EXTEND returns with `next_action`/`rearm`** (lines 161–197; WAKE-04. Ok-return l.186 currently lacks guidance; escalate path l.174–181; error truncation l.190 = 200-char bound pattern to reuse for bounded `detail`):
```python
    if escalate or not answers:
        return json.dumps({
            "status": "escalate",
            "session_id": session_id,
            "form_id": form_id,
            "recommendation": recommendation,
            "reason": reason or "low confidence — orchestrator must decide",
        })
    try:
        with _client.build_client() as c:
            resp = c.post(f"/session/{session_id}/form/{form_id}/reply", json={"answer": answers})
            resp.raise_for_status()
            return json.dumps({"status": "ok", "session_id": session_id, "form_id": form_id, "replied": True})
    except httpx.HTTPStatusError as e:
        detail = ""
        try:
            detail = e.response.text[:200]        # ← bounded-detail pattern (ASVS V4)
        except Exception:
            detail = str(e)
        return json.dumps({"status": "error", "detail": f"rejected: {detail}", "http_status": e.response.status_code})
```
Per RESEARCH Pattern 4: ok-return → `rearm: "re-arm-fresh"` + "form answered; re-arm the watch to catch done…"; escalate-return → "do NOT auto-answer (AF-7); re-arm after the user decides".

**`subscribe_events` — adjacent one-line fix** (lines 218–224; Pitfall 7: same comma-join 400 bug; Open Question 4 recommends folding in with a test):
```python
    event_types = params.get("event_types") or kwargs.get("event_types")
    query = {}
    if event_types:
        if not isinstance(event_types, list) or not all(isinstance(t, str) for t in event_types):
            return json.dumps({"status": "error",
                               "detail": "event_types must be a list of strings"})
        query["types"] = ",".join(event_types)     # ← fix: [("types", t) for t in event_types]
```
Also note the bounded-read pattern at l.229–234 (WR-02: finite `read=` timeout so a silent stream can't hang past `max_wait`) — same liveness lesson as Pitfall 2.

**Watch constants** (lines 338–339, KEEP):
```python
_WATCH_STATUSES = ("idle", "working", "blocked", "done", "unknown")
_WATCH_DEFAULT_STATUSES = ["done", "blocked"]
```

**`watch_session` — MODIFY** (lines 390–521). Validation flow to keep (l.434–448 `until` vocabulary check, l.450–454 timeout clamp `max(1000, min(86400000, …))`); add `loop_through_blocked` bool coercion alongside. argv construction (lines 493–500, KEEP + append `--loop-through-blocked` when set):
```python
        # Run the waiter by FILE PATH, not `-m tools`: the armed command must
        # work from any cwd (the gateway runs it outside the plugin dir),
        # where `tools` is not importable. Executing tools.py directly puts
        # the plugin dir on sys.path[0] so `import watcher` resolves.
        argv = [sys.executable, str(Path(__file__).resolve()), "watch",
                "--session-id", session_id,
                "--until", ",".join(until),
                "--timeout-ms", str(timeout_ms)]
```

**Duplicate detached spawn — REMOVE** (lines 502–521; WAKE-02/Pitfall 3: the Popen copy has DEVNULL stdio and can never wake; production incident 2026-12-06. The gateway-run `command` is the single wake-capable runtime):
```python
    try:
        proc = subprocess.Popen(argv, stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                start_new_session=True)          # ← REMOVE (opencode mode)
    except OSError as e:
        return json.dumps({"status": "error", "detail": f"failed to arm wake waiter: {e}"})
    return json.dumps({
        "status": "armed",
        "agent_name": agent_name,
        "session_id": session_id,
        "watch_mode": watch_mode,
        "until": until,
        "timeout_ms": timeout_ms,
        "handle": f"wait-{proc.pid}",                            # ← shape decision: Open Question 5
        "pid": proc.pid,                                         #   (synthetic arm id / null + `wake_requires`)
        "command": argv,
        "note": ("background waiter armed (token-free while waiting); pair with "
                 "notify-on-complete so the gateway wakes Hermes when it exits "
                 "(done/blocked, timeout, or error)"),
    })
```
Docstring flow at l.398–406 already documents the gateway pairing ("Run `command` as a background process with notify-on-complete") — the spawn contradicts its own docstring. Keep the herdr-mode branch (l.456–469) as-is (legacy, out of the WAKE-02 opencode path).

**Done-rule mirror** (lines 603–616, KEEP — identical rule to `watcher._session_done`; keep both in sync):
```python
def _api_session_status(session: dict | None) -> str:
    ...
    t = session.get("time") if isinstance(session.get("time"), dict) else {}
    if t.get("idle") and t.get("busy", 0) > t.get("created", 0):
        return "done"
    return "working"
```

**Watcher CLI entry** (lines 1476–1493, KEEP — no change needed; new flag flows through `sys.argv`):
```python
def _watch_main(argv=None) -> int:
    ...
    try:
        from . import watcher as _watcher
    except ImportError:
        import watcher as _watcher
    return _watcher.main(list(argv) if argv is not None else sys.argv[2:])

if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "watch":
    sys.exit(_watch_main())
```

---

### `plugin/schemas.py` (model, transform) — MODIFY

**`WATCH_SESSION_SCHEMA`** (lines 101–112; ADD `loop_through_blocked` property, default `false`, per D-02; update `description` l.111 — it currently promises `{handle, pid, command, watch_mode}` and "detached" spawn semantics that WAKE-02 removes):
```python
WATCH_SESSION_SCHEMA = {
    "type": "object",
    "properties": {
        "agent_name": {"type": "string", "description": "Agent label (^[a-z][a-z0-9_-]{0,31}$) — from launch_session; ..."},
        "session_id": {"type": "string", "description": "OpenCode session id (ses_...) — preferred; watches the session directly via the OpenCode event stream"},
        "watch_mode": {"type": "string", "default": "opencode", "description": "'opencode' (default): detached python waiter ... 'herdr': legacy `herdr agent wait` waiter (requires agent_name)."},
        "until": {"type": "array", "items": {"type": "string"}, "default": ["done", "blocked"], "description": "Statuses to wait for (idle|working|blocked|done|unknown); in herdr mode each becomes a repeat --until flag"},
        "timeout_ms": {"type": "integer", "default": 1800000, "description": "Waiter timeout in ms (clamp 1000..86400000); the waiter exits non-zero on timeout"},
    },
    "required": [],
    "description": "Arm a background wake waiter detached and return {handle, pid, command, watch_mode}. ...",
}
```
Timeout description (l.108) should gain the D-05 semantic: in loop mode it is the TOTAL lifetime of the whole blocked→done arc.

**`ANSWER_SCHEMA`** (lines 44–56; docs-only touch per RESEARCH structure — return-shape guidance lives in `answer_form`, not the input schema):
```python
ANSWER_SCHEMA = {
    "type": "object",
    "properties": {
        "session_id": {"type": "string", "description": "OpenCode session id"},
        "form_id": {"type": "string", "description": "OpenCode form id"},
        "answers": {"type": "object", "description": "Record<string, string|number|boolean|string[]>"},
        "escalate": {"type": "boolean", "default": False, "description": "If true, do not POST; return escalate"},
        "recommendation": {"type": "string", "description": "OpenViking-grounded recommendation"},
        "reason": {"type": "string", "description": "Reason for escalation"},
    },
    "required": ["session_id", "form_id"],
    "description": "Answer a pending ask-user form via the form-reply endpoint",
}
```

**`SUBSCRIBE_EVENTS_SCHEMA`** (lines 58–68; l.64 description says "passed as comma-joined types query param" — MUST be updated if the Pitfall-7 fix is folded in, or it documents a 400ing wire format):
```python
        "event_types": {"type": "array", "items": {"type": "string"}, "description": "filter event types; passed as comma-joined types query param"},
```

---

### `plugin/README.md` (docs) — MODIFY

**Per-tool section pattern** — copy the `watch_session` section structure (lines 123–145): intro + pairing steps → `### Parameters` → `### Behavior` → caveats/pitfall blockquotes. The new content (native-waiter-only re-arm rule, notify-on-complete pairing, gateway timeout ≥ watcher timeout + margin) slots into this section:
```markdown
## watch_session

`watch_session(session_id?|agent_name?, until?, timeout_ms?, watch_mode?)` — arms a background wake waiter so the orchestrator (Hermes) is woken when a session finishes or blocks. ...

1. `launch_session(...)` → `{agent_name, session_id}`
2. `watch_session({session_id})` → `{"status":"armed", ...}`
3. Run `command` as a background process with notify-on-complete → the Hermes gateway wakes Hermes when the waiter exits.

### Parameters
- `session_id` (string, optional; **preferred**): ...
### Behavior (default: opencode mode)
...
```
Note l.139 currently documents the detached-spawn behavior (`start_new_session=True`, stdio → DEVNULL, `handle:"wait-<pid>"`) — rewrite for WAKE-02 (gateway-owned runtime only).

**Layout section** (lines 5–12; l.7 states "registering 10 tools" — stays true this phase per D-01; do NOT bump):
```markdown
## Layout
- `plugin.yaml` — manifest (name, version, description)
- `__init__.py` — `register(ctx)` registering 10 tools
...
- `watcher.py` — detached wake waiter (OpenCode SSE + API fallback)
```

**Live-smoke doc line pattern** (e.g. lines 58, 78; reuse for any new live test):
```markdown
- Live smoke test: `HERMES_OPENCODE_LIVE=1 python3 -m pytest tests/test_forms.py -q -k live` (opt-in).
```

---

### `tests/test_watcher.py` (test, event-driven) — NEW

**Primary analog:** `tests/test_subscribe_events.py` — same role (tool/runtime test), same data flow (fake SSE stream via monkeypatched client builder).

**Import pattern** (test_subscribe_events.py lines 1–6; conftest.py repo-first sys.path makes `tools`/`watcher` top-level importable — for watcher unit tests also `import watcher`):
```python
import json
import os
import httpx
import pytest

import tools
```

**Fake-stream monkeypatch pattern** (test_subscribe_events.py lines 9–32 — copy nearly verbatim; change the patch target to `watcher._client` since watcher.py imports `client as _client` at its lines 29–32; `FakeClient.last_params` capture at l.29 is exactly what the WAKE-01 repeated-param wire-format test needs):
```python
def _mock_stream(monkeypatch, lines, status=200):
    class FakeResp:
        def __init__(self):
            self.status_code = status
        def raise_for_status(self):
            if self.status_code >= 400:
                raise httpx.HTTPStatusError("err", request=httpx.Request("GET", "/"), response=httpx.Response(self.status_code))
        def iter_lines(self):
            yield from lines

    class FakeStream:
        def __init__(self): pass
        def __enter__(self): return FakeResp()
        def __exit__(self, *a): return False

    class FakeClient:
        def __init__(self, *a, **kw): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def stream(self, method, path, params=None, timeout=None):
            self.last_params = params
            return FakeStream()

    monkeypatch.setattr(tools._client, "build_client", lambda **kw: FakeClient())
    # ↑ for test_watcher.py: monkeypatch.setattr(watcher._client, "build_client", ...)
```

**SSE frame helper** (test_subscribe_events.py lines 35–36; extend with the live-verified envelope `{id, created, type, data}` and the `data.form.sessionID` nesting case for `form.created`):
```python
def _frame(session_id, etype="session.created"):
    return "data: " + json.dumps({"id": "ev1", "type": etype, "created": 1, "data": {"sessionID": session_id, "type": etype}})
```
Pitfall-2 regression tests: feed `": heartbeat\n\n"` comment lines only (never a data event) and a silent stream; assert `run()` still exits 2 at the deadline.

**Query-param assertion pattern** (test_subscribe_events.py lines 96–115 — the model for `test_wire_format_repeated_params`; ⚠️ the EXISTING test at l.115 asserts the OLD comma-joined format and must be updated when the wire fix lands):
```python
    out = json.loads(tools.subscribe_events({"session_id": "ses_a", "event_types": ["session.created", "session.status"], "max_wait_seconds": 0.5}))
    assert out["status"] == "ok"
    assert captured["params"] == {"types": "session.created,session.status"}
    # ↑ after fix: assert list-of-tuples / repeated-key form, never comma-joined
```

**Live opt-in pattern** (test_subscribe_events.py lines 118–121; identical in test_answer_form.py lines 66–69 — use for `test_live_enum_contains_table`):
```python
@pytest.mark.skipif(os.environ.get("HERMES_OPENCODE_LIVE") != "1", reason="live test opt-in")
def test_live_subscribe_events():
    out = json.loads(tools.subscribe_events({"session_id": "nonexistent", "max_events": 1, "max_wait_seconds": 2}))
    assert out["status"] in {"ok", "error"}
```

**Secondary analog — fake REST for API-fallback paths** (`tests/test_answer_form.py` lines 9–26; use for WAKE-03 `test_form_check_error_unconfirmed`: fake `client.get` raising on `/session/{id}/form` → assert `form_confirmed: false`, never silent "not blocked"):
```python
def _mock_post(monkeypatch, status=200, body=None):
    calls = []
    class FakeResp:
        def __init__(self): self.status_code = status
        def raise_for_status(self):
            if self.status_code >= 400:
                raise httpx.HTTPStatusError("err", request=httpx.Request("POST", "/"), response=httpx.Response(self.status_code, text="bad"))
        def json(self): return body or {}
    class FakeClient:
        def __init__(self, *a, **kw): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def post(self, path, json=None):
            calls.append({"path": path, "json": json})
            return FakeResp()
    monkeypatch.setattr(tools._client, "build_client", lambda **kw: FakeClient())
    return calls
```

**Shared infra** (`tests/conftest.py` lines 8–11 repo-first import — automatic for any new test file; lines 14–18 `fixture_service` for tests needing a tmp service.json):
```python
REPO_PLUGIN_DIR = Path(__file__).resolve().parents[1] / "plugin"
INSTALLED_PLUGIN_DIR = Path.home() / ".hermes" / "plugins" / "hermes-opencode-bridge"
PLUGIN_DIR = REPO_PLUGIN_DIR if REPO_PLUGIN_DIR.is_dir() else INSTALLED_PLUGIN_DIR
sys.path.insert(0, str(PLUGIN_DIR))
```

**Markers** (`pytest.ini` lines 1–4; `live` marker exists for opt-in live tests; `smoke` is the HERMES_REAL_SMOKE=1 tier):
```ini
[pytest]
markers =
    smoke: live smoke tests (opt-in via HERMES_REAL_SMOKE=1)
    live: tests requiring live services (opt-in)
```

**If the WAKE-02 smoke is extended** (`tests/test_smoke_e2e.py`): `FORM_PROMPT` prescriptive-prompt pattern (lines 29–31) forces a real pending form live; `_wait_for_form` polling helper (lines 55–63); module-level `pytestmark` skipif (lines 21–25).

---

### `tests/fixtures/opencode_event_types_v2.4.5.json` (test fixture) — NEW

**No analog** — `tests/fixtures/` does not exist and no test in the repo loads a JSON fixture. Planner creates the directory. Content source: live `/openapi.json` dump of the 101-type `types` enum (probe script in RESEARCH §Code Examples 5; dump taken 2026-12-07 against v2.4.5). Frozen snapshot feeds the offline drift guard; the opt-in live probe (`HERMES_OPENCODE_LIVE=1`) remains the real-installation guard per PROJECT.md.

---

## Shared Patterns

### Tool return contract — JSON strings with `status` vocabulary
**Source:** `plugin/tools.py` (all handlers, e.g. l.170, 186, 193, 257, 508–521)
**Apply to:** every `tools.py` change (`watch_session`, `answer_form`, `subscribe_events`)
```python
return json.dumps({"status": "ok", ...})          # ok | error | armed | escalate
return json.dumps({"status": "error", "detail": ...})   # detail always present on error
```
WAKE-04 adds `rearm` ∈ {`"re-arm-fresh"`, `"drop"`} + `next_action` to `watch_session` armed-return and `answer_form` ok/escalate returns (D-03: exactly two enum values, no structured rearm object).

### Three-tier error handling
**Source:** `plugin/tools.py:187–197` (`answer_form`)
**Apply to:** all tools.py returns; watcher payload `detail` must stay bounded (200-char precedent l.190) and single-line (no raw `\n`).
```python
    except httpx.HTTPStatusError as e:
        detail = ""
        try:
            detail = e.response.text[:200]
        except Exception:
            detail = str(e)
        return json.dumps({"status": "error", "detail": f"rejected: {detail}", "http_status": e.response.status_code})
    except httpx.HTTPError as e:
        return json.dumps({"status": "error", "detail": str(e)})
    except Exception as e:
        return json.dumps({"status": "error", "detail": f"unexpected: {e}"})
```

### ID validation defense-in-depth (WR-01)
**Source:** `plugin/tools.py:21–53` (strict `ses_` at public boundary) + `plugin/watcher.py:49–58` (generic segment rule for direct invocation)
**Apply to:** keep for all path-interpolated ids; NEW params get type coercion only (`loop_through_blocked` bool; `types` whitelist is server-enforced by 400 — the client regression guard keeps the table honest).

### Single-line JSON stdout (wake contract)
**Source:** `plugin/watcher.py:193–195` (`main()` prints exactly one `json.dumps` line)
**Apply to:** WAKE-06 payload — essentials first (`status`, `matched`, `session_id`, `rearm`) because gateway `concise` mode guarantees only one line + failure tail; enrichment additive after.

### Deadline via `time.monotonic()`
**Source:** `plugin/watcher.py:131` (`deadline = time.monotonic() + max(timeout_ms, 1) / 1000.0`)
**Apply to:** loop-mode arc (D-05: ONE global budget) and the quiet-stream fix (deadline enforced every outer cycle incl. exception path, not only on yielded events).

### Runtime secrets — never hardcoded/logged
**Source:** `plugin/client.py:23–29` (`build_client` resolves password at runtime via `config.resolve_service`)
**Apply to:** live enum-guard test reads the password from the state file at runtime (RESEARCH §Code Examples 5); wake payloads never carry credentials (ASVS V4).

### Test tier split — offline default, live opt-in
**Source:** `tests/conftest.py` (repo-first import) + `pytest.ini` markers + skipif patterns (`test_subscribe_events.py:118`, `test_answer_form.py:66`, `test_smoke_e2e.py:21–25`)
**Apply to:** `tests/test_watcher.py` — offline fake-stream suite green by default (`python3 -m pytest tests/test_watcher.py -x`); live enum guard + live arm-time regressions behind `HERMES_OPENCODE_LIVE=1`; any smoke extension behind `HERMES_REAL_SMOKE=1`.

### Done-rule duplication — keep in sync
**Source:** `plugin/watcher.py:72–77` ↔ `plugin/tools.py:603–616` (identical `time.idle` after `time.busy` rule)
**Apply to:** any change to the done rule must touch both; WAKE-03's `form_confirmed` work should not diverge them.

### Tool registry frozen at 10 (D-01 constraint)
**Source:** `plugin/__init__.py:8–69` — 10 `ctx.register_tool` calls (health_check, list_sessions, list_pending_forms, answer_form, subscribe_events, launch_session, watch_session, close_session, oneshot_session, pilot_workflow); `delegate_new_session` (tools.py:1443) exists but is NOT registered.
**Apply to:** Phase 9 adds NO tool. `watch_session` is extended in place. (Research Assumption A1: D-01's "11 to 12 tools" arithmetic doesn't match the observed registry — planner confirms baseline with orchestrator before Phase 10; does not block Phase 9.)

---

## No Analog Found

| File | Role | Data Flow | Reason |
|------|------|-----------|--------|
| `tests/fixtures/opencode_event_types_v2.4.5.json` | test fixture / config | n/a (static snapshot) | No `tests/fixtures/` directory and no JSON-fixture-loading precedent anywhere in `tests/`. Planner creates the dir; content from the live `/openapi.json` probe (RESEARCH §Code Examples 5); offline guard test pattern still copies `test_subscribe_events.py` skipif/structure. |

## Planner Notes — Traps Found During Mapping

1. **`tests/test_subscribe_events.py:96–115` asserts the OLD wire format** (`captured["params"] == {"types": "session.created,session.status"}`). If the Pitfall-7 fix (repeated params) is folded into Phase 9 — recommended by Open Question 4 — this test AND `SUBSCRIBE_EVENTS_SCHEMA`'s description (schemas.py l.64) AND README l.77 ("comma-joined `types=` query param") must be updated in the same plan.
2. **`watcher.run()` signature** returns `(code, matched, detail)`; the WAKE-04/06 payload needs `fired_event`, `form_confirmed`, arc state (`last_status`, `blocked_reached`). Plan the signature/payload-builder change explicitly (RESEARCH §Code Examples 2–3 propose the shape) rather than smuggling state through `detail`.
3. **Wake `status` vocabulary (Assumption A2):** current stdout prints `matched|timeout|error` + separate `matched` field (watcher.py:193–195); D-07 says `done|blocked|timeout|error`. Research recommends unifying and keeping `matched` as additive alias — planner must pick one and document it.
4. **Repo-vs-installed drift (Pitfall 6):** `tools.py`, `watcher.py`, `README.md` differ between repo and `~/.hermes/plugins/hermes-opencode-bridge/` (repo ahead; installed copy lacks the arm-time check). Phase gate: sync repo→install → `diff -rq` clean (excl. `__pycache__`) → reload → tool-count gate → THEN live tests.
5. **`watch_session` return-shape decision (Open Question 5):** after Popen removal, `handle`/`pid` semantics change (no spawned process). Options: synthetic arm id + `pid: null` + `wake_requires` string. Must be decided before writing the schema description and README rewrite.
6. **`form.created` sessionID nesting:** live-verified at `data.form.sessionID` (not `data.sessionID`) — the watcher's session filter (watcher.py:152–154) must special-case it or blocked detection silently misses form events.
7. **Non-loop timeout/error `rearm` mapping (Assumption A3)** is not locked by any decision (D-06 locks mid-arc only); research recommends `drop` + re-judge `next_action` text for both.

## Metadata

**Analog search scope:** `plugin/` (watcher.py, tools.py ranges 1–60/150–274/330–529/598–627/1435–1493, schemas.py, client.py, __init__.py, README.md), `tests/` (test_subscribe_events.py, test_answer_form.py, test_smoke_e2e.py, conftest.py), `pytest.ini`. Git-tracked gate verified via `git ls-files` for every named analog path.
**Files scanned:** 10
**Pattern extraction date:** 2026-12-07
**Inputs:** `.planning/phases/09-event-watch-wake/09-CONTEXT.md` (decisions D-01..D-08), `09-RESEARCH.md` (WAKE-01..06, live-enum findings, pitfalls 1–7, code examples 1–5)
