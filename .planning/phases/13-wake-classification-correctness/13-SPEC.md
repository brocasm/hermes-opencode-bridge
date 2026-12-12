# Phase 13: Wake Classification Correctness — Specification

**Created:** 2026-12-11
**Ambiguity score:** 0.06 (gate: ≤ 0.20)
**Requirements:** 7 locked

## Goal

A `done` wake means the supervised work is actually finished: an idle parent with active children is reported as `parent_supervising` with bounded delegation context and a `next_action` that forbids re-prompting/re-arming the parent, and a stale pre-re-prompt `idle` can no longer be mistaken for completion — both terminal classifiers require `time.idle > time.busy`.

## Background

Current state verified 2026-12-11 in this worktree (branch `gsd/phase-13-wake-classification`):

- **Terminal detection is duplicated and wrong in the same way.** `plugin/watcher.py:878` (`_session_done`) and `plugin/tools.py:926` (`_api_session_status`) both test `idle and busy > created` — a truthy `time.idle` alone classifies a session as `done`. Issue #5 comment 4517 (2026-12-11): after re-prompting session `ses_d9c478930fferlvGz4xwifMnRi`, the pre-re-prompt `idle` stayed truthy and two immediate `already in target state` wakes fired on a working session. `REQUIREMENTS.md` WAKE-10 already promises "idle must be newer than `time.busy`" — this is a spec/code divergence, not new scope.
- **False `done` corrupts live delegations.** Issue #9 live evidence (2026-12-11): parent `ses_d9b7de127ffe2GICP0EX1srqoI` (`outcome: succeeded`, `time.idle: 1796997010723`) carries 12 descendants by `parentID`; child `ses_d9aa1c98dffeaS1hIZbNndM7MP` (gsd-nyquist-auditor) has **no** `outcome`, **no** `time.idle`, `time.busy: 1796997006826`, `time.updated: 1796997882224 > parent idle` — i.e. active. The watcher reads the parent as `done` (`plugin/watcher.py:2182-2186` arm-time path) and the pilot is tempted to re-prompt, duplicating the prompt and corrupting the in-flight delegation (documented pitfall in the `gsd-opencode-pilot` skill).
- **Building blocks exist and are shipped.** WAKE-06 payload contract (ten essentials-first keys, additive tail, single-line JSON under gateway concise mode); WAKE-10 tree resolution (`resolve_tree` `plugin/watcher.py:609`, `_resolve_tree_members` `:765` — parentID scan over `GET /session`); arm-time `already in target state` exit-0 path (`plugin/watcher.py:2184/2201`); offline suite floor 286 passed / 16 skipped (phase-10 re-verification).
- **Locked API facts** (Context7 `/anomalyco/opencode` + live probes, triage 2026-12-11 — cite, do NOT re-verify): `GET /api/session/{id}/message` returns a flat newest-first `data` array, text under `content[]` parts (not `parts`), assistant entries carry `parentID`, supports `order=desc` + `type` filter + opaque cursor; `GET /api/session/{id}/children` returns **HTTP 404** on the installed service (never call it); `GET /session/status` returns 400 here — use per-session payloads from `GET /session` (each row carries `time`, `outcome`, `parentID`).
- **Triage decision** (`.planning/ISSUE-TRIAGE-2026-12-11.md`, commit `036d7b2`): one spec covers WAKE-12 (issue #9) + WAKE-13 (issue #5 stale-idle variant) because both change the same terminal-state predicate — two independent patches to `_session_done` would conflict. Phase 10 stays untouched; Phase 13 anchors after Phase 12 in milestone v1.1.
- **Deployment caveat:** the installed tree differs from the repo on 4 files (watcher.py, tools.py, README.md, COVERAGE.md); sync + `hermes gateway restart` is Phase-12/TEST-03 human item E-30 and must precede any live verification of this phase.

## Requirements

1. **Parent-supervising classification (WAKE-12, Gitea #9 AC1)**: an idle parent with at least one active child is classified `parent-supervising`, not plain `done`, and the wake tells the pilot to leave the parent alone.
   - Current: an idle parent with active children is classified `done` at both arm-time (`plugin/watcher.py:2184/2201` `already in target state`) and event-driven detection; the wake carries `outcome: succeeded` with no child awareness, inviting a re-prompt that corrupts the delegation.
   - Target: before emitting plain `done` — at both arm-time and event-driven done detection — the watcher evaluates the watched session tree. Active child := descendant row with `parentID` in the tree, `time.busy` set, no `time.idle`, no `outcome`, corroborated by `time.updated` strictly after the parent's `time.idle`. When count ≥ 1, the wake carries an additive parent-supervising signal: active child ids/agents in `tree`, plus a `next_action` that explicitly forbids re-prompting the parent and forbids re-arming the same parent (guides the pilot to wait on the active child).
   - Acceptance: AC1 below — one arm-time wake whose parsed JSON carries ≥1 active child in `tree` and a next_action that neither re-arms nor re-prompts the parent; the exact one-line JSON is recorded in the verification artifact.

2. **Parent last-message enrichment (WAKE-12, AC2/AC5)**: the wake carries the parent's own handoff text, bounded and single-line-safe, with graceful omission on failure.
   - Current: no message enrichment exists; the pilot needs an extra API round trip to learn what the parent last said before going idle.
   - Target: the parent-supervising wake attaches `parent_last_message` + `parent_last_message_id`: verbatim text of the newest assistant entry's `type:text` parts on `GET /session/{id}/message` (newest-first `data`; skip synthetic `type: idle` entries and `type: reasoning` parts), newlines stripped, capped at ≤ 600 characters. On any API failure or missing text, the fields are omitted and the wake still emits with the same exit code — graceful degradation only.
   - Acceptance: AC2 + AC5 below.

3. **Zero-active-children byte-compatibility (WAKE-12, AC3)**: a terminal parent with no active children produces exactly the pre-change `done` payload.
   - Current: the `done` payload is the WAKE-06 contract (ten essentials-first keys + additive tail).
   - Target: unchanged, byte-for-byte, when zero active children — no new fields, `outcome` preserved.
   - Acceptance: AC3 below — golden test plus one live sample.

4. **No new route (WAKE-12, AC4)**: tree resolution for parent-supervising detection reuses WAKE-10; the 404 children route is never called.
   - Current: WAKE-10 tree resolution is the parentID scan over `GET /session` (`resolve_tree` / `_resolve_tree_members`); `GET /session/{id}/children` returns HTTP 404 on the installed service.
   - Target: parent-supervising detection consumes the same WAKE-10 resolution; no code path in this phase calls `/session/{id}/children`.
   - Acceptance: AC4 below — no call to `/session/{id}/children` anywhere in the new path.

5. **Stale-idle terminal predicate (WAKE-13, Gitea #5 comment 4517)**: terminal detection requires `time.idle > time.busy`, shared by both classifiers.
   - Current: `_session_done` (`plugin/watcher.py:878`) and `_api_session_status` (`plugin/tools.py:926`) both test `idle and busy > created` — a stale pre-re-prompt `idle` classifies a working session as `done` (two false `already in target state` wakes observed 2026-12-11).
   - Target: terminal detection requires `time.idle > time.busy` (strict), and a terminal `outcome` where available, in BOTH `plugin/watcher.py::_session_done` and `plugin/tools.py::_api_session_status` — one shared predicate, no divergence. A watcher armed after `herdr agent prompt` matches only a NEW completion.
   - Acceptance: W13-1..W13-3 below, including the regression test specified verbatim in issue #5 comment 4517.

6. **Suite + payload contract preservation (AC6/AC7, phase-10 criterion 10-D)**: the phase adds tests and payload fields without breaking any shipped contract.
   - Current: offline floor 286 passed / 16 skipped; wake payload is exactly one JSON line under gateway concise mode; one watch per surface (phase-10 criterion 10-D: two watches never cover the same surface).
   - Target: offline suite stays at or above 286 passed / 16 skipped plus new named tests; payload remains exactly one JSON line under `concise`; no duplicate wake when a `--tree` watch is already armed.
   - Acceptance: AC6 + AC7 below.

7. **Documentation (WAKE-12, AC8)**: the four doc targets state the new classification and predicate.
   - Current: `plugin/README.md` documents the wake contract and the arm-time rule (line 162); `plugin/COVERAGE.md` is the living route ledger; the `gsd-opencode-pilot` skill carries the wake contract (lives OUTSIDE the repo, at `/root/.hermes/profiles/gsd-pm/skills/gsd/gsd-opencode-pilot`).
   - Target: all four targets updated for parent-supervising classification + stale-idle predicate; `REQUIREMENTS.md` carries the WAKE-12/WAKE-13 rows as delivered.
   - Acceptance: AC8 below.

## Boundaries

**In scope:**

- Parent-supervising classification at BOTH arm-time and event-driven done detection (WAKE-12)
- Additive wake fields: active child ids/agents in `tree`; `parent_last_message` + `parent_last_message_id` (bounded ≤ 600 chars, single-line-safe)
- Unified terminal predicate `time.idle > time.busy` (+ terminal `outcome` where available) in `_session_done` AND `_api_session_status` (WAKE-13)
- Named regression tests for both fixes (issue #9 AC1–AC7 offline halves; issue #5 comment 4517 regression)
- Doc updates: `plugin/README.md`, `plugin/COVERAGE.md`, `gsd-opencode-pilot` wake contract, `.planning/REQUIREMENTS.md` rows

**Out of scope:**

- Gateway relay/queue, MQTT — withdrawn v1.1 anti-features (ROADMAP Phase 13 out-of-scope; the gateway cannot host a long-lived event consumer)
- New tools — registered tool count is locked at 12 (D-02 one-way lock, phase-10)
- New exit codes — exit contract locked at 0/2/3 (WAKE-02)
- Resident daemon watchers — AF-1 locked (wake = process exit); this phase changes classification only
- Auto-answering forms or the parent — AF-7 locked; the parent-supervising `next_action` explicitly forbids re-prompting
- OpenCode core / upstream changes — plugin-side fix only (issue #9 DoR)
- Deployment (installed-tree sync + `hermes gateway restart`) — Phase-12/TEST-03 human item E-30; live samples of AC1/AC3 are gated behind it
- Issue #8 live gate re-observation and E-27/E-29 live re-observation — deployment-gated human items (triage), not this phase's code scope
- RESUME-01/RESUME-02 (Phase 11) and TEST-03 (Phase 12) — different phases
- Merge/push — work stays on branch `gsd/phase-13-wake-classification` (session constraint + ROADMAP out-of-scope)

## Constraints

- **Locked API facts** (cite, do not re-verify): message route returns flat newest-first `data` with `content[]` parts; `/session/{id}/children` is 404 on the installed service; the WAKE-10 parentID scan over `GET /session` is the only tree mechanism (AC4).
- **Payload contract:** WAKE-02 single-line JSON wake; WAKE-06 ten essentials-first keys, additive fields after them (`tree` last per phase-10); no new exit code; no new tool; no daemon.
- **Suite floor:** ≥ 286 passed / 16 skipped plus new named tests; no existing passing test deleted, xfailed, or skipped to reach the floor.
- **Enrichment bounds:** `parent_last_message` ≤ 600 characters, CR/LF stripped (single-line-safe), verbatim from the newest assistant `type:text` parts; omission (never fabrication) on any failure.
- **Predicate unity:** `_session_done` and `_api_session_status` must share the same terminal predicate — WAKE-13 forbids divergent fixes.
- **Doc target location:** the `gsd-opencode-pilot` skill lives at `/root/.hermes/profiles/gsd-pm/skills/gsd/gsd-opencode-pilot` (outside the repo) — its AC8 update is a deliverable but not a repo commit.
- **Project constraints:** no credentials in code (runtime `service.json` only, FOUND-02); no tmux; sequential delegation per task granularity.
- **Live-verification gate:** AC1/AC3 live samples require the Phase-12 sync + gateway reload (human item E-30) first; the offline criteria are this phase's gate.

## Acceptance Criteria

- [ ] **AC1 (WAKE-12)**: Arming on a live parent with ≥ 1 active child (descendant with `parentID` in the tree, `time.busy` set, no `time.idle`, no `outcome`; `time.updated` strictly after the parent's `time.idle`) emits exactly one wake whose parsed JSON carries ≥ 1 active child id/agent in `tree` and a `next_action` that neither re-arms nor re-prompt the parent. A descendant with a terminal `outcome` is never active regardless of its timestamps; `time.updated` equal to (not strictly after) the parent idle does not corroborate — the busy/no-idle/no-outcome predicate governs. The exact one-line JSON is recorded in the verification artifact.
- [ ] **AC2 (WAKE-12)**: The same wake contains `parent_last_message` starting with `**Nyquist auditor en cours**` (live sample), no raw newline (CR/LF stripped), length ≤ 600 characters (code points), plus `parent_last_message_id`; text taken from the newest assistant entry's `type:text` parts on `GET /session/{id}/message` (synthetic `type: idle` entries and `type: reasoning` parts skipped).
- [ ] **AC3 (WAKE-12)**: A terminal-parent sample (all children with `outcome` + `time.idle`) produces the pre-change `done` payload byte-for-byte — no new fields, `outcome` preserved. Golden test plus one live sample.
- [ ] **AC4 (WAKE-12)**: No call to `/session/{id}/children` anywhere in the new path (404 on this service); tree resolution uses the WAKE-10 parentID scan (`resolve_tree` / `_resolve_tree_members`).
- [ ] **AC5 (WAKE-12)**: Forced failure of the `/message` call still yields a single-line parseable wake with status and tree, no `parent_last_message`, same exit code; any interruption or partial failure omits the fields — the wake is still emitted exactly once (WAKE-02).
- [ ] **AC6 (WAKE-12)**: Offline suite stays green at ≥ 286 passed / 16 skipped plus the new named tests — no existing passing test deleted, xfailed, or skipped to reach the floor; the payload remains exactly one JSON line under `concise` mode.
- [ ] **AC7 (WAKE-12)**: No duplicate wake when a `--tree` watch is already armed (phase-10 criterion 10-D: two watches never cover the same surface).
- [ ] **AC8 (WAKE-12)**: Docs updated: `plugin/README.md`, `plugin/COVERAGE.md`, the `gsd-opencode-pilot` wake contract (at `/root/.hermes/profiles/gsd-pm/skills/gsd/gsd-opencode-pilot`, outside the repo), and a new requirement row in `.planning/REQUIREMENTS.md`.
- [ ] **W13-1 (WAKE-13)**: Both `plugin/watcher.py::_session_done` and `plugin/tools.py::_api_session_status` require `time.idle > time.busy` (strict inequality) and a terminal `outcome` where available; `idle == busy` exactly, or an `idle` that predates the latest `busy`, is never `done`; a session that never ran (neither timestamp) is never `done`.
- [ ] **W13-2 (WAKE-13)**: Regression test (issue #5 comment 4517, verbatim): re-prompt a working session whose `idle` predates the new `busy`, arm the watcher, and assert it does not wake until a new post-re-prompt `idle` — no `already in target state` false wake.
- [ ] **W13-3 (WAKE-13)**: A watcher armed after `herdr agent prompt` matches only a NEW completion; the stale pre-re-prompt state never fires.

## Edge Coverage

**Coverage:** 11/11 applicable edges resolved (9 explicit + 2 dismissed) · 0 unresolved

| Category | Requirement | Status | Resolution / Reason |
|----------|-------------|--------|---------------------|
| adjacency | R1 | ✅ covered | AC1 clause: `time.updated` corroboration is STRICT (`>` parent idle); the busy/no-idle/no-outcome predicate governs; a descendant with a terminal `outcome` is never active regardless of timestamps |
| empty | R1 | ✅ covered | AC3: zero active children → byte-for-byte pre-change `done` payload |
| ordering | R1 | ⛔ dismissed | Child ordering within `tree` is not contractual — membership and count are (AC1); list order is an implementation concern, stability across snapshots is not required |
| empty | R2 | ✅ covered | AC5: missing text / empty message list → fields omitted, wake still emits |
| encoding | R2 | ✅ covered | AC2 clause: ≤ 600 characters measured in code points; CR/LF stripped so the payload stays one line |
| concurrency | R2 | ✅ covered | AC5 clause: any interruption or partial failure → fields omitted, exactly one wake (WAKE-02), same exit code |
| unclassified (manual review) | R3 | ✅ covered | AC3 clause: a terminal `outcome` ⇒ never active regardless of timestamps; byte-for-byte golden test pins it |
| unclassified (manual review) | R4 | ⛔ dismissed | Route availability is out of scope — AC4 pins the prohibition against the CURRENT installed service (404); a future service change would be a future phase, not this one |
| unclassified (manual review) | R5 | ✅ covered | W13-1 clause: strict `idle > busy`; equal timestamps are never `done`; a never-ran session (neither timestamp) is never `done` |
| unclassified (manual review) | R6 | ✅ covered | AC6 clause: floor preserved — no existing test deleted/xfailed/skipped; new named tests added on top |
| unclassified (manual review) | R7 | ✅ covered | AC8 names all four doc targets explicitly, including the out-of-repo `gsd-opencode-pilot` skill location |

*Generated by the edge-completeness probe (Step 5.5), engine floor + manual review of the 5 unclassified rows; resolved against locked sources (no interactive round — see Interview Log). `covered` rows correspond to Acceptance Criteria above; dismissed rows carry their reason.*

## Prohibitions (must-NOT)

**Coverage:** 5/9 surfaced prohibitions resolved · 4 dismissed · 0 unresolved

| Prohibition (must-NOT statement) | Requirement | Status | Verification / Reason |
|----------------------------------|-------------|--------|------------------------|
| MUST NOT call `/session/{id}/children` anywhere in the new path | R4 | resolved | judgment — AC4 pins it (404 route on installed service); regression planned by plan-phase. Descriptor empty: pytest project, node-test/lint-rule schema does not apply |
| MUST NOT auto-answer a form, re-prompt, or auto-answer the parent in the parent-supervising path | R1 | resolved | judgment — AF-7 locked; the `next_action` contract (AC1) explicitly forbids re-prompt/re-arm; zero POSTs expected |
| MUST NOT alter the `done` payload when zero active children | R3 | resolved | test — AC3 golden test is a mechanical byte-for-byte negative check. Descriptor empty (pytest project) |
| MUST NOT fabricate `parent_last_message` when the `/message` call fails | R2 | resolved | test — AC5 forced-failure test is mechanical (fields absent, exit code unchanged). Descriptor empty (pytest project) |
| MUST NOT change the tool count (12), the exit codes (0/2/3), or the single-line JSON contract | R6 | resolved | judgment — D-02 one-way lock + WAKE-02 contract; AC6 pins the payload; existing suite pins the tool count |
| MUST NOT hardcode credentials | — | dismissed | FOUND-02 locked since Phase 1; classification changes touch no config-loading path |
| MUST NOT use tmux | — | dismissed | Project constraint locked since v1.0; not threatened by this phase |
| MUST NOT run a resident daemon | — | dismissed | AF-1 locked since Phase 9; this phase changes classification only, the watch lifecycle (wake = process exit) is untouched |
| MUST NOT treat phantom/aspirational event types as completion | — | dismissed | WAKE-01 locked; the live-enum regression test already guards drift |

*Generated by the prohibition probe (Step 5.6): adversarial recall (~10 raw candidates) → precision filter (routine-engineering items dropped with reasons; canon items — none surfaced here — would refer to /gsd-secure-phase). Resolved rows become negative acceptance criteria; plan-phase lifts them into `must_haves.prohibitions`.*

## Ambiguity Report

| Dimension          | Score | Min  | Status | Notes |
|--------------------|-------|------|--------|-------|
| Goal Clarity       | 0.95  | 0.75 | ✓      | ROADMAP Phase 13 goal + SC1..SC7 are specific and measurable; issue #9 live evidence anchors the outcome |
| Boundary Clarity   | 0.95  | 0.70 | ✓      | Explicit out-of-scope list (ROADMAP + triage + AF-1..AF-7 locks); deployment boundary stated (E-30) |
| Constraint Clarity | 0.90  | 0.65 | ✓      | Locked API facts (cite-don't-re-verify), payload contract, suite floor, predicate unity, doc-target location |
| Acceptance Criteria| 0.95  | 0.70 | ✓      | AC1..AC8 verbatim falsifiable from issue #9 + WAKE-13 regression criteria + edge-derived clauses |
| **Ambiguity**      | 0.06  | ≤0.20| ✓      | 1 − (0.35×0.95 + 0.25×0.95 + 0.20×0.90 + 0.20×0.95) = 0.06 |

## Interview Log

No interactive Socratic rounds were run: all four dimensions passed the gate (0.06 ≤ 0.20) on the locked source-of-truth inputs alone. Per the session's hard constraints (source of truth already set; do NOT re-run triage; STOP after commit), the edge and prohibition rows were auto-resolved against those locked sources — auto-equivalent resolution, logged here for auditability.

| Round | Perspective     | Question summary (inherited from locked sources) | Decision locked |
|-------|-----------------|---------------------------------------------------|-----------------|
| 0     | Researcher      | What exists at HEAD today?                        | Both classifiers use `idle && busy > created` (`watcher.py:878`, `tools.py:926`); WAKE-06 payload + WAKE-10 tree resolution shipped; suite floor 286/16; installed tree differs on 4 files (E-30) |
| 0     | Researcher      | What triggers this work?                          | Issue #9 live evidence (parent idle + 12 children, 1 active) → false `done` re-prompt; issue #5 comment 4517 (re-prompt → two false `already in target state` wakes) |
| 0     | Boundary Keeper | What is NOT this phase?                           | ROADMAP out-of-scope: gateway relay/queue, MQTT, new tools, new exit codes, OpenCode core, merge/push; deployment + issue #8/E-27/E-29 live re-observation = Phase-12 human items |
| 0     | Failure Analyst | Worst failure modes?                              | False `done` → re-prompt corrupts delegation (AC1 next_action); fabricated enrichment (AC5 omission); payload drift (AC3 byte-for-byte); duplicate tree wake (AC7/10-D); predicate divergence between the two classifiers (WAKE-13 unity) |
| 0     | Seed Closer     | Remaining ambiguity?                              | None — PO carte blanche + triage commit `036d7b2` locked scope; WAKE-12 = issue #9 AC1..AC8 verbatim, WAKE-13 = comment 4517 regression verbatim |

---

*Phase: 13-wake-classification-correctness*
*Spec created: 2026-12-11*
*Next step: /gsd-discuss-phase 13 — implementation decisions (how to build what's specified above)*
