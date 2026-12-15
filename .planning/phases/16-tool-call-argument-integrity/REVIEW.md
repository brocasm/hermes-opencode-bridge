---
phase: 16-tool-call-argument-integrity
reviewed: 2026-12-15T16:18:57Z
depth: standard
files_reviewed: 9
files_reviewed_list:
  - plugin/schemas.py
  - plugin/tools.py
  - plugin/README.md
  - plugin/COVERAGE.md
  - plugin/__init__.py
  - tests/test_schema_shape.py
  - tests/test_prompt_session.py
  - tests/test_answer_form.py
  - tests/test_read_session_messages.py
findings:
  critical: 0
  warning: 3
  info: 2
  total: 5
  necessity: 0
status: issues_found
---

# Phase 16: Code Review Report

**Reviewed:** 2026-12-15T16:18:57Z
**Depth:** standard
**Files Reviewed:** 9
**Status:** issues_found

## Summary

Scope: the phase-16 diff (`175e475~1..HEAD`; substantive commits 175e475 / 1c0551d / c32bcdc / 2405149 / 16-03 docs) covering the schema re-shape (14 schemas wrapped in `{type, description, parameters: {type, properties, required}}`) and the `prompt_file` / `answers_file` payload escape hatch with its `_read_payload_file` helper.

Verification performed beyond reading the diff:

- **Content identity (mechanical):** compared `plugin/schemas.py` at `175e475~1` vs HEAD, per schema: `type`, `description`, `properties`, `required`. All 14 schemas byte-identical except the two sanctioned D-08 additions (`answers_file` on ANSWER_SCHEMA, `prompt_file` on PROMPT_SESSION_SCHEMA); no key changed or removed anywhere.
- **Tool count:** `plugin/__init__.py` untouched in the range; 14 `ctx.register_tool(...)` calls.
- **RED evidence:** `.gsd/tdd-evidence/16-01/t1-RED.txt` and `16-02/t1-RED.txt` show the new tests failing on the pre-fix code (assertion failures only), then GREEN — the RED tests do fail pre-fix.
- **Suite:** full offline suite re-run: **434 passed, 16 skipped** — the ratchet floor held.
- **Behavioral probes of `_read_payload_file`** (empirical, not just read): intermediate-symlink component, hardlink, NUL path, non-UTF-8 file, >1 MB file, exactly-at-cap file, directory target, symlink loop.
- **Cross-file check against the external Hermes tree** (`/usr/local/lib/hermes-agent/tools/arg_validation.py`, read-only) for the regression/contract question in IN-05.

Assessment: the fix direction is correct and the content-identity constraint is provably honored. No Critical findings. Three Warnings: the symlink discipline is only enforced on the final path component (contradicting the docstring and test comments), a stat→read TOCTOU window defeats both the cap and the symlink check, and several advertised guard paths (size cap, answers_file non-UTF-8, NUL path) have no tests. Two Info findings on a vacuous test assertion and a required-vs-optional contract ambiguity. All are fixable without touching the locked D-08 content additions.

## Critical Issues

_None._

## Warnings

### WR-01: Symlink rejection enforced only on the final path component — intermediate symlink components are followed, contradicting the documented invariant

**File:** `plugin/tools.py:206-208`
**Category:** security / correctness

**Issue:** `_read_payload_file` checks `expanded.is_symlink()` (line 206) — that lstat only the LAST component — then calls `expanded.resolve(strict=True)` (line 208), which follows every intermediate symlink component by design. The docstring (line 192) claims "symlinks are rejected (no redirect following)" and the test comments (`tests/test_prompt_session.py:1227-1228` "symlinks are rejected outright"; `tests/test_answer_form.py` traversal-and-symlink test) claim the same, but the discipline is not enforced for intermediate components. Empirically reproduced: with `real/` containing `payload.txt` and `linkdir → real` a symlinked directory, `_read_payload_file("<tmp>/linkdir/payload.txt", "answers_file")` returned `('secret', None)` — the read succeeded through the symlinked directory. The tests only ever pass a symlinked FINAL component, so the gap is invisible to the suite. T-16-04..T-16-06 / D-09 ("no path traversal into arbitrary filesystem") name redirect-following as a rejected class; as shipped, a path via a symlinked intermediate directory redirects freely. (Impact is bounded — the reader already holds same-user read rights, so this is a discipline-vs-implementation mismatch, not a privilege escalation; hence Warning, not Critical.)

**Fix:** reject symlinks in any path component before resolution, using the literal path (not the resolved one):

```python
expanded = path.expanduser()
for p in (expanded, *expanded.parents):
    if p.is_symlink():
        return None, f"{param_name}: symlinks are not allowed ({raw_path})"
resolved = expanded.resolve(strict=True)
```

and add a test with a symlinked directory component (the current tests would fail against the present code — which is exactly the missing guard).

### WR-02: stat→read TOCTOU window defeats both the size cap and the symlink check

**File:** `plugin/tools.py:212-219`
**Category:** security / robustness

**Issue:** the cap check reads `resolved.stat().st_size` (line 212) and only then performs the unbounded `resolved.read_bytes()` (line 219); the symlink check happens even earlier (line 206). A file concurrently modified between those points (plausible in this deployment: the payload file is written by orchestrator/agent processes on the same host, and Hermes fans out concurrent work) can (a) grow past `_PAYLOAD_FILE_MAX_BYTES` after the stat and be read unbounded into memory — defeating the cap whose stated purpose (line 179-180) is "so a runaway file cannot tie up the plugin" — or (b) be swapped for a symlink after the line-206 check and silently redirect. Both windows are provable by code path; no privilege boundary is crossed (same-user reads), hence Warning.

**Fix:** collapse validate-and-read into one open: `fd = os.open(resolved, os.O_RDONLY | os.O_NOFOLLOW)`, size-check with `os.fstat(fd)` (the fd cannot be re-pointed), and read via the fd (e.g. bounded `os.read` loop or `os.fdopen(fd, 'rb').read(limit + 1)` then reject on overflow). This closes both the cap race and the symlink swap with one atomic step.

### WR-03: Advertised guard paths are untested — size cap, answers_file non-UTF-8, NUL-byte path

**File:** `tests/test_prompt_session.py:1165-1264`, `tests/test_answer_form.py:132-226`
**Category:** test quality

**Issue:** `plugin/README.md:245` advertises "oversize (> 1 MB) paths return a structured error with ZERO herdr calls", but no test anywhere exercises the cap (`_PAYLOAD_FILE_MAX_BYTES`, `plugin/tools.py:181` — grep over `tests/` finds no oversize/cap case; also untested at the at-cap boundary). Likewise the "file is not valid UTF-8" path (line 225) is tested for `prompt_file` (`tests/test_prompt_session.py:1211-1225`) but not for `answers_file` (`test_answers_file_missing_empty_or_invalid_returns_error_no_post` at `tests/test_answer_form.py:158` covers empty/whitespace/bad-JSON/array/empty-object only — a binary file hits a different code path, line 224-225, before `json.loads`). The NUL-byte guard (line 199) is untested for both params. These are contract paths the README and SPEC promise as structured-error guarantees; untested guard code is the exact class phase 16's own RED tests were meant to prevent.

**Fix:** add three cases (each asserting zero herdr invocations / zero POSTs and a `prompt_file`/`answers_file` mention in the detail): (1) a `(cap+1)`-byte file and a `cap`-byte file (boundary); (2) an `answers_file` containing `b"\xff\xfe bad"`; (3) a path containing `\x00` for both params.

## Info

### IN-01: Vacuous integrity assertion in the TGATE-01 test

**File:** `tests/test_prompt_session.py:1124-1127`
**Issue:** `wire = json.dumps({"agent_name": "worker-1", "prompt": prompt}, ensure_ascii=True); params = json.loads(wire); assert params["prompt"] == prompt` is a self-roundtrip through `json.dumps`/`json.loads` — for any string this cannot fail, so it "models the wire" (comment at 1125) without testing anything about it. Issue #16's failure occurred downstream of this layer (registry projection → Anthropic `_EMPTY_SCHEMA` → model emission), which this roundtrip never exercises. The genuinely meaningful guards in the same test are the schema-shape assertion (line 1120) and the argv code-point/byte identity assertions (lines 1134-1137). Fix: delete the wire/roundtrip trio or replace the comment with "sanity only" so it is not read as an integrity proof.

### IN-05: `required: ["prompt"]` vs the documented optional-prompt escape hatch

**File:** `plugin/schemas.py:119-122`, `plugin/README.md:244`
**Issue:** per D-08 the `required` list is unchanged, so `prompt` stays schema-required — yet `plugin/README.md:244` now documents "`prompt` (string)... When absent or empty, `prompt_file` supplies the payload", and `plugin/README.md` no longer labels it required. A schema-guided model will always emit the inline `prompt` (the exact payload class issue #16 breaks on); the hatch is reachable only by an orchestrator deliberately omitting a required argument or passing `""`. Cross-checked against `/usr/local/lib/hermes-agent/tools/arg_validation.py`: required-argument enforcement applies only to builtin tools (`_closed_parameters` returns `None` for non-builtin/plugin entries, lines 30-39 and 71-74), so the omission is not refused at the Hermes gate — the hatch works, but only via a schema-violating call. Fix: either state in README (and the schema description) that omitting `prompt` is intentionally outside the schema contract and only exercised by orchestrator-driven calls, or (bigger change, out of locked scope) relax `required` to `["prompt_file"]`-conditional — currently not sanctioned, so a doc clarification suffices.

---

_Reviewed: 2026-12-15T16:18:57Z_
_Reviewer: the agent (gsd-code-reviewer)_
_Depth: standard_
