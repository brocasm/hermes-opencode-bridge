# Phase 14: Read-Only Session Messages Tool - Context

**Gathered:** 2026-12-12
**Status:** Ready for planning

<domain>
## Phase Boundary

A discoverable, read-only bridge tool (`read_session_messages`, 12 → 13 registered tools) that lets the pilot retrieve OpenCode session messages on demand via exactly one `GET /session/{id}/message` per call — replacing throwaway digest scripts for hand-off. Gitea issue #10; requirements DOE-01..DOE-08 = AC1..AC8. Out of scope: abort/close/prompt/form/permission-reply operations (DOE-06, AF-5/AF-7), OpenCode REST changes, application code, e2e/CI changes, synthetic-idle inclusion flag (DOE-01 locks the parameter set), streaming/search/writing, merge/push/PR (PO-owned), gateway relay/queue.

</domain>

<spec_lock>
## Requirements (locked via SPEC.md)

**8 requirements are locked.** See `14-SPEC.md` for full requirements, boundaries, and acceptance criteria (ambiguity 0.125, gate ≤ 0.20 passed; committed `3d112ed`).

Downstream agents MUST read `14-SPEC.md` before planning or implementing. Requirements are not duplicated here.

**In scope (from SPEC.md):**
- The `read_session_messages` tool (handler + registration in `plugin/__init__.py`, 12 → 13 tools)
- Named offline tests for ordering, concatenation, `last_text_only`, tool parts, and errors
- `plugin/README.md`, `plugin/COVERAGE.md` and tool-catalog updates
- Reuse of the existing httpx client + runtime `service.json` Basic auth (FOUND-02/03 conventions)

**Out of scope (from SPEC.md):**
- abort/close/prompt/form/permission-reply operations — DOE-06 read-only guarantee; AF-5/AF-7 locked anti-features
- OpenCode REST changes, application code, e2e/CI changes — ROADMAP Phase 14 exclusion
- Synthetic-`idle` inclusion flag — DOE-01 locks the parameter set for this phase
- Message streaming/SSE, message search across sessions, message writing — not requested by issue #10
- merge/push/PR — PO-owned at pipeline end
- Gateway relay/queue changes — unrelated surface

</spec_lock>

<decisions>
## Implementation Decisions

All decisions below were resolved in a single autonomous pass (PO carte-blanche, auto-equivalent of `--auto`): the SPEC-locked requirements flow from `14-SPEC.md` without re-asking, and the five gray areas named by the PM (concatenation separator, handler form, default limits, `include_tool_parts`, synthetic-idle handling) plus two folded items (`full_text` semantics, structured-error/empty shape) were resolved against the locked sources + a codebase scout (no `.planning/codebase/` maps → grep fallback at HEAD). Every auto-selection is logged inline for auditability, mirroring the SPEC Interview Log.

### Text output & concatenation

- **D-01:** Multiple text parts of one message are concatenated in server order with a `"\n"` separator — the established `_extract_final_text` precedent (`plugin/tools.py:1536`). Parts themselves are returned VERBATIM (no strip, no normalization — this deliberately DIFFERS from the internal helper, which strips each part; the tool contract is NEG-2 code-point-exact). The held-out edge test from `14-SPEC.md` Edge Coverage (R3 encoding, backstop) pins the observed separator contract. — **Reversibility:** reversible — separator is pinned by a named test + docs; changing it later touches one test and the tool description, no consumer contract.
- **D-02:** `full_text` semantics (parameter locked by DOE-01 with default `true`; its behavior is NOT specified in SPEC.md — agent discretion, flagged for reviewer): `true` (default) → verbatim code points, no normalization; `false` → single-line-safe compact view (CR/LF and whitespace runs collapsed to single spaces), mirroring the wake-payload single-line convention. Truncation NEVER occurs in either mode (DOE-02/NEG-2). The tool description documents both modes; a held-out test pins both. NEG-2's code-point-equality assertion applies to the verbatim path (`full_text=true`, default).
- **D-03:** `last_text_only: true` selection: the newest ASSISTANT message containing ≥1 text part, searched in server order — NO `finish` gate (SPEC wording governs: "the newest assistant message containing text parts"; this differs from `_extract_final_text`, which requires truthy `finish` — the internal helper is NOT reused for selection, see D-04). The search skips synthetic `idle` entries and non-assistant types (user/tool-only entries never satisfy the target). Returns the AC2 field set `session_id`/`text`/`created`/`message_id`, text verbatim and untruncated (>1000 chars when applicable). No assistant text → structured empty result, never fabricated text (NEG-3).
- **D-04:** New handler `read_session_messages(params: dict | None = None, **kwargs) -> str` in `plugin/tools.py` (established tool-shell signature), registered via `ctx.register_tool` in `plugin/__init__.py` (12 → 13). The internal helpers `_extract_final_text` (:1514) / `_last_assistant_text` (:1540) and the watcher WAKE-12 enrichment are NOT refactored and NOT reused for selection/order — NEG-4 contract preservation. The new handler reuses the client and validators only; it implements the SPEC selection/order/shape independently.

### Handler form & fetch shape

- **D-05:** Fetch shape: exactly one `c.get(f"/session/{session_id}/message")` per tool call via `_client.build_client()` (runtime `service.json` Basic auth, FOUND-02/03) — no query parameters (matches the `_last_assistant_text` precedent; ordering is enforced client-side, see D-09), no polling, no retry, no second route (NEG-7; request-count assertion). The WAKE-12 `?order=desc` hint is a wake-path precedent only; the tool does not depend on server ordering.
- **D-06:** Strict shape gate: `_validate_session_id` (`^ses_[A-Za-z0-9_-]+$`, `plugin/tools.py:38`) runs BEFORE any URL interpolation — catalog tools receive arbitrary caller input. `_validate_generic_id` (:53) stays reserved for internal/server-returned ids (the `_last_assistant_text` docstring convention). Invalid shape → structured error with ZERO requests issued (AC5, T-10-17 convention).
- **D-07:** Error & empty-result shapes follow the existing `tools.py` convention `json.dumps({"status": "error", "detail": ...})` for: invalid-shape id, invalid params (non-integer/bool/string `limit`, `limit ≤ 0`, unknown `role`), and server 404/non-200. Structured empty results: full mode on an empty session → `{"status": "ok", "session_id": ..., "messages": [], "count": 0}` (AC3 "empty list"); `last_text_only` with no assistant text → `{"status": "empty", "session_id": ...}` — no fabricated `text`/`created`/`message_id` fields (NEG-3). Exact key sets are planner discretion within the AC2/AC3/NEG-3 bounds; named tests pin the observed contract.

### Default limits & filtering

- **D-08:** `limit`: default 5 (DOE-01 locked). Integer only — bool/float/string → structured error (SPEC precision edge); `≤ 0` → structured error (SPEC boundary edge); `limit` > available → returns all available (SPEC adjacency edge, no padding, no error). Slicing is CLIENT-SIDE after filtering — no server-side limit query parameter (single-GET constraint D-05; matches existing helper behavior of fetching the full list).
- **D-09:** `role` ∈ {assistant, user, all} (DOE-01 locked); default `"all"` (agent discretion — SPEC does not lock the default; full mode returns both roles newest-first). Invalid value → structured error (closed set, consistent with `limit` validation). `last_text_only` IGNORES `role` — DOE-02 always targets assistant text.
- **D-10:** Ordering contract: newest-first; equal timestamps → stable deterministic order by message id (AC3). The client-side stable sort IS the contract (server arrival order alone cannot guarantee id-stability); tie direction = message id descending, consistent with newest-first — planner may adjust the tie rule within named-test bounds.

### Tool parts (`include_tool_parts`)

- **D-11:** Default `false` → output carries NO tool entries (the `tool_parts` key is absent). `true` → additive per-message `tool_parts` list of `{"name", "status"}` objects, verbatim from the server (no normalization — SPEC R4 encoding edge), in server order within each message. A message with no tool parts → `"tool_parts": []` (SPEC R4 adjacency edge, no crash). Reasoning parts never surface as text (they are not text parts) and no parameter exposes reasoning content (DOE-01 locks the parameter set).

### Synthetic-idle handling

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

### Decision Log (auto-resolution — transparent deviation)

No interactive gray-area round was run: the PO granted carte blanche for a fully autonomous pipeline (spec → discuss → plan → execute → verify → PR, no merge), and the SPEC (committed `3d112ed`, ambiguity 0.125) locked the WHAT — this pass resolved only the HOW, per the PM directive ("discussion concentrée sur les décisions d'implémentation uniquement"). The five PM-named gray areas were auto-selected plus two folded items (`full_text` semantics — parameter locked by DOE-01 but behavior unspecified in SPEC; structured-error/empty shape — needed to make AC2/AC3/AC5 falsifiable). Todo cross-reference: 7 keyword matches (score 0.6) — ALL previously dispositioned in phases 9/10/13 (see 13-CONTEXT "Reviewed Todos"); none folded as new scope. A separate `DISCUSSION-LOG.md` was NOT written/committed: the PM's deliverable names `14-CONTEXT.md` only; the decision log is folded into this file (13-phase precedent). No `14-DISCUSS-CHECKPOINT.json` was written: single-pass auto resolution left nothing to resume.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Phase scope & requirements
- `.planning/phases/14-read-only-session-messages-tool/14-SPEC.md` — Locked requirements (MUST read before planning): DOE-01..DOE-08 = AC1..AC8, NEG-1..NEG-7, boundaries, constraints, Edge Coverage (17/21 resolved, 1 backstop, 3 unclassified flagged as planner assumptions), Prohibitions, ambiguity report
- `.planning/ROADMAP.md` § Phase 14 — goal, out-of-scope list (abort/close/prompt/form/permission-reply, OpenCode REST changes, application code, e2e/CI, merge)
- `.planning/REQUIREMENTS.md` § "Read-only session message retrieval (Phase 14, Gitea #10)" — DOE-01..DOE-08 rows
- `.planning/PROJECT.md` — transport/auth/testing constraints (herdr launch, HTTP pilot, runtime `service.json`, sequential delegation, real tests against local installation)
- Gitea issue #10 — `https://gitea.grevire.dev/Grevire/hermes-opencode-bridge/issues/10` — AC1..AC8 source (read-only session messages tool)

### Prior phase context (locked decisions — carried, not re-opened)
- `.planning/phases/13-wake-classification-correctness/13-CONTEXT.md` — D-05 message-route helper shape + reconciliation caveat (finish gate, `"\n"` join, `reversed()` iteration vs SPEC selection rules); D-01 shared-module precedent; D-07 suite floor + TDD evidence convention
- `.planning/phases/10-watch-lifecycle-ops/10-CONTEXT.md` — D-02 tool-count lock lineage (superseded to 13 by DOE-08 for this phase), `fake.posts == []` zero-POST test precedent (10-04), T-10-17 id-validation convention

### Current implementation (anchors — verified at HEAD 2026-12-12; cite, do NOT re-verify)
- `plugin/tools.py` — `_validate_session_id` :38 (strict `ses_` gate), `_validate_generic_id` :53 (generic guard), `_extract_final_text` :1514 (message shape docstring :1517-1520, `"\n"` join :1536, finish gate :1527), `_last_assistant_text` :1540 (single GET shape :1551), tool-shell signature pattern, `{"status": "error", "detail": ...}` convention
- `plugin/__init__.py` — `register(ctx)` with exactly 12 `ctx.register_tool` calls (baseline: `grep -v '^\s*#' plugin/__init__.py | grep -c 'ctx.register_tool('`)
- `plugin/watcher.py` — WAKE-12 enrichment (one GET `?order=desc`, synthetic `idle` skip, `reasoning` part skip, 600-code-point wake-only bound)
- `plugin/client.py` — `build_client()` runtime `service.json` auth (FOUND-02)
- `plugin/README.md` — tool-count line :7 ("12 tools"), suite baseline line :218 (stale "242 passed"), tool-count baseline check :223
- `plugin/COVERAGE.md` — living route ledger; message-route row currently INTEGRATE (watcher enrichment only)
- `tests/` — offline suite floor ≥ 286 passed / 16 skipped (phase-13 baseline + additions); `.gsd/tdd-evidence/` RED→GREEN pattern

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `_validate_session_id` (tools.py:38) — strict `^ses_[A-Za-z0-9_-]+$` shape gate for catalog-input ids (D-06; T-10-17 precedent)
- `_client.build_client()` (plugin/client.py) — httpx client with runtime `service.json` Basic auth (FOUND-02/03); the single-GET fetch goes through it
- `_extract_final_text` (tools.py:1514) — message-shape documentation (`{type, finish, content: [{type, text}, ...]}`, verified live) + the `"\n"` join precedent (D-01); its selection predicate is NOT reused (D-03/D-04)
- Tool-shell signature `def name(params: dict | None = None, **kwargs) -> str` returning a JSON string — the pattern every registered tool follows
- `fake.posts == []` zero-POST assertion precedent (10-04 sweep tests) — direct template for the DOE-06/NEG-1 request-log test
- `tests/` suite + `.gsd/tdd-evidence/` RED→GREEN evidence convention (10-09/10-11/13)

### Established Patterns
- Structured JSON tool results: `{"status": "error", "detail": ...}` for failures; additive keys for evolution; no fabricated fields on degradation (NEG-3)
- Validation before ANY REST path interpolation; module-local validators, no heavy inter-module imports (10-01)
- GET-only read surfaces asserted by request-log tests (10-04 sweep precedent); skip = failure enforced in acceptance gates
- README publishes the registered-tool count and is kept in sync across tracked + installed trees (10-08)

### Integration Points
- `plugin/__init__.py` `register(ctx)` — the 13th `ctx.register_tool` call (catalog exposure, DOE-01/AC1)
- `plugin/tools.py` — new `read_session_messages` handler beside the existing tool shells (D-04)
- `plugin/README.md` + `plugin/COVERAGE.md` — count 13 (both trees), tool docs, route-ledger row update (DOE-08/AC8)
- `tests/` — named tests for ordering, concatenation (held-out separator), `last_text_only`, tool parts, errors, zero-non-GET, request-count (AC1..AC7, NEG-1..NEG-7)

</code_context>

<specifics>
## Specific Ideas

- Held-out edge tests (from SPEC Edge Coverage): multi-text-part concatenation separator (D-01 pins `"\n"`); `full_text` both modes (D-02); >1000-char final assistant message returned code-point-exact (AC2/NEG-2).
- AC2 ordering trap (SPEC added edge): the session's last message need not be an assistant text message — the search must skip user/tool-only entries and synthetic `idle` rows, never blindly take the last message.
- README tool-count baseline check (both trees): `grep -v '^\s*#' plugin/__init__.py | grep -c 'ctx.register_tool('` must read 13 after registration.
- Suite floor command (project verbatim): `env -u PYTHONPATH .venv/bin/python -m pytest tests/ -x` with the Python 3.14.9 project venv (README line 218 ABI caveat).
- `oneshot_session` regression test must pass unchanged (AC7/NEG-4) — the new tool shares no mutable state with it.

</specifics>

<deferred>
## Deferred Ideas

- Synthetic-`idle` inclusion flag — blocked by the DOE-01 parameter lock; a future phase may revisit if issue #10 consumers ask for it.
- Message search across sessions / streaming / writing — not requested by issue #10 (SPEC out-of-scope).
- README suite-baseline line refresh (line 218 "242 passed" is stale vs the ≥286 phase-13 floor) — optional docs hygiene for the planner; DOE-08 mandates only the tool-count update.
- Generic tool dispatcher (todo) — separate Active requirement in PROJECT.md, no DOE mapping.

### Reviewed Todos (not folded)
All 7 `todo.match-phase 14` matches (score 0.6, keyword-based) were previously dispositioned in phases 9/10/13 (13-CONTEXT "Reviewed Todos") — none is new scope for this phase:
- "Prevent throwaway wrapper scripts; add generic tool dispatcher" — separate Active requirement (PROJECT.md); note the phase-14 Goal cites throwaway digest scripts as the MOTIVATION, but the dispatcher itself stays deferred.
- "Subscribe to OpenCode events with session watcher and wake-up on fire" — delivered in Phase 9 (WAKE-01/02/06).
- "Resume HERDR OpenCode session by session ID" — belongs to Phase 11 (RESUME-01/02).
- "watch_session: wake immediately when armed after session is already done/blocked" — delivered in Phase 9 (WAKE-03); stale-idle variant is WAKE-13, shipped.
- "Desktop watcher status view in plugin" — deferred PO Q2 (10-CONTEXT).
- "Bridge has no way to answer a permission prompt (only forms)" — delivered in Phase 10 (GATE-01); permission reply is explicitly OUT of this phase's read-only surface.
- "watch_session spawns an untracked waiter, so no wake ever fires" — delivered in Phase 10 (WAKE-07/08).

</deferred>

---

*Phase: 14-Read-Only Session Messages Tool*
*Context gathered: 2026-12-12*
