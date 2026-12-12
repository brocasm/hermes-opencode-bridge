# Gitea issue triage — #5..#9 (2026-12-11)

Owner: `gsd-pm` · Scope: `Grevire/hermes-opencode-bridge` · Source of truth: this repo's `.planning/`
Authority: PO granted carte blanche for triage + routing. No code was changed by the PM.

## Summary

| # | Title (short) | Code state | Overlap | Disposition |
|---|---|---|---|---|
| 5 | Wake immediately on already-done/blocked arm | Core delivered (WAKE-03); **stale-idle variant open** | #6 comment 4497 = same root cause | Keep open, fold variant into new Phase 13 |
| 6 | gsd-pm cannot call bridge tools / ad-hoc child watch | Delivered (plugin enabled + native `tree`) | stale-idle half → #5 | **Close** with evidence |
| 7 | Bridge-launched orchestrator calls non-existent tools | Skill/docs delivered; launch smoke test partly evidenced | none | Keep open pending smoke test evidence |
| 8 | False `blocked` on already-resolved permission gate | Corroboration + arm-boundary shipped in 10-09/10-10; **live tree not reloaded** | Phase 10 / TEST-03 | Keep open, deployment gate (human) |
| 9 | Parent-idle + active children wake enrichment | Not implemented (WAKE-12) | Builds on WAKE-06 + WAKE-10 | **New Phase 13** in milestone v1.1 |

## Issue #5 — already-terminal arm

- Delivered: `WAKE-03` in `REQUIREMENTS.md` (marked Complete); `plugin/README.md:162` documents the immediate `already in target state` exit 0 for both done and blocked; named regression tests exist in `tests/test_watcher.py`.
- **Not delivered**: comment 4517 (2026-12-11) — after a re-prompt, the pre-re-prompt `time.idle` remains truthy. Both classifiers still use `idle and busy > created`: `plugin/watcher.py:878` (`_session_done`) and `plugin/tools.py:926` (`_api_session_status`). `REQUIREMENTS.md` WAKE-10 text already promises "idle must be newer than `time.busy`", so this is a spec/code divergence, not a new idea.
- Decision: keep #5 open. Fold the stale-idle fix into Phase 13 as requirement **WAKE-13**, because #9 changes the same done-classification decision point. Two independent patches to `_session_done` would conflict; one spec must define the terminal-state predicate.

## Issue #6 — bridge tools in gsd-pm

- Delivered: `/root/.hermes/profiles/gsd-pm/config.yaml` `plugins.enabled` includes `hermes-opencode-bridge`; in this session `tool_search` resolves `list_sessions`, `watch_session`, `answer_form`, `close_session`, `health_check`, `launch_session`, `oneshot_session`, `pilot_workflow` (verified live).
- Delivered: native `watch_session(tree=True)` resolves the full `parentID` closure in one call (`WAKE-10`); `plugin/README.md:144,168` documents it and `plugin/README.md:204` documents the native-waiter-only re-arm rule. No ad-hoc script is needed.
- The comment 4497 stale-idle failure mode is the **same root cause** as #5/4517 → tracked as WAKE-13, not as separate work.
- Decision: close #6 as delivered, with a pointer to WAKE-13 for the residual stale-idle case.

## Issue #7 — wrong tool catalog at launch

- Delivered on the doc side: `gsd-opencode-pilot/references/tool-surface-verification.md` (2026-12-11 10:47) and `scripts/tool_preflight.py`; launch prompt hardened to forbid `mcp__hermes_opencode_bridge__*` and require native tools/subagent only. Session `ses_d9c057112ffe1W2QUrdFvYY9n` was launched with a native watch confirmed alive.
- Gap: acceptance criterion 1 (a `launch_session` smoke test with a simple read task producing zero rejected `tool_call|skill_view|read_file|terminal|tool_search` calls) has no recorded artifact in this repo.
- Decision: keep #7 open; run the smoke test as the first bridge action of Phase 13's verification wave (or as a Phase-12 TEST item) and close on recorded evidence.

## Issue #8 — false permission gate

- Code side delivered: 10-09 adds wake-time two-route corroboration + same-request-id re-read; 10-10 adds tree arm-boundary suppression; `plugin/README.md:171,173,197` and `plugin/COVERAGE.md:27` distinguish form vs permission gates and document re-arm. Suite floor 286 passed / 16 skipped, `WAKE-07` still deliberately pending until green re-verification.
- Live side **not** verified: `.planning/STATE.md` records "Installed tree DIFFERS from repo (4 files: watcher.py, tools.py, README.md, COVERAGE.md) — sync + gateway reload = human item 1 (Phase-12/TEST-03)". Comments 4521/4523 reproduced the false gate at 10:07 and 10:47 on 2026-12-11, i.e. against the un-reloaded service.
- Decision: keep #8 open. Blocker is deployment, not code. Correct sequence: sync install tree → reload gateway → re-run E-27/E-29 → close or reopen on evidence. Do not auto-answer gates (AF-7).

## Issue #9 — parent supervising active children (WAKE-12)

- Not implemented. Falsifiable AC1..AC8 are well formed; source anchors are WAKE-06/WAKE-10 and phase-10 criterion 10-D.
- Phase anchoring: PO decision in the issue; `milestone.lock` pins phase 10. **Decision: new Phase 13** in milestone v1.1, after Phase 12, so Phase 10 stays untouched and the WAKE-13 fix can share the same predicate change.
- Context7 (`/anomalyco/opencode`) confirms:
  - `GET /api/session/{id}/message` supports `order=desc`, `type` filter, opaque cursor; newest-first `data` array on this service, assistant entries carry `content[]` parts and `parentID` (message schema) — the live session-level `parentID` scan remains the tree mechanism.
  - `GET /api/session/{id}/permission` returns `{data: Permission.Request[]}` (pending only); reply decisions are `once|always|reject` — supports #8 corroboration without new routes.
  - `/session/{id}/children` is absent on the installed service — do not add it (matches AC4).
- Decision: new Phase 13, planned via GSD, executed via the bridge orchestrator.

## Decisions locked by this triage

1. **Phase 13** — "Wake classification correctness" in milestone v1.1: WAKE-12 (parent-supervising enrichment) + WAKE-13 (stale-idle after re-prompt). One spec covers both because both change the terminal-state predicate.
2. **Close #6** now; **keep #5, #7, #8, #9 open** with disposition comments.
3. **#8 is a deployment gate**, not a code bug at current HEAD; no code patch until the reloaded service reproduces it.
4. **#7 closes on a recorded smoke test**, not on documentation alone.
5. PM boundary: produce SPEC → CONTEXT → PLAN and hand off; orchestrator executes, verifies, ships.

## Next actions

| Action | Owner | Gate |
|---|---|---|
| Post disposition comments on #5..#9; close #6 | gsd-pm | Gitea MCP |
| Add WAKE-12/WAKE-13 to `REQUIREMENTS.md` + Phase 13 to `ROADMAP.md` | gsd-pm | spec-phase |
| Produce `13-SPEC.md`, `13-CONTEXT.md`, `13-RESEARCH.md`, `13-*PLAN.md` | gsd-pm via bridge | plan-phase verification |
| Launch bridge orchestrator in a worktree from local `dev` HEAD (NOT `origin/dev`, 244 commits behind) | gsd-pm | tool preflight + watcher |
| Execute plans, run 286/16 suite floor, smoke #7, reload service for #8 | orchestrator | phase 12/13 verification |
