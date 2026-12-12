# Phase 13: Wake Classification Correctness — Research

**Researched:** 2026-12-11
**Domain:** Python plugin wake-classification logic (terminal-state predicate + parent-supervising classification) in `hermes-opencode-bridge`
**Confidence:** HIGH (all code findings verified by direct source reads at HEAD, branch `gsd/phase-13-wake-classification`)

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

- **D-01:** The unified terminal predicate (`time.idle > time.busy` strict + terminal `outcome` where available) lives in **one pure stdlib-only shared module** (e.g. `plugin/session_state.py`) imported by BOTH `plugin/watcher.py::_session_done` (:873, predicate :878) and `plugin/tools.py::_api_session_status` (:926) — following the established `plugin/client.py` sharing precedent (both modules already import `client` via the package-or-script fallback, `tools.py:16/19`, `watcher.py:55/57`). Rejected: (a) duplicating the predicate at both sites — that duplication IS the WAKE-13 bug shape and the SPEC forbids divergence; (b) `tools.py` importing `watcher.py` — watcher is a CLI module with side-effectful `__main__` entry dispatch (10-11 argv repair); importing it for a pure predicate drags CLI surface into the tool path and breaks the 10-01 module-local precedent. The predicate stays pure over the session dict fields both call sites already hold (`time`, `outcome` from `GET /session` rows) — no new route, no new fetch for WAKE-13. — **Reversibility:** reversible — pure function, no published contract; relocating later touches only import lines.
- **D-02:** Semantics are SPEC-locked (W13-1: strict `>`; `idle == busy` never done; idle predating latest busy never done; never-ran session never done) — cite `13-SPEC.md`, do not re-decide.
- **D-03:** Classification is evaluated at BOTH locked sites — arm-time `already in target state` (`watcher.py:2184/2201`) and event-driven done detection (`_check_api` :1379 → `_session_done` :873) — consuming the EXISTING WAKE-10 resolution (`resolve_tree` :609 / `_resolve_tree_members` :765 / `_refresh_tree_members` :781). Never `/session/{id}/children` (404 on installed service, AC4); never `GET /session/status` (400 here — per-session rows from `GET /session` carry `time`, `outcome`, `parentID`). No second tree mechanism: active-child data rides the existing additive `tree` member via `_attach_tree` (:824/:835, `tree` last per phase-10 10-03).
- **D-04:** The parent-supervising signal is strictly additive within the WAKE-06 contract: active child ids/agents ride inside the existing `tree` member; `next_action` remains a plugin-authored constant map (09 D-03/T-9-02 — server text never steers) explicitly forbidding re-prompt + re-arm. The exact representation (new additive status value vs additive flag under `done`; exit code within {0,2,3}) is **planner discretion**, bounded by: AC1 observable contract, AC3 byte-compat at zero active children, AC6 single-line JSON under `concise`, no new exit code, and the nearest precedent — `stale` joined as an additive status on exit 2 (10-05 D-08). — **Reversibility:** reversible — internal representation; bounded by ACs, no consumer contract beyond the additive tail.
- **D-05:** `parent_last_message` + `parent_last_message_id` reuse the existing message-route helper SHAPE already shipped in `tools.py` (`_extract_final_text` :1507, `_last_assistant_text` :1533 — `GET /session/{id}/message`, newest-first `data`, text under `content[]`, `_validate_generic_id` before path interpolation) with SPEC bounds enforced: skip synthetic `type: idle` entries and `type: reasoning` parts; newest assistant `type:text` parts; ≤ 600 characters measured in code points; CR/LF stripped. ROADMAP SC2 pins `?order=desc`. **Caveat for the planner:** the existing helper requires truthy `finish`, joins text parts with `"\n"`, and iterates `reversed(messages)` — reconcile its selection/order against the locked newest-first route shape and the SPEC's newest-assistant rule (SPEC governs); raw newlines must never ride into single-line JSON. Because the wake is built in `watcher.py`, the helper must be reachable from the watcher path (shared module or port — planner discretion within bounds).
- **D-06:** Enrichment failure is omission, never fabrication (AC5): any API failure / missing text / interruption → fields omitted, wake still emitted exactly once (WAKE-02), same exit code. Enrichment is best-effort and must never be able to fail the wake.
- **D-07:** Suite floor ≥ 286 passed / 16 skipped plus new named tests; no existing passing test deleted, xfailed, or skipped to reach the floor (AC6). TDD discipline per the 10-09/10-11 precedent: RED→GREEN commits per task, evidence under `.gsd/tdd-evidence/13-NN/`. Test placement follows existing files (`tests/test_watcher.py`, `tests/test_tree_watch.py`) or new named files — planner discretion; floor preservation is the constraint.
- **D-08:** No duplicate wake when a `--tree` watch is already armed (AC7, phase-10 criterion 10-D: two watches never cover the same surface) — classification changes extend the existing single watch path; they never add a second wake surface or a second process.
- **D-09:** Four doc targets (AC8): `plugin/README.md` (wake contract + arm-time rule, line 162), `plugin/COVERAGE.md` (living route ledger — confirm/add the message-route row), the `gsd-opencode-pilot` skill at `/root/.hermes/profiles/gsd-pm/skills/gsd/gsd-opencode-pilot` (OUTSIDE the repo — deliverable but not a repo commit), and `.planning/REQUIREMENTS.md` WAKE-12/13 rows as delivered.
- **D-10 (checkpoint & gate classification):** The OFFLINE criteria are this phase's gate (AC1..AC8 offline halves + W13-1..W13-3 + suite floor). Live samples of AC1/AC3 are gated behind the Phase-12 human item E-30 (installed-tree sync + `hermes gateway restart` from a shell OUTSIDE the gateway process) — never claim live verification before reload. Issue #8 / E-27/E-29 live re-observations are deployment-gated human items, not phase-13 code scope (SPEC out-of-scope + triage `036d7b2`).
- **D-11:** Branch/worktree lock — all work stays on `gsd/phase-13-wake-classification`; no checkout/switch/merge/push (session constraint + ROADMAP out-of-scope).

### the agent's Discretion
- Predicate module name/location within the D-01 shared-module decision.
- Exact additive field names beyond the SPEC-named vocabulary (`parent_last_message`, `parent_last_message_id`, `tree` children) and the parent-supervising representation within D-04 bounds.
- Enrichment helper mechanics (share vs port) within D-05/D-06 bounds.
- Child ordering within `tree` — membership and count are contractual (AC1); order is not (edge dismissed in SPEC).
- Test file naming/placement within floor preservation (D-07).

### Deferred Ideas (OUT OF SCOPE)
- **Desktop "Watchers" pane** — deferred PO Q2 (phase 10); `list_watches` is its future data source, no schema change needed.
- **Multi-session watch (D-5)** — v2; the prerequisite registry shipped in phase 10.
- **Gateway-side relay / wake queue** — withdrawn by PO (the gateway cannot host a long-lived consumer nor wake a Hermes session); do not re-open.
- **MQTT** — out of scope (no client in Hermes).
- **Generic tool dispatcher** — separate Active requirement in PROJECT.md, no WAKE mapping.
- **Issue #8 / E-27/E-29 live re-observations** — deployment-gated human items behind Phase-12 E-30 (gateway reload), not phase-13 code scope.
- **RESUME-01/02 (Phase 11), TEST-03 (Phase 12)** — different phases.
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description (verbatim, `.planning/REQUIREMENTS.md:53-54`) | Research Support |
|----|-------------|------------------|
| WAKE-12 | "A parent session that goes idle while descendants are still active is classified as **parent-supervising**, not `done` — the wake carries an additive signal with the active child ids/agents and a `next_action` that forbids re-prompting/re-arming the parent; the parent's newest assistant message text is attached verbatim (bounded, single-line-safe) when available, with graceful omission on API failure; zero active children preserves the current `done` payload byte-for-byte; tree resolution reuses the WAKE-10 `parentID` scan and never calls `/session/{id}/children` (404 on the installed service)" | §Current implementation (done-emission sites, `resolve_tree`/`_attach_tree` building blocks), §Architecture Patterns 2–4, §Validation Architecture test map AC1–AC7 |
| WAKE-13 | "A re-prompted session is not classified `done` from a stale pre-re-prompt `time.idle` — terminal detection requires `time.idle > time.busy` (and a terminal `outcome` where available); a watcher armed after `herdr agent prompt` matches only a NEW completion; both `plugin/watcher.py::_session_done` and `plugin/tools.py::_api_session_status` use the same predicate" | §Current implementation (both predicates verbatim + consumer impact), §Architecture Pattern 1 (shared module), §Validation Architecture W13-1..W13-3 |

Traceability rows `.planning/REQUIREMENTS.md:118-119`: `| WAKE-12 | Phase 13 | Pending |` / `| WAKE-13 | Phase 13 | Pending |` — flipped to delivered per D-09/AC8. [VERIFIED: .planning/REQUIREMENTS.md:118-119, read 2026-12-11]
</phase_requirements>

## Summary

Phase 13 fixes one bug shape in two places and adds one classification. The bug: `plugin/watcher.py::_session_done` (watcher.py:873-878) and `plugin/tools.py::_api_session_status` (tools.py:915-928) both test `idle and busy > created` instead of the SPEC-locked strict `idle > busy`, so a stale pre-re-prompt `time.idle` classifies a working session as `done` — two false `already in target state` wakes were observed live on 2026-12-11 (Gitea #5 comment 4517; SPEC Background :15). The fix is locked (D-01/D-02): one pure stdlib-only shared module imported by both call sites, semantics strict `idle > busy` + terminal `outcome` where available.

The classification (WAKE-12): an idle parent with ≥1 active child must wake as parent-supervising, not plain `done`, because a false `done` invites a re-prompt that corrupts live delegations (Gitea #9 live evidence: parent `ses_d9b7de127ffe2GICP0EX1srqoI` idle at 1796997010723 with 12 descendants, active child `ses_d9aa1c98dffeaS1hIZbNndM7MP` busy at 1796997006826, `time.updated` 1796997882224 strictly after parent idle, no `outcome`, no `time.idle` — SPEC :16, :161). The building blocks all exist and shipped in Phase 10: `resolve_tree` (watcher.py:609) is a pure parentID BFS over `GET /session`, `_attach_tree` (watcher.py:824) rides the additive `tree` member, and the active-child predicate is SPEC-locked (R1/AC1). Enrichment (`parent_last_message` ≤600 code points, CR/LF stripped) reuses the message-route helper SHAPE from tools.py:1507-1548 with SPEC bounds; the existing helper's `finish`-required selection, `"\n"` join, and `reversed()` iteration must be reconciled against the locked newest-first route shape (D-05 caveat — SPEC governs).

The planner's critical discovery surface is the **done-emission site inventory**: there are FOUR places a `done` result leaves the watcher, and D-03 anchors only two of them explicitly (§Current implementation, "Done-emission site inventory"). The in-stream `DONE_EVENTS` branch (watcher.py:2018-2027) constructs the done result directly from the SSE event and never consults `_session_done` — whether it must also carry parent-supervising classification is an open question flagged below (recommendation: yes, per SPEC R1 "before emitting plain `done` — at both arm-time and event-driven done detection"). Test infrastructure has one gap: the offline fake client (`_FakeWatcherClient`, tests/test_watcher.py:83) has no `/session/{id}/message` branch, so enrichment tests need an additive fake extension (Wave 0). Suite floor 286 passed / 16 skipped re-verified green at HEAD in 27.24s this session.

**Primary recommendation:** Build the phase as three TDD waves — (1) WAKE-13 shared predicate module + both call-site swaps + unit tests (W13-1) + the issue-#5 regression (W13-2/3); (2) WAKE-12 parent-supervising classification consuming WAKE-10 resolution at all done-emission sites, with the AC3 byte-compat golden test FIRST (it pins the zero-active-children boundary); (3) enrichment with the fake-client `/message` extension and the AC5 forced-failure omission test — then docs (D-09) and the REQUIREMENTS rows. Offline criteria are the phase gate; live AC1/AC3 samples stay behind E-30 (D-10).

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Terminal predicate (`idle > busy` + outcome) | Plugin pure module (`plugin/session_state.py`, D-01) | — | Pure stdlib function over session-dict fields both call sites already hold; no route, no fetch (D-01) [VERIFIED: 13-CONTEXT.md:45] |
| Parent-supervising classification | `plugin/watcher.py` (arm-time + done-emission sites) | `plugin/session_state.py` (active-child predicate if planner shares it) | Watcher owns wake emission; resolution already lives there (`resolve_tree` :609) [VERIFIED: plugin/watcher.py:609-668, read 2026-12-11] |
| Active-child tree resolution | Existing WAKE-10 code (`resolve_tree`/`_resolve_tree_members`/`_refresh_tree_members`) | — | SPEC R4/AC4: reuse, never a second tree mechanism, never `/session/{id}/children` [VERIFIED: 13-SPEC.md:39-42] |
| Message enrichment (`parent_last_message`) | Shared/helper reachable from watcher path (D-05: shared module or port) | `plugin/tools.py` existing helper SHAPE | Wake is built in watcher.py; helper must be reachable there; SPEC bounds govern (D-05 caveat) [VERIFIED: 13-CONTEXT.md:53] |
| `next_action` / `rearm` guidance | Plugin-authored constant maps in watcher.py (T-9-02) | — | Server text never steers; new parent-supervising constant required [VERIFIED: plugin/watcher.py:202-220, read 2026-12-11] |
| Wake payload assembly | `_build_payload` (watcher.py:2413) — additive tail only | — | Ten essentials-first keys frozen (WAKE-06); new fields ride the additive tail, `tree` last (10-03) [VERIFIED: plugin/watcher.py:2413-2526 via compressed session reads + 2454-2575 greps] |
| Docs | plugin/README.md, plugin/COVERAGE.md, out-of-repo pilot skill, REQUIREMENTS.md | — | AC8/D-09 names all four targets [VERIFIED: 13-SPEC.md:102] |
| Live verification | OUT of phase gate — Phase-12 E-30 human item | — | D-10: offline criteria are the gate; never claim live before gateway reload [VERIFIED: 13-CONTEXT.md:62] |

## Standard Stack

### Core

No new external packages. D-01 locks the predicate module as "one pure stdlib-only shared module" — no installation step exists for this phase. [VERIFIED: 13-CONTEXT.md:45]

| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| Python stdlib (`re`, `json`) | 3.12.3 on this host [VERIFIED: `python3 --version`, shell 2026-12-11] | Predicate module, id validation, enrichment | D-01 "pure stdlib-only"; repo already stdlib-only in plugin core [VERIFIED: plugin/watcher.py:45-57, plugin/tools.py:1-21, read 2026-12-11] |
| pytest | existing (pytest.ini at repo root; markers `smoke`, `live`) | Test runner | Suite floor 286 passed / 16 skipped re-verified green this session (302 collected, 27.24s) [VERIFIED: `python3 -m pytest -q` run 2026-12-11; pytest.ini read 2026-12-11] |
| httpx | existing (`plugin/client.py:10`) | HTTP transport for enrichment GET | Already the plugin transport; enrichment reuses `build_client()` shape [VERIFIED: plugin/client.py:1-29, read 2026-12-11] |

**Installation:** none — no new dependencies.

### Package Legitimacy Audit

Not applicable: this phase installs no external packages (D-01 pure stdlib-only; SPEC out-of-scope locks new tools/routes). No registry verification required.

## Current Implementation (verified at HEAD 2026-12-11)

All anchors below were read directly this session on branch `gsd/phase-13-wake-classification`. [VERIFIED: git branch --show-current → `gsd/phase-13-wake-classification`, shell 2026-12-11]

### The two duplicated predicates (the WAKE-13 bug shape)

`plugin/watcher.py:873-878` — verbatim:

```python
def _session_done(session):
    """Done = time.idle set after time.busy (same rule as tools._api_session_status)."""
    if not isinstance(session, dict):
        return False
    t = session.get("time") if isinstance(session.get("time"), dict) else {}
    return bool(t.get("idle") and t.get("busy", 0) > t.get("created", 0))
```

[VERIFIED: plugin/watcher.py:873-878, read 2026-12-11]

`plugin/tools.py:915-928` — verbatim:

```python
def _api_session_status(session: dict | None) -> str:
    """Map an api-mode session payload to done|blocked|working|unknown.

    Done = ``time.idle`` set after ``time.busy`` (verified live 2026-12-06:
    a session that never ran has neither; a running one has ``busy``
    without ``idle``; finished adds ``idle``). A pending ask-user form
    means blocked. ``outcome`` is informational only.
    """
    if not isinstance(session, dict):
        return "unknown"
    t = session.get("time") if isinstance(session.get("time"), dict) else {}
    if t.get("idle") and t.get("busy", 0) > t.get("created", 0):
        return "done"
    return "working"
```

[VERIFIED: plugin/tools.py:915-928, read 2026-12-11]

Both compare `busy > created` — a truthy `time.idle` alone classifies `done` when busy postdates created. The docstring of `_session_done` explicitly advertises the duplication ("same rule as tools._api_session_status") — the two sites were kept in sync by hand and diverged from the WAKE-10 promise ("idle must be newer than `time.busy`", SPEC :15). Note the `_api_session_status` docstring already SAYS "idle set after busy" while the code tests `busy > created` — a spec/code divergence inside one function (SPEC :15 calls this out as "a spec/code divergence, not new scope").

**Consumer impact of the predicate change (tools.py side):** `_api_session_status` is consumed by the `launch_session` api-mode polling loop — `plugin/tools.py:1669-1689` polls `agent_status = _api_session_status(sess)` until `"done"` (break) or a pending form (blocked). WAKE-13 therefore changes `launch_session` api-mode behavior: a re-prompted session is no longer judged done from a stale idle. This is the intended fix, but the planner must check existing launch tests stay green (see §Common Pitfalls 5 — `tests/test_launch_session.py:985-1061` exercises this path; its fixtures use `{"created": 100, "busy": 200}` then `{"created": 100, "busy": 200, "idle": 300}` → idle 300 > busy 200 → done under BOTH predicates, so no conflict found; [VERIFIED: tests/test_launch_session.py:985-986,1061, read 2026-12-11] — the full launch suite passed in the 286-floor run this session).

### Done-emission site inventory (critical for WAKE-12 placement)

Four places emit a `done` result from the watcher:

1. **Arm-time `already in target state`** — `plugin/watcher.py:2182-2186`, verbatim:

```python
        matched, form_confirmed = _check_api(client, session_id, until, session=initial)
        if matched == "done":
            return 0, _arc_result(_mk_result("done", "done", "already in target state",
                                             outcome=_match_outcome(initial, matched),
                                             form_confirmed=form_confirmed), arc)
```

   plus the blocked sibling at :2200-2203 (`elif matched: return 0, _arc_result(_mk_result(matched, matched, "already in target state", ...))`). D-03 locked site #1. [VERIFIED: plugin/watcher.py:2182-2203, read 2026-12-11]

2. **In-stream `DONE_EVENTS` branch** — `plugin/watcher.py:2018-2027`, verbatim:

```python
            if etype in DONE_EVENTS and ("done" in until or loop_through_blocked):
                _advance_cursor(cursor, ev)
                write_cursor(watch_id, cursor)
                if tree_state is not None:
                    tree_state["fired_session_id"] = ev_sid
                _res = _mk_result("done", "done", f"event {etype}",
                                  fired_event=etype,
                                  outcome=etype.rsplit(".", 1)[-1])
                _attach_perm_gate(_res, perm_state)
                return 0, _arc_result(_res, arc)
```

   **This branch never calls `_session_done` or `_check_api`** — it trusts the SSE event and derives `outcome` from the event type string. D-03 anchors "event-driven done detection (`_check_api` :1379 → `_session_done` :873)" but this is the PRIMARY event-driven done path. See §Open Questions 1. [VERIFIED: plugin/watcher.py:2018-2027, read 2026-12-11]

3. **SSE-close fallback** — `plugin/watcher.py:2310-2311`: `sess = _session_payload(client, session_id)` → `matched, form_confirmed = _check_api(client, session_id, until, session=sess)` (detail "api check after SSE close"). [VERIFIED: plugin/watcher.py:2310-2311 via grep + compressed session reads]

4. **SSE-error fallback** — `plugin/watcher.py:2365-2366`: same shape (detail "api check after SSE error"). [VERIFIED: plugin/watcher.py:2365-2366 via grep + compressed session reads]

`_check_api` (watcher.py:1379-1402) evaluates the BLOCKED branch FIRST (a pending form outranks the idle marker), then done via `session_done = _session_done(session)` (line 1393) when `"done" in until`. It fetches `_session_payload` only when `session is None` — all four call sites above pass a session or rely on the fetch. [VERIFIED: plugin/watcher.py:1379-1402 via grep (1392-1393) + compressed session reads]

`_session_payload(client, session_id)` (watcher.py:862-870) validates the id via `_validate_session_id_generic`, does `GET /session/{id}`, unwraps `payload.get("data", payload)`, returns the session dict or None. [VERIFIED: plugin/watcher.py:862-870, read 2026-12-11]

`_mk_result(status, matched, detail, fired_event=None, outcome=None, form_confirmed=None)` builds the six contract keys (status, matched, session_id... — actually detail/fired_event/outcome/form_confirmed plus status/matched); `_match_outcome` (watcher.py:952-957) returns the outcome only when it is in `("succeeded", "failed", "interrupted")`. [VERIFIED: plugin/watcher.py:849-859,952-957 via compressed session reads]

### WAKE-10 building blocks (consumed, not rebuilt — AC4)

- `resolve_tree(sessions, root, now_ms=None, max_age_ms=TREE_MAX_AGE_MS)` (watcher.py:609-668): PURE function — no client/filesystem/clock when `now_ms` is passed. Accepts a `GET /session` payload dict (reads `["data"]`) or a bare list. BFS capped at `TREE_MAX_LEVELS = 12` generations, root excluded (E-19 role-split), `seen` consulted before frontier extension (cycle-safe), 24h freshness via `time.updated` (`TREE_MAX_AGE_MS = 24 * 3600 * 1000`; missing value treated as fresh), missing `parentID` tolerated, every id validated by `_validate_session_id_generic` (`^[A-Za-z0-9_-]+$` — error string or None). Returns a SET of descendant ids. [VERIFIED: plugin/watcher.py:95-96 (constants, read 2026-12-11), :609-668 via compressed session reads]
- `_resolve_tree_members(client, root)` (watcher.py:765-778) → `(members, coverage, sessions)`; coverage is exactly `"full"` (last scan parsed; zero descendants is legitimate) or `"degraded"` (scan failed). [VERIFIED: compressed session reads of :765-778]
- `_refresh_tree_members(watched, tree_state, client)` (watcher.py:781-821): REPLACES the descendant portion (root always kept), keeps previous members on degraded, stamps `arm_high_water` exactly once per arm. [VERIFIED: compressed session reads of :781-821]
- `_attach_tree(result, tree_state)` (watcher.py:824-846): no-op when `tree_state is None`; else sets `result["tree"]` to the object with keys `root`, `resolved` (an INT count, not ids), `coverage`, `fired_session_id`, `sweep`. Attached inside `_build_payload` AFTER the ten contractual keys; rides on every exit including cancelled. `_EMPTY_SWEEP = {"checked": 0, "forms": 0, "permissions": 0, "coverage": "degraded", "hit": None}`. The exact attached shape is pinned verbatim by an existing test:

```python
    assert payload["tree"] == {"root": "ses_root", "resolved": 0,
                               "coverage": "degraded", "fired_session_id": "ses_root",
                               "sweep": _clear_sweep(1)}
```

  [VERIFIED: tests/test_tree_watch.py:306-308, read 2026-12-11; watcher.py:824-846 via compressed session reads]

**Important:** `tree.resolved` is a count. Active child IDS/AGENTS do not ride anywhere today — D-04 requires them to ride "inside the existing `tree` member" as a new ADDITIVE subfield (field name = planner discretion). Session rows carry an `agent` field (fixture shape: `{"id": "ses_1", "agent": "a", "model": {...}, "time": {"created": 1, "updated": 2}, "outcome": "succeeded"}`), so "active child ids/agents" is available from the same `GET /session` scan. [VERIFIED: tests/test_list_sessions.py:28, read 2026-12-11; tree.resolved count shape per tests/test_tree_watch.py:284-285,306-308, read 2026-12-11]

### Payload contract (`_build_payload`, WAKE-06)

`_build_payload(result, session_id, until)` (watcher.py:2413-2526) emits, in order: the ten essentials-first keys `status`, `matched`, `session_id`, `rearm`, `fired_event`, `outcome`, `form_confirmed`, `until`, `detail` (via `_safe_line`), `next_action`; then conditional additive tails: loop enrichment (`loop_through_blocked`/`last_status`/`blocked_reached`), `stale` object, `tree` object, GATE-01 tail (`gate`/`auto_answered`/`permission_id`), then `catchup`/`catchup_reason`. `main()` prints `json.dumps(payload, separators=(",", ":"))` — compact separators keep every wake inside the 09-04/WAKE-06 1000-char concise-mode budget (watcher.py:2568-2575 comment: the escalation path was already 966 chars before the catchup tail). [VERIFIED: plugin/watcher.py:2413-2526,2568-2575 via compressed session reads + grep this session]

`_safe_line(value, limit=300)` (watcher.py:600-606): str-coerce, `\r`/`\n` → space, truncate — the single-line-safe precedent for enrichment text (but SPEC bounds enrichment at ≤600 code points, not 300 — D-05). [VERIFIED: watcher.py:600-606 via compressed session reads; 600 bound [VERIFIED: 13-SPEC.md:87]]

`_REARM_BY_STATUS` and `_NEXT_ACTION_BY_STATUS` (watcher.py:191-220) — verbatim entries relevant here:

```python
_REARM_BY_STATUS = {
    "done": "drop",
    "blocked": "re-arm-fresh",
    ...
}

_NEXT_ACTION_BY_STATUS = {
    "done": "Do not re-arm; read the session outcome (list_sessions / session messages).",
    ...
}
```

[VERIFIED: plugin/watcher.py:191-220, read 2026-12-11] These are plugin-authored constants only (T-9-02: "server-derived text must never be interpolated into these" — watcher.py:202-203 comment, read 2026-12-11). The parent-supervising wake needs a NEW plugin-authored constant forbidding re-prompt + re-arm (D-04). The `stale` precedent (10-05 D-08) shows an additive status on exit 2 with its own constant entries — the nearest representation precedent for D-04. [VERIFIED: plugin/watcher.py:197-199,213-219, read 2026-12-11; 10-05 D-08 [VERIFIED: 13-CONTEXT.md:50]]

### Message-route helpers (enrichment source, tools.py)

`_extract_final_text(messages)` (tools.py:1507-1530): iterates `reversed(messages)`, requires `msg.get("type") == "assistant"` AND truthy `msg.get("finish")`, collects `content[]` parts with `type == "text"` and non-empty text, strips each part, joins with `"\n"`, returns None if none found. [VERIFIED: tools.py:1507-1530 via compressed session reads; behavior pinned verbatim by existing tests — see below]

Existing tests pin this helper's CURRENT semantics for the oneshot use case — `tests/test_launch_session.py:693-708` (`test_extract_final_text_variants`), verbatim highlights:

```python
def test_extract_final_text_variants():
    assert tools._extract_final_text(_fake_messages("hello")) == "hello"
    assert tools._extract_final_text(_fake_messages("a", "b")) == "a\nb"
    ...
    # unfinished assistant message (still generating) → no result yet
    assert tools._extract_final_text(
        [{"type": "assistant", "finish": None,
          "content": [{"type": "text", "text": "partial"}]}]) is None
```

[VERIFIED: tests/test_launch_session.py:693-708, read 2026-12-11] The fake message shape is `{"type": "assistant", "finish": "stop", "content": [{"type": "text", "text": t}]}` (tests/test_launch_session.py:688-690, read 2026-12-11) — note it carries NO `id` field.

`_last_assistant_text(session_id)` (tools.py:1533-1548): `_validate_generic_id(session_id, "session_id")` (generic guard `^[A-Za-z0-9_-]+$`, NOT the strict `ses_` rule), raises ValueError on invalid, `GET /session/{session_id}/message` via `_client.build_client()`, unwraps `payload.get("data", [])`, returns `_extract_final_text(items)`. It does NOT pass `?order=desc` — ROADMAP SC2 pins `GET /session/{id}/message?order=desc`, and the locked route fact is that the route returns a flat NEWEST-FIRST `data` array, while the helper iterates `reversed()` assuming oldest-first. [VERIFIED: tools.py:1533-1548 via compressed session reads; SC2 [VERIFIED: 13-CONTEXT.md:102 "SC2 pins `GET /session/{id}/message?order=desc`"]; route shape [CITED: 13-SPEC.md:18 — locked Context7/live-probe fact, cite-don't-re-verify per session constraint]]

Id-validation precedent: `_GENERIC_ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")` and `_validate_generic_id(value, name)` at tools.py:33,51-55 (verbatim: `"""Generic safe-segment guard for internal ids (no path steering chars)."""`) — any new path interpolation (the `/message` GET) must validate first (T-10-17 pattern). [VERIFIED: plugin/tools.py:32-55, read 2026-12-11]

### Shared-module import precedent (D-01)

`plugin/watcher.py:54-57` — verbatim:

```python
try:
    from . import client as _client
except ImportError:  # direct import / script run
    import client as _client
```

`plugin/tools.py:15-20` — verbatim:

```python
try:
    from . import client as _client
    from . import config as _config
except ImportError:
    import client as _client
    import config as _config
```

[VERIFIED: plugin/watcher.py:54-57, plugin/tools.py:15-20, read 2026-12-11] `plugin/client.py` itself (29 lines, read in full 2026-12-11) is the precedent module: pure-ish factory (`build_client(port, timeout)`), runtime service.json auth via `_config.resolve_service` (FOUND-02: password never hardcoded), package-or-script import fallback at :12-15. A new `plugin/session_state.py` follows the same shape — and the predicate itself needs NO client at all (D-01: "pure over the session dict fields both call sites already hold"). [VERIFIED: plugin/client.py:1-29, read 2026-12-11]

### Test infrastructure (offline harness)

- `tests/conftest.py` (38 lines, read in full 2026-12-11): inserts the REPO plugin dir at `sys.path[0]` (repo-first, installed copy is only a deployment fallback) — so tests import `watcher`, `tools`, `client` as TOP-LEVEL modules. A new `plugin/session_state.py` is equally importable as `session_state` in tests and via the package-or-script fallback in plugin code. Fixtures: `fixture_service` (tmp service.json), `watches_dir` (isolates `watcher.WATCHES_DIR` via monkeypatch — the fixture body imports watcher lazily; WATCHES_DIR must stay a module global read at call time).
- `pytest.ini`: markers `smoke` (live, opt-in via `HERMES_REAL_SMOKE=1`) and `live` (opt-in). Offline suite is the default gate. [VERIFIED: pytest.ini, read 2026-12-11]
- `_mock_watcher(monkeypatch, ...)` (tests/test_watcher.py:286-326) patches `watcher._client.build_client` with `_FakeWatcherClient` (class at :83) and returns the fake — the standard offline end-to-end pattern: arm via `tools.watch_session({...})`, run `watcher.main(argv[3:])`, capture stdout with `capsys`, assert exactly one JSON line. Representative usage: tests/test_tree_watch.py:260-287. [VERIFIED: tests/test_watcher.py:286-326,360-389, tests/test_tree_watch.py:260-287, read 2026-12-11]
- **GAP — no `/message` route in the fake:** `_FakeWatcherClient.get` (tests/test_watcher.py:183-238) branches on exact `/session`, permission paths, `/permission/request`, `path.endswith("/permission")`, `path.endswith("/form")`, then falls through to `return _FakeResp(payload={"data": self.session})` for ANY other path — including `/session/{id}/message`. An enrichment test without a fake extension would silently receive the SESSION payload as messages. The fake's get() has an explicit ordering discipline (comments at :184-185, :194-199, :213-215: "EXACT /session first", "checked first so the request tail is never swallowed", "/permission BEFORE /form") — a new `/message` branch must be an exact-suffix match placed BEFORE the generic `/session/<id>` fallback. [VERIFIED: tests/test_watcher.py:183-238, read 2026-12-11]
- Pure-function test pattern for `resolve_tree`: synthetic session dicts + `run_resolver(payload, root)` helper (tests/test_tree_watch.py:141-209) — the model for unit-testing the new predicate and active-child classifier with zero I/O. [VERIFIED: tests/test_tree_watch.py:141-209 via grep + read of adjacent code, 2026-12-11]
- Suite floor re-verified: `python3 -m pytest -q` → **286 passed, 16 skipped in 27.24s** (302 collected) at HEAD this session. [VERIFIED: shell run 2026-12-11]
- `.gsd/` does NOT exist in this worktree yet (the 10-05/10-07/10-09/10-11 evidence dirs live in the main worktree `../hermes-opencode-bridge/.gsd/tdd-evidence/`). The executor creates `.gsd/tdd-evidence/13-NN/` per D-07. [VERIFIED: `ls -d .gsd` → "NO .gsd dir", shell 2026-12-11; main-worktree listing via shell 2026-12-11]

### Documentation targets (AC8/D-09)

- `plugin/README.md` (281 lines): "### Arm-time behavior" section at :161-162 — verbatim: "`watch_session` checks the session's CURRENT state before it subscribes. If the session is **already done** or **already blocked** (a pending form), the waiter exits **0 immediately** with `detail: \"already in target state\"` — it never waits for a transition that already happened (issue #5). An already-done session wakes `done` with `rearm: \"drop\"`; an already-blocked session wakes `blocked` with `rearm: \"re-arm-fresh\"` and `form_confirmed: true`." This paragraph MUST be updated for the parent-supervising classification. [VERIFIED: plugin/README.md:161-162, read 2026-12-11]
- `plugin/COVERAGE.md` (39 lines, read in full 2026-12-11): the message-route row already exists — line 15: `| session messages (`GET /session/{id}/message`) | INTEGRATE | |` (reason column EMPTY). The children row is line 30: `| children resolution (`GET /session/{id}/children` and variants) | OPT-OUT | NEGATIVE probe 2026-12-08 — no such route exists; descendants come from the `GET /api/session` parentID scan, which IS the mechanism (not a degradation) |`. AC8 requires confirming/updating the message-route row (D-09: "confirm/add the message-route row") — the reason column should record the enrichment use. The route-verification rule (:37) applies: every row was probed live 2026-12-08. [VERIFIED: plugin/COVERAGE.md:15,30,37, read 2026-12-11]
- Pilot skill: `/root/.hermes/profiles/gsd-pm/skills/gsd/gsd-opencode-pilot/SKILL.md` exists (SKILL.md + references/ + scripts/); its wake-handling guidance at :61 already contains the related concept — verbatim fragment: "...its API `outcome: succeeded` with stale `idle > busy` is normal post-delegation state, not completion. Arm on that child, not on the root; a `watch_session` armed on the settled root can fire `already in target state` / `rearm: drop` and must not be blindly re-armed." The AC8 update adds the parent-supervising wake contract here. OUTSIDE the repo — deliverable but not a repo commit (D-09). [VERIFIED: /root/.hermes/profiles/gsd-pm/skills/gsd/gsd-opencode-pilot/SKILL.md:61 via grep + ls, shell 2026-12-11]
- `.planning/REQUIREMENTS.md`: WAKE-12/13 rows (:53-54, quoted in §Phase Requirements) + traceability rows (:118-119, "Pending" → delivered). [VERIFIED: read 2026-12-11]

### Live-evidence anchors (cited from locked sources — do NOT re-verify)

- Gitea #9: parent `ses_d9b7de127ffe2GICP0EX1srqoI` (`outcome: succeeded`, `time.idle: 1796997010723`) with 12 descendants by `parentID`; active child `ses_d9aa1c98dffeaS1hIZbNndM7MP` (gsd-nyquist-auditor; NO `outcome`, NO `time.idle`, `time.busy: 1796997006826`, `time.updated: 1796997882224` strictly after parent idle). [CITED: 13-SPEC.md:16, :161 — Gitea issue #9, locked evidence]
- Gitea #5 comment 4517: re-prompt of `ses_d9c478930fferlvGz4xwifMnRi` → two false `already in target state` wakes from a stale pre-re-prompt `idle`. [CITED: 13-SPEC.md:15, :162 — locked evidence]
- AC2 live sample: `parent_last_message` starting with `**Nyquist auditor en cours**`. [CITED: 13-SPEC.md:96, :163 — locked]
- Locked API facts (Context7 `/anomalyco/opencode` + live probes): message route returns flat newest-first `data` with `content[]` parts (not `parts`), assistant entries carry `parentID`, supports `order=desc` + `type` filter + opaque cursor; `/session/{id}/children` returns HTTP 404 on the installed service (never call); `GET /session/status` returns 400 here. [CITED: 13-SPEC.md:18 — cite, do NOT re-verify per session constraint]

## Architecture Patterns

### System Architecture Diagram (post-phase data flow)

```
watch_session tool (tools.py) ──arms──> watcher process (watcher.py, wake = exit)
                                              │
        arm-time: GET /session/{id} ──> _session_payload
                                              │
                          session_state.is_terminal(session)   ◄── WAKE-13 shared predicate
                          (pure: time.idle > time.busy strict + outcome where available)
                                              │
                    done? ──no──> subscribe SSE (DONE/BLOCKED/RESOLUTION/TREE_REFRESH events)
                                              │ yes
                    WAKE-10 resolution: _resolve_tree_members → resolve_tree (GET /session parentID scan)
                                              │
                    active children? (busy set, no idle, no outcome, updated > parent idle)
                       │ no (0)                 │ yes (≥1)
                       ▼                        ▼
              plain done payload        parent-supervising additive signal
              (byte-for-byte AC3)       (tree children + next_action constant
                       │                        │
                       └──── enrichment (only on parent-supervising wake, best-effort):
                             GET /session/{id}/message?order=desc → newest assistant
                             type:text parts → ≤600 code points, CR/LF stripped
                             failure ⇒ omit fields, same exit code (AC5/D-06)
                                              │
                                              ▼
                       _build_payload: 10 essentials keys + additive tail (tree last)
                       main(): json.dumps(separators=(",",":")) — ONE line, ≤1000-char budget
```

Entry points: tool call (arm) and SSE event stream. Decision points: terminal predicate → done?; active-child count → classification; enrichment success → fields present/omitted. External boundaries: OpenCode serve REST/SSE (existing routes only), herdr (untouched), gateway notify (untouched). No new process, no second wake surface (D-08/AC7).

### Pattern 1: Pure shared predicate module (D-01)

**What:** `plugin/session_state.py` (name = planner discretion within D-01) exposing pure stdlib functions over session dicts — no client, no routes, no clock reads except an optional injected `now_ms`-style parameter if the active-child classifier lives there (planner discretion). Both `_session_done` (watcher.py:873) and `_api_session_status` (tools.py:915) delegate to it. Import via the established package-or-script fallback (watcher.py:54-57 shape, quoted above).

**When to use:** always — this is the locked shape. WAKE-13 forbids divergent fixes (SPEC :88: "Predicate unity: `_session_done` and `_api_session_status` must share the same terminal predicate — WAKE-13 forbids divergent fixes" [VERIFIED: 13-SPEC.md:88]).

**Semantics (SPEC-locked W13-1, verbatim):** "Both `plugin/watcher.py::_session_done` and `plugin/tools.py::_api_session_status` require `time.idle > time.busy` (strict inequality) and a terminal `outcome` where available; `idle == busy` exactly, or an `idle` that predates the latest `busy`, is never `done`; a session that never ran (neither timestamp) is never `done`." [VERIFIED: 13-SPEC.md:103]

Edge semantics the planner must encode (from W13-1 + SPEC :46): `idle == busy` → NOT done; `idle < busy` (idle predates latest busy) → NOT done; neither timestamp (never ran) → NOT done; `outcome` present and terminal → corroborates done "where available" (the outcome requirement is "where available" — a session with idle > busy but no outcome field is still done; the SPEC does not make outcome mandatory — do not over-tighten beyond the verbatim clause).

**Example skeleton** (invented identifiers marked [ASSUMED] — planner discretion per D-01/agent-discretion list):

```python
# plugin/session_state.py — shape follows the client.py precedent [VERIFIED: plugin/client.py:12-15]
"""Unified terminal predicate (WAKE-13/D-01). Pure stdlib, no client."""

TERMINAL_OUTCOMES = ("succeeded", "failed", "interrupted")  # mirrors _match_outcome's allowed set [VERIFIED: watcher.py:952-957 via compressed session reads]

def is_terminal(session):  # [ASSUMED] function name — planner discretion
    # strict idle > busy; never-ran (neither) never done; outcome where available
    ...
```

### Pattern 2: Parent-supervising classification consuming WAKE-10 (D-03/D-04)

**What:** Before emitting plain `done` at the locked sites, evaluate the watched session tree for active children. Active child predicate (SPEC R1, verbatim): "Active child := descendant row with `parentID` in the tree, `time.busy` set, no `time.idle`, no `outcome`, corroborated by `time.updated` strictly after the parent's `time.idle`." [VERIFIED: 13-SPEC.md:26] AC1 adds: "A descendant with a terminal `outcome` is never active regardless of its timestamps; `time.updated` equal to (not strictly after) the parent idle does not corroborate — the busy/no-idle/no-outcome predicate governs." [VERIFIED: 13-SPEC.md:95]

**When to use:** whenever a `done` classification is about to be emitted (arm-time :2183, plus the event-driven sites per §Done-emission site inventory — see Open Questions 1). When count ≥ 1: additive parent-supervising signal — active child ids/agents inside the existing `tree` member (new additive subfield; name = planner discretion) + a new plugin-authored `next_action` constant explicitly forbidding re-prompting the parent and forbidding re-arming the same parent (D-04). When count == 0: byte-for-byte pre-change `done` payload (AC3) — no new fields, `outcome` preserved.

**Precedent for the representation decision (D-04):** `stale` joined as an additive status on exit 2 (10-05 D-08) [VERIFIED: 13-CONTEXT.md:50]; the constants pattern (`_REARM_BY_STATUS`/`_NEXT_ACTION_BY_STATUS` entries, watcher.py:191-220 quoted above) shows how a new status value ships with plugin-authored guidance. The planner chooses: new additive status value vs additive flag under `done`, exit within {0,2,3} — bounded by AC1/AC3/AC6, no new exit code, no tool-count change.

**Zero-POST guarantee:** the parent-supervising path performs GETs only (session scan + message enrichment); AF-7 lock + SPEC prohibition row: "MUST NOT auto-answer a form, re-prompt, or auto-answer the parent in the parent-supervising path ... zero POSTs expected" [VERIFIED: 13-SPEC.md:134].

### Pattern 3: Enrichment with SPEC bounds and graceful omission (D-05/D-06)

**What:** `parent_last_message` + `parent_last_message_id` on the parent-supervising wake. Bounds (SPEC, verbatim): "verbatim text of the newest assistant entry's `type:text` parts on `GET /session/{id}/message` (newest-first `data`; skip synthetic `type: idle` entries and `type: reasoning` parts), newlines stripped, capped at ≤ 600 characters" and "≤ 600 characters, CR/LF stripped (single-line-safe), verbatim from the newest assistant `type:text` parts; omission (never fabrication) on any failure." [VERIFIED: 13-SPEC.md:31, :87]

**Reconciliation the planner MUST perform (D-05 caveat, verbatim):** "the existing helper requires truthy `finish`, joins text parts with `\"\\n\"`, and iterates `reversed(messages)` — reconcile its selection/order against the locked newest-first route shape and the SPEC's newest-assistant rule (SPEC governs); raw newlines must never ride into single-line JSON." [VERIFIED: 13-CONTEXT.md:53]

Concretely, against the locked route shape (newest-first `data` [CITED: 13-SPEC.md:18]):
- The existing `reversed()` iteration assumes oldest-first; on a newest-first array it scans oldest-first — WRONG for "newest assistant". SPEC governs: take the NEWEST assistant entry with text parts (first qualifying entry in the newest-first array), skipping synthetic `type: idle` entries and `type: reasoning` parts.
- The `finish`-truthy requirement is NOT in the SPEC selection rule — the SPEC says "newest assistant entry's `type:text` parts"; whether to keep the finish gate is a planner reconciliation decision (SPEC governs; the existing helper's finish requirement is pinned by `test_extract_final_text_variants` for the ONESHOT use case — do not change `_extract_final_text` itself, those tests are part of the 286 floor).
- The `"\n"` join must not ride into the payload: CR/LF stripped (AC2: "no raw newline (CR/LF stripped)"), ≤600 code points.
- ROADMAP SC2 pins `?order=desc` on the request [VERIFIED: 13-CONTEXT.md:102] — the existing `_last_assistant_text` does not pass it; the new path should (explicit order beats relying on the default, and makes the newest-first assumption testable).

**Reachability:** the wake is built in watcher.py; D-05: "the helper must be reachable from the watcher path (shared module or port — planner discretion within bounds)." [VERIFIED: 13-CONTEXT.md:53] Recommendation from the testability analysis: a watcher-side helper taking the EXISTING `client` parameter (watcher's `_session_payload(client, ...)` style) so the offline fake (`_mock_watcher` patches `watcher._client.build_client`) intercepts it; a tools-side helper that calls `_client.build_client()` internally also works offline because the fake patches the shared `client` module attribute — but the parameter-passing shape matches watcher conventions. [VERIFIED: tests/test_watcher.py:325 (`monkeypatch.setattr(watcher._client, "build_client", lambda **kw: fake)`), read 2026-12-11]

**Failure mode (D-06/AC5, verbatim):** "Forced failure of the `/message` call still yields a single-line parseable wake with status and tree, no `parent_last_message`, same exit code; any interruption or partial failure omits the fields — the wake is still emitted exactly once (WAKE-02)." [VERIFIED: 13-SPEC.md:99] Precedent for best-effort degradation stated, never fabricated: tree `coverage: degraded` (watcher.py `_resolve_tree_members` / COVERAGE.md :27 pattern). [VERIFIED: 13-CONTEXT.md:145]

### Pattern 4: Additive contract evolution (carried from phases 9/10)

**What:** new fields/status values extend the vocabulary without breaking consumers (`matched` alias ph9; `stale`/`cancelled` ph10; `tree` ph10). [VERIFIED: 13-CONTEXT.md:140] The additive tail rides AFTER the ten essentials-first keys, `tree` last (WAKE-06 / 10-03). New enrichment fields (`parent_last_message`, `parent_last_message_id`) are planner-named additions within the additive tail (agent discretion: "Exact additive field names beyond the SPEC-named vocabulary" — but note the SPEC itself NAMES these two fields, so their names are locked vocabulary; only the tree-children subfield name is discretion). [VERIFIED: 13-CONTEXT.md:68-73]

### Anti-Patterns to Avoid

- **Duplicating the predicate at both sites** — the bug shape WAKE-13 forbids (D-01 rejected option (a); SPEC :88 predicate-unity).
- **`tools.py` importing `watcher.py`** — CLI-surface drag (D-01 rejected option (b)).
- **Calling `/session/{id}/children`** — 404 on installed service (AC4; COVERAGE.md :30 OPT-OUT row).
- **Calling `GET /session/status`** — 400 here (D-03; per-session rows from `GET /session` carry `time`/`outcome`/`parentID`).
- **A second tree mechanism or a second wake surface** — D-03 "No second tree mechanism"; D-08/AC7 "two watches never cover the same surface".
- **Fabricating enrichment on failure** — AC5/D-06 omission only.
- **Server text steering `next_action`** — T-9-02 plugin-authored constants only (watcher.py:202-203).
- **Modifying `_extract_final_text` in place** — its semantics are pinned by floor tests (`test_extract_final_text_variants`, tests/test_launch_session.py:693-708) for the oneshot use case; the enrichment helper has DIFFERENT SPEC bounds (no finish requirement in the SPEC rule, no `"\n"` join, newest-first order) — add a new function rather than mutate the pinned one. [VERIFIED: tests/test_launch_session.py:693-708, read 2026-12-11]

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Tree/descendant resolution | A new children walk or `/session/{id}/children` call | `resolve_tree` / `_resolve_tree_members` / `_refresh_tree_members` (watcher.py:609/765/781) | SPEC R4/AC4: WAKE-10 scan IS the mechanism; children route is 404; a second mechanism contradicts D-03 [VERIFIED: 13-SPEC.md:39-42; 13-CONTEXT.md:49] |
| Terminal predicate | Two hand-kept-in-sync predicates | One pure shared module (D-01) | Divergence IS the bug shape; SPEC :88 unity constraint [VERIFIED: 13-SPEC.md:88] |
| Session-id validation before path interpolation | Inline regex per call site | `_validate_generic_id` / `_GENERIC_ID_RE` (tools.py:33,51-55) or watcher's `_validate_session_id_generic` | WR-01 defense-in-depth; T-10-17 pattern [VERIFIED: plugin/tools.py:23-55, read 2026-12-11] |
| Single-line safety of payload text | Ad-hoc string surgery | `_safe_line` precedent (watcher.py:600-606) + SPEC bounds (≤600 code points, CR/LF stripped) | WAKE-02 one-line contract; AC2 [VERIFIED: 13-SPEC.md:87] |
| Offline test client | New HTTP mocking library | Extend `_FakeWatcherClient` additively (`messages=`/`messages_exc` pass-throughs, exact-suffix `/message` branch before the generic fallback) | Established harness; D-07 floor preservation; fake has explicit path-ordering discipline [VERIFIED: tests/test_watcher.py:183-238,286-326, read 2026-12-11] |
| Graceful degradation signaling | Silent empty fields | Omission + (where a status field exists) stated degradation — tree `coverage: degraded` precedent | AC5 "omission (never fabrication)"; CONTEXT established pattern :145 [VERIFIED: 13-CONTEXT.md:145] |

**Key insight:** every mechanism this phase needs has shipped and is test-pinned (WAKE-06 payload, WAKE-10 resolution, message-route helpers, fake-client harness). The phase is assembly + one new pure predicate + one new classification — the risk is in placement (done-emission sites) and reconciliation (helper shape vs route order), not in building anything new.

## Common Pitfalls

### Pitfall 1: The in-stream DONE branch bypasses `_session_done`
**What goes wrong:** parent-supervising classification is wired only into arm-time + `_check_api` paths, but the most common event-driven done — an in-stream `session.execution.succeeded` frame — emits done directly from the event (watcher.py:2023-2025) without consulting the predicate or the tree.
**Why it happens:** D-03 anchors "event-driven done detection (`_check_api` :1379 → `_session_done` :873)", and `_check_api`'s live call sites are arm-time (:2182) and the SSE-close/error fallbacks (:2311/:2366) — the in-stream branch predates and bypasses them.
**How to avoid:** enumerate ALL four done-emission sites (§Done-emission site inventory) in the plan; decide explicitly (per SPEC R1 "before emitting plain `done`") whether the in-stream branch classifies too — recommendation: YES, it is event-driven done detection and the Gitea #9 scenario (parent's own turn ends while a child runs) fires through it. Flagged as Open Question 1 for the planner.
**Warning signs:** a test that arms with `tree: True`, feeds a `session.execution.succeeded` frame for the root while an active child exists in the session list, and gets plain `done`.

### Pitfall 2: The offline fake silently serves the session payload for `/message`
**What goes wrong:** an enrichment test forgets to extend `_FakeWatcherClient`; `GET /session/{id}/message` falls through to `return _FakeResp(payload={"data": self.session})` (tests/test_watcher.py:236-238) and the "messages" are actually session-dict-shaped — tests pass/fail for the wrong reason, or the AC5 forced-failure test never exercises the real failure path.
**How to avoid:** Wave 0 task: add a `/message` branch to the fake — exact suffix match (`path.endswith("/message")`) placed BEFORE the generic `/session/<id>` fallback, following the fake's documented ordering discipline (:184-185, :194-199, :213-215); add `messages=`/`messages_exc` pass-throughs to `_mock_watcher` (additive — allowed by D-07).
**Warning signs:** enrichment assertions comparing against session dicts; `messages_exc` raising but the wake unaffected (branch never reached).

### Pitfall 3: `reversed()` on a newest-first array scans oldest-first
**What goes wrong:** the enrichment helper ports `_extract_final_text`'s `reversed()` iteration; against the locked newest-first `data` shape it selects the OLDEST assistant text — wrong per SPEC ("newest assistant entry's `type:text` parts").
**How to avoid:** SPEC governs (D-05 caveat): iterate the newest-first array front-to-back, take the first qualifying assistant entry (skip synthetic `type: idle` entries, skip `type: reasoning` parts); pass `?order=desc` explicitly (ROADMAP SC2) so the order assumption is pinned in the request, not the default.
**Warning signs:** AC2 live sample mismatch (`parent_last_message` must start with `**Nyquist auditor en cours**` — the NEWEST text); unit test with a two-message newest-first fixture selecting the wrong one.

### Pitfall 4: Payload budget blowout on the parent-supervising wake
**What goes wrong:** the concise-mode budget is 1000 chars and the escalation path was already 966 chars before the catchup tail (watcher.py:2568-2575 comment); parent-supervising adds a `next_action` constant + tree-children subfield + up to 600 code points of `parent_last_message` + `parent_last_message_id`.
**How to avoid:** the planner must add a size-budget test for the parent-supervising wake (single line, ≤1000 chars under `concise`, mirroring the WAKE-09 budget discipline); keep the 600-code-point cap honest (code points, per AC2); remember `detail` goes through `_safe_line` (300 limit) but enrichment fields are NOT `_safe_line`-bounded at 300 — they have their own 600 bound (D-05); compact separators already in place.
**Warning signs:** `len(line) > 1000` in a parent-supervising offline test with a realistic 12-descendant tree and a 600-char message.

### Pitfall 5: Floor tests that encode the OLD predicate semantics
**What goes wrong:** changing `_session_done`/`_api_session_status` breaks an existing test that was written against `busy > created`.
**Audit result (this session):** grepped all tests for `_session_done|_api_session_status|"created"` — the fixtures found are compatible with the new predicate: `{"created": 1, "busy": 2, "idle": 3}` (idle 3 > busy 2 → done under BOTH; tests/test_watcher.py:577,1010,2054,2087), `{"created": 1}` only (never done under BOTH; :604,630,909,944), `{"created": 100, "busy": 200}` → `{"created": 100, "busy": 200, "idle": 300}` (idle 300 > busy 200 → done under BOTH; tests/test_launch_session.py:985-986), and `ses_stale` in the GC test has `busy: old-500, idle: old` (idle > busy → done under BOTH; tests/test_launch_session.py:673). The full suite passed 286/16 at HEAD with the current predicates, and no fixture found pins `idle == busy` or `idle < busy` as done.
**How to avoid:** still run the full suite after the predicate swap (the 27s runtime makes this cheap); if any test DOES encode the old semantics, updating its expectation to the SPEC-locked behavior is a legitimate code change (NOT a floor deletion/xfail/skip — D-07 forbids reaching the floor by removing tests, not by fixing tests that encoded the bug), but the plan should record any such edit explicitly.
**Warning signs:** a RED that is an existing test's done/working expectation flipping.

### Pitfall 6: Byte-compat drift at zero active children (AC3)
**What goes wrong:** the classification hook adds a field (or reorders/renames one) on the plain-done path — e.g. an always-present `active_children: []` key, or enrichment attempted unconditionally.
**How to avoid:** AC3 is a mechanical golden test: build the pre-change `done` payload (arm-time already-in-target-state, event-driven, and SSE-fallback shapes), assert byte-for-byte equality with the new code's output when zero active children. Write the golden test FIRST (RED→GREEN per D-07) so the boundary is pinned before the feature lands. Guard every new field on `count >= 1`.
**Warning signs:** any diff on a zero-child done payload; `tree` member gaining subfields unconditionally.

### Pitfall 7: Duplicate wake with `--tree` armed (AC7/10-D)
**What goes wrong:** parent-supervising detection spins up a second watch surface or a second process when a `--tree` watch is already armed.
**How to avoid:** D-08: classification extends the existing single watch path — the same `resolve_tree` resolution that already runs for `--tree` (and `session.created` refreshes via `_refresh_tree_members`) feeds the classification; no new subscription, no new process, no second wake. AC7 test: arm with `tree: True`, assert exactly one wake line (the existing `capsys` single-line assertion pattern, tests/test_tree_watch.py:278-279).
**Warning signs:** two stdout lines; a second `watch_session` command returned by the tool.

### Pitfall 8: Claiming live verification before E-30
**What goes wrong:** AC1/AC3 live samples require the installed-tree sync + `hermes gateway restart` (Phase-12/TEST-03 human item E-30); the installed tree currently differs from the repo on 4 files (watcher.py, tools.py, README.md, COVERAGE.md). [CITED: 13-SPEC.md:20; .planning/STATE.md:36 human item (1), read via grep 2026-12-11]
**How to avoid:** D-10: the OFFLINE criteria are this phase's gate; live samples are gated behind E-30 — never claim live verification before reload. The plan's verification tasks must name E-30 as the precondition and keep live AC1/AC3 samples as post-reload human items.
**Warning signs:** any "verified live" claim in phase artifacts before the gateway restart is confirmed.

## Code Examples

### Shared-module import (precedent, verbatim from watcher.py:54-57)

```python
try:
    from . import client as _client
except ImportError:  # direct import / script run
    import client as _client
```

[VERIFIED: plugin/watcher.py:54-57, read 2026-12-11] A `session_state` import follows the identical shape (package-or-script fallback); in tests, conftest's `sys.path` insert makes `import session_state` work top-level. [VERIFIED: tests/conftest.py:8-13, read 2026-12-11]

### Offline end-to-end wake test (pattern from tests/test_tree_watch.py:260-287)

```python
def test_example(monkeypatch, capsys, watches_dir):
    now = _now_ms()
    monkeypatch.setattr(tools, "_probe_session_exists", lambda sid: "inconclusive")
    armed = json.loads(tools.watch_session({"session_id": "ses_root", "tree": True,
                                            "timeout_ms": 2000}))
    fake = _mock_watcher(
        monkeypatch,
        frames=[_frame("ses_newchild", "session.created", now)],
        session=_root_session(),
        sessions_fn=lambda attempt: ([...] if attempt == 1 else [...]))
    code = watcher.main(armed["command"][3:])
    out = capsys.readouterr().out
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1, f"expected exactly one stdout line, got {lines!r}"
    payload = json.loads(lines[0])
```

[VERIFIED: tests/test_tree_watch.py:260-280 (structure), read 2026-12-11 — ellipses mark fixture-specific payloads the planner fills in]

### Fake-client `/message` branch (Wave 0 extension — proposed shape)

```python
# In _FakeWatcherClient.get, BEFORE the generic /session/<id> fallback
# (tests/test_watcher.py:183-238 ordering discipline):
if path.endswith("/message"):
    self.message_attempts += 1
    sid = _path_session_id(path)
    if sid in self.message_exc_sessions:
        raise self.message_exc_sessions[sid]
    return _FakeResp(payload={"data": self.messages_by_session.get(sid, self.messages)})
```

[ASSUMED: the exact attribute names (`message_attempts`, `messages_by_session`, `message_exc_sessions`) are invented — planner discretion; the placement/before-fallback requirement is [VERIFIED: tests/test_watcher.py:183-238, read 2026-12-11]. The message-entry shape for fixtures should mirror the locked route shape (`type`, `content[]` with `type:text` parts; live-verified shape per tools.py:1507 docstring note [CITED: 13-SPEC.md:18]) plus an `id` field for `parent_last_message_id` — see Assumptions A1.]

### New plugin-authored next_action constant (shape precedent, watcher.py:213-219)

```python
# Shape precedent (verbatim, WAKE-11 stale entry):
    "stale": ("Session has not updated for the stale threshold — it may be "
              "frozen. Inspect the session state (list_sessions / session "
              "messages / list_pending_forms) and decide whether to re-arm; "
              "never auto re-arm."),
```

[VERIFIED: plugin/watcher.py:216-219, read 2026-12-11] The parent-supervising constant is a new plugin-authored entry (T-9-02) explicitly forbidding re-prompt + re-arm (D-04/AC1); its exact wording is planner discretion within that bound. [ASSUMED: exact new constant text]

## State of the Art

Not applicable — this phase is an internal correctness fix within an established plugin architecture; no ecosystem migration or deprecated-API question arises. The only "old vs current" shift is the predicate itself (`idle && busy > created` → strict `idle > busy` + terminal outcome where available), which is SPEC-locked, not a research finding. [VERIFIED: 13-SPEC.md:44-46,103]

**Deprecated/outdated:** the `busy > created` comparison is the deprecated shape (it encoded the WAKE-13 bug); nothing else in the stack changes.

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | The real `/session/{id}/message` entries carry an `id` field usable as `parent_last_message_id` (the locked route fact names `type`/`content[]`/`parentID` but not `id`; the oneshot fake at tests/test_launch_session.py:688-690 has no `id`) | Pattern 3, Pitfall 2 | `parent_last_message_id` cannot be populated from the route → field omitted per AC5 (graceful) but AC2's "plus `parent_last_message_id`" clause fails live. Verify against the live route at E-30 sample time or from the issue #9 evidence; offline tests can pin the field's presence given a fixture `id`. [ASSUMED] |
| A2 | The parent-supervising wake fits the 1000-char concise budget with enrichment + tree-children subfield + new next_action constant | Pitfall 4 | Budget test fails; planner may need to trim the constant or cap children list representation. Mitigated by a dedicated size-budget test in Wave 2. [ASSUMED] |
| A3 | The in-stream `DONE_EVENTS` branch (watcher.py:2018-2027) is within SPEC R1's "event-driven done detection" scope for parent-supervising classification | Pitfall 1, Open Questions 1 | If out of scope, the Gitea #9 scenario (parent turn ends in-stream while child runs) still wakes plain done — AC1's live sample would fail. Recommendation in this research: in scope. [ASSUMED — planner confirms against SPEC R1 wording; not a CONTEXT-locked decision either way] |
| A4 | No existing floor test pins the OLD predicate as done (grep audit found none; full suite green at HEAD with current code) | Pitfall 5 | If a hidden fixture encodes old semantics, a floor test flips RED after the swap — handled by updating the expectation (legitimate) not by deletion (D-07). Audit was grep-based + suite run, not exhaustive per-fixture. [ASSUMED] |
| A5 | `_check_api`'s blocked-first precedence (watcher.py:1379-1402) means a parent with BOTH a pending form and active children wakes `blocked`, not parent-supervising | Pattern 2 | SPEC does not address this intersection; blocked-first is the shipped precedence and SPEC R1 only speaks "before emitting plain `done`". If the planner wants parent-supervising to outrank blocked, that would contradict `_check_api`'s existing order — do not change it this phase. [ASSUMED] |

## Open Questions

1. **Does parent-supervising classification cover the in-stream DONE branch?**
   - What we know: D-03 locks two sites (arm-time :2184/:2201, and "event-driven done detection (`_check_api` :1379 → `_session_done` :873)"). `_check_api`'s live call sites are arm-time + SSE-close (:2311) + SSE-error (:2366). The in-stream `DONE_EVENTS` branch (:2018-2027) emits done WITHOUT consulting `_session_done` — it is the primary event-driven done path. SPEC R1 says classification happens "before emitting plain `done` — at both arm-time and event-driven done detection".
   - What's unclear: whether D-03's anchor list intentionally excludes the in-stream branch or merely names where `_session_done` lives.
   - Recommendation: treat the in-stream branch as IN SCOPE (it is event-driven done detection; the Gitea #9 corruption scenario fires through it when the parent's turn ends while a child runs), and record the interpretation in the plan. This does not re-decide a locked decision — D-03 does not forbid classification at other done-emission sites, and SPEC R1's wording covers it. If the planner reads it otherwise, AC1's live sample (arm-time) still passes, but the event-driven half of WAKE-12 would be untested live.

2. **Does the unified predicate require `outcome` to be PRESENT, or only to not CONTRADICT?**
   - What we know: W13-1 verbatim: "require `time.idle > time.busy` (strict inequality) and a terminal `outcome` where available". "Where available" implies outcome is not mandatory — a session with idle > busy and no outcome field (e.g. never completed a tool-call turn but went idle) should still be done. The issue #9 parent HAS `outcome: succeeded` and is still misclassified as plain done (the bug is the children, not the outcome).
   - What's unclear: whether "a terminal outcome where available" could be read as "outcome present AND terminal".
   - Recommendation: read as "outcome, where the field is available, must not contradict terminality" — i.e. idle > busy governs; if an outcome field exists it should be one of the terminal set (mirroring `_match_outcome`'s `("succeeded", "failed", "interrupted")`). Encode the permissive reading in the predicate unit tests (W13-1) so the planner's intent is pinned. [ASSUMED interpretation — flag to planner for confirmation against SPEC wording]

3. **Where do active child ids/agents ride inside `tree`, exactly?**
   - What we know: D-04: "active child ids/agents ride inside the existing `tree` member"; `tree` currently carries `root`/`resolved`(int count)/`coverage`/`fired_session_id`/`sweep`; field name is agent discretion. Session rows carry `agent` (tests/test_list_sessions.py:28).
   - What's unclear: subfield shape (list of `{id, agent}` objects vs parallel id/agent lists vs count-only + ids). Membership and count are contractual (AC1); order is not (SPEC edge dismissed).
   - Recommendation: planner picks the simplest additive subfield (e.g. a list of child descriptors) — bounded by the 1000-char budget (Pitfall 4); consider capping the representation if a tree has many active children (issue #9 had 12 descendants, 1 active — but no cap is specified; do NOT invent one without flagging it, since AC1 says "≥1 active child in `tree`" must be observable).

4. **Enrichment: keep or drop the `finish` gate?**
   - What we know: `_extract_final_text` requires truthy `finish` (pinned by floor tests for oneshot); SPEC's selection rule says "newest assistant entry's `type:text` parts" with no mention of `finish`; D-05 says reconcile, SPEC governs.
   - What's unclear: whether the newest assistant entry of an idle parent always carries `finish` (live sample suggests yes — AC2 expects real text).
   - Recommendation: follow SPEC literally (no finish requirement in the selection rule) for the NEW enrichment function; leave `_extract_final_text` untouched (floor-pinned). If the live AC2 sample shows the newest entry lacks `finish` and yields no text, AC5's omission path covers it gracefully.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Python | All plugin code + tests | ✓ | 3.12.3 [VERIFIED: `python3 --version`, shell 2026-12-11] | — |
| pytest | Suite floor + new tests | ✓ | installed (pytest.ini markers `smoke`/`live`); 302 collected, 286 passed/16 skipped in 27.24s [VERIFIED: shell run 2026-12-11] | — |
| OpenCode serve (live service) | Live AC1/AC3 samples ONLY | gated | — | Offline criteria are the phase gate (D-10); live samples behind Phase-12 E-30 |
| herdr | NOT needed for this phase (transport untouched; classification only) | n/a | — | — |
| Gitea (issues #5/#9) | Evidence citation only | n/a | — | Evidence already locked in SPEC — cite, do NOT re-fetch (session constraint) |

**Missing dependencies with no fallback:** none for the offline phase gate.
**Missing dependencies with fallback:** live OpenCode service — fallback is the offline suite (D-10 makes offline the gate; live AC1/AC3 are post-E-30 human items).

## Validation Architecture

### Test Framework

| Property | Value |
|----------|-------|
| Framework | pytest (repo root `pytest.ini`; markers `smoke` = live opt-in via `HERMES_REAL_SMOKE=1`, `live` = opt-in) [VERIFIED: pytest.ini, read 2026-12-11] |
| Config file | `pytest.ini` (existing); `tests/conftest.py` inserts repo `plugin/` at `sys.path[0]` (repo-first imports; top-level `import watcher`/`tools`/`client` — a new `session_state` module imports the same way) [VERIFIED: tests/conftest.py:8-13, read 2026-12-11] |
| Quick run command | `python3 -m pytest tests/test_watcher.py tests/test_tree_watch.py tests/test_launch_session.py -q` (affected files) |
| Full suite command | `python3 -m pytest -q` (~27s at HEAD: 286 passed, 16 skipped) [VERIFIED: shell run 2026-12-11] |

### Phase Requirements → Test Map

All offline; named tests per D-07 (placement: existing `tests/test_watcher.py` / `tests/test_tree_watch.py` or new named files — planner discretion; floor preservation is the constraint).

| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| W13-1 | Predicate unit semantics: strict `idle > busy`; `idle == busy` never done; idle predating busy never done; never-ran never done; terminal outcome where available — asserted on BOTH `_session_done` and `_api_session_status` (same module, same results) | unit (pure) | `python3 -m pytest tests/ -q -k "terminal or predicate or w13"` | ❌ Wave 0 (new named tests) |
| W13-2 | Issue #5 regression (verbatim): re-prompt a working session whose `idle` predates the new `busy`, arm the watcher, assert no `already in target state` false wake until a new post-re-prompt `idle` | integration (offline harness) | `python3 -m pytest tests/ -q -k "w13 or stale_idle or reprompt"` | ❌ Wave 0 (new named tests; harness pattern tests/test_watcher.py:286-326) |
| W13-3 | Watcher armed after `herdr agent prompt` matches only a NEW completion; stale pre-re-prompt state never fires | integration (offline harness) | same `-k` filter as W13-2 | ❌ Wave 0 |
| AC1 | Arm-time wake on live-shaped parent with ≥1 active child: exactly one wake, parsed JSON carries ≥1 active child id/agent in `tree`, `next_action` neither re-arms nor re-prompts; descendant with terminal outcome never active; `time.updated` equal to parent idle does not corroborate | integration (offline harness + synthetic session list) | `python3 -m pytest tests/ -q -k "parent_supervising"` | ❌ Wave 0 |
| AC2 | `parent_last_message` + `parent_last_message_id` present: newest assistant `type:text` parts, synthetic `type: idle` entries and `type: reasoning` parts skipped, no raw newline, ≤600 code points | integration (offline harness + fake `/message` branch) | `python3 -m pytest tests/ -q -k "parent_last_message or enrichment"` | ❌ Wave 0 (depends on fake extension, Wave 0 gap below) |
| AC3 | Zero active children → pre-change `done` payload byte-for-byte (golden test; arm-time + event-driven shapes); `outcome` preserved | golden/unit + integration | `python3 -m pytest tests/ -q -k "byte_compat or golden or ac3"` | ❌ Wave 0 — write FIRST (pins the boundary before the feature) |
| AC4 | No call to `/session/{id}/children` anywhere in the new path; resolution uses WAKE-10 scan | unit (fake-client request recording — `_FakeWatcherClient` records paths; assert no `/children` path seen) | `python3 -m pytest tests/ -q -k "ac4 or children_route"` | ❌ Wave 0 (fake already records POST attempts at :240-242; GET path recording may need an additive `get_paths` list — check existing recording first) |
| AC5 | Forced `/message` failure → single-line parseable wake with status + tree, NO `parent_last_message`, same exit code; interruption/partial failure omits fields; wake emitted exactly once | integration (offline harness, `messages_exc`-style injection) | `python3 -m pytest tests/ -q -k "ac5 or enrichment_failure"` | ❌ Wave 0 |
| AC6 | Suite floor ≥286/16 + new named tests; payload exactly one JSON line under `concise` | full-suite run + single-line assertion (existing `capsys` pattern) | `python3 -m pytest -q` | ✅ floor verified this session (286/16, 27.24s); new tests added on top |
| AC7 | No duplicate wake when `--tree` armed (10-D) | integration (offline harness: `tree: True` + classification, assert exactly one line) | `python3 -m pytest tests/ -q -k "ac7 or duplicate_wake"` | ❌ Wave 0 |
| AC8 | Docs updated: README.md (:161-162 arm-time paragraph), COVERAGE.md (:15 message-row reason), pilot skill (outside repo), REQUIREMENTS.md rows (:53-54 delivered, :118-119 traceability) | manual review (doc diff) — no automated test | `git diff --stat plugin/README.md plugin/COVERAGE.md .planning/REQUIREMENTS.md` + skill file | ✅ targets located and read this session |
| WAKE-12 payload budget | Parent-supervising wake ≤1000 chars, single line | unit/integration (size assertion) | `python3 -m pytest tests/ -q -k "budget or concise"` | ❌ Wave 0 (Pitfall 4) |

### Sampling Rate

- **Per task commit:** `python3 -m pytest tests/test_watcher.py tests/test_tree_watch.py tests/test_launch_session.py -q` (affected-file quick run; ~seconds)
- **Per wave merge:** `python3 -m pytest -q` (full suite, ~27s — must stay ≥286 passed/16 skipped plus new named tests green)
- **Phase gate:** full suite green at floor + all new named tests + offline ACs; live AC1/AC3 samples deferred to post-E-30 human items (D-10 — never claim live before gateway reload)

### Wave 0 Gaps

- [ ] `_FakeWatcherClient` `/message` route branch + `messages`/`messages_exc` pass-throughs in `_mock_watcher` (tests/test_watcher.py:83-326) — additive extension only (D-07); exact-suffix branch BEFORE the generic `/session/<id>` fallback (fake's ordering discipline :184-238)
- [ ] Golden byte-compat fixture/test for AC3 (write FIRST — pins the zero-active-children boundary)
- [ ] Predicate unit-test file(s) for the new shared module (`session_state` importable top-level via conftest sys.path)
- [ ] Named regression tests: W13-1/2/3 (issue #5 verbatim), AC1/AC2/AC4/AC5/AC7, payload budget
- [ ] `.gsd/tdd-evidence/13-NN/` directory creation (does not exist in this worktree; main worktree has the 10-NN precedent) — RED→GREEN evidence per D-07
- [ ] Framework install: none needed (pytest existing)

*(No gaps in: test runner, sys.path harness, watches_dir isolation fixture, single-line capture pattern, session-list fake with `sessions_fn` attempt counting — all exist and are floor-pinned.)*

## Security Domain

> `security_enforcement` not explicitly set to false in `.planning/config.json` (config read 2026-12-11 shows `workflow` flags; no `security_enforcement: false` key observed) → included per default. [VERIFIED: .planning/config.json head, read 2026-12-11 — key absence noted honestly: the file head shows workflow block; no explicit security_enforcement line was found in the portion read, so default-enabled applies per protocol]

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | no | No auth changes — `build_client()` runtime service.json auth untouched (FOUND-02: password never hardcoded) [VERIFIED: plugin/client.py:23-29, read 2026-12-11] |
| V3 Session Management | no | Watch lifecycle untouched (AF-1: wake = process exit; classification only) [VERIFIED: 13-SPEC.md:74] |
| V4 Access Control | no | No new tool, no new exit code, tool count locked at 12 [VERIFIED: 13-SPEC.md:72-73] |
| V5 Input Validation | yes | Session-id validation before ANY path interpolation: `_validate_generic_id`/`_GENERIC_ID_RE` (`^[A-Za-z0-9_-]+$`, tools.py:33,51-55) for the new `/message` GET; `_validate_session_id_generic` (watcher) for session ids — blocks path steering (`/`, `..`, whitespace, `?`, `#`) [VERIFIED: plugin/tools.py:23-55, read 2026-12-11; WR-01 pattern] |
| V6 Cryptography | no | No crypto changes |
| V14 Config/Build | yes (constrained) | No new dependencies (D-01 pure stdlib-only); no credentials in code; no new routes (AC4) [VERIFIED: 13-CONTEXT.md:45; 13-SPEC.md:39-42] |

### Known Threat Patterns for this stack

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Path steering via interpolated session id in the new `/message` GET | Tampering | Validate id with the generic guard BEFORE interpolation (tools.py:51-55 pattern; T-10-17) [VERIFIED: plugin/tools.py:51-55] |
| Server-derived text steering pilot behavior (e.g. a malicious session message influencing `next_action`) | Spoofing | `next_action` stays a plugin-authored constant (T-9-02: "server-derived text must never be interpolated into these" — watcher.py:202-203); enrichment text is DATA (`parent_last_message`), never guidance [VERIFIED: plugin/watcher.py:202-203, read 2026-12-11] |
| Fabricated/degraded enrichment misleading the pilot | Repudiation | AC5/D-06: omission only, never fabrication; degradation stated (tree `coverage` precedent) [VERIFIED: 13-SPEC.md:99; 13-CONTEXT.md:54] |
| Unbounded enrichment payload (DoS on gateway concise mode / wake budget) | Denial of Service | ≤600 code-point cap + CR/LF strip + single-line JSON + 1000-char budget test (Pitfall 4) [VERIFIED: 13-SPEC.md:87; watcher.py:2568-2575 comment] |
| Unexpected POSTs on the classification path | Repudiation | AF-7 lock + SPEC prohibition: parent-supervising path is GET-only, "zero POSTs expected" — the fake client records writes (tests/test_watcher.py:240-242 "Record every write the watcher could issue (AF-7 / T-10-18 proof)") so a POST-injection regression test is feasible [VERIFIED: 13-SPEC.md:134; tests/test_watcher.py:240-242] |
| Credential leakage | Information Disclosure | FOUND-02 untouched — no config-loading path changes (SPEC prohibition row: "MUST NOT hardcode credentials — dismissed... classification changes touch no config-loading path") [VERIFIED: 13-SPEC.md:138] |

## Sources

### Primary (HIGH confidence — verified by direct source read this session)

- `plugin/watcher.py` — :54-57 (import precedent), :95-96 (tree constants), :185-274 (rearm/next_action constants), :600-606 (`_safe_line`), :849-878 (`_mk_result`/`_session_payload`/`_session_done`), :1379-1402 (`_check_api`), :2018-2027 (in-stream DONE branch), :2170-2209 (arm-time done/blocked paths), :2310-2331/:2364-2385 (SSE fallbacks), :2413-2526/:2568-2575 (`_build_payload`/compact separators) — reads/greps 2026-12-11
- `plugin/tools.py` — :1-60 (imports, id validation), :905-932 (`_api_session_status`), :1507-1548 (message helpers), :1650-1689 (launch api-mode consumer) — reads 2026-12-11
- `plugin/client.py` — full (29 lines), read 2026-12-11
- `plugin/README.md` — :150-180 (arm-time/tree/stale/permission sections), read 2026-12-11
- `plugin/COVERAGE.md` — full (39 lines), read 2026-12-11
- `tests/conftest.py` — full (38 lines), `pytest.ini`, `tests/test_watcher.py` (:183-242, :280-389), `tests/test_tree_watch.py` (:235-309 + grep map), `tests/test_launch_session.py` (:640-714, :985-1061 grep) — read 2026-12-11
- `.planning/config.json` (head), `.planning/REQUIREMENTS.md` (:50-56, :115-121), `.planning/ROADMAP.md` (:235-250), `.planning/STATE.md` (E-30 grep :36) — read 2026-12-11
- `.planning/phases/13-wake-classification-correctness/13-SPEC.md` (full, 171 lines) + `13-CONTEXT.md` (full, 193 lines) — read 2026-12-11 (LOCKED sources — cited, not re-decided)
- `/root/.hermes/profiles/gsd-pm/skills/gsd/gsd-opencode-pilot/SKILL.md` — :61 wake-handling guidance (grep + ls), 2026-12-11
- Suite floor: `python3 -m pytest -q` → 286 passed, 16 skipped, 27.24s (302 collected) — run 2026-12-11

### Secondary (MEDIUM confidence — locked external facts, cited per session constraint)

- OpenCode route facts (message route shape, children 404, /session/status 400): [CITED: 13-SPEC.md:18 — Context7 `/anomalyco/opencode` + live probes, triage 2026-12-11; session constraint: cite, do NOT re-verify]
- Gitea #9 / #5 comment 4517 evidence: [CITED: 13-SPEC.md:15-16, :161-163 — locked verbatim evidence; do NOT re-fetch per session constraint]
- Triage decision (one spec for WAKE-12+13): [CITED: .planning/ISSUE-TRIAGE-2026-12-11.md commit `036d7b2` via 13-SPEC.md:19]

### Tertiary (LOW confidence — flagged)

- None. (The research-plan seam was evaluated: all external documentation questions are locked cite-don't-re-verify facts per the session constraint, so no Context7/web fetches were issued; every finding above rests on direct source reads or cited locked sources.)

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — no new packages; existing pinned stack verified by suite run
- Architecture: HIGH — all integration points read at HEAD with verbatim anchors; one placement interpretation flagged (Open Question 1/3)
- Pitfalls: HIGH — every pitfall anchored to a read source or a measured run (suite floor, fake-client gap, budget comment)

**Research date:** 2026-12-11
**Valid until:** 2026-12-18 (7 days — fast-moving: installed tree differs from repo on 4 files pending E-30; line anchors may drift if Phase 12 sync lands first)

**Method note:** in-repo investigation via direct Read/Grep/shell (no `.codegraph/` index exists in this repo — codegraph skipped per project rule). External documentation research intentionally skipped per session constraint (locked API facts: cite, do NOT re-verify). No files under `plugin/` or `tests/` were modified; no git add/commit performed; branch `gsd/phase-13-wake-classification` unchanged.
