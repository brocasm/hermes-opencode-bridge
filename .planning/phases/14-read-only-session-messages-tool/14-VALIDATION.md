---
phase: "14"
slug: "read-only-session-messages-tool"
# status lifecycle: draft (seeded by plan-phase) → validated (set by validate-phase §6)
# audit-milestone §5.5 distinguishes NOT-VALIDATED (draft) from PARTIAL (validated + nyquist_compliant: false) (#2117)
status: validated
nyquist_compliant: true
wave_0_complete: true
created: "2026-12-12"
---

# Phase 14 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.
> Source: `14-RESEARCH.md` § Validation Architecture (line 541) + § Environment Availability.
> Audited 2026-12-12 (validate-phase State A): 0 gaps — all requirements COVERED by automated, green tests.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest (project venv, Python 3.14.9) |
| **Config file** | none — existing pytest discovery over `tests/` |
| **Quick run command** | `env -u PYTHONPATH /root/workspace/hermes-opencode-bridge/.venv/bin/python -m pytest tests/test_read_session_messages.py tests/test_install.py -q` |
| **Full suite command** | `env -u PYTHONPATH /root/workspace/hermes-opencode-bridge/.venv/bin/python -m pytest tests/ -x -q` |
| **Estimated runtime** | ~30 seconds (offline suite; measured baseline 332 passed / 16 skipped at research time; phase end 369 passed / 16 skipped) |

**Environment note (measured this phase):** the worktree has NO `.venv` of its own — the README suite command (`env -u PYTHONPATH .venv/bin/python ...`) fails as written from the worktree. Verified working alternative: `/root/workspace/hermes-opencode-bridge/.venv/bin/python` executed with the worktree as CWD. Suite floor: ≥332 passed / 16 skipped plus phase-14 additions (README:218 "242" is stale — refreshed to 369 by 14-04).

---

## Sampling Rate

- **After every task commit:** Run the quick run command for the task's named tests
- **After every plan wave:** Run the full suite command
- **Before `/gsd-verify-work`:** Full suite must be green
- **Max feedback latency:** 60 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 14-01-T1 | 14-01 | 1 | DOE-01/03/05/06/07 | T-14-01..05 | invalid session_id → structured error, zero requests; GET-only zero-POST; idle excluded | unit | `env -u PYTHONPATH /root/workspace/hermes-opencode-bridge/.venv/bin/python -m pytest tests/test_read_session_messages.py -q` | ✅ | ✅ green |
| 14-01-T2 | 14-01 | 1 | DOE-01/06 | T-14-06 | strict `^ses_[A-Za-z0-9_-]+$` gate before URL interpolation; single query-less GET | unit | quick command + `grep -v '^\s*#' plugin/__init__.py \| grep -c 'ctx.register_tool('` = 13 | ✅ | ✅ green |
| 14-01-T3 | 14-01 | 1 | DOE-03 | — | defensive shape reads (user top-level `text`, nested `time.created`, no fabricated values) | unit | quick command | ✅ | ✅ green |
| 14-02-T1 | 14-02 | 2 | DOE-02/03/07 | T-14-08 | newest ASSISTANT selection without finish gate; trailing user/idle skipped | unit | quick command | ✅ | ✅ green |
| 14-02-T2 | 14-02 | 2 | DOE-02 | T-14-09 | exact five-key ok shape / two-key empty shape, no fabricated fields | unit | quick command | ✅ | ✅ green |
| 14-02-T3 | 14-02 | 2 | DOE-03/07 | T-14-10 | `"\n"` separator pinned (held-out); verbatim >1000 code points; `_extract_final_text`/`oneshot_session` untouched | unit | quick command | ✅ | ✅ green |
| 14-03-T1 | 14-03 | 3 | DOE-09/03 | T-14-13 | closed role set (assistant/user/all); unknown role → structured error, zero requests | unit | quick command | ✅ | ✅ green |
| 14-03-T2 | 14-03 | 3 | DOE-03/07 | T-14-13 | role validation before fetch; idle skip defence-in-depth; `last_text_only` ignores role | unit | quick command | ✅ | ✅ green |
| 14-03-T3 | 14-03 | 3 | DOE-04/01 | T-14-11/12/14 | bool-first limit precision (`True`/`5.0`/`"5"`/`0`/`-1` → error); `{name,status}` from `state.status` only; default omits key | unit | quick command | ✅ | ✅ green |
| 14-04-T1 | 14-04 | 4 | DOE-08 | T-14-15 | published count 12→13 consistent; no stale literals | docs gate | `grep -c '12 tools' plugin/README.md` = 0 + count greps | ✅ | ✅ green |
| 14-04-T2 | 14-04 | 4 | DOE-08 | T-14-16/17 | COVERAGE row extended (never replaced); root README counts in both locations | docs gate | grep gates on COVERAGE.md + README.md | ✅ | ✅ green |
| 14-04-T3 | 14-04 | 4 | DOE-08/01 | T-14-18/19 | NEG-5 repo boundary (BASE=ec044b3, zero violations); NEG-6 no message-content persistence; registration=13; AC1..AC8 audit | gate | full suite + boundary greps + `.gsd/tdd-evidence/14-04/t3-gates.txt` | ✅ | ✅ green |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky — map completed by the planner/executor as tasks land.*

---

## Wave 0 Requirements

- [x] `tests/test_read_session_messages.py` — new offline test file with richer-than-`_message_entry` fixture (`time.created` timestamps, tool parts with `state` nesting, user-shape `text` messages) — built in 14-01 T1 (13 named slice tests)
- Existing infrastructure (fake-transport fixtures, `fake.posts == []` zero-POST precedent) covers the rest.

*If none: "Existing infrastructure covers all phase requirements."*

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Live v2.4.5 confirmation of `time.created` / tool-part `state` keys | DOE-02/DOE-04 | Optional probe — offline tests pin the schema-derived shape either way (research open question 1, RESOLVED) | If probed: run against live `opencode serve`, compare one finished session's message payload |

*Otherwise: "All phase behaviors have automated verification."*

---

## Validation Sign-Off

- [x] All tasks have `<automated>` verify or Wave 0 dependencies
- [x] Sampling continuity: no 3 consecutive tasks without automated verify
- [x] Wave 0 covers all MISSING references
- [x] No watch-mode flags
- [x] Feedback latency < 60s
- [x] `nyquist_compliant: true` set in frontmatter

**Approval:** validated — 2026-12-12, Nyquist audit State A (0 gaps found / 0 resolved / 0 escalated; 37 named tests + install-count assertions green at audit time)

## Validation Audit 2026-12-12

| Metric | Count |
|---|---|
| Gaps found | 0 |
| Resolved | 0 |
| Escalated | 0 |
