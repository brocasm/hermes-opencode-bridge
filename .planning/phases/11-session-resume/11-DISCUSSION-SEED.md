# Phase 11 — Discussion seed (pre-read for `/gsd-discuss-phase 11`)

Written 2026-12-08 by the pilot. Phase 11 is **Session Resume** (RESUME-01, RESUME-02). Two of its
assumptions were tested live today, which changes what discuss has to decide.

## What is already proven (do not re-derive)

- **REST prompt revives a suspended session.** `POST /api/session/{id}/prompt {"text": …}` → 200,
  and `time.updated` starts advancing again (observed on a session frozen 9 h). This satisfies
  RESUME-02's "prompt-live-first" at the API level, with no TUI.
- **TUI re-attach by id works.** A restored herdr pane replayed
  `opencode --session ses_db809647…` and came back as a live agent (idle). So resuming by id in a
  pane is real, once `PATH` is correct in the launching environment.
- **Panes are replayed commands, not persistent processes.** They do not "hold" an agent; they
  relaunch it. State must live in the session.
- **There is no abort/interrupt endpoint.** You cannot stop a frozen run; you can only inject a turn
  and hope it processes.

## What discuss must settle

- **R1 — Channel ladder: CONFIRMED by the PO (2026-12-08).** Order and evidence required:
  1. `POST /prompt` on the existing session (cheapest, no new context);
  2. if `time.updated` does not advance within N seconds → TUI re-attach
     (`opencode --session <id>` in a pane, needs `PATH` with `/root/.opencode/bin`);
  3. only then a **new** session, with the resume context handed over (STATE + logbook).
- **R2 — "Prompt consumed" detection.** `POST /prompt` returns 200 even when the turn is never
  processed. Decide the observable that proves consumption: `time.updated` advancing? a new
  assistant message id? How long to wait before declaring the prompt ignored (candidate: 30–60 s,
  measured against this morning's wake, which produced a first assistant message in ~40 s)?
- **R3 — Staleness is part of resume, not a separate concern.** RESUME must first *detect* a frozen
  run (`time.updated` age), otherwise it will "resume" healthy sessions. Should the staleness
  threshold live in `resume_sessions` (one knob) or in the watcher (`--until stale`, phase 10)?
  Recommend: one shared constant, exposed by both, so the two features cannot disagree.
- **R4 — Refusal text.** RESUME-02 wants actionable refusals. Proposal: never say "cannot resume";
  always name the ladder position reached and the next command the operator can run, e.g.
  `prompt_ignored → try TUI re-attach: opencode --session <id> in a pane with PATH including
  /root/.opencode/bin`.

## Constraint that must survive

Resume must **not** create a second session silently. Every relaunch is a new context and a new
cost; the ladder exists so that the cheap step is always tried first and its failure is visible.
