---
phase: 261211-wtn
plan: 01
type: execute
wave: 1
depends_on: []
files_modified:
  - tests/test_smoke_e2e.py
  - tests/test_smoke_cleanup.py
  - .gsd/tdd-evidence/smoke-tab-close/t1-RED.txt
  - .gsd/tdd-evidence/smoke-tab-close/t1-GREEN.txt
autonomous: true
requirements: []
user_setup: []

estimate:
  tokens: 30000
  raw_tokens: 20000
  tasks: 2
  confidence: low

must_haves:
  truths:
    - "Smoke-test cleanup closes ONLY the smoke agent's herdr tab; the shared bridge workspace is never closed (issue #7 root cause: workspace close killed every agent tab)."
    - "The no-leftover assertion checks that the agent's TAB is gone (close payload closed:true + no tab labelled agent_name in the bridge workspace), never that the workspace disappeared."
    - "The cleanup path goes through the installed plugin primitive tools.close_session({agent_name, session_id}), which runs `herdr tab close <tab_id>` and never a workspace close."
    - "The misleading docstring at the old workspace-close helper is gone; the replacement documents the shared-workspace prohibition."
    - "Every agent-tab helper has a mocked, offline test — no live herdr workspace/tab operation is executed during this fix."
  artifacts:
    - "tests/test_smoke_e2e.py — tab-scoped cleanup helpers + corrected cleanup/finally blocks"
    - "tests/test_smoke_cleanup.py — focused offline behavioural tests (RED first)"
    - ".gsd/tdd-evidence/smoke-tab-close/t1-RED.txt — RED run proving the helpers do not exist yet"
    - ".gsd/tdd-evidence/smoke-tab-close/t1-GREEN.txt — GREEN run of the focused tests"
  key_links:
    - from: "tests/test_smoke_e2e.py"
      to: "plugin/tools.py"
      via: "tools.close_session(payload) — tab-scoped close (plugin/tools.py close_session ~L1346, _close_tab ~L1078)"
    - from: "tests/test_smoke_e2e.py"
      to: "herdr tab list --workspace <workspace_id>"
      via: "leftover verification reads result.tabs, never `herdr workspace list`"
---

<objective>
Replace the destructive workspace-close cleanup in the live smoke test with a tab-scoped close that can only remove the smoke agent's own herdr tab.

Purpose: `tests/test_smoke_e2e.py` closed the SHARED bridge workspace (`herdr workspace close <workspace_id>` at the old lines 66-70, called in the test body and again in `finally`). Every agent tab lives in that one workspace, so a smoke run killed every sibling agent and orphaned the smoke executor (issue #7). The plugin already ships the correct primitive: `tools.close_session` closes exactly one tab (`herdr tab close <tab_id>`) and its docstring states the shared bridge workspace is NEVER closed.

Output: corrected `tests/test_smoke_e2e.py` (tab-scoped helpers, tab-scoped leftover verification, corrected finally safety net, corrected docstring) plus `tests/test_smoke_cleanup.py` proving the contract offline (RED → GREEN), with TDD evidence committed.
</objective>

<execution_context>
@/root/.config/opencode/gsd-core/workflows/execute-plan.md
@/root/.config/opencode/gsd-core/templates/summary.md
</execution_context>

<context>
@.planning/STATE.md
@AGENTS.md
@tests/test_smoke_e2e.py
@plugin/tools.py

Source-of-truth notes (already read — do not re-read for these facts):
- `tests/test_smoke_e2e.py` L11-14 imports `tools` from `~/.hermes/plugins/hermes-opencode-bridge`; `tests/conftest.py` L5-11 puts the repo `plugin/` dir first on `sys.path`, so the repo copy is normally the cached module. Never assume which one won: patch the module object the smoke test itself imported (`from test_smoke_e2e import tools as smoke_tools`).
- `plugin/tools.py` L1346-1429 `close_session`: accepts `agent_name` and/or `session_id`; returns JSON `{status, closed, agent_name, session_id, tab_id, gc_closed, note}`; `closed:false` when no tab matches; opportunistic idle-tab GC; docstring: "The shared bridge workspace is NEVER closed by this tool."
- `plugin/tools.py` L1078-1085 `_close_tab` → `herdr tab close <tab_id>`.
- `plugin/tools.py` L1327-1334 `launch_session` OK payload carries `workspace_id`, `tab_id`, `session_id` — `workspace_id` is the SHARED bridge workspace (`bridge_workspace: true`).
- `plugin/tools.py` L313-321 `_herdr_result` → `subprocess.run(argv, capture_output=True, text=True, timeout=…)`, raises on non-zero rc / empty stdout, else parses the envelope and returns `result`. `_bridge_workspace_id` (L1003-1013) → `herdr workspace list`, label match (default `hermes-bridge`). `herdr tab list --workspace <id>` returns `result.tabs` entries with `tab_id` + `label`.

Baseline measured at HEAD (grounded, run before planning): `python3 -m pytest -q` → **324 passed, 16 skipped in 28.24s**.
</context>

<tasks>

<task type="auto" tdd="true">
  <name>Task 1: RED — write the offline tab-scoped cleanup contract test</name>
  <files>tests/test_smoke_cleanup.py, .gsd/tdd-evidence/smoke-tab-close/t1-RED.txt</files>
  <behavior>
    - Test A (behavioural, real close_session): with `smoke_tools.subprocess.run` replaced by a fake herdr CLI modelling the shared bridge workspace `w18` holding tabs `t-smoke` (label = smoke agent name) and `t-other` (label `other-agent`), calling `_close_agent_tab(agent_name, "sess-1")` returns `{status: ok, closed: true, tab_id: "t-smoke"}`, removes ONLY `t-smoke`, leaves `t-other` present, and records NO argv whose `argv[1:3] == ["workspace", "close"]` — the workspace list still reports `w18` (never closed).
    - Test B (leftover helper): `_agent_tab_present("w18", agent_name)` is True before the close and False after; `_agent_tab_present("w18", "other-agent")` stays True (a sibling tab is not mistaken for the smoke tab).
    - Test C (payload seam): with `smoke_tools.close_session` replaced by a recorder, `_close_agent_tab("hermes-smoke-1")` calls it exactly once with `{"agent_name": "hermes-smoke-1"}`; `_close_agent_tab("hermes-smoke-1", "sess-1")` calls it with `{"agent_name": "hermes-smoke-1", "session_id": "sess-1"}`.
    - RED expectation: the test file imports `_close_agent_tab` / `_agent_tab_present` from `tests/test_smoke_e2e.py`; at HEAD those helpers do not exist → collection/attribute error, recorded as the RED run.
  </behavior>
  <action>
    Create `tests/test_smoke_cleanup.py`. Import the helpers under test from the smoke module itself — insert the tests directory on `sys.path` (derived from `Path(__file__).resolve().parent`), then import `_agent_tab_present`, `_close_agent_tab` and `tools as smoke_tools` from the top-level module name `test_smoke_e2e` (it lives in `tests/` with no package `__init__.py`; pytest's prepend import mode makes it importable by that bare name). Never re-implement the plugin logic in the test: the assertions must exercise the real `close_session` in Test A and only stub the herdr CLI boundary (`subprocess.run`).

    Build one fake herdr CLI used by Test A/B: a mutable dict `state = {"workspaces": [{"workspace_id": "w18", "label": "hermes-bridge"}], "tabs": [{"tab_id": t-smoke, "label": <agent>}, {"tab_id": "t-other", "label": "other-agent"}]}` and a recorder list. The fake `run(argv, **kwargs)` returns a `FakeProcess` (`stdout` = JSON envelope `{"result": …}`, `returncode` 0) for: `workspace list` → `{"workspaces": state["workspaces"]}`; `tab list --workspace <id>` → `{"tabs": [t for t in state["tabs"] if the requested workspace id is w18]}`; `tab close <tab_id>` → drop that tab from `state["tabs"]` and return `{"tab": {"tab_id": …}}`; `agent list` → `{"agents": []}` (keeps the opportunistic idle-tab GC inert: no agent metadata ⇒ no session ⇒ no extra close). Append every argv to the recorder. Any unmodelled argv returns an explicit failure envelope so an unexpected CLI call surfaces as a test error, not a silent pass.

    Apply it with `monkeypatch.setattr(smoke_tools.subprocess, "run", fake_run)` — patch through `smoke_tools` so the module actually used by the smoke test is the one patched. For Test C, `monkeypatch.setattr(smoke_tools, "close_session", recorder)` where `recorder` records the single positional payload dict and returns `json.dumps({"status": "ok", "closed": True})`.

    Assertions must be behavioural, never a source-text scan: no grep of `test_smoke_e2e.py` content. The "workspace is never closed" clause is proven by (a) zero recorded argv with `argv[1:3] == ["workspace", "close"]` and (b) `state["workspaces"]` still containing `w18` after the close. The "only the smoke tab" clause is proven by `t-other` still present and by the close payload carrying `agent_name` (Test C), which is what scopes `close_session` to one tab label.

    Run `python3 -m pytest tests/test_smoke_cleanup.py -q 2>&1 | tail -20 | tee .gsd/tdd-evidence/smoke-tab-close/t1-RED.txt` (create the directory first). The run MUST fail for the right reason — the helpers are absent (`AttributeError` / import error on `_close_agent_tab`, `_agent_tab_present`), not a typo or fixture error. If it fails for any other reason, fix the test until the only failure is the missing helpers, then re-record.
  </action>
  <verify>
    <automated>python3 -m pytest tests/test_smoke_cleanup.py -q 2>&1 | tail -5; test -s .gsd/tdd-evidence/smoke-tab-close/t1-RED.txt</automated>
  </verify>
  <done>tests/test_smoke_cleanup.py exists with Tests A/B/C (offline, mocked herdr CLI, no live herdr call); the recorded RED run fails only because `_close_agent_tab` and `_agent_tab_present` do not exist yet; evidence file `.gsd/tdd-evidence/smoke-tab-close/t1-RED.txt` is non-empty. Committed with pathspecs `tests/test_smoke_cleanup.py .gsd/tdd-evidence/smoke-tab-close/t1-RED.txt` and message `test(261211-wtn): RED — tab-scoped smoke cleanup contract`.</done>
</task>

<task type="auto">
  <name>Task 2: GREEN — tab-scoped cleanup in tests/test_smoke_e2e.py</name>
  <files>tests/test_smoke_e2e.py, .gsd/tdd-evidence/smoke-tab-close/t1-GREEN.txt</files>
  <action>
    In `tests/test_smoke_e2e.py`, delete the two workspace-scoped helpers at the old L66-70 and L73-80 (the one whose wrong docstring claims `herdr agent terminate` does not exist and therefore closes the workspace, and its `herdr workspace list` leftover probe). Replace them, at the same location, with:

    `_close_agent_tab(agent_name, session_id=None) -> dict` — build the payload `{"agent_name": agent_name}` and add `"session_id"` only when a non-empty `session_id` was passed; call `tools.close_session(payload)` and return `json.loads(...)`. Docstring must state: closes ONLY the bridge tab whose label equals the agent name (via `herdr tab close`), the OpenCode session is untouched, and the shared `hermes-bridge` workspace is NEVER closed because sibling agents live in it — reference issue #7 (a workspace close killed every agent tab and orphaned the executor). Do not mention a workspace close as a fallback.

    `_agent_tab_present(workspace_id, agent_name, timeout=10.0) -> bool` — poll `subprocess.run(["herdr", "tab", "list", "--workspace", workspace_id], capture_output=True, text=True, timeout=30)` with a ~1s sleep until the deadline; parse `(json.loads(stdout).get("result") or {}).get("tabs")` and return True while any dict entry has `label == agent_name`. Fail loud: unparseable output, non-zero rc or exception ⇒ return True (assume leftover — the same direction the old probe took), and say so in the docstring. Never call `herdr workspace list` / `herdr workspace close`.

    Rewrite the test body cleanup block (old L141-144): rename the `workspace_closed` flag to `tab_closed` (declare it False at the top of the try, near `out`), then `close_result = _close_agent_tab(agent_name, session_id)`; assert `close_result.get("status") == "ok"`, assert `close_result.get("closed") is True`, and assert `not _agent_tab_present(workspace_id, agent_name)` with a message naming the agent and the bridge workspace. Set `tab_closed = True`. Keep the `workspace_id` capture/assertion from `launch_session` (it is the bridge workspace id and the tab-presence scope) — do NOT add any assertion about the workspace disappearing.

    Rewrite the `finally` safety net (old L145-153): when `tab_closed` is falsy, call `_close_agent_tab(agent_name, out.get("session_id") if isinstance(out, dict) else None)` inside try/except and pass — the `finally` must never raise and must never escalate to a workspace-scoped call. Add a comment stating the shared bridge workspace is intentionally left open.

    Update the module docstring/comments if they mention workspace cleanup. Leave the live-only skip guard (`HERMES_REAL_SMOKE`), the form flow and the assertions on launch/list/answer untouched.

    Then: `python3 -m pytest tests/test_smoke_cleanup.py -q 2>&1 | tail -20 | tee .gsd/tdd-evidence/smoke-tab-close/t1-GREEN.txt` (must pass), then the full suite `python3 -m pytest -q` (floor: passed ≥ 324, skipped exactly 16 — adding tests may only raise the passed count), then `python3 -m pytest tests/test_smoke_e2e.py -q -rs` (must report 1 skipped, 0 failures — do NOT run it live: never set `HERMES_REAL_SMOKE=1`, never call `herdr workspace/tab` for real, never call any `mcp__hermes_opencode_bridge__*` tool).
  </action>
  <verify>
    <automated>
set -e
python3 -m pytest tests/test_smoke_cleanup.py -q | tail -1
out=$(python3 -m pytest -q 2>&1 | tail -1); echo "$out"
p=$(echo "$out" | sed -nE 's/.* ([0-9]+) passed.*/\1/p')
s=$(echo "$out" | sed -nE 's/.* ([0-9]+) skipped.*/\1/p')
[ "$p" -gt 324 ]   # [HEAD=324 EXPECT>324] the new tests must raise the passing count above the HEAD floor
[ "$s" -eq 16 ]    # GUARD MUTATION: skip-floor — suite keeps exactly the 16 pre-existing opt-in/live skips; mutating any existing test to @pytest.mark.skip yields s=17 and fails this gate
! echo "$out" | grep -qE 'failed|error'
    </automated>
    <automated>python3 -m pytest tests/test_smoke_e2e.py -q -rs 2>&1 | tail -3</automated>
  </verify>
  <done>
    `tests/test_smoke_cleanup.py` is fully green; the full suite reports `passed > 324` with exactly `16 skipped` (HEAD baseline 324/16, gate `[HEAD=324 EXPECT>324]` passed and a skip-floor guard on the 16 skips); `tests/test_smoke_e2e.py` collects as 1 skipped with 0 failures; `tests/test_smoke_e2e.py` defines `_close_agent_tab` and `_agent_tab_present` and no longer defines any workspace-scoped close/probe helper (behavioural proof is Tests A/B/C, not a grep); `.gsd/tdd-evidence/smoke-tab-close/t1-GREEN.txt` is non-empty. Committed with pathspecs `tests/test_smoke_e2e.py .gsd/tdd-evidence/smoke-tab-close/t1-GREEN.txt` and message `fix(261211-wtn): close only the smoke agent tab, never the shared workspace (#7)`. No other file is committed: `.planning/config.json` stays dirty and untouched.
  </done>
</task>

</tasks>

<threat_model>
## Trust Boundaries

| Boundary | Description |
|----------|-------------|
| smoke test → herdr server | The test issues herdr CLI commands against the developer's live server; every command has real blast radius on sibling agents |
| test → plugin module | `tests/test_smoke_e2e.py` resolves `tools` from either the repo `plugin/` tree or the installed deployment (they differ today) — patching must target the module actually imported |

## STRIDE Threat Register

| Threat ID | Category | Component | Severity | Disposition | Mitigation Plan |
|-----------|----------|-----------|----------|-------------|-----------------|
| T-wtn-01 | Denial of service | shared `hermes-bridge` workspace (all agent tabs) | critical | mitigate | Cleanup is tab-scoped via `tools.close_session` (label == smoke agent name); every workspace-scoped herdr call is removed from the test; Test A asserts zero `herdr workspace close` argv and the workspace still listed after cleanup |
| T-wtn-02 | Tampering | sibling agent tabs (`other-agent`) | high | mitigate | Test A/B assert `t-other` is still present after the smoke tab close and that `_agent_tab_present` only matches the smoke agent's label |
| T-wtn-03 | Repudiation | leftover evidence of a failed cleanup | medium | mitigate | `finally` safety net re-attempts the tab close and never raises; `_agent_tab_present` fails loud (True) on unparseable output so a leftover is reported, never silently accepted |
| T-wtn-04 | Elevation of privilege | test monkeypatching the wrong `tools` module (installed vs repo) | medium | mitigate | Patch through the module object imported by the smoke test (`smoke_tools`), not a fresh import; no production code path changes |
| T-wtn-SC | Tampering | package installs | high | mitigate | No new dependency and no package-manager install in this plan (test-only change); a package install would be an out-of-scope deviation and halts execution |
</threat_model>

<verification>
Run from the checkout root (`/root/workspace/hermes-opencode-bridge-wt-phase13`, branch `gsd/phase-13-wake-classification`):

1. `python3 -m pytest tests/test_smoke_cleanup.py -q` → all tests pass.
2. `python3 -m pytest -q` → passed ≥ 324, skipped == 16 (baseline 324/16).
3. `python3 -m pytest tests/test_smoke_e2e.py -q -rs` → 1 skipped, 0 failed (offline only; live smoke already passed separately and must NOT be re-run).
4. `git status --porcelain` → only `tests/test_smoke_e2e.py`, `tests/test_smoke_cleanup.py`, `.gsd/tdd-evidence/smoke-tab-close/*` added/modified, plus the pre-existing `.planning/config.json` dirt (untouched).
5. Evidence present: `.gsd/tdd-evidence/smoke-tab-close/t1-RED.txt` and `t1-GREEN.txt`.
</verification>

<success_criteria>
- The smoke test can no longer close the shared bridge workspace under any path (success, assertion failure, exception, cleanup).
- Leftover verification is tab-scoped: `closed: true` from `close_session` plus no tab labelled `agent_name` in the bridge workspace — no assertion about workspace removal anywhere.
- The incorrect docstring is gone; the replacements document the shared-workspace prohibition and cite issue #7.
- Offline verification only: focused mocked tests green, full suite floor preserved (≥324 passed / 16 skipped), no live herdr operation executed.
- Two atomic commits (RED test, GREEN fix) with pathspecs limited to `tests/` and `.gsd/tdd-evidence/`; `.planning/config.json` untouched.
</success_criteria>

<output>
Create `.planning/quick/261211-wtn-fix-issue-7-smoke-test-cleanup-replace-w/261211-wtn-01-SUMMARY.md` when done.
</output>
