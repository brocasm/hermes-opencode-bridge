# Pilot plan — v1.1 (phases 9 → 10) and the closing deliverable

Owner: Hermes (pilot). Written 2026-12-07 at the PO's request so the sequence survives a
session reset. `STATE.md` is owned by the running orchestrator — this file is the pilot's own
book-keeping, not a GSD artifact.

## Sequence

1. **Phase 9 — execute (in progress)** — waves 3→5 through the single orchestrator
   `bridge-gsd-phase9` (`ses_db04294b6ffeglb5WOyAiZgQZe`, pane `w1B:pE`). No `launch_session`,
   no executor started by the pilot; a prompt only to correct, answer a gate, or ask.
2. **Phase 9 — verify** — the 09-05 gate is the substance: README final, repo → install sync,
   10-tool gate, offline + live acceptance. Then read the real evidence (tests, commits,
   SUMMARY) rather than the counter.
3. **Phase 9 — close** — STATE/ROADMAP consistent, docs commits, summary to the PO.
4. **Phase 9 — deploy proof** — the installed plugin must equal the repo and a wake must be
   armed *through the tool* (no more `plugin/tools.py` from the repo): arm on a child session,
   watch it fire once, confirm no double spawn and no stale re-fire.
5. **Phase 9 — learning** — `gsd-extract-learnings`, capture to OpenViking/MemPalace, patch the
   `hermes-opencode-bridge` skill with the pitfalls actually hit (quiet-stream arithmetic,
   `permission.asked` not answerable, no cursor → stale re-fire, `inotifywait` on a file dies on
   atomic replace, parent session state is turn-scoped).
6. **Phase 10 — plan** — 10-A cursor + registry takeover + `cancel_watch`; 10-B verified replay;
   10-C permission gates (GATE-01). **First step of planning: verify the event-log route and the
   `after`/`follow` shape against the running service** — four variants returned
   `400 InvalidRequestError ["sessionID"]`, and no success criterion may rest on an uncalled route.
7. **Phase 10 — execute** — waves through the orchestrator, same rules as phase 9.
8. **Phase 10 — verify + close** — tests, gates, STATE/ROADMAP.
9. **Phase 10 — learning** — same three steps as (5).

## Logbook — MAIN COURANTE (required, PO 2026-12-07)

`.planning/MAIN-COURANTE.md` is an **append-only** pilot journal: every question the OpenCode
agent asks (ask-user form, end-of-turn text, discuss question) and every decision Hermes takes,
with the options offered, the answer chosen and **why**. Entry is written **at the moment of the
gate**, never reconstructed later. Each entry carries its source (`AGENT` / `PILOTE` / `PO`), its
evidence (commit, pid, output), and whether the wording is verbatim or summarised. It is not a GSD
artifact: never feed it to an agent.

## Closing deliverable (explicitly requested by the PO)

At the end of the final phase, produce a **two-column comparison**, sourced from what actually
happened (not from memory of intentions):

- **Piloting strategy** — what earned its place, what cost time, what to change. Candidates
  already visible: session state is turn-scoped (never a workflow signal); `STATE.md` is
  progress but not success; gates need their own watch; a wake is a prompt, never a spawn;
  `herdr blocked` is noisy; one cursor beats any dedupe list.
- **Bridge improvements** — what the plugin must grow so the pilot stops improvising. Known:
  permission gates are unanswerable (GATE-01), no cursor (10-A), no verified replay (10-B),
  no `cancel_watch` (10-A), wake payload should carry `gate: form|permission`, and the API
  surface lives under `/api` with an SPA that answers `200 text/html` for unknown paths.

The report must separate the two columns explicitly — a strategy fix (cheap, immediate) must not
be conflated with a bridge fix (code, phase 10/11), otherwise the next milestone inherits
workarounds as if they were requirements.
