---
phase: quick-261212-byt
plan: 01
type: execute
wave: 1
depends_on: []
files_modified:
  - tests/test_session_state.py
  - plugin/session_state.py
  - .gsd/tdd-evidence/13-wr01/t1-RED.txt
  - .gsd/tdd-evidence/13-wr01/t1-GREEN.txt
autonomous: true
requirements: [WR-01]

estimate:
  tokens: 24000
  raw_tokens: 12000
  tasks: 2
  confidence: low

must_haves:
  truths:
    - "python3 -c \"import sys;sys.path.insert(0,'plugin');import session_state as s;assert s.is_terminal({'time':{'idle':True,'busy':False}}) is False\" exits 0 (a bool idle is never terminal)"
    - "Same check for {'time':{'idle':2,'busy':True}} exits 0 (a bool busy is rejected even when idle would otherwise exceed it)"
    - "watcher._session_done and tools._api_session_status return the non-terminal verdict for every bool payload (no divergence)"
    - "Numeric semantics unchanged: is_terminal({'time':{'idle':5,'busy':3}}) is True and equal/stale/missing inputs stay False"
    - "Full offline suite reports exactly 331 passed, 16 skipped (329/16 measured at HEAD 50bfa5f + 2 new tests)"
  artifacts:
    - "tests/test_session_state.py contains test_w13_predicate_rejects_bool_timestamps and test_w13_classifiers_agree_on_bool_timestamps"
    - "plugin/session_state.py rejects bool on BOTH the idle and busy guard"
    - ".gsd/tdd-evidence/13-wr01/t1-RED.txt and t1-GREEN.txt exist with command headers"
  key_links:
    - from: plugin/watcher.py
      to: plugin/session_state.py
      via: "watcher._session_done (line 1132) delegates to session_state.is_terminal"
    - from: plugin/tools.py
      to: plugin/session_state.py
      via: "tools._api_session_status (line 930) delegates to session_state.is_terminal"
---

<objective>
Harden `plugin/session_state.py::is_terminal` so a payload carrying a boolean
`time.idle` or `time.busy` is never classified terminal, and pin that behavior
with TDD tests in `tests/test_session_state.py`, evidenced RED→GREEN under
`.gsd/tdd-evidence/13-wr01/`.

Purpose: Phase 13 code review finding WR-01 (non-blocking, PM advisory). In
Python `bool` is an `int` subclass, so `isinstance(True, (int, float))` is
`True` and `{"idle": True, "busy": False}` currently returns terminal — a
type-confusion false positive on the single predicate both classifiers rely on
(WAKE-13 / T-13-01). Any upstream serializer emitting `true`/`false` instead of
epoch-ms can therefore produce a false "done".

Output: hardened guards in `plugin/session_state.py`, two new tests (+2 to the
offline count) covering four bool payload shapes across the predicate and both
classifier surfaces, and two tracked evidence captures.
</objective>

<execution_context>
@/root/.config/opencode/gsd-core/workflows/execute-plan.md
@/root/.config/opencode/gsd-core/templates/summary.md
</execution_context>

<context>
@.planning/STATE.md
@AGENTS.md
@plugin/session_state.py
@tests/test_session_state.py

Current guards at HEAD (`plugin/session_state.py:43-46`):

    if not isinstance(idle, (int, float)):
        return False
    if not isinstance(busy, (int, float)):
        return False

Measured HEAD behavior (this session, `50bfa5f`):
- `{"time": {"idle": True, "busy": False}}` -> `True`  (WR-01 defect)
- `{"time": {"idle": 2, "busy": True}}` -> `True`      (bool busy tolerated: 2 > True)
- `{"time": {"idle": 1, "busy": True}}` -> `False`     (already false via `>`)
- `{"time": {"idle": False, "busy": False}}` -> `False` (already false)

Offline baseline at HEAD: `python3 -m pytest -q` -> `329 passed, 16 skipped`.
`.gsd/tdd-evidence/` is git-tracked (19 files at HEAD), so evidence captures are
committed with their task; precedent format is a two-line header
(`# <plan> Task N RED — <ISO8601Z>` + `# command: <command>`) then raw pytest
output.

WR-01 is about `session_state.py` only. Do NOT touch the locked phase 13
artifacts (13-SPEC/CONTEXT/VERIFICATION/VALIDATION/SECURITY/REVIEW/
REVIEW-DISPOSITION/*-PLAN.md/*-SUMMARY.md).
</context>

<tasks>

<task type="auto" tdd="true">
  <name>Task 1: RED — pin bool-timestamp rejection with failing tests + evidence</name>
  <files>tests/test_session_state.py, .gsd/tdd-evidence/13-wr01/t1-RED.txt</files>
  <behavior>
    Two new tests in `tests/test_session_state.py`, both iterating a shared
    module-level tuple `_BOOL_TIMESTAMP_CASES` holding four payloads:
    - `{"time": {"idle": True, "busy": False}}` — FAILS at HEAD (predicate returns True), exercises the idle guard
    - `{"time": {"idle": 2, "busy": True}}` — FAILS at HEAD (returns True), exercises the busy guard
    - `{"time": {"idle": 1, "busy": True}}` — passes at HEAD; locks the equal-after-bool shape
    - `{"time": {"idle": False, "busy": False}}` — passes at HEAD; locks the `False == 0` shape

    Test 1 `test_w13_predicate_rejects_bool_timestamps`: for each payload,
    `session_state.is_terminal(payload) is False`, with the payload `repr()`
    in the assertion message.
    Test 2 `test_w13_classifiers_agree_on_bool_timestamps`: for each payload,
    `watcher._session_done(payload) is False` and
    `tools._api_session_status(payload) == "working"`.
    RED expectation: `2 failed` on the targeted run (both tests fail on their
    first payload); the rest of the suite still 329 passed / 16 skipped.
  </behavior>
  <action>
    Append the two tests to `tests/test_session_state.py` after
    `test_w13_terminal_matrix` and before `test_w13_both_classifiers_agree`,
    following the file's conventions: a module-level `_BOOL_TIMESTAMP_CASES`
    tuple of dict literals (documented in a comment like `_MATRIX_CASES` is),
    in-test `import session_state` / `import tools` / `import watcher` as in the
    divergence test, and `assert cond, f"... {payload!r}"` messages. Do NOT
    modify `_MATRIX_CASES` or any existing test: the ten-case W13-1 matrix is
    the locked phase 13 contract and its docstring states the count. Docstrings
    must name WR-01 and explain the Python `bool` ⊂ `int` subclass reasoning so
    intent survives refactors. Keep the edit purely additive — the production
    guard stays untouched here so the RED failure is real; do not land the fix
    early.
    Then capture evidence: `mkdir -p .gsd/tdd-evidence/13-wr01` and run
    `{ echo "# 13-wr01 Task 1 RED — $(date -u +%Y-%m-%dT%H:%M:%SZ)"; echo "# command: python3 -m pytest tests/test_session_state.py -q -k bool_timestamp"; python3 -m pytest tests/test_session_state.py -q -k bool_timestamp; } > .gsd/tdd-evidence/13-wr01/t1-RED.txt 2>&1`
    (mirror `.gsd/tdd-evidence/13-03/t1-RED.txt`). The capture must show both
    failures. The pytest call exits non-zero by design at this stage — run it
    with `;`/`|| true` semantics inside the group so the shell does not abort.
    Commit ONLY the two paths:
    `git add tests/test_session_state.py .gsd/tdd-evidence/13-wr01/t1-RED.txt`
    `git commit -m "test(13-wr01): reject bool timestamps in is_terminal (RED)"`
    NEVER `git add -A`/`git add .` and NEVER stage `.planning/config.json`
    (locally modified, must stay unstaged).
  </action>
  <verify>
    <automated>python3 -m pytest tests/test_session_state.py -q -k bool_timestamp 2>&1 | grep -qE '^2 failed' && test -s .gsd/tdd-evidence/13-wr01/t1-RED.txt && CL=$(git log -1 --name-only --pretty=format:) && printf '%s\n' "$CL" | grep -qxF 'tests/test_session_state.py' && printf '%s\n' "$CL" | grep -qxF '.gsd/tdd-evidence/13-wr01/t1-RED.txt' && test -z "$(printf '%s\n' "$CL" | grep -xF 'plugin/session_state.py')" && python3 -m pytest -q 2>&1 | grep -qE '^329 passed, 2 failed' && ST=$(git status --porcelain) && printf '%s\n' "$ST" | grep -qF ' M .planning/config.json' && echo RED-OK # [HEAD=0 EXPECT==2]</automated>
  </verify>
  <done>Targeted run is `2 failed` (both bool tests), the rest of the offline suite is still 329 passed, t1-RED.txt is non-empty and shows both failures, the commit contains exactly two paths, and `.planning/config.json` is still unstaged/uncommitted.</done>
</task>

<task type="auto">
  <name>Task 2: GREEN — reject bool in both guards, re-run offline suite + evidence</name>
  <files>plugin/session_state.py, .gsd/tdd-evidence/13-wr01/t1-GREEN.txt</files>
  <action>
    In `plugin/session_state.py::is_terminal`, replace the two type guards so
    each rejects bool as well as non-numerics:
    `if not isinstance(idle, (int, float)) or isinstance(idle, bool): return False`
    and the identical form for `busy`. Do not add a helper module, a coercion
    step, or an `outcome` gate — the purity contract and the OQ2 permissive
    reading of `outcome` are locked (module docstring lines 8-22); only the two
    guard expressions change. Extend the locked-semantics bullet that already
    says "non-numeric values are never terminal" so it also states that booleans
    are rejected (they are `int` subclasses; cite WR-01), phrased as a rule, not
    a changelog entry.
    Then capture `GREEN` in `.gsd/tdd-evidence/13-wr01/t1-GREEN.txt` with the
    same two-line header, the targeted command
    `python3 -m pytest tests/test_session_state.py -q` (all cases pass), and a
    trailing `# full offline suite:` marker followed by the tail of
    `python3 -m pytest -q`, which must read `331 passed, 16 skipped` (as 13-03
    appended its extra gate block). Run the full suite exactly once; if the
    count differs from 331/16, stop and report the delta instead of editing
    expectations. Offline only: never run smoke/live-marked tests (no gateway
    reload; E-30/E-27/E-29 remain human deployment items).
    Commit ONLY the two paths:
    `git add plugin/session_state.py .gsd/tdd-evidence/13-wr01/t1-GREEN.txt`
    `git commit -m "fix(13-wr01): reject bool timestamps in is_terminal (GREEN)"`
    Same staging discipline: explicit pathspecs, never `.planning/config.json`.
  </action>
  <verify>
    <automated>python3 -c "import sys;sys.path.insert(0,'plugin');import session_state as s;ps=[{'time':{'idle':True,'busy':False}},{'time':{'idle':2,'busy':True}},{'time':{'idle':1,'busy':True}},{'time':{'idle':False,'busy':False}}];assert all(s.is_terminal(p) is False for p in ps);assert s.is_terminal({'time':{'idle':5,'busy':3}}) is True;assert s.is_terminal({'time':{'idle':5,'busy':5}}) is False" && python3 -m pytest tests/test_session_state.py -q 2>&1 | grep -qE '^[0-9]+ passed' && python3 -m pytest -q 2>&1 | grep -qE '^331 passed, 16 skipped' && python3 -c "import re,pathlib;src=pathlib.Path('plugin/session_state.py').read_text();assert re.search(r'isinstance\(idle, bool\)',src) and re.search(r'isinstance\(busy, bool\)',src)" && test -s .gsd/tdd-evidence/13-wr01/t1-GREEN.txt && CL=$(git log -1 --name-only --pretty=format:) && printf '%s\n' "$CL" | grep -qxF 'plugin/session_state.py' && printf '%s\n' "$CL" | grep -qxF '.gsd/tdd-evidence/13-wr01/t1-GREEN.txt' && test -z "$(printf '%s\n' "$CL" | grep -xF 'tests/test_session_state.py')" && echo GREEN-OK # [HEAD=329 EXPECT==331]</automated>
  </verify>
  <done>All four bool payloads are non-terminal on the predicate and both classifiers while `idle > busy` numerics still return True; full offline suite is 331 passed / 16 skipped; t1-GREEN.txt records both runs; both guards visibly contain the bool rejection; the commit contains exactly two paths and `.planning/config.json` stays unstaged.</done>
</task>

</tasks>

<threat_model>
## Trust Boundaries

| Boundary | Description |
|----------|-------------|
| OpenCode session row → `is_terminal` | `time.idle`/`time.busy` arrive from a remote JSON payload; type discipline is the only defense |

## STRIDE Threat Register

| Threat ID | Category | Component | Severity | Disposition | Mitigation Plan |
|-----------|----------|-----------|----------|-------------|-----------------|
| T-261212-01 | Spoofing | `is_terminal` idle/busy guards | low | mitigate | Reject `bool` explicitly in both guards; regression pinned by the two new tests across predicate, watcher and tool surfaces |
| T-261212-SC | Tampering | package installs | high | accept | No dependency, install, lockfile or network change in this plan — stdlib plus pytest already present |
</threat_model>

<verification>
- `python3 -m pytest tests/test_session_state.py -q` — all green, including the two bool tests.
- `python3 -m pytest -q` — exactly `331 passed, 16 skipped` (baseline 329/16 at `50bfa5f` + 2 new tests).
- Count gates measured on `50bfa5f` this planning session: offline baseline 329 passed / 16 skipped; RED targeted run 329 passed / 2 failed / 16 skipped; GREEN full run 331 passed / 16 skipped. The HEAD/EXPECT notations sit beside the gates inside each `<automated>` block.
- `git log --oneline -2` shows the RED test commit then the GREEN fix commit, each with explicit pathspecs and exactly two paths.
- `git status --porcelain` lists only the pre-existing ` M .planning/config.json`.
- `git diff --name-only 50bfa5f..HEAD` touches only `tests/test_session_state.py`, `plugin/session_state.py`, and the two `.gsd/tdd-evidence/13-wr01/*.txt` files; no locked phase 13 artifact appears.
</verification>

<success_criteria>
- WR-01 closed: boolean `time.idle`/`time.busy` can no longer make `is_terminal` return True, on any of the three surfaces.
- Numeric semantics unchanged: `idle > busy` still terminal; equal/stale/missing/non-numeric still non-terminal; `outcome` still non-gating.
- RED→GREEN evidence captured and committed under `.gsd/tdd-evidence/13-wr01/`.
- Offline suite at or above the 329/16 floor with the two new tests green; zero live/smoke runs.
</success_criteria>

<output>
Create `.planning/quick/261212-byt-wr-01-hardening-reject-bool-timestamps-i/261212-byt-SUMMARY.md` when done
</output>
