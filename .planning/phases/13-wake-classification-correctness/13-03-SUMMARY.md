---
phase: 13-wake-classification-correctness
plan: "03"
subsystem: watcher-enrichment
tags: [wake-12, enrichment, parent-supervising, tdd, offline]
requires:
  - 13-01 (unified terminal predicate is_terminal)
  - 13-02 (parent_supervising classification, tree.children, four return sites)
provides:
  - "plugin/watcher.py: _PARENT_MESSAGE_LIMIT/_PARENT_MESSAGE_ID_LIMIT, _parent_last_message, _attach_parent_last_message, _build_payload additive tail, four site wrappers"
  - "tests/test_watcher.py: /message fake branch + 14 named enrichment tests"
  - ".gsd/tdd-evidence/13-03/: t1/t2/t3 RED+GREEN evidence (D-07)"
affects: []
tech-stack:
  added: []
  patterns: [omission-only degradation (D-06), code-point bounding, single attachment point]
key-files:
  created:
    - .gsd/tdd-evidence/13-03/t1-RED.txt
    - .gsd/tdd-evidence/13-03/t1-GREEN.txt
    - .gsd/tdd-evidence/13-03/t2-RED.txt
    - .gsd/tdd-evidence/13-03/t2-GREEN.txt
    - .gsd/tdd-evidence/13-03/t3-RED.txt
    - .gsd/tdd-evidence/13-03/t3-GREEN.txt
  modified:
    - plugin/watcher.py
    - tests/test_watcher.py
decisions:
  - "Enrichment rides the additive tail AFTER tree and BEFORE the GATE-01 tail: a prefix truncation can never eat a contractual key (WAKE-06 lock re-asserted)."
  - "The 600-char cap is Python str slicing (code points), measured on a multibyte fixture; _safe_line's 300 default stays for detail callers (D-05)."
  - "No finish gate in the new helper (OQ4); _extract_final_text/_last_assistant_text/_safe_line/plugin/tools.py untouched."
  - "Measured budget test asserts ORDER + single-line parseability, not total <=1000: a locked 600-code-point message alone exceeds the concise display budget (plan-sanctioned docstring rationale)."
metrics:
  duration_minutes: 18
  completed: 2026-12-11
  tasks_completed: 3
  files_modified: 2
  tests_added: 14
status: complete
actuals:
  tokens: 10151
  tasks: 3
  commits: 3
  plan_head_before: 4cc8bf080401df25a8e61888869b9ecbc7d91ded
  plan_head_after: cb74311483d668285c4f693c6e388537c51fab42
---

# Phase 13 Plan 03: Parent Last Message Enrichment Summary

**One-liner:** Parent-supervising wakes now carry `parent_last_message` (newest assistant `type:text`, ≤600 code points, CR/LF-free) + `parent_last_message_id` from `GET /session/{id}/message?order=desc` behind `_validate_session_id_generic`, with omission-only degradation (D-06) on every failure mode.

## What was built

- **`plugin/watcher.py`**
  - `_PARENT_MESSAGE_LIMIT = 600` / `_PARENT_MESSAGE_ID_LIMIT = 200` beside `_safe_line` (the 600 bound is code points via Python slicing; `_safe_line` itself untouched — its 300 default belongs to `detail` callers).
  - `_parent_last_message(client, session_id)` — TOTAL helper: id guard first (bad id → `(None, None)` before any interpolation, T-13-07), one GET `/session/{session_id}/message?order=desc` (literal pin), front-to-back newest-first scan (never `reversed()`), synthetic `type: idle` entries and non-`assistant` entries skipped, `content[]` must be a list, only `type: text` parts with non-blank string text contribute, NO `finish` gate (OQ4), qualifying parts joined with `"\n"` then CR/LF replaced with spaces, sliced to 600 code points, entry `id` bounded via `_safe_line(..., limit=200)` (absent/non-string id omits ONLY the id field — A1), body-wide `try/except Exception` → `(None, None)` (D-06).
  - `_attach_parent_last_message(client, session_id, result)` — the ONLY attachment point: no-op unless `status == "parent_supervising"` (plain done/blocked/timeout payloads byte-identical — AC3 untouched by construction); sets each key only when not None; never mutates status/matched/detail/outcome/tree/exit.
  - `_build_payload` additive tail: `parent_last_message` then `parent_last_message_id` emitted AFTER `tree` and BEFORE the GATE-01 tail, only when `is not None` — never a null/empty enrichment key.
  - Four site wrappers (arm-time `_check_api` done branch, in-stream `DONE_EVENTS`, SSE-close, SSE-error inner try): each `return 2, _arc_result(_attach_parent_last_message(client, session_id, _res), arc)`. Source gate measures 5 occurrences (1 def + 4 sites).
- **`tests/test_watcher.py`** (additive only, D-07)
  - `_FakeWatcherClient`: `/message` branch matched on the query-stripped path suffix AFTER `/form` and BEFORE the generic `/session/<id>` fallback (a `/message` GET can never be served the session payload); `messages`/`messages_exc`/`messages_status` state; `message_attempts`/`message_requests` recorders (raw path incl. query). `_mock_watcher` pass-throughs. `_message_entry` fixture helper.
  - 14 named tests: `test_parent_last_message_picks_newest_assistant`, `test_parent_last_message_enrichment_arm_time`, `test_parent_last_message_order_desc_newest_wins`, `test_parent_last_message_code_points_not_bytes`, `test_parent_last_message_strips_crlf`, `test_parent_last_message_skips_idle_and_reasoning`, `test_parent_last_message_in_stream_done`, `test_parent_supervising_message_budget_minimal`, `test_parent_supervising_message_budget_measured`, `test_parent_last_message_missing_text_omits`, `test_ac5_enrichment_failure_omits`, `test_ac5_malformed_data_omits`, `test_parent_last_message_transport_failure_omits`, `test_parent_last_message_invalid_id_never_raises`.

## Verification results (all offline)

| Gate | Result |
|------|--------|
| Task 1 verify (`-k parent_last_message`) | 2 passed |
| Task 2 verify (selection/bounds/budget filter) | 7 passed |
| Task 2 verify (`-k "parent_last_message or parent_supervising"`) | 15 passed (13-02 regressions green) |
| Task 3 verify (omission/totality filter) | 6 passed |
| Source gate: declared symbols | all present (missing: []) |
| Source gate: `_attach_parent_last_message(` count | 5 (≥5 required) |
| Tool count guard (`ctx.register_tool(`) | 12 (locked, unchanged) |
| Quick suite (watcher + tree_watch + launch_session) | 191 passed / 8 skipped |
| **Full suite** | **324 passed / 16 skipped** (baseline 310/16 + 14 new; floor ≥286/16 preserved; no test deleted/xfailed/skipped) |
| Minimal supervising wake budget | one line ≤1000 chars |
| Measured wake (12 descendants, 1 active, 600-code-point message) | 1410 chars, one parseable line, enrichment keys after `next_action` and `tree` |
| Arm-time enrichment wake (tracer) | 887 chars, exit 2, one line |
| Evidence files (D-07) | t1/t2/t3 RED+GREEN all present, non-empty |

## PO-blocked items (D-10 — no live claim)

- **AC2 live clause**: real `/message` entries carrying a server `id` and the issue-#9 text starting `**Nyquist auditor en cours**` — post-E-30 human item (installed-tree sync + `hermes gateway restart`). Offline fixtures pin the shape; the live sample was NOT verified and is not claimed.
- **A1 remains [ASSUMED]** offline: the fixture `id` on message entries stands in for the live entry id; an absent/non-string id omits only the id field (tested).
- **AC1/AC3 live verification** (gateway relay of the enriched wake) — PO-blocked on the same E-30 item; the live service was not touched.

## Deviations from Plan

None — the plan executed exactly as written. Notes:

- Task 3 carries no `tdd="true"` attribute; its omission tests pin totality already established by the Task 1-2 gates (id-guard early return, body-wide `try/except`, `is not None` payload block), so the recorded t3 run is green-by-construction rather than RED-first — recorded verbatim in `t3-RED.txt` with that note.
- `test_parent_last_message_in_stream_done` uses the established 13-02 `_term_wrapper` shape (arm row non-terminal, event-site refresh sees the terminal row) because `_supervising_children` reads `parent_idle` from the refreshed row — the plan's fixture sketch ("classification must come from the child") is realized through that wrapper; the observable contract (DONE frame → parent_supervising wake carrying `parent_last_message`) is exactly as specified.
- The A2 combined-budget hand-off from 13-02 was absorbed: `test_parent_supervising_message_budget_measured` covers children + a locked 600-code-point message together (measured 1410 chars, order-after-`next_action`/`tree` asserted).

## Threat surface

No new surface beyond the plan's threat register (T-13-05 repudiation → omission-only + totality; T-13-06 DoS → 600-code-point cap + id bound + single-line compact dumps; T-13-07 tampering → `_validate_session_id_generic` before interpolation; T-13-SC supply chain → no installs). All mitigations implemented and test-pinned.

## Commits

| Commit | Task | Message |
|--------|------|---------|
| 91b522b | 1 (tracer) | feat(13-03): task 1 tracer — /message fake branch + arm-time parent_last_message enrichment |
| 3ddefde | 2 | feat(13-03): task 2 — enrichment on all four parent-supervising returns + selection/bounds/budget tests |
| cb74311 | 3 | test(13-03): task 3 — AC5 omission-never-fabrication, totality, floor and locked contracts |

Tracer feedback gate (auto mode): verify chain re-run end-to-end after Task 1 — passed; expansion proceeded.

## Self-Check: PASSED

All 8 artifact/evidence files and the SUMMARY exist and are non-empty; commits 91b522b, 3ddefde, cb74311 are all ancestors of HEAD on `gsd/phase-13-wake-classification`; ledger count `git rev-list --count 4cc8bf0..HEAD` = 3 = `actuals.commits`.
