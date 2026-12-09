---
phase: 10-watch-lifecycle-ops
plan: 11
subsystem: cli
tags: [gap-closure, gate-01, cli, argv-dispatch, subprocess, exit-codes, wr-05]

# Dependency graph
requires:
  - phase: 10-watch-lifecycle-ops
    provides: watcher permission-gate escalation (GATE-01 / 10-06) whose next_action names the permission CLI; the E-21 check-before-answer contract; the watcher _NEXT_ACTION_PERMISSION_ESCALATION guidance
provides:
  - list-permissions and answer-permission working at the real __main__ entry (CR-01 closed), with a TOTAL exit contract: 0 + one parseable JSON line on success, 3 + one JSON line on any error including usage errors
  - tests/test_permission_cli.py: subprocess proof harness (temp-HOME service.json + HERMES_OPENCODE_PORT + ThreadingHTTPServer stub on an ephemeral port, password-leak guard)
  - verbatim documentation proof: every README CLI line and the escalation guidance flag sequence execute character-for-character
  - WR-05 source-scan test replaced by behavioural dispatch proof
affects: [verify-work GATE-01 re-verification, pilot escalation workflow, phase-10 close-out]

# Actuals — pairs with the plan estimate (52000 tokens, confidence low)
actuals:
  tokens: 9250        # chars/4 over the realized diff of the 5 plan files (37001 chars)
  tasks: 3
  commits: 6          # measured: git rev-list --count bce1961..HEAD
  plan_head_before: bce1961
  plan_head_after: 0245100

tech-stack:
  added: []           # stdlib-only harness (http.server, subprocess, threading) — no dependency added (T-10-SC)
  patterns:
    - subprocess CLI proof against an in-test HTTP stub resolved via temp HOME + env port
    - total exit contract via argparse error() override (one JSON line + SystemExit(3)); --help keeps exit 0
    - verbatim documentation execution (docs parsed, substituted, expanded, run; unknown tokens fail loudly)

key-files:
  created: [tests/test_permission_cli.py]
  modified: [plugin/tools.py, tests/test_permission_gate.py, plugin/README.md, plugin/COVERAGE.md]

key-decisions:
  - "WR-05 replacement pulled forward into Task 2 GREEN (Rule 3): the dispatch fix made its source-substring assertion unsatisfiable by construction; the suite had to stay green at the task boundary"
  - "Guidance flag extraction stops at the next subcommand token, so the list half never inherits the answer half's flags"
  - "In-process import of watcher for the guidance constant (repo-first sys.path pattern from the gate file); the CLI itself is only ever exercised as a subprocess"

patterns-established:
  - "Documented commands are executed by the suite: README drift between docs and CLI flags fails the build"
  - "Permission-CLI errors never exit 2: 0 = success, 3 = every error, one JSON line each"

requirements-completed: []  # GATE-01 stays pending — plan prohibition: it re-completes only after green re-verification

coverage:
  - id: D1
    description: "list-permissions at the real entry: exit 0 + exactly one parseable JSON line (per-session and global routes); invalid id exits 3 before any HTTP"
    requirement: GATE-01
    verification:
      - kind: unit
        ref: "tests/test_permission_cli.py#test_tracer_list_permissions_cli_exits_0_one_json_line"
        status: pass
      - kind: unit
        ref: "tests/test_permission_cli.py#test_list_permissions_global_route_without_session_id"
        status: pass
      - kind: unit
        ref: "tests/test_permission_cli.py#test_list_permissions_invalid_id_exits_3_before_http"
        status: pass
    human_judgment: false
  - id: D2
    description: "answer-permission end-to-end at the real entry: pending -> GET check + exactly one POST {decision: once}, exit 0; E-21 preserved (404 -> resolved, no POST, exit 0)"
    requirement: GATE-01
    verification:
      - kind: unit
        ref: "tests/test_permission_cli.py#test_answer_permission_pending_answered_one_post"
        status: pass
      - kind: unit
        ref: "tests/test_permission_cli.py#test_answer_permission_404_reports_resolved_no_post"
        status: pass
    human_judgment: false
  - id: D3
    description: "total exit contract: every error path (usage errors on both mains, invalid/path-steering ids, HTTP rejection 409, unreachable service) exits 3 with exactly one JSON line; --help keeps exit 0"
    requirement: GATE-01
    verification:
      - kind: unit
        ref: "tests/test_permission_cli.py#test_usage_errors_exit_3_one_json_line"
        status: pass
      - kind: unit
        ref: "tests/test_permission_cli.py#test_unreachable_service_exits_3_one_json_line"
        status: pass
      - kind: unit
        ref: "tests/test_permission_cli.py#test_answer_permission_http_rejection_exits_3"
        status: pass
      - kind: unit
        ref: "tests/test_permission_gate.py#test_cli_answer_permission_invalid_decision_rejected"
        status: pass
    human_judgment: false
  - id: D4
    description: "WR-05 replaced: dispatch proven by callable behaviour (SystemExit 3 on missing args, 3 on invalid id); no source-text scan remains in the gate file"
    verification:
      - kind: unit
        ref: "tests/test_permission_gate.py#test_cli_subcommands_dispatch_without_a_source_scan"
        status: pass
    human_judgment: false
  - id: D5
    description: "documented commands execute verbatim: every README CLI line (placeholders substituted, optional segments both forms) and the escalation guidance flag sequence run against the stub, exit 0 + one JSON line; COVERAGE note added"
    verification:
      - kind: unit
        ref: "tests/test_permission_cli.py#test_documented_readme_commands_execute_verbatim"
        status: pass
      - kind: unit
        ref: "tests/test_permission_cli.py#test_next_action_commands_execute_verbatim"
        status: pass
    human_judgment: false
  - id: D6
    description: "live re-observation after the gateway reload (E-21 / next_action in the field)"
    verification: []
    human_judgment: true
    rationale: "the plan proves the entry offline only; live re-observation needs the running gateway and the real service, and stays a human/UAT item per the plan verification section"

duration: ~35min
completed: 2026-12-09
status: complete
---

# Phase 10 Plan 11: Permission CLI at the Real Entry Summary

**list-permissions and answer-permission repaired at the real `__main__` entry (CR-01 argv dispatch), under a total 0/3 exit contract — proven by 12 subprocess tests against an ephemeral-port stub, with the README documented commands and the watcher escalation guidance executed character-for-character.**

## Performance

- **Duration:** ~35 min
- **Started:** 2026-12-09 (orientation + baseline earlier in session; first plan commit 21:22:02+01:00)
- **Completed:** 2026-12-09T21:37:11+01:00
- **Tasks:** 3/3
- **Files modified:** 5 (1 created, 4 modified) + this SUMMARY

## Accomplishments

- **CR-01 closed (GATE-01 gap 2):** both permission subcommands work at the real file entry. The same invocation that exited 2 with an empty stdout at baseline now exits 0 with exactly one parseable JSON line.
- **Total exit contract (0/3):** every error — invalid/path-steering ids, HTTP rejection, unreachable service, argparse usage errors on both mains — exits 3 with exactly one JSON line; exit 0 is reserved for answered/resolved/ok; `--help` keeps its own exit 0.
- **WR-05 replaced:** the gate file no longer reads the module source; dispatch is proven behaviourally.
- **Documentation proves verbatim:** the README block and the escalation guidance execute character-for-character against the stub; unknown placeholder tokens fail loudly.
- **Suite:** 281 passed / 16 skipped (baseline floor 269/16 — grew by exactly the plan 12 new tests; plan-authoring floor 242/16).

## Gap-Closure Detail (what the plan requires this SUMMARY to state)

**RED reproduction of CR-01 (verbatim, at baseline):**

```
$ env -u PYTHONPATH -u PYTHONHOME HOME=/nonexistent python3 plugin/tools.py list-permissions --session-id ses_stub1
exit=2
stdout bytes: 0
stderr: usage: list-permissions [-h] [--session-id SESSION_ID]
        list-permissions: error: unrecognized arguments: list-permissions
```

Root cause: argparse received `sys.argv[1:]`, which still contains the subcommand token consumed by the `__main__` dispatch.

**Final argv handling:** both `_list_permissions_main` and `_answer_permission_main` default `argv` to `sys.argv[2:]` (`argv if argv is not None else sys.argv[2:]` — three occurrences with the `_watch_main` precedent), and the `__main__` dispatch passes `sys.argv[2:]` explicitly at both permission call sites. The watch branch is untouched; `plugin/watcher.py` never sees this change.

**`_PermissionCLIParser` contract:** an `argparse.ArgumentParser` subclass used by BOTH permission parsers, overriding `error()` to print one JSON object (`status: error`, `detail` = `<prog>: <message>`) to stdout and raise `SystemExit(3)`. argparse default exit-2 usage dump is exactly CR-01 unparseable failure. `--help` is not an error and keeps exit 0 via `parser.exit`.

**Exit-code change 2 -> 3 (exact branches):** in `_answer_permission_main`, the id-validation branch (return 2 -> 3) and the `httpx.HTTPStatusError` reply-rejection branch (return 2 -> 3); `httpx.HTTPError` and the catch-all were already 3 and stay 3; success paths (answered/resolved/ok) stay 0. New: the parser error path (usage errors) exits 3. The watcher {0,2,3} set is a different surface and is untouched.

**Tests added / replaced (counts):** `tests/test_permission_cli.py` created with 12 tests (Task 1 tracer: 3; Task 2: 7 incl. the `--help` preservation test; Task 3 verbatim runners: 2). `tests/test_permission_gate.py`: 1 source-scan test replaced by a behavioural test (count-neutral; 43 passed / 1 skipped), 2 assertions rebased 2 -> 3 with no route/body/payload assertion changed.

**Stub-seam design:** `ThreadingHTTPServer` on `127.0.0.1:0` (ephemeral — never a fixed port), wired through a temp `HOME` (`<home>/.config/opencode/service.json`, hostname 127.0.0.1, password `stub-pw`) and `HERMES_OPENCODE_PORT`; subprocess env strips `PYTHONPATH`/`PYTHONHOME`; the stub records method/path/body/`Authorization`, and a password-leak guard asserts `stub-pw` never appears in captured output; zero stub calls for validation/usage errors; the real service.json, real service and watcher state dir are never read, contacted or written.

**Verbatim proof result:** the README block yields 4 argv combinations (2 lines x optional-segment both-forms), all exit 0 + one JSON line; the guidance yields the list half (bare `list-permissions` — no flags documented for it; extraction stops at the answer half token) and the answer half (`--session-id ses_stub1 --request-id per_10 --decision once --message hello`), both exit 0 + one JSON line.

**Unchanged-surface evidence:** `git status` clean for `plugin/watcher.py`, `plugin/__init__.py`, `plugin/schemas.py`; tool count 12 (`tests/test_install.py` asserts `len(calls) == 12`, passing); ten contractual wake keys unaffected; `.planning/phases/10-watch-lifecycle-ops/COVERAGE.md` untouched; no REQUIREMENTS.md row flipped (GATE-01 and WAKE-07 stay pending).

**Baseline suite:** plan-start floor >=269 passed / 16 skipped (plan-authoring floor >=242/16); final verbatim run `env -u PYTHONPATH -u PYTHONHOME /usr/bin/python3 -m pytest tests/ -q` -> **281 passed, 16 skipped**, exit 0. Floors only grew (+12 plan tests).

## Task Commits

Each task was committed atomically, RED and GREEN as separate commits (the 10-10 bundled-commit deviation is NOT repeated):

1. **Task 1: tracer — list-permissions at the real entry** — RED `74ccefe` (test) -> GREEN `f726b65` (feat)
2. **Task 2: answer-permission at the real entry + total exit contract 0/3** — RED `3ff0a95` (test) -> GREEN `b0a207b` (feat)
3. **Task 3: WR-05 replacement proof, documented commands, verbatim execution** — RED `5f6ebc9` (test) -> GREEN `0245100` (docs)

**Plan metadata:** this SUMMARY commit (docs)

TDD evidence: `.gsd/tdd-evidence/10-11/` holds red/green junit XML + records for all three tasks; each RED record validated with `gsd_run check tdd-red-evidence` -> `RED_EVIDENCE_OK` (git-ignored; this SUMMARY is the durable record).

## Files Created/Modified

- `tests/test_permission_cli.py` (created) — subprocess harness (`stub_service`, `tmp_home`, `clean_env`, `run_cli`, `json_lines`, `parsed`, password-leak guard) + 12 tests incl. the verbatim README/guidance runners and the unknown-token guard
- `plugin/tools.py` — `_PermissionCLIParser` (usage errors -> one JSON line + SystemExit 3); argv-tail default in both permission mains; error returns 2 -> 3 (id validation, HTTPStatusError); `__main__` dispatch passes `sys.argv[2:]` explicitly to both permission mains; docstring states the total contract
- `tests/test_permission_gate.py` — WR-05 source scan replaced by `test_cli_subcommands_dispatch_without_a_source_scan`; invalid-decision and path-steering assertions rebased 2 -> 3
- `plugin/README.md` — TOTAL exit-contract sentence + fenced block with both invocations and placeholder tokens (twelve-tool sentence untouched)
- `plugin/COVERAGE.md` — Notes bullet: CLI entry contract, proven by subprocess tests against a stubbed seam, never by source-text assertions

## Decisions Made

- **WR-05 replacement pulled forward into Task 2 GREEN** (see Deviations) — the alternative (leaving the suite red at the task boundary) violated the TDD flow.
- **Guidance flag extraction stops at the next subcommand token** — the guidance mentions `list-permissions` before `answer-permission`; a naive scan after `list-permissions` would inherit the answer half flags. With the stop rule the list half is bare `list-permissions` (exactly what the guidance documents) and the answer half carries all four documented flags.
- **`--message` value `hello` in the guidance proof** — the CLI accepts `--message` with any decision and forwards it only for `reject` (tools.py), so the documented sequence runs cleanly with `--decision once`.
- **In-process `import watcher` for the guidance constant** — same repo-first sys.path pattern as `tests/test_permission_gate.py`; importing binds module paths only (no service contact), and the CLI itself is only ever exercised as a subprocess.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] WR-05 source-scan replacement pulled forward into Task 2 GREEN**
- **Found during:** Task 2 (GREEN verification)
- **Issue:** Task 2 dispatch fix (`_answer_permission_main(sys.argv[2:])`) made the old source-scan assertion `"_answer_permission_main()" in src` unsatisfiable by construction. Its planned replacement lived in Task 3, but Task 2 own gate required the gate file green at the task boundary and the suite must stay green throughout.
- **Fix:** replaced `test_cli_dispatch_includes_permission_subcommands` with `test_cli_subcommands_dispatch_without_a_source_scan` (behavioural: both mains callable, `SystemExit` code 3 on missing args, 3 on an invalid id) inside Task 2 GREEN.
- **Files modified:** tests/test_permission_gate.py
- **Verification:** gate file 43 passed; `source_reads 0`; full suite green at the task boundary (279/16).
- **Committed in:** `b0a207b` (Task 2 GREEN)

---

**Total deviations:** 1 auto-fixed (Rule 3)
**Impact on plan:** necessary to keep the suite green at the TDD task boundary. Task 3 still delivered every other artifact it specifies (README block, COVERAGE note, both verbatim runners, all its verify gates re-run green). No scope creep.

## Issues Encountered

- The replaced test docstring initially contained the literal token `read_text()`, which Task 3 verify gate 3 counts raw occurrences of (`source_reads == 0`). Rephrased so the gate counts real code only — resolved inside Task 2 GREEN.
- Task 3 guidance-proof test passes at RED by design (Task 2 implementation already satisfies the guidance flag order); the RED driver is the missing README block. Recorded in the Task 3 RED evidence (`semanticAssessment`).

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- GATE-01 stays pending until green re-verification (plan prohibition: "they re-complete only after green re-verification"); verify-work can re-verify offline — the suite now proves the real entry.
- Live re-observation after the gateway reload (E-21 / next_action in the field) remains a human/UAT item (coverage D6); the plan proves the entry offline only.
- WAKE-07 is unaffected by this plan (its closure is 10-10, already Complete).

---
*Phase: 10-watch-lifecycle-ops*
*Completed: 2026-12-09*

## Self-Check: PASSED

- All 6 files exist (tests/test_permission_cli.py, plugin/tools.py, tests/test_permission_gate.py, plugin/README.md, plugin/COVERAGE.md, this SUMMARY).
- All 6 task commits (74ccefe, f726b65, 3ff0a95, b0a207b, 5f6ebc9, 0245100) verified ancestors of HEAD.
- TDD evidence complete: 3 RED + 3 GREEN junit/xml/json pairs in .gsd/tdd-evidence/10-11/; every RED record validated RED_EVIDENCE_OK.
- Suite: 281 passed / 16 skipped verbatim; tool count 12; watcher/__init__/schemas clean; REQUIREMENTS.md untouched.
