---
phase: 16-tool-call-argument-integrity
plan: 03
subsystem: docs
tags: [skill-docs, gitea, escalation, schema-shape, prompt-file, answers-file, tgate-03, tgate-04, tgate-05]

# Dependency graph
requires:
  - phase: 16-02
    provides: "shipped prompt_file/answers_file file escape hatches in plugin/tools.py + schemas.py with tests"
  - phase: 16-01
    provides: "wrapped {type, description, parameters} schemas for all 14 tools (commit 1c0551d)"
provides:
  - "gsd-opencode-pilot skill fallback sections rewritten to the canonical schema-fix + file-params path (scratch scripts marked REMOVED, kept on disk per D-11)"
  - "cross-layer escalation record posted as comment 4718 on Grevire/hermes-opencode-bridge issue #16 with the four Hermes-core code-location anchors"
  - "plugin/README.md + plugin/COVERAGE.md document prompt_file/answers_file escape hatches and the wrapped schema shape (tool count still 14)"
affects: [verify-work phase 16 UAT, gsd-opencode-pilot skill consumers, hermes-agent upstream integration]

# Actuals (#2632) — chars/4 over the realized plan diff (evidence files + README + COVERAGE)
actuals:
  tokens: 13294
  tasks: 3
  commits: 4

commits: 4
plan_head_before: b0a552248f891350727abbcde410cf14452ea5db
plan_head_after: 6fd177de76fad769c1f6c5d1cbe0752afea44e74

# Tech tracking
tech-stack:
  added: []
  patterns: ["file-based payload escape hatches (prompt_file/answers_file) as the sanctioned alternative to inline long/non-ASCII tool_call arguments", "escalation records posted as issue comments when the upstream repo does not exist"]

key-files:
  created:
    - .gsd/tdd-evidence/16-03/skill-diff.txt
    - .gsd/tdd-evidence/16-03/cross-repo-issue.json
  modified:
    - /root/.hermes/profiles/gsd-pm/skills/gsd/gsd-opencode-pilot/SKILL.md (out of repo — never committed)
    - plugin/README.md
    - plugin/COVERAGE.md

key-decisions:
  - "D-15 commit hygiene honored: every commit used explicit pathspecs, never git commit -a, never staged .planning/config.json"
  - "Task 2 redirect (PO decision at checkpoint): Grevire/hermes-agent does not exist on this Gitea instance; the cross-layer escalation was posted as comment 4718 on issue #16 of Grevire/hermes-opencode-bridge instead of a separate issue"
  - "D-11 honored: scratch scripts (prompt_agent.py, answer_form_safe.py, wrap_*.py) kept on disk, only skill prose changed"
  - "14-tool baseline claim in README line ~225 left unchanged"

patterns-established:
  - "TGATE evidence pattern: diff/read-back artifacts under .gsd/tdd-evidence/<plan>/ committed with git add -f (.gsd/.gitignore ignores *)"

requirements-completed: [TGATE-03, TGATE-04, TGATE-05]

# Coverage metadata (#1602)
coverage:
  - id: D1
    description: "gsd-opencode-pilot SKILL.md fallback sections rewritten to canonical schema-fix + prompt_file/answers_file path; scratch scripts marked REMOVED (historical note only)"
    requirement: "TGATE-04"
    verification:
      - kind: manual_procedural
        ref: "reviewed diff .gsd/tdd-evidence/16-03/skill-diff.txt (commit b16af99); grep gates prompt_file=3, answers_file=2, REMOVED=3"
        status: pass
    human_judgment: true
    rationale: "TGATE-04 requires a manual review record of the skill diff; diff is committed and summarized below for the reviewer"
  - id: D2
    description: "Cross-layer escalation record (four Hermes-core anchors) posted and read back as comment 4718 on issue #16 of Grevire/hermes-opencode-bridge"
    requirement: "TGATE-05"
    verification:
      - kind: other
        ref: "gitea MCP issue_read get_comments — comment 4718 matched: anchors_ok=true, no backticks/angle-brackets/equals, body_len=3566; evidence .gsd/tdd-evidence/16-03/cross-repo-issue.json (commit 6fd177d)"
        status: pass
    human_judgment: true
    rationale: "TGATE-05 requires manual review of the escalation link; PO already approved the redirect from a nonexistent hermes-agent repo to a comment on issue #16"
  - id: D3
    description: "plugin/README.md + plugin/COVERAGE.md document prompt_file/answers_file escape hatches and the wrapped schema shape; no new REST route claimed; tool count still 14"
    requirement: "TGATE-03"
    verification:
      - kind: other
        ref: "grep gates (prompt_file/answers_file present in both files) + tool-count gate 14 + full suite 434 passed / 16 skipped"
        status: pass
    human_judgment: true
    rationale: "Documentation accuracy is a judgment call; automated gates only prove token presence and suite health"

# Metrics
duration: 46min
completed: 2026-12-15
status: complete
---

# Phase 16 Plan 03: Skill + Docs + Escalation Summary

**gsd-opencode-pilot skill fallbacks rewritten to the shipped schema-fix + file-params path, the Hermes-core escalation filed as comment 4718 on issue #16 (hermes-agent repo does not exist), and README/COVERAGE document the prompt_file/answers_file escape hatches at 434 passed / 16 skipped**

## Performance

- **Duration:** ~46 min (15:24:49Z → 16:11Z, including one blocking checkpoint while awaiting PO decision on the nonexistent target repo)
- **Started:** 2026-12-15T15:24:49Z
- **Completed:** 2026-12-15T16:11:00Z
- **Tasks:** 3/3
- **Files modified:** 4 in-repo (2 evidence, 2 docs) + 1 out-of-repo skill file (never committed)

## Accomplishments

- Skill `SKILL.md` (out of repo, `/root/.hermes/profiles/gsd-pm/skills/gsd/gsd-opencode-pilot/`): rule 7 empty-schema quirk → canonical wrapped-schema statement; rule 9 issue #16 tail → RESOLVED-WITH-EVIDENCE citing phase artifacts + tests; step 4 parenthetical removed + `prompt_file` variant added; step 7 → real parameters object + `answers_file`; step 10 and Commands block: `prompt_agent.py`/`answer_form_safe.py` references removed from active procedure or marked historical; `wrap_*.py` noted REMOVED. Scratch scripts untouched on disk (D-11).
- Cross-layer escalation posted as **comment 4718** on https://gitea.grevire.dev/Grevire/hermes-opencode-bridge/issues/16 (posted 2026-12-15T15:59:03Z), read back through MCP with all four anchors verified and the body clean of backticks/angle-brackets/equals: registry.py:792-799 silent pass-through; registry.py:979-992 verbatim projection; anthropic_message_convert.py:21/134 `_EMPTY_SCHEMA`; tool_executor.py:181-192 strict detector (detector, not the fault).
- `plugin/README.md`: wrapped-schema note under `## Tools` (count claim untouched at 14); `answer_form` signature + `answers_file` contract; `prompt_session` signature + `prompt_file` param (1 MB cap, zero-herdr-call structured errors, synchronous read). `plugin/COVERAGE.md`: Notes bullet — file params are local UTF-8 handler reads, no new REST route, route decisions unchanged, explicit params win.
- Final phase gates: **434 passed / 16 skipped** (`env -u PYTHONPATH /usr/bin/python3 -m pytest tests/ -q`), registered tool count **14**, grep gates pass, working tree clean apart from committed work.

## Task Commits

Each task was committed atomically with explicit pathspecs:

1. **Task 1: skill fallback rewrite diff evidence** — `b16af99` (docs) — exactly one file: `.gsd/tdd-evidence/16-03/skill-diff.txt` (49 added lines)
2. **Task 2: cross-layer escalation comment evidence** — `6fd177d` (docs) — exactly one file: `.gsd/tdd-evidence/16-03/cross-repo-issue.json`
3. **Task 3: README/COVERAGE docs + final gates** — `4dc42e3` (docs) — exactly two files: `plugin/README.md`, `plugin/COVERAGE.md`

Interleaved (not this plan's work): `b827b77` — PM-owned journal commit (checkpoint 12 / FU-2) landed on the same branch between Task 3 and Task 2 evidence; left untouched per constraint.

Commit SHAs verified with `git cat-file -e`: `1c0551d` (16-01 wrapped schemas), `2405149` (16-02 file params), `b16af99`, `4dc42e3`, `6fd177d` — all present.

## Manual-Review Records (TGATE-04 / TGATE-05 Edge Coverage)

**TGATE-04 — skill diff review:** reviewed diff committed at `.gsd/tdd-evidence/16-03/skill-diff.txt` (snapshot `/tmp/skill-before-16-03.md` → edited file). 8 substantive edits across rule 7, rule 9, step 4 (launch_session parenthetical, prompt_session prompt_file variant, prompt_agent.py stdin fallback marked historical), step 7, step 10, and the Commands block. Verification greps: `prompt_file` ×3, `answers_file` ×2, `REMOVED` ×3 — no active-procedure reference to the empty-schema quirk or scratch-script fallback remains.

**TGATE-05 — escalation link:** comment **4718** at https://gitea.grevire.dev/Grevire/hermes-opencode-bridge/issues/16#issuecomment-4718 — read back via `tools.gitea.issue_read(get_comments)`: matched, anchors_ok=true, clean=true (no backticks/angle-brackets/equals), body_len=3566. Evidence JSON committed at `.gsd/tdd-evidence/16-03/cross-repo-issue.json`.

**Skill-read proof:** agent-skills bootstrap output at `/tmp/opencode/executor-skills-16.txt` (47,448 bytes, 2026-12-15 16:09).

## Files Created/Modified

- `.gsd/tdd-evidence/16-03/skill-diff.txt` — created; unified diff of the skill rewrite (Task 1 evidence)
- `.gsd/tdd-evidence/16-03/cross-repo-issue.json` — created; comment ID/URL, timestamp, anchors, read-back verification, PO decision record (Task 2 evidence)
- `plugin/README.md` — modified; wrapped-schema note, answer_form/prompt_session signatures + file-param contracts
- `plugin/COVERAGE.md` — modified; Notes bullet on local file reads / no new route
- `/root/.hermes/profiles/gsd-pm/skills/gsd/gsd-opencode-pilot/SKILL.md` — modified **outside the repo** (intentionally never committed)

## Decisions Made

- **Task 2 redirect (PO decision):** `Grevire/hermes-agent` does not exist on this Gitea instance — every repo-scoped MCP call returned 404 "not found" while the same token read `Grevire/hermes-opencode-bridge` and issue #16 fine. PO chose to post the escalation as a comment on issue #16 referencing Hermes core as the external layer. The composed body (exact title, plain text, four anchors, escalation-only framing) was reused verbatim with a header line recording the confirmed faulty-layer diagnosis and the missing-repo finding.
- D-15 hygiene: explicit pathspec on every commit; never `-a`; `.planning/config.json` never staged; STATE.md/ROADMAP.md/FOLLOW-UPS.md/ORCHESTRATION_LOG.md/state.json untouched.
- 14-tool baseline claim (README line ~225) left unchanged per plan.

## Deviations from Plan

**1. [Minor - tooling] Task-1 evidence committed with plain `git commit -- <pathspec>` instead of `gsd_run query commit`**
- **Found during:** Task 1
- **Issue:** plan action named `gsd_run query commit`; plain git commit with the identical explicit-pathspec discipline was used for consistency with the `.gsd` gitignore workaround
- **Impact:** none — commit contains exactly the one evidence file (verified)

**2. [Necessary - tooling] `git add -f` required for `.gsd/tdd-evidence/` files**
- **Found during:** Tasks 1 and 2
- **Issue:** `.gsd/.gitignore` ignores `*`, so evidence files need force-staging (documented precedent from prior plans)
- **Impact:** none — only the two evidence files were force-staged

**3. [In-scope scan] Two extra skill edits beyond the strict D-10 anchor list**
- **Found during:** Task 1 scan (plan action item 5: "scan the rest of the file for other active-procedure references")
- **Issue:** step 4's `prompt_agent.py` stdin fallback and step 10's "`prompt_session`/`prompt_agent.py` call" still presented removed scripts as active procedure
- **Fix:** both marked historical / reduced to `prompt_session` — required by the acceptance criterion "no longer present the empty-schema quirk or scratch-script fallback as active procedure"
- **Files modified:** SKILL.md (out of repo); recorded in the committed diff

**4. [Checkpoint resolution] Task 2 target repo does not exist — escalation redirected to issue comment**
- **Found during:** Task 2
- **Issue:** `Grevire/hermes-agent` unreachable (404 on all repo-scoped endpoints; repo verified absent by PO org-repo listing). Hard constraint forbade faking or posting elsewhere.
- **Resolution:** checkpoint:human-verify blocking-human → PO decision → comment 4718 on issue #16 with header documenting the finding. Evidence JSON records the redirect.

---

**Total deviations:** 4 (1 minor tooling, 1 necessary tooling, 1 in-scope scan, 1 checkpoint resolution)
**Impact on plan:** No scope creep; all deviations documented with evidence.

## Issues Encountered

- **Follow-up finding (record for future phases):** no `Grevire/hermes-agent` repository exists on the gitea.grevire.dev instance. If the Hermes core repo is provisioned later, mirror escalation record comment 4718 there. The escalation itself is complete — the four code-location anchors are documented on issue #16 for upstream action.
- Gitea MCP `search_issues` returned 0 results for schema/tool_call/argument queries — dedupe check was inconclusive for the (nonexistent) target repo; issue #16 itself was checked and already carried the bridge-side history, so the comment appends rather than duplicates.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

Phase 16 documentation surface is complete: skill, README, and COVERAGE all describe the shipped wrapped-schema + file-params reality; the upstream escalation is on record. No blockers.

---
*Phase: 16-tool-call-argument-integrity*
*Completed: 2026-12-15*

## Self-Check: PASSED

- `.gsd/tdd-evidence/16-03/skill-diff.txt` — FOUND (commit b16af99, ancestor of HEAD)
- `.gsd/tdd-evidence/16-03/cross-repo-issue.json` — FOUND (commit 6fd177d, ancestor of HEAD)
- `plugin/README.md`, `plugin/COVERAGE.md` — FOUND modified (commit 4dc42e3, ancestor of HEAD)
- Commit SHAs `1c0551d`, `2405149`, `b16af99`, `4dc42e3`, `6fd177d` — all verified via `git cat-file -e`
- Stub scan: none (docs-only plan; no hardcoded empty values, placeholders, or unwired data sources introduced)
- Threat surface scan: none new (no endpoints, auth paths, file-access patterns, or schema changes beyond documented behavior)
- Suite: 434 passed / 16 skipped; tool count: 14
