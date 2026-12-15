# Phase 15: Prompt Settle Window - Research

**Researched:** 2026-12-15
**Domain:** herdr CLI polling / OpenCode REST session enumeration / Python plugin tool restoration (Pitfall 9 drift remediation)
**Confidence:** HIGH (in-repo patterns verified by direct source reads this session; no external library decisions)

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

- **D-01:** Two-commit restoration: commit 1 ports `prompt_session` VERBATIM from the installed tree (`/root/.hermes/plugins/hermes-opencode-bridge/tools.py` ~L1349-1429, `schemas.py` PROMPT_SESSION_SCHEMA ~L91-100, `__init__.py` registration) into repo source — no behavior change, tests only assert the existing contract; commit 2 adds the settle window on top. This keeps the drift remediation auditable and separates "restore" from "improve" (repo→installed sync precedent, Pitfall 9 remediation). — **Reversibility:** reversible — ported code is a pure addition; reverting commit 2 restores the installed contract exactly.
- **D-02:** Default settle bound = **3000 ms** (issue constraint "default ≤3s"); caller opt-in parameter **`settle_timeout_ms`** (integer ms, validated: bool rejected, must be positive int, `1 ≤ settle_timeout_ms`; invalid → structured error BEFORE any herdr call — Phase 14 IN-01 bool-first validation discipline). Poll interval fixed at 250 ms (planner may adjust within ≤500 ms; the bound is what is contractual). No persistent config, no env var — per-call parameter only (D-02 precedent from Phase 14/10: no persistent knobs).
- **D-03:** Response contract (herdr mode, success path): `{status: "ok", sent: true, agent_name, session_id, mode: "herdr", state_change_seq_before, state_change_seq_after, agent_status, settled, child_enumeration?, fresh_children?, note}`. `settled: true` only when `state_change_seq_after > state_change_seq_before` observed within the window; `state_change_seq_after` is the LAST observed seq (even on timeout). `agent_status` is the observed status string from the last `herdr agent get`. Existing installed fields (`status`, `sent`, `agent_name`, `session_id`, `state_change_seq_before`, `mode`, `note`) are preserved — additive evolution only.
- **D-04:** Timeout path: same payload shape with `settled: false` and `reason: "settle_timeout"`. `herdr agent get` failure during polling is treated as the timeout path (never raises) — SPEC edge unclassified-2 resolution. The `note` field explains the residual race: a child may still appear after the window; callers must re-enumerate before re-prompting.
- **D-05:** One `GET /session` scan (via `_client.build_client()`, FOUND-02/03 runtime service.json auth) resolves the parent's descendant closure by `parentID` match; fresh children (`outcome` falsy, `parentID` == target session id) are returned as `fresh_children: [{id, agent, title}]` (newest `created` first; single child still an array — simpler contract, planner may pin either shape with a named test). Scan failure or zero fresh children → `child_enumeration: "inconclusive"` (never "no delegation", never an error). The scan is OUTSIDE the settle loop (once, after settle resolves) — keeps the polling loop strictly `herdr agent get` only.
- **D-06:** Do NOT import `plugin/watcher.py` into the tool path (Phase 13 D-01 precedent: watcher is a CLI module with `__main__` dispatch; importing it drags CLI surface into tools). Either a small pure helper in `tools.py` or a shared pure module (e.g. extend `plugin/session_state.py`) — planner discretion within the D-05 bounds. The WAKE-10 `resolve_tree` closure algorithm is the reference implementation; a simplified single-level `parentID` match suffices for issue #15 (children of the prompted session, not the full closure) — planner picks, named test pins whatever ships.
- **D-07:** The settle window issues exactly: 1 `herdr agent prompt` (the initial send, unchanged), N `herdr agent get` (polling), 1 `GET /session` (child scan). Zero `POST /session`, zero form replies, zero duplicate prompts. Asserted by a request-log test (fake client / fake herdr invocation recorder — `fake.posts == []` precedent, 10-04).

### Carried locks (cite — do NOT re-decide)

- AF-7: no auto-answer of permission gates; AF-1: no resident daemon.
- WAKE-06 payload contract / exit-code contract {0,2,3}: untouched (this phase adds no exit codes — the tool is a registered tool, not a watcher).
- `launch_session`/`watch_session`/`answer_form`/`read_session_messages` contracts: unchanged; regression tests must pass (suite ratchet ≥ 373 baseline + new tests).
- Tool count: 13 → **14** registered tools after this phase (`grep -v '^\s*#' plugin/__init__.py | grep -c 'ctx.register_tool('` must read 14; README publishes the count in BOTH tracked and installed trees).
- TDD discipline per 10-09/10-11/13/14 precedent: RED→GREEN commits per task, evidence under `.gsd/tdd-evidence/15-NN/` (may need `git add -f` — record deviation in SUMMARY); atomic commits with explicit pathspecs, never `git commit -a`, never stage `.planning/config.json`.
- Branch lock: `gsd/issues-8-15-16-17` (worktree `/root/workspace/hermes-opencode-bridge-wt-issues`); no checkout/switch/merge/push.
- PM-owned files NOT edited: `.planning/FOLLOW-UPS.md`, `.planning/ORCHESTRATION_LOG.md`.

### the agent's Discretion

- Poll interval within ≤500 ms (D-02).
- Helper placement for the child scan within D-06 bounds.
- `fresh_children` shape (array-of-objects pinned by named test) within D-05 bounds.
- Exact `note` wording within D-04 bounds (must state the residual race).
- Test file naming/placement (new `tests/test_prompt_session.py` recommended) within suite-floor preservation.

### Deferred Ideas (OUT OF SCOPE)

- api-mode settle window for `prompt_session` — issue #15 scope is herdr mode only; a future phase may extend if the API resume bug (#6573-adjacent) is proven fixed.
- Full descendant closure enumeration (WAKE-10-style tree) for the child scan — issue #15 needs single-level children; closure is watcher territory.
- Installed-tree sync + `hermes gateway restart` — deployment human item (E-30 lineage); this phase lands repo-side only, the sync is PO/deploy-owned.
</user_constraints>

## Project Constraints (from AGENTS.md)

- **Transport:** launch via herdr CLI (TUI); pilot via HTTP direct; never tmux.
- **Auth:** password never hardcoded; runtime read from service.json (via `plugin/client.py` `build_client()`).
- **Model delegation:** sequential; fine granularity per task.
- **Testing:** real tests against the actual local installation where isolation demands it; offline suite in tests/ for the rest.
- Shell tool: always set explicit timeout on `shell` calls.
- Never stage `.planning/config.json`; atomic commits with explicit pathspecs.

## Summary

Phase 15 restores `prompt_session` into repo source (it exists only in the installed tree — never committed on any branch; Pitfall 9 drift) and layers a bounded settle window on top: after `herdr agent prompt`, the tool polls `herdr agent get <target>` every 250 ms until `state_change_seq` strictly exceeds the pre-prompt value or a 3000 ms bound expires, then performs exactly one `GET /session` scan for fresh children (`outcome` falsy, `parentID` == target session). Timeout and poll failures degrade to `settled: false` + `reason: "settle_timeout"` — never raise; scan failure degrades to `child_enumeration: "inconclusive"` — never error, never "no delegation".

All building blocks already exist in the repo and were verified by source reads this session: the "poll `herdr agent get` with a deadline" pattern (launch_session L1278-1324), the RPC envelope parser `_herdr_result` (L313-321), the session-id extraction `_session_id_from_agent` (L348-363), the validators `_AGENT_NAME_RE`/`_SESSION_ID_RE` (L296, L34), the bool-first int validation idiom (L1685), the httpx client factory `build_client()` (client.py L23-29), and the reference tree-closure/fresh-child classifier in watcher.py (`_resolve_tree_members` L892-905, `_active_children` L951+, `resolve_tree` L736). No new packages are needed or permitted; this is pure stdlib + existing httpx.

**Primary recommendation:** Implement per the locked D-01..D-07 decisions: commit 1 verbatim port of the installed tool + schema + registration (tests assert the installed contract only), commit 2 adds the settle loop (mirror launch_session's deadline loop at 250 ms interval), a single pure `_fresh_children` helper in tools.py (no watcher import), `settle_timeout_ms` validated with the Phase 14 bool-first idiom before any herdr call, and a request-log test asserting exactly one `herdr agent prompt` + N `agent get` + one GET, zero POSTs.

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| WAKE-14 | Poll `state_change_seq` via `herdr agent get` until strictly exceeds `state_change_seq_before` or timeout | Architecture Pattern 1 mirrors launch_session deadline loop (tools.py:1278-1324); `state_change_seq` read from `info.get("agent").get("state_change_seq")` exactly as installed prompt_session does (installed tools.py:1411-1412) |
| WAKE-15 | Response carries `state_change_seq_before/after`, `agent_status`, `settled` | D-03 field list; installed response shape verified (installed tools.py:1420-1429) — additive evolution preserves all 7 installed keys |
| WAKE-16 | Fresh `outcome: null` child best-effort enumeration; absence = inconclusive | D-05 one GET /session scan; freshness test = `outcome` falsy + `parentID` == session id (watcher.py `_active_children` L992-996 is the reference classifier); `resolve_tree` (watcher.py:736) is the closure reference but single-level match suffices per D-06 |
| WAKE-17 | Timeout → `settled: false` + reason, never raises, default ≤3s | D-02/D-04; failure-mirrors pattern: launch_session already swallows per-poll exceptions (`except Exception: pass`, tools.py:1288-1289); validation-before-call idiom at tools.py:1685 |
| WAKE-18 | Strictly read-only polling (no duplicate prompt, no write, no gate answer) | D-07; `fake.posts == []` assertion precedent in tests/test_tree_watch.py (14 occurrences, e.g. L392, L494); polling loop issues only `herdr agent get` via `_herdr_result` |
| WAKE-19 | Docs state residual race; REST api mode unchanged; no contract changes | prompt_session is herdr-only by design (installed docstring L1381-1386: "herdr first… API is NOT attempted here"); README gains section + tool count 14; regression suite floor 373+ |
</phase_requirements>

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Prompt dispatch (send) | herdr CLI subprocess (`herdr agent prompt`) | — | Launch/resume exception: herdr-first, API /prompt cannot reliably resume blocked sessions (installed docstring, L1381-1386) |
| Settle polling loop | plugin tool handler (`tools.py`, subprocess via `_herdr_result`) | — | Read-only observability poll; belongs beside launch_session's existing poll |
| Input validation (`settle_timeout_ms`, agent_name, session_id) | plugin tool handler, before any external call | — | Phase 14 IN-01 discipline: structured error before herdr/REST contact |
| Fresh child enumeration | OpenCode REST (`GET /session` via `_client.build_client()`) | plugin tool handler (pure classifier helper) | One scan outside the settle loop; classification is pure (no I/O), watcher.py `_active_children` pattern |
| Response shaping / JSON contract | plugin tool handler | schemas.py (schema description text) | Additive evolution; named tests pin the contract |
| Docs (residual race, parameter) | plugin/README.md | — | WAKE-19 AC |

## Standard Stack

### Core

| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| Python stdlib (`subprocess`, `json`, `time`, `re`) | 3.12.3 (env-verified) | herdr RPC, settle loop timing, validation | Already the plugin's entire runtime; no new deps [VERIFIED: python3 --version this session] |
| httpx | as installed (existing `plugin/client.py` dependency) | `GET /session` child scan | Existing client factory `build_client()` already wraps Basic auth from runtime service.json [VERIFIED: plugin/client.py:23-29] |
| pytest | existing (offline suite) | RED→GREEN TDD | Suite floor 373 passed / 16 skipped = 389 collected, re-verified this session [VERIFIED: pytest --collect-only] |

### Supporting

None. **No packages are installed in this phase** — D-02/SPEC constraint "no new dependencies"; the Phase Legitimacy Audit is therefore N/A.

### Alternatives Considered

| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| Polling `herdr agent get` in a loop | `herdr agent wait --until` flags | Locked out: settle is about `state_change_seq` observability, not status vocabulary; `agent wait` adds herdr-side blocking semantics and a second status vocabulary — do not explore |
| Importing watcher.py `_resolve_tree_members` | Pure helper in tools.py | Locked out by D-06: watcher is a CLI module with `__main__` dispatch; importing drags CLI surface into tools. Copy the *algorithm*, not the import |
| Full descendant closure | Single-level `parentID` match | D-06: closure is watcher territory; issue #15 needs children of the prompted session only |

## Architecture Patterns

### System Architecture Diagram

```
caller (Hermes agent)
   │ prompt_session(params: agent_name|session_id, prompt, settle_timeout_ms?)
   ▼
[validate] ── invalid ──▶ {"status":"error","detail":...}   (BEFORE any herdr call)
   │ valid
   ▼
[resolve target]  agent_name ─ or ─ session_id → herdr agent list → agent name
   │                (installed logic, unchanged by commit 2)
   ▼
[capture before]  herdr agent get <target> → state_change_seq (best-effort, may be None)
   │
   ▼
[SEND once]       herdr agent prompt <target> <prompt>   ← the ONLY write in the flow
   │  (failure → {"status":"error",...} — installed behavior, unchanged)
   ▼
[settle loop]  deadline = now + settle_timeout_ms/1000
   │  every 250 ms: herdr agent get <target>  (read-only)
   │    ├─ seq > before? ──▶ settled = true, break
   │    ├─ get fails?   ──▶ treat as timeout path (D-04), break
   │    └─ deadline hit ──▶ settled = false, reason="settle_timeout"
   ▼
[child scan — once, OUTSIDE loop]  GET /session via build_client()
   │  fresh children: outcome falsy AND parentID == session_id
   │    ├─ found    ──▶ fresh_children: [{id, agent, title}] (newest created first)
   │    └─ none / scan fails ──▶ child_enumeration: "inconclusive"
   ▼
return JSON: {status:"ok", sent:true, agent_name, session_id, mode:"herdr",
              state_change_seq_before, state_change_seq_after, agent_status,
              settled, reason?, fresh_children?, child_enumeration?, note}
```

### Recommended Project Structure

No new files beyond one recommended test module:

```
plugin/
├── tools.py          # restored prompt_session + settle helper beside launch_session (~L1330+)
├── schemas.py        # PROMPT_SESSION_SCHEMA ported + settle_timeout_ms property
├── __init__.py       # 14th ctx.register_tool call (prompt_session, after watch_session per installed layout)
└── README.md         # prompt_session section + tool count 13→14
tests/
└── test_prompt_session.py   # NEW: settle success, timeout, validation, read-only log, child enumeration
```

### Pattern 1: Deadline-bounded herdr polling loop (settle window)

**What:** Mirror launch_session's established "poll `herdr agent get` with deadline" pattern at 250 ms interval / 3 s default bound. The existing loop swallows per-poll exceptions and breaks on deadline; the settle loop adds the strict-greater seq comparison.

**Reference (verified in-repo):** launch_session readiness poll and session-id poll, tools.py:1278-1292 and 1310-1320:

```python
# Source: plugin/tools.py:1310-1320 (existing pattern — settle loop mirrors this shape)
poll_deadline = time.time() + timeout / 1000.0
while not session_id:
    try:
        gr = _herdr_result(["herdr", "agent", "get", agent_name])
        gagent = gr.get("agent") if isinstance(gr.get("agent"), dict) else {}
        session_id = _session_id_from_agent(gagent)
    except Exception:
        pass
    if session_id or time.time() >= poll_deadline:
        break
    time.sleep(2.0)   # settle loop uses 0.25 instead (D-02)
```

**Settle-loop adaptation:** track `last_seq`/`last_status` from every successful `agent get`; `settled = (seq is not None and before is not None and seq > before)`. Note the installed code's seq extraction: `before = (info.get("agent") or {}).get("state_change_seq")` (installed tools.py:1411-1412) — reuse exactly. `state_change_seq` may be None (get failed pre-prompt); when `before is None`, the tool cannot prove settlement — decide with a named test (recommended: treat as not-settled, same timeout semantics, never raise).

### Pattern 2: herdr RPC envelope parsing — reuse `_herdr_result`

**What:** Every herdr invocation goes through `_herdr_result(argv, timeout)` which runs the subprocess, raises `RuntimeError` on non-zero exit or empty output, and unwraps the herdr 0.9.5 envelope `{"id": "cli:<cmd>", "result": {...}, "type": ...}`.

**Verified (plugin/tools.py:313-321):**

```python
def _herdr_result(argv: list[str], timeout: float = 30.0) -> dict:
    """Run a herdr CLI command and return its envelope ``result`` payload."""
    r = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
    if r.returncode != 0:
        detail = (r.stderr or r.stdout or "").strip()
        raise RuntimeError(f"exit {r.returncode}: {detail}")
    if not r.stdout.strip():
        raise RuntimeError("empty output")
    return _envelope_result(r.stdout)
```

The settle loop catches its exceptions per D-04 (poll failure → timeout path). Do not hand-parse envelopes anywhere new.

### Pattern 3: Input validation — bool-first int + validators before any external call

**What:** `settle_timeout_ms` follows the Phase 14 IN-01 idiom already in the repo.

**Verified idiom (plugin/tools.py:1685, read_session_messages limit check):**

```python
# Source: plugin/tools.py:1685 (existing bool-first int validation)
if isinstance(limit, bool) or not isinstance(limit, int) or limit <= 0:
    ...  # structured error
```

For `settle_timeout_ms`: `isinstance(v, bool) or not isinstance(v, int) or v < 1` → `{"status": "error", "detail": ...}` BEFORE any herdr/REST call (SPEC edge unclassified-1: `settle_timeout_ms: 0` must fail pre-call). Existing gates reused verbatim:

- `_AGENT_NAME_RE = re.compile(r"^[a-z][a-z0-9_-]{0,31}$")` — plugin/tools.py:296 [VERIFIED: read this session]
- `_SESSION_ID_RE = re.compile(r"^ses_[A-Za-z0-9_-]+$")` — plugin/tools.py:34 [VERIFIED: read this session]
- `_validate_session_id(value)` — plugin/tools.py:38-44 (returns error detail string or None)

### Pattern 4: Fresh-child classifier (WAKE-16)

**What:** Pure function, no I/O, modeled on watcher.py `_active_children` (watcher.py:951-1005, verified this session). For issue #15 the reference is simplified: an entry is fresh iff `id != target_session_id`, `parentID == target_session_id` (non-empty str), and `outcome` is falsy. Return `[{id, agent, title}]` ordered by `created` descending; any unusable input → `[]`.

**Reference conditions (watcher.py:992-996, verbatim logic):**

```python
# Source: plugin/watcher.py:992-996 (reference classifier — outcome check)
pid = entry.get("parentID")
if not isinstance(pid, str) or not pid:
    continue
if entry.get("outcome"):
    continue
```

The `GET /session` response may be a bare list or a `{"data": [...]}` wrapper — watcher.py:885-887 and:974-975 both unwrap defensively; do the same. `resolve_tree` (watcher.py:736) is the full-closure reference but D-06 locks single-level match for this phase.

### Pattern 5: HTTP client for the child scan

**Verified (plugin/client.py:23-29):**

```python
def build_client(port: int | None = None, timeout: float = 10.0) -> httpx.Client:
    svc = _config.resolve_service(env_port=port)
    return httpx.Client(
        base_url=f"http://{svc.host}:{svc.port}/api",
        auth=(AUTH_USERNAME, svc.password),
        timeout=timeout,
    )
```

Usage pattern from health_check (tools.py:76-82): `with _client.build_client() as c: resp = c.get("/session"); resp.raise_for_status()`. Wrap the whole scan in try/except → `child_enumeration: "inconclusive"` on any failure (D-05). The scan happens exactly once, after the settle loop resolves.

### Pattern 6: Tool registration (13 → 14)

**Verified:** plugin/__init__.py currently has exactly 13 `ctx.register_tool(` calls (lines 9-87, read this session). Add the 14th in `register(ctx)`, placed after `watch_session` per the installed-tree layout (CONTEXT integration points). Each registration is the 5-line block: `name=`, `toolset="hermes_opencode_bridge"`, `schema=schemas.X_SCHEMA`, `handler=tools.X`. Update `plugin/README.md` tool-count line (currently says **13**, README.md:224) to 14 and add the prompt_session section.

### Anti-Patterns to Avoid

- **Importing watcher.py into tools.py** — locked out by D-06 (CLI `__main__` surface leaks into tools). Copy the algorithm.
- **Sleeping before the first poll** — the seq may already have bumped; poll first, sleep between polls (launch_session's loop checks-then-sleeps; keep that ordering so a fast dispatch returns in <250 ms… note the 2.0 s sleep in the existing loop is too coarse — settle loop uses 0.25 s).
- **Using `>=` instead of `>` for the seq comparison** — SPEC adjacency edge: seq==before is NOT settled.
- **Raising on timeout / scan failure** — both are degradation paths (settled:false / inconclusive), never exceptions.
- **Fabricating "no delegation"** — absence of fresh children is `inconclusive`, never a positive claim (Phase 13 D-06: omission, never fabrication).
- **Patching the installed tree** — edit repo `plugin/` only (Pitfall 9 rule 1); the installed-tree sync is a deferred PO/deploy item.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| herdr RPC invocation + envelope unwrapping | custom subprocess/json code | `_herdr_result(argv, timeout)` (tools.py:313) | Envelope shape, exit-code handling, empty-output guard already proven |
| session→agent resolution | new lookup code | installed `herdr agent list` + `_session_id_from_agent(ag)` loop (installed tools.py:1391-1404) | Handles typed `agent_session.value` vs bare str |
| Input id validation | ad-hoc checks | `_AGENT_NAME_RE` (tools.py:296), `_validate_session_id` (tools.py:38) | Path-steering-safe charset already locked and tested |
| httpx client construction | new client code | `_client.build_client()` (client.py:23) | Runtime service.json Basic auth discovery (FOUND-02/03) |
| Deadline loop mechanics | new timer abstraction | launch_session's `time.time()` deadline shape (tools.py:1310-1320) | Established, testable, exception-swallowing per-poll |
| Tree/closure semantics | full watcher import | single-level `parentID` match helper | D-06; closure is watcher territory (deferred) |

## Common Pitfalls

### Pitfall 1: Repo-vs-installed drift (Pitfall 9) — the reason this phase exists
**What goes wrong:** `prompt_session` lives only in `/root/.hermes/plugins/hermes-opencode-bridge/tools.py` (~L1349-1429) and was never committed (`git log --all -S "def prompt_session"` empty per SPEC). Repo tools.py (2230 lines) is newer than installed (2074) but lacks the tool.
**How to avoid:** D-01 two-commit restoration — verbatim port first (commit 1), settle window second (commit 2). Do NOT edit the installed tree. Post-phase, the repo→installed sync + gateway restart is a PO/deploy human item (deferred).
**Warning signs:** `grep -c "def prompt_session" plugin/tools.py` == 0 after commit 1; tool-count grep != 14 after registration.

### Pitfall 2: Stale/failed pre-prompt snapshot makes settlement unprovable
**What goes wrong:** The installed code captures `before` best-effort (`except Exception: pass`, installed tools.py:1413-1414) — `before` can be None. A settle loop comparing against None must not crash and must not claim settled.
**How to avoid:** Named test for `before is None` path; recommended semantics: not settled, timeout path, never raise (mirrors unclassified-2).
**Warning signs:** `TypeError` on `None > int` comparisons; tests asserting `settled: true` with null before.

### Pitfall 3: Poll interval too coarse breaks the latency bound
**What goes wrong:** launch_session sleeps 2.0 s between polls (tools.py:1292, 1320). Copying that verbatim into a 3 s budget wastes 2/3 of the window and overshoots on the last tick.
**How to avoid:** 250 ms interval (D-02, planner may adjust ≤500 ms); check deadline before sleeping (existing loop's check-then-sleep ordering); WAKE-17 test asserts elapsed ≤ `settle_timeout_ms` + tolerance.
**Warning signs:** Test asserting bounded latency fails by seconds; more than ~12 herdr get calls for a 3 s window.

### Pitfall 4: Timeout vs. get-failure conflation in tests
**What goes wrong:** SPEC unclassified-2 says a failing `herdr agent get` mid-poll takes the timeout path. If the fake raises only once but the loop keeps polling, the test may pass/fail nondeterministically.
**How to avoid:** Fake herdr records invocations; failing-get test uses a fake that fails every get after the prompt → expect `settled: false`, `reason: "settle_timeout"`, and assert get-call count is bounded by the deadline.
**Warning signs:** Test hangs (no deadline enforcement in the fake); flaky pass rate.

### Pitfall 5: Child scan double-counting or shape drift
**What goes wrong:** `GET /session` returns bare list or `{"data": [...]}` depending on caller/proxy; single child as object vs array flips the contract; ordering by `created` ties are nondeterministic.
**How to avoid:** Defensive unwrap (watcher.py:885-887 pattern); D-05 locks array-always (planner pins with a named test); sort by `created` desc with a stable tiebreak (e.g. id) and pin in the named test.
**Warning signs:** Contract tests asserting dict for single child; intermittent ordering failures.

### Pitfall 6: Validation leak — settle_timeout_ms checked after herdr contact
**What goes wrong:** SPEC unclassified-1 requires `settle_timeout_ms: 0`/negative to error BEFORE any herdr call. Validating after the `agent list`/`agent get` resolution would violate it.
**How to avoid:** Validate params first in the handler (bool-first idiom, tools.py:1685), before `shutil.which("herdr")` and before any RPC. Named test asserts the fake herdr recorded zero invocations on the validation-error path.
**Warning signs:** Request-log test showing herdr calls before the error return.

## Code Examples

### Settle loop sketch (mirrors verified in-repo patterns)

```python
# Settle window — mirrors plugin/tools.py:1310-1320 deadline shape at 250 ms scale.
# _herdr_result: plugin/tools.py:313 (verified). seq extraction: installed tools.py:1412 (verified).
settle_deadline = time.time() + settle_timeout_ms / 1000.0
last_seq, last_status = None, None
settled = False
while True:
    try:
        gr = _herdr_result(["herdr", "agent", "get", target], timeout=10.0)
        gagent = gr.get("agent") if isinstance(gr.get("agent"), dict) else {}
        last_seq = gagent.get("state_change_seq")
        last_status = gagent.get("status")
        if before is not None and isinstance(last_seq, int) and last_seq > before:
            settled = True
            break
    except Exception:
        pass  # D-04: poll failure falls through to the timeout path
    if settled or time.time() >= settle_deadline:
        break
    time.sleep(0.25)  # D-02 fixed interval
# timeout path: settled stays False; reason = "settle_timeout" (D-04)
```

### settle_timeout_ms validation (Phase 14 IN-01 idiom, verified tools.py:1685)

```python
# Source idiom: plugin/tools.py:1685 — `isinstance(limit, bool) or not isinstance(limit, int) or limit <= 0`
raw_settle = params.get("settle_timeout_ms", kwargs.get("settle_timeout_ms", 3000))
if raw_settle is not None:
    if isinstance(raw_settle, bool) or not isinstance(raw_settle, int) or raw_settle < 1:
        return json.dumps({"status": "error",
                           "detail": "settle_timeout_ms must be a positive integer (ms)"})
    settle_timeout_ms = raw_settle
else:
    settle_timeout_ms = 3000  # D-02 default
```

### Read-only assertion (tests/test_tree_watch.py precedent, verified L392/L494/L868)

```python
# Source: tests/test_tree_watch.py:868 (existing pattern)
assert fake.posts == [], f"zero POSTs expected, got {fake.posts!r}"
# Phase 15 additions: herdr invocation recorder counts exactly one "agent prompt";
# all remaining argv entries start with ["herdr", "agent", "get", ...]
```

### Fresh-child classifier (watcher.py reference, verified L983-996)

```python
# Adapted from plugin/watcher.py:983-996 — single-level parentID match per D-06
def _fresh_children(sessions, session_id):
    if isinstance(sessions, dict):
        sessions = sessions.get("data")
    if not isinstance(sessions, list) or not session_id:
        return []
    out = []
    for entry in sessions:
        if not isinstance(entry, dict):
            continue
        if entry.get("id") == session_id:
            continue
        pid = entry.get("parentID")
        if not isinstance(pid, str) or pid != session_id:
            continue
        if entry.get("outcome"):
            continue
        out.append({"id": entry.get("id"), "agent": entry.get("agent"),
                    "title": entry.get("title"), "created": entry.get("created")})
    out.sort(key=lambda c: (c.get("created") or 0), reverse=True)
    return out
```

### Verbatim port source (commit 1 reference)

The installed `prompt_session` (read this session, `/root/.hermes/plugins/hermes-opencode-bridge/tools.py:1349-1429`) returns:

```python
# installed tools.py:1420-1429 — the exact response contract commit 1 must preserve
return json.dumps({
    "status": "ok", "sent": True, "agent_name": target,
    "session_id": session_id, "state_change_seq_before": before,
    "mode": "herdr",
    "note": "Launch/resume exception: herdr first (API /prompt cannot resume "
            "a session blocked on a running shell tool; no proof of a fix in "
            "opencode 2.5.1). Fire-and-forget: verify with herdr agent get "
            "(state_change_seq bumped) and watch_session; a stale idle "
            "snapshot right after prompt is expected.",
})
```

PROMPT_SESSION_SCHEMA (installed schemas.py:91-100, read this session): properties `agent_name`, `session_id`, `prompt`; `required: ["prompt"]`; description documents the launch/resume exception and fire-and-forget contract. Commit 2 appends `settle_timeout_ms` (`{"type": "integer", ...}`) to properties and extends the description with the settle window + residual race (WAKE-19).

## Validation Architecture

### Test Framework

| Property | Value |
|----------|-------|
| Framework | pytest (offline suite; no new config needed) |
| Config file | existing repo pytest setup |
| Quick run command | `/usr/bin/python3 -m pytest tests/test_prompt_session.py -x -q` |
| Full suite command | `/usr/bin/python3 -m pytest -q` |
| Baseline | 373 passed / 16 skipped (389 collected) — re-verified via `--collect-only` this session |

### Phase Requirements → Test Map

| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| WAKE-14 | seq bumps after N ticks → settled:true, after > before | unit (fake herdr) | `pytest tests/test_prompt_session.py -k settle_success -x` | ❌ Wave 0 — new file |
| WAKE-15 | all four fields present on settled + timeout paths | unit | `-k response_fields` | ❌ Wave 0 |
| WAKE-16 | fresh child present / scan failure / no fresh child → fields or "inconclusive" | unit (fake client) | `-k child_enum` | ❌ Wave 0 |
| WAKE-17 | never-bumping mock → settled:false + reason, no exception, elapsed ≤ bound | unit | `-k timeout` | ❌ Wave 0 |
| WAKE-17 | settle_timeout_ms 0/negative/bool → structured error, ZERO herdr invocations | unit | `-k validation` | ❌ Wave 0 |
| WAKE-18 | request log: exactly 1 `agent prompt`, N `agent get`, 1 GET /session, 0 POST | unit (recorder) | `-k read_only` | ❌ Wave 0 |
| WAKE-18 adjacency | seq==before → not settled; before+1 → settled | unit | `-k adjacency` | ❌ Wave 0 |
| WAKE-19 | README contains prompt_session; tool count 14 | grep check (executor) | `grep -c "prompt_session" plugin/README.md` ≥ 1; tool-count grep == 14 | ❌ Wave 0 |
| WAKE-19 | launch/watch/answer regressions | full suite | `/usr/bin/python3 -m pytest -q` (floor 373+new) | ✅ existing |

### Sampling Rate

- **Per task commit:** `pytest tests/test_prompt_session.py -q` (RED→GREEN evidence under `.gsd/tdd-evidence/15-NN/`)
- **Per wave merge:** `/usr/bin/python3 -m pytest -q`
- **Phase gate:** full suite ≥ 373 + new tests, green, before `/gsd-verify-work`

### Wave 0 Gaps

- [ ] `tests/test_prompt_session.py` — new file covering WAKE-14..19 (settle success, timeout, validation-before-call, read-only recorder, child enumeration, adjacency edges)
- [ ] Fake herdr invocation recorder (list of argv tuples; seq programmatically bumpable per tick) — check whether an existing fake in tests/ can be reused before building one
- [ ] Fake httpx client for `GET /session` (follow tests/test_tree_watch.py fake conventions — `fake.posts` recorder pattern)

## Security Domain

ASVS level 1, security_enforcement: true (config.json:52-54). Applicable categories:

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | no | No new auth surface; runtime service.json Basic auth via existing `build_client()` |
| V3 Session Management | no | No session creation/closing in this phase |
| V4 Access Control | no | Tool inherits plugin-level access; no privilege change |
| V5 Input Validation | **yes** | `settle_timeout_ms` bool-first int validation (tools.py:1685 idiom); `_AGENT_NAME_RE` / `_validate_session_id` gates reused verbatim; validation BEFORE any herdr/REST call |
| V6 Cryptography | no | No new crypto |

### Known Threat Patterns for this stack

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Command injection via agent_name/session_id/prompt into herdr argv | Tampering | argv-list subprocess (no shell); `_AGENT_NAME_RE` charset gate; prompt passed as verbatim argv token (installed design, L1352-1356) |
| Duplicate prompt storm from caller retry on stale snapshot | Denial of service / resource waste | This phase's settle window IS the mitigation; residual race documented in `note` (WAKE-19) |
| Write during read-only polling (accidental prompt resend, gate auto-answer) | Tampering | D-07 request-log test; AF-7 exclusion; polling loop has no write code path |
| Unbounded blocking of the Hermes agent | Denial of service | Hard deadline bound (default 3 s); WAKE-17 elapsed-time test |
| Path steering via ids into GET /session | Tampering | `_SESSION_ID_RE` strict `ses_` rule before any REST call |

**Prohibitions carried (SPEC 7/7 resolved):** no raise on timeout; no block past bound; no duplicate prompt; no session write; no gate auto-answer; no launch/watch/answer contract change; no api-mode behavior change.

## Sources

### Primary (HIGH confidence — verified in-repo this session)
- `plugin/tools.py` L34-57 (validators), L296 (`_AGENT_NAME_RE`), L313-321 (`_herdr_result`), L348-363 (`_session_id_from_agent`), L1278-1324 (launch polling precedent), L1685 (bool-first int idiom)
- `plugin/watcher.py` L736 (`resolve_tree`), L885-905 (`_fetch_session_index`/`_resolve_tree_members`), L951-1005 (`_active_children` reference classifier)
- `plugin/client.py` L1-29 (`build_client`)
- `plugin/__init__.py` L1-87 (13 registrations)
- `/root/.hermes/plugins/hermes-opencode-bridge/tools.py` L1349-1429 (installed `prompt_session` — port source)
- `/root/.hermes/plugins/hermes-opencode-bridge/schemas.py` L91-100 (PROMPT_SESSION_SCHEMA)
- `tests/test_tree_watch.py` L392/494/868 (`fake.posts == []` precedent)
- `.planning/research/PITFALLS.md` L243-266 (Pitfall 9)
- `.planning/config.json` (nyquist_validation: true, security_asvs_level: 1)
- Environment probe: Python 3.12.3, herdr 0.9.5 at /root/.local/bin/herdr, 389 tests collected

### Secondary
- `.planning/phases/15-prompt-settle-window/15-SPEC.md` + `15-CONTEXT.md` (locked requirements/decisions)
- `.planning/phases/14-read-only-session-messages-tool/14-CONTEXT.md` (IN-01/D-07 carried locks)

### Tertiary
- None. No external library decisions were made; Context7/web lookups were not required (no new packages, no framework APIs beyond existing codebase usage).

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | `before is None` (pre-prompt get failed) → treat as not-settled/timeout path | Pitfall 2 / settle loop sketch | Low — never raises either way; a named test pins it; planner may choose differently within D-04 bounds |
| A2 | `fresh_children` tiebreak by id when `created` ties | Pitfall 5 | Low — ordering is planner-pinnable per D-05 discretion |
| A3 | An existing fake herdr/httpx recorder in tests/ may be reusable for the new test file | Wave 0 | Low — executor checks before building a new fake; worst case builds one |

All other claims are VERIFIED in-repo reads from this session or locked decisions from 15-CONTEXT.md.

## Open Questions

1. **Does `state_change_seq` bump exactly once per prompt, or can unrelated agent activity (e.g. another tab's event) bump it too?**
   - What we know: `herdr agent get <target>` is scoped to the target agent; seq is per-agent RPC state.
   - What's unclear: whether concurrent activity on the same agent could produce a false "settled" for THIS prompt.
   - Recommendation: acceptable per SPEC (settle proves *dispatch observability*, not prompt-specific causality); the residual race is documented in `note`. No design change needed.
2. **`session_id` in the response when resolved from agent_name** — installed code returns the caller-supplied `session_id` (possibly None) even after resolving the agent. Child enumeration needs the session id.
   - What we know: `_session_id_from_agent` can extract it from `herdr agent get` during the settle loop.
   - What's unclear: whether the ported contract should backfill `session_id` when it was None.
   - Recommendation: additive backfill (set it when observed; never overwrite a caller-supplied value) — planner pins with a named test; stays within D-03 additive-evolution bounds.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Python 3.12.3 | plugin runtime + tests | ✓ | 3.12.3 (/usr/bin/python3) | — |
| herdr CLI | prompt dispatch + polling | ✓ | 0.9.5 (/root/.local/bin/herdr) | — |
| pytest | offline suite | ✓ | existing repo install | — |
| httpx | child scan client | ✓ | existing client.py dependency | — |
| OpenCode serve (service.json) | GET /session scan | ✓ (runtime, via config.resolve_service) | — | scan failure → `inconclusive` (by design) |

**Missing dependencies with no fallback:** none.
**Missing dependencies with fallback:** none (all available; the suite is offline by design — fakes, not live herdr, in unit tests).

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — no new deps; everything verified present in-repo/env
- Architecture: HIGH — all patterns are existing verified code; decisions locked in 15-CONTEXT.md
- Pitfalls: HIGH — Pitfall 9 read directly; drift confirmed by SPEC git-log evidence

**Research date:** 2026-12-15
**Valid until:** 2027-01-14 (stable: in-repo patterns; re-verify only if herdr upgrades past 0.9.x envelope changes)