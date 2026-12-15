---
phase: 16-tool-call-argument-integrity
fixed_at: 2026-12-15T16:40:00Z
review_path: .planning/phases/16-tool-call-argument-integrity/REVIEW.md
iteration: 1
findings_in_scope: 5
fixed: 5
skipped: 0
status: all_fixed
---

# Phase 16: Code Review Fix Report

**Fixed at:** 2026-12-15T16:40:00Z
**Source review:** `.planning/phases/16-tool-call-argument-integrity/REVIEW.md`
**Iteration:** 1
**Directive:** PM zero-debt — fix ALL findings; no silent deferrals; TDD RED→GREEN per behavior-changing finding (D-05/D-14).

**Summary:**
- Findings in scope: 5 (3 Warning + 2 Info)
- Fixed: 5
- Skipped: 0

## Fixed Issues

### WR-01: Symlink rejection enforced only on the final path component — fixed

**Files modified:** `plugin/tools.py`, `tests/test_prompt_session.py`, `tests/test_answer_form.py`
**RED commit:** `ca42265` (evidence `.gsd/tdd-evidence/16-fix/wr01-RED.txt` — both named tests FAIL pre-fix: read succeeds through symlinked directory)
**GREEN commit:** `9ad554b` (evidence `.gsd/tdd-evidence/16-fix/wr01-GREEN.txt`)
**Named tests:** `test_prompt_file_rejects_symlinked_directory_component`, `test_answers_file_rejects_symlinked_directory_component`
**Applied fix:** `_read_payload_file` now walks EVERY path component of the literal (unresolved) path — `(expanded, *expanded.parents)` — and rejects any symlinked element BEFORE `resolve(strict=True)`. The docstring's "no redirect following" claim is now truthful for intermediate components too (docstring updated to say "in ANY path component"). Both file hatches share the helper, so both are covered.

### WR-02: stat→read TOCTOU window defeats both the size cap and the symlink check — fixed

**Files modified:** `plugin/tools.py`, `tests/test_prompt_session.py`
**RED commit:** `4712da8` (evidence `.gsd/tdd-evidence/16-fix/wr02-RED.txt` — both named tests FAIL pre-fix: unbounded `read_bytes()` follows both races)
**GREEN commit:** `8219fe4` (evidence `.gsd/tdd-evidence/16-fix/wr02-GREEN.txt`)
**Named tests:** `test_prompt_file_growth_after_stat_cannot_defeat_cap` (deterministic cap-race simulation: `Path.stat` lies about size, real file stays oversize), `test_prompt_file_symlink_swap_between_resolve_and_open_rejected` (deterministic swap simulation inside `Path.resolve`)
**Applied fix:** validate-and-read collapsed into one atomic open per the review direction: `os.open(resolved, os.O_RDONLY | os.O_NOFOLLOW)` (fd cannot be re-pointed → symlink-swap window closed), size check via `os.fstat(fd)`, and a bounded read loop reading at most `_PAYLOAD_FILE_MAX_BYTES + 1` bytes with overflow rejection (cap race closed — a file that grows after fstat is rejected, never read unbounded into memory). fd closed in `finally`.

### WR-03: Advertised guard paths are untested — fixed

**Files modified:** `tests/test_prompt_session.py`, `tests/test_answer_form.py`
**Commit:** `4843aa9` (evidence `.gsd/tdd-evidence/16-fix/wr03-GREEN.txt`)
**Named tests:** `test_prompt_file_size_cap_boundary_and_oversize`, `test_answers_file_size_cap_boundary_and_oversize`, `test_answers_file_non_utf8_returns_error_no_post`, `test_prompt_file_nul_byte_path_rejected_no_herdr`, `test_answers_file_nul_byte_path_rejected_no_post`
**Applied fix:** five named tests covering the three advertised contract paths: (1) 1 MB cap boundary for BOTH params — exactly-at-cap accepted (payload delivered verbatim / one POST), cap+1 structured error naming the param and the limit with zero herdr calls / zero POSTs; (2) `answers_file` non-UTF-8 (`b"\xff\xfe bad"`) → structured error naming `answers_file` + UTF-8 before `json.loads`, zero POSTs; (3) NUL-byte path for BOTH params → structured error before any filesystem access, zero invocations/POSTs. RED N/A: the guards already exist in current code — the finding is a coverage gap, not a missing guard; the tests verify PASS against current code and are themselves the guard (documented in the evidence file).

### IN-01: Vacuous integrity assertion in the TGATE-01 test — fixed (choice: REMOVE)

**Files modified:** `tests/test_prompt_session.py`
**Commit:** `7ace556` (direct fix commit — test-only edit, no behavior change; PIN-style per phase-15 precedent)
**Named test:** `test_prompt_integrity_long_accented_payload_roundtrip` (still passes)
**Applied fix:** the `json.dumps`/`json.loads` self-roundtrip trio (wire → params → `params["prompt"] == prompt`) was DELETED — it cannot fail for any string and issue #16's failure occurred downstream of that layer (registry projection → Anthropic `_EMPTY_SCHEMA` → model emission), so it proved nothing about the wire path it claimed to model. The comment now documents the removal and names the genuinely meaningful guards that remain: the schema-shape assertion and the argv code-point/byte identity assertions. `params` is built directly as a plain dict for the handler call.

### IN-05: `required: ["prompt"]` vs the documented optional-prompt escape hatch — fixed (doc clarification)

**Files modified:** `plugin/README.md` (schema content UNTOUCHED — D-08 lock binding, verified `git diff --quiet plugin/schemas.py`)
**Commit:** `44da5df` (direct fix commit — doc-only edit, no behavior change)
**Applied fix:** the `prompt` parameter bullet in the `prompt_session` section now carries a schema-contract note: `PROMPT_SESSION_SCHEMA` keeps `required: ["prompt"]` (D-08 lock), so omitting `prompt` is intentionally outside the schema contract; the `prompt_file` hatch is an advanced escape route reachable only by an orchestrator-driven call that deliberately omits the required argument (a schema-guided model always emits the inline `prompt`); it bypasses schema-required enforcement — NOT the handler's validation. No `answers_file`-side note needed: `ANSWER_SCHEMA` requires only `session_id`/`form_id`, so that hatch is fully schema-compliant.

## Skipped Issues

None — zero deferrals.

## Verification

- **Where verification ran:** the designated worktree `/root/workspace/hermes-opencode-bridge-wt-issues` (branch `gsd/issues-8-15-16-17`) — per the task directive and D-15 (work stays on this branch; no checkout/switch/merge/push). Reproducible from this tree.
- **Tier 1:** every modified section re-read post-edit; fix text present, surrounding code intact.
- **Tier 2:** `ast.parse` on `plugin/tools.py` after each edit (SYNTAX-OK); targeted pytest runs per fix (RED failures assertion-only, GREEN all-pass).
- **Full suite (post-fix):** `env -u PYTHONPATH /usr/bin/python3 -m pytest tests/ -q` → **443 passed, 16 skipped** (ratchet ≥ 434/16 met; baseline 434 + 9 new tests).
- **Tool count:** `grep -c 'ctx.register_tool(' plugin/__init__.py` → **14** (unchanged; `plugin/__init__.py` untouched).
- **SHAs:** all 7 commits verified with `git cat-file -e <sha>^{commit}` — OK.
- **Schema lock:** `plugin/schemas.py` byte-identical (D-08 — shape-only lock; the two file params from 16-02 remain the only sanctioned content additions).

---

_Fixed: 2026-12-15T16:40:00Z_
_Fixer: the agent (gsd-code-fixer)_
_Iteration: 1_