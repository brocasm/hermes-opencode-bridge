# Phase 10: Watch Lifecycle Ops - Pattern Map

**Mapped:** 2026-12-08
**Files analyzed:** 13 (10 pattern targets + 3 deletion targets; +2 unchanged references, +1 planning artifact noted)
**Analogs found:** 10 / 10 pattern targets (every target has a concrete in-repo analog; all analog paths verified git-tracked on `dev` @ `8b5590a`)

> **Tracked-source gate:** every analog below is `git ls-files`-tracked repo source. The installed plugin mirror (`~/.hermes/plugins/hermes-opencode-bridge/`) is a deployment, NEVER an analog source — `tests/conftest.py:8-11` already enforces repo-first import.

## File Classification

| # | New/Modified File | Action | Role | Data Flow | Closest Analog | Match Quality |
|---|-------------------|--------|------|-----------|----------------|---------------|
| 1 | `plugin/watcher.py` | MODIFY | service (finite SSE waiter process) | event-driven (SSE) + file-I/O (registry/cursor) + request-response (API fallback) | itself (Phase 9 contract) + `scripts/session_tree.jq` + `scripts/form_sweep.sh` (tree semantics to port) + `plugin/tools.py:818-854` (state-dir/lock) | exact (self-extension) |
| 2 | `plugin/tools.py` | MODIFY | controller (tool handlers + CLI dispatch) | request-response (JSON-string returns) | itself: `watch_session` (447-639), `list_pending_forms` (120-158), `answer_form` (161-205), `_watch_main`+dispatch (1594-1611), `_ensure_bridge_workspace` (818-854) | exact (self-extension) |
| 3 | `plugin/__init__.py` | MODIFY | config/wiring (tool registration) | request-response | itself: `register(ctx)` block (8-69), 10 `ctx.register_tool` calls (count verified) | exact |
| 4 | `plugin/schemas.py` | MODIFY | model (JSON-schema dicts + pydantic) | request-response (validation) | itself: `WATCH_SESSION_SCHEMA` (101-113), `ANSWER_SCHEMA` (44-56), `CLOSE_SESSION_SCHEMA` (91-99) | exact |
| 5 | `plugin/COVERAGE.md` | CREATE (move + extend) | documentation (route-contract ledger) | file-I/O | `.planning/phases/09-event-watch-wake/COVERAGE.md` (the file being moved; table format lines 7-25) | exact (move source) |
| 6 | `plugin/README.md` | MODIFY | documentation | n/a | itself: line 7 ("registers 10 tools"), watch section (127-173), gate line 186 (tool baseline = 10), line 142 ("no cancel tool yet (Phase 10)") | exact (self-update) |
| 7 | `tests/test_registry.py` | CREATE | test | unit (fake client + tmp_path FS) | `tests/test_watcher.py` (`_mock_watcher` 115-124, `_FakeWatcherClient` 54-112) + `tests/conftest.py:14-18` (`fixture_service` tmp_path pattern) | role-match |
| 8 | `tests/test_tree_watch.py` | CREATE | test | unit (pure-function resolver) | `tests/test_session_tree_jq.py` (port the 7 cases 56-86; same `sessions()` fixture 28-42) | exact (port source) |
| 9 | `tests/test_permission_gate.py` | CREATE | test | unit (fake client capturing POSTs) | `tests/test_answer_form.py` (`_mock_post` 9-26; reply path/body assertions 29-35) | role-match |
| 10 | `tests/test_watcher.py` | MODIFY | test | unit | itself: `_mock_watcher` infra + `test_payload_contract` (756-812, additive key-order oracle) | exact (self-extension) |
| 11 | `scripts/session_tree.jq` | DELETE on WAKE-10 | utility | transform | (deletion target — semantics productized into `watcher.py`; header note in `form_sweep.sh:4-5`) | n/a (terminal) |
| 12 | `scripts/form_sweep.sh` | DELETE on WAKE-10 | utility | event-driven sweep loop | (deletion target — E-19/E-20: must not double-watch the tree) | n/a (terminal) |
| 13 | `tests/test_session_tree_jq.py` | DELETE with #11/#12 | test | unit | (port its 7 cases to `tests/test_tree_watch.py` FIRST — RESEARCH Pattern 3) | n/a (terminal) |

**Unchanged references (do NOT plan edits):** `plugin/client.py` (reuse `build_client` for permission/log probes), `plugin/config.py` (state-dir convention, lines 22-23).

**Planning artifact (not a source pattern target):** `.planning/REQUIREMENTS.md` — D-01 adds WAKE-10/WAKE-11 rows; the planner owns this, traceability anchors for PLAN frontmatter.

---

## Pattern Assignments

### 1. `plugin/watcher.py` (service, event-driven + file-I/O) — the phase's core extension

**Analog:** itself — the Phase 9 contract is frozen and extended ADDITIVELY only (D-08 precedent: `matched` alias added without breaking `done|blocked|timeout|error`).

**Imports pattern** (lines 32-41) — keep; add `os`, `tempfile`, `pathlib.Path` for registry/cursor:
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

**Event tables** (lines 47-66) — "the same real-event enum as WAKE-01 — no phantom types" (D-04). `permission.asked` is ALREADY in `BLOCKED_EVENTS` — GATE-01 detection needs no new subscription:
```python
DONE_EVENTS = {
    "session.execution.succeeded": "done",
    "session.execution.failed": "done",
    "session.execution.interrupted": "done",
}
BLOCKED_EVENTS = {
    "form.created": "blocked",
    "permission.asked": "blocked",
}
RESOLUTION_EVENTS = {"form.replied", "form.cancelled", "permission.replied"}
```

**Status→rearm/next_action maps** (lines 98-112) — extension points: add `stale` and `cancelled` members (both `rearm: "drop"`, discretion A4) + plugin-authored `next_action` constants:
```python
_REARM_BY_STATUS = {
    "done": "drop",
    "blocked": "re-arm-fresh",
    "timeout": "drop",
    "error": "drop",
}
_NEXT_ACTION_BY_STATUS = {
    "done": "Do not re-arm; read the session outcome (list_sessions / session messages).",
    "blocked": "Call list_pending_forms(session_id), then answer_form(...), then re-arm the watch.",
    "timeout": "Inspect the session state and decide explicitly whether to re-arm.",
    "error": "Fix connectivity or the session id, then re-arm deliberately.",
}
```

**Id guard** (lines 134-143) — defense-in-depth WR-01; `watch_id` sanitization for registry filenames follows this exact shape; `requestID` gets a `^per` variant (live `Permission.ID` pattern):
```python
_GENERIC_ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")

def _validate_session_id_generic(session_id) -> str | None:
    if not isinstance(session_id, str) or not _GENERIC_ID_RE.match(session_id):
        return f"session_id {session_id!r} has invalid format"
    return None
```

**Tree fan-out reuse** (lines 146-164) — `_event_session_id` filters SSE events to a session; WAKE-10 generalizes the equality check to set membership `{root ∪ descendants}`:
```python
def _event_session_id(event):
    """Session id carried by an SSE event, or None.

    Live-verified v2.4.5: most events nest the id at ``data.sessionID``,
    but ``form.created`` nests it at ``data.form.sessionID`` — without the
    fallback, blocked detection would silently never match.
    """
    ...
    sid = data.get("sessionID")
    if sid is not None:
        return sid
    form = data.get("form")
    if isinstance(form, dict):
        return form.get("sessionID")
    return None
```

**SSE reader** (lines 288-316) — `_iter_sse` is the structural analog for the WAKE-09 log-replay reader (same `client.stream` + `iter_lines` + `data: ` prefix parsing). Keep invariants: repeated `("types", t)` tuples (line 301 — comma-joined = HTTP 400), per-line deadline check BEFORE skip logic (lines 307-308), comment/heartbeat lines skipped (line 309), `SSE_READ_TIMEOUT_S = 25.0` (line 85, above the 15 s server heartbeat):
```python
params = [("types", t) for t in types] if types else []
with client.stream("GET", "/event", params=params,
                   timeout=httpx.Timeout(connect=5.0, read=SSE_READ_TIMEOUT_S,
                                         write=None, pool=5.0)) as resp:
    resp.raise_for_status()
    for line in resp.iter_lines():
        if deadline is not None and time.monotonic() >= deadline:
            raise _DeadlineReached()
        if not line or line.startswith(":") or not line.startswith("data: "):
            continue
        try:
            ev = json.loads(line[6:])
        except Exception:
            continue
        if isinstance(ev, dict):
            yield ev
```

**Retry/unconfirmed discipline** (lines 216-241) — `_pending_form_state` returns `(has_form, confirmed)`; failed checks are NEVER a silent "no form". The arm-time tree sweep (forms AND permissions, root + descendants) generalizes this: a failed permission check must surface as degraded coverage in the payload (D-05/D-12), not silence:
```python
_FORM_CHECK_ATTEMPTS = 2

def _pending_form_state(client, session_id):
    """Pending-form check returning ``(has_form, confirmed)`` (D-07/T-9-04)."""
    bad = _validate_session_id_generic(session_id)
    if bad:
        return (False, False)
    for _ in range(_FORM_CHECK_ATTEMPTS):
        try:
            resp = client.get(f"/session/{session_id}/form")
            resp.raise_for_status()
            payload = resp.json()
            items = payload.get("data", []) if isinstance(payload, dict) else payload
            return (bool(items), True)
        except Exception:
            continue
    return (False, False)
```

**API-fallback precedence** (lines 244-267) — `_check_api`: blocked evaluated FIRST (a form-suspended session can carry `time.idle`); unconfirmed blocked → tentative `("blocked", False)` fail-open. WAKE-11 stale check slots in beside this WITHOUT coupling to the SSE error budget (Pitfall 5): polls `GET /session/{id}` on its own cadence, age = `now_ms − time.updated`.

**Payload builder** (lines 524-570) — `_build_payload` emits the contractual ten keys essentials-first (lines 552-563), then appends additive enrichment AFTER (lines 564-569). Phase 10 fields (`gate`, `catchup`, `tree`, `auto_answered`, `permission_id`, stale detail) go in the additive tail — NEVER inside the ten:
```python
payload = {
    "status": status,
    "matched": result.get("matched"),
    "session_id": session_id,
    "rearm": _REARM_BY_STATUS.get(status, "drop"),
    "fired_event": result.get("fired_event"),
    "outcome": result.get("outcome"),
    "form_confirmed": result.get("form_confirmed"),
    "until": until,
    "detail": _safe_line(result.get("detail")),
    "next_action": next_action,
}
if result.get("loop_through_blocked"):
    # Additive arc enrichment, single-line safe (D-04): the contractual
    # snapshot above stays first and unchanged.
    payload["loop_through_blocked"] = True
    payload["last_status"] = result.get("last_status")
    payload["blocked_reached"] = result.get("blocked_reached")
```

**CLI + single-line stdout** (lines 573-589) — `main()` adds `--watch-id`, `--tree`, `--stale-after-ms` (default 1800000, D-07) beside the existing four flags; the `print(json.dumps(...))` on line 588 is the contractual wake channel (exactly one line):
```python
def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--session-id", required=True)
    parser.add_argument("--until", default="done,blocked",
                        help="comma-separated statuses (done,blocked,...)")
    parser.add_argument("--timeout-ms", type=int, default=1800000)
    parser.add_argument("--loop-through-blocked", action="store_true", ...)
    args = parser.parse_args(argv)
    until = [u.strip() for u in str(args.until).split(",") if u.strip()]
    code, result = run(args.session_id, until, args.timeout_ms,
                       loop_through_blocked=args.loop_through_blocked)
    # Exactly one stdout line: the wake payload the gateway delivers.
    print(json.dumps(_build_payload(result, args.session_id, until)))
    return code
```

**Exit codes stay 0/2/3** (docstring lines 25-26; `run()` line 366): `stale` and `cancelled` are additive *status values* on exit 2 (D-08) — never code 4. `stale` wake: `{"status": "stale", "detail": "no update for N min (frozen?)", "rearm": "drop", "next_action": <plugin-authored frozen-session guidance>}` (RESEARCH Pattern 4).

**Tree semantics to PORT (do not re-invent, D-04)** — from `scripts/session_tree.jq` lines 14-21:
```jq
| (reduce range(0; 12) as $i ({seen: $rootnode, frontier: $rootnode};
     .frontier as $f
     | ($all | map(select(.parentID as $p | ($f | map(.id) | index($p))))) as $kids
     | {seen: (.seen + $kids), frontier: $kids})
  ) | .seen
| unique_by(.id)
| map(select(.id != $root))
| map(select((($now - (.time.updated // $now)) <= $max_age_ms)))
```
Semantics to preserve: **12-level BFS cap**, **root excluded from the sweep set** (E-19 role-split: the SSE watch covers the root), **freshness filter on `time.updated` age** (missing `time.updated` = fresh, `// $now`), **cross-project isolation** (only the root's descendants — `form_sweep.sh:10-12`). Sweep CLI shape from `scripts/form_sweep.sh`: `MAX_AGE_MS=$(( 24 * 3600 * 1000 ))` (line 34), per-member `GET /session/$sid/form` loop (lines 52-60), single-line JSON hit output (lines 56-57), exit 0/2/3 (line 15). RESEARCH §Code Examples "Tree closure — Python port" (10-RESEARCH.md lines 414-444) is the ready pure-Python port. Tree source = `GET /api/session` scan with `parentID` (children route DOES NOT exist — RESEARCH Live Route §2; D-05 fallback IS the mechanism).

**Registry/cursor (WAKE-07/08) — concurrency analog in-repo:** `plugin/tools.py:818-854` `_ensure_bridge_workspace` already establishes the state-dir + lock discipline under the SAME parent dir the watches registry will use (`~/.local/state/hermes-opencode-bridge/`):
```python
lock_path = Path.home() / ".local" / "state" / "hermes-opencode-bridge.lock"
try:
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    lock_fd = open(lock_path, "a+")
except OSError:
    lock_fd = None
try:
    if lock_fd is not None:
        fcntl.flock(lock_fd, fcntl.LOCK_EX)
    ws_id = _bridge_workspace_id()  # re-check under the lock (double-checked)
    ...
finally:
    if lock_fd is not None:
        try:
            fcntl.flock(lock_fd, fcntl.LOCK_UN)
            lock_fd.close()
        except Exception:
            pass
```
Atomic registry writes (tmp + `os.replace`) have NO in-repo analog yet — reference implementation: 10-RESEARCH.md §Code Examples "Registry entry + atomic write" (lines 379-412), including `pid_alive()` via `os.kill(pid, 0)`. Registry entry shape (discretion field names): `{watch_id → entry{pid, session_id, tree_root, until, generation, status}}` + `<watch_id>.cursor.json` `{last_seq, last_created, types}`; `seq` source = `durable.seq` envelope field or `log.synced.seq`, fallback `created` (RESEARCH Pattern 2). No-re-fire guard: `durable.seq ≤ last_seq` (or `created ≤ last_created`) → skip.

---

### 2. `plugin/tools.py` (controller, request-response) — new params, 2 registered tools, 2 CLI subcommands

**Analog:** itself — every new handler copies an existing handler's shape.

**Identifier validators** (lines 30-53) — STRICT `ses_` at public tool boundaries, GENERIC inside; the new `requestID` validator copies `_validate_form_id` verbatim with a `^per` regex (live `Permission.ID` pattern), and `watch_id` gets a filename-safe generic check:
```python
_SESSION_ID_RE = re.compile(r"^ses_[A-Za-z0-9_-]+$")
_GENERIC_ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")

def _validate_form_id(value) -> str | None:
    if not isinstance(value, str) or not _GENERIC_ID_RE.match(value):
        return f"form_id {value!r} has invalid format"
    return None
```

**Until vocabulary + validation** (lines 351-352, 504-518) — WAKE-11 adds `"stale"` to `_WATCH_STATUSES`; the invalid-until error shape is the template for any new param validation:
```python
_WATCH_STATUSES = ("idle", "working", "blocked", "done", "unknown")
_WATCH_DEFAULT_STATUSES = ["done", "blocked"]
...
invalid = [u for u in until if u not in _WATCH_STATUSES]
if invalid:
    return json.dumps({"status": "error",
                       "detail": (f"invalid until status(es) {invalid}; "
                                  f"valid: {', '.join(_WATCH_STATUSES)}")})
```

**Armed argv construction** (lines 604-613) — Phase 10 appends `--watch-id`, `--tree`, `--stale-after-ms` here; `watch_id` default aligns with the existing `handle` (`watch-<session_id>`, discretion A3):
```python
# Run the waiter by FILE PATH, not `-m tools`: the armed command must
# work from any cwd (the gateway runs it outside the plugin dir),
argv = [sys.executable, str(Path(__file__).resolve()), "watch",
        "--session-id", session_id,
        "--until", ",".join(until),
        "--timeout-ms", str(timeout_ms)]
if loop_through_blocked:
    argv.append("--loop-through-blocked")
```

**Armed return contract** (lines 618-639) — `pid: None` + `wake_requires` are load-bearing (AF-4: opencode mode spawns NOTHING; duplicate-waiter incident 2026-12-06). `cancel_watch`/`list_watches` returns follow the same `json.dumps` single-object convention:
```python
return json.dumps({
    "status": "armed",
    ...
    "handle": f"watch-{session_id}",
    "pid": None,
    "command": argv,
    "wake_requires": "terminal(background=true, notify_on_complete=true)",
    "note": (...),
})
```

**List-tool JSON shape** — `list_pending_forms` (lines 120-158) is the template for `list_watches` (same envelope, registry-backed instead of API-backed): `{status, count, skipped, <items>, empty}` with pydantic `model_validate` per item + `skipped` counter. `list_watches` adds `alive: <bool>` per entry via `os.kill(pid, 0)` probe (dead pids reported, never hidden — Pitfall 8).

**POST-reply handler shape** — `answer_form` (lines 185-205) is the template for the `answer-permission` CLI subcommand's HTTP call: POST to `/session/{sid}/permission/{rid}/reply` with `json={"decision": "once"|"always"|"reject"}` (verified contract: 204 success, body `additionalProperties: false`), `http_status` surfaced on rejection:
```python
try:
    with _client.build_client() as c:
        resp = c.post(f"/session/{session_id}/form/{form_id}/reply", json={"answer": answers})
        resp.raise_for_status()
        return json.dumps({"status": "ok", ..., "replied": True, **_answer_guidance("ok")})
except httpx.HTTPStatusError as e:
    detail = ""
    try:
        detail = e.response.text[:200]
    except Exception:
        detail = str(e)
    return json.dumps({"status": "error", "detail": f"rejected: {detail}",
                       "http_status": e.response.status_code,
                       **_answer_guidance("error")})
```
GATE-01 check-before-answer (E-21) wraps this: `GET /session/{id}/permission/{rid}` first; 404 → "already resolved, skip", never blind-reply.

**Minimal handler + error triple** — `health_check` (lines 56-68): `try/except httpx.HTTPError → {"status":"error","detail":str(e)}` then `except Exception → "unexpected: {e}"`. Every new handler ends with this pair.

**Session-status mapping** — `_api_session_status` (lines 721-734): done = `time.idle` set after `time.busy`. WAKE-11 stale is a SIBLING check on `time.updated` age, not a change to this rule.

**CLI subcommand dispatch** (lines 1594-1611) — the existing `watch` subcommand is the exact pattern `answer-permission` / `list-permissions` mirror (D-02: NOT registered tools — count stays 12):
```python
def _watch_main(argv=None) -> int:
    """Entry point for the detached OpenCode wake waiter subprocess. ..."""
    try:
        from . import watcher as _watcher
    except ImportError:
        import watcher as _watcher
    return _watcher.main(list(argv) if argv is not None else sys.argv[2:])


if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "watch":
    sys.exit(_watch_main())
```
Extension: widen the dispatch (`sys.argv[1] in ("watch", "answer-permission", "list-permissions")` or an elif chain) — keep file-path invocation (not `-m`) so it works from any cwd.

---

### 3. `plugin/__init__.py` (config/wiring, request-response) — 10 → 12 registrations

**Analog:** itself. The `watch_session` registration (lines 46-51) is the copy source for the two new tools:
```python
ctx.register_tool(
    name="watch_session",
    toolset="hermes_opencode_bridge",
    schema=schemas.WATCH_SESSION_SCHEMA,
    handler=tools.watch_session,
)
```
Add exactly two blocks (`cancel_watch` → `tools.cancel_watch`, `list_watches` → `tools.list_watches`) → **12 total** (D-02 locked, one-way). Measured baseline verified: exactly 10 `ctx.register_tool` calls exist (lines 9-69). Do NOT register `list_pending_permissions`/`answer_permission` (assumption A5 — CLI subcommands instead; if PO re-opens D-02, that is a planner/PO decision, not an executor one).

---

### 4. `plugin/schemas.py` (model, request-response validation) — 2 new schemas + watch_session extension

**Analog:** itself. `WATCH_SESSION_SCHEMA` (lines 101-113) gains `watch_id` (string, default `watch-<session_id>` alignment), `tree` (boolean, default false), `stale_after_ms` (integer, default 1800000) properties in the same description style (each property carries a wire-format-verified description); `until` description (line 107) gains `stale`. New `CANCEL_WATCH_SCHEMA` / `LIST_WATCHES_SCHEMA` follow the `CLOSE_SESSION_SCHEMA` optional-params shape (lines 91-99):
```python
CLOSE_SESSION_SCHEMA = {
    "type": "object",
    "properties": {
        "agent_name": {"type": "string", "description": "..."},
        "session_id": {"type": "string", "description": "..."},
    },
    "required": [],
    "description": "...",
}
```
`CANCEL_WATCH_SCHEMA`: `{watch_id?}` required `[]` (or session_id-resolvable); `LIST_WATCHES_SCHEMA`: `{}` required `[]` (like `HEALTH_CHECK_SCHEMA` lines 1-6). Enum-style descriptions precedent: `ANSWER_SCHEMA` (lines 44-56) documents the rearm contract in its `description` — the new schemas do the same for `decision: once|always|reject` semantics (`always` = PO-only, persists project rules).

---

### 5. `plugin/COVERAGE.md` (documentation, file-I/O) — move + D-12 rows

**Analog:** `.planning/phases/09-event-watch-wake/COVERAGE.md` (the move source; Open Question #5 in 10-RESEARCH recommends `plugin/COVERAGE.md` as the living location). Table format (lines 7-25): `| capability | decision | reason |`. Required edits (10-RESEARCH §5, D-12):
- **Flip line 21:** `| permission reply (POST /session/{id}/permission/{id}/reply) | OPT-OUT | not needed — AF-7 forbids auto-approving; blocking stays observation-only |` → `INTEGRATE` for the **safe-class `once`** path only (GATE-01/D-10); AF-7 (forms) unchanged.
- **Add rows:** `event log replay (GET /api/experimental/session/{id}/log?after=&follow=)` INTEGRATE-best-effort (caveat: no stored entries observed in probes — A2); `children route` NEGATIVE (no such route — use `GET /api/session` scan with `parentID`); `GET /api/permission/request` available (location-keyed global pending list); SPA trap note (non-`/api` paths answer `200 text/html` — check content-type, never status alone); `time.updated` liveness input.
- **Keep OPT-OUT:** `session abort (POST /session/{id}/abort)` (line 19) — no working abort route; Phase 11 owns resume.
- Document the experimental-endpoint stability caveat (`/api/experimental/*`).

---

### 6. `plugin/README.md` (documentation) — tool-count contract updates

**Analog:** itself. Three load-bearing lines (verified by grep):
- Line 7: "`__init__.py` — `register(ctx)` registering 10 tools" → **12 tools** (D-02: the README documents the count; Phase 12 gate expects 12).
- Line 142: "There is no cancel tool yet (Phase 10) — the waiter self-terminates at its deadline." → document `cancel_watch` + `list_watches` + the new watch params (`watch_id`, `tree`, `stale_after_ms`, `until` += `stale`).
- Line 186 (deploy gate): "Tool baseline: `grep -v '^\s*#' plugin/__init__.py | grep -c 'ctx.register_tool('` must be **10** in both the tracked and the installed `__init__.py`" → **12** (this gate is the Phase 12 anticipator; Pitfall 6: repo-vs-installed drift — sync + `diff -rq` + `hermes gateway restart` + count verification before accepting live results).
- Watch section (lines 127-173): add tree/stale/cancel/list documentation in the existing prose style.

---

### 7. `tests/test_registry.py` (test, unit — NEW, Wave 0)

**Analog:** `tests/test_watcher.py` fake-client infra + `tests/conftest.py` tmp_path fixture.

**Mock-at-source pattern** (`test_watcher.py:115-124`) — patch `build_client` at the module attribute, return the fake:
```python
def _mock_watcher(monkeypatch, frames=None, session=None, forms=None, ...):
    """Patch watcher._client.build_client with a fake client; returns it."""
    fake = _FakeWatcherClient(session=session, forms=forms, frames=frames or [], ...)
    monkeypatch.setattr(watcher._client, "build_client", lambda **kw: fake)
    return fake
```

**tmp_path fixture pattern** (`conftest.py:14-18`):
```python
@pytest.fixture
def fixture_service(tmp_path):
    p = tmp_path / "service.json"
    p.write_text('{"hostname":"127.0.0.1","password":"test-pw","env":{"X":"y"}}')
    return p
```
For the registry: a `watches_dir` fixture pointing the registry path constant at `tmp_path` (monkeypatch the module constant — never write to the real `~/.local/state/` in tests). Covers WAKE-07/08 per RESEARCH test map: cursor no-re-fire (`-k cursor`), takeover two-arms-one-waiter (`-k takeover`), cancel mark+SIGTERM (`-k cancel`), list_watches JSON+alive probe (`-k list_watches`). Pid liveness: `os.kill(pid, 0)` — test with a real short-lived `subprocess` child or monkeypatched `os.kill` (both acceptable offline; no psutil).

---

### 8. `tests/test_tree_watch.py` (test, unit — NEW, Wave 0)

**Analog:** `tests/test_session_tree_jq.py` — port, don't redesign (D-04: "do not re-invent tree traversal"; the jq tests are the acceptance oracle).

**Fixture to port verbatim** (lines 28-42) — two independent projects + orphan:
```python
def sessions() -> dict:
    """Two independent projects: A (3 levels deep) and B (one child), plus an orphan."""
    def s(sid, parent, age_ms=60_000):
        return {"id": sid, "parentID": parent, "time": {"updated": NOW - age_ms}}
    return {"data": [
        s("ses_rootA", None, 0), s("ses_childA", "ses_rootA", 120_000),
        s("ses_grandA", "ses_childA", 180_000), s("ses_rootB", None, 0),
        s("ses_childB", "ses_rootB", 60_000), s("ses_orphan", None, 60_000)]}
```

**The 7 cases to port** (lines 56-86 — replace the `subprocess` jq call with a direct Python-resolver call, keep every assertion):
1. `test_returns_descendants_recursively` — `assert ids == {"ses_childA", "ses_grandA"}` (follow parentID chain past first level)
2. `test_excludes_the_root_itself` — `assert "ses_rootA" not in ...` (E-19: root covered by SSE watch; double-wake hazard)
3. `test_excludes_another_project_entirely` — `assert ids.isdisjoint({"ses_rootB", "ses_childB", "ses_orphan"})`
4. `test_other_project_sees_only_its_own_child` — `assert run_resolver(sessions(), "ses_rootB") == {"ses_childB"}`
5. `test_age_filter_drops_stale_sessions` — `max_age_ms=150_000` → `{"ses_childA"}` (grandchild 180 s old dropped)
6. `test_unknown_root_yields_nothing` — `== set()`
7. `test_tolerates_missing_parent_id_and_updated` — `{"id": "ses_rootC"}` / missing `time` tolerated

Plus WAKE-10 additions per RESEARCH test map: arm-time sweep forms AND permissions (`-k sweep`, E-14 regression: form on child session while orchestrator `/form` = `[]`), role-split no-double-wake (`-k no_double`).

---

### 9. `tests/test_permission_gate.py` (test, unit — NEW, Wave 0)

**Analog:** `tests/test_answer_form.py` — the `_mock_post` fake captures every POST's path+body; the permission tests assert the reply contract the same way.

**Fake-client capture pattern** (lines 9-26):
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
**Assertion style** (lines 29-35): `assert calls[0]["path"] == "/session/ses_1/form/f1/reply"` and `assert calls[0]["json"] == {"answer": {"q": "a"}}` → permission analog: `path == "/session/<sid>/permission/<rid>/reply"`, `json == {"decision": "once"}`. Extend the fake with a `get` method for the E-21 check-before-answer test (404 → skip, no POST recorded).

**Live opt-in guard** (line 66): `@pytest.mark.skipif(os.environ.get("HERMES_OPENCODE_LIVE") != "1", reason="live test opt-in")`.

Covers GATE-01 per RESEARCH test map: safe-class matcher hit/miss + fail-closed on unknown (`-k matcher` — SAFE_ACTIONS values are UNOBSERVED, A1: matcher tests assert the fail-closed behavior, pin real values in the field-verification task), auto-answer `once` construction + 204 handling (`-k auto_answer`), check-before-answer (`-k check_before`), non-safe → escalation wake + AF-7 forms never auto-answered (`-k escalate`).

---

### 10. `tests/test_watcher.py` (test, unit — EXTEND)

**Analog:** itself. Extensions use the existing `_mock_watcher`/`_FakeWatcherClient` infra (lines 29-124) — add a `_permission_asked_frame(session_id, request_id)` helper modeled on `_form_created_frame` (lines 133-137; note `permission.asked` `data` IS the request object: `{id, sessionID, action, resources[], ...}` — live-verified openapi):
```python
def _form_created_frame(session_id):
    """Live-verified v2.4.5 form.created: id nested at data.form.sessionID,
    no top-level data.sessionID."""
    return {"id": "evt_2", "created": 1796666807000, "type": "form.created",
            "data": {"form": {"id": "form_1", "sessionID": session_id}}}
```

**Additive-payload oracle** — `test_payload_contract` (lines 756-812) is the exact pattern for the new `gate`/`catchup`/`tree` fields: contractual ten keys stay at indices 0-9, enrichment asserted at `> 9`, line ≤ 1000 chars, single line, valid JSON:
```python
contract = ["status", "matched", "session_id", "rearm", "fired_event",
            "outcome", "form_confirmed", "until", "detail", "next_action"]
...
keys = list(payload.keys())
assert keys[:10] == contract, f"key order drift: {keys[:10]} != {contract}"
for key in ("loop_through_blocked", "last_status", "blocked_reached"):
    assert keys.index(key) > 9, f"enrichment {key} must follow the ten contractual keys"
```
New tests per RESEARCH test map: cursor no-re-fire (`-k cursor`), stale fake-clock (`-k stale` — Wave 0 gap: a fake-clock/fake-`time.updated` fixture so stale tests don't sleep; existing tests use real `time` with small `timeout_ms` like 2000), replay degradation (`-k replay` — fake stream returning only `log.synced` → `catchup: "state-check"`), `gate` payload (`-k gate_payload`), `--until stale` vocabulary accepted (`-k until_stale`). End-to-end tracer pattern (arm → argv → `watcher.main` → one line) at lines 140-170 is the template for cancel_watch round-trip.

---

### Deletion targets (11-13): `scripts/session_tree.jq`, `scripts/form_sweep.sh`, `tests/test_session_tree_jq.py`

**Terminal action, not pattern sources** — but note the deletion contract: `form_sweep.sh:4-5` states it verbatim: *"Status: STOPGAP for phase 10 requirement 10-D (WAKE-10). Phase 10 must make this unnecessary by watching the tree from inside the plugin; when 10-D ships, delete this script and its test."* Order of operations: (1) port the 7 resolver cases to `tests/test_tree_watch.py` and the semantics to `watcher.py`; (2) tree watch green offline; (3) delete all three files in the same commit (E-19: the stopgap must not double-watch the tree; E-20: PO refuses a 13th tool partly to protect the 10→12 count). The pure-Python resolver must have NO jq dependency (10-RESEARCH Standard Stack: jq is "Only until WAKE-10 ships").

---

## Shared Patterns

### Transport / Auth (FOUND-02 — locked)
**Source:** `plugin/client.py:23-29` — apply to every new HTTP surface (permission reply, log replay, session-list tree scan):
```python
def build_client(port: int | None = None, timeout: float = 10.0) -> httpx.Client:
    svc = _config.resolve_service(env_port=port)
    return httpx.Client(
        base_url=f"http://{svc.host}:{svc.port}/api",
        auth=(AUTH_USERNAME, svc.password),
        timeout=timeout,
    )
```
Password resolved at runtime (`config.resolve_service`: `HERMES_OPENCODE_PORT` env → `~/.local/state/opencode/service.json` → `~/.config/opencode/service.json` fallback); never hardcoded, never logged. Dual-path import (`try: from . import client / except ImportError: import client`) is the convention in every plugin module.

### Tool error envelope
**Source:** `plugin/tools.py` — `health_check:56-68` (minimal) and `answer_form:191-205` (HTTP-status-surfacing). Every handler returns a `json.dumps` single object; errors are `{"status": "error", "detail": ...}` with `http_status` when the server rejected; handlers never raise to the caller.

### Watcher error discipline
**Source:** `plugin/watcher.py` — exit 0/2/3 frozen (lines 25-26); fail-open never silent: unconfirmed blocked → `("blocked", False)` + `_NEXT_ACTION_UNCONFIRMED_BLOCKED` (lines 114-121, 244-267); `_DeadlineReached` → exit 2 never 3 (lines 484-487); error budget `MAX_CONSECUTIVE_ERRORS = 15` with deadline checked BEFORE counting (lines 488-495). Phase 10 additions (stale poller, replay attempt) MUST NOT couple to the SSE error budget (Pitfall 5).

### Validation (WR-01 / ASVS V5)
**Source:** `plugin/tools.py:21-53` + `plugin/watcher.py:134-143`. Every id interpolated into a REST path or a registry filename passes a validator first: session `^ses_[A-Za-z0-9_-]+$` (public) / `^[A-Za-z0-9_-]+$` (internal), form_id generic, NEW: `requestID` `^per` (live `Permission.ID`), `watch_id` sanitized before registry-filename use (path-traversal guard), `until` vocabulary validated against `_WATCH_STATUSES` (tools.py:512-516 shape).

### Wake payload contract (additive evolution)
**Source:** `plugin/watcher.py:524-570` + `tests/test_watcher.py:756-812`. Ten contractual keys essentials-first, fixed order; Phase 10 fields (`gate`, `catchup`, `tree`, `auto_answered`, `permission_id`, stale detail) appended AFTER; single line ≤ 1000 chars; `next_action`/`rearm`/`detail` free-text bounded by `_safe_line` (watcher.py:167-173). Vocabulary evolution precedent: Phase 9 added `matched` as additive alias (watcher.py:527-528 docstring); Phase 10 adds statuses `stale` + `cancelled` on exit 2 (D-08) — never new exit codes.

### Plugin-authored guidance only (T-9-02/T-9-08)
**Source:** `plugin/watcher.py:105-132` + `plugin/tools.py:354-390`. `next_action`/`rearm`/`detail` guidance comes from constant maps only — server-derived text is NEVER interpolated into contractual fields (interpolated server text goes through `_safe_line` into `detail` only). New stale/cancelled/permission-escalation guidance follows the same constant-map shape.

### State-dir + serialization convention
**Source:** `plugin/tools.py:818-854` (`_ensure_bridge_workspace`) + `plugin/config.py:22-23`. State lives under `~/.local/state/hermes-opencode-bridge/` (the `.lock` file already sits there — the watches registry directory is its sibling); `mkdir(parents=True, exist_ok=True)`; `fcntl.flock` serializes writers; double-checked re-read under the lock; fail-open on lock OSError. NEW on top (no in-repo analog): atomic tmp+`os.replace` writes — reference: 10-RESEARCH.md lines 379-412.

### Offline-first testing + live opt-in
**Source:** `tests/conftest.py:8-11` (repo-first plugin import — a stale installed copy can never shadow repo modules), `pytest.ini` markers (`smoke`, `live`), env guards: `HERMES_OPENCODE_LIVE=1` (watcher/forms/client/list/subscribe), `HERMES_WATCH_OPENCODE_SMOKE=1` (watch round-trip), `HERMES_REAL_SMOKE=1` (e2e), `HERMES_PILOT_SMOKE=1` (pilot). Offline suite green by default (128 passed/14 skipped baseline, both interpreters); skip = failure enforced at acceptance gates. Run command: `env -u PYTHONPATH -u PYTHONHOME /usr/bin/python3 -m pytest tests/ -q`.

---

## No Analog Found (use RESEARCH.md references instead)

| File / Concern | Role | Data Flow | Reason + Reference |
|----------------|------|-----------|--------------------|
| `plugin/watcher.py` registry atomic write (tmp + `os.replace`) | service | file-I/O | No atomic-write code exists in the repo yet; closest is the flock pattern (`tools.py:818-854`). Reference implementation: 10-RESEARCH.md §Code Examples "Registry entry + atomic write" (lines 379-412) |
| `plugin/watcher.py` log-replay reader (WAKE-09) | service | streaming | New route (`GET /api/experimental/session/{id}/log`); structural analog is `_iter_sse` (watcher.py:288-316) — same stream+lines+`data: ` parsing, plus content-type check (SPA trap) and `log.synced` handling. Reference: 10-RESEARCH.md lines 487-511 |
| Safe-class permission matcher values (GATE-01) | utility | request-response | `Permission.Request.action` values UNOBSERVED live (assumption A1 — no pending permission at probe time). Reference: 10-RESEARCH.md lines 446-472 (conservative exact allowlist, fail-closed); plan a field-verification task to pin `SAFE_ACTIONS` before the auto-answer ships |
| `tests/test_registry.py` fake-clock fixture | test | unit | Wave 0 gap (10-RESEARCH §Wave 0 Gaps line 612): stale + cursor-age tests must not sleep; no existing fake-clock infra in tests/ |

---

## Planner Pitfalls (field-evidence anchors — from 10-RESEARCH §Common Pitfalls)

1. **Double-wake from overlapping watch surfaces (E-19):** productized tree watch owns root+descendants; DELETE `form_sweep.sh` + `session_tree.jq` + its test on delivery; registry takeover guarantees one live waiter per watch-id. Warning: two wakes for one form.
2. **Blind answer on a self-resolved permission (E-21):** check `GET /session/{id}/permission/{rid}` before any reply; 404 = gone, skip.
3. **SPA trap:** non-`/api` paths answer `200 text/html` — probes and the replay reader check `content-type` + envelope, never status alone.
4. **Comma-joined `types`:** repeated `("types", t)` tuples only (watcher.py:301); comma-joined = HTTP 400 on v2.4.5. Tree fan-out filters client-side; it does NOT change subscription types.
5. **Heartbeats ≠ session liveness:** SSE `: heartbeat` / `server.connected` prove the STREAM is alive; stale detection polls `time.updated` age independently (D-09: a frozen session still heartbeats; `busy: true` never clears).
6. **Registry races / pid recycling:** `os.kill(pid, 0)` probe before signalling; atomic tmp+`os.replace`; generation counter for takeover; `list_watches` reports `alive: false` for dead pids.
7. **Repo-vs-installed drift + gateway reload (Pitfall 6):** deploy gate = repo→sync→`diff -rq`→`hermes gateway restart`+`status`→tool-count verification (**12**) before accepting any live result (TEST-03 pattern; the reload is the outstanding human step carried from 09-05).
8. **Tool count (D-02, one-way):** register exactly `cancel_watch` + `list_watches` (10→12). GATE-01 ships via waiter-internal safe-class answer + CLI subcommands — assumption A5 needs PO confirmation; do NOT plan 13/14 registered tools.
9. **AF-7 invariant:** forms are NEVER auto-answered (`gate: "form"` keeps the Phase 9 `answer_form` path); `always` permission decision is PO-only (persists project allow-rules); waiter sends `once` only, safe-class only, fail-closed.
10. **ROADMAP SC4 wording risk (Open Q6):** don't plan a criterion on unverified replay behavior — the log attempt is best-effort; state-check catch-up is the reliable path, stated in the payload (`catchup` field).

---

## Metadata

**Analog search scope:** `plugin/` (all 7 modules), `scripts/` (both files), `tests/` (all 13 files + `fixtures/opencode_event_types_v2.4.5.json`), `pytest.ini`, `.planning/phases/09-event-watch-wake/COVERAGE.md`
**Files scanned:** 24 (every file in scope read in full or in targeted non-overlapping ranges; no range re-read)
**Tracked-source verification:** `git ls-files` — all 17 named analog paths tracked on `dev` @ `8b5590a`; no mirror paths emitted
**Pattern extraction date:** 2026-12-08
**Consumed by:** `gsd-planner` (phase 10) — PLAN.md actions reference the analog file+line excerpts above; requirement IDs WAKE-07..11 + GATE-01 are the traceability anchors (D-01)
