# Phase 13: Wake Classification Correctness - Context

**Gathered:** 2026-12-11
**Status:** Ready for planning

<domain>
## Phase Boundary

Wake classification correctness for the Hermes↔OpenCode bridge: a `done` wake must mean the supervised work is actually finished. An idle parent with active children is reported as **parent-supervising** with bounded delegation context and a `next_action` that forbids re-prompting/re-arming the parent; a stale pre-re-prompt `idle` can no longer be mistaken for completion — both terminal classifiers require `time.idle > time.busy`. Depends on v1.1 Phases 9–10 (WAKE-06 payload contract, WAKE-10 tree resolution). Mode: mvp. Requirements: WAKE-12 (Gitea #9) + WAKE-13 (Gitea #5 comment 4517). Out of scope: gateway relay/queue, MQTT, new tools, new exit codes, OpenCode core changes, merge/push, deployment (Phase-12 E-30), RESUME (Ph 11), TEST-03 (Ph 12).

</domain>

<spec_lock>
## Requirements (locked via SPEC.md)

**7 requirements are locked.** See `13-SPEC.md` for full requirements, boundaries, and acceptance criteria (ambiguity 0.06, gate passed on locked sources).

Downstream agents MUST read `13-SPEC.md` before planning or implementing. Requirements are not duplicated here.

**In scope (from SPEC.md):**
- Parent-supervising classification at BOTH arm-time and event-driven done detection (WAKE-12)
- Additive wake fields: active child ids/agents in `tree`; `parent_last_message` + `parent_last_message_id` (bounded ≤ 600 chars, single-line-safe)
- Unified terminal predicate `time.idle > time.busy` (+ terminal `outcome` where available) in `_session_done` AND `_api_session_status` (WAKE-13)
- Named regression tests for both fixes (issue #9 AC1–AC7 offline halves; issue #5 comment 4517 regression)
- Doc updates: `plugin/README.md`, `plugin/COVERAGE.md`, `gsd-opencode-pilot` wake contract, `.planning/REQUIREMENTS.md` rows

**Out of scope (from SPEC.md):**
- Gateway relay/queue, MQTT — withdrawn v1.1 anti-features
- New tools — registered tool count locked at 12 (D-02 one-way lock, phase-10)
- New exit codes — exit contract locked at 0/2/3 (WAKE-02)
- Resident daemon watchers — AF-1 locked (wake = process exit); classification only
- Auto-answering forms or the parent — AF-7 locked; parent-supervising `next_action` forbids re-prompting
- OpenCode core / upstream changes — plugin-side fix only (issue #9 DoR)
- Deployment (installed-tree sync + `hermes gateway restart`) — Phase-12/TEST-03 human item E-30; live samples of AC1/AC3 gated behind it
- Issue #8 live gate re-observation and E-27/E-29 live re-observation — deployment-gated human items (triage), not this phase's code scope
- RESUME-01/RESUME-02 (Phase 11) and TEST-03 (Phase 12) — different phases
- Merge/push — work stays on branch `gsd/phase-13-wake-classification`

</spec_lock>

<decisions>
## Implementation Decisions

### Terminal predicate unity (WAKE-13)
- **D-01:** The unified terminal predicate (`time.idle > time.busy` strict + terminal `outcome` where available) lives in **one pure stdlib-only shared module** (e.g. `plugin/session_state.py`) imported by BOTH `plugin/watcher.py::_session_done` (:873, predicate :878) and `plugin/tools.py::_api_session_status` (:926) — following the established `plugin/client.py` sharing precedent (both modules already import `client` via the package-or-script fallback, `tools.py:16/19`, `watcher.py:55/57`). Rejected: (a) duplicating the predicate at both sites — that duplication IS the WAKE-13 bug shape and the SPEC forbids divergence; (b) `tools.py` importing `watcher.py` — watcher is a CLI module with side-effectful `__main__` entry dispatch (10-11 argv repair); importing it for a pure predicate drags CLI surface into the tool path and breaks the 10-01 module-local precedent. The predicate stays pure over the session dict fields both call sites already hold (`time`, `outcome` from `GET /session` rows) — no new route, no new fetch for WAKE-13. — **Reversibility:** reversible — pure function, no published contract; relocating later touches only import lines.
- **D-02:** Semantics are SPEC-locked (W13-1: strict `>`; `idle == busy` never done; idle predating latest busy never done; never-ran session never done) — cite `13-SPEC.md`, do not re-decide.

### Parent-supervising classification (WAKE-12)
- **D-03:** Classification is evaluated at BOTH locked sites — arm-time `already in target state` (`watcher.py:2184/2201`) and event-driven done detection (`_check_api` :1379 → `_session_done` :873) — consuming the EXISTING WAKE-10 resolution (`resolve_tree` :609 / `_resolve_tree_members` :765 / `_refresh_tree_members` :781). Never `/session/{id}/children` (404 on installed service, AC4); never `GET /session/status` (400 here — per-session rows from `GET /session` carry `time`, `outcome`, `parentID`). No second tree mechanism: active-child data rides the existing additive `tree` member via `_attach_tree` (:824/:835, `tree` last per phase-10 10-03).
- **D-04:** The parent-supervising signal is strictly additive within the WAKE-06 contract: active child ids/agents ride inside the existing `tree` member; `next_action` remains a plugin-authored constant map (09 D-03/T-9-02 — server text never steers) explicitly forbidding re-prompt + re-arm. The exact representation (new additive status value vs additive flag under `done`; exit code within {0,2,3}) is **planner discretion**, bounded by: AC1 observable contract, AC3 byte-compat at zero active children, AC6 single-line JSON under `concise`, no new exit code, and the nearest precedent — `stale` joined as an additive status on exit 2 (10-05 D-08). — **Reversibility:** reversible — internal representation; bounded by ACs, no consumer contract beyond the additive tail.

### Enrichment (R2 / AC2 / AC5)
- **D-05:** `parent_last_message` + `parent_last_message_id` reuse the existing message-route helper SHAPE already shipped in `tools.py` (`_extract_final_text` :1507, `_last_assistant_text` :1533 — `GET /session/{id}/message`, newest-first `data`, text under `content[]`, `_validate_generic_id` before path interpolation) with SPEC bounds enforced: skip synthetic `type: idle` entries and `type: reasoning` parts; newest assistant `type:text` parts; ≤ 600 characters measured in code points; CR/LF stripped. ROADMAP SC2 pins `?order=desc`. **Caveat for the planner:** the existing helper requires truthy `finish`, joins text parts with `"\n"`, and iterates `reversed(messages)` — reconcile its selection/order against the locked newest-first route shape and the SPEC's newest-assistant rule (SPEC governs); raw newlines must never ride into single-line JSON. Because the wake is built in `watcher.py`, the helper must be reachable from the watcher path (shared module or port — planner discretion within bounds).
- **D-06:** Enrichment failure is omission, never fabrication (AC5): any API failure / missing text / interruption → fields omitted, wake still emitted exactly once (WAKE-02), same exit code. Enrichment is best-effort and must never be able to fail the wake.

### Contract & verification preservation (AC6 / AC7 / 10-D)
- **D-07:** Suite floor ≥ 286 passed / 16 skipped plus new named tests; no existing passing test deleted, xfailed, or skipped to reach the floor (AC6). TDD discipline per the 10-09/10-11 precedent: RED→GREEN commits per task, evidence under `.gsd/tdd-evidence/13-NN/`. Test placement follows existing files (`tests/test_watcher.py`, `tests/test_tree_watch.py`) or new named files — planner discretion; floor preservation is the constraint.
- **D-08:** No duplicate wake when a `--tree` watch is already armed (AC7, phase-10 criterion 10-D: two watches never cover the same surface) — classification changes extend the existing single watch path; they never add a second wake surface or a second process.

### Docs & deployment gates (AC8 / checkpoint classification)
- **D-09:** Four doc targets (AC8): `plugin/README.md` (wake contract + arm-time rule, line 162), `plugin/COVERAGE.md` (living route ledger — confirm/add the message-route row), the `gsd-opencode-pilot` skill at `/root/.hermes/profiles/gsd-pm/skills/gsd/gsd-opencode-pilot` (OUTSIDE the repo — deliverable but not a repo commit), and `.planning/REQUIREMENTS.md` WAKE-12/13 rows as delivered.
- **D-10 (checkpoint & gate classification):** The OFFLINE criteria are this phase's gate (AC1..AC8 offline halves + W13-1..W13-3 + suite floor). Live samples of AC1/AC3 are gated behind the Phase-12 human item E-30 (installed-tree sync + `hermes gateway restart` from a shell OUTSIDE the gateway process) — never claim live verification before reload. Issue #8 / E-27/E-29 live re-observations are deployment-gated human items, not phase-13 code scope (SPEC out-of-scope + triage `036d7b2`).
- **D-11:** Branch/worktree lock — all work stays on `gsd/phase-13-wake-classification`; no checkout/switch/merge/push (session constraint + ROADMAP out-of-scope).

### Carried locks (cite — do NOT re-decide)
- Tool count 12 (D-02 one-way lock, phase-10); exit codes {0,2,3} (WAKE-02); no resident daemon (AF-1); no auto-answering forms/parent (AF-7); ten essentials-first payload keys + additive tail with `tree` last (WAKE-06 / 10-03); `rearm`/`next_action` plugin-authored constants (09 D-03); wake = process exit via gateway notify-on-complete; real tests against the actual local installation + runtime `service.json` auth (PROJECT constraints, FOUND-02).

### the agent's Discretion
- Predicate module name/location within the D-01 shared-module decision.
- Exact additive field names beyond the SPEC-named vocabulary (`parent_last_message`, `parent_last_message_id`, `tree` children) and the parent-supervising representation within D-04 bounds.
- Enrichment helper mechanics (share vs port) within D-05/D-06 bounds.
- Child ordering within `tree` — membership and count are contractual (AC1); order is not (edge dismissed in SPEC).
- Test file naming/placement within floor preservation (D-07).

### Rejected options & trade-offs
| Option | Why rejected |
|---|---|
| `/session/{id}/children` route | 404 on installed service; WAKE-10 parentID scan is the mechanism (AC4) |
| `GET /session/status` | 400 on this service; per-session rows from `GET /session` carry `time`/`outcome`/`parentID` |
| Two independent predicate patches (watcher + tools) | Triage `036d7b2`: they would conflict; WAKE-13 forbids divergence; the duplication IS the bug shape |
| `tools.py` imports `watcher.py` for the predicate | CLI-surface drag (side-effectful `__main__`); breaks 10-01 module-local precedent (D-01) |
| Predicate duplicated at both sites | Divergence risk; SPEC predicate-unity constraint (D-01) |
| New tool / new exit code / non-additive status vocabulary | Locked: D-02 one-way (12 tools), WAKE-02 (0/2/3), WAKE-06 additive contract |
| Gateway relay/queue, MQTT | Withdrawn v1.1 anti-features (ROADMAP out-of-scope) |
| Resident daemon | AF-1 locked (wake = process exit) |
| Auto-answer / re-prompt the parent | AF-7 locked; AC1 `next_action` explicitly forbids |
| Fabricate enrichment on `/message` failure | AC5: omission only, wake still emitted exactly once |
| Re-verify locked API facts (children 404, message shape) | Session constraint: cite, do not re-verify (SPEC Background, Context7 `/anomalyco/opencode`) |

### Decision Log (auto-resolution — transparent deviation)
No interactive gray-area round was run. Per `check_spec`, the 7 SPEC-locked requirements (ambiguity 0.06, gate ≤ 0.20, passed on locked source-of-truth inputs alone) flow directly into this CONTEXT without re-asking. Per the session's hard constraints (cite rather than re-decide; STOP after commit; report the SHA), the remaining HOW items were resolved against the locked sources + a codebase scout (no `.planning/codebase/` maps → grep fallback) and logged here for auditability — auto-equivalent, mirroring the SPEC Interview Log. Todo cross-reference: 7 keyword matches (score 0.6), ALL previously dispositioned in phases 9/10 — none folded as new scope (see Reviewed Todos under Deferred). A separate `DISCUSSION-LOG.md` was NOT written/committed: the user's deliverable and explicit commit pathspec name `13-CONTEXT.md` only; the decision log is folded into this file.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Phase scope & requirements
- `.planning/phases/13-wake-classification-correctness/13-SPEC.md` — Locked requirements (MUST read before planning): R1..R7, AC1..AC8 + W13-1..W13-3, boundaries, constraints, edge/prohibition resolutions, live-evidence anchors
- `.planning/ROADMAP.md` § Phase 13 (lines 235–249) — goal, mode mvp, SC1..SC7, depends on Phases 9–10, out-of-scope; SC2 pins `GET /session/{id}/message?order=desc`
- `.planning/REQUIREMENTS.md` — WAKE-12 (line 53), WAKE-13 (line 54); traceability rows 118–119 (Phase 13, Pending)
- `.planning/ISSUE-TRIAGE-2026-12-11.md` (commit `036d7b2`) — one-spec decision for WAKE-12 + WAKE-13 (shared terminal-state predicate); deployment-gated human items
- `.planning/PROJECT.md` — wake-delivery contract agreed 2026-12-06 (Kirosbr, LOCKED); anti-features AF-1..AF-7; transport/auth/testing constraints
- `.planning/ORCHESTRATION_LOG.md` — orchestration history (locked input; cite)

### Issue evidence (verbatim sources — cited, do NOT re-verify)
- Gitea #9 — `https://gitea.grevire.dev/Grevire/hermes-opencode-bridge/issues/9` — AC1..AC8 verbatim + live evidence (parent `ses_d9b7de127ffe2GICP0EX1srqoI`, 12 descendants, active child `ses_d9aa1c98dffeaS1hIZbNndM7MP`)
- Gitea #5 comment 4517 — `https://gitea.grevire.dev/Grevire/hermes-opencode-bridge/issues/5#issuecomment-4517` — W13-2 regression verbatim (re-prompt of `ses_d9c478930fferlvGz4xwifMnRi` → two false `already in target state` wakes from stale pre-re-prompt idle)

### Prior phase context (locked decisions — carried, not re-opened)
- `.planning/phases/09-event-watch-wake/09-CONTEXT.md` — D-01..D-08 (wake vocabulary, rearm/next_action plugin-authored constants, dual-path detection)
- `.planning/phases/10-watch-lifecycle-ops/10-CONTEXT.md` — D-01..D-12 (tree watch WAKE-10, stale WAKE-11, gates GATE-01, route-verification constraint D-12) + carried phase-9 locks
- `.planning/STATE.md` — phase-10 verdict human_needed; E-30 human item (installed-tree sync + gateway restart); installed tree differs from repo on 4 files

### Current implementation (anchors — verified at HEAD 2026-12-11; cite, do NOT re-verify)
- `plugin/watcher.py` — `_session_done` :873 (predicate :878), `_check_api` :1379, `resolve_tree` :609, `_resolve_tree_members` :765, `_refresh_tree_members` :781, `_attach_tree` :824/:835, arm-time `already in target state` :2184/:2201, `client` import :55/:57
- `plugin/tools.py` — `_api_session_status` :926 (predicate :926), `_extract_final_text` :1507, `_last_assistant_text` :1533, `client` import :16/:19, `watch_session` tool shell
- `plugin/client.py` — `build_client()` runtime service.json auth (FOUND-02) — the shared-module precedent for D-01
- `plugin/README.md` — wake contract + arm-time rule (line 162) — doc target
- `plugin/COVERAGE.md` — living route ledger — doc target
- `/root/.hermes/profiles/gsd-pm/skills/gsd/gsd-opencode-pilot` — pilot wake contract (OUTSIDE the repo) — doc target
- `tests/test_watcher.py`, `tests/test_tree_watch.py`, `tests/test_permission_gate.py`, `tests/test_permission_cli.py` — suite floor 286/16; named-test placement candidates

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `resolve_tree` / `_resolve_tree_members` / `_refresh_tree_members` / `_attach_tree` (watcher.py) — WAKE-10 tree resolution + additive `tree` payload member; parent-supervising detection consumes these (no new tree mechanism, AC4)
- `_session_done` (watcher.py:873) + `_api_session_status` (tools.py:926) — the two duplicated classifiers to unify (WAKE-13); both currently `idle && busy > created`
- `_extract_final_text` (tools.py:1507) + `_last_assistant_text` (:1533) — existing message-route helper (newest-first `data`, `content[]` text parts, `_validate_generic_id`); reusable SHAPE for `parent_last_message` enrichment with SPEC bounds (single-line-safe, ≤ 600 code points, skip `idle`/`reasoning`) — reconcile `finish`-required selection, `"\n"` join, and `reversed()` iteration against the locked newest-first route shape (D-05 caveat)
- `client.build_client()` (plugin/client.py) — shared-module precedent for the unified predicate (D-01)
- `_validate_generic_id` / session-id regex — validation before any REST path interpolation (T-10-17 pattern)
- `tests/` suite (floor 286 passed / 16 skipped) + `.gsd/tdd-evidence/` RED→GREEN pattern (10-09/10-11)

### Established Patterns
- Additive contract evolution: new fields/status values extend the vocabulary without breaking consumers (`matched` alias ph9; `stale`/`cancelled` ph10; `tree` ph10)
- Module-local validation + shared `client` module; no heavy inter-module imports (10-01: "no watcher import")
- Plugin-authored constant maps for `rearm`/`next_action`; server text never steers (09 D-03/T-9-02)
- Offline suite green by default + opt-in live suites; skip = failure enforced in acceptance gates
- `tree` rides last, attached once by the `_attach_tree` wrapper (10-03) — no dispatch return path forgets it
- Best-effort degradation stated, never fabricated (tree `coverage: degraded`; gate corroboration fail-closed)

### Integration Points
- `watcher.py` arm-time path (:2184/:2201) — classify BEFORE the `already in target state` exit-0
- `watcher.py` `_check_api`/`_session_done` (:1379/:873) — event-driven done detection
- `tools.py` `_api_session_status` (:926) — unified predicate consumption
- `_attach_tree` (:824/:835) — additive `tree` member carrying active children
- Wake payload builder — ten essentials-first keys + additive tail (`tree` last); enrichment fields ride additive
- Docs: README wake contract + arm-time rule (line 162), COVERAGE route ledger (message-route row), pilot-skill contract, REQUIREMENTS rows

</code_context>

<specifics>
## Specific Ideas

Live-evidence anchors (must appear in plan acceptance):
- Issue #9: parent `ses_d9b7de127ffe2GICP0EX1srqoI` (`outcome: succeeded`, `time.idle: 1796997010723`) with 12 descendants by `parentID`; active child `ses_d9aa1c98dffeaS1hIZbNndM7MP` (gsd-nyquist-auditor; NO `outcome`, NO `time.idle`, `time.busy: 1796997006826`, `time.updated: 1796997882224` strictly after parent idle) — the watcher reads the parent as `done`, inviting a re-prompt that corrupts the delegation.
- Issue #5 comment 4517: re-prompt of `ses_d9c478930fferlvGz4xwifMnRi` → two false `already in target state` wakes (stale pre-re-prompt idle truthy). Verbatim regression ask (W13-2): re-prompt a working session whose `idle` predates the new `busy`, arm the watcher, assert it does not wake until a new post-re-prompt `idle`.
- AC2 live sample: `parent_last_message` starting with `**Nyquist auditor en cours**`, no raw newline, ≤ 600 code points.

</specifics>

<deferred>
## Deferred Ideas

- **Desktop "Watchers" pane** — deferred PO Q2 (phase 10); `list_watches` is its future data source, no schema change needed.
- **Multi-session watch (D-5)** — v2; the prerequisite registry shipped in phase 10.
- **Gateway-side relay / wake queue** — withdrawn by PO (the gateway cannot host a long-lived consumer nor wake a Hermes session); do not re-open.
- **MQTT** — out of scope (no client in Hermes).
- **Generic tool dispatcher** — separate Active requirement in PROJECT.md, no WAKE mapping.
- **Issue #8 / E-27/E-29 live re-observations** — deployment-gated human items behind Phase-12 E-30 (gateway reload), not phase-13 code scope.
- **RESUME-01/02 (Phase 11), TEST-03 (Phase 12)** — different phases.

### Reviewed Todos (not folded)
All 7 `todo.match-phase 13` matches (score 0.6, keyword-based) were previously dispositioned — none is new scope:
- "Prevent throwaway wrapper scripts; add generic tool dispatcher" — separate Active requirement, no WAKE mapping (09-CONTEXT deferred).
- "Subscribe to OpenCode events with session watcher and wake-up on fire" — folded into Phase 9 (WAKE-01/02/06), delivered.
- "Resume HERDR OpenCode session by session ID" — belongs to Phase 11 (RESUME-01/02).
- "watch_session: wake immediately when armed after session is already done/blocked" (Gitea #5) — folded into Phase 9 (WAKE-03), delivered; its stale-idle regression variant (comment 4517) is WAKE-13, already locked in this phase's SPEC (cite, not a new fold).
- "Desktop watcher status view in plugin" — deferred PO Q2 (10-CONTEXT).
- "Bridge has no way to answer a permission prompt (only forms)" — folded into Phase 10 (GATE-01), delivered.
- "watch_session spawns an untracked waiter, so no wake ever fires" — folded into Phase 10 (WAKE-07/08), delivered.

</deferred>

---

*Phase: 13-Wake Classification Correctness*
*Context gathered: 2026-12-11*
