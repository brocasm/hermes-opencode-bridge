---
phase: "10"
slug: "watch-lifecycle-ops"
# status lifecycle: draft (seeded by plan-phase) → validated (set by validate-phase §6)
# audit-milestone §5.5 distinguishes NOT-VALIDATED (draft) from PARTIAL (validated + nyquist_compliant: false) (#2117)
status: draft
nyquist_compliant: false
wave_0_complete: false
created: "2026-12-08"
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
| TBD | TBD | TBD | WAKE-07 | T-10-xx (planner assigns) | Cursor: delivered event never re-fires on re-arm (seq/created guard) | unit | `pytest tests/test_watcher.py -k cursor -x -q` | ❌ W0 | ⬜ pending |
| TBD | TBD | TBD | WAKE-07 | T-10-xx | Registry takeover: two arms → one live waiter; displaced watcher exits labeled non-event | unit | `pytest tests/test_registry.py -k takeover -x -q` | ❌ W0 | ⬜ pending |
| TBD | TBD | TBD | WAKE-08 | T-10-xx | `cancel_watch`: registry mark + SIGTERM; no spurious event wake | unit | `pytest tests/test_registry.py -k cancel -x -q` | ❌ W0 | ⬜ pending |
| TBD | TBD | TBD | WAKE-08 | T-10-xx | `list_watches`: reads registry → JSON string, `alive` via pid probe | unit | `pytest tests/test_registry.py -k list_watches -x -q` | ❌ W0 | ⬜ pending |
| TBD | TBD | TBD | WAKE-09 | T-10-xx | Replay attempt bounded + degradation stated in payload (`catchup` field) | unit (MockTransport) | `pytest tests/test_watcher.py -k replay -x -q` | ❌ W0 | ⬜ pending |
| TBD | TBD | TBD | WAKE-09 | T-10-xx | Live log-route probe (after/follow, `log.synced`, content-type — never status alone) | live (opt-in) | `HERMES_OPENCODE_LIVE=1 pytest tests/ -k log_route -q` | ❌ W0 | ⬜ pending |
| TBD | TBD | TBD | WAKE-10 | T-10-xx | Tree closure Python port: 7 cases (recursion, root-excl, isolation, age, unknown-root, missing fields) | unit | `pytest tests/test_tree_watch.py -x -q` | ❌ W0 | ⬜ pending |
| TBD | TBD | TBD | WAKE-10 | T-10-xx | Arm-time sweep: forms AND permissions across root+descendants; E-14 regression (form on child) | unit + live | `pytest tests/test_tree_watch.py -k sweep -x -q` | ❌ W0 | ⬜ pending |
| TBD | TBD | TBD | WAKE-10 | T-10-xx | Role-split: no double-wake (stopgap deleted; one watcher per surface) | unit | `pytest tests/test_tree_watch.py -k no_double -x -q` | ❌ W0 | ⬜ pending |
| TBD | TBD | TBD | WAKE-11 | T-10-xx | Stale: `time.updated` age > threshold → status `stale` + exit 2; default 1800000 ms | unit (fake clock) | `pytest tests/test_watcher.py -k stale -x -q` | ❌ W0 | ⬜ pending |
| TBD | TBD | TBD | WAKE-11 | T-10-xx | `--until stale` vocabulary accepted by tools.py validation | unit | `pytest tests/test_watcher.py -k until_stale -x -q` | ❌ W0 | ⬜ pending |
| TBD | TBD | TBD | GATE-01 | T-10-xx (V4) | Safe-class matcher: allowlist hit/miss, fail-closed on unknown | unit | `pytest tests/test_permission_gate.py -k matcher -x -q` | ❌ W0 | ⬜ pending |
| TBD | TBD | TBD | GATE-01 | T-10-xx (V4) | Auto-answer `once` via reply route (MockTransport request construction; 204 handling) | unit | `pytest tests/test_permission_gate.py -k auto_answer -x -q` | ❌ W0 | ⬜ pending |
| TBD | TBD | TBD | GATE-01 | T-10-xx (V4) | Check-before-answer (E-21 self-resolved → skip, no reply) | unit | `pytest tests/test_permission_gate.py -k check_before -x -q` | ❌ W0 | ⬜ pending |
| TBD | TBD | TBD | GATE-01 | T-10-xx (V4/EoP) | Non-safe → wake `gate: "permission"` + escalation; NO auto-answer; AF-7 forms never auto-answered | unit | `pytest tests/test_permission_gate.py -k escalate -x -q` | ❌ W0 | ⬜ pending |
| TBD | TBD | TBD | GATE-01 | T-10-xx | Payload `gate` field + `next_action` naming (form → answer_form; permission → escalation/CLI) | unit | `pytest tests/test_watcher.py -k gate_payload -x -q` | ❌ W0 | ⬜ pending |
| TBD | TBD | TBD | (deploy) | — | Tool count = 12 after sync+reload (Phase 12 gate anticipates) | live/manual | `hermes gateway restart` + installed-tree tool-count check | ❌ Phase 12 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `tests/test_registry.py` — registry/pidfile/takeover/cancel/list fixtures (tmp_path watches dir) — covers WAKE-07/08
- [ ] `tests/test_tree_watch.py` — port the 7 `session_tree.jq` cases to the Python resolver + sweep/role-split — covers WAKE-10
- [ ] `tests/test_permission_gate.py` — safe-class matcher, MockTransport reply construction, check-before-answer, escalation — covers GATE-01
- [ ] `tests/test_watcher.py` extensions — cursor no-re-fire, stale (fake clock), replay degradation, `gate` payload — covers WAKE-07/09/11 + GATE-01 payload
- [ ] Fake-clock / fake-`time.updated` fixture (stale + cursor age tests must not sleep)
- [ ] Live log-route probe test (opt-in `HERMES_OPENCODE_LIVE=1`) — Wave 0 re-probe of assumption A2 (replay store)
- [ ] No framework install needed (pytest 9 present in both interpreters)

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Tool count = 12 after sync + reload | deploy gate (Phase 12 TEST-03 pattern) | Requires `hermes gateway restart` + installed-tree probe | `hermes gateway restart && hermes gateway status`, then tool-count check on installed tree (12 `ctx.register_tool` calls) |
| Safe-class permission real `action`/`resources` values | GATE-01 (assumption A1) | No pending safe-class request existed at probe time | Field-verification task pins the allowlist; matcher stays fail-closed until pinned |
| Gateway `notify_on_complete` behavior on a SIGTERM'd watcher | WAKE-08 (assumption A8) | Live gateway behavior, not unit-observable | Live UAT check inside the `cancel_watch` task (opt-in live suite) |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 7s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
