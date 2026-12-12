# Phase 14: Read-Only Session Messages Tool — Research

**Researched:** 2026-12-12
**Domain:** Python Hermes plugin — read-only HTTP GET tool over the OpenCode session-messages route; offline pytest suite; plugin doc surfaces
**Confidence:** MEDIUM-HIGH (route/API shape from authoritative Context7 sources — MEDIUM tier per `classify-confidence --provider context7`; in-repo anchors verified by direct file reads this session)

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

- **D-01:** Multiple text parts of one message are concatenated in server order with a `"\n"` separator — the established `_extract_final_text` precedent (`plugin/tools.py:1536`). Parts themselves are returned VERBATIM (no strip, no normalization — this deliberately DIFFERS from the internal helper, which strips each part; the tool contract is NEG-2 code-point-exact). The held-out edge test from `14-SPEC.md` Edge Coverage (R3 encoding, backstop) pins the observed separator contract.
- **D-02:** `full_text` semantics (parameter locked by DOE-01 with default `true`; its behavior is NOT specified in SPEC.md — agent discretion, flagged for reviewer): `true` (default) → verbatim code points, no normalization; `false` → single-line-safe compact view (CR/LF and whitespace runs collapsed to single spaces), mirroring the wake-payload single-line convention. Truncation NEVER occurs in either mode (DOE-2/NEG-2). The tool description documents both modes; a held-out test pins both modes. NEG-2's code-point-equality assertion applies to the verbatim path (`full_text=true`, default).
- **D-03:** `last_text_only: true` selection: the newest ASSISTANT message containing ≥1 text part, searched in server order — NO `finish` gate (SPEC wording governs: "the newest assistant message containing text parts"; this differs from `_extract_final_text`, which requires truthy `finish` — the internal helper is NOT reused for selection, see D-04). The search skips synthetic `idle` entries and non-assistant types (user/tool-only entries never satisfy the target). Returns the AC2 field set `session_id`/`text`/`created`/`message_id`, text verbatim and untruncated (>1000 chars when applicable). No assistant text → structured empty result, never fabricated text (NEG-3).
- **D-04:** New handler `read_session_messages(params: dict | None = None, **kwargs) -> str` in `plugin/tools.py` (established tool-shell signature), registered via `ctx.register_tool` in `plugin/__init__.py` (12 → 13). The internal helpers `_extract_final_text` (:1514) / `_last_assistant_text` (:1540) and the watcher WAKE-12 enrichment are NOT refactored and NOT reused for selection/order — NEG-4 contract preservation. The new handler reuses the client and validators only; it implements the SPEC selection/order/shape independently.
- **D-05:** Fetch shape: exactly one `c.get(f"/session/{session_id}/message")` per tool call via `_client.build_client()` (runtime `service.json` Basic auth, FOUND-02/03) — no query parameters (matches the `_last_assistant_text` precedent; ordering is enforced client-side, see D-09), no polling, no retry, no second route (NEG-7; request-count assertion). The WAKE-12 `?order=desc` hint is a wake-path precedent only; the tool does not depend on server ordering.
- **D-06:** Strict shape gate: `_validate_session_id` (`^ses_[A-Za-z0-9_-]+$`, `plugin/tools.py:38`) runs BEFORE any URL interpolation — catalog tools receive arbitrary caller input. `_validate_generic_id` (:53) stays reserved for internal/server-returned ids (the `_last_assistant_text` docstring convention). Invalid shape → structured error with ZERO requests issued (AC5, T-10-17 convention).
- **D-07:** Error & empty-result shapes follow the existing `tools.py` convention `json.dumps({"status": "error", "detail": ...})` for: invalid-shape id, invalid params (non-integer/bool/string `limit`, `limit ≤ 0`, unknown `role`), and server 404/non-200. Structured empty results: full mode on an empty session → `{"status": "ok", "session_id": ..., "messages": [], "count": 0}` (AC3 "empty list"); `last_text_only` with no assistant text → `{"status": "empty", "session_id": ...}` — no fabricated `text`/`created`/`message_id` fields (NEG-3). Exact key sets are planner discretion within the AC2/AC3/NEG-3 bounds; named tests pin the observed contract.
- **D-08:** `limit`: default 5 (DOE-01 locked). Integer only — bool/float/string → structured error (SPEC precision edge); `≤ 0` → structured error (SPEC boundary edge); `limit` > available → returns all available (SPEC adjacency edge, no padding, no error). Slicing is CLIENT-SIDE after filtering — no server-side limit query parameter (single-GET constraint D-05; matches existing helper behavior of fetching the full list).
- **D-09:** `role` ∈ {assistant, user, all} (DOE-01 locked); default `"all"` (agent discretion — SPEC does not lock the default; full mode returns both roles newest-first). Invalid value → structured error (closed set, consistent with `limit` validation). `last_text_only` IGNORES `role` — DOE-02 always targets assistant text.
- **D-10:** Ordering contract: newest-first; equal timestamps → stable deterministic order by message id (AC3). The client-side stable sort IS the contract (server arrival order alone cannot guarantee id-stability); tie direction = message id descending, consistent with newest-first — planner may adjust the tie rule within named-test bounds.
- **D-11:** Default `false` → output carries NO tool entries (the `tool_parts` key is absent). `true` → additive per-message `tool_parts` list of `{"name", "status"}` objects, verbatim from the server (no normalization — SPEC R4 encoding edge), in server order within each message. A message with no tool parts → `"tool_parts": []` (SPEC R4 adjacency edge, no crash). Reasoning parts never surface as text (they are not text parts) and no parameter exposes reasoning content (DOE-01 locks the parameter set).
- **D-12:** Synthetic entries with `type == "idle"` are excluded from ALL output in ALL modes (watcher WAKE-12 precedent, 13-CONTEXT D-05); no inclusion parameter exists this phase (DOE-01 lock; SPEC adjacency edge R3). Exclusion happens before ordering/slicing so `limit` counts real messages only.

### Carried locks (cite — do NOT re-decide)

- Registered tool count becomes 13 ONLY through this phase's registration (the phase-10 D-02 "12 tools" one-way lock is superseded by DOE-08/AC8 for phase 14); README publishes the count in BOTH tracked and installed trees.
- Exit-code contract, wake payload contract, `oneshot_session` contract, watcher wake contracts: unchanged (NEG-4; regression suite green).
- GET-only HTTP surface (DOE-06); verbatim text (NEG-2); no disk persistence of message content (NEG-6); exactly one GET per call (NEG-7).
- Offline suite floor ≥ phase-13 baseline (≥ 286 passed / 16 skipped plus phase-13 additions; suite command `env -u PYTHONPATH .venv/bin/python -m pytest tests/ -x`, project venv Python 3.14.9 — README line 218 still reads "242 passed", a stale pre-phase-13 figure: planner verifies the actual count at execution time; DOE-08 mandates the TOOL-COUNT update, the baseline-line refresh is an optional docs hygiene item).
- Branch lock: `gsd/phase-14-read-session-messages` (worktree `/root/workspace/hermes-opencode-bridge-wt-phase14`, base dev `ec044b3`); no checkout/switch/merge/push (session constraint + ROADMAP out-of-scope).
- TDD discipline per 10-09/10-11/13 precedent: RED→GREEN commits per task, evidence under `.gsd/tdd-evidence/14-NN/`; atomic commits with explicit pathspecs.

### the agent's Discretion

- Exact JSON key sets within the D-07 bounds (status vocabulary, `messages`/`count` naming) — named tests pin the observed contract.
- Tie-break mechanics within D-10 (direction is chosen; the named test locks whatever ships).
- Test file naming/placement (new named file or existing `tests/` files) within suite-floor preservation.
- `full_text=false` collapse mechanics within D-02 (whitespace runs → single space; never truncation).
- Tool description wording (README + catalog) within DOE-01/DOE-08 bounds.

### Deferred Ideas (OUT OF SCOPE)

- Synthetic-`idle` inclusion flag — blocked by the DOE-01 parameter lock; a future phase may revisit if issue #10 consumers ask for it.
- Message search across sessions / streaming / writing — not requested by issue #10 (SPEC out-of-scope).
- README suite-baseline line refresh (line 218 "242 passed" is stale vs the ≥286 phase-13 floor) — optional docs hygiene for the planner; DOE-08 mandates only the tool-count update.
- Generic tool dispatcher (todo) — separate Active requirement in PROJECT.md, no DOE mapping.
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| DOE-01 | `read_session_messages` tool exposed in the bridge catalog: `session_id` required, `limit` default 5, `role` assistant/user/all, `last_text_only` default false, `include_tool_parts` default false, `full_text` default true; GET-only | Registration pattern verified (12 `ctx.register_tool` calls in `plugin/__init__.py:9-81`; new schema in `plugin/schemas.py` flat-dict convention); catalog discovery mechanics via Hermes Tool Search bridge (Context7); GET-only asserted by request-log test (`fake.posts == []` precedent) |
| DOE-02 | `last_text_only: true` returns the final assistant text untruncated with `session_id`/`text`/`created`/`message_id` | `created` source resolved: message entries carry `time: {created}` epoch-ms, NOT a top-level `created` [CITED: Context7 /anomalyco/opencode]; selection predicate (newest assistant with text parts, no finish gate) differs from `_extract_final_text` [VERIFIED: plugin/tools.py:1524-1537] — D-03/D-04 lock independent implementation |
| DOE-03 | Full mode returns messages newest-first, synthetic `idle` entries excluded by default, text parts concatenated | Route ordering facts: default order NOT guaranteed desc [CITED: Context7] — client-side sort by `(time.created, id)` desc is the contract (D-10); `Session.Message.Idle` shape confirmed [CITED: Context7]; user messages carry top-level `text`, not `content[]` [CITED: Context7] — handler must read both shapes |
| DOE-04 | `include_tool_parts: true` returns tool names and statuses; default omits them | Server tool-part shape: `{type: "tool", id, name, executed?, state: ToolState, time}` — `name` is a top-level key; status lives INSIDE `state`, there is no top-level `status` key [CITED: Context7 /anomalyco/opencode packages/schema/src/session-message.ts] — D-11's `{"name", "status"}` mapping is an extraction, pinned by named tests (Assumption A2) |
| DOE-05 | Unknown/invalid `session_id` returns a structured error, no crash, no side effect | `_validate_session_id` strict gate `^ses_[A-Za-z0-9_-]+$` verbatim [VERIFIED: plugin/tools.py:34] before interpolation; T-10-17 convention; route errors `SessionNotFoundError` are non-2xx → `raise_for_status` → structured error (D-07) |
| DOE-06 | Only `GET /session/{id}/message` is used; no abort/close/prompt/form/permission reply | Single-route fetch precedent `_last_assistant_text` [VERIFIED: plugin/tools.py:1550-1555]; zero-POST assertion precedent `fake.posts == []` [VERIFIED: tests/test_permission_gate.py:323 et al., tests/test_tree_watch.py, tests/test_w13_validation_gaps.py:95] |
| DOE-07 | Offline suite green + named tests for ordering, concatenation, last_text_only, tool parts and errors; `oneshot_session` contract unchanged | Baseline measured THIS session: `332 passed, 16 skipped in 29.85s` from the worktree CWD with the main-repo venv interpreter [VERIFIED: pytest run 2026-12-12]; oneshot regression tests exist at tests/test_launch_session.py:693-798 and must pass untouched |
| DOE-08 | `plugin/README.md`, `plugin/COVERAGE.md` and the tool catalog updated; no implementation outside the bridge repo | Doc surfaces located: plugin/README.md:7 ("registering 12 tools"), :218 (stale "242 passed, 16 skipped"), :223 (tool-baseline grep "must be **12**"), per-tool sections (:43-265); installed tree README.md:7 same count; ROOT README.md:7 also says "12 tools" (planner decision — see Open Questions Q3); COVERAGE.md:15 message-route row (currently WAKE-12 reason) |
</phase_requirements>

## Summary

Phase 14 is a **single-handler, single-route, offline-testable** phase. Every building block already exists in-repo: the strict `session_id` shape gate (`_validate_session_id`, tools.py:38), the httpx client with runtime `service.json` Basic auth (`_client.build_client()`, client.py:23-29), the message-route fetch precedent (`_last_assistant_text`, tools.py:1540-1555 — one `GET /session/{id}/message`, no query params), the tool-shell signature (`def name(params: dict | None = None, **kwargs) -> str` returning a JSON string), the structured-error convention (`{"status": "error", "detail": ...}`), the registration pattern (12 `ctx.register_tool` calls in `plugin/__init__.py`), and the test-harness pattern (inline `FakeClient` monkeypatched onto `tools._client.build_client` with request-log assertions; `fake.posts == []` zero-POST precedent). The work is: write the handler (validate → one GET → unwrap → filter idle → role filter → extract text/tool-parts → client-side sort → limit slice → JSON), add the 13th registration + schema, write named offline tests, update four doc surfaces.

The research's critical NEW findings come from the authoritative OpenCode schema docs (Context7 `/anomalyco/opencode`), which refine three fields the locked decisions reference but never fully specified: **(1)** message entries carry `time: {created}` (epoch-ms nested object), not a top-level `created` — AC2's `created` field maps from `entry["time"]["created"]`, and the existing offline fixtures (`_message_entry`, test_watcher.py:399-409) do NOT carry any timestamp, so Wave 0 must build a richer fixture; **(2)** assistant tool parts are `{type: "tool", id, name, executed?, state: ToolState, time}` — `name` is top-level but status lives INSIDE `state` (no top-level `status` key), so D-11's `{"name", "status"}` output is an extraction (`name` from the part, `status` from `state`), to be pinned by named tests against the observed server shape; **(3)** user messages carry a TOP-LEVEL `text` string (plus `files`/`agents`/`skills`), not a `content[]` array — full mode with `role: "user"` or `"all"` must read both shapes defensively. Two further route facts matter for the contract wording: the server's default ordering is NOT guaranteed newest-first (docs say "Use desc for newest first"), which independently confirms D-10's client-side-sort-is-the-contract decision; and "Items still in the inbox aren't included" — a live session's newest message may lag the route. The single-GET/no-query-params constraint (D-05) also means the tool sees only the server's default first page (page size undocumented) — a visibility limitation to state in the tool description, not to fix with pagination (NEG-7 locks one GET).

On the Hermes side, "discoverable via tool_search" (success criterion 1) is satisfied automatically by `ctx.register_tool`: when Tool Search activates, registered tools enter the deferred-tool catalog searched by `tool_search`, whose matching is keyword-over-tool-text ("every word must match tool text") — so the schema `description` wording is the discoverability surface (planner discretion area). The repo's flat-dict schema convention (`{type: "object", properties, required, description}`, schemas.py:1-6 et al.) is what the installed gateway consumes — follow it, not the docs' `{name, description, parameters}` example shape. **No new dependencies** (SPEC constraint: existing httpx/pydantic stack only) — verified installed: httpx 0.29.0, pydantic 2.14.4, pytest 9.2.0, Python 3.14.9.

**Primary recommendation:** Implement `read_session_messages` as an independent handler in `plugin/tools.py` per D-04 (reuse validators + client only; never the selection helpers), with a Wave-0 fixture richer than `_message_entry` (adds `time.created`, tool parts, user-entry shapes), named tests pinning every SPEC edge, and the four doc surfaces updated; treat the three Context7-derived field mappings (`time.created`, `state.status`, user top-level `text`) as assumptions to be pinned by named tests, with defensive reads for shape variance.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Tool registration + catalog discovery | Plugin registration tier (`plugin/__init__.py` + `plugin/schemas.py`) | — | `ctx.register_tool` is the only exposure path; Tool Search indexes registered tools automatically [CITED: Context7 /nousresearch/hermes-agent] |
| Param validation (session_id shape, limit, role) | Handler tier (`plugin/tools.py`) | — | Validation-before-interpolation is the T-10-17 convention; invalid input → structured error with ZERO requests (D-06/AC5) |
| Message retrieval | HTTP client tier (`plugin/client.py` via `_client.build_client()`) | OpenCode serve API (external, unchanged) | Exactly one GET per call (D-05/NEG-7); Basic auth resolved at runtime (FOUND-02/03) — no new transport |
| Selection / ordering / slicing / text extraction | Handler tier (`plugin/tools.py`, new code) | — | Client-side pipeline per D-03/D-10/D-12; server order not trusted (default order not guaranteed desc [CITED: Context7]); helpers NOT reused (D-04/NEG-4) |
| Synthetic-idle exclusion | Handler tier | watcher.py precedent (read-only reference) | D-12: exclusion before ordering/slicing; no inclusion parameter |
| Offline tests | tests/ tier (pytest, inline FakeClient) | — | No live service needed; request-log assertions prove GET-only + one-GET (AC6/NEG-7) |
| Docs (count 13, route ledger, tool section) | plugin/README.md + plugin/COVERAGE.md + root README.md (decision) | installed tree (rsync deploy) | DOE-08; installed README is a copy of plugin/README.md — tracked edit + rsync covers both trees |

## Standard Stack

### Core

**No new packages are installed by this phase** (SPEC constraint: "No new dependencies beyond the existing httpx/pydantic stack"). The stack below is the existing, verified-at-HEAD stack — versions probed from the project venv this session.

| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| Python | 3.14.9 (project venv) | Runtime | [VERIFIED: `/root/workspace/hermes-opencode-bridge/.venv/bin/python --version` → "Python 3.14.9", run 2026-12-12]; README ABI caveat: never run system python3 (3.12.3) under the gateway's site-packages — `_pydantic_core … unknown location` ABI mismatch [VERIFIED: plugin/README.md:218 area, read this session] |
| httpx | 0.29.0 | Single GET to OpenCode serve API | [VERIFIED: pip list in project venv, 2026-12-12]; already wired via `_client.build_client()` [VERIFIED: plugin/client.py:23-29] |
| pydantic | 2.14.4 | Config models (runtime service.json) | [VERIFIED: pip list in project venv, 2026-12-12]; no new schema models needed — tool schemas are plain dicts |
| pytest | 9.2.0 | Offline suite | [VERIFIED: pip list in project venv, 2026-12-12]; suite ran green this session: "332 passed, 16 skipped in 29.85s" |

### Supporting

| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| stdlib `json` / `re` | — | Tool result serialization; id shape gates | Always — every registered tool returns `json.dumps(...)` [VERIFIED: plugin/tools.py:74-86 pattern] |

### Alternatives Considered

| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| Independent handler (D-04) | Reuse `_last_assistant_text`/`_extract_final_text` | Locked OUT by D-03/D-04/NEG-4: the helper requires truthy `finish`, strips parts, iterates `reversed()` — wrong selection/order/verbatim contract for this tool [VERIFIED: plugin/tools.py:1514-1537] |
| Client-side sort (D-10) | Server `?order=desc` query param | Locked OUT by D-05 (no query params) and independently justified: server default order is NOT guaranteed desc [CITED: Context7 /anomalyco/opencode — "order?: asc | desc … Use desc for newest first"] |
| Server-side `limit` param | Client-side slice | Locked OUT by D-05/D-08 (no query params; slice after filtering so `limit` counts real messages) |
| New `tests/test_read_session_messages.py` | Extend test_launch_session.py | Planner discretion (CONTEXT); new file recommended — keeps the 5 named behavior groups isolated and the suite-floor arithmetic clean |

**Installation:** none. **Version verification:** done via `pip list` in the project venv (table above); no registry installs in this phase, so the Package Legitimacy Gate is not applicable.

## Package Legitimacy Audit

**Not applicable — this phase installs no external packages.** SPEC constraint (verbatim): "No new dependencies beyond the existing httpx/pydantic stack" [VERIFIED: .planning/phases/14-read-only-session-messages-tool/14-SPEC.md:80, read this session]. All packages in the Standard Stack table are already installed in the project venv and already used by the shipped plugin code. No `npm view`/`pip index` legitimacy probes were run because no package enters the dependency surface.

## Architecture Patterns

### System Architecture Diagram

```
Hermes pilot (model turn)
   │  Tool Search active? deferred catalog:
   ▼
tool_search("session messages read transcript") ──keyword match over schema description──▶ read_session_messages entry
   │  tool_describe → full JSON schema;  tool_call → arguments
   ▼
read_session_messages(params, **kwargs) -> str          [plugin/tools.py — NEW handler]
   │
   ├─ 1. validate: session_id strict gate ^ses_[A-Za-z0-9_-]+$   → fail: {"status":"error",...} ZERO requests (D-06)
   ├─ 2. validate: limit int-only (bool rejected!), >0; role ∈ {assistant,user,all}; booleans for flags → fail: structured error (D-08/D-09)
   │
   ├─ 3. ONE GET  c.get(f"/session/{session_id}/message")         via _client.build_client()
   │        │        (no query params, D-05; Basic auth from runtime service.json, FOUND-02/03)
   │        ▼
   │   OpenCode serve  GET /api/session/{id}/message
   │        │        → 200 {data: Session.Message.Info[], cursor:{previous?,next?}}   [CITED: Context7 /anomalyco/opencode]
   │        │        → non-2xx / raise → {"status":"error","detail":...} (D-07); never a retry (NEG-7)
   │
   ├─ 4. unwrap: payload["data"] if dict else payload; non-list → structured error/empty (D-07)
   ├─ 5. filter: drop type=="idle" synthetic entries BEFORE sort/slice (D-12); drop reasoning parts from text
   ├─ 6. role filter: assistant | user | all(=assistant+user; see Assumption A3)
   ├─ 7. per message: text = "\n".join(content[] type:text parts, VERBATIM)  [D-01]
   │        user entries: read top-level "text" OR content[] parts — defensive both shapes [CITED: Context7; A4]
   │        include_tool_parts=true → tool_parts=[{"name": part.name, "status": state.status}...]  [D-11; A2]
   │        full_text=false → collapse CR/LF + whitespace runs to single spaces (never truncate)  [D-02]
   ├─ 8. sort: newest-first by (time.created, id) desc — client-side stable sort IS the contract  [D-10; A7]
   ├─ 9. slice: first `limit` (default 5); limit > available → all available, no padding  [D-08]
   ▼
JSON string result:
   last_text_only=true  → {"status":"ok","session_id","text","created","message_id"} | {"status":"empty","session_id"} (NEG-3)
   last_text_only=false → {"status":"ok","session_id","messages":[...],"count":N} | empty list on empty session (AC3)
```

### Recommended Project Structure

No new directories. Touched files (all inside the bridge repo — NEG-5):

```
plugin/
├── tools.py          # NEW handler read_session_messages beside existing tool shells (D-04)
├── schemas.py        # NEW READ_SESSION_MESSAGES_SCHEMA (flat-dict convention)
├── __init__.py       # 13th ctx.register_tool call
├── README.md         # count 13 (:7), Tools overview, new tool section, optional baseline refresh (:218)
└── COVERAGE.md       # message-route row (:15) reason updated for the tool surface
tests/
└── test_read_session_messages.py   # NEW named test file (recommended; placement is discretion)
README.md             # root — "12 tools" line (:7): planner decision, see Open Questions Q3
```

### Pattern 1: Tool shell (handler form)

**What:** Every registered tool is `def name(params: dict | None = None, **kwargs) -> str` returning a JSON string; errors are `json.dumps({"status": "error", "detail": ...})`; never raises to the caller.
**When to use:** Always — D-04 locks this form for `read_session_messages`.
**Example (shipped precedent, verbatim shape):**

```python
# Source: plugin/tools.py:74-86 (health_check) — read this session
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

The new handler wraps ALL of steps 1-9 above in this try/except envelope: `httpx.HTTPError` → structured error (server 404/non-200, AC5); bare `Exception` → structured error (no crash, AC5/NEG-3).

### Pattern 2: Validation before ANY URL interpolation (T-10-17)

**What:** The strict shape gate runs first; invalid shape returns a structured error with ZERO requests issued.
**When to use:** `session_id` is caller-supplied (catalog tool) — the strict `_validate_session_id` gate applies, NOT the generic guard.
**Example (verbatim, read this session):**

```python
# Source: plugin/tools.py:34-44 — read this session
_SESSION_ID_RE = re.compile(r"^ses_[A-Za-z0-9_-]+$")

def _validate_session_id(value) -> str | None:
    """Return an error detail if `value` is not a well-formed OpenCode session id."""
    if not isinstance(value, str) or not _SESSION_ID_RE.match(value):
        return (f"session_id {value!r} has invalid format "
                "(expected ses_<id>; a herdr workspace/tab/pane id is not one; "
                "pass a ses_... id or agent_name)")
    return None
```

`_validate_generic_id` (tools.py:53-57, `_GENERIC_ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")`) stays reserved for internal/server-returned ids per D-06 — do NOT use it for the catalog input.

### Pattern 3: Single-GET fetch + envelope unwrap

**What:** One `c.get(f"/session/{session_id}/message")` through `_client.build_client()`, then unwrap `payload.get("data", []) if isinstance(payload, dict) else payload`.
**When to use:** D-05 locks exactly this fetch shape (no query params — note the WAKE-12 watcher uses `?order=desc`, but that is a wake-path precedent only; the tool does not depend on server ordering).
**Example (verbatim, read this session):**

```python
# Source: plugin/tools.py:1550-1555 (_last_assistant_text fetch core) — read this session
    with _client.build_client() as c:
        resp = c.get(f"/session/{session_id}/message")
        resp.raise_for_status()
        payload = resp.json()
        items = payload.get("data", []) if isinstance(payload, dict) else payload
```

The response envelope is `{data: Session.Message.Info[], cursor: {previous?, next?}}` [CITED: Context7 /anomalyco/opencode — packages/protocol/src/groups/message.ts]; the unwrap above handles both the dict envelope and a bare list.

### Pattern 4: Offline test harness (inline FakeClient + request-log assertions)

**What:** Tests monkeypatch `tools._client.build_client` with a per-test `FakeClient` class that records GET paths and POSTs; assertions prove GET-only (`fake.posts == []`), exactly-one-GET (request count / path list), and fixture-driven behavior.
**When to use:** Every test in the new suite — no live service, no shared fixture needed.
**Example (shipped precedents, read this session):**

```python
# Source: tests/test_list_sessions.py:14-23 pattern — read this session
class FakeResp:
    def __init__(self, payload): self.payload = payload; self.status_code = 200
    def raise_for_status(self):
        if self.status_code >= 400:
            raise httpx.HTTPStatusError("err", request=httpx.Request("GET", "/"), response=httpx.Response(self.status_code))
    def json(self): return payload
class FakeClient:
    def __init__(self, *a, **kw): pass
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def get(self, path): return FakeResp(...)   # extend: record path; branch on /message suffix
monkeypatch.setattr(tools._client, "build_client", lambda **kw: FakeClient())
```

Zero-POST assertion precedent: `assert fake.posts == []` appears throughout tests/test_permission_gate.py (e.g. :323, :1273 "a form gate must never POST (AF-7)"), tests/test_tree_watch.py (:494 et al.), tests/test_w13_validation_gaps.py:95 — read via grep/sed this session. The watcher fake (tests/test_watcher.py:188-264) additionally records `message_attempts` / `message_requests` — the same recorder pattern suits the new tool's NEG-7 request-count assertion. NOTE: the watcher fake patches `watcher._client`, the new tool patches `tools._client` — do not cross wires.

### Pattern 5: Registration (schema dict + register_tool)

**What:** A flat-dict schema in `plugin/schemas.py` + a `ctx.register_tool(name=..., toolset="hermes_opencode_bridge", schema=..., handler=...)` call in `plugin/__init__.py`.
**When to use:** The 13th tool — DOE-01/AC1.
**Example (convention, verbatim from shipped schema):**

```python
# Source: plugin/schemas.py:37-42 (FORM_SCHEMA) — read this session
FORM_SCHEMA = {
    "type": "object",
    "properties": {"session_id": {"type": "string", "description": "OpenCode session id"}},
    "required": ["session_id"],
    "description": "List pending ask-user forms for a session",
}
```

The new `READ_SESSION_MESSAGES_SCHEMA` follows this flat shape (NOT the Hermes docs' `{name, description, parameters}` example — the repo convention is what the installed gateway consumes [CITED: Context7 /nousresearch/hermes-agent; repo convention VERIFIED: plugin/schemas.py:1-161, read this session]). Discovery mechanics: registered tools enter the Tool Search deferred catalog; `tool_search` matches keywords over tool text ("every word must match tool text"), `tool_describe` loads the schema, `tool_call` invokes [CITED: Context7 /nousresearch/hermes-agent — tools/tool_search.py]. Consequence: the schema `description` wording is the discoverability surface — include plain keywords ("read", "session messages", "transcript", "history", "assistant") within the DOE-01 bounds (planner discretion).

### Anti-Patterns to Avoid

- **Reusing `_extract_final_text` / `_last_assistant_text` / watcher `_parent_last_message` for selection or order:** locked out by D-03/D-04/NEG-4 — the helper's finish gate, part-stripping, `reversed()` iteration, and the watcher's 600-code-point/single-line bounds are all wrong for this contract [VERIFIED: plugin/tools.py:1514-1555; plugin/watcher.py:648-708, read this session].
- **Trusting server arrival order:** default order is NOT guaranteed newest-first [CITED: Context7]; client-side sort is the contract (D-10).
- **Sending `?order=desc` or `?limit=` or `?type=`:** D-05 locks no query params; NEG-7 locks one GET.
- **Adding an idle-inclusion or reasoning-exposure parameter:** DOE-01 locks the parameter set (D-11/D-12).
- **Fabricating fields on degradation:** NEG-3 — empty results carry no `text`/`created`/`message_id` (D-07 shapes).
- **Persisting message content:** NEG-6 — no disk writes beyond the tool response (do not touch the watches/ state dir, no logging of message text).
- **Updating the installed tree by hand:** the install root is deployment-only — repo → rsync → reload → verify [VERIFIED: plugin/README.md "Verifying the wake contract" section, read this session].

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| HTTP transport + auth | A new client / requests / curl | `_client.build_client()` (plugin/client.py:23-29) | Runtime service.json Basic auth + `/api` base_url + timeout already solved (FOUND-02/03); D-05 mandates it |
| Id shape validation | New regex / manual checks | `_validate_session_id` (tools.py:38-44) | T-10-17 convention; blocks `/`, `..`, whitespace, `?`, `#` path steering |
| Error serialization | Custom exception types | `json.dumps({"status": "error", "detail": ...})` | The established convention every registered tool follows (D-07) |
| Test HTTP seam | Mock library / respx | Inline `FakeClient` + `monkeypatch.setattr(tools._client, "build_client", ...)` | The shipped pattern in 8+ test files; zero new deps; request-log assertions are the AC6/NEG-7 proof |
| Tool registration plumbing | A dispatcher / dynamic loader | One `ctx.register_tool` call + one schema dict | 12 shipped precedents; the generic dispatcher is a deferred todo, explicitly out of this phase |
| Message selection logic | Refactor of `_extract_final_text` | Independent handler code (D-04) | NEG-4 contract preservation — the old helper's contract is locked and regression-tested |

**Key insight:** the phase's risk is NOT infrastructure (everything exists) — it is **contract fidelity**: the server's real field shapes (`time.created`, tool-part `state`, user top-level `text`) differ from what the locked decisions' vocabulary implies, and the offline fixtures in-repo were built for the watcher's narrower needs (no timestamps, no tool parts). The plan's center of gravity is fixture/test design that pins the observed server contract.

## Common Pitfalls

### Pitfall 1: `created` is nested — `time.created`, not top-level
**What goes wrong:** AC2 requires a `created` field; a handler reading `entry.get("created")` returns `None` on every real entry.
**Why it happens:** Message entries carry `time: {created}` (epoch-ms object) per the OpenCode schema; the repo's own docstring for the message shape (`{type, finish, content:[{type,text}]}`, tools.py:1517-1520) never mentions timestamps, and the offline fixture `_message_entry` (test_watcher.py:399-409) has NO time field at all. [CITED: Context7 /anomalyco/opencode — Session.Message.Assistant/User/Idle all carry `time: {created}`; VERIFIED: plugin/tools.py:1514-1521, tests/test_watcher.py:399-409 read this session]
**How to avoid:** Map AC2 `created` ← `entry.get("time", {}).get("created")` defensively (missing → `None`, never fabricated — NEG-3); build the Wave-0 fixture WITH `time: {created: ...}` values.
**Warning signs:** a test asserting `created is not None` against the old `_message_entry` shape fails silently in production but passes offline if the fixture lacks the field too — pin BOTH a present-timestamp case and a missing-timestamp degradation case.

### Pitfall 2: tool-part status lives inside `state`, not a top-level `status`
**What goes wrong:** D-11's `{"name", "status"}` extraction reads `part.get("status")` → always `None`.
**Why it happens:** The server's assistant tool part is `{type: "tool", id, name, executed?, state: ToolState, time: {...}}` — `name` IS top-level, but status is carried by `state` (a ToolState union); there is no top-level `status` key in the schema. [CITED: Context7 /anomalyco/opencode — packages/schema/src/session-message.ts AssistantTool]
**How to avoid:** Extract `name` from the part; read status defensively from `state` (recommended: `state.get("status")` when `state` is a dict, else `None`); pin the observed mapping with a named test using a fixture shaped like the schema. The live v2.4.5 shape is NOT verified in-repo (the WAKE-12 helper explicitly skips tool parts) — this is Assumption A2; if the executor can do a single live probe of a tool-bearing session at execution time, record the observed keys in the test (optional; offline-only is acceptable per phase boundary).
**Warning signs:** `tool_parts` entries with `"status": null` on a session that clearly ran tools.

### Pitfall 3: user messages carry top-level `text`, not `content[]`
**What goes wrong:** Full mode with `role: "user"` (or `"all"`) returns empty text for every user message.
**Why it happens:** `Session.Message.User` is `{id, time: {created}, text: string, files?, agents?, skills?, type: "user"}` — the text is a TOP-LEVEL string, not a `content[]` parts array (that is the assistant shape). [CITED: Context7 /anomalyco/opencode — Session.Message.User]
**How to avoid:** Defensive read for every message: if `content` is a list → join type:text parts; elif top-level `text` is a non-empty string → use it; else → empty. Pin both shapes with named tests (assistant multi-part + user top-level-text).
**Warning signs:** user entries present in `messages` but with empty/missing text.

### Pitfall 4: server default ordering is NOT newest-first
**What goes wrong:** Output order flips or becomes nondeterministic across server versions.
**Why it happens:** The docs say `order?: "asc" | "desc"` — "Use desc for newest first or asc for oldest first" — i.e., the DEFAULT is not guaranteed desc. (Phase-13's live probe recorded "flat newest-first `data`" [CITED: 13-RESEARCH.md:289 citing 13-SPEC.md:18] — but D-05 forbids relying on query params and D-10 makes the client-side sort the contract, so this conflict is moot by design.) [CITED: Context7 /anomalyco/opencode — GET /api/session/:sessionID/message]
**How to avoid:** Sort client-side by `(time.created, id)` descending — a stable sort IS the contract (D-10). Never `reversed()` the raw list as the ordering strategy.
**Warning signs:** a fixture in oldest-first server order producing oldest-first output.

### Pitfall 5: `limit` validation — bool is an int in Python
**What goes wrong:** `read_session_messages({"limit": True})` passes `isinstance(limit, int)` and slices to 1 message.
**Why it happens:** `bool` subclasses `int`; D-08 requires bool → structured error. The repo has direct precedent for this hazard class (quick 261212-byt: "WR-01 hardening: reject bool timestamps in is_terminal" [VERIFIED: .planning/STATE.md:181]).
**How to avoid:** Check `isinstance(limit, bool)` FIRST → structured error; then `isinstance(limit, int)`; then `limit > 0`. Named tests for each: `True`, `5.0`, `"5"`, `0`, `-1`.
**Warning signs:** a `limit: true` call returning data instead of an error.

### Pitfall 6: idle exclusion must precede sort/slice
**What goes wrong:** `limit` counts synthetic idle rows, or idle entries surface in output.
**Why it happens:** D-12 locks "Exclusion happens before ordering/slicing so `limit` counts real messages only"; the watcher precedent skips `type == "idle"` entries [VERIFIED: plugin/watcher.py:684-685]. The server's Idle type is `{id, time:{created}, type:"idle", outcome, error?}` [CITED: Context7].
**How to avoid:** Filter pass first, then sort, then slice; named test: a session with interleaved idle rows returns exactly `limit` REAL messages and zero `type: "idle"` entries.
**Warning signs:** `count` ≠ number of real messages; an idle row in `messages`.

### Pitfall 7: single GET sees only the server's default first page
**What goes wrong:** On a long session, the "newest" messages the tool returns are not the session's true newest (or the first page is the OLDEST N, depending on server default order).
**Why it happens:** D-05 forbids query params and NEG-7 forbids a second GET; the endpoint paginates with an opaque `cursor` and "When omitted, the endpoint returns its default page size" (size undocumented in the schema docs). [CITED: Context7 /anomalyco/opencode — GET /api/session/:sessionID/message parameters]
**How to avoid:** Do NOT add pagination (locked out). State the limitation honestly in the tool description + README section ("returns at most the server's default first page, sorted newest-first; for full transcripts use OpenCode directly"). The client-side sort still makes the returned page internally correct.
**Warning signs:** a consumer expecting the complete transcript from a >page-size session.

### Pitfall 8: worktree has no `.venv` — the README suite command fails as written
**What goes wrong:** `env -u PYTHONPATH .venv/bin/python -m pytest tests/ -x` → "No such file or directory" in this worktree.
**Why it happens:** `.venv` exists only in the main checkout `/root/workspace/hermes-opencode-bridge/.venv` (Python 3.14.9); worktrees do not carry gitignored venvs. [VERIFIED: `ls .venv` in worktree → absent; main-repo venv probe + full-suite run from the worktree CWD this session → "332 passed, 16 skipped in 29.85s"]
**How to avoid:** The plan's commands must use the absolute interpreter `/root/workspace/hermes-opencode-bridge/.venv/bin/python` with the worktree as CWD (conftest.py:8-11 inserts the REPO plugin dir first, so the worktree's code is exercised — confirmed by the run above), OR create a worktree-local venv (`python3.14 -m venv .venv && pip install httpx pydantic pytest` — needs python3.14 on PATH; only 3.12.3 system python was found, so the main-repo-venv path is the reliable one).
**Warning signs:** executor runs `/usr/bin/python3 -m pytest` → pydantic ABI mismatch or missing deps.

### Pitfall 9: stale suite baseline in README
**What goes wrong:** Planner/verifier compares against "242 passed" (plugin/README.md:218) and mis-judges the floor.
**Why it happens:** The line is a stale pre-phase-13 figure; the measured baseline at HEAD is 332 passed / 16 skipped [VERIFIED: pytest run this session; CONTEXT.md carried-lock quotes the ≥286 floor and flags the 242 line as stale].
**How to avoid:** Phase gate floor = 332 + new tests (floors grow only, 10-11 precedent); refresh the README line only as the OPTIONAL hygiene item CONTEXT defers (DOE-08 mandates the tool-count update, not the baseline line).
**Warning signs:** a plan whose verification command asserts "242 passed".

### Pitfall 10: "Items still in the inbox aren't included"
**What goes wrong:** A `last_text_only` call immediately after a session finishes may miss the newest message.
**Why it happens:** The route excludes in-inbox (not yet committed) messages [CITED: Context7 /anomalyco/opencode — endpoint description].
**How to avoid:** Document in the tool description ("messages not yet committed to the session store are not included"); no retry (NEG-7) — this is a stated limitation, not a bug to fix.
**Warning signs:** intermittent missing newest message on live sessions — expected behavior, document rather than chase.

### Pitfall 11: doc surfaces are four, not two
**What goes wrong:** Count updated in plugin/README.md only; installed tree, root README, or COVERAGE.md drift.
**Why it happens:** "12 tools" appears in plugin/README.md:7 ("registering 12 tools"), installed-tree README.md:7 (a rsync copy), root README.md:7 ("Built as a Hermes plugin with 12 tools exposed via the `hermes_opencode_bridge` toolset"), and the tool-baseline grep at plugin/README.md:223 ("must be **12** in both the tracked and the installed `__init__.py`"). [VERIFIED: all four locations read via sed/grep this session] COVERAGE.md:15's message-route row carries the WAKE-12 reason and must name the new tool surface (DOE-08).
**How to avoid:** Doc task enumerates all four + the COVERAGE row; the baseline-check grep command becomes 13; installed tree updated via the documented rsync flow (repo is source of truth; reload remains the human step).
**Warning signs:** `grep -c 'ctx.register_tool('` reads 13 but a README still says 12.

### Pitfall 12: role="all" semantics for non-user/assistant types
**What goes wrong:** Ambiguity about whether `system`/`compaction`/`synthetic`/`skill`/`shell`/switched entries appear under `role: "all"`.
**Why it happens:** The server's message-type union is large (11 types [CITED: Context7]); DOE-01 locks `role ∈ {assistant, user, all}` and D-12 only names `idle` exclusion — the SPEC never says what `all` covers.
**How to avoid (recommendation for the planner, Assumption A3):** Treat `role` as a filter on message `type`: `assistant` → type=="assistant"; `user` → type=="user"; `all` → type ∈ {"assistant", "user"}. Rationale: the locked parameter set names exactly two roles, so "all" most naturally means "both named roles"; D-12's idle exclusion becomes subsumed (idle is never assistant/user) but keep the explicit skip for defense-in-depth and docs. Pin with a named test (a fixture containing an idle + a system + assistant + user entries; role=all returns exactly the assistant+user rows).
**Warning signs:** a reviewer asking "why does all include compaction entries?" — the test answer should be "it doesn't".

## Code Examples

### Handler skeleton (planner-facing; values within D-01..D-12 bounds)

```python
# Source: pattern assembled from shipped precedents —
# tool shell: plugin/tools.py:74-86; validators: plugin/tools.py:34-44;
# fetch/unwrap: plugin/tools.py:1550-1555; error convention: tools.py throughout.
def read_session_messages(params: dict | None = None, **kwargs) -> str:
    params = params or {}
    # 1. session_id — STRICT gate before any interpolation (D-06, T-10-17)
    session_id = params.get("session_id", kwargs.get("session_id"))
    bad = _validate_session_id(session_id)
    if bad:
        return json.dumps({"status": "error", "detail": bad})
    # 2. params validation (D-08/D-09) — bool-is-int hazard checked FIRST
    limit = params.get("limit", kwargs.get("limit", 5))
    if isinstance(limit, bool) or not isinstance(limit, int) or limit <= 0:
        return json.dumps({"status": "error", "detail": "limit must be a positive integer"})
    role = params.get("role", kwargs.get("role", "all"))
    if role not in ("assistant", "user", "all"):
        return json.dumps({"status": "error", "detail": "role must be assistant, user, or all"})
    last_text_only = bool(params.get("last_text_only", kwargs.get("last_text_only", False)))
    include_tool_parts = bool(params.get("include_tool_parts", kwargs.get("include_tool_parts", False)))
    full_text = bool(params.get("full_text", kwargs.get("full_text", True)))
    try:
        # 3. exactly ONE GET, no query params (D-05/NEG-7)
        with _client.build_client() as c:
            resp = c.get(f"/session/{session_id}/message")
            resp.raise_for_status()
            payload = resp.json()
        items = payload.get("data", []) if isinstance(payload, dict) else payload
        if not isinstance(items, list):
            return json.dumps({"status": "error", "detail": "unexpected messages payload"})
        # 4-9. filter idle (D-12) → role filter (D-09/A3) → text/tool-parts
        #      (D-01/D-02/D-11) → sort (time.created, id) desc (D-10) → slice (D-08)
        ...
    except httpx.HTTPError as e:
        return json.dumps({"status": "error", "detail": str(e)})
    except Exception as e:
        return json.dumps({"status": "error", "detail": f"unexpected: {e}"})
```

Text extraction per message (D-01 verbatim parts; A3/A4 defensive user shape):

```python
# text parts: VERBATIM (no strip — D-01 differs from _extract_final_text on purpose)
texts = [p["text"] for p in content if isinstance(p, dict)
         and p.get("type") == "text" and isinstance(p.get("text"), str)]
text = "\n".join(texts)                      # separator pinned by held-out test (D-01)
if not texts and isinstance(entry.get("text"), str):
    text = entry["text"]                     # user top-level text (A4; CITED: Context7)
if not full_text:
    text = " ".join(text.split())            # D-02: collapse CR/LF + whitespace runs; NEVER truncate
# tool parts (D-11; A2 — status from state, name top-level; CITED: Context7 AssistantTool)
tool_parts = [{"name": p.get("name"),
               "status": p.get("state", {}).get("status") if isinstance(p.get("state"), dict) else None}
              for p in content if isinstance(p, dict) and p.get("type") == "tool"]
```

Sorting (D-10 — client-side stable sort IS the contract; tie direction id-desc is planner-adjustable within named-test bounds):

```python
def _sort_key(entry):
    t = entry.get("time") if isinstance(entry.get("time"), dict) else {}
    created = t.get("created")
    created = created if isinstance(created, (int, float)) and not isinstance(created, bool) else 0
    mid = entry.get("id") if isinstance(entry.get("id"), str) else ""
    return (created, mid)
messages.sort(key=_sort_key, reverse=True)   # newest-first; equal timestamps → id desc (A7)
```

### Registration (13th tool)

```python
# Source: plugin/__init__.py:9-14 pattern (verbatim shape) — read this session
    ctx.register_tool(
        name="read_session_messages",
        toolset="hermes_opencode_bridge",
        schema=schemas.READ_SESSION_MESSAGES_SCHEMA,
        handler=tools.read_session_messages,
    )
```

Schema (flat-dict convention per schemas.py:37-42; description doubles as the tool_search keyword surface):

```python
READ_SESSION_MESSAGES_SCHEMA = {
    "type": "object",
    "properties": {
        "session_id": {"type": "string", "description": "OpenCode session id (ses_...; strict shape gate before any request)"},
        "limit": {"type": "integer", "default": 5, "description": "Max messages returned (client-side slice; positive integer only)"},
        "role": {"type": "string", "default": "all", "description": "assistant | user | all (ignored when last_text_only=true)"},
        "last_text_only": {"type": "boolean", "default": False, "description": "Return only the newest assistant text message (verbatim, untruncated)"},
        "include_tool_parts": {"type": "boolean", "default": False, "description": "Add per-message tool_parts [{name, status}]"},
        "full_text": {"type": "boolean", "default": True, "description": "true=verbatim code points; false=single-line-safe compact view (never truncated)"},
    },
    "required": ["session_id"],
    "description": "Read-only: retrieve a session's messages (transcript/history) via exactly one GET /session/{id}/message — newest-first, synthetic idle excluded, text verbatim. Never writes, never prompts, never answers forms.",
}
```

### Wave-0 fixture (richer than `_message_entry` — adds time/tool-parts/user shapes)

```python
# Base shape: tests/test_watcher.py:399-409 _message_entry (verbatim):
#   return {"id": entry_id, "type": entry_type,
#           "content": [{"type": "text", "text": text}]}
# New-tool fixture MUST add: "time": {"created": <epoch_ms>}, tool parts
#   {"type": "tool", "id": ..., "name": ..., "state": {"status": ...}},
#   a synthetic {"type": "idle", ...} row, and a user entry with top-level "text".
```

### Test command (worktree-corrected — Pitfall 8)

```bash
cd /root/workspace/hermes-opencode-bridge-wt-phase14
env -u PYTHONPATH /root/workspace/hermes-opencode-bridge/.venv/bin/python -m pytest tests/test_read_session_messages.py -x   # quick
env -u PYTHONPATH /root/workspace/hermes-opencode-bridge/.venv/bin/python -m pytest tests/ -x                                # full (baseline 332/16 + new)
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Tools always resident in the model's tool list | Tool Search deferral lifecycle: `tool_search` → `tool_describe` → `tool_call` bridge replaces deferred tools | Hermes Agent current (docs fetched 2026-12-12) [CITED: Context7 /nousresearch/hermes-agent — tools/tool_search.py] | "Discoverable in the catalog" = present in the deferred catalog + keyword-matching description; no separate catalog file to maintain in-repo |
| Server-side ordering assumed | Client-side sort as the contract (D-10) | This phase's research | Default route order is not guaranteed desc [CITED: Context7]; ordering tests must not depend on fixture arrival order |

**Deprecated/outdated:** none introduced by this phase. (The repo's stale README baseline line is a docs-hygiene item, not a deprecation.)

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | AC2's `created` maps from `entry["time"]["created"]` (nested epoch-ms object); missing/non-numeric → `None` (structured degradation, never fabricated) | Pitfall 1, Code Examples | LOW-MED: if the installed v2.4.5 uses a different timestamp key, `created` reads null — pinned by named tests on the fixture shape; a live probe at execution time would confirm (optional; offline-only acceptable) |
| A2 | Tool-part status is extracted from `state` (`state.get("status")` when dict); `name` is top-level; no top-level `status` key exists on the server part | Pitfall 2, Code Examples | MED: D-11's `{"name","status"}` vocabulary implies a server shape that the schema docs contradict (status lives in `state`); if v2.4.5 differs, tool_parts statuses read null — named tests pin the observed mapping; executor may live-probe one tool-bearing session to confirm keys (optional) |
| A3 | `role: "all"` means type ∈ {assistant, user}; other server types (system/compaction/synthetic/skill/shell/switched) are excluded in all modes; explicit idle skip kept as defense-in-depth | Pitfall 12 | MED: SPEC never defines `all` beyond the locked enum; an alternative reading (all non-idle types) would change full-mode output — the named test locks whichever ships; reviewer should confirm the recommendation |
| A4 | User messages carry top-level `text` (schema-verified); handler reads content[] parts OR top-level text defensively | Pitfall 3 | LOW: defensive read covers both shapes; worst case a user message renders empty text (visible in named tests) |
| A5 | The single GET sees only the server's default first page (size undocumented); tool description states the limitation; no pagination | Pitfall 7 | LOW-MED: long-session consumers may see a truncated transcript — documented, not fixable within NEG-7 |
| A6 | SPEC Edge Coverage R5/R7/R8 "UNRESOLVED (#1110)" rows: the DOE-05/AC5, DOE-07/AC7, DOE-08/AC8 criteria themselves stand | phase_requirements | LOW: SPEC marks the prose probes uninformative but the ACs locked; treated as assumption per SPEC instruction |
| A7 | Tie-break direction: message id DESCENDING (lexicographic) on equal `time.created` — deterministic, consistent with newest-first | Code Examples | LOW: D-10 explicitly allows the planner to adjust within named-test bounds; lexicographic ≠ numeric for non-padded ids, but determinism (not chronology within ties) is the contract |

## Open Questions (RESOLVED)

1. **Live v2.4.5 field-shape confirmation (A1/A2)** — What we know: dev-branch schema docs give `time.created`, tool-part `name`+`state`, user top-level `text`. What's unclear: the installed v2.4.5 service's exact keys (the repo never live-probed tool parts or timestamps). Recommendation: offline named tests pin the schema-derived shape; OPTIONALLY one live probe at execution time (a tool-bearing session) recorded in test comments — live suites are opt-in and TEST-03/Phase-12 owns live verification, so do not block the phase gate on it. **RESOLVED:** the offline named tests pin the schema-derived shape — 14-01 Task 1's `_msg` builder (nested `time.created`, tool parts with `state.status`, user top-level `text`) and 14-03 Task 3's `test_tool_part_status_comes_from_state_not_top_level`; the live probe stays optional and is recorded as a Manual-Only row in `14-VALIDATION.md`, never a phase gate.
2. **`role: "all"` scope (A3)** — recommendation locked above (assistant+user only); the planner should record it as a plan-level decision so the executor's named test and the reviewer see the same interpretation. **RESOLVED:** recorded as decision A3 in `14-03-PLAN.md` and pinned by `test_role_all_and_absent_role_return_assistant_and_user_only`.
3. **Root README.md:7 ("12 tools exposed via the `hermes_opencode_bridge` toolset")** — DOE-08 names plugin/README.md + COVERAGE.md + catalog; the ROOT README also publishes the count. Recommendation: update it too (one word, consistency; the count is a published contract per the 10-08 lineage) — planner discretion, flag in the plan's doc task. **RESOLVED:** adopted — 14-04 Task 2 updates both root README count locations to 13 (the Overview sentence and the project-structure comment).
4. **Test file placement** — recommendation: new `tests/test_read_session_messages.py` (isolation, clean suite-floor arithmetic, matches the one-file-per-surface convention of tests/test_answer_form.py, tests/test_forms.py). CONTEXT lists this as discretion. **RESOLVED:** adopted — 14-01 Task 1 creates `tests/test_read_session_messages.py`.
5. **TDD evidence directory** — `.gsd/tdd-evidence/` exists in this worktree with 13-02/13-03/13-wr01/261212-czy/smoke-tab-close entries [VERIFIED: ls .gsd/tdd-evidence this session]; the executor creates `14-NN/` subdirs per task (CONTEXT carried-lock). **RESOLVED:** adopted — each 14-01..14-04 task records `.gsd/tdd-evidence/14-NN/tN-RED.txt` / `tN-GREEN.txt` and the final gate writes `.gsd/tdd-evidence/14-04/t3-gates.txt`.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Python 3.14.9 venv | Offline suite (AC7) | ✓ — **main repo only** (`/root/workspace/hermes-opencode-bridge/.venv/bin/python`); worktree `.venv` ABSENT | 3.14.9 [VERIFIED: probe this session] | Use absolute interpreter path with worktree CWD (verified working: suite ran 332/16); or create worktree venv (needs python3.14 — system has only 3.12.3, so absolute-path is the reliable fallback) |
| pytest | Offline suite | ✓ (in venv) | 9.2.0 [VERIFIED: pip list this session] | — |
| httpx / pydantic | Runtime + tests | ✓ (in venv) | 0.29.0 / 2.14.4 [VERIFIED: pip list this session] | — |
| OpenCode serve (live API) | NOT required — phase acceptance is offline (AC1-AC8 all offline-testable); live suites are opt-in markers (pytest.ini `smoke`/`live`) | n/a | v2.4.5 installed service exists (state file discovery) | None needed — do not gate the phase on live |
| herdr CLI | NOT required by this phase (no launch/watch surface) | n/a | — | — |
| Gitea CLI / remote | NOT required — PR/merge is PO-owned, out of phase scope | n/a | — | — |
| gsd_run | TDD evidence + commit conventions | ✓ | /usr/local/bin/gsd_run; gsd-tools.cjs identity `@opengsd/gsd-core` 1.24.0 [VERIFIED: runtime-identity probe this session] | — |

**Missing dependencies with no fallback:** none — the worktree venv absence has a verified workaround (Pitfall 8).

## Validation Architecture

### Test Framework

| Property | Value |
|----------|-------|
| Framework | pytest 9.2.0 [VERIFIED: pip list this session] |
| Config file | `pytest.ini` (markers: `smoke`, `live` — opt-in live flags; offline suite needs neither) [VERIFIED: pytest.ini read this session] |
| Quick run command | `cd /root/workspace/hermes-opencode-bridge-wt-phase14 && env -u PYTHONPATH /root/workspace/hermes-opencode-bridge/.venv/bin/python -m pytest tests/test_read_session_messages.py -x` |
| Full suite command | `cd /root/workspace/hermes-opencode-bridge-wt-phase14 && env -u PYTHONPATH /root/workspace/hermes-opencode-bridge/.venv/bin/python -m pytest tests/ -x` |
| Baseline (measured this session) | **332 passed, 16 skipped in 29.85s** at HEAD `bfb2490` [VERIFIED: pytest run 2026-12-12] — phase gate floor: 332 + new tests, 16 skips unchanged (floors grow only, 10-11 precedent) |

### Phase Requirements → Test Map

All tests in the new file(s); all offline (FakeClient on `tools._client.build_client`); all < 30s.

| Req ID | Behavior | Test Type | Automated Command (quick file) | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| DOE-01/AC1 | Catalog exposure: 13th registration; schema parameter set + defaults; GET-only | unit (registration introspection) + request-log | `pytest tests/test_registry.py tests/test_read_session_messages.py -x` (registry count test may live in existing test_registry.py — check its pattern) | ❌ Wave 0 (new tests); test_registry.py exists ✅ |
| DOE-02/AC2 | `last_text_only`: newest assistant text (>1000 chars, code-point-exact, `session_id/text/created/message_id`); last-message-not-assistant trap; no-assistant-text → structured empty | unit | `pytest tests/test_read_session_messages.py -x` | ❌ Wave 0 |
| DOE-03/AC3 | Full mode: newest-first (stable by id on equal timestamps), idle excluded, multi-part "\n" concatenation (held-out separator test), empty session → empty list | unit | `pytest tests/test_read_session_messages.py -x` | ❌ Wave 0 |
| DOE-04/AC4 | Tool parts: default omits; `true` → verbatim name/status server-order; zero-tool-part message → `[]` no crash | unit | `pytest tests/test_read_session_messages.py -x` | ❌ Wave 0 |
| DOE-05/AC5 | Errors: invalid-shape id (ZERO requests), unknown-shape-valid id → server 404 → structured error; invalid limit (bool/float/string/≤0), invalid role | unit | `pytest tests/test_read_session_messages.py -x` | ❌ Wave 0 |
| DOE-06/AC6 | GET-only surface: request log contains exactly the one GET; `fake.posts == []` | unit (request-log) | `pytest tests/test_read_session_messages.py -x` | ❌ Wave 0 |
| DOE-07/AC7 | Suite floor ≥ 332+new green; named tests for the five behaviors; oneshot regression unchanged | regression | `pytest tests/ -x` (full) — oneshot pins: tests/test_launch_session.py:693-798 [VERIFIED: grep this session] | ✅ existing regression tests must pass untouched |
| DOE-08/AC8 | Docs: count 13 (plugin README both trees + baseline grep + root README decision), COVERAGE row, catalog | manual/gate | `grep -v '^\s*#' plugin/__init__.py \| grep -c 'ctx.register_tool('` → 13; doc diff review | ❌ Wave 0 (doc task) |
| NEG-2 | Code-point-equality: verbatim text incl. >1000 chars, no strip/normalize on full_text=true | unit | same quick file | ❌ Wave 0 |
| NEG-3 | No fabricated fields: empty session / no assistant text / API failure → structured shapes only | unit | same quick file | ❌ Wave 0 |
| NEG-4 | oneshot + watcher contracts unchanged | regression | full suite green | ✅ |
| NEG-6 | No disk persistence of message content | judgment review | review check (no automated probe needed; ensure handler writes nothing) | n/a — review |
| NEG-7 | Exactly one GET per call | unit (request-count: `fake.message_attempts`-style recorder == 1) | same quick file | ❌ Wave 0 |

### Sampling Rate

- **Per task commit:** quick run (new test file only, < 5s) + full suite at task boundary (~30s — cheap enough to run full every task; 332 tests in 29.85s measured).
- **Per wave merge:** full suite green at floor 332+new.
- **Phase gate:** full suite green + tool-count grep = 13 + doc diff + TDD evidence under `.gsd/tdd-evidence/14-NN/`.

### Wave 0 Gaps

- [ ] `tests/test_read_session_messages.py` — new named test file (ordering, concatenation held-out separator, last_text_only + traps, tool parts, errors, zero-non-GET, one-GET count, full_text both modes, empty/structured shapes).
- [ ] Wave-0 fixture helper — richer than `_message_entry` (test_watcher.py:399-409): add `time: {created}`, tool parts (`{type:"tool", name, state:{status}}`), synthetic `idle` row, user entry with top-level `text`, multi-text-part assistant entry, >1000-char text entry.
- [ ] FakeClient extension for the tools seam — message-route branch BEFORE any generic fallback + request recorder (`get_paths`, `posts`, attempt counter), following the tests/test_watcher.py:188-264 discipline (exact-suffix match, ordered branches).
- [ ] Registration-count test — check `tests/test_registry.py` for the existing count assertion pattern (it exists ✅) and update its expectation 12 → 13 in the same plan that registers the tool (or add a named catalog test).
- [ ] No framework install needed — pytest 9.2.0 present in the project venv.

## Security Domain

> `workflow.security_enforcement=true`, `security_asvs_level=1`, `security_block_on="high"` [VERIFIED: .planning/config.json:52-54, read this session]. The planner MUST produce a `<threat_model>` block; this section feeds it.

### Applicable ASVS Categories (L1)

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | indirect (unchanged) | Existing runtime service.json Basic auth via `_client.build_client()` — never hardcoded, never logged (FOUND-02/03) [VERIFIED: plugin/client.py:1-29] |
| V3 Session Management | no | No session state created by this tool; stateless per-call |
| V4 Access Control | no (local API) | Tool is local-pilot-only; no new authorization surface |
| V5 Input Validation | **yes** | Strict `^ses_[A-Za-z0-9_-]+$` gate BEFORE any URL interpolation (D-06/T-10-17); limit int-only with bool rejection; role closed set; flags coerced |
| V6 Cryptography | no | No new crypto; TLS not applicable (local http) |
| V14 (config/build) | no | No new deps (SPEC constraint) |

### Known Threat Patterns for this stack

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| session_id path injection (`../`, `/`, `?`, `#` steering the GET to another endpoint) | Tampering / Elevation | Strict shape gate before interpolation — verbatim regex `[VERIFIED: plugin/tools.py:34]`; invalid → structured error with ZERO requests (AC5); named test per T-10-17 convention |
| Accidental write verbs (abort/close/prompt/form-reply/permission-reply) | Repudiation / Tampering | Handler contains exactly one `c.get(...)` call; no POST method exists on the path; `fake.posts == []` request-log test (AC6/NEG-1) |
| Error-path information leakage (credential/host in `detail`) | Information Disclosure | `detail` carries the httpx error string or the validation message only — the client never logs the password (client.py docstring: "password resolved at runtime (never logged)" [VERIFIED: plugin/client.py:4-5]); keep detail strings bounded and free of message content |
| Message content persistence (disk/log/state dir) | Information Disclosure | NEG-6: handler writes nothing — no state dir, no registry, no logging of text; judgment review check |
| Retry storm / polling abuse | Denial of Service | NEG-7: exactly one GET per call, no retry loop; request-count assertion |
| Truncation/fabrication of transcript (integrity of hand-off data) | Repudiation | NEG-2 code-point-exact verbatim path (full_text=true default); NEG-3 structured degradation, never fabricated fields |
| Reasoning-content exposure | Information Disclosure | Reasoning parts are never text parts and no parameter exposes them (D-11; DOE-01 locks the parameter set) |

**Block-on-high assessment:** no high-severity threat identified beyond the path-injection class, which is mitigated by the already-shipped strict gate (the gate is reused, not rebuilt — D-06). The `/gsd-secure-phase` breadcrumb from 14-SPEC (canon: session_id path-injection) stands.

## Sources

### Primary (authoritative, fetched this session via Context7 — MEDIUM tier per `classify-confidence --provider context7`)

- **Context7 `/anomalyco/opencode`** — GET /api/session/:sessionID/message: query params (limit 1-200, order asc/desc, opaque cursor, type filter), response envelope `{data, cursor}`, message type union incl. `Session.Message.Idle`/`User`/`Assistant`, assistant content parts tagged union (AssistantText/AssistantReasoning/**AssistantTool with `name` + `state`**), user top-level `text`, "items still in the inbox aren't included". Digested + cached via `research-store put` (key afb40040…).
- **Context7 `/nousresearch/hermes-agent`** — `ctx.register_tool(name, toolset, schema, handler, override)`; Tool Search deferral lifecycle (tool_search/tool_describe/tool_call bridge; keyword-over-tool-text matching); handler signature `(params, **kwargs) -> JSON string`. Cached (key 9a527224…).

### In-repo (verified by direct file reads this session)

- `plugin/tools.py:34-44` (strict gate + error detail), `:74-86` (tool shell envelope), `:1514-1555` (message shape docstring, `_extract_final_text`, `_last_assistant_text` fetch) — read via Read tool.
- `plugin/__init__.py:1-81` (12 registrations, verbatim pattern) — Read tool.
- `plugin/schemas.py:1-161` (flat-dict convention) — Read tool. `plugin/client.py:1-29` (build_client, auth) — Read tool.
- `plugin/watcher.py:642-733` (WAKE-12 enrichment: idle skip :684-685, 600-code-point wake-only bound :648, order=desc precedent :675) — Read tool.
- `plugin/COVERAGE.md` (message-route row :15), `plugin/README.md` (:7 count, :218 stale baseline, :223 baseline grep, per-tool sections), root `README.md:7` — Read/sed this session.
- `tests/conftest.py:1-38` (repo-first plugin import), `tests/test_list_sessions.py:14-23` (FakeClient pattern), `tests/test_watcher.py:188-264,399-409` (message fake branch + `_message_entry`), `tests/test_launch_session.py:688-708` (`_fake_messages` + `_extract_final_text` pins), `tests/test_permission_gate.py` / `tests/test_tree_watch.py` / `tests/test_w13_validation_gaps.py:95` (`fake.posts == []` precedent) — sed/grep this session.
- Suite baseline: pytest run this session → "332 passed, 16 skipped in 29.85s" (worktree CWD, main-repo venv).
- `.planning/phases/13-wake-classification-correctness/13-RESEARCH.md:16,237-241,272,289` + `13-03-PLAN.md:102-103` — route facts (flat newest-first live-probe claim, fake-branch ordering discipline, user-text reconciliation caveat).

### Secondary (MEDIUM confidence)

- `.planning/phases/14-read-only-session-messages-tool/14-SPEC.md` + `14-CONTEXT.md` — locked requirements/decisions (cited, not re-derived).
- `.planning/STATE.md:35,159,181` — suite 332/16 note, phase-14 context lock, bool-rejection precedent (WR-01).

### Tertiary (LOW confidence — flagged)

- Installed v2.4.5 exact field keys for timestamps/tool-parts (A1/A2) — schema docs are dev-branch; optional live probe recommended, not required.

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — versions probed from the actual venv this session; no new deps.
- Architecture: HIGH — every pattern verified against shipped code at HEAD; registration/fetch/test patterns copied verbatim from working precedents.
- Route/API field shapes: MEDIUM — authoritative Context7 (dev-branch schema) but the installed v2.4.5 was not live-probed for the three refined fields; pinned by named tests + optional probe.
- Pitfalls: HIGH — each grounded in a verified in-repo discrepancy or an authoritative docs statement.

**Research date:** 2026-12-12
**Valid until:** 2027-01-11 (stable surface: no new deps, no framework churn; 30 days)
**Deviation note:** the research-plan seam (`gsd_run query research-plan`) was executed and returned two context7 items (cache miss); both were fetched via Context7 and cached via `research-store put` per protocol. `classify-confidence --provider context7` → MEDIUM. No package installs → Package Legitimacy Gate skipped as not applicable.