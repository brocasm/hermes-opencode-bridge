# Phase 14: Read-Only Session Messages Tool - Pattern Map

**Mapped:** 2026-12-12
**Files analyzed:** 8 (repo-tracked; the installed-tree README is a deployment copy covered by rsync — see Shared Patterns "Doc surfaces")
**Analogs found:** 8 / 8 (all exact — every pattern exists as shipped code in this repo)

> All analog paths below are git-TRACKED (`git ls-files` verified). The installed tree
> (`~/.hermes/plugins/hermes-opencode-bridge/`) is deployment-only and is never a pattern
> source or an edit target (plugin/README.md:216 "the install root is a deployment target
> and is never edited directly").

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|-------------------|------|-----------|----------------|---------------|
| `plugin/tools.py` — new `read_session_messages` handler + helpers | service (tool handler) | request-response (GET-only, single fetch) | same file: `health_check` :74-86 (envelope), `list_pending_forms` :138-176 (validate→GET→unwrap), `_last_assistant_text` :1540-1555 (message-route fetch) | exact |
| `plugin/schemas.py` — new `READ_SESSION_MESSAGES_SCHEMA` | config (schema dict) | request-response | same file: `SUBSCRIBE_EVENTS_SCHEMA` :58-68 (multi-param + defaults), `FORM_SCHEMA` :37-42 (flat-dict convention) | exact |
| `plugin/__init__.py` — 13th `ctx.register_tool` call | route (registration) | request-response | same file: `register(ctx)` :8-20 (verbatim registration shape) | exact |
| `tests/test_read_session_messages.py` — NEW named test file | test | request-response (offline FakeClient) | `tests/test_list_sessions.py` :9-23 (FakeClient harness); `tests/test_watcher.py` :256-270 (message-route fake branch + recorders) + :399-409 (`_message_entry` fixture base) | exact |
| `tests/test_install.py` — registration count 12 → 13 | test | request-response | same file: `test_register_exposes_tool` :27-45 (`assert len(calls) == 12` + per-index name assertions) | exact |
| `plugin/README.md` — tool count 13, new tool section, baseline grep 12→13 | docs (config surface) | n/a | same file: :7 (count line), :26-38 (Tools overview list), per-tool sections (:228+), :218 (suite baseline), :223 (tool-baseline grep) | exact |
| `plugin/COVERAGE.md` — message-route row (:15) | docs (route ledger) | n/a | same file: row :15 (current WAKE-12 reason — extend, do not replace) | exact |
| `README.md` (root) — "12 tools" line :7 | docs | n/a | same file: :7 (count sentence; planner decision per RESEARCH Open Questions Q3 — recommendation: update) | exact |

**No new directories, no new dependencies** (RESEARCH Standard Stack: httpx/pydantic/pytest all present; no installs this phase).

---

## Pattern Assignments

### `plugin/tools.py` — `read_session_messages` handler (service, request-response)

**Analogs:** `plugin/tools.py` itself — three shipped precedents compose into the new handler.

**Imports pattern** (lines 1-22) — stdlib `json`/`re` + `httpx` + dual-import client:
```python
"""Tool handlers for hermes-opencode-bridge."""
import json
import re
import httpx

try:
    from . import client as _client
    from . import config as _config
    from . import session_state as _session_state
except ImportError:
    import client as _client
    import config as _config
    import session_state as _session_state
```
No new imports needed — `json`, `re`, `httpx`, `_client` all already present at module top.

**Tool-shell envelope** (lines 74-86, `health_check`) — every registered tool returns a JSON string, never raises:
```python
def health_check(params: dict | None = None, **kwargs) -> str:
    try:
        with _client.build_client() as c:
            resp = c.get("/session")
            resp.raise_for_status()
            data = resp.json()
            items = data.get("data", []) if isinstance(data, dict) else data
            count = len(items) if isinstance(items, list) else None
            return json.dumps({"status": "ok", "session_count": count})
    except httpx.HTTPError as e:
        return json.dumps({"status": "error", "detail": str(e)})
    except Exception as e:
        return json.dumps({"status": "error", "detail": f"unexpected: {e}"})
```
The new handler wraps ALL steps (validate → one GET → unwrap → filter → sort → slice → serialize) in this exact two-branch `except` envelope (D-07; AC5 no-crash).

**Validation-before-interpolation** (lines 138-145, `list_pending_forms` head) — catalog tool receives arbitrary caller input; STRICT gate runs before ANY URL interpolation (D-06, T-10-17):
```python
def list_pending_forms(params: dict | None = None, **kwargs) -> str:
    params = params or {}
    session_id = params.get("session_id") or kwargs.get("session_id")
    if not session_id:
        return json.dumps({"status": "error", "detail": "session_id is required"})
    err = _validate_session_id(session_id)
    if err:
        return json.dumps({"status": "error", "detail": err})
```
The validators themselves (lines 34-57) — reuse `_validate_session_id` verbatim; do NOT use `_validate_generic_id` for catalog input (it is reserved for internal/server-returned ids per the `_last_assistant_text` docstring convention :1543-1545):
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

**Single-GET message-route fetch + unwrap** (lines 1550-1555, `_last_assistant_text` core) — the exact fetch shape D-05 locks (no query params; note the watcher's `?order=desc` is a wake-path precedent ONLY):
```python
    with _client.build_client() as c:
        resp = c.get(f"/session/{session_id}/message")
        resp.raise_for_status()
        payload = resp.json()
        items = payload.get("data", []) if isinstance(payload, dict) else payload
```
The unwrap handles both the `{data: [...]}` envelope and a bare list (RESEARCH: envelope is `{data, cursor}`).

**Message-shape docstring to mirror (NOT reuse)** (lines 1514-1537, `_extract_final_text`) — copy the DOCUMENTED shape and the `"\n"` join precedent, but the helper's selection predicate (finish gate :1527, `reversed()` :1524, per-part `.strip()` :1532) is locked OUT by D-03/D-04/NEG-4:
```python
def _extract_final_text(messages: list) -> str | None:
    """Last non-empty assistant text part from a session message list.

    Message shape (verified live against GET /api/session/{id}/message):
    ``{type: "assistant", finish: <str|null>, content: [{type, text}, ...]}``
    — text parts only (reasoning/tool parts carry no final answer). Returns
    None when no finished assistant text exists yet.
    """
    ...
        texts = [str(p.get("text") or "").strip() for p in content
                 if isinstance(p, dict) and p.get("type") == "text" and p.get("text")]
        texts = [t for t in texts if t]
        if texts:
            return "\n".join(texts)   # :1536 — the "\n" separator precedent (D-01)
```
Differences the new handler MUST implement (D-01 vs this helper): parts VERBATIM (no `.strip()`), no `finish` gate, no `reversed()` — client-side sort by `(time.created, id)` desc is the ordering contract (D-10).

**Error handling** — two-layer convention, both branches of the envelope plus structured validation errors before any request:
```python
    except httpx.HTTPError as e:                                  # server 404/non-200 (AC5)
        return json.dumps({"status": "error", "detail": str(e)})
    except Exception as e:                                       # no crash, ever
        return json.dumps({"status": "error", "detail": f"unexpected: {e}"})
```
Richer variant if a bounded server-body detail is wanted (lines 209-217, `answer_form`): `e.response.text[:200]` bounded to 200 chars with `http_status` additive key — optional; D-07 bounds the shape, `detail` must stay free of message content (Security Domain: no content leakage).

**Placement:** beside the existing tool shells in `tools.py`; D-04 forbids refactoring `_extract_final_text`/`_last_assistant_text`/watcher enrichment (NEG-4). New private helpers (text extraction, sort key, idle filter) may live as module-private functions in the same file — follow the `_`-prefix convention (:1504 `_slugify`, :1514 `_extract_final_text`).

---

### `plugin/schemas.py` — `READ_SESSION_MESSAGES_SCHEMA` (config, request-response)

**Analog:** `plugin/schemas.py` — `SUBSCRIBE_EVENTS_SCHEMA` (:58-68) is the closest multi-parameter schema with defaults + per-property descriptions; `FORM_SCHEMA` (:37-42) shows the minimal flat shape.

**Flat-dict convention** (lines 37-42) — this is what the installed gateway consumes; NOT the Hermes docs' `{name, description, parameters}` example shape (RESEARCH Pattern 5):
```python
FORM_SCHEMA = {
    "type": "object",
    "properties": {"session_id": {"type": "string", "description": "OpenCode session id"}},
    "required": ["session_id"],
    "description": "List pending ask-user forms for a session",
}
```

**Multi-param + defaults convention** (lines 58-68 excerpt, `SUBSCRIBE_EVENTS_SCHEMA`):
```python
SUBSCRIBE_EVENTS_SCHEMA = {
    "type": "object",
    "properties": {
        "session_id": {"type": "string", "description": "OpenCode session id (ses_... — a herdr workspace id like w14 is NOT a session id and yields count 0)"},
        "max_events": {"type": "integer", "default": 20, "description": "max events to collect"},
        ...
    },
    "required": ["session_id"],
    "description": "...",
}
```
Conventions to copy: `default:` per optional property; `required: ["session_id"]`; each property carries a `description` with the contract caveat inline (e.g. the ses_-prefix warning). The top-level `description` doubles as the Tool Search keyword surface — include discoverable keywords ("read", "session messages", "transcript", "history") within DOE-01 bounds, and state the two documented limitations (single default first page; in-inbox messages not included) per RESEARCH Pitfalls 7/10.

**Placement:** append after `PILOT_WORKFLOW_SCHEMA` (:150-161) or beside the read-oriented schemas; module-level dict assignment, no pydantic model needed for the schema itself (pydantic models in this file are response-shape helpers — the new tool's response shape is pinned by named tests instead, per D-07 discretion).

---

### `plugin/__init__.py` — 13th registration (route, request-response)

**Analog:** `plugin/__init__.py` — all 12 shipped registrations follow one verbatim shape.

**Registration pattern** (lines 8-20):
```python
def register(ctx):
    ctx.register_tool(
        name="health_check",
        toolset="hermes_opencode_bridge",
        schema=schemas.HEALTH_CHECK_SCHEMA,
        handler=tools.health_check,
    )
    ctx.register_tool(
        name="list_sessions",
        toolset="hermes_opencode_bridge",
        schema=schemas.SESSION_SCHEMA,
        handler=tools.list_sessions,
    )
```
New call (RESEARCH Code Examples, verbatim shape):
```python
    ctx.register_tool(
        name="read_session_messages",
        toolset="hermes_opencode_bridge",
        schema=schemas.READ_SESSION_MESSAGES_SCHEMA,
        handler=tools.read_session_messages,
    )
```
Append as the 13th call inside `register(ctx)` (currently ends at :81 with `pilot_workflow`). Import block (:2-5) unchanged — `schemas, tools` already imported.

**Count gate:** `grep -v '^\s*#' plugin/__init__.py | grep -c 'ctx.register_tool('` must read **13** after this edit (plugin/README.md:223 baseline check; DOE-08/AC8).

---

### `tests/test_read_session_messages.py` — NEW named test file (test, request-response offline)

**Analogs:** `tests/test_list_sessions.py` (minimal FakeClient harness) + `tests/test_watcher.py` (message-route branch + fixture) + zero-POST precedents.

**FakeClient harness** (tests/test_list_sessions.py:9-23) — monkeypatch the TOOLS seam (`tools._client`, not `watcher._client` — RESEARCH Pattern 4 warning: "do not cross wires"):
```python
import json
import os
import httpx
import pytest

import tools


def _mock_client(monkeypatch, payload, status=200):
    class FakeResp:
        def __init__(self):
            self.status_code = status
        def raise_for_status(self):
            if self.status_code >= 400:
                raise httpx.HTTPStatusError("err", request=httpx.Request("GET", "/"), response=httpx.Response(self.status_code))
        def json(self):
            return payload
    class FakeClient:
        def __init__(self, *a, **kw): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def get(self, path): return FakeResp()
    monkeypatch.setattr(tools._client, "build_client", lambda **kw: FakeClient())
```
For the new suite, extend this with request recorders (get_paths, posts, message_attempts) — the watcher fake (:188-193) is the recorder precedent:
```python
        # WAKE-12 (13-03): /message route state + recorders (additive).
        self.message_attempts = 0
        self.message_requests = []
```

**Message-route fake branch discipline** (tests/test_watcher.py:256-270) — query-stripped exact-suffix match BEFORE the generic fallback, raw path recorded so query params are observable (the new tool must prove NO query params — D-05):
```python
        # WAKE-12 (13-03): GET /session/<id>/message?order=desc — the
        # parent_last_message enrichment source. Matched on the QUERY-STRIPPED
        # path suffix BEFORE the generic /session/<id> fallback below, so a
        # /message GET can never be served the session payload. The RAW path
        # (query included) is recorded so the ?order=desc pin is observable.
        _raw = path.split("?", 1)[0]
        if _raw.endswith("/message"):
            self.message_attempts += 1
            self.message_requests.append(path)
            ...
            return _FakeResp(
                payload={"data": self.messages if self.messages is not None else []},
                status=self.messages_status)
```
The new fake records the raw path; a test asserts `len(fake.get_paths) == 1` and the path equals `/session/ses_x/message` exactly (no `?`, no second call) — NEG-7 request-count proof.

**Fixture base — `_message_entry`** (tests/test_watcher.py:399-409) — the Wave-0 fixture MUST be richer: this base has NO timestamp, NO tool parts, NO idle row, NO user top-level text:
```python
def _message_entry(entry_id, text, entry_type="assistant"):
    """One GET /session/<id>/message ``data`` entry (WAKE-12 / 13-03). ..."""
    return {"id": entry_id, "type": entry_type,
            "content": [{"type": "text", "text": text}]}
```
New fixture additions (RESEARCH Wave-0 Gaps + Pitfalls 1-3): `"time": {"created": <epoch_ms>}` on every entry; tool parts `{"type": "tool", "id": ..., "name": ..., "state": {"status": ...}}` (status INSIDE `state` — A2); a synthetic `{"type": "idle", ...}` row; a user entry with TOP-LEVEL `"text"` string (A4); a multi-text-part assistant entry; a >1000-char text entry (NEG-2).

**Zero-POST assertion** (DOE-06/NEG-1) — shipped precedent, e.g. tests/test_permission_gate.py:322-323 and tests/test_w13_validation_gaps.py:95:
```python
    assert fake.permission_posts == [], "destructive gate must never POST"
    assert fake.posts == []
```
New suite template: `assert fake.posts == []` plus `assert len(fake.message_attempts) == 1` after every successful call, and `fake.get_paths == [] and fake.posts == []` after invalid-shape-id calls (ZERO requests on validation failure — AC5; precedent tests/test_permission_gate.py:1096 `assert fake.get_paths == [] and fake.posts == []`).

**Live-test skip convention** (tests/test_list_sessions.py:65-68) if any live opt-in node is added:
```python
@pytest.mark.skipif(os.environ.get("HERMES_OPENCODE_LIVE") != "1", reason="live test opt-in")
```
(Not required — the whole phase is offline-testable per RESEARCH Validation Architecture.)

**Test command** (worktree-corrected — Pitfall 8: worktree has NO `.venv`):
```bash
cd /root/workspace/hermes-opencode-bridge-wt-phase14
env -u PYTHONPATH /root/workspace/hermes-opencode-bridge/.venv/bin/python -m pytest tests/test_read_session_messages.py -x
env -u PYTHONPATH /root/workspace/hermes-opencode-bridge/.venv/bin/python -m pytest tests/ -x   # full: baseline 332 passed / 16 skipped + new
```

---

### `tests/test_install.py` — registration count update 12 → 13 (test, request-response)

**Analog:** same file — `test_register_exposes_tool` (:20-45) IS the count assertion that must change in the SAME plan that registers the tool (RESEARCH Wave-0 Gaps).

**Count assertion pattern** (lines 27-45):
```python
    calls = []

    class FakeCtx:
        def register_tool(self, **kwargs):
            calls.append(kwargs)

    mod.register(FakeCtx())
    # D-02 locked tool-count contract: exactly 12 registered tools since
    # phase 10-02 (cancel_watch + list_watches added; permission tools stay
    # CLI-only, never registered). Phase 12's deploy gate asserts this count.
    assert len(calls) == 12
    assert calls[0]["name"] == "health_check"
    assert callable(calls[0]["handler"])
```
Update: `assert len(calls) == 13` + refresh the comment (phase-14 DOE-08/AC8 supersedes the phase-10 D-02 "12" lock — cite it) + optionally a `calls[12]["name"] == "read_session_messages"` assertion appended after `calls[10]` (`oneshot_session`, :71) — note `calls[11]` is `pilot_workflow` and is not currently asserted by name; the executor may pin it while there.

**Repo-first import convention** (lines 4-10) — already in place; do not change:
```python
REPO_PLUGIN_DIR = Path(__file__).resolve().parents[1] / "plugin"
...
sys.path.insert(0, str(PLUGIN_DIR))
```
(same convention as tests/conftest.py:8-11 — the worktree's code is what gets exercised.)

---

### `plugin/README.md` — doc surface (docs)

**Analog:** same file — four locations to update (RESEARCH Pitfall 11):

1. **:7** count line: `- __init__.py — \`register(ctx)\` registering 12 tools` → `13 tools`
2. **:26-38** Tools overview list — add one bullet per existing style (e.g. `- \`list_pending_forms\` — list pending ask-user forms for a session.`); new bullet: `read_session_messages` one-liner within DOE-01 bounds.
3. **Per-tool section** — follow the `## close_session` (:228-237) / `## oneshot_session` (:239-244) section shape: signature line, `### Parameters`, `### Behavior` with the JSON contract; state the two limitations (default first page only; in-inbox messages excluded) per Pitfalls 7/10.
4. **:223** tool-baseline grep: `must be **12**` → `must be **13**` in both tracked and installed `__init__.py`.
5. **:218** suite baseline ("242 passed, 16 skipped") — OPTIONAL hygiene only (CONTEXT deferred; measured baseline is 332/16; DOE-08 mandates the tool-count update, not this line).

**Deployment note (:216, :220-222):** the installed-tree README is an rsync copy — update via the documented flow only, never by hand-editing the install root:
```
rsync -a --exclude '__pycache__' plugin/ "$HOME/.hermes/plugins/hermes-opencode-bridge/"
diff -rq plugin/ "$HOME/.hermes/plugins/hermes-opencode-bridge/" -x __pycache__   # must print nothing
```

---

### `plugin/COVERAGE.md` — route-ledger row (docs)

**Analog:** same file — row :15 (the message route, currently INTEGRATE with the WAKE-12 wake-enrichment reason).

**Row to EXTEND (not replace)** — the row documents the route's consumers; the tool is a second consumer:
```markdown
| session messages (`GET /session/{id}/message`) | INTEGRATE | parent-supervising wake enrichment (WAKE-12/13-03): reads the parent's newest assistant `type:text` parts with `?order=desc` to populate `parent_last_message` + `parent_last_message_id` — bounded to 600 code points with CR/LF stripped, synthetic `idle` entries and `reasoning` parts skipped, omission-only on failure (never a retry, never a fabricated value) |
```
Append (same cell): the `read_session_messages` tool surface — one GET, no query params, client-side newest-first sort, idle excluded, verbatim text, GET-only/never writes. Keep the ledger style ("Rows describe the OpenCode server capability, not a specific plan", :5).

---

### `README.md` (root) — count line (docs)

**Analog:** same file :7:
```markdown
Launches and pilots OpenCode sessions from Hermes: ... Built as a Hermes plugin with 12 tools exposed via the `hermes_opencode_bridge` toolset.
```
`12 tools` → `13 tools` (RESEARCH Open Questions Q3 recommendation: update for consistency — the count is a published contract per the 10-08 lineage; planner confirms in the doc task). Optionally extend the Overview sentence list with "read-only session transcript retrieval".

---

## Shared Patterns

### Validation before ANY URL interpolation (applies to: tools.py handler)
**Source:** `plugin/tools.py:138-145` (`list_pending_forms` head) + validators :34-44.
```python
    session_id = params.get("session_id") or kwargs.get("session_id")
    if not session_id:
        return json.dumps({"status": "error", "detail": "session_id is required"})
    err = _validate_session_id(session_id)
    if err:
        return json.dumps({"status": "error", "detail": err})
```
Rule: strict `^ses_[A-Za-z0-9_-]+$` gate FIRST → structured error → ZERO requests on failure. `_validate_generic_id` is for internal/server-returned ids only (D-06).

### Structured error / empty-result convention (applies to: tools.py handler; pinned by named tests)
**Source:** `plugin/tools.py:74-86` envelope + :138-176.
- Failure: `json.dumps({"status": "error", "detail": ...})` — invalid id, invalid limit (bool/float/string/≤0 — check `isinstance(limit, bool)` FIRST, Pitfall 5), invalid role, server 404/non-2xx, unexpected exception.
- Empty (never fabricated — NEG-3): full mode empty session → `{"status": "ok", "session_id": ..., "messages": [], "count": 0}`; `last_text_only` with no assistant text → `{"status": "empty", "session_id": ...}` (no `text`/`created`/`message_id` keys). Exact key sets within D-07 bounds are planner discretion; named tests pin whichever ships.

### HTTP transport (applies to: tools.py handler — reuse, do not rebuild)
**Source:** `plugin/client.py:23-29` via `_client.build_client()` — runtime service.json Basic auth, `/api` base_url, 10s timeout; password never logged (client.py:4-5). The handler opens exactly one client context per call (D-05/NEG-7).

### Offline test seam (applies to: tests/test_read_session_messages.py)
**Source:** `tests/test_list_sessions.py:9-23` + `tests/test_watcher.py:188-193,256-270` + zero-POST precedents (`tests/test_permission_gate.py:322-323`, `tests/test_w13_validation_gaps.py:95`, `tests/test_permission_gate.py:1096`).
Rules: patch `tools._client.build_client` (NEVER `watcher._client` — separate seams); recorders for `get_paths`/`posts`/attempt count; query-stripped suffix branch before generic fallback; `fake.posts == []` on every read-only path; `len(fake.get_paths) == 1` for the one-GET proof; invalid-shape tests assert `fake.get_paths == []`.

### Doc-sync across four surfaces + both trees (applies to: all doc files)
**Source:** RESEARCH Pitfall 11 + `plugin/README.md:216-223`.
Surfaces: plugin/README.md (:7 count, Tools list, new section, :223 grep), plugin/COVERAGE.md (:15 row), root README.md (:7), installed tree (rsync deploy — never hand-edited). Gate: `grep -v '^\s*#' plugin/__init__.py | grep -c 'ctx.register_tool('` → 13 in BOTH trees; `diff -rq` clean after rsync.

### TDD evidence + suite floor (applies to: every task)
**Source:** CONTEXT carried-locks + RESEARCH Validation Architecture.
- RED→GREEN commits per task, evidence under `.gsd/tdd-evidence/14-NN/`; atomic commits with explicit pathspecs.
- Floor: 332 passed / 16 skipped baseline + new tests (floors grow only); quick command per file, full suite at every task boundary (~30s).
- Interpreter: `/root/workspace/hermes-opencode-bridge/.venv/bin/python` (3.14.9) with worktree CWD; `env -u PYTHONPATH`; never system python3 (ABI mismatch, Pitfall 8).

### Anti-patterns (locked out — do not implement)
- Reusing `_extract_final_text` / `_last_assistant_text` / watcher `_parent_last_message` for selection or order (D-03/D-04/NEG-4 — finish gate, strip, `reversed()`, 600-code-point bounds are all wrong contracts here).
- `?order=desc` / `?limit=` / `?type=` query params (D-05); a second GET / retry / polling (NEG-7).
- Trusting server arrival order (default order not guaranteed desc — D-10 client-side stable sort by `(time.created, id)` desc IS the contract).
- Idle-inclusion or reasoning-exposure parameters (DOE-01 parameter lock; D-11/D-12).
- Fabricated fields on degradation (NEG-3); disk persistence / logging of message text (NEG-6).
- Hand-editing the installed tree (deployment-only; repo → rsync → reload → verify).

## No Analog Found

None — every file in the phase has an exact shipped analog in the tracked repo. The only
novel surface is the Wave-0 test fixture (richer than `_message_entry`), and its base shape
IS an analog (tests/test_watcher.py:399-409) extended per RESEARCH Wave-0 Gaps.

## Metadata

**Analog search scope:** `plugin/` (tools.py, __init__.py, schemas.py, client.py, README.md, COVERAGE.md), `tests/` (test_list_sessions.py, test_watcher.py, test_install.py, test_permission_gate.py, test_w13_validation_gaps.py, test_tree_watch.py), root `README.md`; git-tracked status verified via `git ls-files` for all 13 named analog paths.
**Files scanned:** 8 phase files classified; 6 analog source files read in full/targeted ranges (no re-reads).
**Pattern extraction date:** 2026-12-12
**Baseline note:** suite floor measured at research time = 332 passed / 16 skipped (worktree CWD, main-repo venv); plugin/README.md:218 "242 passed" is stale (optional hygiene, not a gate).
