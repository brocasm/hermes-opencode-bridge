---
phase: 16-tool-call-argument-integrity
verified: 2026-12-15T20:30:00Z
status: passed
score: 7/7 must-haves verified
covered_files:
  - ".planning/debug/toolcall-json-parse-issue16.md"
  - ".planning/phases/16-tool-call-argument-integrity/16-01-PLAN.md"
  - ".planning/phases/16-tool-call-argument-integrity/16-01-SUMMARY.md"
  - ".planning/phases/16-tool-call-argument-integrity/16-02-PLAN.md"
  - ".planning/phases/16-tool-call-argument-integrity/16-02-SUMMARY.md"
  - ".planning/phases/16-tool-call-argument-integrity/16-03-PLAN.md"
  - ".planning/phases/16-tool-call-argument-integrity/16-03-SUMMARY.md"
  - "plugin/README.md"
  - "plugin/schemas.py"
  - "plugin/tools.py"
  - "tests/test_answer_form.py"
  - "tests/test_prompt_session.py"
  - "tests/test_schema_shape.py"
covered_digest: "v4:sha256:d8e5c6e5daa494a2076ea4754ceb46f717add92987a23a0ecdf5a14b8ee2a634"
behavior_unverified: 0
overrides_applied: 0
---

# Phase 16: Tool-Call Argument Integrity — Verification Report

**Phase Goal:** Tool-call arguments to `prompt_session` and `answer_form` — including accented text over 500 chars — survive the model→Hermes→plugin path intact and as valid JSON, without any scratch-file or scratch-script workaround, and a permanent regression test prevents schema-shape regressions.
**Verified:** 2026-12-15
**Status:** passed
**Re-verification:** No — initial verification
**Verdict:** PASS

## Goal Achievement

### Observable Truths

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | TGATE-01 — prompt_session integrity: schemas carry `parameters` wrapper; long accented payload arrives intact | ✓ VERIFIED | `plugin/schemas.py`: `grep -c '"parameters"'` = 14; `tests/test_schema_shape.py::test_all_14_schemas_have_parameters_wrapper`, `test_14_name_list_is_exact`, `test_prompt_session_schema_content_identity`; integrity test `tests/test_prompt_session.py::test_prompt_integrity_long_accented_payload_roundtrip` (>500 code points, accents + emoji, exact identity at handler) — passed in full suite |
| 2 | TGATE-02 — answer_form integrity: accented reason consumes form, pending count 0 | ✓ VERIFIED | `tests/test_answer_form.py::test_answer_form_accented_reason_consumes_form_and_pending_count_zero` — passed in full suite; `test_answer_schema_content_identity` pins ANSWER_SCHEMA content |
| 3 | TGATE-03 — no scratch-script dependency: file/stdin escape hatches implemented with validation-before-side-effect | ✓ VERIFIED | `plugin/schemas.py:62,119` (`answers_file`, `prompt_file` with explicit-param precedence documented and implemented: `plugin/tools.py:291-297`, `:1561-1567`); `_read_payload_file` (`plugin/tools.py:184+`) enforces UTF-8, structured errors pre-HTTP, 1 MB cap, `O_NOFOLLOW` (`:219`), inode identity post-open (`:241`) — S-16-B fix at 1987b0c; tests: `test_prompt_file_reads_payload_verbatim`, `test_prompt_file_missing_returns_error_no_herdr`, `test_answers_file_reads_json_payload_verbatim`, `test_answers_file_missing_empty_or_invalid_returns_error_no_post`, `test_answers_file_rejects_traversal_and_symlink`, `test_answers_file_rejects_symlinked_directory_component`, `test_answers_file_intermediate_swap_between_walk_and_open_rejected` (S-16-B named test), `test_answers_file_size_cap_boundary_and_oversize`, `test_answers_file_non_utf8_returns_error_no_post`, `test_answers_file_nul_byte_path_rejected_no_post` — all passed |
| 4 | TGATE-04 — skill procedure updated; scratch workaround REMOVED-historical | ✓ VERIFIED | `/root/.hermes/profiles/gsd-pm/skills/gsd/gsd-opencode-pilot/SKILL.md` rules 4/7/9 + Commands: issue #16 marked RESOLVED-WITH-EVIDENCE, canonical path = `prompt_file`/`answers_file`; `prompt_agent.py`/`answer_form_safe.py` marked "REMOVED from the active procedure (historical note only)"; `do not recreate wrap_*.py`. Evidence: `.gsd/tdd-evidence/16-03/skill-diff.txt` |
| 5 | TGATE-05 — faulty layer identified with evidence + remedied/escalated | ✓ VERIFIED | Debug artefact `.planning/debug/toolcall-json-parse-issue16.md` (AND-gate root cause, file:line anchors: registry.py silent pass-through, `_EMPTY_SCHEMA` substitution, strict-parse detector exonerated handlers); bridge-side remedy committed (1c0551d schema re-shape, 2405149 file params); cross-repo escalation posted as comment 4718 on issue #16 with read-back verification (`.gsd/tdd-evidence/16-03/cross-repo-issue.json`; PO decision recorded: no Grevire/hermes-agent repo on this Gitea instance) |
| 6 | Falsifiable acceptance conditions (issue DoR comment 4587 a–e) | ✓ VERIFIED | (a) TGATE-01 integrity test; (b) TGATE-02 consume+count-0 test; (c) real string schemas + file/stdin helpers → no scratch-script need; (d) skill fallback updated (truth 4); (e) faulty layer identified + remedied + escalated (truth 5) |
| 7 | Suite ratchet held | ✓ VERIFIED | `env -u PYTHONPATH /usr/bin/python3 -m pytest tests/ -q` at HEAD 49f4e27: **445 passed, 16 skipped, 0 failed** in 34.07s (ratchet ≥ 434/16 + new tests) |

**Score:** 7/7 truths verified (0 behavior-unverified)

### Required Artifacts

| Artifact | Expected | Status | Details |
|----------|----------|--------|---------|
| `plugin/schemas.py` | 14 schemas under `parameters` wrapper, content identity preserved | ✓ VERIFIED | 14 wrappers; `git diff 9a868a1 HEAD` shows re-shape (indentation under `parameters`) + only the two sanctioned file params; content identity tests pin properties/required |
| `plugin/tools.py` | file-param handlers + hardened reader | ✓ VERIFIED | `_read_payload_file` + both handler integrations; +54/−11 lines vs pre-phase |
| `tests/test_schema_shape.py` | shape + content-identity regression test | ✓ VERIFIED | 4 tests, passed |
| `tests/test_prompt_session.py` / `test_answer_form.py` | integrity + file-param tests | ✓ VERIFIED | passed in full suite |
| `.planning/debug/toolcall-json-parse-issue16.md` | root-cause artefact | ✓ VERIFIED | committed, anchors present |
| `.gsd/tdd-evidence/16-03/` | skill-diff + cross-repo evidence | ✓ VERIFIED | both present |

### Key Link Verification

| From | To | Via | Status |
|------|----|-----|--------|
| `plugin/schemas.py` wrappers | `tests/test_schema_shape.py` | direct assertions on all 14 schemas | WIRED |
| `prompt_file`/`answers_file` schema props | `plugin/tools.py` handlers | `params.get(...)` precedence + `_read_payload_file` | WIRED |
| handlers | herdr/HTTP calls | file read/validation strictly precedes side effects (structured-error tests assert "no herdr"/"no post") | WIRED |
| skill SKILL.md | issue #16 evidence | RESOLVED-WITH-EVIDENCE cross-reference | WIRED |

### Data-Flow Trace (Level 4)

Not applicable — no rendered dynamic data; payloads flow file→handler→HTTP with identity asserted by tests (verbatim read tests).

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
|----------|---------|--------|--------|
| Full suite ratchet | `env -u PYTHONPATH /usr/bin/python3 -m pytest tests/ -q` | 445 passed, 16 skipped | ✓ PASS |
| SHA existence | `git cat-file -e` fa9a1ca, 1987b0c, 540113e, 49f4e27 | all resolve | ✓ PASS |

### Requirements Coverage

| Requirement | Status | Evidence |
|-------------|--------|----------|
| TGATE-01 | ✓ SATISFIED | Truth 1 |
| TGATE-02 | ✓ SATISFIED | Truth 2 |
| TGATE-03 | ✓ SATISFIED | Truth 3 |
| TGATE-04 | ✓ SATISFIED | Truth 4 |
| TGATE-05 | ✓ SATISFIED | Truth 5 |

No orphaned requirements.

### Scope Fences

- `plugin/__init__.py` untouched since a1811ee (Phase 15) — tool count 14 unchanged ✓
- No edits under `/usr/local/lib/hermes-agent/**` ✓ (escalation via issue comment only)
- Branch `gsd/issues-8-15-16-17` only; no merge/push ✓
- PM-owned files: one commit (16c0c1e) staged `.planning/config.json` — model-override change explicitly marked "PO decision" in the commit message; permitted under project rules (explicit user decision), recorded as ℹ️ Info, not a gap.

### Anti-Patterns Found

None blocking. No TBD/FIXME/XXX markers introduced in phase-modified source files.

### Zero-Debt

`16-REVIEW-DISPOSITION.md`: `open: 0`; S-16-B closed at 1987b0c (RED 540113e); security audit `16-SECURITY-AUDIT.json`: SECURED, threats_open 0. All claimed SHAs resolve via `git cat-file -e`.

### Human Verification Required

None. The optional live Hermes tool_call check (SPEC TGATE-01) is explicitly optional; offline integrity + shape tests satisfy the acceptance criterion.

### Gaps Summary

None. Phase goal achieved: schemas re-shaped with permanent regression gate, file/stdin escape hatches hardened (S-16-B closed), skill procedure updated, root cause identified/remedied/escalated, suite ratchet 445/16 held, zero-debt ledger clean.

**Recommended next action:** proceed to ship (PO-owned merge/push decision).

---

_Verified: 2026-12-15T20:30:00Z_
_Verifier: the agent (gsd-verifier)_