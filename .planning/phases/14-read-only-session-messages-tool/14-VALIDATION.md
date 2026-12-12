---
phase: "14"
slug: "read-only-session-messages-tool"
# status lifecycle: draft (seeded by plan-phase) → validated (set by validate-phase §6)
# audit-milestone §5.5 distinguishes NOT-VALIDATED (draft) from PARTIAL (validated + nyquist_compliant: false) (#2117)
status: draft
nyquist_compliant: false
wave_0_complete: false
created: "2026-12-12"
---

# Phase 14 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.
> Source: `14-RESEARCH.md` § Validation Architecture (line 541) + § Environment Availability.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest (project venv, Python 3.14.9) |
| **Config file** | none — existing pytest discovery over `tests/` |
| **Quick run command** | `env -u PYTHONPATH /root/workspace/hermes-opencode-bridge/.venv/bin/python -m pytest tests/test_read_session_messages.py -x -q` (new file; adjust to plan's named tests) |
| **Full suite command** | `env -u PYTHONPATH /root/workspace/hermes-opencode-bridge/.venv/bin/python -m pytest tests/ -x -q` |
| **Estimated runtime** | ~30 seconds (offline suite; measured baseline 332 passed / 16 skipped at research time) |

**Environment note (measured this phase):** the worktree has NO `.venv` of its own — the README suite command (`env -u PYTHONPATH .venv/bin/python ...`) fails as written from the worktree. Verified working alternative: `/root/workspace/hermes-opencode-bridge/.venv/bin/python` executed with the worktree as CWD. Suite floor: ≥332 passed / 16 skipped plus phase-14 additions (README:218 "242" is stale).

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
| 14-XX-XX | XX | X | DOE-XX | T-14-XX / — | {expected secure behavior or "N/A"} | unit | `{command}` | ❌ W0 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky — map completed by the planner/executor as tasks land.*

---

## Wave 0 Requirements

- [ ] `tests/test_read_session_messages.py` — new offline test file (fixture richer than existing `_message_entry`: needs `time.created` timestamps, tool parts with `state` nesting, user-shape `text` messages)
- Existing infrastructure (fake-transport fixtures, `fake.posts == []` zero-POST precedent) covers the rest.

*If none: "Existing infrastructure covers all phase requirements."*

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Live v2.4.5 confirmation of `time.created` / tool-part `state` keys | DOE-02/DOE-04 | Optional probe — offline tests pin the schema-derived shape either way (research open question 1) | If probed: run against live `opencode serve`, compare one finished session's message payload |

*Otherwise: "All phase behaviors have automated verification."*

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 60s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
