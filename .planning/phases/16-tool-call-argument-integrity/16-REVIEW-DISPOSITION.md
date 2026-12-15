---
phase: 16
generated_at: 2026-12-15T16:40:00Z
source_review: .planning/phases/16-tool-call-argument-integrity/REVIEW.md
directive: PM zero-debt — fix ALL findings; no silent deferrals; TDD RED→GREEN per finding
branch: gsd/issues-8-15-16-17
checkout: /root/workspace/hermes-opencode-bridge-wt-issues (designated phase worktree per task directive; D-15 — no checkout/switch/merge/push)
---

# Phase 16 — Review Disposition Ledger

Every finding below is **fixed**. Zero deferrals. Every closing SHA was
verified with `git cat-file -e <sha>^{commit}` (all 7 OK at generation time).
TDD evidence: `.gsd/tdd-evidence/16-fix/` (committed with each RED/GREEN commit).

## Findings

### WR-01 — Symlink rejection enforced only on the final path component — **fixed**

- **RED:** `ca42265` (test(16-fix): WR-01 RED — evidence `wr01-RED.txt`: both named tests FAIL pre-fix, read succeeds through a symlinked intermediate directory)
- **GREEN (closing):** `9ad554b` (fix(16-fix): WR-01 — evidence `wr01-GREEN.txt`)
- **Named tests:** `test_prompt_file_rejects_symlinked_directory_component`, `test_answers_file_rejects_symlinked_directory_component`
- **Fix:** `_read_payload_file` (`plugin/tools.py`) walks EVERY component of the
  literal (unresolved) path — `(expanded, *expanded.parents)` — rejecting any
  symlinked element BEFORE `resolve(strict=True)` (which follows intermediates
  by design). Docstring updated: symlinks rejected "in ANY path component".
  Both hatches share the helper → both covered.

### WR-02 — stat→read TOCTOU window defeats both the size cap and the symlink check — **fixed**

- **RED:** `4712da8` (evidence `wr02-RED.txt`: cap-race and symlink-swap simulations both FAIL pre-fix — unbounded `read_bytes()` follows both)
- **GREEN (closing):** `8219fe4` (fix(16-fix): WR-02 — evidence `wr02-GREEN.txt`)
- **Named tests:** `test_prompt_file_growth_after_stat_cannot_defeat_cap` (deterministic: `Path.stat` lies about size while the real file stays oversize — the stat-based cap check sees 1 byte, the fd-based check does not), `test_prompt_file_symlink_swap_between_resolve_and_open_rejected` (deterministic: swap performed inside the `Path.resolve` hook)
- **Fix:** validate-and-read collapsed into ONE atomic open per the review
  direction: `os.open(resolved, os.O_RDONLY | os.O_NOFOLLOW)` (fd cannot be
  re-pointed → swap window closed), size via `os.fstat(fd)`, bounded read loop
  of at most `_PAYLOAD_FILE_MAX_BYTES + 1` bytes with overflow rejection (cap
  race closed — a file grown after fstat is rejected, never read unbounded),
  fd closed in `finally`.

### WR-03 — Advertised guard paths untested (size cap, answers_file non-UTF-8, NUL path) — **fixed**

- **Commit:** `4843aa9` (test(16-fix): WR-03 — evidence `wr03-GREEN.txt`)
- **RED N/A:** the guards already exist in current code (cap check, strict
  UTF-8 decode, NUL guard) — the finding is a COVERAGE gap, not a missing
  guard. The tests verify PASS against current code and are themselves the
  guard (documented in the evidence file).
- **Named tests:** `test_prompt_file_size_cap_boundary_and_oversize`,
  `test_answers_file_size_cap_boundary_and_oversize`,
  `test_answers_file_non_utf8_returns_error_no_post`,
  `test_prompt_file_nul_byte_path_rejected_no_herdr`,
  `test_answers_file_nul_byte_path_rejected_no_post`
- **Fix:** five named tests per the reviewer's expectations: (1) cap boundary
  for BOTH params — exactly-at-cap accepted (verbatim payload / one POST),
  cap+1 structured error naming param + limit with zero herdr calls / zero
  POSTs; (2) `answers_file` binary `b"\xff\xfe bad"` → structured error naming
  `answers_file` + UTF-8 before `json.loads`, zero POSTs; (3) NUL-byte path
  for BOTH params → structured error before any filesystem access, zero
  invocations/POSTs.

### IN-01 — Vacuous integrity assertion in the TGATE-01 test — **fixed** (choice: REMOVE)

- **Commit:** `7ace556` (direct fix commit — test-only edit, no behavior change;
  PIN-style per phase-15 IN-01 precedent; `test_prompt_integrity_long_accented_payload_roundtrip` still passes)
- **Choice documented:** the `json.dumps`/`json.loads` self-roundtrip cannot
  fail for any string and issue #16's failure occurred DOWNSTREAM of that
  layer (registry projection → Anthropic `_EMPTY_SCHEMA` → model emission),
  so it was deleted rather than relabelled. The meaningful guards remain and
  are now named in the comment: the schema-shape assertion and the argv
  code-point/byte identity assertions.

### IN-05 — `required: ["prompt"]` vs the documented optional-prompt escape hatch — **fixed** (doc clarification)

- **Commit:** `44da5df` (direct fix commit — doc-only edit, no behavior change)
- **Named surface:** `plugin/README.md` `prompt_session` → `prompt` parameter bullet
- **Fix:** schema-contract note added: `PROMPT_SESSION_SCHEMA` keeps
  `required: ["prompt"]` (D-08 lock — binding, schema content untouched,
  verified byte-identical); omitting `prompt` is intentionally outside the
  schema contract; the `prompt_file` hatch is an advanced escape route reachable
  only by an orchestrator-driven call that deliberately omits the required
  argument (a schema-guided model always emits the inline `prompt`); it
  bypasses schema-required enforcement — NOT handler validation. No
  `answers_file`-side note needed (`ANSWER_SCHEMA` requires only
  `session_id`/`form_id` — that hatch is fully schema-compliant).

### S-16-B — Intermediate-component swap window between walk/resolve and open (security supplemental) — **fixed**

- **Finding:** security audit supplemental S-16-B (low, TOCTOU residual of WR-02):
  `os.O_NOFOLLOW` covers only the FINAL component; an intermediate directory
  swapped to a symlink between the per-component walk / `resolve()` and the
  re-traversing `os.open()` could redirect the read. Recorded in
  `16-SECURITY-AUDIT.json` (re-dispatch audit, commit `e4c9dff`).
- **RED:** `540113e` (test(16-fix): S-16-B RED — evidence `S-16-B-RED.txt`:
  both named tests FAIL pre-fix — the swapped intermediate is followed and the
  redirected read returns `ok`)
- **GREEN (closing):** `1987b0c` (fix(16-fix): S-16-B — evidence
  `S-16-B-GREEN.txt`: 77 passed / 1 skipped targeted run)
- **Named tests:** `test_prompt_file_intermediate_swap_between_walk_and_open_rejected`,
  `test_answers_file_intermediate_swap_between_walk_and_open_rejected`
  (deterministic: the intermediate directory is swapped to a symlink inside the
  `Path.resolve` hook — after the walk passes, before the open in the pre-fix
  order)
- **Fix:** `_read_payload_file` (`plugin/tools.py`) now opens FIRST — one
  `os.open(expanded, O_RDONLY | O_NOFOLLOW)` fd on the literal path — and runs
  validation AFTER the open: per-component symlink walk (WR-01 re-run), strict
  resolve + regular-file check, and a NEW fd↔path inode identity check
  (`os.fstat(fd)` vs `os.stat(resolved)`) that fails CLOSED on any swap.
  Validation and read share ONE fd — no window between check and read; any
  intermediate swap is rejected as a structured error before any side effect.
  All prior guards intact (NUL/`..`/empty pre-FS rejection, strict UTF-8,
  1 MB fstat cap + bounded cap+1 read, error-before-side-effect semantics).
  Audit artefact updated in place: S-16-B `status: closed`,
  `fixed_at_commit: 1987b0c`.

## Verification summary

- **Full suite:** `env -u PYTHONPATH /usr/bin/python3 -m pytest tests/ -q` →
  **443 passed, 16 skipped** (ratchet ≥ 434/16 met: baseline 434 + 9 new
  tests = 443; ran in the designated phase worktree per task directive —
  reproducible from this tree).
- **Tool count:** `grep -c 'ctx.register_tool(' plugin/__init__.py` → **14**
  (unchanged; `plugin/__init__.py` untouched).
- **SHAs:** all 7 commits verified with `git cat-file -e <sha>^{commit}` — OK
  (`ca42265`, `9ad554b`, `4712da8`, `8219fe4`, `4843aa9`, `7ace556`, `44da5df`).
- **Schema lock:** `plugin/schemas.py` byte-identical throughout (D-08
  shape-only lock; the 16-02 file params remain the only sanctioned content).
- **Working tree:** clean at ledger generation (all fixes + evidence committed
  with explicit pathspec; `.planning/config.json` never staged).
- **Evidence files:** `.gsd/tdd-evidence/16-fix/{wr01,wr02}-RED.txt,
  {wr01,wr02,wr03}-GREEN.txt` (committed alongside each fix commit;
  `.gsd/` gitignored — `git add -f` documented precedent).

## Deferrals

None. No finding was deferred — the zero-debt directive is fully discharged.

open: 0