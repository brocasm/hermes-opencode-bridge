---
phase: "13"
slug: "wake-classification-correctness"
# status lifecycle: draft (seeded by plan-phase) → validated (set by validate-phase §6)
# audit-milestone §5.5 distinguishes NOT-VALIDATED (draft) from PARTIAL (validated + nyquist_compliant: false) (#2117)
status: validated
nyquist_compliant: true
wave_0_complete: true
created: "2026-12-11"
validated: "2026-12-12"
---

# Phase 13 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.
> Seeded by `/gsd-plan-phase 13` from `13-RESEARCH.md § Validation Architecture` + `§ Security Domain`.
> Audited retroactively by `/gsd-validate-phase 13` on 2026-12-12 (post-ship, PR #12 open): plan-time draft
> statuses replaced with verified real-test evidence; 2 genuine gaps filled with new behavioral tests in
> `tests/test_w13_validation_gaps.py`. Offline suite: 329 passed / 16 skipped (floor 327/16 pre-audit, holds).

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest (repo root `pytest.ini`; markers `smoke` = live opt-in via `HERMES_REAL_SMOKE=1`, `live` = opt-in) |
| **Config file** | `pytest.ini` (existing); `tests/conftest.py` inserts repo `plugin/` at `sys.path[0]` (repo-first imports — a new `session_state` module imports the same way, top-level `import watcher`/`tools`/`client`/`session_state`) |
| **Quick run command** | `python3 -m pytest tests/test_watcher.py tests/test_tree_watch.py tests/test_launch_session.py -q` (affected files) |
| **Full suite command** | `python3 -m pytest -q` (~30s at HEAD: **329 passed, 16 skipped** after Nyquist audit +2 gap tests 2026-12-12; plan-time baseline was 286/16 at seed, 327/16 pre-audit; Python 3.12.3) |
| **Estimated runtime** | ~30 seconds (full suite) |

---

## Sampling Rate

- **After every task commit:** Run `python3 -m pytest tests/test_watcher.py tests/test_tree_watch.py tests/test_launch_session.py -q` (affected-file quick run, ~seconds)
- **After every plan wave:** Run `python3 -m pytest -q` (full suite, ~30s — must stay **≥329 passed / 16 skipped** plus new named tests green; D-07 floor, post-Nyquist-audit 2026-12-12)
- **Before `/gsd-verify-work`:** Full suite must be green at floor + all new named tests + offline ACs
- **Max feedback latency:** ~30 seconds
- **Phase gate (D-10):** OFFLINE criteria are this phase's gate. Live AC1/AC3 samples are deployment-gated behind Phase-12 human item **E-30** (installed-tree sync + `hermes gateway restart` from a shell OUTSIDE the gateway process) — **never claim live verification before reload**. Issue #8 / E-27 / E-29 are human deployment items, not code scope.

---

## Per-Task Verification Map

> Audited 2026-12-12 against the real suite (test names verified by grep; commands re-run green by the Nyquist
> auditor). Plan-time `-k` guesses replaced with working commands. Task granularity = plan (chunked per-wave planning).

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 13-01 | 13-01 | 1 | W13-1 strict `idle > busy` predicate on BOTH `_session_done` + `_api_session_status` (same module, same results) | — (pure logic) | N/A | unit (pure) | `python3 -m pytest tests/test_session_state.py -q` — `test_w13_predicate_smoke`, `test_w13_terminal_matrix` (10 rows), `test_w13_both_classifiers_agree` (16 passed) | ✅ | ✅ green |
| 13-01 | 13-01 | 1 | W13-2 issue #5 regression (verbatim): re-prompt whose `idle` predates new `busy` → no `already in target state` false wake until new post-re-prompt `idle` | — | N/A | integration (offline harness) | `python3 -m pytest tests/test_watcher.py -k w13_reprompt_stale_idle_no_false_wake -q` | ✅ | ✅ green |
| 13-01 | 13-01 | 1 | W13-3 watcher armed after `herdr agent prompt` matches only a NEW completion | — | N/A | integration (offline harness) | `python3 -m pytest tests/test_watcher.py -k w13_arm_after_prompt_matches_new_completion -q` | ✅ | ✅ green |
| 13-02 | 13-02 | 2 | AC1 parent-supervising wake: ≥1 active child id/agent in `tree`, `next_action` forbids re-prompt/re-arm; descendant with terminal outcome never active; `time.updated` == parent idle does not corroborate | AF-7 / POST-injection (Repudiation) | GET-only classification path, zero POSTs | integration (offline harness + synthetic session list) | `python3 -m pytest tests/test_watcher.py -k "parent_supervising_arm_time_wake or active_children or parent_supervising_in_stream_done or parent_supervising_sse_close or parent_supervising_sse_error" -q` — all assert `posts == []` | ✅ | ✅ green |
| 13-03 | 13-03 | 3 | AC2 `parent_last_message` + `parent_last_message_id`: newest assistant `type:text`, skip synthetic `idle` + `reasoning`, no raw newline, ≤600 code points; `next_action` stays plugin-authored constant even on enriched wakes | Path steering (Tampering, V5) + server-text spoofing (Spoofing) | session-id validated before interpolation; enrichment is DATA | unit/integration | `python3 -m pytest tests/test_watcher.py -k parent_last_message -q` (10 tests) + `python3 -m pytest tests/test_w13_validation_gaps.py::test_ac2_next_action_constant_survives_enrichment -q` (gap filled 2026-12-12) | ✅ | ✅ green |
| 13-02 | 13-02 | 2 | AC3 zero active children → pre-change `done` payload byte-for-byte (golden; arm-time + event-driven); `outcome` preserved | — | N/A | golden/unit + integration | `python3 -m pytest tests/test_watcher.py -k ac3_byte_compat_zero_active_children -q` + `python3 -m pytest tests/test_w13_validation_gaps.py::test_ac3_event_driven_done_unperturbed_by_terminal_children -q` (event-driven variant = gap filled 2026-12-12; arm-time golden pinned pre-edit at f2b475a) | ✅ | ✅ green |
| 13-02 | 13-02 | 2 | AC4 no call to `/session/{id}/children`; resolution uses WAKE-10 `parentID` scan | — | N/A | unit (fake-client request recording) | `python3 -m pytest tests/test_watcher.py -k parent_supervising_ac4_no_children_route -q` | ✅ | ✅ green |
| 13-03 | 13-03 | 3 | AC5 forced `/message` failure → single-line parseable wake with status + tree, NO `parent_last_message`, same exit code; omission not fabrication; wake exactly once | Fabricated enrichment (Repudiation) + unbounded payload (DoS) | omission only, never fabrication; ≤600 cap + CR/LF strip | integration (offline harness, `messages_exc`-style injection) | `python3 -m pytest tests/test_watcher.py -k "ac5_enrichment_failure_omits or ac5_malformed_data_omits or missing_text_omits or transport_failure_omits" -q` | ✅ | ✅ green |
| 13-02 | 13-02 | 2 | AC6 suite floor + payload exactly one JSON line under `concise` | Unbounded payload (DoS) | single-line JSON, 1000-char budget | full-suite run + single-line assertion (`capsys`) | `python3 -m pytest -q` → **329 passed / 16 skipped** + `python3 -m pytest tests/test_watcher.py -k parent_supervising_payload_budget_concise -q` | ✅ | ✅ green |
| 13-02 | 13-02 | 2 | AC7 no duplicate wake when `--tree` armed (10-D) | — | N/A | integration (offline harness: `tree: True` + classification, exactly one line) | `python3 -m pytest tests/test_tree_watch.py -k parent_supervising_tree_no_double_wake -q` | ✅ | ✅ green |
| 13-04 | 13-04 | 4 | AC8 docs: README.md, COVERAGE.md, pilot skill (outside repo), REQUIREMENTS.md | — | N/A | manual review (doc diff) | `git diff --stat plugin/README.md plugin/COVERAGE.md .planning/REQUIREMENTS.md` + skill file — all four targets verified present with phase-13 content 2026-12-12 | ✅ | ✅ green (manual) |
| 13-03 | 13-03 | 3 | WAKE-12 payload budget: parent-supervising wake ≤1000 chars, single line, budget-aware trim | Unbounded payload (DoS) | ≤600 code-point cap + single-line + 1000-char budget | unit/integration (size assertion) | `python3 -m pytest tests/test_watcher.py -k "payload_budget or message_budget" -q` (970 chars final; 1410-char docstring-sanctioned untrimmed baseline, order pinned) | ✅ | ✅ green |

*Status: ✅ green · ❌ red · ⚠️ flaky — all 12 rows ✅ green as of the 2026-12-12 Nyquist audit.*

---

## Wave 0 Requirements

- [x] `tests/test_watcher.py` — extend `_FakeWatcherClient` with an additive exact-suffix `/message` route branch + `messages`/`messages_exc` pass-throughs in `_mock_watcher` (tests/test_watcher.py:83-326), placed BEFORE the generic `/session/<id>` fallback (fake's ordering discipline :184-238); additive extension only (D-07)
- [x] `tests/test_watcher.py` — golden byte-compat fixture/test for AC3 (write FIRST — pins the zero-active-children boundary before the feature)
- [x] `tests/` — predicate unit-test file(s) for the new shared `session_state` module (importable top-level via conftest `sys.path`) → `tests/test_session_state.py`
- [x] `tests/` — named regression tests: W13-1/2/3 (issue #5 verbatim), AC1/AC2/AC4/AC5/AC7, payload budget (placement: existing `test_watcher.py`/`test_tree_watch.py` or new named files — planner discretion; floor preservation is the constraint)
- [x] `.gsd/tdd-evidence/13-NN/` — directory creation + RED→GREEN evidence per D-07 (13-01/13-02/13-03 + smoke-tab-close evidence on disk)
- [x] Framework install: **none needed** (pytest existing)
- [x] Nyquist audit gap tests (added 2026-12-12): `tests/test_w13_validation_gaps.py` — `test_ac2_next_action_constant_survives_enrichment`, `test_ac3_event_driven_done_unperturbed_by_terminal_children`

*Existing infrastructure that already covers the rest (no gaps): test runner, `sys.path` harness, `watches_dir` isolation fixture, single-line capture pattern, session-list fake with `sessions_fn` attempt counting, `_FakeWatcherClient` POST/write recording (tests/test_watcher.py:240-242, AF-7 / T-10-18 proof).*

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Doc updates land in all four targets | AC8 | Documentation diff review — no automated test asserts prose | `git diff --stat plugin/README.md plugin/COVERAGE.md .planning/REQUIREMENTS.md` + inspect `gsd-opencode-pilot` skill file (outside repo) — verified present 2026-12-12 |
| Live AC1/AC3 samples against real installation | AC1/AC3 (live corroboration) | Deployment-gated behind Phase-12 human item **E-30** (installed-tree sync + `hermes gateway restart`); D-10 forbids claiming live before reload | Post-E-30: sync installed tree, restart gateway from a shell OUTSIDE the gateway process, then capture live parent-supervising + zero-active-children wakes; compare to offline golden |

*All other phase behaviors have automated verification (see Per-Task Verification Map).*

---

## Validation Sign-Off

- [x] All tasks have `<automated>` verify or Wave 0 dependencies
- [x] Sampling continuity: no 3 consecutive tasks without automated verify
- [x] Wave 0 covers all MISSING references
- [x] No watch-mode flags
- [x] Feedback latency < 30s
- [x] `nyquist_compliant: true` set in frontmatter

**Approval:** validated via `/gsd-validate-phase 13` retroactive audit, 2026-12-12 (PM pre-approved gap fill: "combler les gaps de validation avec des tests generes si necessaire"; offline-only constraint honored; no live verification claimed).

## Validation Audit 2026-12-12

| Metric | Count |
|---|---|
| Gaps found | 2 |
| Resolved | 2 |
| Escalated | 0 |
