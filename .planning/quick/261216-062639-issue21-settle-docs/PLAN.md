---
phase: quick
plan: 261216-062639-issue21-settle-docs
type: execute
wave: 1
depends_on: []
files_modified:
  - plugin/COVERAGE.md
---

# Quick Task: Document permission settle contract in COVERAGE.md (Gitea issue #21)

<objective>
Close the remaining issue #21 acceptance criterion: `plugin/COVERAGE.md` must
state the settle contract that `plugin/README.md` already documents. Docs-only
edit, minimal diff.

Purpose: the plugin's living route ledger must tell the truth about the
permission-gate routes it lists (the two pending permission lists) — including
the settle window that precedes every permission escalation wake and the
re-arm procedure after a suppressed gate.
Output: updated `plugin/COVERAGE.md`, grep verification evidence, full offline
suite green, single docs commit.
</objective>

<context>
- Repo worktree: `/root/workspace/hermes-opencode-bridge-wt-issue21`
  (branch `issue21-settle-docs`, based on `origin/dev` @ `1367810` which
  contains the issue #8 settle fix / PR #22).
- Do NOT touch `/root/workspace/hermes-opencode-bridge` or
  `~/.hermes/plugins/hermes-opencode-bridge`.
- Target file: `plugin/COVERAGE.md` (40 lines, ledger table + `## Notes`).
  Rows to touch:
  - line 27: `pending permission list (GET /session/{id}/permission)`
  - line 28: `global permission request list (GET /api/permission/request)`
  Both already document WAKE-07 corroboration but say nothing about the settle
  window.
- Authoritative wording source (read before editing):
  `plugin/README.md` § `### Permission gates` (line 187) — the settle-window
  paragraph and its outcomes.
- Required reads recorded as proof (all done during planning):
  - `/tmp/opencode/agent-skills-planner-issue17.md` (gsd-planner bundle,
    quick-mode discipline).
  - `/root/.config/opencode/gsd-core/references/mandatory-initial-read.md`.
  - `plugin/README.md` lines 176-285 (permission gates § at line 187;
    wake payload contract; re-arm guidance).
  - `plugin/COVERAGE.md` lines 1-40 (current table + Notes).
  - `.planning/quick/261215-211713-permission-settle/PLAN.md` (sibling quick
    plan for format consistency).
</context>

<tasks>

<task type="auto">
  <name>Task 1: Document settle contract in plugin/COVERAGE.md and commit</name>
  <files>plugin/COVERAGE.md</files>
  <action>
    Edit `plugin/COVERAGE.md` minimally, staying consistent with
    `plugin/README.md` § Permission gates (line 187):

    1. In the `pending permission list (GET /session/{id}/permission)` row
       (line 27) and the `global permission request list (GET
       /api/permission/request)` row (line 28), append a short pointer noting
       that before ANY permission escalation wake the watcher runs the bounded
       settle window and re-reads both lists plus the form list (see the
       Permission settle note below).

    2. Add one concise bullet under `## Notes` (e.g.
       `- **Permission settle (issue #21 / WAKE-07, issue #8):** ...`) stating
       the full contract:
       - Before ANY permission escalation wake the watcher sleeps a bounded
         settle window: constant `PERMISSION_SETTLE_S`, default `5.0` s,
         override via `HERMES_PERMISSION_SETTLE_S` (non-negative finite float;
         invalid/unset falls back to the default).
       - The sleep is clamped to the remaining watch budget (`timeout_ms`
         deadline): deadline passes mid-settle → exit 2 timeout; cancelled or
         replaced watch midpoint → exit 2 `cancelled` non-event; never a late
         blocked wake.
       - After the window it re-corroborates the frame's OWN request id on BOTH
         pending permission lists AND re-reads the form list:
         * gone + no form → no wake, cursor advances, watcher keeps listening;
         * form confirmed pending → blocked form wake (`gate: "form"`,
           `form_confirmed: true`, no `permission_id`);
         * still present or unreadable → fail-closed blocked permission wake.
       - GET-only on every settle path (zero POSTs); runs exactly once per
         escalation wake including pre-arm gates; `auto_answered`/`skip` paths
         never settle; forms are never auto-answered (AF-7).
       - Re-arm procedure after a suppressed gate: no re-arm is needed — the
         watcher keeps listening and the next terminal event still wakes
         normally via the existing `watch_session` re-arm rules (`rearm:
         "re-arm-fresh"` → fresh native waiter; `drop` forbids re-arm; always
         re-arm through `watch_session`, never an ad-hoc poller).

    Keep the edit ASCII (match the file's existing style), leave the table
    syntax intact, and do not rewrite unrelated rows or notes.

    3. Verify with grep:
       - `grep -v '^#' plugin/COVERAGE.md | grep -c 'PERMISSION_SETTLE_S'` ≥ 1
       - `grep -v '^#' plugin/COVERAGE.md | grep -c 'HERMES_PERMISSION_SETTLE_S'` ≥ 1
       - `grep -v '^#' plugin/COVERAGE.md | grep -c '5\.0'` ≥ 1
       - confirm the note mentions both pending lists, form re-read, GET-only
         zero POSTs, fail-closed, and re-arm/suppression behavior.
       Confirm `git diff --stat` touches only `plugin/COVERAGE.md`.

    4. Run the full offline suite as a gate:
       `env -u PYTHONPATH python3 -m pytest tests/ -q`
       (docs-only change; must remain green — record the summary line; if the
       interpreter fails for an ABI/env reason, try the project venv
       `.venv/bin/python` with `env -u PYTHONPATH` and record which ran).

    5. Commit exactly with message
       `docs(coverage): document permission settle contract (#21)` and
       pathspec `plugin/COVERAGE.md` only. Do NOT push, open a PR, or merge.
       Do not modify any other tracked file.
  </action>
  <verify>
    <automated>grep -v '^#' plugin/COVERAGE.md | grep -q 'PERMISSION_SETTLE_S' && grep -v '^#' plugin/COVERAGE.md | grep -q 'HERMES_PERMISSION_SETTLE_S' && env -u PYTHONPATH python3 -m pytest tests/ -q</automated>
  </verify>
  <done>COVERAGE.md states the settle contract (PERMISSION_SETTLE_S default 5.0 s, HERMES_PERMISSION_SETTLE_S override, deadline clamp, re-check outcomes, form re-read, GET-only/zero POSTs, re-arm after suppressed gate); grep gate passes; offline suite green; single docs commit `docs(coverage): document permission settle contract (#21)` created with no push/PR.</done>
</task>

</tasks>

<acceptance_criteria>
- [ ] `plugin/COVERAGE.md` pending-permission rows (lines 27-28) reference the
      settle window; `## Notes` carries the full contract.
- [ ] Contract states `PERMISSION_SETTLE_S` default `5.0` s and env override
      `HERMES_PERMISSION_SETTLE_S` (non-negative finite float; invalid/unset
      falls back to default).
- [ ] Contract states: bounded/clamped by watch deadline; deadline mid-settle
      → exit 2 timeout; cancelled/replaced → exit 2 `cancelled`; outcomes
      gone → suppress + advance cursor + keep listening, form pending → blocked
      form wake, present/unreadable → fail-closed permission wake.
- [ ] Contract states: form re-read during settle, GET-only zero POSTs, runs
      once per escalation wake (incl. pre-arm), auto_answered/skip never
      settle, AF-7 no auto-answer of forms.
- [ ] Contract states re-arm procedure after a suppressed gate: watcher keeps
      listening, next terminal event wakes normally, re-arm only via
      `watch_session` per `rearm` rules.
- [ ] Grep gate passes for `PERMISSION_SETTLE_S` and
      `HERMES_PERMISSION_SETTLE_S`; full offline suite
      `env -u PYTHONPATH python3 -m pytest tests/ -q` green.
- [ ] Commit `docs(coverage): document permission settle contract (#21)` with
      only `plugin/COVERAGE.md`; no push, no PR, no merge.
</acceptance_criteria>

<constraints>
- Work only in `/root/workspace/hermes-opencode-bridge-wt-issue21`; never touch
  other worktrees or `~/.hermes/plugins/hermes-opencode-bridge`.
- Docs-only: modify `plugin/COVERAGE.md` only; no source/test edits.
- Match `plugin/README.md` § Permission gates wording; do not invent behavior.
- No push, no PR, no merge (PO handles).
</constraints>
