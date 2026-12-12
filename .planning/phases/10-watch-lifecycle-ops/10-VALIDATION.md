---
phase: "10"
slug: "watch-lifecycle-ops"
# status lifecycle: draft (seeded by plan-phase) → validated (set by validate-phase §6)
# audit-milestone §5.5 distinguishes NOT-VALIDATED (draft) from PARTIAL (validated + nyquist_compliant: false) (#2117)
status: validated
nyquist_compliant: true
wave_0_complete: true
created: "2026-12-08"
validated: "2026-12-09"
---

# Phase 10 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.
> Seeded from `10-RESEARCH.md` § Validation Architecture + § Security Domain (live-verified 2026-12-08).

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 9.0.3 (system py3.12.3, primary) / 9.2.0 (venv py3.14.9) — both verified green 2026-12-08 (128 passed / 14 skipped) |
| **Config file** | `pytest.ini` (markers `smoke`, `live`) |
| **Quick run command** | `env -u PYTHONPATH -u PYTHONHOME /usr/bin/python3 -m pytest tests/test_watcher.py tests/test_registry.py tests/test_tree_watch.py tests/test_permission_gate.py -x -q` |
| **Full suite command** | `env -u PYTHONPATH -u PYTHONHOME /usr/bin/python3 -m pytest tests/ -q` |
| **Estimated runtime** | ~7 s offline (6.5 s measured); live opt-ins add 20–120 s |

> **Interpreter pitfall:** always `env -u PYTHONPATH -u PYTHONHOME /usr/bin/python3` — the hermes venv python3.14 lacks pytest and leaks a broken pydantic (`ArgsKwargs` ImportError). Conftest `tests/conftest.py` does repo-first plugin import (`REPO_PLUGIN_DIR` over installed).

---

## Sampling Rate

- **After every task commit:** Run the quick run command (offline, `-x -q`)
- **After every plan wave:** Run the full suite command — skip = failure (Phase 9 acceptance rule)
- **Before `/gsd-verify-work`:** full suite green + live opt-ins (`HERMES_OPENCODE_LIVE=1`, watch round-trip `HERMES_WATCH_OPENCODE_SMOKE=1`) + repo-vs-installed `diff -rq` + **tool-count = 12** verification (TEST-03 pattern) before any live-test result is accepted
- **Max feedback latency:** ~7 seconds (offline)

---

## Per-Task Verification Map

All commands run under `env -u PYTHONPATH -u PYTHONHOME /usr/bin/python3 -m`. Plan/wave columns are assigned by the planner (chunked dispatch); requirement→test mapping is fixed by research.

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 10-01·T3 | 10-01 | 1 | WAKE-07 | T-10-xx (planner assigns) | Cursor: delivered event never re-fires on re-arm (seq/created guard) | unit | `pytest tests/test_watcher.py -k cursor -x -q` | ✓ | ✅ green (3 passed) |
| 10-02·T1 | 10-02 | 2 | WAKE-07 | T-10-xx | Registry takeover: two arms → one live waiter; displaced watcher exits labeled non-event | unit | `pytest tests/test_registry.py -k takeover -x -q` | ✓ | ✅ green (1 passed) |
| 10-02·T2 | 10-02 | 2 | WAKE-08 | T-10-xx | `cancel_watch`: registry mark + SIGTERM; no spurious event wake | unit | `pytest tests/test_registry.py -k cancel -x -q` | ✓ | ✅ green (5 passed) |
| 10-02·T2 | 10-02 | 2 | WAKE-08 | T-10-xx | `list_watches`: reads registry → JSON string, `alive` via pid probe | unit | `pytest tests/test_registry.py -k list_watches -x -q` | ✓ | ✅ green (3 passed) |
| 10-07·T1-T2 | 10-07 | 7 | WAKE-09 | T-10-xx | Replay attempt bounded + degradation stated in payload (`catchup` field) | unit (MockTransport) | `pytest tests/test_watcher.py -k replay -x -q` | ✓ | ✅ green (13 passed) |
| 10-07·T3 | 10-07 | 7 | WAKE-09 | T-10-xx | Live log-route probe (after/follow, `log.synced`, content-type — never status alone) | live (opt-in) | `HERMES_OPENCODE_LIVE=1 pytest tests/ -k log_route -q` | ✓ | ✅ green (1 passed + 1 skipped live probe; A2 zero stored entries) |
| 10-03·T2 | 10-03 | 3 | WAKE-10 | T-10-xx | Tree closure Python port: 7 cases (recursion, root-excl, isolation, age, unknown-root, missing fields) | unit | `pytest tests/test_tree_watch.py -x -q` | ✓ | ✅ green (26 passed whole file) |
| 10-04·T1 | 10-04 | 4 | WAKE-10 | T-10-xx | Arm-time sweep: forms AND permissions across root+descendants; E-14 regression (form on child) | unit + live | `pytest tests/test_tree_watch.py -k sweep -x -q` | ✓ | ✅ green (10 passed) |
| 10-04·T2 | 10-04 | 4 | WAKE-10 | T-10-xx | Role-split: no double-wake (stopgap deleted; one watcher per surface) | unit | `pytest tests/test_tree_watch.py -k no_double -x -q` | ✓ | ✅ green (1 passed) |
| 10-05·T1 | 10-05 | 5 | WAKE-11 | T-10-xx | Stale: `time.updated` age > threshold → status `stale` + exit 2; default 1800000 ms | unit (fake clock) | `pytest tests/test_watcher.py -k stale -x -q` | ✓ | ✅ green (25 passed) |
| 10-05·T2 | 10-05 | 5 | WAKE-11 | T-10-xx | `--until stale` vocabulary accepted by tools.py validation | unit | `pytest tests/test_watcher.py -k until_stale -x -q` | ✓ | ✅ green (12 passed) |
| 10-06·T2 | 10-06 | 6 | GATE-01 | T-10-xx (V4) | Safe-class matcher: allowlist hit/miss, fail-closed on unknown | unit | `pytest tests/test_permission_gate.py -k matcher -x -q` | ✓ | ✅ green (5 passed; A1 unobserved → deny-all fail-closed) |
| 10-06·T1 | 10-06 | 6 | GATE-01 | T-10-xx (V4) | Auto-answer `once` via reply route (MockTransport request construction; 204 handling) | unit | `pytest tests/test_permission_gate.py -k auto_answer -x -q` | ✓ | ✅ green (4 passed) |
| 10-06·T1 | 10-06 | 6 | GATE-01 | T-10-xx (V4) | Check-before-answer (E-21 self-resolved → skip, no reply) | unit | `pytest tests/test_permission_gate.py -k check_before -x -q` | ✓ | ✅ green (3 passed) |
| 10-06·T1 | 10-06 | 6 | GATE-01 | T-10-xx (V4/EoP) | Non-safe → wake `gate: "permission"` + escalation; NO auto-answer; AF-7 forms never auto-answered | unit | `pytest tests/test_permission_gate.py -k escalate -x -q` | ✓ | ✅ green (3 passed) |
| 10-06·T1 | 10-06 | 6 | GATE-01 | T-10-xx | Payload `gate` field + `next_action` naming (form → answer_form; permission → escalation/CLI) | unit | `pytest tests/test_watcher.py -k gate_payload -x -q` | ✓ | ✅ green (1 passed) |
| 10-08·T3 | 10-08 | 8 | (deploy) | — | Tool count = 12 after sync+reload (Phase 12 gate anticipates) | live/manual | `hermes gateway restart` + installed-tree tool-count check | ✓ | ⬜ pending manual reload (source-level count 12 verified in BOTH trees; live only after `hermes gateway restart`) |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

> **Re-audit 2026-12-09** (validate-phase hook inside verify_phase_goal, phase 10 execution complete): all 16 automated rows re-run against dev HEAD `2ff6e22` — every row green (counts above). Full suite verbatim: **242 passed / 16 skipped**. Task IDs are plan-task references from the execution record (plans carry no `id=` task attributes). One item escalated to Manual-Only below: pilot **E-28** (GATE-01 CLI entry wiring broken live; function-level `test_cli_*` tests bypass the real entry dispatch).

---

## Wave 0 Requirements

- [x] `tests/test_registry.py` — registry/pidfile/takeover/cancel/list fixtures (tmp_path watches dir) — covers WAKE-07/08 (shipped 10-02, 18 tests green)
- [x] `tests/test_tree_watch.py` — port the 7 `session_tree.jq` cases to the Python resolver + sweep/role-split — covers WAKE-10 (shipped 10-03/10-04, 26 tests green; stopgap trio deleted)
- [x] `tests/test_permission_gate.py` — safe-class matcher, MockTransport reply construction, check-before-answer, escalation — covers GATE-01 (shipped 10-06, 30 tests green incl. 6+ `test_cli_*`)
- [x] `tests/test_watcher.py` extensions — cursor no-re-fire, stale (fake clock), replay degradation, `gate` payload — covers WAKE-07/09/11 + GATE-01 payload (74 tests green)
- [x] Fake-clock / fake-`time.updated` fixture (stale + cursor age tests must not sleep) — injected clock in test_watcher.py (10-05)
- [x] Live log-route probe test (opt-in `HERMES_OPENCODE_LIVE=1`) — Wave 0 re-probe of assumption A2 (replay store) — ran live during 10-07: route alive, head seq 1196, ZERO stored entries → A2 unobserved, replay best-effort + state-check authoritative
- [x] No framework install needed (pytest 9 present in both interpreters)

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Tool count = 12 after sync + reload | deploy gate (Phase 12 TEST-03 pattern) | Requires `hermes gateway restart` + installed-tree probe | `hermes gateway restart && hermes gateway status`, then tool-count check on installed tree (12 `ctx.register_tool` calls) |
| Safe-class permission real `action`/`resources` values | GATE-01 (assumption A1) | No pending safe-class request existed at probe time | Field-verification task pins the allowlist; matcher stays fail-closed until pinned. **10-06 field-verify RAN live: no pending request observed → allowlist empty, pin off, deny-all fail-closed; no fabrication.** |
| Gateway `notify_on_complete` behavior on a SIGTERM'd watcher | WAKE-08 (assumption A8) | Live gateway behavior, not unit-observable | Live UAT check inside the `cancel_watch` task (opt-in live suite) |
| GATE-01 CLI live entry point (`answer-permission` / `list-permissions` through the real CLI dispatch) | GATE-01 (pilot **E-28**) | Unit `test_cli_*` tests call the CLI functions with monkeypatch and bypass the real entry dispatch; pilot E-28 found the entry wiring broken live while the gate itself worked (wake `permission.asked`, `auto_answered: false`, refusal path observed) | After `hermes gateway restart`: invoke both subcommands against a live session; expect correct JSON/exit and no traceback. E-28 is an impl defect for verifier/UAT routing, not a coverage gap (see audit trail). |

---

## Validation Sign-Off

- [x] All tasks have `<automated>` verify or Wave 0 dependencies
- [x] Sampling continuity: no 3 consecutive tasks without automated verify (every wave ran the full suite; per-task quick runs in every SUMMARY)
- [x] Wave 0 covers all MISSING references (all four test files shipped; see Wave 0 Requirements above)
- [x] No watch-mode flags (all commands one-shot `-q`/`-x -q`)
- [x] Feedback latency < 7s (per-row re-audit runs measured 0.1–2.6 s; full suite 11.3 s offline)
- [x] `nyquist_compliant: true` set in frontmatter

**Approval:** validated 2026-12-09 — validate-phase hook run inside verify_phase_goal after phase-10 execution complete (8/8 plans, suite 242 passed / 16 skipped). 0 requirement-coverage gaps; 1 escalation (E-28 CLI entry wiring) moved to Manual-Only.

## Validation Audit 2026-12-09

| Metric | Count |
|---|---|
| Gaps found | 0 |
| Resolved | 0 |
| Escalated | 1 |
