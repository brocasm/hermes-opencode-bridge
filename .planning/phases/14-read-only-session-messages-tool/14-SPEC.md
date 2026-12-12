# Phase 14: Read-Only Session Messages Tool — Specification

**Created:** 2026-12-12
**Ambiguity score:** 0.125 (gate: ≤ 0.20)
**Requirements:** 8 locked (DOE-01 .. DOE-08 — Gitea issue #10, AC1..AC8)

## Goal

The pilot can retrieve OpenCode session messages on demand through a discoverable, read-only bridge tool (`read_session_messages`), replacing ad-hoc throwaway digest scripts for hand-off.

## Background

`GET /session/{id}/message` is already exercised by the bridge, but only internally: `oneshot_session` answer extraction (`plugin/tools.py`, "last finished assistant text part") and the WAKE-12 parent-supervising enrichment (`plugin/watcher.py`, one GET with `?order=desc`, synthetic `idle` entries and `reasoning` parts skipped). No catalog-exposed tool reads messages today — hand-off digests are throwaway scripts written per occasion. `plugin/__init__.py` registers exactly 12 tools; `plugin/README.md` pins the count at 12 in both the tracked and installed trees. The trigger is Gitea issue #10: a read-only session messages tool so the orchestrator can read a session's transcript without side effects.

## Requirements

1. **Tool exposure (DOE-01, AC1)**: `read_session_messages` is exposed in the bridge tool catalog with `session_id` required, `limit` default 5, `role` ∈ {assistant, user, all}, `last_text_only` default false, `include_tool_parts` default false, `full_text` default true; only HTTP GET is used.
   - Current: no such tool exists; the route is used only inside `oneshot_session` and the watcher enrichment.
   - Target: one new registered tool (12 → 13) callable through the bridge catalog, GET-only.
   - Acceptance: the tool appears in the catalog with exactly the DOE-01 parameter set and defaults; a named test asserts the issued request is a GET and no other verb is ever issued.

2. **Final-text mode (DOE-02, AC2)**: `last_text_only: true` returns the final assistant text untruncated (over 1000 chars when applicable) with `session_id`/`text`/`created`/`message_id`.
   - Current: `oneshot_session` extracts the last finished assistant text internally; no tool exposes it.
   - Target: the tool returns the newest ASSISTANT text message verbatim — the search targets the last assistant message containing text parts, never blindly the last message of any role.
   - Acceptance: a named test with a >1000-char final assistant message returns the full text code-point-exact (no truncation); when the session's last message is not an assistant text message, the tool still returns the newest assistant text; when no assistant text exists, a structured empty result is returned (never fabricated text).

3. **Full mode (DOE-03, AC3)**: `last_text_only: false` returns messages newest-first, excludes synthetic `idle` entries by default, and concatenates text parts.
   - Current: no message-list retrieval exists as a tool.
   - Target: a newest-first message list; synthetic `idle` entries are excluded and — because DOE-01 locks the parameter set — no parameter exists to include them in this phase; multiple text parts of one message are concatenated in server order.
   - Acceptance: named tests assert newest-first ordering (stable by message id on equal timestamps), zero synthetic `idle` entries in output, empty session → empty list, and concatenation of a multi-text-part message (separator pinned by a held-out edge test).

4. **Tool parts (DOE-04, AC4)**: `include_tool_parts: true` returns tool names and statuses; the default omits them.
   - Current: nothing exposes tool parts.
   - Target: opt-in tool-part entries (name + status verbatim from the server, server order) per message; default output carries no tool entries.
   - Acceptance: named tests assert the default omits tool parts, `include_tool_parts: true` returns verbatim names/statuses in server order, and a message with no tool parts yields no tool entries (no crash).

5. **Error handling (DOE-05, AC5)**: an unknown or invalid `session_id` returns a structured error with no crash and no side effect.
   - Current: no tool-level contract for this case.
   - Target: invalid id (fails the `^ses_[A-Za-z0-9_-]+$` shape gate before any interpolation) or server 404 → one structured error result; the session and server are untouched.
   - Acceptance: named tests cover invalid-shape id and unknown-but-valid-shape id; both return a structured error, issue no other request, and leave no side effect.

6. **Read-only guarantee (DOE-06, AC6)**: only `GET /session/{id}/message` is used; no abort, close, prompt, form reply, or permission reply operation is ever issued by this tool.
   - Current: the route exists internally with GET-only usage (WAKE-12 precedent).
   - Target: the tool's entire HTTP surface is exactly that one GET route.
   - Acceptance: a named test asserts the request log contains only that GET (zero POSTs) — the `fake.posts == []` precedent from the 10-04 sweep tests.

7. **Test suite + contract stability (DOE-07, AC7/AC8)**: the offline suite stays green with named tests for ordering, concatenation, `last_text_only`, tool parts and errors; the `oneshot_session` contract is unchanged.
   - Current: offline suite green at the phase-13 baseline (≥ 286 passed / 16 skipped plus phase-13 additions); `oneshot_session` contract locked.
   - Target: suite grows by the new named tests; `oneshot_session` behavior and payload unchanged.
   - Acceptance: offline suite green at or above the baseline; named tests exist for each of the five listed behaviors; an `oneshot_session` regression test passes unchanged.

8. **Docs + repo boundary (DOE-08, AC8)**: `plugin/README.md`, `plugin/COVERAGE.md` and the tool catalog are updated; no new implementation outside the bridge repo.
   - Current: README pins the tool count at 12 in both trees; COVERAGE.md documents the route as INTEGRATE (watcher enrichment only).
   - Target: docs publish the new tool and the updated count (13); the route's COVERAGE row reflects the tool surface; everything lives in the bridge repo.
   - Acceptance: README tool-count baseline updated in both trees, COVERAGE.md row updated, and a review check confirms no implementation file outside the repo.

## Boundaries

**In scope:**
- The `read_session_messages` tool (handler + registration in `plugin/__init__.py`, 12 → 13 tools)
- Named offline tests for ordering, concatenation, `last_text_only`, tool parts, and errors
- `plugin/README.md`, `plugin/COVERAGE.md` and tool-catalog updates
- Reuse of the existing httpx client + runtime `service.json` Basic auth (FOUND-02/03 conventions)

**Out of scope:**
- abort/close/prompt/form/permission-reply operations — DOE-06 read-only guarantee; AF-5/AF-7 locked anti-features
- OpenCode REST changes, application code, e2e/CI changes — ROADMAP Phase 14 exclusion
- Synthetic-`idle` inclusion flag — DOE-01 locks the parameter set for this phase
- Message streaming/SSE, message search across sessions, message writing — not requested by issue #10
- merge/push/PR — PO-owned at pipeline end
- Gateway relay/queue changes — unrelated surface

## Constraints

- Strictly read-only: exactly one `GET /session/{id}/message` per tool call; no resident polling, no retry storms, no second route.
- `session_id` must pass the `^ses_[A-Za-z0-9_-]+$` shape gate before interpolation into any URL path (project convention, T-10-17).
- Text is returned verbatim (code points, no truncation) — the WAKE-12 600-char bound applies to wake payloads only, NOT to this tool (DOE-02 requires untruncated).
- Auth read at runtime from `~/.config/opencode/service.json`; never hardcoded.
- Offline suite floor: at or above the phase-13 baseline; registered tool count becomes 13 in both tracked and installed trees.
- No new dependencies beyond the existing httpx/pydantic stack.

## Acceptance Criteria

- [ ] AC1: `read_session_messages` is discoverable in the bridge tool catalog with `session_id` required, `limit` default 5, `role` assistant/user/all, `last_text_only` default false, `include_tool_parts` default false, `full_text` default true; issued requests are GET-only (DOE-01, DOE-06)
- [ ] AC2: `last_text_only: true` returns the final assistant text untruncated (>1000 chars when applicable) with `session_id`/`text`/`created`/`message_id`; when no assistant text exists, a structured empty result is returned — never fabricated text (DOE-02)
- [ ] AC3: full mode returns messages newest-first (stable on equal timestamps), excludes synthetic `idle` entries (no inclusion parameter this phase), concatenates text parts in server order; empty session → empty list (DOE-03)
- [ ] AC4: `include_tool_parts: true` returns verbatim tool names/statuses in server order; default omits tool entries entirely (DOE-04)
- [ ] AC5: unknown/invalid `session_id` returns a structured error, no crash, no side effect, no extra request (DOE-05)
- [ ] AC6: the tool's HTTP surface is exactly `GET /session/{id}/message` — zero non-GET requests asserted by test (DOE-06)
- [ ] AC7: offline suite green at/above baseline with named tests for ordering, concatenation, `last_text_only`, tool parts, errors; `oneshot_session` contract unchanged (DOE-07)
- [ ] AC8: `plugin/README.md`, `plugin/COVERAGE.md` and the tool catalog updated (count 13, both trees); no implementation outside the bridge repo (DOE-08)
- [ ] NEG-1 (P1): the tool never issues abort/close/prompt/form-reply/permission-reply — asserted by zero-non-GET request-log test
- [ ] NEG-2 (P2): returned text is never truncated or altered — code-point-equality assertion against fixture
- [ ] NEG-3 (P3): empty session / API failure yields structured degradation, never fabricated messages or fields
- [ ] NEG-4 (P4): `oneshot_session` and watcher wake contracts unchanged — regression suite green
- [ ] NEG-5 (P5): no new implementation outside the bridge repo — review check
- [ ] NEG-6 (P6): message content is never persisted/cached to disk beyond the tool response — judgment review
- [ ] NEG-7 (P7): exactly one GET per call — no polling, no retry loop — request-count assertion

## Edge Coverage

**Coverage:** 17/21 applicable edges resolved · 3 unresolved

| Category | Requirement | Status | Resolution / Reason |
|----------|-------------|--------|---------------------|
| boundary | R1 | ✅ covered | AC1 + invalid `limit` (≤0 / non-integer) → structured error; `limit` > available returns all available |
| adjacency | R1 | ✅ covered | AC3: `limit` exactly N returns the N newest; N+1 returns N (no padding, no error) |
| empty | R1 | ✅ covered | AC3: session with zero messages → structured empty result, no crash |
| ordering | R1 | ✅ covered | AC3: equal timestamps → stable order by message id |
| precision | R1 | ✅ covered | AC1: `limit` must be an integer; float/string → structured error |
| empty | R2 | ✅ covered | AC2: no assistant text → structured empty result, never fabricated text (NEG-3) |
| encoding | R2 | ✅ covered | AC2/NEG-2: text returned verbatim in code points, no truncation, no CR/LF stripping (tool surface, not wake payload) |
| ordering (added) | R2 | ✅ covered | AC2: last message need not be assistant — search targets newest ASSISTANT text message, skipping user/tool-only entries |
| adjacency | R3 | ✅ covered | AC3: synthetic `idle` entries always excluded this phase; no inclusion parameter (DOE-01 locks the set) |
| empty | R3 | ✅ covered | AC3: no non-idle messages → empty list |
| ordering | R3 | ✅ covered | AC3: newest-first, stable by message id on equal timestamps |
| encoding | R3 | 🧪 backstop | AC3 held-out edge test: concatenation separator for multi-text-part messages pinned by test (separator choice is discuss-phase territory; the test locks the observed contract) |
| adjacency | R4 | ✅ covered | AC4: message with zero tool parts → no tool entries, no crash |
| empty | R4 | ✅ covered | AC4: `include_tool_parts: true` on a tool-free session → empty tool entries |
| encoding | R4 | ✅ covered | AC4: tool names/statuses verbatim from server, no normalization |
| ordering | R4 | ✅ covered | AC4: tool parts in server order within each message |
| empty | R6 | ✅ covered | AC6: empty body / non-200 → structured error, never a retry with a different verb |
| unclassified | R5 | ⚠ UNRESOLVED | probe learned nothing from prose (#1110) — planner must treat as assumption; the DOE-05 structured-error criterion itself stands in AC5 |
| unclassified | R7 | ⚠ UNRESOLVED | probe learned nothing from prose (#1110) — planner must treat as assumption; AC7 stands |
| unclassified | R8 | ⚠ UNRESOLVED | probe learned nothing from prose (#1110) — planner must treat as assumption; AC8 stands |

Canon breadcrumb (not minted): session_id path-injection is canon security — owned by `/gsd-secure-phase` + the `^ses_[A-Za-z0-9_-]+$` shape gate (T-10-17 convention); not minted here (PROB-13).

## Prohibitions (must-NOT)

**Coverage:** 7/7 applicable prohibitions resolved · 0 unresolved

| Prohibition (must-NOT statement) | Requirement | Status | Verification / Reason |
|----------------------------------|-------------|--------|------------------------|
| MUST NOT issue any non-GET HTTP verb (abort/close/prompt/form reply/permission reply) | R6 | resolved | test — zero-non-GET request-log assertion (`fake.posts == []` precedent); descriptor empty (pytest lane, no node-test/lint-rule wiring) |
| MUST NOT truncate or alter returned text (no fabricated digest) | R2/R3 | resolved | test — code-point-equality assertion against fixture (NEG-2); descriptor empty |
| MUST NOT fabricate messages or fields on empty session or API failure | R2/R3/R5 | resolved | test — structured degradation assertions (NEG-3); descriptor empty |
| MUST NOT change `oneshot_session` or watcher wake contracts | R7 | resolved | test — regression suite green (NEG-4); descriptor empty |
| MUST NOT place any implementation outside the bridge repo | R8 | resolved | judgment — review check (NEG-5) |
| MUST NOT persist or cache message content to disk beyond the tool response | R1–R6 | resolved | judgment — review check (NEG-6) |
| MUST NOT poll, loop, or retry beyond exactly one GET per call | R1/R6 | resolved | test — request-count assertion (NEG-7); descriptor empty |

## Ambiguity Report

| Dimension          | Score | Min  | Status | Notes                              |
|--------------------|-------|------|--------|------------------------------------|
| Goal Clarity       | 0.90  | 0.75 | ✓      | one tool, one route, measurable   |
| Boundary Clarity   | 0.85  | 0.70 | ✓      | explicit out-of-scope list (ROADMAP + AF-5/AF-7) |
| Constraint Clarity | 0.85  | 0.65 | ✓      | GET-only, shape gate, verbatim text, suite floor |
| Acceptance Criteria| 0.90  | 0.70 | ✓      | AC1..AC8 + 7 negative criteria, all pass/fail |
| **Ambiguity**      | 0.125 | ≤0.20| ✓      | 1.0 − (0.35×0.90 + 0.25×0.85 + 0.20×0.85 + 0.20×0.90) |

## Interview Log

| Round | Perspective     | Question summary              | Decision locked                    |
|-------|-----------------|-------------------------------|------------------------------------|
| —     | (auto)          | Requirements already sufficiently clear from ROADMAP + REQUIREMENTS (DOE-01..08 = AC1..AC8, ambiguity 0.125 ≤ 0.20) | `[auto]` interview skipped — SPEC derived from existing context per PO carte-blanche directive |
| 5.5   | Edge probe      | 20 engine rows + 1 added (R2 last-assistant-not-last-message) resolved | 16 explicit, 1 backstop (concatenation separator), 3 unclassified left unresolved (#1110) |
| 5.6   | Prohibition probe | Adversarial recall → precision filter → canon referral | 7 resolved (5 test-tier, 2 judgment-tier), 0 unresolved; path-injection canon → `/gsd-secure-phase` breadcrumb |

Auto-mode notes: no interactive questions were posed — the PO granted carte blanche for a fully autonomous pipeline (spec → discuss → plan → execute → verify → PR, no merge). All probe resolutions above are the agent's recommended defaults, logged inline per workflow rule.

---

*Phase: 14-read-only-session-messages-tool*
*Spec created: 2026-12-12*
*Next step: /gsd-discuss-phase 14 — implementation decisions (how to build what's specified above)*
