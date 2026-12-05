---
phase: quick
plan: 261205
type: execute
wave: 1
depends_on: []
autonomous: true
requirements: [TEST-01, TEST-02]
user_setup: []
---

<objective>
Fix the herdr JSON-RPC envelope misparsing found during the Phase 8 live smoke (TEST-02), per the fully-diagnosed bug report at .planning/bugs/2026-12-05-live-smoke-herdr-envelope.md.

Source of truth: read the bug report first — it contains empirically-confirmed response shapes for herdr 0.9.5 and the required fixes.
</objective>

<required_reading>
- .planning/bugs/2026-12-05-live-smoke-herdr-envelope.md (diagnosis + fixes + acceptance criteria)
- ~/.hermes/plugins/hermes-opencode-bridge/tools.py (launch_session, L249-313)
- ~/.hermes/plugins/hermes-opencode-bridge/config.py + client.py (service discovery)
- tests/test_smoke_e2e.py (cleanup at L72)
</required_reading>

<tasks>
<task type="auto">
  <name>Fix launch_session envelope parsing (tools.py)</name>
  <files>~/.hermes/plugins/hermes-opencode-bridge/tools.py</files>
  <action>Parse the RPC envelope everywhere: herdr returns {"id":"cli:<cmd>","result":{...},"type":...}. Read ids from result.* only: workspace create → result.workspace.workspace_id / result.tab.tab_id / result.root_pane.pane_id (a fresh workspace already has 1 tab + 1 pane — DROP the separate `tab create` step). pane list → result.panes[0].pane_id. agent start → result.agent.{name,pane_id,interactive_ready,...}. The response does NOT contain the OpenCode session id (agent_session is null right after start): poll `herdr agent get <name>` until result.agent.agent_session.value is non-null; that ses_... value is the session_id required by list_pending_forms/answer_form. Return {status, agent_name, workspace_id, tab_id, pane_id, session_id}.</action>
  <verify>python -m pytest tests/ -q stays green; herdr agent get probe returns agent_session.value once ready.</verify>
  <done>launch_session returns real resource ids + polled session_id; no top-level "cli:*" ids leak into subsequent CLI calls.</done>
</task>
<task type="auto">
  <name>Fix service discovery (config.py / client.py)</name>
  <files>~/.hermes/plugins/hermes-opencode-bridge/config.py, ~/.hermes/plugins/hermes-opencode-bridge/client.py</files>
  <action>Resolution order: HERMES_OPENCODE_PORT env → url from ~/.local/state/opencode/service.json ({id,version,url,pid,password}; rewrite 0.0.0.0 → 127.0.0.1) with password from the same file → fall back to ~/.config/opencode/service.json (hostname/password/env only, no port). NEVER log or echo the password. Default 4096 is unreachable on this install.</action>
  <verify>Offline config test: env override wins; state-file url parsed (0.0.0.0 rewritten); password never printed.</verify>
  <done>Discovery resolves the live dynamic port from ~/.local/state/opencode/service.json.</done>
</task>
<task type="auto">
  <name>Fix smoke cleanup + form expectation (tests/test_smoke_e2e.py)</name>
  <files>tests/test_smoke_e2e.py</files>
  <action>`herdr agent terminate` does not exist (agent subcommands: list, get, read, send-keys, prompt, rename, focus, wait, attach, start, explain). Use `herdr workspace close <workspace_id>` from the launch output for cleanup. Form expectation: verify opencode --prompt (via agent_args after --) keeps the TUI alive and produces a pending form within 60s; fallback if --prompt does not behave that way: start the TUI bare, then `herdr agent prompt <name> "Ask the user a single question via a pending form."` once interactive_ready is true. Never leave leftover herdr workspaces.</action>
  <verify>Live smoke: HERMES_REAL_SMOKE=1 HERDR_ENV=1 python -m pytest tests/test_smoke_e2e.py -v → passes; herdr workspace list shows no leftovers.</verify>
  <done>Smoke cleanup uses workspace close; form detect+reply exercised end-to-end (TEST-02) or a documented skip if live env absent.</done>
</task>
<task type="auto">
  <name>Offline suite + traceability + commit</name>
  <files>tests/, .planning/REQUIREMENTS.md</files>
  <action>Run python -m pytest -q (must stay green: 44+ passed, skips for live opt-in). Update .planning/REQUIREMENTS.md traceability for TEST-01 (launch + list verified live) and TEST-02 (form detect + reply verified live). Commit plugin-side fixes (plugin lives outside repo — note in commit message) and repo-side changes (tests + REQUIREMENTS.md + quick artifacts) atomically.</action>
  <verify>python -m pytest -q green; git status clean; REQUIREMENTS.md shows TEST-01/TEST-02 verified.</verify>
  <done>Offline suite green, traceability updated, everything committed.</done>
</task>
</tasks>

<constraints>
- Do NOT modify the model configuration or GSD config (.planning/config.json model keys).
- Plugin source lives only in ~/.hermes/plugins/hermes-opencode-bridge/ (repo tracks tests + planning only) — apply fixes there.
- NEVER log or echo the service.json password.
- Acceptance criteria: offline suite green (44+ passed), live smoke passes covering TEST-01 + TEST-02, no leftover herdr workspaces, REQUIREMENTS.md traceability updated, committed.
</constraints>

<success_criteria>
- Offline suite stays green
- Live smoke passes (TEST-01 + TEST-02)
- No leftover herdr workspaces
- REQUIREMENTS.md traceability updated and committed
</success_criteria>

<output>
Write .planning/quick/20261205-261205-live-smoke-herdr-envelope/SUMMARY.md when done.
</output>
