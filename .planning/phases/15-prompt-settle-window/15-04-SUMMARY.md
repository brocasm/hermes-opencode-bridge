---
phase: 15-prompt-settle-window
plan: 04
subsystem: plugin-docs
tags: [docs, contract-test, coverage-ledger, final-gates]
requires: [15-01, 15-02, 15-03]
provides: [prompt_session documented contract, herdr-only no-REST-prompt pin, 14-tool docs parity, phase-15 gate evidence]
affects: [plugin/README.md, README.md, plugin/COVERAGE.md, tests/test_prompt_session.py]
tech-stack:
  added: []
  patterns: [additive coverage-ledger extension, baseline-interpreted grep gates]
key-files:
  created: [.gsd/tdd-evidence/15-04/t3-gates.txt, .planning/phases/15-prompt-settle-window/15-04-SUMMARY.md]
  modified: [plugin/README.md, README.md, plugin/COVERAGE.md, tests/test_prompt_session.py, .planning/ROADMAP.md, .planning/STATE.md, .planning/REQUIREMENTS.md]
decisions:
  - Docs state residual race and observability-only causality verbatim in substance (D-04); never claim "no delegation" certainty
  - Gate 5 watcher-import grep interpreted against baseline (7 pre-existing watch_session imports before == after, 0 new in prompt_session) — literal == 0 cannot hold against the shipped baseline
  - state.* verbs skipped per orchestrator directive (upstream derivation bug); ROADMAP/STATE updated by direct edit
metrics:
  duration_minutes: 6
  completed: 2026-12-15
  tasks_completed: 3
  tasks_total: 3
status: complete
actuals:
  tokens: 7120
  tasks: 3
  commits: 7
commits: 7
plan_head_before: 2f30d105bf6d12601cb364a01ea2af9c6126a976
plan_head_after: 8deec3cacccbe89162d65fd070b1b609a258691b
---

# Phase 15 Plan 04: Docs, Coverage Ledger, Herdr-Only Contract Test and Final Gates Summary

**One-liner:** `prompt_session` documented end-to-end (settle window, residual race, observability-only causality, child enumeration/inconclusive, read-only guarantee, herdr-only/api-unchanged), 14-tool docs parity across root README + plugin README + COVERAGE ledger, zero-POST contract pinned by a named test, and all final phase gates captured green.

## What Was Built

### Task 1 — plugin/README.md contract documentation (commit 071851f)
- Full `## prompt_session` section before `## close_session`: parameters (agent_name/session_id required pair, prompt verbatim single argv token, `settle_timeout_ms` default 3000 positive-int-only validated before any herdr call), bounded 250 ms settle loop semantics (deadline checked before sleep, sleep clamped, equality not settled, null before never settles, poll failures degrade to timeout), additive response fields (`state_change_seq_after`, `agent_status`, `settled`, timeout-only `reason:"settle_timeout"`, session_id additive backfill never overwritten), child enumeration (one post-loop `GET /session`, fresh outcome-falsy parentID children as `fresh_children` [{id,agent,title}] newest-first, single child still an array, inconclusive on absence/failure/no-id — never "no delegation"), **residual race** (child may appear after the window; callers must **re-enumerate** before re-prompting), **observability-only causality** (any activity bumps `state_change_seq` — **not prompt-specific**), read-only guarantee (one prompt + N get polls + one GET /session, zero POSTs, no gate auto-answer), herdr-only with launch/resume exception and api mode unchanged.
- Layout line `registering 14 tools`; Tools-list bullet after watch_session; tool baseline `must be **14**` with phase-15 D-01 supersession note; suite baseline refreshed to **410 passed / 16 skipped**; CLI-siblings registration count thirteen→fourteen.

### Task 2 — root README + COVERAGE ledger + contract test (commits 9d88933, 7e669c0, d1f3e34)
- `test_prompt_session_never_posts_to_rest_api` (tests/test_prompt_session.py): full success call (settled + fresh child served) asserts `posts == []`, `get_paths == ["/session"]`, no recorded path carries `"/prompt"` or `"/session/"` shape, exactly one herdr prompt, all other herdr calls reads. **Result: passed GREEN on first run** — expected, the test pins already-shipped herdr-only behavior (no tdd flag on this task); recorded as actual, not fabricated.
- Root README.md: Overview `with 14 tools`, `## Tools (14)`, prompt_session inserted as item 8 after watch_session with items 9–14 renumbered (no duplicates/gaps), structure comment `(14 tools)`, offline-suite baseline `410 passed, 16 skipped`, tools.py line count 2230→2449 and tests line 373→410 refreshed to measured values.
- plugin/COVERAGE.md extended **additively**: `session list (GET /session)` row now names the prompt_session child scan (one read-only GET after the settle loop, parentID/outcome-falsy fresh children, inconclusive on absence/failure, never writes); `session prompt (POST /session/{id}/prompt)` row names the herdr-first resume exception (never calls the REST prompt route, pinned by the new test). Phase-14 read_session_messages wording preserved verbatim (untouched row).

### Task 3 — final gates + evidence (commit 8deec3c)
All gates captured in `.gsd/tdd-evidence/15-04/t3-gates.txt`:
1. **Tool count: 14** ✓ (installed tree untouched — no writes under `/root/.hermes/plugins/hermes-opencode-bridge/`)
2. **Full offline suite: 410 passed, 16 skipped, 0 failed** ✓ (floor ≥410/16 met exactly)
3. **Contract-regression slice: 242 passed, 10 skipped** ✓ (launch/watch/tree/forms/answer/read contracts unchanged — WAKE-19)
4. **Docs parity** ✓ — prompt_session ≥1 hit (6), `must be **14**` ==1, no stale `13 tools`/`Tools (13)`/`must be **13**` in either README, `settle_timeout_ms` default 3000 documented and present in PROMPT_SESSION_SCHEMA, all required concepts present (fresh_children, inconclusive, residual race ×2, re-enumerate, not prompt-specific)
5. **API neutrality** ✓ — `test_prompt_session_never_posts_to_rest_api` + WAKE-18 request-log test green; watcher-import grep: **7 matches at plan-head ledger == 7 at HEAD, 0 inside prompt_session** — all pre-existing watch_session lazy imports (tools.py L693–2265); D-06 intent (no NEW watcher import) satisfied. The plan's literal `== 0` cannot hold against the shipped baseline; baseline interpretation documented in the evidence file.
6. **Repo boundary** ✓ — explicit pathspec commits only; `.planning/config.json` never staged (0 hits); PM-owned files untouched by the executor (commits 4791a9a/4d470b9 touching ORCHESTRATION_LOG.md are PM journal commits made by the orchestrator, noted in the evidence file); working tree clean after evidence commit.

**No gate failed; no waiver issued.**

## Requirements Covered

- **WAKE-17** — timeout never raises, never blocks past the bound: documented + pinned by existing settle tests (slice green)
- **WAKE-18** — polling strictly read-only: new zero-POST contract test + docs read-only guarantee section
- **WAKE-19** — docs state residual race + api mode unchanged + untouched contracts: plugin/README section + root README + COVERAGE ledger; regression slice green
- All three marked complete via `gsd_run query requirements.mark-complete` (ready-ids gate passed first).

## Commits

| Hash | Message |
|------|---------|
| 071851f | docs(15-04): document prompt_session settle window and residual race |
| 9d88933 | test(15-04): pin prompt_session herdr-only no-REST-prompt contract |
| 7e669c0 | docs(15-04): publish 14 tools in root README |
| d1f3e34 | docs(15-04): extend coverage ledger with prompt_session child scan |
| 8deec3c | chore(15-04): capture phase 15 final gate evidence |

Ledger-measured `commits: 7` from `2f30d10..8deec3c` — includes 2 PM journal commits (4791a9a, 4d470b9) made by the orchestrator inside the range; executor commits are the 5 above. The docs/SUMMARY commit lands after measurement.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Docs accuracy] plugin/README.md CLI-siblings registration count "thirteen" → "fourteen"**
- **Found during:** Task 1 stale-count sweep
- **Issue:** The count statement became false once prompt_session registered as the 14th tool; T-15-12 forbids stale claims.
- **Fix:** Updated to "fourteen" (same sentence, same intent — CLI siblings remain unregistered).
- **Files modified:** plugin/README.md · **Commit:** 071851f

**2. [Rule 2 - Docs accuracy] Root README tools.py line count 2230→2449 and tests count 373→410**
- **Found during:** Task 2 (plan allowed touching tools.py line count "only if unchanged text allows")
- **Issue:** Both figures were stale; the structure block is read as fact by callers (T-15-12).
- **Fix:** Refreshed to measured values (wc -l tools.py = 2449; suite = 410 passed/16 skipped).
- **Files modified:** README.md · **Commit:** 7e669c0

### Process deviations (directive-driven, not bugs)

**3. state.* verbs skipped** per orchestrator directive (upstream bug `.planning/bugs/2026-12-08-upstream-gsd-core-progress-derivation.md`): ROADMAP.md progress (Plans 4/4, 15-04 checked, progress row 4/4) and STATE.md `stopped_at`/`last_updated`/`last_activity_desc` updated by direct edit. The frozen orchestrator-owned progress block was NOT touched. Master phase-15 checkbox left unchecked pending /gsd-verify-work (mirrors phase-10 pattern: plans complete, phase In Progress until verify).

**4. Gate 5 watcher-import baseline interpretation** — see Task 3 item 5; documented in evidence, not a waiver.

**5. Evidence file needed no `git add -f`** — `.gsd/tdd-evidence/` is tracked in this repo (confirmed via `git check-ignore`: not ignored).

**6. T2 test GREEN immediately** — the plan carries no tdd flag on Task 2 and the test pins shipped behavior; first-run pass recorded as actual result.

## Known Stubs

None.

## Threat Flags

None — no new network endpoints, auth paths, or trust-boundary surfaces; docs-only + one offline test.

## Deferred Items (PO/deploy-owned)

- **Installed-tree sync:** rsync repo → `~/.hermes/plugins/hermes-opencode-bridge/` + `hermes gateway restart` from a shell OUTSIDE the gateway process — deferred to PO/deploy (never done by executor; installed tree untouched this plan).

## Self-Check: PASSED

All task files present and non-empty; all 5 executor commits verified as ancestors of HEAD; evidence file non-empty and contains "passed". Working tree clean after the docs commit (SUMMARY/ROADMAP/STATE/REQUIREMENTS committed explicitly by pathspec).