# Phase 15: Prompt Settle Window — Specification

**Created:** 2026-12-15
**Ambiguity score:** 0.13 (gate: ≤ 0.20)
**Requirements:** 6 locked (WAKE-14..19)

## Goal

`prompt_session` (herdr mode) returns only after the dispatch is observable through `herdr agent get` — a bounded settle window (default ≤3s, caller opt-in) moves the duplicate-prompt race from caller skills into the bridge tool itself (Gitea #15).

## Background

`prompt_session` exists ONLY in the installed tree (`/root/.hermes/plugins/hermes-opencode-bridge/tools.py` ~L1349, mtime 2026-12-12) and was NEVER committed to git on any branch (`git log --all -S "def prompt_session"` → empty). This is the repo-vs-installed drift documented as Pitfall 9 (`.planning/research/PITFALLS.md:243`, `ARCHITECTURE.md:303`). The installed tool captures `state_change_seq_before` via `herdr agent get` before sending the prompt, but returns immediately after `herdr agent prompt` — no post-prompt polling. Callers that verify delegation immediately get a stale snapshot and can send duplicate prompts (observed 2026-12-13, Voicerouter Phase 3). The repo source has no `prompt_session` at all; the repo's `tools.py` (2230 lines) is newer than the installed copy (2074 lines) but lacks the tool. Phase 15 restores the tool into repo source AND adds the bounded settle window on top.

## Requirements

1. **WAKE-14 — Poll until seq exceeds before**: After `sent: true`, the tool polls `state_change_seq` via `herdr agent get <target>` until it strictly exceeds `state_change_seq_before`, or until the bounded timeout expires.
   - Current: No post-prompt polling exists. The installed tool returns immediately after `herdr agent prompt`.
   - Target: A bounded polling loop (read-only `herdr agent get` calls) that checks `state_change_seq > before` at each tick, with a configurable timeout (default 3s, caller opt-in via `settle_timeout_ms` parameter).
   - Acceptance: Test with a mock herdr that bumps `state_change_seq` after N ticks → tool returns `settled: true` and `state_change_seq_after > state_change_seq_before`. Test with a mock that never bumps → tool returns `settled: false` after timeout.

2. **WAKE-15 — Response fields**: Every response carries `state_change_seq_before`, `state_change_seq_after`, observed `agent_status`, and a boolean `settled`.
   - Current: The installed tool returns `{status, sent, agent_name, session_id, state_change_seq_before, mode, note}` — no `state_change_seq_after`, no `agent_status`, no `settled`.
   - Target: Response gains `state_change_seq_after` (the last observed seq), `agent_status` (the observed status string from `herdr agent get`), and `settled` (true when seq exceeded before within the window).
   - Acceptance: Test asserts all four fields present in both settled and timeout responses.

3. **WAKE-16 — Fresh child best-effort enumeration**: When a fresh `outcome: null` child exists at return time, its `id`/`agent`/`title` are included best-effort. Absence is reported as `inconclusive`, never as "no delegation".
   - Current: No child enumeration exists in `prompt_session`. The tree-resolution mechanism (`_resolve_tree_members` in `watcher.py:892`, WAKE-10) exists for `watch_session` but is not reused here.
   - Target: After the settle window, one `GET /session` scan resolves the parent's descendant closure; fresh children (`outcome: null`, `parentID` matching the target session) are included as `{id, agent, title}`. When the scan fails or no fresh child is found, the response carries `child_enumeration: "inconclusive"` — never an error, never "no delegation".
   - Acceptance: Test with a mock session list containing a fresh child → child fields present. Test with scan failure → `child_enumeration: "inconclusive"`. Test with no fresh child → `child_enumeration: "inconclusive"`.

4. **WAKE-17 — Timeout semantics**: Timeout returns the same payload shape with `settled: false` and a `reason` string. It never raises and never blocks longer than the configured bound.
   - Current: The installed tool has no timeout path — it returns immediately.
   - Target: When the settle window expires without `state_change_seq` exceeding `before`, the tool returns `{status: "ok", sent: true, settled: false, reason: "settle_timeout", ...}` with the same field set as the settled path. The bound is `settle_timeout_ms` (default 3000ms, caller opt-in; validated as positive int, bool rejected). The tool never raises an exception for timeout.
   - Acceptance: Test with a mock that never bumps seq → response has `settled: false`, `reason: "settle_timeout"`, no exception raised. Test with `settle_timeout_ms: 0` or negative → validation error before any herdr call.

5. **WAKE-18 — Strictly read-only polling**: The settle window performs only `herdr agent get` (read) and `GET /session` (read) calls. No duplicate prompt, no session write, no gate answer.
   - Current: N/A (tool does not exist in repo).
   - Target: The polling loop calls only `_herdr_result(["herdr", "agent", "get", target])` and one `GET /session` scan. No `herdr agent prompt`, no `POST /session`, no form reply.
   - Acceptance: Test with a mock herdr that records all invocations → after `prompt_session` returns, the invocation log contains exactly one `herdr agent prompt` (the initial send) and N `herdr agent get` calls (polling), zero writes.

6. **WAKE-19 — Docs + contract preservation**: Documentation states the residual race (a child may still appear after the window; callers must re-enumerate before re-prompting). REST `api` mode is unchanged. No change to `launch_session`, `watch_session`, `answer_form` contracts.
   - Current: `prompt_session` is undocumented in repo (never committed). `launch_session`/`watch_session`/`answer_form` have established contracts (Phase 13/14).
   - Target: `plugin/README.md` gains a `prompt_session` section documenting the settle window, the residual race, and the `settle_timeout_ms` parameter. The `api` launch mode path (if ever added to `prompt_session`) returns without settle fields. Existing tests for `launch_session`/`watch_session`/`answer_form` pass unchanged.
   - Acceptance: `grep -c "prompt_session" plugin/README.md` ≥ 1. Full test suite passes with no regressions in launch/watch/answer tests.

## Boundaries

**In scope:**
- Restore `prompt_session` into repo source (`plugin/tools.py`, `plugin/schemas.py`, `plugin/__init__.py`) from the installed tree as a first commit
- Add bounded settle window (poll `state_change_seq` until exceeds before or timeout)
- Add response fields: `state_change_seq_after`, `agent_status`, `settled`, `reason` (on timeout)
- Add best-effort fresh child enumeration via `GET /session` scan
- Add `settle_timeout_ms` caller parameter (default 3000, validated)
- Document in `plugin/README.md`

**Out of scope:**
- Changing `launch_session`, `watch_session`, `answer_form` contracts — those are established (Phase 13/14), issue #15 explicitly excludes them
- REST `api` mode settle window — issue #15 scope is herdr mode only; api mode returns without settle fields
- Blanket unconditional sleep (8-10s) — issue #15 non-goal; the window is bounded and conditional
- Fire-and-forget removal — the tool still returns before task completion; it only waits for dispatch observability
- Auto-answering permission gates — AF-7 exclusion, never auto-answer
- PM-side code — implementation is routed through the orchestrator and GSD gates
- Voicerouter `.planning/` artifacts — not this repo

## Constraints

- Bounded latency: default settle window ≤3s so routine prompts are not slowed materially
- Fire-and-forget semantics preserved: wait only for observability of the dispatch, never for task completion
- Strictly read-only polling: no writes, no duplicate prompts, no gate answers
- `settle_timeout_ms` validated as positive int (bool rejected, same discipline as Phase 14 IN-01)
- Child enumeration is best-effort: scan failure → `inconclusive`, never error
- No new dependencies: reuse existing `_herdr_result`, `_resolve_tree_members` (or equivalent `GET /session` scan), `_session_id_from_agent`

## Acceptance Criteria

- [ ] After `sent: true`, the tool polls `state_change_seq` until it exceeds `state_change_seq_before` or the bounded timeout expires (WAKE-14)
- [ ] Response carries `state_change_seq_before`, `state_change_seq_after`, observed `agent_status`, and `settled` boolean (WAKE-15)
- [ ] Fresh `outcome: null` child at return time is included best-effort (id/agent/title); absence reported as `inconclusive`, never as "no delegation" (WAKE-16)
- [ ] Timeout returns `settled: false` with `reason`; never raises; never blocks past the configured bound (WAKE-17)
- [ ] Polling is strictly read-only: no duplicate prompt, no session write, no gate answer (WAKE-18)
- [ ] Docs state the residual race; REST api mode unchanged; no change to launch_session/watch_session/answer_form contracts (WAKE-19)
- [ ] `prompt_session` restored into repo source (committed, not just installed tree)
- [ ] Full test suite passes: baseline 373 + new tests ≥ 373 + N (ratchet)

## Edge Coverage

**Coverage:** 9/9 applicable edges resolved · 0 unresolved

| Category | Requirement | Status | Resolution / Reason |
|----------|-------------|--------|---------------------|
| boundary | WAKE-14 | ✅ covered | `state_change_seq` strictly exceeds `before` (not ≥). seq=before → not settled; seq=before+1 → settled. Timeout at exactly `settle_timeout_ms` → settled:false. |
| empty | WAKE-16 | ✅ covered | No fresh child → `child_enumeration: "inconclusive"`. Empty session list → same. Scan failure → same. Never error. |
| ordering | WAKE-16 | ✅ covered | Multiple fresh children → all included as array, order by `created` descending (newest first). Single child → object, not array. |
| concurrency | WAKE-18 | ✅ covered | Polling loop is sequential (single-threaded). If interrupted (herdr crash) → same timeout semantics, `settled: false`. No parallel polls. |
| precision | WAKE-14 | ✅ covered | `state_change_seq` is integer (herdr RPC). Integer comparison, no precision loss. |
| adjacency | WAKE-14 | ✅ covered | seq=before (exact equal) → NOT settled (strictly exceeds). One step either side: before-1 → not settled, before+1 → settled. |
| unclassified-1 | WAKE-17 | ✅ covered | `settle_timeout_ms: 0` → validation error before any herdr call (positive int required). |
| unclassified-2 | WAKE-14 | ✅ covered | `herdr agent get` fails during polling → treated as timeout path (`settled: false`, `reason: "settle_timeout"`), never raises. |
| unclassified-3 | WAKE-16 | ✅ covered | `GET /session` scan fails → `child_enumeration: "inconclusive"`, does not affect `settled` field. |

## Prohibitions (must-NOT)

**Coverage:** 7/7 applicable prohibitions resolved · 0 unresolved

| Prohibition (must-NOT statement) | Requirement | Status | Verification / Reason |
|----------------------------------|-------------|--------|------------------------|
| MUST NOT raise an exception for timeout | WAKE-17 | resolved / test | Test asserts no exception on timeout path |
| MUST NOT block past the configured bound | WAKE-17 | resolved / test | Test asserts elapsed time ≤ `settle_timeout_ms` + tolerance |
| MUST NOT duplicate prompt during settle window | WAKE-18 | resolved / test | Test asserts exactly one `herdr agent prompt` invocation |
| MUST NOT write to session during settle window | WAKE-18 | resolved / test | Test asserts zero POST/write calls |
| MUST NOT auto-answer permission gates | constraint | resolved / judgment | AF-7 exclusion; no gate-answering code path in settle window |
| MUST NOT change launch_session/watch_session/answer_form contracts | WAKE-19 | resolved / test | Existing tests pass unchanged |
| MUST NOT change REST api mode behavior | WAKE-19 | resolved / judgment | api mode path returns without settle fields; no settle logic added to api path |

## Ambiguity Report

| Dimension          | Score | Min  | Status | Notes                              |
|--------------------|-------|------|--------|------------------------------------|
| Goal Clarity       | 0.90  | 0.75 | ✓      | Issue #15 body explicit: move settle window into bridge |
| Boundary Clarity   | 0.85  | 0.70 | ✓      | Scope locked: herdr only, api unchanged, no launch/watch/answer changes |
| Constraint Clarity | 0.80  | 0.65 | ✓      | Default ≤3s, read-only, fire-and-forget preserved |
| Acceptance Criteria| 0.90  | 0.70 | ✓      | 6 criteria map 1:1 to WAKE-14..19, falsifiable |
| **Ambiguity**      | 0.13  | ≤0.20| ✓      |                                  |

## Interview Log

| Round | Perspective    | Question summary         | Decision locked                    |
|-------|----------------|-------------------------|------------------------------------|
| 1     | Researcher     | Does `prompt_session` exist in repo? | NO — only in installed tree (Pitfall 9 drift); must restore first |
| 2     | Simplifier     | Minimum viable settle window? | Poll `state_change_seq` until exceeds before, bounded timeout, read-only |
| 3     | Boundary Keeper| What's NOT this phase?   | No api mode changes, no launch/watch/answer changes, no blanket sleep |
| 4     | Failure Analyst| What goes wrong on failure? | Timeout → settled:false + reason, never raises; child scan failure → inconclusive |
| 5     | Researcher     | Can we reuse tree resolution? | Yes — `_resolve_tree_members` pattern from WAKE-10, but simplified (one scan, no watch lifecycle) |

---

*Phase: 15-prompt-settle-window*
*Spec created: 2026-12-15*
*Next step: /gsd-discuss-phase 15 — implementation decisions (how to build what's specified above)*