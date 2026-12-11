---
phase: "13"
slug: "wake-classification-correctness"
# status lifecycle: draft (seeded by plan-phase) → validated (set by validate-phase §6)
# audit-milestone §5.5 distinguishes NOT-VALIDATED (draft) from PARTIAL (validated + nyquist_compliant: false) (#2117)
status: draft
nyquist_compliant: false
wave_0_complete: false
created: "2026-12-11"
---

# Phase 13 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.
> Seeded by `/gsd-plan-phase 13` from `13-RESEARCH.md § Validation Architecture` + `§ Security Domain`.
> Task-level rows are completed by the planner at chunked-planning time (§8.5); this draft pins the
> requirement→test map, the suite floor, and the Wave 0 gaps so execution has a feedback contract from task 1.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest (repo root `pytest.ini`; markers `smoke` = live opt-in via `HERMES_REAL_SMOKE=1`, `live` = opt-in) |
| **Config file** | `pytest.ini` (existing); `tests/conftest.py` inserts repo `plugin/` at `sys.path[0]` (repo-first imports — a new `session_state` module imports the same way, top-level `import watcher`/`tools`/`client`/`session_state`) |
| **Quick run command** | `python3 -m pytest tests/test_watcher.py tests/test_tree_watch.py tests/test_launch_session.py -q` (affected files) |
| **Full suite command** | `python3 -m pytest -q` (~27s at HEAD: **286 passed, 16 skipped**, 302 collected; Python 3.12.3) |
| **Estimated runtime** | ~27 seconds (full suite) |

---

## Sampling Rate

- **After every task commit:** Run `python3 -m pytest tests/test_watcher.py tests/test_tree_watch.py tests/test_launch_session.py -q` (affected-file quick run, ~seconds)
- **After every plan wave:** Run `python3 -m pytest -q` (full suite, ~27s — must stay **≥286 passed / 16 skipped** plus new named tests green; D-07 floor)
- **Before `/gsd-verify-work`:** Full suite must be green at floor + all new named tests + offline ACs
- **Max feedback latency:** ~27 seconds
- **Phase gate (D-10):** OFFLINE criteria are this phase's gate. Live AC1/AC3 samples are deployment-gated behind Phase-12 human item **E-30** (installed-tree sync + `hermes gateway restart` from a shell OUTSIDE the gateway process) — **never claim live verification before reload**. Issue #8 / E-27 / E-29 are human deployment items, not code scope.

---

## Per-Task Verification Map

> Requirement-level seed. `Task ID` / `Plan` / `Wave` are assigned by the planner at §8.5 (chunked).
> `Threat Ref` drawn from `13-RESEARCH.md § Security Domain` (ASVS L1, block-on=high). `File Exists`: ❌ = Wave 0 must create.

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| TBD §8.5 | — | — | W13-1 strict `idle > busy` predicate on BOTH `_session_done` + `_api_session_status` (same module, same results) | — (pure logic) | N/A | unit (pure) | `python3 -m pytest tests/ -q -k "terminal or predicate or w13"` | ❌ W0 | ⬜ pending |
| TBD §8.5 | — | — | W13-2 issue #5 regression (verbatim): re-prompt whose `idle` predates new `busy` → no `already in target state` false wake until new post-re-prompt `idle` | — | N/A | integration (offline harness) | `python3 -m pytest tests/ -q -k "w13 or stale_idle or reprompt"` | ❌ W0 | ⬜ pending |
| TBD §8.5 | — | — | W13-3 watcher armed after `herdr agent prompt` matches only a NEW completion | — | N/A | integration (offline harness) | same `-k` filter as W13-2 | ❌ W0 | ⬜ pending |
| TBD §8.5 | — | — | AC1 parent-supervising wake: ≥1 active child id/agent in `tree`, `next_action` forbids re-prompt/re-arm; descendant with terminal outcome never active; `time.updated` == parent idle does not corroborate | AF-7 / POST-injection (Repudiation) | GET-only classification path, zero POSTs | integration (offline harness + synthetic session list) | `python3 -m pytest tests/ -q -k "parent_supervising"` | ❌ W0 | ⬜ pending |
| TBD §8.5 | — | — | AC2 `parent_last_message` + `parent_last_message_id`: newest assistant `type:text`, skip synthetic `idle` + `reasoning`, no raw newline, ≤600 code points | Path steering (Tampering, V5) + server-text spoofing (Spoofing) | session-id validated before interpolation; `next_action` stays plugin-authored constant; enrichment is DATA | integration (offline harness + fake `/message` branch) | `python3 -m pytest tests/ -q -k "parent_last_message or enrichment"` | ❌ W0 | ⬜ pending |
| TBD §8.5 | — | — | AC3 zero active children → pre-change `done` payload byte-for-byte (golden; arm-time + event-driven); `outcome` preserved | — | N/A | golden/unit + integration | `python3 -m pytest tests/ -q -k "byte_compat or golden or ac3"` | ❌ W0 (write FIRST — pins boundary) | ⬜ pending |
| TBD §8.5 | — | — | AC4 no call to `/session/{id}/children`; resolution uses WAKE-10 `parentID` scan | — | N/A | unit (fake-client request recording) | `python3 -m pytest tests/ -q -k "ac4 or children_route"` | ❌ W0 | ⬜ pending |
| TBD §8.5 | — | — | AC5 forced `/message` failure → single-line parseable wake with status + tree, NO `parent_last_message`, same exit code; omission not fabrication; wake exactly once | Fabricated enrichment (Repudiation) + unbounded payload (DoS) | omission only, never fabrication; ≤600 cap + CR/LF strip | integration (offline harness, `messages_exc`-style injection) | `python3 -m pytest tests/ -q -k "ac5 or enrichment_failure"` | ❌ W0 | ⬜ pending |
| TBD §8.5 | — | — | AC6 suite floor ≥286/16 + new named tests; payload exactly one JSON line under `concise` | Unbounded payload (DoS) | single-line JSON, 1000-char budget | full-suite run + single-line assertion (`capsys`) | `python3 -m pytest -q` | ✅ floor verified (286/16) | ⬜ pending |
| TBD §8.5 | — | — | AC7 no duplicate wake when `--tree` armed (10-D) | — | N/A | integration (offline harness: `tree: True` + classification, exactly one line) | `python3 -m pytest tests/ -q -k "ac7 or duplicate_wake"` | ❌ W0 | ⬜ pending |
| TBD §8.5 | — | — | AC8 docs: README.md (:161-162), COVERAGE.md (:15), pilot skill (outside repo), REQUIREMENTS.md (:53-54, :118-119) | — | N/A | manual review (doc diff) | `git diff --stat plugin/README.md plugin/COVERAGE.md .planning/REQUIREMENTS.md` + skill file | ✅ targets located | ⬜ pending |
| TBD §8.5 | — | — | WAKE-12 payload budget: parent-supervising wake ≤1000 chars, single line | Unbounded payload (DoS) | ≤600 code-point cap + single-line + 1000-char budget | unit/integration (size assertion) | `python3 -m pytest tests/ -q -k "budget or concise"` | ❌ W0 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `tests/test_watcher.py` — extend `_FakeWatcherClient` with an additive exact-suffix `/message` route branch + `messages`/`messages_exc` pass-throughs in `_mock_watcher` (tests/test_watcher.py:83-326), placed BEFORE the generic `/session/<id>` fallback (fake's ordering discipline :184-238); additive extension only (D-07)
- [ ] `tests/test_watcher.py` — golden byte-compat fixture/test for AC3 (write FIRST — pins the zero-active-children boundary before the feature)
- [ ] `tests/` — predicate unit-test file(s) for the new shared `session_state` module (importable top-level via conftest `sys.path`)
- [ ] `tests/` — named regression tests: W13-1/2/3 (issue #5 verbatim), AC1/AC2/AC4/AC5/AC7, payload budget (placement: existing `test_watcher.py`/`test_tree_watch.py` or new named files — planner discretion; floor preservation is the constraint)
- [ ] `.gsd/tdd-evidence/13-NN/` — directory creation (does not exist in this worktree; main worktree has the 10-NN precedent) — RED→GREEN evidence per D-07
- [ ] Framework install: **none needed** (pytest existing)

*Existing infrastructure that already covers the rest (no gaps): test runner, `sys.path` harness, `watches_dir` isolation fixture, single-line capture pattern, session-list fake with `sessions_fn` attempt counting, `_FakeWatcherClient` POST/write recording (tests/test_watcher.py:240-242, AF-7 / T-10-18 proof).*

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Doc updates land in all four targets | AC8 | Documentation diff review — no automated test asserts prose | `git diff --stat plugin/README.md plugin/COVERAGE.md .planning/REQUIREMENTS.md` + inspect `gsd-opencode-pilot` skill file (outside repo) |
| Live AC1/AC3 samples against real installation | AC1/AC3 (live corroboration) | Deployment-gated behind Phase-12 human item **E-30** (installed-tree sync + `hermes gateway restart`); D-10 forbids claiming live before reload | Post-E-30: sync installed tree, restart gateway from a shell OUTSIDE the gateway process, then capture live parent-supervising + zero-active-children wakes; compare to offline golden |

*All other phase behaviors have automated verification (see Per-Task Verification Map).*

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 30s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
