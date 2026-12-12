---
phase: 14-read-only-session-messages-tool
plan: 04
subsystem: hermes-opencode-bridge plugin (documentation surfaces + phase gate)
tags: [phase-14, read-session-messages, doe-08, doe-01, docs, repo-boundary, neg-5, neg-6, rsync-only, final-gate]
requires:
  - phase: 14-read-only-session-messages-tool
    plan: 03
    provides: "shipped read_session_messages contract (13 registrations, 37 named tests, suite 369/16) — the documented behavior source for this docs slice"
provides:
  - "plugin/README.md — 13-tool layout line, Tools-list bullet, full ## read_session_messages section (parameters/defaults, both shapes, ordering/idle rules, both full_text modes, both limitations, errors), must-be-13 tool baseline, measured 369/16 suite baseline"
  - "plugin/COVERAGE.md — single session-messages route row extended (WAKE-12/13-03 reason retained verbatim + read_session_messages tool-surface clause)"
  - "README.md (root) — 13 tools in both count locations, capability list extended, Tools (13) list with item 13, refreshed 369/16 baselines"
  - ".gsd/tdd-evidence/14-04/t3-gates.txt — captured output of every final gate (disk-only; see Deviations #4)"
affects: []  # docs-only plan; no consumer code touched
tech-stack:
  added: []
  patterns:
    - "doc-surface four-wide sync (plugin README, plugin COVERAGE, root README, rsync-only installed copy) with grep-based count gates"
    - "extend-never-replace route-ledger rows (WAKE-12 reason survives alongside the new tool clause)"
key-files:
  created: [.gsd/tdd-evidence/14-04/t3-gates.txt]
  modified: [plugin/README.md, plugin/COVERAGE.md, README.md]
decisions:
  - "Documented behavior is exactly what 14-01..14-03 shipped — A1 (nested time.created), A2 ({name, status} from state.status), A3 (role all = assistant+user only, idle excluded), D-01 (single \\n separator, verbatim), D-02 (full_text never truncates), Pitfall 7/10 (both limitations stated explicitly)"
  - "Rule 2 consistency fixes inside declared doc files: plugin/README.md CLI-siblings note 'twelve'→'thirteen'; root README '## Tools (12)'→'## Tools (13)' + item 13 added; root README stale '242 passed' baselines (2 locations) → measured 369 — each directly contradicted the newly published count and would have left the docs self-inconsistent"
  - "Evidence artifact t3-gates.txt is disk-only: the repo's untracked .gsd/.gitignore ('*') ignores all of .gsd/ and the GSD shim refused to stage the ignored path (staging_failed, surfaced per SDK guidance — not retried, not bypassed); consistent with the 14-02/14-03 disk-only precedent"
  - "Installed tree (~/.hermes/plugins/hermes-opencode-bridge) never touched: recorded read-only via diff -rq; drift is exactly the five phase-tracked plugin files (pre-deployment state); rsync + human reload remains the PO-owned deploy step"
metrics:
  duration_minutes: 6
  completed: "2026-12-12"
  tasks_completed: 3
  files_created: 1
  files_modified: 3
status: complete
actuals:
  tokens: 4445
  tasks: 3
  commits: 2
requirements-completed: [DOE-08, DOE-01]
commits: 2
plan_head_before: 662352a5241e1384bdd2097ce8ee2f12b9d39f24
plan_head_after: a53a7733fc511fd4776678e89ab745a522ee8657
---

# Phase 14 Plan 04: Read-Only Session Messages Tool (docs four-wide + final phase gate) Summary

**One-liner:** The shipped `read_session_messages` tool is now published across all tracked doc surfaces at the correct count (13) — plugin README (layout line, Tools bullet, full parameter/behavior/limitation section, refreshed baselines), COVERAGE route-ledger row (extended, WAKE-12 reason retained), root README (both count locations + Tools list) — and the phase-wide final gate is green and recorded: 13 registrations, 369 passed / 16 skipped, all 11 AC-pinning named tests present, zero repo-boundary violations (NEG-5), handler persists nothing (NEG-6), installed tree untouched (rsync-only).

## What was built

### Task 1 — `plugin/README.md` (commit `1f32ec2`)

- **Layout line (:7):** `register(ctx)` registering **13** tools (was 12).
- **Tools overview list:** new bullet after `pilot_workflow` — `read_session_messages` one-liner (newest-first, read-only, one GET, idle excluded, verbatim text; optional `last_text_only`, `role`, `include_tool_parts`).
- **New `## read_session_messages` section** (end of file, `## close_session`/`## oneshot_session` shape: signature line + `### Parameters` + `### Behavior`), documenting exactly what 14-01..14-03 shipped:
  - Parameters with exact defaults: `session_id` (required, strict `^ses_[A-Za-z0-9_-]+$` gate before any request, zero requests on invalid shape), `limit` 5 (client-side slice; bool/float/string/≤0 → structured error), `role` `"all"` (closed set; `last_text_only` ignores it), `last_text_only` false, `include_tool_parts` false, `full_text` true.
  - Behavior: exactly one `GET /session/{id}/message`, no query params/pagination/retry/polling, GET-only (never aborts/closes/prompts/replies); full-mode shape `{status, session_id, messages:[{id, role, created, text}], count}` newest-first by `(time.created, id)` desc, stable by id on equal timestamps; `created` from nested `time.created` or `null` (A1 — never fabricated); synthetic `idle` + all non assistant/user types excluded in every mode (A3); multi-text-part concatenation in server order with single `"\n"`, verbatim (D-01); empty session → `messages: []`, `count: 0`.
  - `include_tool_parts: true` → per-message `tool_parts` of `{name, status}` in server order, `status` from `state.status` when `state` is an object else `null` (A2); key absent entirely when false.
  - `last_text_only: true` → exactly five keys `{status, session_id, text, created, message_id}`, newest assistant text even when the last message is a user message/idle row/tool-only turn; no assistant text → exactly `{status: "empty", session_id}` (NEG-3).
  - `full_text` both modes: true = code-point verbatim (no strip/normalization, never truncated); false = single-line-safe collapse of CR/LF/tabs/whitespace runs, never truncated (D-02).
  - **Both documented limitations** (Pitfalls 7/10): (a) single GET reads only the server's default first page — the route paginates, the tool deliberately never does; (b) messages still in the inbox are not included.
  - Errors: `{status: "error", detail}` — transport/validation text only, never message content; no crash, no side effect. `oneshot_session`/watcher contracts explicitly untouched.
- **Tool baseline (:223):** `must be **13**` with the parenthetical refreshed to cite phase 14 (`read_session_messages`; DOE-08/AC8 supersedes the phase-10 tool-count lock; CLI subcommands stay unregistered) — count-free otherwise.
- **Suite baseline (:218):** `Current baseline: **369 passed, 16 skipped**` — measured this session at HEAD `a53a773`-pre-docs (floor ≥369 met; stale 242 removed); surrounding Python-3.14.9/PYTHONPATH ABI note unchanged.
- **Consistency fix (deviation #1):** CLI-siblings note (:189) "registration count stays at **twelve**" → "**thirteen**" — the sentence directly contradicted the published count after this task.

### Task 2 — `plugin/COVERAGE.md` + root `README.md` (commit `a53a773`)

- **COVERAGE route row (extend, never replace):** the single `session messages (GET /session/{id}/message)` row keeps the WAKE-12/13-03 wake-enrichment reason verbatim and appends the tool-surface clause in the same cell: one GET with no query params, client-side newest-first sort by `(time.created, id)`, synthetic idle + non assistant/user exclusion, verbatim text, opt-in `tool_parts` (`{name, status}` from `state.status`), `role` filtering, `last_text_only` newest assistant text untruncated (structured empty when none) — GET-only, never writes, no pagination, no retry. No second row, no unrelated row reworded.
- **Root README :7:** Overview sentence now "…one-shot task execution, **read-only session transcript retrieval**, and GSD workflow piloting. Built as a Hermes plugin with **13 tools** exposed via the `hermes_opencode_bridge` toolset."
- **Root README :75:** project-structure comment `# Tool registration (13 tools)`.
- **Consistency fixes (deviations #2/#3):** `## Tools (12)` → `## Tools (13)` + item 13 (`read_session_messages`) added to the numbered list — the heading/list directly contradicted the Overview count and would have hidden the tool from the root-README reader; both stale `242 passed` baselines (:46 Test gates, :81 project structure) → measured `369 passed, 16 skipped` (14-03 hand-off item 3 + RESEARCH Pitfall 9).

### Task 3 — final phase gate (evidence recorded; commit skipped — see Deviations #4)

All six gates ran read-only; outputs captured in `.gsd/tdd-evidence/14-04/t3-gates.txt` (74 lines):

| Gate | Result |
|---|---|
| 1. Registration count (DOE-01/AC1) | **13** ✓ |
| 2. Full offline suite (DOE-07/AC7) | **369 passed, 16 skipped in 29.34s** (floor ≥369 / exactly 16 / 0 failed) ✓ |
| 3. AC1..AC8 named-test audit | **37** named tests (≥37); all 11 AC-pinning names FOUND — AC1 `test_schema_declares_doe01_parameters`; AC3 `test_full_mode_returns_newest_first` + `test_multi_text_part_separator_is_single_newline`; AC2 `test_last_text_only_returns_newest_assistant_fields` + `test_last_text_only_verbatim_over_1000_chars` + `test_full_text_false_collapses_whitespace_without_truncation`; AC4 `test_include_tool_parts_true_returns_verbatim_names_and_status_in_server_order`; AC5 `test_invalid_session_id_issues_zero_requests`; AC6 `test_get_only_zero_posts` + `test_single_get_without_query_params`; AC7 `test_extract_final_text_contract_unchanged_and_tool_is_verbatim` ✓ |
| 4. Repo boundary (NEG-5) | BASE `ec044b3` is-ancestor guard PASSED; `git diff --name-only ec044b3..HEAD` allowlist: **zero violations** (only the 8 tracked source paths + `.planning/` + `.gsd/tdd-evidence/`); `.planning/config.json` absent from the range; `git status --porcelain` = harness config.json modification + untracked `.planning/research/.cache/` only ✓ |
| 5. NEG-6 persistence/logging | handler region (`# --- read_session_messages` banner .. `def _oneshot_wait`) = **212 lines**; `open(`/`.write(`/`write_text`/`json.dump(`/`logging`/`logger`/`_session_state.` grep: **no match**; verdict — the region only validates, issues one GET, transforms in memory, returns `json.dumps` ✓ |
| 6. Installed-tree sync state (T-14-16) | `/root/.hermes/plugins/hermes-opencode-bridge` exists; read-only `diff -rq` lists exactly **5 files** — COVERAGE.md, README.md, __init__.py, schemas.py, tools.py — all phase-tracked plugin files, no foreign paths; expected pre-deployment drift; nothing written under the install root, no rsync run ✓ |

Plan-level structural checks: `verify.plan-structure 14-04-PLAN.md` → **valid: true** (0 findings); `frontmatter.validate --schema plan` → **valid: true**.

## Tasks & commits

| # | Task | Commit | Files |
|---|------|--------|-------|
| 1 | plugin/README.md — count 13, Tools bullet, full section, baselines | `1f32ec2` | plugin/README.md |
| 2 | COVERAGE row extend + root README counts | `a53a773` | plugin/COVERAGE.md, README.md |
| 3 | Final phase gate — evidence recorded | *(commit skipped — Deviations #4)* | .gsd/tdd-evidence/14-04/t3-gates.txt (disk-only) |

Measured from ledger `gsd-plan-head-before-14-04` (base `662352a`): **2 commits**, HEAD `a53a773`. This SUMMARY commit follows as plan metadata.

Suite command throughout: `env -u PYTHONPATH /root/workspace/hermes-opencode-bridge/.venv/bin/python -m pytest tests/ -x -q` from the worktree CWD (never system python — Pitfall 8).

## Verification (measured)

| Gate | Result |
|---|---|
| Task 1 gate 1: `registering 13 tools`=1 / `registering 12 tools`=0 | ✓ 1/0 |
| Task 1 gate 2: `^## read_session_messages`=1 / `12 tools`=0 | ✓ 1/0 |
| Task 1 gate 3: `must be **13**`=1 / `must be **12**`=0 / `242 passed`=0 | ✓ 1/0/0 |
| Task 1 gate 4: keywords `default first page`, `in the inbox`, `full_text`, `code-point`, `single-line-safe`, `time.created`, `message_id` | ✓ all present |
| Task 1 gate 5: full suite | ✓ 369 passed, 16 skipped |
| Task 2 gate 1: root `13 tools`=2 / `12 tools`=0 | ✓ 2/0 |
| Task 2 gate 2: COVERAGE `WAKE-12/13-03`=1 / `read_session_messages`=1 / route row=1 | ✓ 1/1/1 |
| Task 2 gate 3: `no query params` / `never writes` / `newest-first` in COVERAGE | ✓ |
| Task 3 gates 1-6 | ✓ (table above) |
| Deletions in any commit | none |
| Scope (`git diff --name-only 662352a..HEAD` + this SUMMARY) | plugin/README.md, plugin/COVERAGE.md, README.md + .planning/ + evidence on disk — no code/schema/registration/test/config change |

## Decisions Made

- **Documented-behavior source of truth:** the README section states only what 14-01..14-03 shipped (A1 nested `time.created`, A2 `{name, status}` from `state.status`, A3 role closed set with idle exclusion, D-01 single-`\n` verbatim concatenation, D-02 never-truncating modes) — no aspirational contract, no invented probe behavior (R5/R7/R8 carried as written).
- **Both limitations stated explicitly** (T-14-18): default-first-page-only/no-pagination and inbox-exclusion — honesty over completeness claims; the client-side sort still makes the returned page internally correct.
- **COVERAGE row extended, not replaced:** the ledger rule "rows describe the server capability" honored — the WAKE-12/13-03 reason survives verbatim; the tool is documented as a second consumer of the same route.
- **Installed tree is deployment-only** (T-14-16): sync state recorded read-only; the repo→rsync→reload→verify flow in plugin/README.md remains the only update path; reload stays the human step.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Doc consistency] plugin/README.md CLI-siblings note "twelve" → "thirteen"**
- **Found during:** Task 1 (the task that publishes the 13 count).
- **Issue:** :189 "the registration count stays at **twelve**" directly contradicted the newly published 13 on the same page; no plan gate covers the spelled-out number.
- **Fix:** updated to "**thirteen**" — single word, no gate impact (`12 tools` grep still 0).
- **Files modified:** plugin/README.md · **Commit:** `1f32ec2`

**2. [Rule 2 - Doc consistency] root README `## Tools (12)` → `## Tools (13)` + item 13 added**
- **Found during:** Task 2 (the task that publishes the root count).
- **Issue:** the plan said "do not touch any other count", but leaving `## Tools (12)` with a 12-item list under an Overview sentence saying 13 would contradict itself and hide `read_session_messages` from the root-README reader — the plan's own stated goal is that "an operator reading any published surface can discover the tool".
- **Fix:** heading → (13), numbered item 13 appended in the existing list style. Gate-neutral (`13 tools` phrase count stays 2; `12 tools` stays 0).
- **Files modified:** README.md · **Commit:** `a53a773`

**3. [Rule 2 + 14-03 hand-off item 3] root README stale `242 passed` baselines → measured `369 passed, 16 skipped` (2 locations)**
- **Found during:** Task 2.
- **Issue:** :46 and :81 carried the stale pre-phase-13 figure (RESEARCH Pitfall 9); the 14-03 hand-off explicitly asked for the root-README test-count refresh; the plan refreshes the identical line in plugin/README.md.
- **Fix:** both locations now carry the measured figure (369/16, measured this session).
- **Files modified:** README.md · **Commit:** `a53a773`

**4. [Artifact mechanics] Task 3 evidence commit skipped — disk-only (intentional success path)**
- **Found during:** Task 3 step 7.
- **Issue:** the repo contains an untracked `.gsd/.gitignore` whose single rule `*` ignores everything under `.gsd/` — including the plan-declared evidence artifact. The GSD shim refused to stage the ignored path (`staging_failed`); per SDK guidance it was not retried and was not bypassed with raw `git add -f`/`git commit` (the shim is the mandated commit path, and force-staging ignored content is forbidden). The plan's grounding claim "`.gsd/tdd-evidence/` is git-tracked" holds only for the historical 13-xx files committed before the ignore rule.
- **Resolution:** `.gsd/tdd-evidence/14-04/t3-gates.txt` exists on disk (74 lines, all six gate outputs) — the acceptance criterion "exists and contains" is satisfied; the file matches the 14-02/14-03 disk-only precedent for this phase. The index was left clean (staging rolled back/unstaged).
- **Impact:** plan metadata records 2 task commits instead of 3; no gate or success criterion depends on the evidence being in git history.

### Project-locked adjustments (orchestrator directive)

**5. STATE.md untouched; ROADMAP untouched; no `state.*` verbs run** — orchestrator owns both (progress-derivation bug); follows the 14-02/14-03 precedent. `requirements.mark-complete DOE-08 DOE-01` was run (REQUIREMENTS.md bookkeeping only, not a `state.*` verb).

**Total deviations:** 3 auto-fixed doc-consistency issues + 1 artifact-mechanics skip + 1 project-locked adjustment. No scope creep: all edits stayed inside the three declared doc files (+ the disk-only evidence artifact).

## Known Stubs

None — documentation-only plan; every published fact is backed by shipped 14-01..14-03 code and pinned named tests.

## Out-of-scope observations (not acted on)

- Root README :79 still says `tools.py # Tool implementations (~1493 lines)` — an approximate line-count claim, not gated, not a count contract; refreshing it would require an unscoped measurement pass.
- Root README :23 deployment snippet uses `cp plugin/* …` while plugin/README.md documents the rsync flow — pre-existing divergence between the two deploy instructions, outside this plan's declared edits.

## Hand-off

- **Phase 14 is docs-complete.** All four plans (14-01..14-04) executed; the phase gate is green and recorded (`.gsd/tdd-evidence/14-04/t3-gates.txt`).
- **Next:** `/gsd-verify-work` 14 (human UAT), then the PO-owned steps: installed-tree deploy (`rsync -a --exclude '__pycache__' plugin/ "$HOME/.hermes/plugins/hermes-opencode-bridge/"` + `diff -rq` clean + `hermes gateway restart` outside the gateway process), push, PR. No merge (out of phase scope).
- The 16 live skips remain opt-in gates; the offline suite (369/16) is the phase's automated proof.

## Self-Check: PASSED

- `14-04-SUMMARY.md` exists at `.planning/phases/14-read-only-session-messages-tool/`.
- Task commits verified as ancestors of HEAD: `1f32ec2` (FOUND), `a53a773` (FOUND).
- Ledger `gsd-plan-head-before-14-04` (base `662352a`): 2 commits measured; HEAD `a53a7733fc511fd4776678e89ab745a522ee8657`.
- Evidence artifact on disk: `.gsd/tdd-evidence/14-04/t3-gates.txt` (74 lines).
- No deletions in any commit; index clean (only harness `.planning/config.json` modification + untracked `.planning/research/.cache/`).

---
*Phase: 14-read-only-session-messages-tool*
*Completed: 2026-12-12*
