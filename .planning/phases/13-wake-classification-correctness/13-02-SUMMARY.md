---
phase: 13-wake-classification-correctness
plan: "02"
subsystem: wake-classification
tags: [WAKE-12, TDD, tracer, parent-supervising, offline, budget]
requires:
  - phase: 13-01
    provides: "session_state.is_terminal unified predicate; 300/16 baseline"
provides:
  - "parent_supervising wake (exit 2, matched done, rearm drop) at arm time AND all three event sites (in-stream DONE_EVENTS, SSE-close, SSE-error)"
  - "_active_children strict-adjacency classifier + _supervising_children total glue in plugin/watcher.py"
  - "tree.children [{id, agent}] only when >= 1 active child; LAST key; hard cap TREE_CHILDREN_MAX=5 + budget-aware tail trim (<= 1000 chars)"
affects: [plugin/watcher.py, tests/test_watcher.py, tests/test_tree_watch.py, 13-03 (A2 combined budget)]
tech-stack:
  added: []
  patterns: ["pure stdlib classifier, GET-only read path (posts == []), TDD RED->GREEN evidence, AC3 byte-compat golden pinned at HEAD"]
key-files:
  created: [.gsd/tdd-evidence/13-02/t1-ac3-GOLDEN-PRE.txt, .gsd/tdd-evidence/13-02/t1-ac1-WAKE-parent_supervising.txt, .gsd/tdd-evidence/13-02/t1-RED.txt, .gsd/tdd-evidence/13-02/t1-GREEN.txt, .gsd/tdd-evidence/13-02/t2-RED.txt, .gsd/tdd-evidence/13-02/t2-GREEN.txt, .gsd/tdd-evidence/13-02/t3-GREEN.txt]
  modified: [plugin/watcher.py, tests/test_watcher.py, tests/test_tree_watch.py]
decisions:
  - "D-03/D-04 honoured: classification additive at arm-time + event sites; NO /session/{id}/children route — tree from the WAKE-10 GET /session parentID scan (AC4 source gate empty)"
  - "D-06 honoured: enrichment by omission only; tree.children entries carry exactly {id, agent}, agent None when absent — never fabricated"
  - "AF-7 honoured: classification path issues no writes — posts == [] asserted on non-tree and tree arms"
  - "PO checkpoint decision 2026-12-11 (Option A, commit e1a7076 by orchestrator): HARD CAP TREE_CHILDREN_MAX=5 active children + budget-aware tail trim in main(); flagged relaxation of the OQ3 'no invented cap' lock — research A2 anticipated the conflict"
  - "AC3 golden captured FIRST at HEAD (f2b475a) before any source edit; zero-active-children line byte-for-byte pinned"
metrics:
  duration: "~2 h"
  completed: "2026-12-11"
  tasks_completed: 3
  files_changed: 3
status: complete
actuals:
  tokens: 13366  # chars/4 over realized diff (53464 chars, f2b475a..HEAD limited to plugin/ tests/ .gsd/); plan estimate was 82000 (low confidence)
  tasks: 3
  commits: 4  # measured f2b475a..HEAD: fa540e7 (T1), 00f88dd (T2), e1a7076 (orchestrator PO-decision docs), 294d3b6 (T3)
plan_head_before: f2b475a6008413902f2173be23f526524004803b
plan_head_after: 294d3b6995e7b48536170d6fee600ad1751fa5f9
---

# Phase 13 Plan 02: Parent-Supervising Wake Classification Summary

**WAKE-12 delivered offline:** an idle parent that still supervises an active child (issue #9 shape) now wakes `parent_supervising` — exit 2, `matched: "done"`, `rearm: "drop"`, plugin-authored `next_action` forbidding BOTH re-prompt and re-arm — at arm time AND at all three event-driven done-emission sites (in-stream `DONE_EVENTS`, SSE-close, SSE-error), instead of the false `already in target state` done. The classifier is strict-adjacency (`time.updated` strictly after parent `time.idle`, truthy `outcome` never active, non-descendants skipped), GET-only (`posts == []`), zero-children wakes stay byte-for-byte pre-change, and the single-line payload holds the 1000-char concise budget via a PO-decided hard cap of 5 children plus a budget-aware tail trim. Suite floor preserved: 310 passed / 16 skipped (baseline 300/16 + 10 new named tests).

## What was built

### Task 1 (tracer): arm-time parent_supervising wake + AC3 golden — commit fa540e7

- AC3 byte-compat golden captured FIRST at HEAD (`t1-ac3-GOLDEN-PRE.txt`), literal pinned in `test_ac3_byte_compat_zero_active_children`.
- `plugin/watcher.py`: `"parent_supervising": "drop"` in `_REARM_BY_STATUS`; plugin-authored `next_action` (forbids re-prompt AND re-arm) in `_NEXT_ACTION_BY_STATUS`; `_PARENT_SUPERVISING_DETAIL`; pure `_active_children(sessions, members, parent_idle_ms)` (strict adjacency, truthy-outcome exclusion, bool-safe numeric checks, no interpolation); total `_supervising_children(client, session_id, parent, tree_state)` returning `([], 0, "degraded")` on any failure; `_attach_tree` extended with `session_id`, `children` LAST, synthesized tree only when `tree_state` is None AND children non-empty.
- Arm-time done site classifies before the plain-done return; children present → exit 2 `parent_supervising` with `tree_children`/`tree_resolved`/`tree_coverage`.
- AC1 artifact `t1-ac1-WAKE-parent_supervising.txt` recorded and re-read by the test (exactly one line; status/matched/rearm/next_action/tree.children id+agent all verified from the artifact).
- `_check_api` untouched (blocked-first precedence preserved, A5).

### Task 2: all three event sites — commit 00f88dd

- In-stream `DONE_EVENTS`: refresh parent via `_session_payload(client, session_id)` (failed fetch → plain done); children → exit 2 with `fired_event` preserved and `outcome = etype.rsplit(".", 1)[-1]`.
- SSE-close fallback: classification with the already-fetched `sess`; `fired_event=None`, `_match_outcome(sess, "done")`, `form_confirmed` preserved.
- SSE-error fallback: classification inside the existing inner try; any classification exception falls through to the plain done/error path (swallowed, as before).
- Zero-children returns byte-identical at every site.
- AC4: `get_paths` recorder on the fake client proves no path ending `/children` (and no `/session/status`) is ever requested; source gate `grep -rn '/children' plugin/watcher.py plugin/tools.py` empty (docstring reworded to keep the literal gate clean).
- AC7/D-08 `test_parent_supervising_tree_no_double_wake`: tree-armed wake emits exactly ONE line, `tree.root == session_id == "ses_root"`.

### Task 3: budget, shape stability, floor — commit 294d3b6

- `test_parent_supervising_payload_budget_concise`: 12 realistic active descendants (~30-char `ses_` ids, gsd-roster agent names). **Measured: 1444 chars uncapped → 1038 at cap-5 alone → 970 final** (budget-aware tail trim drops the 5th child; resolver-order prefix kept; `tree.resolved == 12` counts ALL descendants).
- Shape: `children` absent at zero active children (existing goldens byte-identical, untouched), present LAST with ≥ 1 active child; entries exactly `{id, agent}`.
- `fake.posts == []` asserted on non-tree and tree supervising paths; `code in (0, 2, 3)` on every new wake.
- Locked contracts re-verified: 12-tool guard == 12, `test_exit_payload_matrix` green, full suite 310 passed / 16 skipped (floor 286/16, D-07 — no test deleted/xfailed/skipped).

## Deviations from Plan

### Blocking checkpoint — resolved by PO (Option A)

**[Rule 4 → checkpoint:decision → PO decision, commit e1a7076]** Children cap vs. 1000-char budget conflict:
- **Found during:** Task 3, before writing the budget test (measurement through the real code path).
- **Issue:** plan line 111 locks OQ3 "no invented cap", but 12 realistic ~30-char active children serialize to **1444 chars** — over the 1000-char budget with no cap. Arithmetic proof: with status/detail/next_action present, the children array would need ≤ ~313 chars (≤ 25 chars/entry) — impossible with realistic ids/names. Research assumption A2 anticipated exactly this conflict and sanctioned capping WITH flagging.
- **Resolution (PO, 2026-12-11):** Option A — plugin-authored **hard cap `TREE_CHILDREN_MAX = 5`** active children (GSD convention), resolver order, always ≥ 1 kept (AC1-safe); plus a **budget-aware tail trim** in `main()` guaranteeing the single line ≤ 1000 chars. Cap-5 alone measured 1038 (synthesized tree carries `fired_session_id` + `sweep`), so the trim is load-bearing: final 970 chars, 4 children listed, `tree.resolved` still 12.
- **Files modified:** plugin/watcher.py, tests/test_watcher.py
- **Commits:** 294d3b6 (code+test), evidence in t3-GREEN.txt; PO decision recorded by orchestrator in e1a7076.
- **Impact:** flagged relaxation of the OQ3 lock; recorded here and in t3-GREEN.txt. `tree.resolved` remains the true descendant count, so no information is silently lost — the wake tells Hermes exactly how many descendants exist and names up to 5.

### Minor adjustments (Rules 1-3)

- **[Rule 1]** AC4 literal gate (`grep -rn '/children'`) initially matched the `_supervising_children` docstring wording "REST children endpoint"; reworded to keep the source gate clean (commit 00f88dd).
- **[Rule 1]** Locked-contract detail pinned by test: `_active_children` skips ANY truthy `outcome` (not only the three terminal values) — the outcome check runs before any timestamp comparison (commit fa540e7).

## Deferred / open items

- **A2 deferral (plan-sanctioned):** the combined children + 600-codepoint `parent_last_message` budget is re-verified in **13-03 T2**; this plan proves the children-only budget.
- **E-30 (open, post-reload human item):** AC1/AC3 live samples remain PO-blocked — execution was OFFLINE-only per the Phase-12 gate. **No live verification is claimed anywhere in this summary.**
- No existing test was deleted, xfailed or skipped (D-07); no intentional expectation edits were needed (no existing test pinned behaviour this plan changes — the zero-children path stayed byte-identical).

## Evidence

| File | Proves |
|---|---|
| t1-ac3-GOLDEN-PRE.txt | AC3 golden captured at HEAD f2b475a before any source edit |
| t1-RED.txt / t1-GREEN.txt | Task 1 RED (3 failed) → GREEN |
| t1-ac1-WAKE-parent_supervising.txt | AC1 serialized wake artifact (re-read by the test) |
| t2-RED.txt / t2-GREEN.txt | Task 2 RED (3 failed) → GREEN (9 targeted passed) |
| t3-GREEN.txt | Task 3 gates: budget 3 passed, AC4 gate empty, 12-tool guard, exit_payload_matrix, FULL SUITE 310/16, A2 + E-30 notes |

## Verification

- Quick suite after EVERY task commit: 171/8 → 176/8 → **177 passed / 8 skipped** (post-commit).
- Full suite at end: **310 passed / 16 skipped** (`pytest tests/ -q`; floor 286/16 preserved, baseline 300/16 + 10 new tests).
- Symbol gates: `def _active_children(` / `def _supervising_children(` present, `_PARENT_SUPERVISING_DETAIL` referenced, `"parent_supervising"` ≥ 3 occurrences (6).
- Threat surfaces honoured: T-13-02 (no interpolated REST paths — classifier uses `_session_payload` validated id), T-13-03 (next_action from the plugin constant map only), T-13-04 (GET-only, `posts == []`), T-13-SC (no installs).

## Self-Check: PASSED

- Commits verified as ancestors of HEAD: fa540e7 (Task 1), 00f88dd (Task 2), e1a7076 (orchestrator PO-decision docs), 294d3b6 (Task 3); `git rev-list --count f2b475a..HEAD` = 4 (matches `actuals.commits`).
- All 7 evidence files exist and are non-empty under `.gsd/tdd-evidence/13-02/`.
- Quick suite 177 passed / 8 skipped post-commit; full suite 310 passed / 16 skipped; 12-tool guard OK; no deletions in any task commit.
- Requirements: WAKE-12 (plan frontmatter) — offline delivery complete; live samples remain E-30-gated (no live claim).