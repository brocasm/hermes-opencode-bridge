---
phase: "14"
slug: "read-only-session-messages-tool"
status: verified
# threats_open = count of OPEN threats at or above workflow.security_block_on severity (the blocking gate)
threats_open: 0
asvs_level: 1
created: "2026-12-12"
---

# Phase 14 — Security

> Per-phase security contract: threat register, accepted risks, and audit trail.
> Run 2026-12-12 — State B (run from artifacts), short-circuit path: threats_open 0 + register authored at plan time + ASVS L1 → L1 grep-depth verification, auditor not spawned.

---

## Trust Boundaries

| Boundary | Description | Data Crossing |
|----------|-------------|---------------|
| Tool catalog → `read_session_messages` handler | Caller-supplied `session_id` crosses from Hermes tool params into a URL path segment | Untrusted string → URL interpolation |
| Handler → OpenCode HTTP API | Exactly one query-less `GET /session/{id}/message` per call; no other verbs | Read-only session message payloads |
| Handler → response envelope | Message text returns verbatim; errors carry transport/validation detail only — never message bodies | Session message content (sensitive) |
| Handler → disk/logs | No file writes, no registry entries, no logging of message text (NEG-6) | Session message content must not persist |
| Repo → installed tree | Installed plugin copy is rsync-only, never hand-edited; deploy is PO-owned | Shipped code |

---

## Threat Register

| Threat ID | Category | Component | Severity | Disposition | Mitigation | Status |
|-----------|----------|-----------|----------|-------------|------------|--------|
| T-14-01 | Tampering | session id interpolation | high | mitigate | `_validate_session_id` (strict `^ses_[A-Za-z0-9_-]+$`) before interpolation; `test_invalid_session_id_issues_zero_requests` proves zero requests on `../escape`/`w14` | closed |
| T-14-02 | Elevation of privilege | bridge transport calls | high | mitigate | Only `c.get(f"/session/{session_id}/message")` in handler; `test_get_only_zero_posts` asserts empty posts (DOE-06, NEG-1) | closed |
| T-14-03 | Information disclosure | error envelopes/detail strings | medium | mitigate | Details carry `str(httpx error)`/validation text only, never message bodies; structured-error tests + 14-04 review | closed |
| T-14-04 | Information disclosure | message content persistence | medium | mitigate | No files/registry/logs of message text (NEG-6); 14-04 region grep: zero persistence tokens | closed |
| T-14-05 | Denial of service | retry/polling | medium | mitigate | Exactly one GET per call, no loop/backoff (D-05, NEG-7); `test_single_get_without_query_params` | closed |
| T-14-06 | Repudiation | truncation/fabrication | medium | mitigate | Verbatim text, `created` None when unknown, `[]`/`0` on empty, structured errors (NEG-2/3); >1000-char code-point proof in 14-02 | closed |
| T-14-07 | Information disclosure | reasoning/finish-gated surfaces | low | mitigate | Only `type == "text"` parts become text; closed six-parameter set — no raw-entry passthrough | closed |
| T-14-08 | Repudiation | `last_text_only` selection | high | mitigate | Assistant-only candidates with non-empty text, `(time.created, id)` desc selection; named tests pin trailing-user/idle trap, inverted order, tool-only skip, absent finish key | closed |
| T-14-09 | Information disclosure | `_compact_text` | medium | mitigate | Whitespace collapse only — no slicing/cap; named test proves 400 words + >1000 chars survive | closed |
| T-14-10 | Information disclosure | text extraction for last_text_only | low | mitigate | Only `content[]` text parts reach the response; reasoning/tool parts excluded by construction | closed |
| T-14-11 | Tampering | `limit`/`role` validation | high | mitigate | bool rejected FIRST (WR-01 hazard class), then non-int, then `<= 0`; role closed set validated before fetch; both named tests assert structured error with zero GETs/POSTs | closed |
| T-14-12 | Information disclosure | `_entry_tool_parts` | medium | mitigate | Only `type == "tool"` parts walked; exactly `{name, status}` — no raw passthrough; `test_tool_part_status_comes_from_state_not_top_level` | closed |
| T-14-13 | Repudiation | role filter scope (A3) | medium | mitigate | Strict `_ROLE_TYPES` membership, idle skip first; `test_role_all_and_absent_role_return_assistant_and_user_only` pins exact id list | closed |
| T-14-14 | Information disclosure | default output w/o tool parts | low | mitigate | Key omitted entirely (never null/`[]`); `test_include_tool_parts_default_omits_key` | closed |
| T-14-15 | Repudiation | published counts/baselines | high | mitigate | Three-surface grep gates (13 tools, no stale `12 tools`, suite 369) + `tests/test_install.py` independent 13-registration assertion | closed |
| T-14-16 | Tampering | installed-tree copy | medium | mitigate | Never hand-edited; read-only `diff -rq` records sync state; repo→rsync flow is the only update path (PO-owned deploy) | closed |
| T-14-17 | Information disclosure | persistence/logging in handler | medium | mitigate | Region-scoped grep for `open(`/write/`logging`/`logger`/`_session_state.` → zero match; handler only assembles in-memory JSON (NEG-6) | closed |
| T-14-18 | Repudiation | docs overstating behavior | medium | mitigate | README states both limitations (default first page only, no pagination; inbox excluded) and both never-truncating `full_text` modes; cross-checked against shipped shapes + AC tests | closed |
| T-14-19 | Tampering | implementation outside repo (NEG-5) | medium | mitigate | Final-gate allowlist `git diff --name-only ec044b3..HEAD`: only declared paths + `.planning/` + `.gsd/tdd-evidence/`; zero violations recorded | closed |
| T-14-SC | Tampering | npm/pip/cargo installs | low | accept | No dependency added by this phase (SPEC forbids new packages); package-legitimacy gate has nothing to check | closed |

*Status: open · closed · open — below high threshold (non-blocking)*
*Severity: critical > high > medium > low — only open threats at or above workflow.security_block_on count toward threats_open*
*Disposition: mitigate (implementation required) · accept (documented risk) · transfer (third-party)*

---

## Accepted Risks Log

| Risk ID | Threat Ref | Rationale | Accepted By | Date |
|---------|------------|-----------|-------------|------|
| AR-14-01 | T-14-SC | No dependencies added by phase 14; SPEC forbids new packages, so there is no package-legitimacy surface to check | Phase 14 planning (PO carte blanche pipeline) | 2026-12-12 |

*Accepted risks do not resurface in future audit runs.*

---

## Security Audit Trail

| Audit Date | Threats Total | Closed | Open | Run By |
|------------|---------------|--------|------|--------|
| 2026-12-12 | 20 | 20 | 0 | gsd-secure-phase (orchestrator, State B short-circuit — L1 grep-depth; auditor not spawned per ASVS L1 rule) |

---

## Sign-Off

- [x] All threats have a disposition (mitigate / accept / transfer)
- [x] Accepted risks documented in Accepted Risks Log
- [x] `threats_open: 0` confirmed
- [x] `status: verified` set in frontmatter

**Approval:** verified 2026-12-12
