# Phase 16: Tool-Call Argument Integrity — Pattern Map

**Mapped:** 2026-12-15
**Files analyzed:** 6 repo files classified (2 modified source, 1 NEW test, 1 modified test candidate, plus 2 non-repo deliverables)
**Analogs found:** 4 / 6 repo items (skill file and cross-repo issue are deliverables outside the repo — no repo analog by design, 13-CONTEXT D-09 precedent)

Provenance tags: [VERIFIED: source] = read directly at HEAD this session; [CITED: doc] = taken verbatim from locked inputs (16-CONTEXT.md / 16-SPEC.md / 16-PATTERNS.md lineage), cite-don't-re-verify per session constraint; [ASSUMED] = invented identifier/shape, planner discretion.

Locked-decision citation rule: D-01..D-15 of 16-CONTEXT.md and the 5 SPEC requirements (TGATE-01..05) are LOCKED — patterns below serve them, never re-decide them. Out-of-scope list (Hermes core edits, handler business logic, schema content changes, Voicerouter, merge/push/PR) is fixed per 16-CONTEXT.md:27-32. [CITED: 16-CONTEXT.md]

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|-------------------|------|-----------|----------------|---------------|
| `plugin/schemas.py` (MODIFIED — 14 literals re-shaped, D-01/D-03; +2 sanctioned properties per D-08) | config (schema dict literals) | request-response | same file: every `*_SCHEMA` literal (flat-dict convention, e.g. `FORM_SCHEMA` :37-42); target wrapper shape locked by D-01 | exact |
| `tests/test_schema_shape.py` (NEW — offline shape regression guard, D-04..D-06) | test | batch (pure module import + dict assertions, zero I/O) | `tests/test_prompt_session.py:153-164` (`test_schema_declares_prompt_session_contract` — schema contract assertion style) + `tests/test_install.py:10-16` (repo-first import harness) | exact |
| `plugin/tools.py` — `prompt_session` handler (:1423) + `answer_form` handler (:179): optional `prompt_file`/`answers_file` read path (TGATE-03, D-07..D-09) | service (tool handlers) | request-response (sync file read inside handler) | same file: `answer_form` :179-223 (validate→branch→POST envelope), `prompt_session` :1439-1470 (validation-before-call heads), `_validate_generic_id` :53-57 (guard style) | exact |
| `tests/test_prompt_session.py` (POSSIBLY MODIFIED — file/stdin param tests; placement per D-04 discretion, may live in a new file instead) | test | request-response (offline FakeHerdr harness) | same file: `FakeHerdr` recorder :26-137 + `_install` :147-150 + validation-before-call tests :167-205 | exact |
| `/root/.hermes/profiles/gsd-pm/skills/gsd/gsd-opencode-pilot/SKILL.md` (OUTSIDE repo — deliverable, NOT a repo commit, D-10) | utility (docs) | n/a | none (out-of-repo; exact lines to touch verified at HEAD: rule 7 :72, rule 9 :74, Commands :92, :112-119) | no repo analog |
| hermes-agent cross-repo issue (TGATE-05 escalation via MCP `tools.gitea.issue_write`) | utility (docs) | n/a | none (external repo issue, not code; body rules D-12/D-13) | no repo analog |

All named repo analogs verified git-tracked (`git ls-files` 2026-12-15; single repo, nested-submodule check n/a). [VERIFIED: shell, git ls-files]

**No new directories, no new dependencies** (D-04: stdlib only; pytest/httpx/pydantic all present). `plugin/__init__.py` needs NO change — schemas are wired verbatim (14 `ctx.register_tool` calls :9-93 pass `schema=schemas.<NAME>` by reference), so a shape fix in `schemas.py` propagates with zero registration edits. Tool count stays **14** (`tests/test_install.py:43`). [VERIFIED: plugin/__init__.py:1-93]

**Correction to CONTEXT candidate list:** `tests/test_registry.py` is the **watches-registry** test (registry.json/cursor/cancel_watch, `watches_dir` fixture :26-304) — it has NO schema assertions and is NOT the shape-test analog. The real schema-contract analogs are `tests/test_prompt_session.py:153-164` and `tests/test_install.py:25-63`. [VERIFIED: tests/test_registry.py grep — zero `schema|SCHEMA|parameters` matches]

---

## Pattern Assignments

### 1. `plugin/schemas.py` — re-shape 14 literals (config, request-response; D-01..D-03 locked)

**Target wrapper shape (D-01, locked verbatim):**

```python
{"type": "object", "description": <existing>,
 "parameters": {"type": "object", "properties": <existing properties>, "required": <existing required>}}
```

Content (property names, types, required lists, descriptions) is byte-identical to today — only the wrapper changes. D-03: hand-edit each literal; NO runtime normalizer, NO Hermes `normalize_tool_schema` import.

**Current shape — verbatim example 1 (populated properties), `plugin/schemas.py:44-56` (`ANSWER_SCHEMA`):** [VERIFIED: plugin/schemas.py:44-56]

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
    "description": "Answer a pending ask-user form via the form-reply endpoint. ...",
}
```

Re-shaped target for THIS literal (shape only; properties/required/description untouched):

```python
ANSWER_SCHEMA = {
    "type": "object",
    "description": "<existing description verbatim>",
    "parameters": {
        "type": "object",
        "properties": { ...unchanged... },
        "required": ["session_id", "form_id"],
    },
}
```

**Current shape — verbatim example 2 (EMPTY properties), `plugin/schemas.py:1-6` (`HEALTH_CHECK_SCHEMA`):** D-02 locks: empty-but-wrapped is valid, same wrapper applied uniformly, no per-tool exception:

```python
HEALTH_CHECK_SCHEMA = {
    "type": "object",
    "properties": {},
    "required": [],
    "description": "Health check: GET /api/session and return status + session count",
}
```

→ becomes `{"type": "object", "description": <existing>, "parameters": {"type": "object", "properties": {}, "required": []}}`. Same treatment for `SESSION_SCHEMA` (:22-27) and `LIST_WATCHES_SCHEMA` (:139-144).

**The 14 constants and their line anchors (verified at HEAD):** `HEALTH_CHECK_SCHEMA` :1, `SESSION_SCHEMA` :22, `FORM_SCHEMA` :37, `ANSWER_SCHEMA` :44, `SUBSCRIBE_EVENTS_SCHEMA` :58, `LAUNCH_SESSION_SCHEMA` :76, `PROMPT_SESSION_SCHEMA` :91, `CLOSE_SESSION_SCHEMA` :103, `WATCH_SESSION_SCHEMA` :113, `CANCEL_WATCH_SCHEMA` :130, `LIST_WATCHES_SCHEMA` :139, `ONESHOT_SESSION_SCHEMA` :146, `PILOT_WORKFLOW_SCHEMA` :162, `READ_SESSION_MESSAGES_SCHEMA` :175. None has a `parameters` key today (grep-confirmed per CONTEXT canonical refs). [VERIFIED: plugin/schemas.py full read]

**TGATE-03 sanctioned content additions (D-08 — the ONLY permitted content change):** add optional `prompt_file` property to `PROMPT_SESSION_SCHEMA` (:91) and optional `answers_file` property to `ANSWER_SCHEMA` (:44), type `string`, NOT in any `required` list. Copy the optional-property convention from existing literals — per-property `description` with contract caveat inline, `default` omitted (no default applies to an absent alternative source):

```python
"prompt_file": {"type": "string", "description": "Optional path to a UTF-8 file whose contents are the prompt payload (read handler-side; takes precedence over/alternative to the prompt argument when present)"},
```

Exact wording + precedence note = planner discretion (CONTEXT "the agent's Discretion"). Existing `prompt`/`answers` params stay exactly as today (D-08).

**Floor-preservation constraint:** existing handler tests assert against the CURRENT top-level shape — e.g. `tests/test_prompt_session.py:157-161` reads `schema["properties"]` and `schema["required"]` at TOP level. After re-shape these must read `schema["parameters"]["properties"]` / `["required"]` — the shape re-shape is allowed to touch these assertions (they assert shape, and the shape is what changes), but MUST NOT relax content assertions (property sets, types, required lists stay pinned). Inventory of shape-coupled existing tests to audit before editing: [ASSUMED — executor greps]

```bash
grep -rn '\["properties"\]\|\["required"\]' tests/ | grep -i schema
```

Known sites: `tests/test_prompt_session.py:153-164`. `plugin/README.md`/docs mentioning schema shape = planner audit item, not a locked pattern.

---

### 2. `tests/test_schema_shape.py` (NEW — test, batch/pure; D-04..D-06 locked)

**Analog A — schema-contract assertion style** (`tests/test_prompt_session.py:153-164`, verbatim): [VERIFIED: tests/test_prompt_session.py:153-164]

```python
def test_schema_declares_prompt_session_contract():
    # D-01: PROMPT_SESSION_SCHEMA is ported verbatim from the installed tree;
    # 15-02 (D-02) adds settle_timeout_ms additively — existing properties and
    # required stay unchanged.
    schema = schemas.PROMPT_SESSION_SCHEMA
    assert schema["type"] == "object"
    assert set(schema["properties"]) == {"agent_name", "session_id", "prompt",
                                         "settle_timeout_ms"}
    assert schema["required"] == ["prompt"]
    assert schema["properties"]["prompt"]["type"] == "string"
    # The prompt is documented as the verbatim instruction (multi-line safe).
    assert "verbatim" in schema["properties"]["prompt"]["description"]
```

Copy: module-level comment citing the decision ID, direct constant access via `schemas.<NAME>`, `set(...) == {...}` for property-key sets, per-assertion content pins. NOTE: this existing test's top-level reads will be updated per §1 floor-preservation; the NEW shape test asserts the WRAPPED shape.

**Analog B — repo-first import harness** (`tests/test_prompt_session.py:10-16`, verbatim; identical shape in `tests/test_install.py:10-16` and `tests/conftest.py`): [VERIFIED: tests/test_prompt_session.py:1-16]

```python
REPO_PLUGIN_DIR = Path(__file__).resolve().parents[1] / "plugin"
INSTALLED_PLUGIN_DIR = Path.home() / ".hermes" / "plugins" / "hermes-opencode-bridge"
PLUGIN_DIR = REPO_PLUGIN_DIR if REPO_PLUGIN_DIR.is_dir() else INSTALLED_PLUGIN_DIR
sys.path.insert(0, str(PLUGIN_DIR))

import schemas  # noqa: E402
```

The new file needs only `schemas` (no `tools`, no httpx, no monkeypatch — D-04: stdlib only, runs offline). [ASSUMED: `tests/conftest.py` already inserts the plugin dir at `sys.path[0]` per 13-PATTERNS.md lineage, so a bare `import schemas` may suffice — the explicit harness above is the belt-and-braces convention.]

**Test structure per D-04/D-06 (locked):**

```python
SCHEMA_NAMES = [  # D-06: EXPLICIT 14-name list — a 15th tool without the wrapper fails; auditable in review
    "HEALTH_CHECK_SCHEMA", "SESSION_SCHEMA", "FORM_SCHEMA", "ANSWER_SCHEMA",
    "SUBSCRIBE_EVENTS_SCHEMA", "LAUNCH_SESSION_SCHEMA", "PROMPT_SESSION_SCHEMA",
    "CLOSE_SESSION_SCHEMA", "WATCH_SESSION_SCHEMA", "CANCEL_WATCH_SCHEMA",
    "LIST_WATCHES_SCHEMA", "ONESHOT_SESSION_SCHEMA", "PILOT_WORKFLOW_SCHEMA",
    "READ_SESSION_MESSAGES_SCHEMA",
]

def test_every_schema_has_parameters_wrapper():
    for name in SCHEMA_NAMES:
        schema = getattr(schemas, name)
        assert isinstance(schema, dict), name
        assert schema.get("type") == "object", name
        assert isinstance(schema.get("parameters"), dict), name
        assert isinstance(schema.get("parameters", {}).get("properties"), dict), name
```

Plus (D-04 content identity lock): property-key sets of `ANSWER_SCHEMA` and `PROMPT_SESSION_SCHEMA` pinned unchanged from today (planner discretion: exact key-set equality vs structural shape — D-06 allows either; content identity is the constraint).

**RED-first requirement (D-05, locked):** the test must FAIL against today's unwrapped schemas BEFORE the re-shape lands, and pass after. Evidence under `.gsd/tdd-evidence/16-NN/` (see Shared Patterns).

**Live-test skip convention** (only if a live opt-in node is added — not required for this file): `@pytest.mark.skipif(os.environ.get("HERMES_OPENCODE_LIVE") != "1", reason="live test opt-in")` — precedent `tests/test_answer_form.py:66`. [VERIFIED: tests/test_answer_form.py:66-69]

---

### 3. `plugin/tools.py` — `prompt_file`/`answers_file` escape hatch (service, request-response; D-07..D-09 locked)

**Analog — `answer_form` handler envelope** (`plugin/tools.py:179-223`, verbatim head): the new param rides the EXISTING param-extraction head; behavior byte-identical when the param is absent. [VERIFIED: plugin/tools.py:179-223]

```python
def answer_form(params: dict | None = None, **kwargs) -> str:
    params = params or {}
    session_id = params.get("session_id") or kwargs.get("session_id")
    form_id = params.get("form_id") or kwargs.get("form_id")
    answers = params.get("answers") if "answers" in params else kwargs.get("answers")
    ...
    if not session_id or not form_id:
        return json.dumps({"status": "error", "detail": "session_id and form_id are required",
                           **_answer_guidance("error")})
    err = _validate_session_id(session_id) or _validate_form_id(form_id)
    if err:
        return json.dumps({"status": "error", "detail": err, **_answer_guidance("error")})
```

Copy: `params.get(X) or kwargs.get(X)` extraction shape (note the `if "answers" in params` variant for keys where a falsy value is meaningful — `answers_file`/`prompt_file` are strings, so the simple `or` shape applies). New read inserted BEFORE the existing answers handling: when `answers_file` present, read UTF-8 from disk into `answers`; when absent, fall through unchanged. Precedence between explicit param and file param = planner discretion (D-08; handler prefers explicit param when both present is the recorded recommendation). Error path: missing/empty/unreadable file → SAME `{"status": "error", "detail": ...}` style as today, never silent success (D-07; SPEC TGATE-03 edge row: "error, not silent success").

**Analog — `prompt_session` validation-before-call head** (`plugin/tools.py:1439-1470`, verbatim): every invalid input returns a structured error BEFORE any herdr call — the file-read error path follows the same discipline. [VERIFIED: plugin/tools.py:1439-1470]

```python
    params = params or {}
    agent_name = params.get("agent_name") or kwargs.get("agent_name")
    session_id = params.get("session_id") or kwargs.get("session_id")
    prompt = params.get("prompt", kwargs.get("prompt"))
    if not isinstance(prompt, str) or not prompt.strip():
        return json.dumps({"status": "error",
                           "detail": "prompt must be a non-empty string"})
```

The `settle_timeout_ms` bool-first int validation (:1460-1470) is the precedent for strict type-gating of a new param before any side effect. When `prompt_file` is present, the file read replaces the `prompt` argument source; the existing `not isinstance(prompt, str) or not prompt.strip()` guard then applies to the READ content (empty file → same "non-empty string" error class, per SPEC empty-row resolution).

**Analog — path/validation guard discipline (D-09):** `_validate_generic_id` (`plugin/tools.py:53-57`, verbatim): [VERIFIED: plugin/tools.py:25-57]

```python
def _validate_generic_id(value, name: str = "id") -> str | None:
    """Generic safe-segment guard for internal ids (no path steering chars)."""
    if not isinstance(value, str) or not _GENERIC_ID_RE.match(value):
        return f"{name} {value!r} has invalid format"
    return None
```

D-09: "the handler must validate the path with the same discipline as `_validate_generic_id`-style guards (no path traversal into arbitrary filesystem; the file param is a payload source, not a privilege)." NOTE: the file param is an absolute/relative FILESYSTEM path, NOT a URL segment — `_GENERIC_ID_RE` itself does NOT fit a path; the analog is the *discipline* (type-gate → explicit error → zero side effects), implemented as whatever path check the planner picks within D-09 bounds (e.g. reject non-str, reject empty, `os.path.isfile` gate before read, no `..` traversal policy = planner discretion). Synchronous read inside the handler; no new concurrency surface (D-09).

**Anti-pattern locks for this file:** handler business logic stays identical when the params are absent (SPEC out-of-scope: "behavior must stay identical"); no new HTTP routes; no schema-content changes beyond §1's two sanctioned properties; `_answer_guidance` tails on `answer_form` return paths must keep riding on any new error return from the file path (contract preservation — [ASSUMED] planner confirms whether the file-read error carries guidance tails; nearest precedent `:188-193` carries them on ALL errors).

---

### 4. `tests/test_prompt_session.py` / new test file — file/stdin param tests (test, request-response offline; placement per D-04 discretion)

**Analog — FakeHerdr offline recorder** (`tests/test_prompt_session.py:26-150`): the Phase-15 harness captures every argv via `monkeypatch.setattr(tools.subprocess, "run", fake.run)` and asserts zero invocations on validation failure (`fake.invocations == []`, :175/:182/:194/:205). Copy for the file-param tests: [VERIFIED: tests/test_prompt_session.py:26-45,140-150,167-205]

```python
@pytest.fixture(autouse=True)
def _env(monkeypatch):
    """Non-herdr context by default (issue #3): fake CLI answers probes."""
    monkeypatch.delenv("HERDR_ENV", raising=False)
    monkeypatch.setattr(tools.shutil, "which", lambda name: "/usr/bin/herdr")


def _install(monkeypatch, fake):
    """Point ``tools.subprocess.run`` at the recorder — never a real herdr."""
    monkeypatch.setattr(tools.subprocess, "run", fake.run)
    return fake
```

For `answer_form` file-param tests, the POST-recording fake is `tests/test_answer_form.py:9-26` (`_mock_post` records `calls.append({"path": ..., "json": ...})`; `test_escalate_skips_post` :38-43 proves `calls == []` on the no-POST path): [VERIFIED: tests/test_answer_form.py:9-50]

```python
def test_success_posts_reply(monkeypatch):
    calls = _mock_post(monkeypatch, 200)
    out = json.loads(tools.answer_form({"session_id": "ses_1", "form_id": "f1", "answers": {"q": "a"}}))
    assert out["status"] == "ok"
    assert calls[0]["path"] == "/session/ses_1/form/f1/reply"
    assert calls[0]["json"] == {"answer": {"q": "a"}}
```

New TGATE-01/02/03 test matrix (SPEC acceptance): ≥500-char accented prompt (repeated French/emoji mix) → JSON round-trip → handler-received `prompt` byte/code-point-identical; accented `reason` (long + short) → form consumed → `list_pending_forms` count 0 (fake-based); `prompt_file`/`answers_file` present → payload identity from disk read; missing/empty/unreadable path → structured error, zero side effects (`fake.invocations == []` / `calls == []`). `tmp_path` pytest fixture for the file-param fixtures (stdlib pytest, no new dependency).

---

### 5. Skill `SKILL.md` (OUTSIDE repo — deliverable, D-10/D-11 locked)

**Analog:** none in-repo (out-of-repo by design — 13-CONTEXT D-09 precedent). Exact edit targets verified at HEAD (cite, do not re-verify): rule 7 (line 72), rule 9 (line 74), Commands section (lines 92, 112-119) of `/root/.hermes/profiles/gsd-pm/skills/gsd/gsd-opencode-pilot/SKILL.md`. [CITED: 16-CONTEXT.md:55,120]

Content per D-10: shape-fix + `prompt_file`/`answers_file` become the canonical path; scratch-script procedure (`prompt_agent.py --prompt-file`, `answer_form_safe.py`, `wrap_*.py`) marked REMOVED from the active procedure, historical note only; issue #16 cross-reference updated to resolved-with-evidence. D-11: scripts themselves NOT deleted this phase. NOT committed to the bridge repo — separate deliverable.

### 6. Cross-repo issue on hermes-agent (TGATE-05, D-12/D-13 locked)

**Analog:** none (external issue via MCP `tools.gitea.issue_write`; repo slug owner `Grevire`, repo `hermes-agent`). Evidence to document (cite from debug session `.planning/debug/toolcall-json-parse-issue16.md`, committed ac8491a — do NOT re-verify external files): registry silent pass-through `registry.py:792-799`; verbatim projection `registry.py:979-992`; `_EMPTY_SCHEMA` substitution `anthropic_message_convert.py:21,134`; strict-parse detector `tool_executor.py:181-192`. Body rules (D-13): plain text, no backticks, no comparison signs, progressive shortening on parse failure; read every issue back through MCP after creation.

---

## Shared Patterns

### Structured error / envelope convention (applies to: tools.py escape-hatch paths)
**Source:** `plugin/tools.py:74-86` (health_check two-branch envelope), :179-223 (answer_form error returns with guidance tails), :1443-1468 (prompt_session validation-before-call).
Every handler return is `json.dumps({"status": "error", "detail": ...})` — never raises, never silent success. New file-read errors use the same shape (D-07). [VERIFIED: plugin/tools.py]

### Validation before any side effect (applies to: both handlers, all new tests)
**Source:** `plugin/tools.py:1439-1470` (invalid settle_timeout_ms → error BEFORE any herdr call), `tests/test_prompt_session.py:167-205` (`fake.invocations == []` proof pattern).
Rule: type-gate new params FIRST → structured error → ZERO herdr/HTTP invocations on failure. [VERIFIED]

### Repo-first test import harness (applies to: tests/test_schema_shape.py and any new test file)
**Source:** `tests/test_prompt_session.py:10-16` + `tests/conftest.py` sys.path insert (13-PATTERNS lineage).
Rule: tests exercise the COMMITTED code, never the installed tree. [VERIFIED]

### TDD RED→GREEN evidence (applies to: every task; D-14/D-15 locked)
**Source:** `.gsd/tdd-evidence/13-01..15-04/` precedent (git-tracked; `git add -f` documented deviation). Verbatim RED file format (`tdd-evidence/15-02/t1-RED.txt`): [VERIFIED: shell]

```
CMD: env -u PYTHONPATH /usr/bin/python3 -m pytest tests/test_prompt_session.py -k settle -q
DATE: 2026-12-15T09:54:25Z
TARGET: 8 named settle tests (tests/test_prompt_session.py)
EXPECTED: all 8 FAIL against the 15-01 handler (no settle fields, ...)
<pytest output follows>
```

Evidence dir for this phase: `.gsd/tdd-evidence/16-NN/` (does not exist yet — executor creates it). Interpreter per D-14 and all phase-15 evidence: `env -u PYTHONPATH /usr/bin/python3 -m pytest -q` (worktree CWD). Suite floor: **≥ 418 passed / 16 skipped + new tests**; no existing test deleted/xfailed/skipped (D-14). Atomic commits, explicit pathspec, never `git commit -a`, never stage `.planning/config.json` (D-15).

### Commit hygiene + branch (applies to: all work)
**Source:** 16-CONTEXT D-15; carried lock: branch `gsd/issues-8-15-16-17`; no checkout/switch/merge/push (PO-owned, PR #18 precedent). [CITED: 16-CONTEXT.md:64]

### Anti-patterns (locked out — do not implement)
- Runtime `normalize_tool_schema` import from Hermes (D-03 — couples plugin to external repo).
- Schema *content* changes beyond the two sanctioned `prompt_file`/`answers_file` properties (SPEC prohibition; AF-7 auto-answer stays excluded).
- Editing `/usr/local/lib/hermes-agent/**` (escalate via issue only).
- Changing handler business logic for `prompt_session`/`answer_form` beyond the optional file read (exonerated — behavior identical when params absent).
- Hand-editing the installed tree (`~/.hermes/plugins/hermes-opencode-bridge/` — deployment-only).
- Deleting `prompt_agent.py`/`answer_form_safe.py` scripts this phase (D-11 — procedure-text removal only).

## No Analog Found

| File/Item | Role | Data Flow | Reason |
|-----------|------|-----------|--------|
| Pilot skill `SKILL.md` (out-of-repo) | docs | n/a | Outside repo by design (D-10, 13-CONTEXT D-09 precedent) — deliverable, not a repo commit |
| hermes-agent cross-repo issue | docs | n/a | External-repo issue via MCP, not code (D-12/D-13) |

## Gaps the Planner Must Close

1. **File/stdin param placement** — D-04 discretion: file-param tests may extend `tests/test_prompt_session.py`/`tests/test_answer_form.py` or live in a new file (e.g. `tests/test_file_params.py`).
2. **Precedence rule** — explicit param vs file param when both present (D-08 discretion; recorded recommendation: explicit param wins).
3. **Path-validation mechanics** — within D-09 bounds: type gate + isfile gate + traversal policy are planner picks.
4. **Shape-test strictness** — exact per-schema property-key sets vs structural shape only (D-06 discretion; content identity is the constraint).
5. **Shape-coupled existing assertions** — audit `grep -rn '\["properties"\]' tests/` for top-level reads that must move under `["parameters"]` after the re-shape (known site: `tests/test_prompt_session.py:153-164`; full audit is an executor task).
6. **TGATE-02 live clause** — `list_pending_forms` count 0 after accented-reason answer is offline-fake-provable; the optional live tool_call through Hermes is SPEC-optional (TGATE-01 "Live check optional") — planner decides whether any live node ships.

## Metadata

**Analog search scope:** `plugin/` (schemas.py full read, tools.py targeted :25-94/:175-264/:1415-1534, __init__.py full read), `tests/` (test_answer_form.py full, test_prompt_session.py :1-45/:85-207, test_install.py :22-66, test_registry.py grep-verified negative, conftest.py lineage), `.gsd/tdd-evidence/` (13-01, 15-01, 15-02 RED/GREEN format precedents); git-tracked status verified via `git ls-files` for all named repo analog paths. No `.codegraph/` index in this repo — Read/Grep per project rule.
**Files scanned:** 6 phase files classified; 8 analog source/test files read in full/targeted ranges (no re-reads).
**Pattern extraction date:** 2026-12-15
**Branch:** `gsd/issues-8-15-16-17`; nothing committed (analysis-only mandate); no source files modified.
