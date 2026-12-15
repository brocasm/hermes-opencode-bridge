# Follow-ups — Open issues campaign (#15 → #16 → #8 → #17)

Owner: `gsd-pm` · Worktree pinned: `/root/workspace/hermes-opencode-bridge-wt-issues`
Branch: `gsd/issues-8-15-16-17` (from `origin/dev` HEAD `c87139a`, 2026-12-15)
Source of truth: `.planning/` in this worktree. Todo cockpit = live session state; this file = durable mirror.

## State snapshot (2026-12-15)

- Installed tree `/root/.hermes/plugins/hermes-opencode-bridge/` : `watcher.py` SHA == repo `plugin/watcher.py` (`f76f59d4`); `tools.py`/`README.md`/`COVERAGE.md` differ (installed older: 2074/283 l. vs repo 2230/306 l.). Gateway restarted 2026-12-15 07:17 (pid 353) — plugin loaded after that restart, so the live service is the installed tree as of 2026-12-12 10:10.
- Phase 10 verification: `human_needed` 7/7 offline; live re-observation (E-27/E-29) still pending. Phase 13/14 in `origin/dev`.
- `STATE.md` frontmatter reconciled by PM 2026-12-15 (current_phase 15, state_head `6e83005`, progress 7/4/28/28) — voir entrée journal « réconciliation artefacts ».

## FU-1 — #15 prompt_session settle window

- Transmission state: **done** (executed 2026-12-15, orchestrator `gsd-orch-bridge15` / `ses_d8710f68affe5kfVxI9tc24L9s`, STOP propre seq 671).
- Verification gate **passed on disk/Git (PM-checked)** : Phase 15 complete — spec `5a870c6`, CONTEXT `34ed211`, RESEARCH `3d83b6d`, plans `97deee4` + plan-check PASS `498ca0b`, 4 waves TDD (suite 373→385→398→409→410), verify **passed 6/6** `569a1fb`, review 0C/3W/2I `f81d047` → zéro-dette **8/8 fixed open: 0** `fba984a`, security **SECURED threats_open 0** `80a0ff8`/`bcb13a7`, Nyquist **validated** `947f1cd` (+gap `190e424`). Suite finale rejouée PM **418 passed / 16 skipped**, registre **14 outils**.
- Next action: **PO-owned** — push + PR + merge, puis close Gitea #15 ; deploy repo→installed tree + gateway restart ; UAT live settle-window (manual-only consignés en VALIDATION). Aucun merge/push/PR fait par le PM ni l'orchestrateur.
- PO gates reserved: merge/PR/publish + deploy (E-30 analogue).

## FU-2 — #16 tool_call JSON long/non-ASCII

- Transmission state: **in-flight** (2026-12-15, PO instruction « push + PR et ensuite lance FU-2 » ; PR #18 #15 mergée = PO-owned, ouverte mergeable). Nouvel orchestrateur `gsd-orch-bridge16` sur le même worktree/branche (base locale = Phase 15 complète non mergée — divergence journalisée).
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
