---
gsd_state_version: "1.0"
milestone: v1.1
milestone_name: Session Wake & Resume
current_phase: 09
current_phase_name: Event Watch & Wake
status: executing
stopped_at: Completed 09-05-PLAN.md
last_updated: "2026-12-08T06:14:38Z"
last_activity: 2026-12-08
last_activity_desc: 09-05 verification & docs gate complete — Task 3 four acceptance suites green (offline 121/14, live watcher 20 no-skip, watch round-trip 1 passed, real smoke 1 passed)
state_head: f349cac0e21bd69cf842cee4889b0388b08131af
progress:
  total_phases: 4
  completed_phases: 8
  total_plans: 5
  completed_plans: 5
  percent: 100
---

# Project State

## Project Reference

See: .planning/PROJECT.md (updated 2026-12-05)

**Core value:** Hermes orchestrates OpenCode sessions and GSD workflows end-to-end without manual intervention, escalating with sourced recommendations only when confidence is low.
**Current focus:** Phase 09 — Event Watch & Wake

## Current Position

Phase: 09 (Event Watch & Wake) — EXECUTING (all plans done)
Plan: 5 of 5
Status: All 5 plans executed — pending phase verification (verify_phase_goal → phase.complete)
Last activity: 2026-12-08 — 09-05 verification & docs gate complete (Task 3 four suites green)

## Performance Metrics

**Velocity:**
- Total plans completed: 8
- Average duration: —
- Total execution time: 0.0 hours

**By Phase:**

| Phase | Plans | Total | Avg/Plan |
|-------|-------|-------|----------|
| 1 | 1 | - | - |
| 2 | 1 | - | - |
| 3 | 1 | - | - |
| 4 | 1 | - | - |
| 5 | 1 | - | - |
| 6 | 1 | - | - |
| 7 | 1 | - | - |
| 8 | 1 | - | - |
**Per-Plan Metrics:**

| Plan | Duration | Tasks | Files |
|------|----------|-------|-------|
| Phase 09 P01 | 15min | 3 tasks | 5 files |
| Phase 09 P02 | 25min | 3 tasks | 3 files |
| Phase 09 P03 | 17min | 3 tasks | 5 files |
| Phase 09 P04 | 10min | 3 tasks | 6 files |
| Phase 09 P05 | 20min | 3 tasks | 2 files |

## Accumulated Context

### Decisions

Decisions are logged in PROJECT.md Key Decisions table. Recent decisions affecting current work:

- Launch via herdr CLI (TUI); pilot via HTTP direct (bug #6573) — 2026-12-05
- Runtime service.json read, never hardcoded — 2026-12-05
- Sequential delegation — 2026-12-05
- Test against real local installation — 2026-12-05
- [Phase 09]: 09-01: status vocabulary unified to done|blocked|timeout|error with matched as additive alias (OQ2)
- [Phase 09]: 09-01: rearm/next_action are plugin-authored constant maps keyed by status; no server-derived text steers the waking agent (T-9-02)
- [Phase 09]: 09-01: watch_session opencode mode returns pid null + gateway command + wake_requires; Popen confined to herdr branch (AF-4)
- [Phase 09]: Watcher enforces one whole-process deadline across both the SSE exception path and each quiet heartbeat cycle so a quiet stream cannot escalate to exit 3; exit codes stay 0/2/3 with no new knob.
- [Phase 09]: Pending-form check retries once and reports additive form_confirmed:true|false; unconfirmed blocked wakes loudly (never silently not-blocked, never confirmed-blocked) with next_action directing list_pending_forms before answer_form.
- [Phase 09]: Wake payload is a minimal additive contract {status,matched,session_id,until,rearm,next_action}; rearm is a plugin-authored enum re-arm-fresh|drop and server text never reaches the payload (T-9-02).
- [Phase 09]: watch_session returns argv (wake_requires terminal(background=true, notify_on_complete=true)) and spawns nothing; the gateway owns the background runtime - no detached process, no pid handle, no phantom session.
- [Phase 09]: SSE_READ_TIMEOUT_S 10 to 25 to survive the 15s heartbeat gap; server.connected and : heartbeat count as liveness and never toward MAX_CONSECUTIVE_ERRORS.
- [Phase 09]: 09-03 D-02: loop_through_blocked is a per-call flag (default OFF) — no persistent config, no env switch, no module state; arc state is a LOCAL dict per run()
- [Phase 09]: 09-03 D-05/D-06: --timeout-ms is the TOTAL blocked-to-done arc lifetime (no second knob); mid-arc expiry exits 2 with 'global timeout mid-arc' detail + arc state + rearm drop + inspect-before-deciding next_action (never auto re-arm)
- [Phase 09]: 09-03 D-08: form resolution is observed in-stream first (form.replied/form.cancelled/permission.replied, loop-mode subscription only); the API form-poll is fallback-only and read-only — never answers a form (AF-7)
- [Phase 09]: rearm/next_action are plugin-authored module constants only; server text is never interpolated into either field (D-03/T-9-08)
- [Phase 09]: Arm-time rearm is a hint; the wake payload's own rearm is authoritative — armed-to-wake agreement pinned by test_rearm_guidance
- [Phase 09]: Watcher payload contractual ten keys emitted essentials-first; loop-mode enrichment strictly appended after index 9 (WAKE-06/D-04)
- [Phase 09]: subscribe_events event_types sent as repeated ('types', t) two-tuple params; comma-joined value is HTTP 400 on OpenCode v2.4.5
- [Phase 09]: 09-05: install root is deployment-only (repo→sync→reload→verify); gateway reload (hermes gateway restart + status) remains the outstanding human step before live orchestration
- [Phase 09]: 09-05 acceptance gate green on 2026-12-08 — offline 121 passed/14 skipped; live watcher 20 passed (0 skipped); watch round-trip 1 passed (1.56 s); real e2e smoke 1 passed (113.35 s); skip = failure enforced

### Pending Todos

- [2026-12-06] [tooling] Prevent throwaway wrapper scripts; add generic tool dispatcher — [todo file](.planning/todos/pending/2026-12-06-generic-tool-dispatcher-no-throwaway-wrappers.md) — Needs TBD — define before implementation:.
- [2026-12-06] [tooling] Subscribe to OpenCode events with session watcher and wake-up on fire — [todo file](.planning/todos/pending/2026-12-06-opencode-event-subscription-watch-and-wakeup.md) — Needs TBD — define before implementation:.
- [2026-12-06] [tooling] Resume HERDR OpenCode session by session ID — [todo file](.planning/todos/pending/2026-12-06-resume-herdr-opencode-session-by-session-id.md) — Needs TBD — define before implementation:.
- [2026-12-06] [tooling] "watch_session: wake immediately when armed after session is already done/blocked" — [todo file](.planning/todos/pending/2026-12-06-watch-session-initial-state-wake-gitea-issue-5.md)
- [2026-12-07] [tooling] Desktop watcher status view in plugin — [todo file](.planning/todos/pending/2026-12-07-desktop-watcher-status-view-in-plugin.md)
- [2026-12-07] [tooling] Gateway wake queue — SQLite wake_requests + single tracked relay process — [todo file](.planning/todos/pending/2026-12-07-gateway-wake-queue-relay.md)
- [2026-12-07] [tooling] watch_session spawns an untracked waiter, so no wake ever fires — [todo file](.planning/todos/pending/2026-12-07-watch-session-untracked-waiter-no-wake.md)

### Blockers/Concerns

None yet.

## Deferred Items

| Category | Item | Status | Deferred At | Milestone |
|----------|------|--------|-------------|-----------|
| *(none)* | | | | |

## Session Continuity

Last session: 2026-12-08T06:14:38Z
Stopped at: Completed 09-05-PLAN.md (5/5 plans) — pending phase verification
Resume file: None
