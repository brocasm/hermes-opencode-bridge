---
gsd_state_version: "1.0"
milestone: v1.1
milestone_name: Session Wake & Resume
current_phase: 10
current_phase_name: Watch Lifecycle Ops
status: verifying
stopped_at: 15-04 complete (071851f docs + 9d88933 test + 7e669c0 README + d1f3e34 COVERAGE + 8deec3c gates) — phase 15 docs/contract gates all green, suite 410/16, phase ready for verify/review
last_updated: "2026-12-15T10:12:00.000Z"
last_activity: 2026-12-15
last_activity_desc: Plan 15-04 executed — prompt_session contract documented in plugin/README.md (full ## prompt_session section: parameters, bounded 250ms settle loop, additive fields, child enumeration/inconclusive, residual race, observability-only causality, read-only guarantee, herdr-only/api unchanged); root README 13→14 tools with prompt_session at item 8; COVERAGE ledger extended (session list + session prompt rows, additive); test_prompt_session_never_posts_to_rest_api pins zero-POST herdr-only contract; final gates captured (.gsd/tdd-evidence/15-04/t3-gates.txt): tool count 14, suite 410 passed/16 skipped, regression slice 242 green, repo boundary clean; commits 071851f/9d88933/7e669c0/d1f3e34/8deec3c; SUMMARY written
state_head: e606eab92b57b7eb8aa96d6f07111cb3644a03d2
progress:
  total_phases: 6
  completed_phases: 8
  total_plans: 24
  completed_plans: 24
  percent: 100
---

# Project State

## Project Reference

See: .planning/PROJECT.md (updated 2026-12-05)

**Core value:** Hermes orchestrates OpenCode sessions and GSD workflows end-to-end without manual intervention, escalating with sourced recommendations only when confidence is low.
**Current focus:** Phase 10 — Watch Lifecycle Ops

## Current Position

Phase: 10 — Watch Lifecycle Ops
Plan: 11
Status: Phase complete — ready for verification
Last activity: 2026-12-12 — Phase 14 complete, transitioned to Phase 10
Note: Re-verification GREEN offline (2026-12-09T21:52:53Z, verdict human_needed 7/7, gaps_remaining [], regressions []) — phase gate NOT closed: status routes to /gsd-verify-work 10 (human UAT, then re-run verify until passed). Five human items (never automated, never claimed done): (1) installed-tree sync + `hermes gateway restart` from a shell OUTSIDE the gateway process (E-30) + `hermes gateway status`; (2) A1 safe-class field observation → pin SAFE_CLASS_PINNED=True with the observed allowlist (currently False at watcher.py L1006 — legitimate deny-all, GATE-01 auto-answer inert); (3) WAKE-09 live recovery re-probe (A2: 0 replayable entries observed at execution-time probe); (4) E-27/E-29 live gate-criterion re-observation after reload (mechanism CLOSED offline, named acceptance tests green); (5) live opt-in suites post-reload (16 skips → passes; TEST-03/Phase-12 scope). #2388 revert condition met (gap closure + green re-verification) → all six phase-10 requirement IDs flipped back to Complete (WAKE-07/GATE-01 = the two gap IDs; WAKE-08/09/10/11 were verified at 5/7 prior and their "Gaps Found" rows were stale from the blanket revert — verifier Requirements Coverage: all six ✓ SATISFIED). Carried-over review findings (old WR-01..03, IN-01..05; new IN-01/02/04 DEFERRED, IN-03 ACCEPTED) dispositioned in 10-REVIEW-DISPOSITION.md — follow-up review/fix lane decision needed before phase close (no gate impact). History: gap-closure waves 1-3 executed 2026-12-09 (10-09 corroboration, 10-10 arm-boundary suppression, 10-11 CLI argv repair); 10-10 carries a recorded TDD process deviation (bundled test+feat commits, no `.gsd/tdd-evidence/10-10/`); 10-11 held the TDD discipline (evidence `.gsd/tdd-evidence/10-11/`, one Rule-3 deviation).
CAVEAT (E-27, mechanism CLOSED offline — live pending): a live tree-watch test after 10-04 woke spuriously on a replayed `permission.asked` from an already-terminal child while the arm-time sweep correctly reported `permissions: 0` — the sweep is exonerated, the defect was in the event-replay/cursor path (WAKE-07/10-01, WAKE-09/10-07). The pilot's phase-gate criterion (MAIN-COURANTE.md, `b4e0dc3`): arming a tree watch on a root whose child has a recent permission must produce NO wake. Mechanism CLOSED offline — wake-time corroboration (10-09) + arm-boundary suppression (10-10; named two-clause acceptance test; commits `6cb9713`/`dc5f15e`/`bc3257f`) + review regressions CR-01/WR-01..04 fixed @ dd71f68; re-verification confirms Truth 1 ✓ VERIFIED. LIVE re-observation remains human item 4 after `hermes gateway restart` — never claim live. Interim supervision per the pilot: SSE `--until done` on the active child + `STATE.md` inotify + liveness probe; no `blocked` tree watch armed on the root.

## Performance Metrics

**Velocity:**
- Total plans completed: 21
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
| 09 | 5 | - | - |
| 13 | 4 | - | - |
| 14 | 4 | - | - |
**Per-Plan Metrics:**

| Plan | Duration | Tasks | Files |
|------|----------|-------|-------|
| Phase 09 P01 | 15min | 3 tasks | 5 files |
| Phase 09 P02 | 25min | 3 tasks | 3 files |
| Phase 09 P03 | 17min | 3 tasks | 5 files |
| Phase 09 P04 | 10min | 3 tasks | 6 files |
| Phase 09 P05 | 20min | 3 tasks | 2 files |
| Phase 10 P07 | ~31min | 3 tasks | 2 files |
| Phase 10 P08 | 18min | 3 tasks | 3 files |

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
- [Phase 10]: 10-01: per-watch registry + event cursor under ~/.local/state/hermes-opencode-bridge/watches/ — re-arm resumes AFTER the last delivered event (wake-once, WAKE-07/ROADMAP SC1); registry entry REPLACED per arm (generation+1, D-01); exit-status recording (status/exit_code/finished_at) never bumps generation
- [Phase 10]: 10-01: cursor is seq-primary (durable.seq) with created fallback — once any seq seen only last_seq governs (seq/created never mix); max-only advance; the SSE consumer never sorts (arrival order == resume order); missing/corrupt state reads COLD, never "all delivered" (T-10-03)
- [Phase 10]: 10-01: watch_id charset ^[A-Za-z0-9_-]+$ validated module-local in tools.py (no watcher import); herdr mode rejects watch_id; --watch-id threaded into the armed argv between --session-id and --until; registered tool count stays 10 (cancel/list tools land in 10-02)
- [Phase 10]: 10-01: state-dir persistence failures are swallowed — the exit code and the single-line payload never change (T-10-04); exit codes remain 0/2/3 only
- [Phase 10]: 10-02: generation-guarded registry takeover — a displaced waiter (older generation or stored status `cancelled`) exits 2 with additive status `cancelled`, rearm drop, labeled non-event; displacement observed at 3 points (after arm write, top of every SSE iteration BEFORE dispatch, start of every API-fallback cycle); exit codes stay 0/2/3 (WAKE-07/ROADMAP SC2, D-08)
- [Phase 10]: 10-02: `_record_exit` generation-guarded terminal record lives in the run() wrapper (moved out of main()) — a retiring process never clobbers a newer arm's entry; missing entry/generation or stored-cancelled-with-non-cancelled-status skips the write; every state-dir error swallowed (T-10-09)
- [Phase 10]: 10-02: cancel_watch marks the registry `cancelled` SYNCHRONOUSLY before any signal and SIGTERMs only a pid_alive(os.kill(pid,0))-confirmed live pid that is not already cancelled; idempotent (already_cancelled, no second signal); list_watches reports every entry with `alive` — dead pids reported never hidden, corrupt/empty registry reads as count 0 (WAKE-08)
- [Phase 10]: 10-02: plugin registers exactly 12 tools (D-02 one-way lock): cancel_watch + list_watches added; list_pending_permissions/answer_permission stay CLI-only (A5); README/COVERAGE doc contract updates (10→12, cancelled status) land in 10-08
- [Phase 10]: 10-03: tree watch (WAKE-10/ROADMAP SC6) covers the root's FULL parentID descendant closure resolved from ONE `GET /session` scan at arm time — no children route exists (D-05 live verification), so the session-list scan IS the mechanism; a child's real-enum done event wakes the ROOT watch exactly once while the contractual `session_id` stays the root and `tree.fired_session_id` names the child (E-14 field evidence: a form lived on a child while the root's /form and /permission returned [])
- [Phase 10]: 10-03: `resolve_tree` is a PURE port of scripts/session_tree.jq (12-level BFS cap, root excluded per E-19 role-split, 24h `time.updated` freshness with a missing value treated as fresh, missing parentID tolerated, cycle-terminating `seen` guard consulted BEFORE the frontier extends, every id shape-validated per T-10-12); no client, no filesystem, no clock read when `now_ms` is passed — which is what makes the seven legacy jq cases portable as offline unit tests sharing the legacy fixture values verbatim
- [Phase 10]: 10-03: coverage is STATED, never silent (D-12) — `tree.coverage` is exactly two values: `"full"` means the last scan parsed (0 descendants is legitimate) and `"degraded"` means the last attempt failed and the member set is stale or empty; a failed refresh keeps the previous members instead of shrinking the tree (T-10-15); the additive `tree` key rides on EVERY exit including cancelled/displaced (attached once by the `_run_core` wrapper, so none of the 22 dispatch return paths can forget it)
- [Phase 10]: 10-03: re-resolution cadence is arm-time scan + one scan per SSE reconnect before `_iter_sse` is re-entered + one per `session.created` (consumed with `continue` — a creation event is never terminal and never advances the cursor); replacement never append (T-10-14), throttle-free with a deterministic `session_list_attempts` count
- [Phase 10]: 10-03: `tree` is strictly additive — with the flag off the membership set is exactly `{session_id}` (byte-identical to the pre-10-03 equality check), no `tree` key is emitted, and the ten contractual payload keys keep their order with `tree` appended last; `watch_session(tree=...)` is a per-call opt-in (D-02) threading `--tree` between `--watch-id` and `--until`, herdr-rejected; tool count stays 12 and exit codes stay 0/2/3
- [Phase 10]: 10-04: arm-time sweep (WAKE-10/ROADMAP SC6, sweep half) slots between `_refresh_tree_members` and the initial root `_check_api` inside the same `if tree:` arm block — that ordering is what makes a confirmed sweep hit outrank a root that merely looks idle (blocked-before-done, Phase 9 precedence) and keeps E-14's child-session gate from being missed while the root's own `/form` returns `[]`
- [Phase 10]: 10-04: the sweep is STRICTLY READ-ONLY at arm time — only `GET /session/{id}/form` and `GET /session/{id}/permission`, never `POST .../reply`; answering a form (AF-7) and deciding a permission (GATE-01/10-06) stay out of it, asserted by `fake.posts == []` in every sweep test
- [Phase 10]: 10-04: form outranks permission on the SAME member (AF-7: the interactive gate is answered by a human today) but both counters increment, so the payload never under-reports what is pending; the owning id surfaces ONLY in `tree.sweep.hit` — the contractual `session_id` stays the root and `detail`/`next_action` never interpolate an id (T-9-02/T-10-21)
- [Phase 10]: 10-04: failure is bounded and stated, never a fabricated wake — a member whose query fails on both attempts keeps the confirmed members, marks `tree.sweep.coverage == "degraded"` and STILL ARMS; after `_SWEEP_MAX_UNCONFIRMED` (3) consecutive unconfirmed members (counter resets only on a fully confirmed member) the scan stops, so a dead service costs three members' retries rather than one client timeout each (T-10-19/D-12)
- [Phase 10]: 10-04: remote-derived ids are never trusted — every member passes `_validate_session_id_generic` (`^[A-Za-z0-9_-]+$`) BEFORE interpolation into a REST path (T-10-17), and a skipped member is stated as degraded rather than silently dropped; the root is queried exactly once per pass even under a parentID cycle that re-reaches it (`resolve_tree`'s `seen` guard absorbs the duplicate row)
- [Phase 10]: 10-04: `tree` is EXTENDED, never renamed — 10-03's `root`/`resolved`/`coverage`/`fired_session_id` keep their names, `tree.coverage` stays exactly `full` | `degraded`, the sweep rides as a nested `sweep` member after the ten contractual keys, and a non-tree payload carries no `tree` key at all; tool count stays 12, exit codes stay 0/2/3, no new CLI flag
- [Phase 10]: 10-04: stopgap retirement is this plan's exclusive ownership (E-19/E-20) — `scripts/session_tree.jq`, `scripts/form_sweep.sh` and `tests/test_session_tree_jq.py` deleted via `git rm` in the SAME plan that ships their productized replacement, so no second watcher can cover the tree and double-wake on one gate; their seven resolver cases survive as pure-Python tests in `tests/test_tree_watch.py` (ported by 10-03) and were deliberately NOT re-added, which is why the offline suite reads 180 → 173 after the deletion
- [Phase 10]: 10-05: WAKE-11 stale liveness poller (ROADMAP SC7) — a frozen session (`time.updated` age strictly > `stale_after_ms`, default 1800000) wakes as additive status `stale` on exit 2 with a `stale` object `{age_ms, threshold_ms, last_updated, source}`; `matched` null, `rearm` drop, `detail` "no update for N min (frozen?)"
- [Phase 10]: 10-05: stale age is wall-clock epoch ms (`_now_ms()`), never `time.monotonic` — the poll cadence uses monotonic only and never stores it as a liveness value (the server `time.updated` is wall-clock epoch and monotonic is incomparable; Research Pattern 4)
- [Phase 10]: 10-05: displacement is checked FIRST in `_stale_eval` so a cancelled/replaced watch exits 10-02's labeled `cancelled` non-event, never `stale` (10-02 ordering preserved); a missing or unreadable timestamp is the FRESH default (`source` none|error, `is_stale` False) — a failed liveness read never fabricates a frozen wake (D-07)
- [Phase 10]: 10-05: heartbeats tick the poller but never reset `last_updated` (they prove server liveness, not session liveness); tree staleness is ROOT-only — `_stale_state` is always called with the root `session_id`, never a descendant's timestamp; liveness reads are isolated from the SSE error budget so a dead endpoint ends the run via the deadline, not the error limit
- [Phase 10]: 10-05: `--stale-after-ms` (default 1800000, clamp 1000..86400000, exit 3 on invalid) is parsed first in `watch_session` and validated identically in the watcher CLI so tool and CLI can never disagree; `stale` joins `tools._WATCH_STATUSES` OpenCode-only (herdr rejects it before any probe); the `stale` object rides after the ten contractual keys guarded by `if result.get("stale")`, registry stays 12 tools, `_subscription_types()` stays 5, exit codes stay 0/2/3
- [Phase 10]: 10-05: Task 3 hit an unexpected GREEN (Task 1 already shipped the full detector and precision comments) — no RED evidence was fabricated; three pins were mutation-verified to have teeth and committed as regression pins (the 10-04 precedent); the plan's `_finish(code, result)` closure does not exist in the shipped code, so the stale closures and `except _StaleTick` were placed in `_run_watch` (the real main-loop site), documented as a deviation
- [Phase 10]: 10-06: GATE-01 permission gate answering — a pinned-safe `permission.asked` is checked (`GET /session/<sid>/permission/<rid>`, E-21) then auto-answered `once` with exactly one POST (body `{"decision":"once"}`, no wake); the run's terminal wake carries the additive tail `gate`/`auto_answered`/`permission_id` AFTER the ten contractual keys, after `tree` and after `stale`
- [Phase 10]: 10-06: the safe-class matcher is fail-closed at HEAD — `SAFE_CLASS_PINNED = False` + `SAFE_ACTIONS = {}` deny every shape (byte-for-byte exact action+resources, no normalization); A1 (live safe-class values) is UNOBSERVED (field_verify found no pending request), so the pin stays off and every permission escalates — a fabricated allowlist is invalid
- [Phase 10]: 10-06: check-before-answer at every POST site — a 404 state GET is resolved-elsewhere (no POST, no wake), a POST answering 404/409 is skipped (no retry), a duplicate request id posts at most once per arc, and the per-arc cap `_PERMISSION_MAX_AUTO_ANSWERS = 5` escalates the sixth instead of answering
- [Phase 10]: 10-06: `always` and `reject` are PO-only and reachable ONLY through the `answer-permission` CLI (plugin-authored notes: `always` persists project allow rules, `reject` also rejects sibling requests); the waiter's decision is the literal `once`; AF-7 (no auto-answering forms) unchanged — a form gate wakes `blocked` with `gate: "form"` and zero POSTs
- [Phase 10]: 10-06: arm-time tree handoff supersedes 10-04's read-only sweep guidance for a PERMISSION hit only — a safe descendant permission is answered `once` + the sweep re-runs once, a destructive one escalates with zero POSTs, a FORM hit keeps 10-04 byte-for-byte; the `tree.sweep` key set is never mutated (a re-pass replaces the dict wholesale)
- [Phase 10]: 10-06: `answer-permission`/`list-permissions` are CLI subcommands widening the `sys.argv[1]` dispatch beside `watch` — `plugin/__init__.py` untouched, registered-tool count stays 12 (D-02 one-way lock); request ids fullmatch `^per[A-Za-z0-9_-]*$` before interpolation (T-10-29)
- [Phase 10]: 10-07: replay catch-up wired in _run_watch (no phantom _finish; 10-04/05/06 precedent) — catch-up arm, _dispatch extraction and replay consumption after the fail-fast session check, before tree refresh and /event opens
- [Phase 10]: 10-07: cursor is the single dedup authority for the WAKE-09 concurrency edge — replay batch consumed to completion before /event opens; a recovered terminal event exits before the stream opens
- [Phase 10]: 10-07: catchup/catchup_reason ride on EVERY wake, clamped to closed enum sets (_CATCHUP_MODES/_CATCHUP_REASONS); compact JSON separators keep the 1000-char concise-mode budget after the additive tail
- [Phase 10]: 10-07: A2 re-probed live through production code — route live and SSE (head marker seq 1196) but zero stored entries; replay stays best-effort, state check authoritative (SC4 delivered as stated degradation)
- [Phase 10]: 10-07: E-27 remains OPEN — this plan's replay is root-only by design and does not address the live-stream/cursor tree-mode defect; gate criterion tracked to closure outside WAKE-09
- [Phase 10]: 10-07 closeout correction (orchestrator): the closeout left the frontmatter progress block carrying the upstream-derivation-bug signature (completed_phases 8 > total_phases 4, percent re-derived plans-based to 92) and the position/status/note/last_activity_desc lines still describing 10-06 — progress block restored to the frozen orchestrator-owned snapshot (4/1/13/5/25) and those lines corrected to 10-07; resume file re-pointed to 10-08-PLAN.md. Exec hands must NEVER run `gsd_run query state.*` writes (project_notes; .planning/bugs/2026-12-08-upstream-gsd-core-progress-derivation.md)
- [Phase 10]: 10-08: route ledger lives with the plugin (plugin/COVERAGE.md) — the living route contract, never a phase capability matrix; moved by a single `git mv` so history follows; permission-reply row scoped to GATE-01/D-10 (safe-class `once` only), forms never auto-answered (AF-7); session abort stays OPT-OUT
- [Phase 10]: 10-08: both READMEs publish exactly 12 tools (D-02 one-way lock); answer-permission/list-permissions documented as tools.py CLI subcommands beside `watch`, never registered; watcher flags --watch-id/--tree/--stale-after-ms and statuses stale/cancelled on exit 2 (codes stay 0/2/3) documented strictly from the shipped-contract inventory
- [Phase 10]: 10-08: gateway reload (`hermes gateway restart` + `hermes gateway status`) is the one MANUAL deploy step — documented, never run by the executor; terminated-waiter notify caveat recorded (status `cancelled`, `rearm: "drop"`, cancel_watch already recorded synchronously — a stray notification has no live watch behind it)
- [Phase 10]: 10-08: deployment gate runs twice — before the docs edits (Task 1, verification-only so no commit) and after them (Task 3), because docs live under plugin/; the acceptance proof post-dates every tracked change (diff empty, count 12 both trees, suite 242/16)
- [Phase 10]: verification verdict **gaps_found** (5/7 must-haves, report `10-VERIFICATION.md`) — two gaps, both root-caused to event ≠ state in the permission-gate/cursor path: SC1/WAKE-07 stale-event re-fire not structurally prevented (live evidence E-27/E-29; missing wake-time pending-list corroboration + tree-mode re-delivery suppression, each with named acceptance tests) and SC5/GATE-01 answer path dead at the real `__main__` dispatch (CR-01 verifier-reproduced: exit 2 before any HTTP; WR-05's source-text test enshrines the broken shape; missing `sys.argv[2:]` + subprocess-level CLI tests). SC2/SC3/SC4/SC6/SC7 independently confirmed (suite 242/16, 12 tools both trees, diff empty, installed-tree load probe, stopgap trio deleted, constants). WR-01..04 + IN-01..05 catalogued for the gap-closure planner
- [Phase 10]: #2388 revert applied — all six phase-10 requirement IDs reverted Complete→pending (`2da830d`, REQUIREMENTS table → "Gaps Found"); they re-complete only after gap closure + re-verification. Do NOT re-mark them during execution hands
- [Phase 10]: phase-end regression gate PASSED (133 passed / 10 skipped over the four phase-9 test files; adapted command = project verbatim interpreter, because the workflow's language sniff has no pytest.ini arm and would fall through to `true`)
- [Phase 10]: security hook routing note — `workflow.security_enforcement=true` + no `10-SECURITY.md` → `/gsd-secure-phase 10` before proceeding; four human-verification items pending (manual `hermes gateway restart`+`status` reload, A1 safe-class pinning, A2 live recovery observation, live opt-in suites post-reload)
- [Phase 10]: routing = present-route (gaps_found) → NO `update_roadmap`, phase stays pending; next workflow `/gsd-plan-phase 10 --gaps` is NOT auto-chained per the standing user directive ("do not re-plan") — SUPERSEDED same day: the user lifted the no-replan directive for the gap-closure run and asked for plan → execute → re-verify until passed
- [Phase 10]: gap re-plan (chunked, serial): outline overwritten for gap scope (`387aaca`); plans 10-09 (wake-time corroboration, wave 1), 10-10 (tree-mode suppression, wave 2, depends 10-09), 10-11 (CLI argv repair, wave 3 — serialization bump for `tests/test_permission_gate.py` overlap, outline note authoritative); WR-04 folded into 10-09; WR-01..03/IN-01..05 out of gap scope; no requirement row flips
- [Phase 10]: checker converged in 3 iterations (1B+1W → 0B+2W → 0B+0W+1I); the iteration-2 stall heuristic misfired on a counting artifact (composition improved: the blocker was resolved and verified) — the revision round was executed per the user's iterate-until-pass directive (documented deviation); the iteration-3 advisory (README "arm boundary" phrase must appear twice for the ≥2 gate) is passed to the 10-10 executor
- [Phase 10]: step-13b deviation — STATE.md edited directly; NO `gsd_run query state.*` writes (progress-derivation bug, `.planning/bugs/2026-12-08-upstream-gsd-core-progress-derivation.md`); frontmatter progress frozen at 4/1/13/5/25; ROADMAP updated via `roadmap.annotate-dependencies` only (annotations; no checklist rows added for the new plans — execute-phase discovers plans from disk)
- [Phase 10]: auto-advance armed — `workflow.auto_advance=true` + the user's iterate-until-pass directive → chain into `/gsd-execute-phase 10 --gaps-only` (GAPS_EXEC_FLAG #3297); the security routing note stands (`/gsd-secure-phase 10` before the phase gate; no `10-SECURITY.md` exists)
- [Phase 10]: 10-09: wake-time pending-list corroboration (WAKE-07/CR-02/E-29 gap closure) — before ANY permission escalation wake (in-stream `_dispatch` + arm-time tree sweep) the watcher re-reads BOTH pending-list routes (`GET /session/<sid>/permission` + `GET /permission/request`) via `_corroborate_permission_pending`/`_pending_list_carries_request`; "empty" ONLY when both are confirmed-readable and neither carries the id → no wake, cursor advances, keeps listening; "present" on either → escalate unchanged (zero POSTs); ANY unreadable/non-list route → escalate (fail-closed, T-10-48/49); corroboration is GET-only, never raises, ids validated before any request
- [Phase 10]: 10-09: WR-04 — the per-arc auto-answer cap reads `perm_state["answer_count"]` (incremented ONLY on an actual "answered" outcome), not `len(answered)`; the answered set stays the pure per-id dedupe (T-10-31); resolved/skipped gates never consume the cap
- [Phase 10]: 10-09: arm-time suppression re-sweeps exactly ONCE (wholesale `tree.sweep` dict replace, key set never mutated — 10-06 contract) and falls through to the root `_check_api` when nothing remains; form hits are never corroborated (AF-7); suppression clears `permission_id` so no stale gate tail rides a later terminal wake
- [Phase 10]: 10-09 closeout — `requirements-completed` stays EMPTY for WAKE-07 (#2388 revert stands; the row flips only after green re-verification); ROADMAP progress updated via `roadmap.update-plan-progress 10` (plan_count 11 / summary_count 9, In Progress — no decline); STATE.md edited directly (NO `gsd_run query state.*` writes — progress-derivation bug); frontmatter progress frozen at 4/1/13/5/25; execution baseline 242 → 253 passed / 16 skipped; windows-ledger deviation entry appended (Rule-1 `tests/test_watcher.py` seed)
- [Phase 10]: 10-11: permission CLI repaired at the real `__main__` entry (GATE-01/CR-01 gap 2 closed offline) — both permission mains default `argv` to `sys.argv[2:]` and the dispatch passes `sys.argv[2:]` explicitly (watch branch untouched); `_PermissionCLIParser` (shared by both parsers) overrides argparse `error()` → exactly one JSON line (`status: error`) + SystemExit(3); total exit contract: 0 + one parseable JSON line on success, 3 on EVERY error including usage errors; `--help` keeps 0; error returns 2→3 in the id-validation and HTTPStatusError branches only (watcher {0,2,3} surface untouched)
- [Phase 10]: 10-11: WR-05 source-scan test replaced by behavioural dispatch proof (`test_cli_subcommands_dispatch_without_a_source_scan`); two exit-2 assertions rebased to 3 with no route/body/payload change; 12 new subprocess tests in `tests/test_permission_cli.py` (temp HOME + ephemeral-port ThreadingHTTPServer stub + `stub-pw` leak guard + stdlib-only); README CLI block and watcher escalation guidance executed character-for-character (docs-drift guard: unknown placeholder tokens fail loudly)
- [Phase 10]: 10-11 closeout — TDD discipline held per 10-09 precedent (separate RED→GREEN commits per task; evidence `.gsd/tdd-evidence/10-11/`, RED records validated RED_EVIDENCE_OK); one Rule-3 deviation (WR-05 replacement pulled forward into T2 GREEN — the dispatch fix made the source-substring assertion unsatisfiable by construction and the suite had to stay green at the task boundary); execution baseline 269 → 281 passed / 16 skipped (floors grew only, +12 = exactly the new tests); tool count 12; `watcher.py`/`__init__.py`/`schemas.py` clean; REQUIREMENTS.md untouched (GATE-01/WAKE-07 stay pending until green re-verification); live re-observation (E-21/E-27 after gateway reload) remains a human/UAT item
- [Phase 10]: re-verification verdict **human_needed** (7/7 must-haves, 0 behavior-unverified; gaps_remaining [], regressions []) — report 10-VERIFICATION.md (verified 2026-12-09T21:52:53Z). Both gaps CLOSED with independent evidence: SC1/WAKE-07 (wake-time two-route corroboration 10-09 + tree-mode arm-boundary suppression 10-10 + named acceptance tests E-27/E-29; review regressions CR-01/WR-01..04 fixed TDD @ dd71f68, suite floor 281→286 = exactly +5 regression tests) and SC5/GATE-01 (__main__ argv[2:] dispatch 10-11; verifier re-reproduced both subcommands at the real entry: exit 3 + one parseable JSON line, pre-fix exit 2 + empty stdout; 12 subprocess tests; WR-05 source-scan replaced by behavioural proof). Phase-09 regression gate 133/9 green; tool count 12; debt-marker scan clean; installed tree differs (4 files) — sync/reload = human item 1
- [Phase 10]: #2388 revert condition met (gap closure + green re-verification) → all six phase-10 requirement IDs flipped back to Complete in REQUIREMENTS.md (table rows + list checkboxes). Scope decision: the checkpoint scoped the flip to the two gap IDs (WAKE-07/GATE-01), but the blanket revert hit all six and this re-verification covers all six (7 truths ↔ WAKE-07..11 + GATE-01; verifier Requirements Coverage: all ✓ SATISFIED); the WAKE-08/09/10/11 rows were stale "Gaps Found" from the revert despite prior-round verification. Live-service observations remain human-gated behind the gateway reload (TEST-03/Phase-12 scope)
- [Phase 14]: 14-CONTEXT locked (25a12ad): `read_session_messages` tool (12→13), single `GET /session/{id}/message` per call, strict `_validate_session_id` gate before interpolation, verbatim text (`full_text` default true; false = single-line-safe view, never truncation), `"\n"` multi-part separator pinned by held-out test, newest-ASSISTANT selection with NO finish gate (SPEC governs, differs from `_extract_final_text`), synthetic `idle` always excluded, `role` default `all`, client-side `limit` slice (default 5, integer-only), structured `{"status": error|empty|ok}` shapes per existing convention — D-01..D-12; tool-count lock 12 superseded to 13 by DOE-08
- [Phase 14]: planning complete (chunked serial, file-overlap forced waves 1→4) — outline 14-01 (tool + Wave-0 harness + count 12→13), 14-02 (last_text_only + full_text + "\n" separator backstop), 14-03 (include_tool_parts + role + param precision), 14-04 (docs four-wide + repo-boundary gate); checker converged iteration 2/3 (0B/0W/0I — iteration 1: 3 warnings = validation records on 31 commands, 14-04 count-free parenthetical + merge-base gate rebased onto BASE=ec044b3, research RESOLVED markers — fixed in 8d5e5b2); gates: requirements coverage 8/8 DOE, decision coverage 12/12, verify-command-paths + verify-failure-directions clean (31 targets); suite floor arithmetic 332→348→355→359→364→369/16 skipped; step-13b deviation: STATE.md edited directly (NO `gsd_run query state.*` writes)
- [Phase 10]: phase gate — offline verification green but verdict human_needed → phase NOT marked complete (ROADMAP Phase-10 checkbox stays "[ ]"; milestone table via `roadmap update-plan-progress 10`: plan_count 11 / summary_count 11 / status In Progress — command reported no changes needed). Next workflow: /gsd-verify-work 10 (human UAT, then re-run verify until passed). Security routing note stands (`security_enforcement=true` + no `10-SECURITY.md` → optional `/gsd-secure-phase 10` before close; the pre-verification hook check resolved skip). Follow-up review/fix lane for carried findings needs a user decision before phase close

### Pending Todos

- [2026-12-06] [tooling] Prevent throwaway wrapper scripts; add generic tool dispatcher — [todo file](.planning/todos/pending/2026-12-06-generic-tool-dispatcher-no-throwaway-wrappers.md) — Needs TBD — define before implementation:.
- [2026-12-06] [tooling] Subscribe to OpenCode events with session watcher and wake-up on fire — [todo file](.planning/todos/pending/2026-12-06-opencode-event-subscription-watch-and-wakeup.md) — Needs TBD — define before implementation:.
- [2026-12-06] [tooling] Resume HERDR OpenCode session by session ID — [todo file](.planning/todos/pending/2026-12-06-resume-herdr-opencode-session-by-session-id.md) — Needs TBD — define before implementation:.
- [2026-12-06] [tooling] "watch_session: wake immediately when armed after session is already done/blocked" — [todo file](.planning/todos/pending/2026-12-06-watch-session-initial-state-wake-gitea-issue-5.md)
- [2026-12-07] [tooling] Desktop watcher status view in plugin — [todo file](.planning/todos/pending/2026-12-07-desktop-watcher-status-view-in-plugin.md)
- [2026-12-07] [tooling] Gateway wake queue — SQLite wake_requests + single tracked relay process — [todo file](.planning/todos/pending/2026-12-07-gateway-wake-queue-relay.md)
- [2026-12-07] [tooling] watch_session spawns an untracked waiter, so no wake ever fires — [todo file](.planning/todos/pending/2026-12-07-watch-session-untracked-waiter-no-wake.md)

### Blockers/Concerns

- [2026-12-09] [E-27, mechanism CLOSED offline — live re-observation PENDING] Tree watch wakes spuriously on replayed history: `watch --session-id <root> --tree --until blocked` exited immediately on `fired_event: permission.asked` naming an already-terminal child, while the arm-time sweep reported `{checked: 9, forms: 0, permissions: 0, coverage: "full"}`. Tree resolution worked (`resolved: 8`, `coverage: "full"`); the WAKE-07 cursor did not suppress the replayed event in tree mode. The 10-04 sweep is exonerated (it found nothing and fabricated no wake). Owner: the event-replay/cursor path — WAKE-07 (10-01) and WAKE-09 (10-07), not the sweep. Gate criterion from the pilot (`.planning/MAIN-COURANTE.md`, `b4e0dc3`): **arming a tree watch on a root whose child has a recent permission must produce no wake.** Mechanism CLOSED offline by 10-10 (arm-boundary suppression, commits `6cb9713`/`dc5f15e`/`bc3257f`, named two-clause acceptance test); re-verification (2026-12-09T21:52Z) confirms Truth 1 ✓ VERIFIED; LIVE re-observation still PENDING after `hermes gateway restart` (human item 4) — never claim live verification. Interim supervision per the pilot: SSE `--until done` on the active child + `STATE.md` inotify + liveness probe; no `blocked` tree watch armed on the root.

### Quick Tasks Completed

| # | Description | Date | Commit | Directory |
|---|-------------|------|--------|-----------|
| 261211-wtn | Fix issue #7 smoke test cleanup: tab-close scoped to smoke agent instead of workspace close | 2026-12-12 | 648291a | [261211-wtn-fix-issue-7-smoke-test-cleanup-replace-w](./quick/261211-wtn-fix-issue-7-smoke-test-cleanup-replace-w/) |
| 261212-byt | WR-01 hardening: reject bool timestamps in is_terminal | 2026-12-12 | 7e64432 | [261212-byt-wr-01-hardening-reject-bool-timestamps-i](./quick/261212-byt-wr-01-hardening-reject-bool-timestamps-i/) |
| 261212-czy | Disposition 6 Phase-13 review findings: 4 fixed (WR-01/IN-01/IN-02/IN-03), 2 deferred (IN-04/IN-05), 0 open | 2026-12-12 | 07ae2d1 | [261212-czy-phase-13-review-disposition-wr-01-fixed-](./quick/261212-czy-phase-13-review-disposition-wr-01-fixed-/) |

## Deferred Items

| Category | Item | Status | Deferred At | Milestone |
|----------|------|--------|-------------|-----------|
| *(none)* | | | | |

## Session Continuity

Last session: 2026-12-12T14:30:00.000Z
Stopped at: Phase 14 complete, ready to verify Phase 10
Resume file: .planning/phases/14-read-only-session-messages-tool/14-01-PLAN.md
