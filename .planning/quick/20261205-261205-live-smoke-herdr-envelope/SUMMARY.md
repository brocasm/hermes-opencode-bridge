---
phase: quick
plan: 261205
status: complete
completed: 2026-12-05
requirements: [TEST-01, TEST-02]
---

# Quick 261205 — Live smoke herdr envelope fix: SUMMARY

## One-liner

Fixed herdr 0.9.5 JSON-RPC envelope misparsing in `launch_session`, service
discovery via `~/.local/state/opencode/service.json`, and the live smoke flow
(bare TUI → `initial_prompt` → `question`-tool form → reply → workspace close);
live smoke now passes end-to-end (TEST-01 + TEST-02).

## What was wrong

1. **Envelope misparsing** (`tools.py::launch_session`): read top-level
   `ws.get("id")` → `"cli:workspace:create"` (the CLI command name) instead of
   `result.workspace.workspace_id` → `herdr tab create --workspace cli:...` →
   `workspace_not_found`. Same wrong pattern for tab/pane/agent ids.
2. **Service discovery**: default port 4096 unreachable; the authoritative
   state file `~/.local/state/opencode/service.json` (dynamic port + password)
   was not consulted.
3. **Smoke cleanup**: used nonexistent `herdr agent terminate`; cleanup is
   `herdr workspace close <workspace_id>`.
4. **`--prompt` through agent start args**: breaks herdr's readiness gate
   systematically ("timed out waiting for agent startup", agent never
   registered) — confirmed live twice by the user + independent probes.
5. **Session id timing**: `agent_session.value` is null on a pristine TUI and
   only populates AFTER the first prompt lands — polling without a prompt
   never finds a session.

## Fixes applied

### Plugin side (`~/.hermes/plugins/hermes-opencode-bridge/` — OUTSIDE the repo)

- **tools.py**: `_envelope_result`/`_herdr_result` parse `result.*` everywhere;
  workspace create → `result.workspace.workspace_id` / `result.tab.tab_id` /
  `result.root_pane.pane_id` (separate `tab create` step dropped — a fresh
  workspace already has 1 tab + 1 pane); pane list fallback →
  `result.panes[0].pane_id`; agent start → `result.agent.*`. New
  `initial_prompt` param: sent via `herdr agent prompt <name>` once
  interactive-ready (never through agent start args), THEN bounded polling of
  `herdr agent get <name>` for `result.agent.agent_session.value`. Returns
  `{status, agent_name, workspace_id, tab_id, pane_id, session_id,
  interactive_ready, agent_status, session_pending, note?}`. `delegate_new_session`
  switched from `agent_args=["--prompt", ...]` to `initial_prompt`.
- **config.py / client.py**: discovery order `HERMES_OPENCODE_PORT` env →
  `~/.local/state/opencode/service.json` url (wildcard `0.0.0.0` rewritten to
  `127.0.0.1`) → `~/.config/opencode/service.json` fallback (no port; 4096).
  Password from the same files; masked in every `__repr__`; never logged.
- **schemas.py**: `LAUNCH_SESSION_SCHEMA` gains `initial_prompt` (string,
  optional) and `cwd` (string, optional).

### Repo side (tests + planning)

- **tests/test_smoke_e2e.py**: bare TUI launch with `initial_prompt=FORM_PROMPT`
  (no `--prompt` in agent_args; nudge-retry fallback removed per instruction);
  TEST-01 session visible via `list_sessions`; TEST-02 pending form within a
  single **150s** window (model firstToken measured ~84s — heavy reasoning);
  answer mapping uses field **`key`** (not `id`) → value, picking
  `options[0].value` when present; cleanup `herdr workspace close` + no-leftover
  assertion + finally safety net.
- **tests/test_launch_session.py**: envelope-aware fake factory (`result.*`,
  `agent prompt` step, stateful `get_session` sequence); new tests:
  `test_bare_launch_returns_immediately` (no poll, `session_pending` + note),
  `test_initial_prompt_then_session` (prompt after start, never in start args,
  polled session), `test_initial_prompt_deadline_expires`,
  `test_initial_prompt_must_be_string`; happy-path/reachability tests updated
  (session carried by start response).
- **tests/test_client.py / tests/test_config.py**: discovery resolution order,
  wildcard rewrite, password precedence, repr masking.
- **tests/test_pilot_workflow.py**: delegate assertions switched to
  `initial_prompt` (no `--prompt` in agent args); opt-in live smoke now closes
  its workspace.
- **.planning/REQUIREMENTS.md**: TEST-01 / TEST-02 → Complete (checkboxes +
  traceability table).

## Empirical findings (herdr 0.9.5, live-probed 2026-12-05)

- Every herdr CLI response is an RPC envelope `{"id":"cli:<cmd>","result":{...},"type":...}`;
  resource ids live ONLY inside `result.*`.
- `herdr agent start ... -- --prompt "..."` → readiness gate times out
  systematically (60s and 120s tested); the TUI may keep booting anyway but
  the CLI call fails. **Bare TUI + `herdr agent prompt` is the reliable flow.**
- A pristine TUI has `agent_session: null` forever; the session id appears only
  after the first prompt is processed (`ses_...`, kind `id`, source
  `herdr:opencode`).
- opencode's **`question` tool is the pending-form mechanism**: the agent's
  tool call `question` (state `running`, input `questions[]`) creates the form
  that `list_pending_forms`/`answer_form` operate on.
- Form fields are keyed by **`key`** (e.g. `{'key': 'q0', 'options': [...]}`),
  not `id`; replies map `key → value`.
- Local model latency: assistant firstToken ~84s (34K cache reads) → the form
  can appear ~90s+ after the prompt; smoke window set to 150s.
- TUI cwd = herdr server cwd; `herdr workspace create --cwd` exists. **Added to
  `launch_session` as an optional `cwd` param** (validated: must be an existing
  directory) — the smoke test passes `cwd=tmp_path` so the agent works in a
  clean throwaway dir instead of inheriting the herdr server's project context
  (observed live: in the repo cwd the agent drifted into investigating the
  codebase instead of asking the question; clean cwd + prescriptive prompt is
  the reliable combination).

## Verification

- **Offline suite**: `python3 -m pytest -q` → **64 passed, 8 skipped** (final
  state incl. the two `cwd` tests; live opt-ins skipped; ≥59 required).
- **Live smoke**: `HERMES_REAL_SMOKE=1 HERDR_ENV=1 python3 -m pytest
  tests/test_smoke_e2e.py -v` → **PASSED twice** (113.32s by the parallel
  executor; 149.51s by Hermes) — full chain: launch → session_id resolved →
  TEST-01 (session listed via API) → TEST-02 (question-tool form detected,
  replied ok) → workspace closed → no leftover.
- **Form reply verified separately** on a live probe session: form detected
  (`frm_...`, question kind), reply POST accepted (`replied: true`).
- **No leftover workspaces**: `herdr workspace list` after the runs shows only
  the user's 8 real workspaces (no `hermes-smoke-*`/probe labels; probe
  workspaces wQ/wW closed by the executor that created them). One transient
  observation: a smoke workspace briefly reappeared in `workspace list` right
  after a verified close (herdr close race) and was gone seconds later — final
  state clean.

## Deviations from plan

1. **Smoke flow restructured** (plan task 3 anticipated this as "fallback if
   needed"): `--prompt` via agent_args is not merely suboptimal — it breaks
   herdr's readiness gate, so the smoke launches the bare TUI and delivers the
   prompt through `launch_session(initial_prompt=...)` / `herdr agent prompt`.
2. **`initial_prompt` param added to launch_session** (plan specified the
   `{status, agent_name, workspace_id, tab_id, pane_id, session_id}` return but
   assumed session polling right after start; live evidence showed the session
   only exists after the first prompt, so the poll is gated on prompt delivery).
   `delegate_new_session` updated to match (same root cause).
3. **Form wait extended 60s → 150s** after measuring the model's ~84s firstToken;
   nudge-retry fallback removed per explicit instruction (a second prompt would
   queue behind the blocked question tool).
4. **Answer mapping uses field `key`** (plan/Phase 3 research confirmed
   `Form.Field.key`; live-verified `{'key': 'q0', ...}`), picking
   `options[0].value` when the field offers options.
5. A **parallel executor session** was active on the same machine during this
   run (its live probes produced the `--prompt`/session-timing findings; its
   leftover probe workspaces wQ/wR were cleaned by that session, not here).

## Notes

- Plugin source lives only in `~/.hermes/plugins/hermes-opencode-bridge/`
  (untracked by the repo); this commit carries the repo-side half (tests +
  requirements + artifacts). Vendoring the plugin into the repo remains a
  separate, out-of-scope improvement.
- Committed on `main` per explicit user instruction (repo convention: prior
  quick/phase commits also landed on main).

## Addendum — parallel-executor outcome (final state)

This quick task was executed concurrently by two sessions (the Hermes pilot
that authored the bug report, and a GSD plan executor). The two work streams
converged on the same design and merged cleanly:

- **Shared**: envelope parsing helpers, `initial_prompt` flow, discovery
  resolution order, workspace-close cleanup, explicit question prompt, single
  long form window (no nudge retry — a second prompt would queue behind the
  blocked question tool).
- **Executor-only additions** (present in this final state): optional `cwd`
  param on `launch_session` (+ schema + 2 offline tests + smoke `cwd=tmp_path`),
  `config.resolve_service()` path-injection for testability, masked `repr()` on
  all config models, `note` field guidance on bare-TUI launches, and the
  REQUIREMENTS.md live-verification traceability refinement committed with this
  addendum.
- Final offline suite on the committed state: **64 passed / 8 skipped**.
- Plugin files (outside the repo) at final state: `tools.py`, `config.py`,
  `client.py`, `schemas.py`, `README.md` — all consistent with the committed
  tests.