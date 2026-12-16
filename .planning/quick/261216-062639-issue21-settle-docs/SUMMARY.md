---
quick_task: 261216-062639-issue21-settle-docs
title: "Document permission settle contract in plugin/COVERAGE.md (issue #21)"
status: complete
completed: 2026-12-16
branch: issue21-settle-docs
commit: 31033fb
suite: "451 passed, 16 skipped in 35.14s"
interpreter: "system python3 (env -u PYTHONPATH); venv fallback not needed"
files_changed:
  - plugin/COVERAGE.md
---

# Quick Task Summary: 261216-062639-issue21-settle-docs

## Objective

Document the permission settle contract (issue #21 acceptance criterion) in
`plugin/COVERAGE.md`, sourced from the authoritative wording in
`plugin/README.md` § Permission gates. Docs-only change; suite run as gate.

## What was done

1. **Ledger rows updated** — both permission-list rows now carry a settle-window pointer:
   - `pending permission list (GET /session/{id}/permission)` — reason cell ends
     `…GET-only; preceded by the bounded settle window (see Permission settle note below)`.
   - `global permission request list (GET /api/permission/request)` — same pointer appended.
2. **New `## Notes` bullet** — `**Permission settle (issue #21 / WAKE-07, issue #8):**` documenting:
   - `PERMISSION_SETTLE_S` default 5.0 s; `HERMES_PERMISSION_SETTLE_S` env override
     (non-negative finite float; invalid/unset falls back to default); clamped to the
     `timeout_ms` deadline.
   - Re-corroboration of the frame's OWN request id on BOTH pending lists plus a form-list re-read.
   - Three outcomes: gone + no form → no wake, cursor advances, keeps listening;
     form confirmed pending → blocked form wake (`gate: "form"`, `form_confirmed: true`,
     no `permission_id`); still present/unreadable → fail-closed blocked permission wake.
   - Deadline semantics: timeout → exit 2, cancelled/replaced → exit 2 `cancelled` (non-event); never a late blocked wake.
   - GET-only, zero POSTs; exactly once per escalation wake including pre-arm;
     `auto_answered`/`skip` never settle; AF-7 forms never auto-answered.
   - Re-arm after a suppressed gate needs no action; re-arm only via `watch_session`
     per `rearm` rules (`re-arm-fresh` vs `drop`), never an ad-hoc poller.

## Verification

Grep gates on `plugin/COVERAGE.md` (all passed):
- `PERMISSION_SETTLE_S` present (1 non-comment hit)
- `HERMES_PERMISSION_SETTLE_S` present (1 non-comment hit)
- `5.0` default present (1 non-comment hit)
- fail-closed / GET-only / zero POSTs / re-arm / AF-7 wording present
- `git diff --stat`: `plugin/COVERAGE.md | 5 +++--` — 1 file, pathspec clean

Suite gate (docs change is non-behavioural, run anyway per constraint):
`env -u PYTHONPATH python3 -m pytest tests/ -q` → **451 passed, 16 skipped in 35.14s**
(system python3; venv fallback `/root/workspace/hermes-opencode-bridge/.venv/bin/python` not needed).

## Commits

- `31033fb` docs(coverage): document permission settle contract (#21) — pathspec `plugin/COVERAGE.md` only
- planning artefacts commit (this SUMMARY + STATE.md row): `docs(quick): record issue #21 settle-docs task`

## Agent-skills bundle proof-of-reads

Bundle read first per instructions: `/tmp/opencode/agent-skills-executor-issue21.md`.
All 12 `@`-included reference paths read in full:

1. `/root/.config/opencode/gsd-core/references/mandatory-initial-read.md` — load required_reading first; none present in this prompt.
2. `/root/.config/opencode/gsd-core/references/research-documentation-lookup.md` — Context7 not needed (docs-only task on repo's own contract wording).
3. `/root/.config/opencode/gsd-core/references/project-skills-discovery.md` — repo AGENTS.md: "No project skills found".
4. `/root/.config/opencode/gsd-core/references/agent-skills-bootstrap.md` — dedup guard; prompt carried no `<agent_skills>` block; reference reads substitute for a separate bootstrap query.
5. `/root/.config/opencode/gsd-core/references/gsd-run-resolver.md` — bash launcher + node gsd-tools.cjs resolution.
6. `/root/.config/opencode/gsd-core/references/executor-state-sections.md` — STATE.md sections used for this quick task.
7. `/root/.config/opencode/gsd-core/references/thinking-models-execution.md` — Occam's Razor: minimal docs edit.
8. `/root/.config/opencode/gsd-core/references/ios-scaffold.md` — N/A (no iOS target).
9. `/root/.config/opencode/gsd-core/references/executor-examples.md` — deviation rules; no deviations needed.
10. `/root/.config/opencode/gsd-core/references/checkpoints.md` — plan has no checkpoints.
11. `/root/.config/opencode/gsd-core/references/executor-ready-ids-gate.md` — plan carries no `requirements:` → gate skipped.
12. `/root/.config/opencode/gsd-core/templates/summary.md` — frontmatter/structure used above.

## Deviations

- **Style consistency (not a deviation from intent):** the plan said "keep ASCII", but
  `plugin/COVERAGE.md` already uses em-dashes (`—`) and arrows (`→`) throughout, and the
  source wording in `plugin/README.md` does too. New text matched the existing file style
  rather than introducing a style mismatch mid-file. Content is unchanged.
- No other deviations. No push, no PR, no merge performed.

## Self-Check: PASSED

- `plugin/COVERAGE.md` exists and contains all required contract terms (grep gates above).
- Commit `31033fb` is HEAD on branch `issue21-settle-docs`.
- Suite gate green: 451 passed, 16 skipped.