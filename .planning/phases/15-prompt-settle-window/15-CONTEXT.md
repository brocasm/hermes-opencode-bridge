# Phase 15: Prompt Settle Window - Context

**Gathered:** 2026-12-15
**Status:** Ready for planning

<domain>
## Phase Boundary

Restore `prompt_session` into repo source (the tool exists ONLY in the installed tree — repo-vs-installed drift, Pitfall 9 — and was never committed on any branch) and add a bounded settle window so the tool returns only after the dispatch is observable via `herdr agent get` `state_change_seq`. Gitea issue #15; requirements WAKE-14..19. Out of scope: api-mode settle, blanket sleep, fire-and-forget removal, gate auto-answer, launch_session/watch_session/answer_form contract changes, merge/push/PR (PO-owned).

</domain>

<spec_lock>
## Requirements (locked via SPEC.md)

**6 requirements are locked.** See `15-SPEC.md` for full requirements, boundaries, and acceptance criteria (ambiguity 0.13, gate ≤ 0.20 passed; committed `5a870c6`).

Downstream agents MUST read `15-SPEC.md` before planning or implementing. Requirements are not duplicated here.

**In scope (from SPEC.md):**
- Restore `prompt_session` into repo source (`plugin/tools.py`, `plugin/schemas.py`, `plugin/__init__.py`) from the installed tree as a first commit
- Add bounded settle window (poll `state_change_seq` until exceeds before or timeout)
- Add response fields: `state_change_seq_after`, `agent_status`, `settled`, `reason` (on timeout)
- Add best-effort fresh child enumeration via `GET /session` scan
- Add `settle_timeout_ms` caller parameter (default 3000, validated)
- Document in `plugin/README.md`

**Out of scope (from SPEC.md):**
- Changing `launch_session`, `watch_session`, `answer_form` contracts — established (Phase 13/14), issue #15 explicitly excludes them
- REST `api` mode settle window — issue #15 scope is herdr mode only
- Blanket unconditional sleep (8-10s) — issue #15 non-goal
- Fire-and-forget removal — tool still returns before task completion
- Auto-answering permission gates — AF-7 exclusion
- PM-side code; Voicerouter `.planning/` artifacts
- merge/push/PR — PO-owned at pipeline end

</spec_lock>

<decisions>
## Implementation Decisions

Resolved in a single autonomous pass (PO carte-blanche, auto-equivalent of `--auto`): the SPEC-locked requirements flow from `15-SPEC.md` without re-asking; the four gray areas named by the PO (settle default bound, opt-in parameter name, response fields, timeout semantics) were pre-decided in the dispatch directive and grounded against the locked sources + a codebase scout (no `.planning/codebase/` maps → grep fallback at HEAD `5a870c6`).

### Restoration (drift remediation)

- **D-01:** Two-commit restoration: commit 1 ports `prompt_session` VERBATIM from the installed tree (`/root/.hermes/plugins/hermes-opencode-bridge/tools.py` ~L1349-1429, `schemas.py` PROMPT_SESSION_SCHEMA ~L91-100, `__init__.py` registration) into repo source — no behavior change, tests only assert the existing contract; commit 2 adds the settle window on top. This keeps the drift remediation auditable and separates "restore" from "improve" (repo→installed sync precedent, Pitfall 9 remediation). — **Reversibility:** reversible — ported code is a pure addition; reverting commit 2 restores the installed contract exactly.

### Settle bound & parameter

- **D-02:** Default settle bound = **3000 ms** (issue constraint "default ≤3s"); caller opt-in parameter **`settle_timeout_ms`** (integer ms, validated: bool rejected, must be positive int, `1 ≤ settle_timeout_ms`; invalid → structured error BEFORE any herdr call — Phase 14 IN-01 bool-first validation discipline). Poll interval fixed at 250 ms (planner may adjust within ≤500 ms; the bound is what is contractual). No persistent config, no env var — per-call parameter only (D-02 precedent from Phase 14/10: no persistent knobs). — **Reversibility:** reversible — parameter default is one constant; changing it later touches one line + schema description.

### Response fields

- **D-03:** Response contract (herdr mode, success path): `{status: "ok", sent: true, agent_name, session_id, mode: "herdr", state_change_seq_before, state_change_seq_after, agent_status, settled, child_enumeration?, fresh_children?, note}`. `settled: true` only when `state_change_seq_after > state_change_seq_before` observed within the window; `state_change_seq_after` is the LAST observed seq (even on timeout). `agent_status` is the observed status string from the last `herdr agent get`. Existing installed fields (`status`, `sent`, `agent_name`, `session_id`, `state_change_seq_before`, `mode`, `note`) are preserved — additive evolution only.
- **D-04:** Timeout path: same payload shape with `settled: false` and `reason: "settle_timeout"`. `herdr agent get` failure during polling is treated as the timeout path (never raises) — SPEC edge unclassified-2 resolution. The `note` field explains the residual race: a child may still appear after the window; callers must re-enumerate before re-prompting.

### Child enumeration (WAKE-16)

- **D-05:** One `GET /session` scan (via `_client.build_client()`, FOUND-02/03 runtime service.json auth) resolves the parent's descendant closure by `parentID` match; fresh children (`outcome` falsy, `parentID` == target session id) are returned as `fresh_children: [{id, agent, title}]` (newest `created` first; single child still an array — simpler contract, planner may pin either shape with a named test). Scan failure or zero fresh children → `child_enumeration: "inconclusive"` (never "no delegation", never an error). The scan is OUTSIDE the settle loop (once, after settle resolves) — keeps the polling loop strictly `herdr agent get` only.
- **D-06:** Do NOT import `plugin/watcher.py` into the tool path (Phase 13 D-01 precedent: watcher is a CLI module with `__main__` dispatch; importing it drags CLI surface into tools). Either a small pure helper in `tools.py` or a shared pure module (e.g. extend `plugin/session_state.py`) — planner discretion within the D-05 bounds. The WAKE-10 `resolve_tree` closure algorithm is the reference implementation; a simplified single-level `parentID` match suffices for issue #15 (children of the prompted session, not the full closure) — planner picks, named test pins whatever ships.

### Read-only guarantee (WAKE-18)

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

### Decision Log (auto-resolution — transparent deviation)

No interactive gray-area round was run: the PO granted carte blanche for a fully autonomous pipeline (spec → discuss → plan → execute → verify/review/security, no merge), and the dispatch directive pre-decided the four gray areas (settle default bound, opt-in parameter name, response fields, timeout semantics). Todo cross-reference not run (no todo infrastructure matches this scope in this worktree). A separate `DISCUSSION-LOG.md` was NOT written/committed: the phase-14 precedent folds the decision log into this file. No `15-DISCUSS-CHECKPOINT.json` was written: single-pass auto resolution left nothing to resume.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Phase scope & requirements
- `.planning/phases/15-prompt-settle-window/15-SPEC.md` — Locked requirements (MUST read before planning): WAKE-14..19, boundaries, constraints, Edge Coverage (9/9 resolved), Prohibitions (7/7 resolved), ambiguity 0.13
- `.planning/ROADMAP.md` § Phase 15 — goal, success criteria 1:1 with WAKE-14..19, out-of-scope list
- `.planning/REQUIREMENTS.md` § "Prompt settle window (Phase 15, Gitea #15)" — WAKE-14..19 rows + traceability
- `.planning/PROJECT.md` — transport/auth/testing constraints (herdr launch, HTTP pilot, runtime `service.json`, sequential delegation)
- Gitea issue #15 — `https://gitea.grevire.dev/Grevire/hermes-opencode-bridge/issues/15` — AC source (read-only tool body: fire-and-forget race, bounded settle window, constraints ≤3s)

### Prior phase context (locked decisions — carried, not re-opened)
- `.planning/phases/14-read-only-session-messages-tool/14-CONTEXT.md` — D-07 structured-error/empty shapes; IN-01 bool-first validation discipline; tool-count convention; suite-floor ratchet
- `.planning/phases/13-wake-classification-correctness/13-CONTEXT.md` — D-01 shared-module precedent (no watcher import into tools); D-05/D-06 enrichment best-effort = omission never fabrication
- `.planning/research/PITFALLS.md` Pitfall 9 — repo-vs-installed drift; remediation = re-sync repo→installed, `diff -r` clean, reload, tool-count verify

### Current implementation (anchors — verified at HEAD 5a870c6; cite, do NOT re-verify)
- `plugin/tools.py` — `_herdr_result` (herdr RPC envelope), `_herdr_reachable`, `_session_id_from_agent`, `_AGENT_NAME_RE`, `_validate_session_id`, `_validate_generic_id`, tool-shell signature, `{"status": "error", "detail": ...}` convention, launch_session herdr-mode polling precedent (L1277-1328)
- `plugin/__init__.py` — exactly 13 `ctx.register_tool` calls (baseline; → 14 after this phase)
- `plugin/watcher.py` — WAKE-10 `resolve_tree`/`_resolve_tree_members` (L892) + `_active_children` (L951): reference closure algorithm (do NOT import — D-06)
- `plugin/client.py` — `build_client()` runtime `service.json` Basic auth (FOUND-02/03)
- Installed tree `/root/.hermes/plugins/hermes-opencode-bridge/tools.py` L1349-1429 — the `prompt_session` source of the port (D-01); `schemas.py` L91-100 — PROMPT_SESSION_SCHEMA
- `tests/` — offline suite floor 373 passed / 16 skipped (baseline 2026-12-15, `/usr/bin/python3 -m pytest -q`); `.gsd/tdd-evidence/` RED→GREEN pattern

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `_herdr_result(argv, timeout)` (tools.py) — herdr RPC envelope parser; the settle loop's only poll primitive
- `_session_id_from_agent(agent)` (tools.py) — `agent_session.value` extraction for session→agent resolution
- `_AGENT_NAME_RE` + `_validate_session_id` — input validation gates (run BEFORE any herdr/REST call)
- `_client.build_client()` — httpx client with runtime service.json auth; the child-scan GET goes through it
- launch_session herdr-mode readiness poll (tools.py L1277-1328) — the established "poll herdr agent get with deadline" pattern (2s sleep, deadline loop) — the settle loop mirrors it at 250ms/3s scale
- `fake.posts == []` zero-write assertion precedent (10-04 sweep tests) — template for the WAKE-18 read-only test

### Established Patterns
- Tool-shell signature `def name(params: dict | None = None, **kwargs) -> str` returning JSON
- Structured errors `{"status": "error", "detail": ...}`; additive response evolution; degradation = omission/inconclusive, never fabrication (Phase 13 D-06)
- Validation before ANY external call (herdr or REST); bool-first int validation (Phase 14 IN-01)
- README publishes registered-tool count in BOTH tracked and installed trees

### Integration Points
- `plugin/__init__.py` `register(ctx)` — the 14th `ctx.register_tool` call (prompt_session, placed after watch_session per the installed-tree layout)
- `plugin/tools.py` — restored `prompt_session` handler + settle helper beside launch_session
- `plugin/schemas.py` — PROMPT_SESSION_SCHEMA ported + `settle_timeout_ms` property added
- `plugin/README.md` — prompt_session section (settle window, residual race, parameter) + tool count 14
- `tests/test_prompt_session.py` — new named test file (recommended): settle success, timeout, validation, read-only log, child enumeration inconclusive

</code_context>

<specifics>
## Specific Ideas

- Residual race documentation (WAKE-19 AC6): the `note` field must state that a child may still appear after the window and callers must re-enumerate before re-prompting — this is the durable lesson from the 2026-12-13 Voicerouter duplicate-prompt incident (issue #15 Source section).
- Held-out edge tests (from SPEC Edge Coverage): seq==before (adjacency) → not settled; herdr get failure mid-poll → timeout path; scan failure → inconclusive; `settle_timeout_ms: 0` → validation error before any herdr call.
- Suite floor command (this worktree): `/usr/bin/python3 -m pytest -q` — baseline 373 passed / 16 skipped; final must be ≥ 373 + new tests (ratchet).
- Tool-count baseline check: `grep -v '^\s*#' plugin/__init__.py | grep -c 'ctx.register_tool('` must read 14 after registration.

</specifics>

<deferred>
## Deferred Ideas

- api-mode settle window for `prompt_session` — issue #15 scope is herdr mode only; a future phase may extend if the API resume bug (#6573-adjacent) is proven fixed.
- Full descendant closure enumeration (WAKE-10-style tree) for the child scan — issue #15 needs single-level children; closure is watcher territory.
- Installed-tree sync + `hermes gateway restart` — deployment human item (E-30 lineage); this phase lands repo-side only, the sync is PO/deploy-owned.

None — discussion stayed within phase scope.

</deferred>

---

*Phase: 15-prompt-settle-window*
*Context gathered: 2026-12-15*