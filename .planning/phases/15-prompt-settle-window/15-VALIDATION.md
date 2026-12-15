---
phase: "15"
slug: "prompt-settle-window"
status: validated
nyquist_compliant: true
wave_0_complete: false
created: "2026-12-15"
---

# Phase 15 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.
> Reconstructed from artifacts (State B); audited by gsd-nyquist-auditor (commit `190e424` filled the single gap).

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 8.x (offline: monkeypatched `tools.subprocess.run` / `tools._client.build_client`; no network, no real herdr) |
| **Config file** | none — repo-first plugin import shim per test file header |
| **Quick run command** | `/usr/bin/python3 -m pytest tests/test_prompt_session.py tests/test_install.py -q` (≈1.8 s) |
| **Full suite command** | `/usr/bin/python3 -m pytest -q` (≈32 s) |
| **Estimated runtime** | ~32 seconds |
| **Result @ HEAD** | 411 passed / 16 skipped |

---

## Sampling Rate

- **After every task commit:** run `/usr/bin/python3 -m pytest tests/test_prompt_session.py tests/test_install.py -q`
- **After every plan wave:** run `/usr/bin/python3 -m pytest -q`
- **Before `/gsd-verify-work`:** full suite must be green
- **Max feedback latency:** ~32 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 15-01-T1 | 15-01 | 1 | WAKE-14/15/17/18/19 | T-15-01..04 | validation before any external call; read-only | unit | `pytest tests/test_prompt_session.py -q` | ✅ | ✅ green (RED) |
| 15-01-T2 | 15-01 | 1 | WAKE-14/15/17/18/19 | T-15-01..04 | verbatim port, 7-key contract, count-14 lock | unit | `pytest tests/test_prompt_session.py tests/test_install.py -q` | ✅ | ✅ green |
| 15-02-T1 | 15-02 | 2 | WAKE-14/15/17 | T-15-05..07 | bounded settle, never-raise | unit | `pytest tests/test_prompt_session.py -q` | ✅ | ✅ green (RED) |
| 15-02-T2 | 15-02 | 2 | WAKE-14/15/17 | T-15-05..07 | bool-first validation before any herdr call | unit | `pytest tests/test_prompt_session.py -q` | ✅ | ✅ green |
| 15-02-T3 | 15-02 | 2 | WAKE-14/15/17 | T-15-08 | backfill never overwrites caller id; residual-race note | unit | `pytest tests/test_prompt_session.py -q` | ✅ | ✅ green |
| 15-03-T1 | 15-03 | 3 | WAKE-16 | T-15-09..11 | fresh-child classifier, inconclusive degradation | unit | `pytest tests/test_prompt_session.py -q` | ✅ | ✅ green (RED) |
| 15-03-T2 | 15-03 | 3 | WAKE-16 | T-15-09..11 | single GET /session post-loop, array-always | unit | `pytest tests/test_prompt_session.py -q` | ✅ | ✅ green |
| 15-03-T3 | 15-03 | 3 | WAKE-16/18 | T-15-09/10 | read-only request-log proof | unit | `pytest tests/test_prompt_session.py -q` | ✅ | ✅ green |
| 15-04-T1 | 15-04 | 4 | WAKE-19 | T-15-12 | docs parity (residual race, count 14) | docs | `grep -n prompt_session plugin/README.md` | ✅ | ✅ green |
| 15-04-T2 | 15-04 | 4 | WAKE-18/19 | T-15-13 | no-REST-prompt contract pinned | unit | `pytest tests/test_prompt_session.py -q -k never_posts` | ✅ | ✅ green |
| 15-04-T3 | 15-04 | 4 | WAKE-17/18/19 | T-15-12..14 | final gates + evidence capture | gates | `.gsd/tdd-evidence/15-04/t3-gates.txt` | ✅ | ✅ green |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

Existing infrastructure covers all phase requirements — pytest present, `tests/test_prompt_session.py` and `tests/test_install.py` created in wave 1 (15-01-T1/T2).

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Live settle-window observation | WAKE-14/17 | real `herdr agent prompt` against a live OpenCode session; offline fakes model the seq bump but real bump latency within the 3 s window is environment-specific | launch a herdr-backed session, call `prompt_session`, observe `settled: true` + `state_change_seq_after > before` within the bound |
| Live GET /session payload shape | WAKE-16 | real server envelope is environment-specific; both bare-list and `{"data":[...]}` shapes are pinned offline | call `prompt_session` on a live stack with a child session; verify `fresh_children` populated |
| Repo→installed tree sync + gateway restart | — | PO/deploy-owned per CONTEXT deferred items | rsync repo → installed tree, `hermes gateway restart` from outside the gateway process |

---

## Validation Audit

| Date | Gaps found | Resolved | Escalated | By |
|------|-----------|----------|-----------|-----|
| 2026-12-15 | 1 | 1 | 0 | gsd-nyquist-auditor (`190e424`) |

Gap detail: SPEC edge row (empty/WAKE-16) — empty session list → `child_enumeration: inconclusive` was only implicitly exercised; `test_empty_session_list_is_inconclusive` added (bare-list AND `{"data": []}` wrapper → inconclusive, no `fresh_children`, settled untouched, no POST).

Caveat (WARNING-grade, not a gap): `test_settle_elapsed_within_bound` uses a 0.2 s tolerance on a 120 ms bound (one post-deadline poll is structurally included in elapsed time); deterministic and repeatedly green, tolerance coarse relative to the bound.

---

## Validation Sign-Off

- [x] All tasks have `<automated>` verify or Wave 0 dependencies
- [x] Sampling continuity: no 3 consecutive tasks without automated verify
- [x] Wave 0 covers all MISSING references
- [x] No watch-mode flags
- [x] Feedback latency < 40 s
- [x] `nyquist_compliant: true` set in frontmatter

**Approval:** approved 2026-12-15