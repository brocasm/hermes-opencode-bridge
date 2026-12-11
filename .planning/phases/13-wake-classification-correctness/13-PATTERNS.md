# Phase 13: Wake Classification Correctness — Pattern Map

**Mapped:** 2026-12-11
**Files analyzed:** 10 (2 new, 6 repo-modified, 1 in-repo doc ledger, 1 out-of-repo deliverable)
**Analogs found:** 9 / 10 (pilot skill is OUTSIDE the repo — deliverable reference only, no repo analog by design)

Provenance tags: [VERIFIED: source] = read directly at HEAD this session; [CITED: doc] = taken verbatim from locked inputs (13-RESEARCH.md / 13-CONTEXT.md / 13-SPEC.md), cite-don't-re-verify per session constraint; [ASSUMED] = invented identifier/shape, planner discretion.

Locked-decision citation rule: D-01..D-11 of 13-CONTEXT.md (commit 6e194dd) and the 7 SPEC requirements (13-SPEC.md, commit 1c658d1) are LOCKED — patterns below serve them, never re-decide them. Out-of-scope list (gateway relay/queue, MQTT, new tools, new exit codes, OpenCode core, merge/push, deployment E-30, RESUME Ph 11, TEST-03 Ph 12) is fixed per 13-CONTEXT.md:27-37. [CITED: 13-CONTEXT.md]

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|-------------------|------|-----------|----------------|---------------|
| `plugin/session_state.py` (NEW, name per D-01 discretion) | utility (shared pure module) | transform (pure fn over session dicts) | `plugin/client.py` (shared-module precedent) + `resolve_tree` pure-fn shape | role-match |
| `plugin/watcher.py` (MODIFIED) | service (CLI watcher, wake = process exit) | event-driven (SSE) + request-response | same file: `stale` WAKE-11 additive-status precedent, `_attach_tree`, `_resolve_tree_members` | exact |
| `plugin/tools.py` (MODIFIED) | service (tool implementations) | request-response | `_last_assistant_text` :1533-1548 (message-route helper SHAPE — do NOT mutate) | role-match |
| new predicate unit-test file (placement per D-07 discretion) | test | unit (pure) | `tests/test_tree_watch.py` pure-function `run_resolver` pattern :141-209 | role-match |
| `tests/test_watcher.py` (MODIFIED) | test | integration (offline harness) | same file: `_FakeWatcherClient.get` ordering discipline + `_mock_watcher` | exact |
| `tests/test_tree_watch.py` (MODIFIED) | test | integration (offline harness) | same file: e2e wake pattern :260-287 + tree golden assert :306-308 | exact |
| `plugin/README.md` (MODIFIED) | utility (docs) | N/A | same file: arm-time paragraph :161-162 + WAKE-11 stale doc precedent | exact |
| `plugin/COVERAGE.md` (MODIFIED) | utility (docs / route ledger) | N/A | same file: message-route row :15, children OPT-OUT row :30 | exact |
| `.planning/REQUIREMENTS.md` (MODIFIED) | utility (traceability docs) | N/A | same file: WAKE rows :53-54, traceability :118-119 | exact |
| `/root/.hermes/profiles/gsd-pm/skills/gsd/gsd-opencode-pilot/SKILL.md` (OUTSIDE repo — deliverable, NOT a repo commit) | utility (docs) | N/A | none (out-of-repo; wake guidance exists at :61) | no repo analog |

All named repo analogs verified git-tracked (`git ls-files` 2026-12-11; nested-submodule check n/a — single repo). [VERIFIED: shell, git ls-files]

## Pattern Assignments

### 1. `plugin/session_state.py` (NEW — utility, transform; D-01 locked)

**D-01 verbatim (locked):** "The unified terminal predicate (`time.idle > time.busy` strict + terminal `outcome` where available) lives in **one pure stdlib-only shared module** (e.g. `plugin/session_state.py`) imported by BOTH `plugin/watcher.py::_session_done` (:873, predicate :878) and `plugin/tools.py::_api_session_status` (:926) — following the established `plugin/client.py` sharing precedent... The predicate stays pure over the session dict fields both call sites already hold (`time`, `outcome` from `GET /session` rows) — no new route, no new fetch for WAKE-13." [CITED: 13-CONTEXT.md:45]

**Analog A — shared-module import fallback** (`plugin/watcher.py:54-57`, quoted in RESEARCH): [CITED: 13-RESEARCH.md:245-252]

```python
try:
    from . import client as _client
except ImportError:  # direct import / script run
    import client as _client
```

`plugin/tools.py:15-20` uses the identical shape for `client` + `config`. [CITED: 13-RESEARCH.md:254-263] A `session_state` import follows the same package-or-script fallback; `tests/conftest.py` inserts the repo plugin dir at `sys.path[0]`, so `import session_state` works top-level in tests. [VERIFIED: tests/conftest.py cited 13-RESEARCH.md:269]

**Analog B — small stdlib-ish shared module** (`plugin/client.py:1-29`, full read): [VERIFIED: plugin/client.py:1-29]

```python
"""httpx client for the OpenCode serve API.
...
"""
import httpx

try:
    from . import config as _config
except ImportError:  # direct import
    import config as _config

AUTH_USERNAME = "opencode"

def build_client(port: int | None = None, timeout: float = 10.0) -> httpx.Client:
    svc = _config.resolve_service(env_port=port)
    return httpx.Client(...)
```

Copy: module docstring naming the contract + lock IDs, package-or-script fallback. NOTE: the predicate itself needs NO client at all (D-01: pure over fields both call sites already hold) — `client.py` is the *layout* precedent, not a dependency precedent. [CITED: 13-CONTEXT.md:45]

**Analog C — pure-function shape** (`resolve_tree`, `plugin/watcher.py:609-668`): [VERIFIED: plugin/watcher.py:609-668]

```python
def resolve_tree(sessions, root, now_ms=None, max_age_ms=TREE_MAX_AGE_MS):
    """Descendant closure of `root` — pure port of the retired jq resolver.

    No client, no filesystem, no clock read when `now_ms` is passed. ...
    """
    if now_ms is None:
        now_ms = int(time.time() * 1000)
    ...
```

Copy: injectable `now_ms` parameter (clock discipline), defensive `isinstance` guards, docstring stating purity guarantees.

**Semantics to encode (SPEC-locked W13-1, verbatim):** "Both `plugin/watcher.py::_session_done` and `plugin/tools.py::_api_session_status` require `time.idle > time.busy` (strict inequality) and a terminal `outcome` where available; `idle == busy` exactly, or an `idle` that predates the latest `busy`, is never `done`; a session that never ran (neither timestamp) is never `done`." [CITED: 13-SPEC.md:103 via 13-RESEARCH.md:331]

Per RESEARCH guidance: read outcome as "where available, must not contradict terminality" — idle > busy governs; do NOT over-tighten (outcome not mandatory). [ASSUMED interpretation — RESEARCH Open Question 2; planner confirms against SPEC wording] Terminal outcome set mirrors `_match_outcome`'s `("succeeded", "failed", "interrupted")`. [VERIFIED: watcher.py:952-957 cited 13-RESEARCH.md:178]

---

### 2. `plugin/watcher.py` (MODIFIED — service, event-driven + request-response)

#### 2a. Predicate swap at `_session_done` (:873-878)

**Current code (verbatim):** [VERIFIED: plugin/watcher.py:873-878]

```python
def _session_done(session):
    """Done = time.idle set after time.busy (same rule as tools._api_session_status)."""
    if not isinstance(session, dict):
        return False
    t = session.get("time") if isinstance(session.get("time"), dict) else {}
    return bool(t.get("idle") and t.get("busy", 0) > t.get("created", 0))
```

Pattern: replace the body with a delegation to the shared module (D-01); keep the signature and the `isinstance` guard shape. The docstring's "same rule as tools._api_session_status" claim becomes structurally true (single source).

#### 2b. Parent-supervising classification sites (D-03/D-04 locked)

**Site 1 — arm-time (locked by D-03):** `plugin/watcher.py:2182-2203`: [VERIFIED: plugin/watcher.py:2182-2203]

```python
        matched, form_confirmed = _check_api(client, session_id, until, session=initial)
        if matched == "done":
            return 0, _arc_result(_mk_result("done", "done", "already in target state",
                                             outcome=_match_outcome(initial, matched),
                                             form_confirmed=form_confirmed), arc)
        ...
        elif matched:
            return 0, _arc_result(_mk_result(matched, matched, "already in target state",
                                             outcome=_match_outcome(initial, matched),
                                             form_confirmed=form_confirmed), arc)
```

Classify BEFORE the `already in target state` exit-0.

**Site 2 — in-stream `DONE_EVENTS` branch (:2018-2027):** [VERIFIED: plugin/watcher.py:2018-2027]

```python
            if etype in DONE_EVENTS and ("done" in until or loop_through_blocked):
                _advance_cursor(cursor, ev)
                write_cursor(watch_id, cursor)
                if tree_state is not None:
                    tree_state["fired_session_id"] = ev_sid
                _res = _mk_result("done", "done", f"event {etype}",
                                  fired_event=etype,
                                  outcome=etype.rsplit(".", 1)[-1])
                _attach_perm_gate(_res, perm_state)
                return 0, _arc_result(_res, arc)
```

**This branch never calls `_session_done`/`_check_api`** — RESEARCH Open Question 1 recommends treating it as IN SCOPE for classification (it is event-driven done detection; the Gitea #9 corruption scenario fires through it). [ASSUMED interpretation — planner confirms against SPEC R1; not a CONTEXT-locked decision either way]

**Sites 3/4 — SSE-close (:2310-2311) and SSE-error (:2365-2366) fallbacks:** both go through `_check_api(client, session_id, until, session=sess)`; classification flows automatically if `_check_api` or the done-emission around it carries it. [CITED: 13-RESEARCH.md:170-172]

**`_check_api` (:1379-1402) — blocked-first precedence (verbatim):** [VERIFIED: plugin/watcher.py:1379-1402]

```python
def _check_api(client, session_id, until, session=None):
    ...
    if session is None and ("done" in until or "blocked" in until):
        session = _session_payload(client, session_id)
    session_done = _session_done(session)
    if "blocked" in until:
        has_form, confirmed = _pending_form_state(client, session_id)
        if has_form:
            return ("blocked", True)
        if not confirmed and not session_done:
            return ("blocked", False)
    if "done" in until and session_done:
        return ("done", None)
    return (None, None)
```

Do NOT change the blocked-first order this phase (RESEARCH A5: parent with pending form AND active children wakes `blocked`; SPEC does not address the intersection). [CITED: 13-RESEARCH.md:522]

#### 2c. WAKE-10 resolution reuse (AC4 — consume, never rebuild)

- `resolve_tree(sessions, root, now_ms=None, max_age_ms=TREE_MAX_AGE_MS)` (:609-668) — pure parentID BFS over `GET /session`, root excluded, cycle-safe, 24h freshness, every id shape-validated. [VERIFIED: plugin/watcher.py:609-668]
- `_resolve_tree_members(client, root)` (:765-778) → `(members, coverage, sessions)`; coverage exactly `"full"` (zero descendants legitimate) or `"degraded"`. [VERIFIED: plugin/watcher.py:765-778]
- `_refresh_tree_members(watched, tree_state, client)` (:781-821) — REPLACES descendant portion, keeps previous on degraded, stamps `arm_high_water` once per arm. [VERIFIED: plugin/watcher.py:781-821]
- `_attach_tree(result, tree_state)` (:824-846) — the additive `tree` member attachment point: [VERIFIED: plugin/watcher.py:824-846]

```python
def _attach_tree(result, tree_state):
    """Attach the additive tree object; a no-op when tree mode is off. ..."""
    if tree_state is None:
        return result
    result["tree"] = {
        "root": tree_state["root"],
        "resolved": tree_state["resolved"],
        "coverage": tree_state["coverage"],
        "fired_session_id": tree_state.get("fired_session_id"),
        "sweep": tree_state.get("sweep") or dict(_EMPTY_SWEEP),
    }
    return result
```

**Key fact:** `tree.resolved` is an INT count; active child ids/agents ride NOWHERE today. D-04 requires them inside the existing `tree` member as a NEW ADDITIVE subfield (name = planner discretion). Session rows carry `agent` (fixture shape per tests/test_list_sessions.py:28). [CITED: 13-RESEARCH.md:195] The new subfield must be guarded so zero-active-children payloads stay byte-identical (AC3 — Pitfall 6).

**Active-child predicate (SPEC R1, verbatim):** "Active child := descendant row with `parentID` in the tree, `time.busy` set, no `time.idle`, no `outcome`, corroborated by `time.updated` strictly after the parent's `time.idle`." AC1 adds: "A descendant with a terminal `outcome` is never active regardless of its timestamps; `time.updated` equal to (not strictly after) the parent idle does not corroborate." [CITED: 13-SPEC.md:26, :95 via 13-RESEARCH.md:350]

#### 2d. New plugin-authored `next_action` constant (D-04/AC1)

**Constants precedent (verbatim, `plugin/watcher.py:202-220`):** [VERIFIED: plugin/watcher.py:202-220]

```python
# Human-readable guidance, plugin-authored constants only (T-9-02): server-
# derived text must never be interpolated into these.
_NEXT_ACTION_BY_STATUS = {
    "done": "Do not re-arm; read the session outcome (list_sessions / session messages).",
    ...
    # WAKE-11 / D-08 (plugin-authored constant, T-9-02: never interpolate
    # server text): the session stopped updating and may be frozen — inspect
    # before deciding; never auto re-arm.
    "stale": ("Session has not updated for the stale threshold — it may be "
              "frozen. Inspect the session state (list_sessions / session "
              "messages / list_pending_forms) and decide whether to re-arm; "
              "never auto re-arm."),
}
```

The `stale` entry (10-05 D-08) is the NEAREST representation precedent for D-04: additive status on exit 2 with its own `_REARM_BY_STATUS` entry (`"stale": "drop"`, :191-200) and constant. New parent-supervising constant must explicitly forbid re-prompting the parent AND re-arming the same parent. Standalone-constant precedent also exists: `_NEXT_ACTION_UNCONFIRMED_BLOCKED` (:225-229), `_NEXT_ACTION_MIDARC_TIMEOUT` (:235-240), `_NEXT_ACTION_SWEEP_BLOCKED` (:246-250), `_NEXT_ACTION_PERMISSION_ESCALATION` (:257-264). [VERIFIED: plugin/watcher.py:191-264] [ASSUMED: exact new constant wording — planner discretion within D-04 bounds]

#### 2e. Enrichment reachability + single-line safety

**`_safe_line` precedent (verbatim, `plugin/watcher.py:600-606`):** [VERIFIED: plugin/watcher.py:600-606]

```python
def _safe_line(value, limit=300):
    """Coerce untrusted text to a bounded single line (T-9-02)."""
    text = "" if value is None else str(value)
    text = text.replace("\r", " ").replace("\n", " ")
    if len(text) > limit:
        text = text[:limit]
    return text
```

Copy the CR/LF-strip shape BUT with the SPEC bound: ≤ 600 code points (NOT 300) for `parent_last_message` (D-05; `_safe_line`'s 300 limit is for `detail`). [CITED: 13-RESEARCH.md:201]

**Client-parameter shape for the watcher-side helper:** `_session_payload(client, session_id)` (:862-870) shows the convention — helper takes the EXISTING `client` parameter so the offline fake (which patches `watcher._client.build_client`) intercepts it: [VERIFIED: plugin/watcher.py:862-870; monkeypatch shape [CITED: 13-RESEARCH.md:370]]

```python
def _session_payload(client, session_id):
    bad = _validate_session_id_generic(session_id)
    if bad:
        raise ValueError(bad)
    resp = client.get(f"/session/{session_id}")
    resp.raise_for_status()
    payload = resp.json()
    sess = payload.get("data", payload) if isinstance(payload, dict) else payload
    return sess if isinstance(sess, dict) else None
```

D-05: "the helper must be reachable from the watcher path (shared module or port — planner discretion within bounds)." [CITED: 13-CONTEXT.md:53] RESEARCH recommendation: watcher-side helper taking the existing `client` parameter. [CITED: 13-RESEARCH.md:370]

**Payload assembly:** `_build_payload` (watcher.py:2413-2526) emits ten essentials-first keys then additive tails, `tree` last; `main()` prints `json.dumps(payload, separators=(",", ":"))` — one line, 1000-char concise budget (escalation path already 966 chars before catchup tail, :2568-2575 comment). New enrichment fields ride the additive tail; `parent_last_message`/`parent_last_message_id` names are SPEC-locked vocabulary. [CITED: 13-RESEARCH.md:197-199, :376]

**Zero-POST guarantee:** parent-supervising path is GET-only (session scan + message enrichment); AF-7 lock + SPEC: "zero POSTs expected". [CITED: 13-RESEARCH.md:356]

---

### 3. `plugin/tools.py` (MODIFIED — service, request-response)

#### 3a. Predicate swap at `_api_session_status` (:915-928)

**Current code (verbatim):** [VERIFIED: plugin/tools.py:915-928]

```python
def _api_session_status(session: dict | None) -> str:
    """Map an api-mode session payload to done|blocked|working|unknown.

    Done = ``time.idle`` set after ``time.busy`` (verified live 2026-12-06:
    a session that never ran has neither; a running one has ``busy``
    without ``idle``; finished adds ``idle``). A pending ask-user form
    means blocked. ``outcome`` is informational only.
    """
    if not isinstance(session, dict):
        return "unknown"
    t = session.get("time") if isinstance(session.get("time"), dict) else {}
    if t.get("idle") and t.get("busy", 0) > t.get("created", 0):
        return "done"
    return "working"
```

Pattern: delegate the done-test to the shared module (D-01); keep the `"unknown"`/`"working"` mapping and the docstring's live-verification note. Consumer impact: the `launch_session` api-mode polling loop (:1669-1689) — a re-prompted session is no longer judged done from stale idle (intended fix; launch fixtures audited compatible, `test_launch_session.py:985-986` uses created:100/busy:200→idle:300, done under BOTH predicates). [CITED: 13-RESEARCH.md:135]

#### 3b. New enrichment helper — SHAPE source (DO NOT MUTATE)

**Anti-pattern lock:** `_extract_final_text` (:1507-1530) semantics are pinned by floor tests (`test_extract_final_text_variants`, tests/test_launch_session.py:693-708) for the oneshot use case — ADD a new function, never mutate. [CITED: 13-RESEARCH.md:387]

**Helper shape to copy (verbatim, `plugin/tools.py:1533-1548`):** [VERIFIED: plugin/tools.py:1533-1548]

```python
def _last_assistant_text(session_id: str) -> str | None:
    """Fetch GET /session/{id}/message and extract the final assistant text. ..."""
    bad = _validate_generic_id(session_id, "session_id")
    if bad:
        raise ValueError(bad)
    with _client.build_client() as c:
        resp = c.get(f"/session/{session_id}/message")
        resp.raise_for_status()
        payload = resp.json()
        items = payload.get("data", []) if isinstance(payload, dict) else payload
        return _extract_final_text(items if isinstance(items, list) else [])
```

**Id-validation precedent (verbatim, `plugin/tools.py:32-33, 51-55`):** [VERIFIED: plugin/tools.py:32-55]

```python
_SESSION_ID_RE = re.compile(r"^ses_[A-Za-z0-9_-]+$")
_GENERIC_ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")

def _validate_generic_id(value, name: str = "id") -> str | None:
    """Generic safe-segment guard for internal ids (no path steering chars)."""
    if not isinstance(value, str) or not _GENERIC_ID_RE.match(value):
        return f"{name} {value!r} has invalid format"
    return None
```

Any new `/message` GET MUST validate the id first (T-10-17; WR-01 defense-in-depth). [VERIFIED: plugin/tools.py:23-55]

**D-05 reconciliation (SPEC governs):** the existing helper requires truthy `finish`, joins with `"\n"`, iterates `reversed(messages)` — against the locked NEWEST-FIRST `data` shape, `reversed()` scans oldest-first (WRONG for "newest assistant"). New function: iterate newest-first front-to-back, first qualifying assistant entry, skip synthetic `type: idle` entries and `type: reasoning` parts, no finish gate in selection rule (RESEARCH Q4 recommendation: follow SPEC literally; omission path covers missing text), CR/LF stripped, ≤ 600 code points, pass `?order=desc` explicitly (ROADMAP SC2). [CITED: 13-CONTEXT.md:53; 13-RESEARCH.md:364-368, :541-544] Locked route fact (cite, do NOT re-verify): message route returns flat newest-first `data`, text under `content[]`, assistant entries carry `parentID`. [CITED: 13-SPEC.md:18]

---

### 4. New predicate unit-test file (NEW — test, unit; placement per D-07 discretion)

**Analog — pure-function test pattern** (`tests/test_tree_watch.py:141-209`, `run_resolver` helper): synthetic session dicts + resolver call, zero I/O. [CITED: 13-RESEARCH.md:273]

**Must cover (W13-1):** strict `idle > busy`; `idle == busy` never done; idle predating busy never done; never-ran (neither timestamp) never done; terminal outcome where available — asserted on BOTH `_session_done` AND `_api_session_status` (same module, same results). `session_state` imports top-level via conftest `sys.path` insert. [CITED: 13-RESEARCH.md:576, :599]

---

### 5. `tests/test_watcher.py` (MODIFIED — test, integration harness)

#### 5a. Wave 0 gap — `_FakeWatcherClient.get` `/message` branch

**Current fallback (verbatim, `tests/test_watcher.py:236-238`):** [VERIFIED: tests/test_watcher.py:236-238]

```python
        if self.session_exc is not None:
            raise self.session_exc
        return _FakeResp(payload={"data": self.session})
```

Any unbranched path — including `/session/{id}/message` — silently receives the SESSION payload (Pitfall 2). The fake has documented ordering discipline: "EXACT /session first" (:184-185), permission-request "checked first so the request tail is never swallowed" (:194-199), "/permission BEFORE /form" (:213-215). [VERIFIED: tests/test_watcher.py:183-238]

**Proposed additive branch (RESEARCH shape, attribute names [ASSUMED]):** [CITED: 13-RESEARCH.md:481-494]

```python
# In _FakeWatcherClient.get, BEFORE the generic /session/<id> fallback:
if path.endswith("/message"):
    self.message_attempts += 1
    sid = _path_session_id(path)
    if sid in self.message_exc_sessions:
        raise self.message_exc_sessions[sid]
    return _FakeResp(payload={"data": self.messages_by_session.get(sid, self.messages)})
```

Message-entry fixtures must mirror the locked route shape (`type`, `content[]` with `type:text` parts) plus an `id` field for `parent_last_message_id` (RESEARCH A1 — `id` presence on real entries is [ASSUMED]; offline tests pin presence given a fixture `id`).

#### 5b. `_mock_watcher` pass-through extension (:286-326)

**Pattern (verbatim shape):** [VERIFIED: tests/test_watcher.py:286-326]

```python
def _mock_watcher(monkeypatch, frames=None, session=None, forms=None, ...):
    """Patch watcher._client.build_client with a fake client; returns it."""
    fake = _FakeWatcherClient(session=session, forms=forms, frames=frames or [], ...)
    monkeypatch.setattr(watcher._client, "build_client", lambda **kw: fake)
    return fake
```

Add `messages=`/`messages_exc` pass-throughs additively (allowed by D-07 — additive extension only, floor preservation). Constructor pass-through convention is already established (GATE-01/WAKE-07/WAKE-09 comment blocks, :105-121). [VERIFIED: tests/test_watcher.py:99-121, :286-326]

#### 5c. POST-recording for AC4 / zero-POST proof

`post()` records every write (:240-249, "Record every write the watcher could issue (AF-7 / T-10-18 proof)") — a parent-supervising test asserts `fake.posts == []`. GET-path recording: `form_get_paths` list exists (:225); an additive `get_paths` list may be needed for the AC4 "no `/children` path seen" assertion — check existing recording first. [VERIFIED: tests/test_watcher.py:240-249; [CITED: 13-RESEARCH.md:582]]

---

### 6. `tests/test_tree_watch.py` (MODIFIED — test, integration harness)

**Analog — offline end-to-end wake test (verbatim, :260-287):** [VERIFIED: tests/test_tree_watch.py:260-287]

```python
    now = _now_ms()
    monkeypatch.setattr(tools, "_probe_session_exists", lambda sid: "inconclusive")
    armed = json.loads(tools.watch_session({"session_id": "ses_root", "tree": True,
                                            "timeout_ms": 2000}))
    fake = _mock_watcher(
        monkeypatch,
        frames=[_frame("ses_newchild", "session.created", now)],
        session=_root_session(),
        sessions_fn=lambda attempt: (...))
    code = watcher.main(armed["command"][3:])
    out = capsys.readouterr().out
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1, f"expected exactly one stdout line, got {lines!r}"
    payload = json.loads(lines[0])
    assert code == 0
    assert payload["status"] == "done"
    assert payload["tree"]["resolved"] == 1
```

Copy: arm via `tools.watch_session`, run `watcher.main(argv[3:])`, single-line `capsys` assertion, `sessions_fn` attempt-counted session lists, `_frame()` SSE envelope helper (:329 area).

**Golden tree-shape assert precedent (:306-308, verbatim):** [VERIFIED: tests/test_tree_watch.py:306-308]

```python
    assert payload["tree"] == {"root": "ses_root", "resolved": 0,
                               "coverage": "degraded", "fired_session_id": "ses_root",
                               "sweep": _clear_sweep(1)}
```

This pins the CURRENT tree shape exactly — the AC3 byte-compat golden test must account for the new additive subfield appearing ONLY when ≥1 active child (zero-children payload byte-for-byte unchanged). [CITED: 13-RESEARCH.md:185-195, :431-434]

---

### 7. Doc targets (D-09/AC8 — four targets, verbatim citations)

| Target | Anchor | Content to update | Provenance |
|--------|--------|-------------------|------------|
| `plugin/README.md` | :161-162 "### Arm-time behavior" | Paragraph says already-done wakes `done`/`rearm: drop` — MUST add parent-supervising classification rule | [CITED: 13-RESEARCH.md:279 verbatim] |
| `plugin/COVERAGE.md` | :15 message-route row | Row exists (`| session messages (GET /session/{id}/message) | INTEGRATE | |` — reason EMPTY); record the enrichment use. Children row :30 stays OPT-OUT (404) | [CITED: 13-RESEARCH.md:280] |
| `.planning/REQUIREMENTS.md` | :53-54 + :118-119 | WAKE-12/13 rows → delivered; traceability "Pending" → delivered | [VERIFIED via 13-RESEARCH.md:49] |
| Pilot skill `SKILL.md` | :61 wake-handling guidance | Add parent-supervising wake contract. OUTSIDE repo — deliverable, NOT a repo commit (D-09/D-11) | [CITED: 13-RESEARCH.md:281] |

---

## Shared Patterns

### Shared-module import (D-01)
**Source:** `plugin/watcher.py:54-57` / `plugin/tools.py:15-20` / `plugin/client.py:12-15`
**Apply to:** `plugin/session_state.py` consumers (both call sites) + the module itself.
Package-or-script `try/except ImportError` fallback; top-level import in tests via conftest `sys.path`. [CITED: 13-RESEARCH.md:245-263]

### Id validation before path interpolation (T-10-17 / WR-01)
**Source:** `plugin/tools.py:33,51-55` (`_validate_generic_id`, `_GENERIC_ID_RE = ^[A-Za-z0-9_-]+$`); watcher's `_validate_session_id_generic`
**Apply to:** the new `/message` GET (any enrichment helper) + any new path interpolation. [VERIFIED: plugin/tools.py:32-55]

### Plugin-authored constants only (T-9-02 / 09 D-03)
**Source:** `plugin/watcher.py:202-220` (+ standalone constants :225-264)
**Apply to:** the new parent-supervising `next_action` constant — server text (incl. enrichment message text) NEVER steers guidance; enrichment text is DATA (`parent_last_message`), never guidance. [VERIFIED: plugin/watcher.py:202-220]

### Additive contract evolution (WAKE-06 / 10-03)
**Source:** `_build_payload` (watcher.py:2413-2526) — ten essentials-first keys frozen; additive tails; `tree` last. Precedents: `matched` alias (ph9), `stale`/`cancelled` (ph10), `tree` (ph10).
**Apply to:** new `tree` children subfield + `parent_last_message`/`parent_last_message_id` — all ride the additive tail; guard on `count >= 1` for byte-compat (AC3). [CITED: 13-CONTEXT.md:140; 13-RESEARCH.md:374-376]

### Best-effort degradation — stated, never fabricated (D-06/AC5)
**Source:** tree `coverage: degraded` (`_resolve_tree_members` :765-778; COVERAGE.md pattern)
**Apply to:** enrichment — any `/message` failure/missing text/interruption → fields OMITTED, wake still emitted exactly once (WAKE-02), same exit code. [VERIFIED: plugin/watcher.py:765-778; [CITED: 13-CONTEXT.md:54]]

### Single-line safety (WAKE-02)
**Source:** `_safe_line` (watcher.py:600-606) + `json.dumps(separators=(",", ":"))` in `main()` (:2568-2575)
**Apply to:** `parent_last_message` — CR/LF stripped, ≤ 600 code points (its own bound, not 300), 1000-char concise budget test required (Pitfall 4; escalation path already 966 chars). [VERIFIED: plugin/watcher.py:600-606; [CITED: 13-RESEARCH.md:420-423]]

### Offline harness + TDD floor (D-07)
**Source:** `_mock_watcher` (tests/test_watcher.py:286-326), `watches_dir` fixture (conftest), single-line `capsys` pattern, `.gsd/tdd-evidence/10-NN/` RED→GREEN precedent (main worktree)
**Apply to:** all new named tests; suite floor ≥ 286 passed / 16 skipped (re-verified 27.24s at HEAD); evidence under `.gsd/tdd-evidence/13-NN/` (dir does NOT exist in this worktree — executor creates it). [VERIFIED: tests/test_watcher.py:286-326; [CITED: 13-RESEARCH.md:275, :597-601]]

## No Analog Found

| File/Item | Role | Data Flow | Reason |
|-----------|------|-----------|--------|
| Pilot skill `SKILL.md` (out-of-repo) | docs | N/A | Outside repo by design (D-09/D-11) — deliverable reference, not a repo commit; no repo analog |
| In-stream DONE-branch classification | service | event-driven | No existing analog: the branch (:2018-2027) bypasses `_session_done` today; whether it classifies is RESEARCH Open Question 1 (recommendation: in scope) — planner decision recorded in plan |
| Parent-supervising representation (status value vs flag under `done`) | service | event-driven | Planner discretion within D-04 bounds; nearest precedent = `stale` additive status on exit 2 (10-05 D-08) — but D-04 explicitly leaves the choice open |

## Gaps the Planner Must Close

1. **Open Question 1** — in-stream `DONE_EVENTS` branch (:2018-2027) in/out of classification scope; RESEARCH recommends IN (SPEC R1 wording covers it). Not a CONTEXT-locked decision either way. [CITED: 13-RESEARCH.md:526-529]
2. **Open Question 2** — outcome "where available" permissive reading (idle > busy governs; do not over-tighten). [CITED: 13-RESEARCH.md:531-534]
3. **Open Question 3** — `tree` children subfield shape (list of `{id, agent}` vs parallel lists; membership/count contractual AC1, order not; no cap invented without flagging). [CITED: 13-RESEARCH.md:536-539]
4. **Open Question 4** — `finish` gate dropped in the NEW enrichment function per SPEC literal wording; `_extract_final_text` untouched (floor-pinned). [CITED: 13-RESEARCH.md:541-544]
5. **Wave 0 gaps** — fake `/message` branch BEFORE generic fallback; AC3 golden byte-compat test written FIRST; predicate unit tests; `.gsd/tdd-evidence/13-NN/` creation. [CITED: 13-RESEARCH.md:595-602]
6. **Payload budget test** — parent-supervising wake single line ≤ 1000 chars with realistic 12-descendant tree + 600-char message (Pitfall 4; A2 [ASSUMED]). [CITED: 13-RESEARCH.md:420-423, :519]
7. **A1 [ASSUMED]** — real `/message` entries carry an `id` usable as `parent_last_message_id`; if absent, field omitted per AC5 (graceful) but AC2 live clause fails — verify at E-30 sample time. [CITED: 13-RESEARCH.md:518]
8. **A5 [ASSUMED]** — blocked-first precedence in `_check_api` unchanged this phase. [CITED: 13-RESEARCH.md:522]

## Metadata

**Analog search scope:** `plugin/` (client.py, watcher.py, tools.py, README.md, COVERAGE.md), `tests/` (test_watcher.py, test_tree_watch.py, test_launch_session.py, conftest.py), `.planning/` (REQUIREMENTS.md), out-of-repo pilot skill path. No `.codegraph/` index exists in this repo — Read/Grep per project rule (same method note as 13-RESEARCH.md).
**Files scanned:** 12 source/test files read or cited; all named repo analogs git-tracked (`git ls-files` 2026-12-11).
**Pattern extraction date:** 2026-12-11
**Branch:** `gsd/phase-13-wake-classification` (D-11 lock; no checkout/merge/push performed). No files under `plugin/` or `tests/` modified; nothing committed (analysis-only mandate).
