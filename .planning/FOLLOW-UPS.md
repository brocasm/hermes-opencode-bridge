# Follow-ups — Open issues campaign (#15 → #16 → #8 → #17)

Owner: `gsd-pm` · Worktree pinned: `/root/workspace/hermes-opencode-bridge-wt-issues`
Branch: `gsd/issues-8-15-16-17` (from `origin/dev` HEAD `c87139a`, 2026-12-15)
Source of truth: `.planning/` in this worktree. Todo cockpit = live session state; this file = durable mirror.

## State snapshot (2026-12-15)

- Installed tree `/root/.hermes/plugins/hermes-opencode-bridge/` : `watcher.py` SHA == repo `plugin/watcher.py` (`f76f59d4`); `tools.py`/`README.md`/`COVERAGE.md` differ (installed older: 2074/283 l. vs repo 2230/306 l.). Gateway restarted 2026-12-15 07:17 (pid 353) — plugin loaded after that restart, so the live service is the installed tree as of 2026-12-12 10:10.
- Phase 10 verification: `human_needed` 7/7 offline; live re-observation (E-27/E-29) still pending. Phase 13/14 in `origin/dev`.
- `STATE.md` frontmatter is stale (says Phase 10 verifying, `state_head e606eab`) — orchestrator-owned reconciliation, not PM.

## FU-1 — #15 prompt_session settle window

- Transmission state: **in-flight** — launch issued at kickoff; exact session id + watcher handle recorded in `.planning/ORCHESTRATION_LOG.md` after launch proof.
- Next action: orchestrator runs spec → discuss → plan → execute for #15 on the pinned worktree; PM verifies artifacts + commits on disk before disposition.
- Verification gate: `state_change_seq_before/after`, `settled`, child enumeration at return time; suite floor held (≥373 passed / 16 skipped baseline from Phase 14 close on `origin/dev`); no duplicate prompt.
- PO gates reserved: merge/PR/publish only. No PO decision needed to start.

## FU-2 — #16 tool_call JSON long/non-ASCII

- Transmission state: **waiting** — transmitted after FU-1 settles (write sets overlap on `plugin/tools.py`/`schemas.py`; serialize).
- Next action: diagnose faulty layer (schema vs dispatcher) via `/gsd-debug` if root cause unclear, then spec → plan → execute.
- Verification gate: >500-char accented `prompt_session` reaches agent intact; `answer_form` accented reason consumed; skill fallback updated.
- PO gates reserved: none expected pre-merge.

## FU-3 — #8 false permission gate (reopened)

- Transmission state: **waiting** — live re-test E-27/E-29 required first (installed tree ≠ repo HEAD on `tools.py`; sync decision needed). No code patch before post-reload reproduction.
- Next action: confirm which tree the live gateway actually loaded; if stale, PO-owned sync + reload, then replay acceptance criteria.
- Verification gate: watcher on a session resolving within 5 s emits no `blocked`; same-request-id re-read before emission; re-arm does not refire.
- PO gates reserved: tree sync + gateway restart (E-30); destructive-gate auto-answer stays PO-only (AF-7).

## FU-4 — #17 silent status-poll watchdog

- Transmission state: **waiting** — depends on FU-3 outcome (re-read rule is #8's fix; watchdog is the safety net).
- Next action: design decision (poll mode parameters, dedupe vs SSE watch) then spec → plan → execute.
- Verification gate: falsifiable ACs from issue #17 comment (zero wake on transient gate, exactly one wake on persistent gate, stagnation wake, no LLM request in argv).
- PO gates reserved: any posture change (auto-answer class) stays PO-only.

## Sequencing rule

One follow-up in flight at a time on this worktree. Advance only after the previous one is verified on disk/Git (or explicitly deferred with reason). Never credit a SHA from an agent report — `git cat-file -e <sha>` first.
