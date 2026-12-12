---
phase: "13"
slug: "wake-classification-correctness"
status: verified
# threats_open = count of OPEN threats at or above workflow.security_block_on severity (the blocking gate)
threats_open: 0
asvs_level: 1
created: "2026-12-12"
---

# Phase 13 — Security

> Per-phase security contract: threat register, accepted risks, and audit trail.

---

## Trust Boundaries

| Boundary | Description | Data Crossing |
|----------|-------------|---------------|
| client -> plugin tool args | Hermes passes `session_id` and watch options; untrusted strings enter the tool boundary | untrusted identifiers/options |
| plugin -> OpenCode serve | `GET /session` rows (`id`, `parentID`, `time`, `outcome`, `agent`) and `GET /session/{id}/message` `content[]` cross here as untrusted server data | server-derived JSON/text |
| plugin -> gateway | The wake is emitted as one stdout JSON line that the gateway relays; content must stay single-line and bounded | bounded single-line JSON |
| OpenCode serve -> pilot guidance | `agent` names and any server text are DATA; the `next_action` must come from plugin code only | pilot-steering text |
| docs -> operator/pilot behavior | README/COVERAGE/REQUIREMENTS/pilot prose steer what a human or the Hermes pilot does on the next wake | contract statements |
| repo -> out-of-repo deliverable | Pilot `gsd-opencode-pilot/SKILL.md` lives outside the worktree and is intentionally uncommitted | deliverable guidance |

---

## Threat Register

| Threat ID | Category | Component | Severity | Disposition | Mitigation | Status |
|-----------|----------|-----------|----------|-------------|------------|--------|
| T-13-01 | Tampering | `_session_done` vs `_api_session_status` divergence (two hand-kept predicates) | high | mitigate | One pure shared module (`plugin/session_state.py::is_terminal`); both call sites delegate (one delegation per file); `test_w13_both_classifiers_agree` asserts identical verdicts case-by-case | closed |
| T-13-02 | Tampering (V5) | Session id reaching an interpolated REST path on the classification route | high | mitigate | Classifier never builds a path from raw input: `_session_payload` runs `_validate_session_id_generic` (watcher.py:313) before interpolating (watcher.py:672); tree scan uses the EXACT `/session` path with no interpolation | closed |
| T-13-03 | Spoofing | Server-derived text steering `next_action` or `detail` | high | mitigate | `next_action` comes only from `_NEXT_ACTION_BY_STATUS` (watcher.py:223, plugin-authored constant map); `detail` is the fixed `_PARENT_SUPERVISING_DETAIL` (watcher.py:299) with no interpolated id/agent/server text; server fields stay DATA in the additive tail | closed |
| T-13-04 | Repudiation | Unexpected POST on the classification path (AF-7) | high | mitigate | Classification is GET-only (`GET /session`, `GET /session/{id}`); no answer/re-prompt code path exists; `assert fake.posts == []` pins read-only classification in tests/test_watcher.py (lines 805, 886, 920, 953, 1039) | closed |
| T-13-05 | Repudiation | `_parent_last_message` / `_attach_parent_last_message` fabrication risk | high | mitigate | AC5/D-06 omission only, never fabrication: total helper (body-wide `try/except Exception`), `_build_payload` emits a key only when the value `is not None`; `test_ac5_enrichment_failure_omits` / `test_ac5_malformed_data_omits` / `test_parent_last_message_transport_failure_omits` (test_watcher.py:1344/1354/1369) assert key ABSENCE with status/tree/exit unchanged | closed |
| T-13-06 | Denial of Service | Unbounded `parent_last_message` / `parent_last_message_id` on the gateway concise wake budget | high | mitigate | `_PARENT_MESSAGE_LIMIT = 600` applied by code-point slicing (watcher.py:648/700) after `\r`/`\n` replacement; id bounded via `_safe_line(..., limit=200)`; compact single-line `json.dumps`; budget tests measure one line ≤1000 chars with enrichment keys positioned so truncation can never eat a contractual key | closed |
| T-13-07 | Tampering (V5) | `session_id` interpolated into the new `/message` path | high | mitigate | `_GENERIC_ID_RE = ^[A-Za-z0-9_-]+$` (watcher.py:310) validated by `_validate_session_id_generic` BEFORE interpolation; bad ids return `(None, None)`; `test_parent_last_message_invalid_id_never_raises` pins `"../etc"` (and slash/space ids) to omission with no client call | closed |
| T-13-08 | Repudiation | `plugin/README.md`, `plugin/COVERAGE.md`, `.planning/REQUIREMENTS.md` statements vs delivered behavior | medium | mitigate | Every documented contract string mechanically checked against `plugin/watcher.py` (T1 source-presence gate) plus positive region/content gates; each sentence sourced from the 13-01..03 artifact tables; T2 diff gate proves wake code and tests untouched by the docs plan | closed |
| T-13-09 | Tampering | Out-of-repo `gsd-opencode-pilot/SKILL.md` deliverable | low | accept | Path is outside the worktree by design (D-09/D-11); `case` guard fails if the file is moved inside the repo; SUMMARY records it as an intentional uncommitted deliverable. Accepted: operator guidance with no credential or runtime effect on the bridge | closed |
| T-13-SC | Tampering | Supply chain (npm/pip/cargo installs) | high | accept | No install tasks exist in 13-01..04: stdlib-only predicate module, zero new dependencies, no package-manager step. Package-legitimacy gate trivially satisfied (none) | closed |

*Status: closed*
*Severity: critical > high > medium > low — only open threats at or above workflow.security_block_on count toward threats_open*
*Disposition: mitigate (implementation required) · accept (documented risk) · transfer (third-party)*

---

## Accepted Risks Log

| Risk ID | Threat Ref | Rationale | Accepted By | Date |
|---------|------------|-----------|-------------|------|
| AR-13-SC | T-13-SC | No install tasks exist in any phase-13 plan; stdlib-only code, no new dependency, no package-manager step. Accepted at plan time in the 13-01..04 threat registers; re-confirmed at audit. | Phase planning (threat registers) | 2026-12-12 |
| AR-13-09 | T-13-09 | Out-of-repo pilot SKILL.md is operator guidance with no credential or runtime effect on the bridge; intentionally uncommitted per D-09/D-11 with a `case` guard preventing repo relocation. Accepted at plan time in the 13-04 threat register; re-confirmed at audit. | Phase planning (threat register) | 2026-12-12 |

*Accepted risks do not resurface in future audit runs.*

---

## Security Audit Trail

| Audit Date | Threats Total | Closed | Open | Run By |
|------------|---------------|--------|------|--------|
| 2026-12-12 | 10 | 10 | 0 | GSD orchestrator — L1 grep-depth verification (ASVS-1 short-circuit: register authored at plan time, threats_open 0) |

---

## Sign-Off

- [x] All threats have a disposition (mitigate / accept / transfer)
- [x] Accepted risks documented in Accepted Risks Log
- [x] `threats_open: 0` confirmed
- [x] `status: verified` set in frontmatter

**Approval:** verified 2026-12-12
