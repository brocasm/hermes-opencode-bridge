---
phase: "9"
slug: "event-watch-wake"
# status lifecycle: draft (seeded by plan-phase) → validated (set by validate-phase §6)
# audit-milestone §5.5 distinguishes NOT-VALIDATED (draft) from PARTIAL (validated + nyquist_compliant: false) (#2117)
status: draft
nyquist_compliant: false
wave_0_complete: false
created: "2026-12-07"
---

# Phase 9 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.
> Seeded from `09-RESEARCH.md` § Validation Architecture (live-probe verified against OpenCode v2.4.5).

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 9.0.3 (installed) |
| **Config file** | `pytest.ini` (markers: `smoke` opt-in `HERMES_REAL_SMOKE=1`; `live`) |
| **Quick run command** | `python3 -m pytest tests/test_watcher.py -x` (offline, < 30 s) |
| **Full suite command** | `python3 -m pytest tests/ -x` (offline default; live tests skip without env opt-in) |
| **Estimated runtime** | ~30 seconds (offline quick run) |

Live opt-in pattern (established): `HERMES_OPENCODE_LIVE=1 python3 -m pytest tests/test_watcher.py -x`
(conftest: repo-first plugin import — `plugin/` preferred over installed copy; live server on
state-file port 49374, NOT legacy 4096 default).

---

## Sampling Rate

- **After every task commit:** Run `python3 -m pytest tests/test_watcher.py -x`
- **After every plan wave:** Run `python3 -m pytest tests/ -x`
- **Before `/gsd-verify-work`:** Full suite must be green
- **Max feedback latency:** 30 seconds

---

## Per-Task Verification Map

Task IDs are provisional (plans not yet written); the planner binds final task IDs.
Source: `09-RESEARCH.md` § Phase Requirements → Test Map.

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 09-01-01 | — | — | WAKE-01 | T-9-01 / — | Phantom types unreachable (server 400-guards); table honest | unit (offline) | `python3 -m pytest tests/test_watcher.py::test_event_table_no_phantoms -x` | ❌ W0 | ⬜ pending |
| 09-01-02 | — | — | WAKE-01 | — | N/A | unit (offline) | `python3 -m pytest tests/test_watcher.py::test_wire_format_repeated_params -x` | ❌ W0 | ⬜ pending |
| 09-01-03 | — | — | WAKE-01 | — | N/A | live (opt-in) | `HERMES_OPENCODE_LIVE=1 python3 -m pytest tests/test_watcher.py::test_live_enum_contains_table -x` | ❌ W0 | ⬜ pending |
| 09-02-01 | — | — | WAKE-02 | — | Single-line JSON; essentials first; no credential material | unit (offline) | `python3 -m pytest tests/test_watcher.py::test_exit_payload_matrix -x` | ❌ W0 | ⬜ pending |
| 09-02-02 | — | — | WAKE-02 | — | Gateway pairing: notify-on-complete, timeout ≥ watcher+margin; no daemon/CLI-injection | manual gate + live smoke | `HERMES_REAL_SMOKE=1 python3 -m pytest tests/test_smoke_e2e.py` | ⚠️ docs task; smoke exists | ⬜ pending |
| 09-03-01 | — | — | WAKE-03 | — | N/A | unit + live | `python3 -m pytest tests/test_watcher.py::test_arm_already_done_exits_0 -x` | ❌ W0 | ⬜ pending |
| 09-03-02 | — | — | WAKE-03 | — | N/A | unit + live | `python3 -m pytest tests/test_watcher.py::test_arm_already_blocked_exits_0 -x` | ❌ W0 | ⬜ pending |
| 09-03-03 | — | — | WAKE-03 | T-9-04 / — | Fail-open never reports "not blocked"; `form_confirmed: false` on API error | unit (offline) | `python3 -m pytest tests/test_watcher.py::test_form_check_error_unconfirmed -x` | ❌ W0 | ⬜ pending |
| 09-04-01 | — | — | WAKE-04 | — | No wake loop on re-arm of done session | unit (offline) | `python3 -m pytest tests/test_watcher.py::test_rearm_guidance -x` | ❌ W0 | ⬜ pending |
| 09-05-01 | — | — | WAKE-05 | — | One wake per blocked→done arc; default OFF unchanged | unit (offline fake stream) | `python3 -m pytest tests/test_watcher.py::test_loop_one_wake_arc -x` | ❌ W0 | ⬜ pending |
| 09-05-02 | — | — | WAKE-05 | T-9-05 / — | Mid-arc global timeout → exit 2 + drop (no zombie waiter) | unit (offline) | `python3 -m pytest tests/test_watcher.py::test_loop_midarc_timeout_drop -x` | ❌ W0 | ⬜ pending |
| 09-06-01 | — | — | WAKE-06 | — | No newline injection; bounded detail | unit (offline) | `python3 -m pytest tests/test_watcher.py::test_payload_contract -x` | ❌ W0 | ⬜ pending |
| 09-07-01 | — | — | (P2) | T-9-06 / — | Quiet stream honors deadline; no exit-3 churn | unit (offline fake streams) | `python3 -m pytest tests/test_watcher.py::test_quiet_stream_deadline -x` | ❌ W0 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `tests/test_watcher.py` — NEW file; stubs + tests for WAKE-01..WAKE-06 + Pitfall-2 (quiet-stream) regressions
- [ ] `tests/fixtures/opencode_event_types_v2.4.5.json` — frozen 101-type enum snapshot for the offline drift guard (live probe test remains the real-installation guard per PROJECT.md)
- [x] No framework installs needed (pytest 9.0.3 present)
- [ ] Live-test env contract documented: `HERMES_OPENCODE_LIVE=1` + state-file server on 49374

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Gateway wake pairing (notify-on-complete contract, concise-mode single line, process timeout ≥ watcher timeout + margin) | WAKE-02 | Config/doc-level contract between plugin and gateway; not unit-testable offline | Doc review of wake-delivery contract + `HERMES_REAL_SMOKE=1 python3 -m pytest tests/test_smoke_e2e.py` (extended) |
| Repo→install sync integrity (`diff -rq plugin/ ~/.hermes/plugins/hermes-opencode-bridge/` clean) + plugin reload + tool-count gate | phase gate | Environment-level verification against the real local installation (PROJECT.md testing constraint) | Run diff, reload Hermes, verify registered tool count per baseline (research Open Question 1) |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 30s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending