---
phase: "15"
slug: "prompt-settle-window"
status: verified
# threats_open = count of OPEN threats at or above workflow.security_block_on severity (the blocking gate)
threats_open: 0
asvs_level: 1
created: "2026-12-15"
---

# Phase 15 — Security

> Per-phase security contract: threat register, accepted risks, and audit trail.
> Audit source: `15-SECURITY-AUDIT.json` (commit `80a0ff8`), verdict **SECURED**.

---

## Trust Boundaries

| Boundary | Description | Data Crossing |
|----------|-------------|---------------|
| Hermes caller → `prompt_session` tool | Params `agent_name` / `session_id` / `prompt` / `settle_timeout_ms` | Identifiers, prompt text (verbatim argv), caller-set bound |
| Bridge → herdr CLI (subprocess argv, no shell) | `herdr agent get` poll loop + single `herdr agent prompt` | Prompt text as ONE argv token; agent/session names |
| Bridge → OpenCode HTTP API (`/api` prefix) | Single read-only `GET /session` child enumeration after settle loop | Session list (ids, parentID, outcome, agent, title) |
| Repo → installed plugin tree | Phase boundary: repo is source of truth; installed tree untouched | Shipped tool code (port direction repo-ward, D-01) |

---

## Threat Register

| Threat ID | Category | Component | Severity | Disposition | Mitigation | Status |
|-----------|----------|-----------|----------|-------------|------------|--------|
| T-15-01 | Tampering | `prompt_session` argv construction | high | mitigate | `_AGENT_NAME_RE` (leading lowercase blocks `-flag`) + `_validate_session_id` (`^ses_[A-Za-z0-9_-]+$`) before any herdr call; argv-list subprocess (no shell); prompt as one verbatim token (tools.py:1423–1451, :1482) | closed |
| T-15-02 | Elevation of privilege | duplicate prompt from caller retry | medium | mitigate | exactly one `herdr agent prompt` per call, outside settle loop; 6 tests pin `len(prompt_calls)==1` | closed |
| T-15-03 | Information disclosure | error detail strings | low | accept | herdr CLI error only; prompt never placed into `detail` (structured-error test) | closed |
| T-15-04 | Repudiation | repo-vs-installed drift (Pitfall 9) | medium | mitigate | verbatim port committed atomically (D-01); count-14 lock in test_install.py; full key-set assertion | closed |
| T-15-05 | Denial of service | settle polling loop blocks Hermes agent | high | mitigate | hard deadline (default 3000 ms), deadline-before-sleep, clamped sleep; elapsed-bound + poll-count tests (tools.py:1492, :1513, :1515). Residual per-poll 10 s subprocess timeout tracked as S-15-C (low, non-blocking) | closed |
| T-15-06 | Tampering | polling loop performing a write | high | mitigate | loop body is `herdr agent get` only; read-only request-log test green | closed |
| T-15-07 | Tampering | `settle_timeout_ms` type confusion / validation bypass | medium | mitigate | bool-first positive-int validation before `shutil.which`/any RPC; zero-invocation test | closed |
| T-15-08 | Tampering | session_id backfill corrupting caller id | low | mitigate | backfill only when caller session_id falsy; never overwrite; named test | closed |
| T-15-09 | Tampering | settle loop + child scan writes / gate answer | high | mitigate | single `c.get("/session")` (tools.py:1555); request-log test pins `posts==[]`, `get_paths==["/session"]`, no `/form`/`/permission` | closed |
| T-15-10 | Repudiation / Spoofing | fabricating "no delegation" | medium | mitigate | absence/failure always yields `child_enumeration: "inconclusive"`; scan failure never changes `settled` | closed |
| T-15-11 | Tampering | malformed GET /session payloads / watcher leakage | low | mitigate | defensive unwrap + invalid-entry skip in `_fresh_children`; no watcher import (D-06 grep gate) | closed |
| T-15-12 | Repudiation | docs drift vs shipped contract | medium | mitigate | docs parity gate (count 14, required concepts, residual-race wording); README matches schema defaults | closed |
| T-15-13 | EoP / Tampering | accidental REST api-mode change | high | mitigate | `test_prompt_session_never_posts_to_rest_api` (posts==[], no `/prompt` path); launch/watch/answer regression slice green | closed |
| T-15-14 | Tampering | installed-tree hand-edit / config.json staging | low | mitigate | explicit-pathspec commits; repo-boundary gate; PM-owned files untouched; installed tree untouched | closed |
| T-15-SC | Tampering | npm/pip/cargo installs | low | accept | no dependency added (SPEC forbids new packages) | closed |

*Status: open · closed · open — below high threshold (non-blocking)*
*Severity: critical > high > medium > low — only open threats at or above workflow.security_block_on count toward threats_open*
*Disposition: mitigate (implementation required) · accept (documented risk) · transfer (third-party)*

---

## Accepted Risks Log

| Risk ID | Threat Ref | Rationale | Accepted By | Date |
|---------|------------|-----------|-------------|------|
| S-15-A | supplemental (Info Disclosure) | `_fresh_children` passes `agent`/`title` through unvalidated from the trusted runtime API; no injection sink | orchestrator (PO carte blanche) | 2026-12-15 |
| S-15-B | supplemental (DoS) | no upper clamp on caller-supplied `settle_timeout_ms`; trusted caller, opt-in per SPEC | orchestrator (PO carte blanche) | 2026-12-15 |
| S-15-C | T-15-05 residual (DoS) | fixed 10 s per-poll subprocess timeout can exceed the settle bound on a hung herdr; low severity, below block threshold; tracked in 15-REVIEW.md WR-01 with concrete clamp fix | orchestrator (PO carte blanche) | 2026-12-15 |

*Accepted risks do not resurface in future audit runs.*

---

## Security Audit Trail

| Audit Date | Threats Total | Closed | Open | Run By |
|------------|---------------|--------|------|--------|
| 2026-12-15 | 15 | 15 | 0 | gsd-security-auditor (omniroute/combo-review) |

---

## Sign-Off

- [x] All threats have a disposition (mitigate / accept / transfer)
- [x] Accepted risks documented in Accepted Risks Log
- [x] `threats_open: 0` confirmed
- [x] `status: verified` set in frontmatter

**Approval:** verified 2026-12-15