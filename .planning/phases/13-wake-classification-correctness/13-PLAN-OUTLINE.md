# Phase 13: Wake Classification Correctness — Plan Outline

**Mode:** mvp (vertical slices, tracer-first) · **Granularity:** fine · **Tracer mode:** ON · **Created:** 2026-12-11
**Branch (locked, D-11):** `gsd/phase-13-wake-classification` — no checkout/switch/merge/push
**Locked inputs (cite, never re-decide):** `13-SPEC.md` @ `1c658d1` (R1..R7, AC1..AC8, W13-1..W13-3) · `13-CONTEXT.md` @ `6e194dd` (D-01..D-11) · `13-RESEARCH.md` @ `e73564a` · `13-PATTERNS.md` @ `02fae38` · `13-VALIDATION.md` · ROADMAP § Phase 13 SC1..SC7 · REQUIREMENTS WAKE-12/WAKE-13 · triage `036d7b2`
**Gate (D-10):** OFFLINE criteria only. Live AC1/AC3 samples stay behind Phase-12 human item E-30 (installed-tree sync + `hermes gateway restart`) — no plan may claim live verification before reload.

## Plans

| Plan ID | Objective | Wave | Depends On | Requirements |
|---------|-----------|------|------------|--------------|
| 13-01 | **WAKE-13 — one terminal predicate.** New pure stdlib `plugin/session_state.py` exposing `is_terminal(session)` (strict `time.idle > time.busy`; never-ran and `idle == busy` never terminal; terminal `outcome` where available must not contradict), delegated from BOTH `watcher._session_done` (watcher.py:873) and `tools._api_session_status` (tools.py:915); prove the issue-#5 stale-idle regression end-to-end through the offline harness (W13-1..W13-3) with no divergence between the two classifiers | 1 | — | WAKE-13 |
| 13-02 | **WAKE-12 — parent-supervising classification.** AC3 byte-compat golden written FIRST (pins zero-active-children), then an active-child predicate over the EXISTING WAKE-10 resolution, an additive `tree.children` list of `{id, agent}` descriptors, the new plugin-authored `next_action` forbidding re-prompt + re-arm, and the new additive status `parent_supervising` on exit 2 — applied at BOTH arm-time (`watcher.py:2184/2201`) and every event-driven done-emission site (in-stream `DONE_EVENTS` :2018, SSE-close :2313, SSE-error :2368) | 2 | 13-01 | WAKE-12 |
| 13-03 | **WAKE-12 — parent last-message enrichment.** Wave-0 fake `/message` branch + `messages`/`messages_exc` pass-throughs, then `parent_last_message` + `parent_last_message_id` on the parent-supervising wake from `GET /session/{id}/message?order=desc` (newest assistant `type:text` parts, synthetic `type:idle` entries and `type:reasoning` parts skipped, CR/LF stripped, ≤600 code points), omission-only on any failure (AC5), wake still emitted exactly once | 3 | 13-02 | WAKE-12 |
| 13-04 | **AC8 — documentation.** README arm-time/parent-supervising contract (`plugin/README.md:161-162`), COVERAGE message-route reason (`plugin/COVERAGE.md:15`), out-of-repo `gsd-opencode-pilot` wake contract (deliverable, NOT a repo commit, D-09/D-11), REQUIREMENTS WAKE-12/13 rows + traceability flipped to delivered | 4 | 13-01, 13-02, 13-03 | WAKE-12, WAKE-13 |

**Waves:** 4 plans, strictly sequential. Reason: `plugin/watcher.py` and `tests/test_watcher.py` are shared by 13-01/13-02/13-03 (implicit dependency per file-overlap rule); 13-04 documents delivered behavior so it anchors last. No two same-wave plans exist → no file-conflict audit needed. 13-01 is independent of 13-02 in logic but not in files, so it is wave 1 (it also fixes the predicate every later done-emission path consumes).

## Task skeleton (2-3 tasks/plan; tracer first; every task carries `read_first` + `acceptance_criteria`)

### 13-01 — Terminal predicate unity (WAKE-13) · wave 1 · autonomous

- **T1 `type="tracer"` — end-to-end stale-idle non-wake.** Create `plugin/session_state.py` (`TERMINAL_OUTCOMES = ("succeeded","failed","interrupted")`, `is_terminal(session)`), import via the package-or-script fallback shape (`watcher.py:54-57`); delegate `watcher._session_done` to it; write the W13-2 regression RED first (re-prompted working session whose `idle` predates the new `busy`, armed via `tools.watch_session`, run `watcher.main(argv[3:])`, assert no `already in target state` done line and no done wake until a new post-re-prompt `idle`). Files: `plugin/session_state.py`, `plugin/watcher.py`, `tests/test_session_state.py`, `tests/test_watcher.py`, `.gsd/tdd-evidence/13-01/`.
  - `<automated>` `env -u PYTHONPATH -u PYTHONHOME /usr/bin/python3 -m pytest tests/test_watcher.py -k "w13_reprompt_stale_idle" -x -q`
- **T2 expansion — both classifiers, one predicate (W13-1/W13-3).** Delegate `tools._api_session_status` to `session_state.is_terminal` (keep the `unknown`/`working` mapping and docstring live-verification note); unit matrix asserted on BOTH classifiers: `idle > busy` → terminal; `idle == busy` → not; `idle < busy` → not; neither timestamp → not; terminal outcome present with `idle > busy` → terminal; non-terminal/absent outcome with `idle > busy` → still terminal (outcome "where available" must only not contradict — OQ2 permissive reading). W13-3: armed-after-prompt matches only a NEW completion.
  - `<automated>` `env -u PYTHONPATH -u PYTHONHOME /usr/bin/python3 -m pytest tests/test_session_state.py tests/test_watcher.py -k "w13 or terminal" -x -q`
- **T3 expansion — consumer + floor.** Run the affected quick suite and the full suite at floor; record explicitly any existing expectation that encoded `busy > created` (legitimate edit, never deletion/xfail/skip — D-07/A4), verify `launch_session` api-mode polling (`tools.py:1677`) still completes on `created:100/busy:200→idle:300` fixtures, and confirm tool count stays 12 and exit codes {0,2,3}.
  - `<automated>` `env -u PYTHONPATH -u PYTHONHOME /usr/bin/python3 -m pytest tests/ -q` plus the 12-tool guard `bash -c "test \"$(grep -c '^[[:space:]]*ctx\.register_tool(' plugin/__init__.py)\" -eq 12"`

### 13-02 — Parent-supervising classification (WAKE-12) · wave 2 · autonomous

- **T1 `type="tracer"` — AC3 golden FIRST, then arm-time parent-supervising.** Write the AC3 byte-compat golden RED for the arm-time `already in target state` shape (zero active children ⇒ pre-change `done` payload unchanged), then add the pure active-child predicate (descendant with `parentID` in the tree, `time.busy` set, no `time.idle`, no `outcome`, `time.updated` STRICTLY after the parent `time.idle`; terminal `outcome` never active; equality does not corroborate), consume the existing `resolve_tree`/`_resolve_tree_members` resolution, populate `tree_state["children"]`, add `_REARM_BY_STATUS["parent_supervising"] = "drop"` + `_NEXT_ACTION_BY_STATUS["parent_supervising"]` (plugin-authored constant forbidding BOTH re-prompt and re-arm, guiding the pilot to the active child), and classify BEFORE the arm-time exit. Status `parent_supervising` rides exit 2 (nearest precedent: `stale`/`cancelled` additive statuses on exit 2, `watcher.py:189-219`); zero children keeps byte-for-byte `done` on exit 0. Files: `plugin/watcher.py`, `tests/test_watcher.py`, `tests/test_tree_watch.py`, `.gsd/tdd-evidence/13-02/`.
  - `<automated>` `env -u PYTHONPATH -u PYTHONHOME /usr/bin/python3 -m pytest tests/test_watcher.py -k "parent_supervising or byte_compat" -x -q`
- **T2 expansion — every done-emission site + AC4/AC7.** Extend classification to the in-stream `DONE_EVENTS` branch (`watcher.py:2018-2027`, OQ1 disposition: IN SCOPE — SPEC R1 "before emitting plain `done` … at both arm-time and event-driven done detection") and the SSE-close/SSE-error fallbacks that flow through `_check_api` (:1379); do NOT reorder the blocked-first precedence (A5). AC4: assert no `/session/{id}/children` request is issued (fake-client GET path recording); AC7/10-D: `tree: True` armed parent emits exactly ONE wake line.
  - `<automated>` `env -u PYTHONPATH -u PYTHONHOME /usr/bin/python3 -m pytest tests/test_tree_watch.py tests/test_watcher.py -k "parent_supervising or ac4 or ac7" -x -q`
- **T3 expansion — budget, shape stability, zero-POST.** Concise single-line budget test with a realistic 12-descendant tree + max-length message (`len(line) <= 1000`, compact separators); extend/adjust the pinned tree-shape golden (`tests/test_tree_watch.py:306-308`, `tests/test_watcher.py` tree assertions) so `children` appears ONLY when ≥1 active child; assert `fake.posts == []` on the classification path (AF-7 zero-POST) and `tree.resolved` count semantics unchanged.
  - `<automated>` `env -u PYTHONPATH -u PYTHONHOME /usr/bin/python3 -m pytest tests/test_watcher.py tests/test_tree_watch.py -k "budget or concise or no_double" -x -q`

### 13-03 — Parent last-message enrichment (WAKE-12) · wave 3 · autonomous

- **T1 `type="tracer"` — Wave-0 fake branch + one enrichment path end-to-end.** Extend `_FakeWatcherClient.get` with an exact-suffix `/message` branch placed BEFORE the generic `/session/<id>` fallback (ordering discipline `tests/test_watcher.py:183-238`) and `messages=`/`messages_exc` pass-throughs in `_mock_watcher` (additive only, D-07); add the watcher-side helper taking the EXISTING `client` parameter (`_session_payload` shape, `watcher.py:862-870`) that GETs `/session/{id}/message?order=desc` after id validation and attaches `parent_last_message` + `parent_last_message_id` (newest assistant `type:text` parts, `content[]`; synthetic `type:idle` entries and `type:reasoning` parts skipped; no `finish` gate — OQ4; CR/LF stripped; ≤600 code points) to the parent-supervising wake only. Files: `plugin/watcher.py`, `tests/test_watcher.py`, `.gsd/tdd-evidence/13-03/`.
  - `<automated>` `env -u PYTHONPATH -u PYTHONHOME /usr/bin/python3 -m pytest tests/test_watcher.py -k "parent_last_message" -x -q`
- **T2 expansion — selection order + bounds.** Newest-first front-to-back selection test with a two-entry fixture (must pick the NEWEST, not the oldest — the `reversed()` trap, Pitfall 3); `?order=desc` pinned via recorded request path; ≤600 CODE POINTS asserted with a multibyte/Unicode fixture (count `len(str)`, not bytes); CR/LF absence asserted on the serialized line; `_extract_final_text`/`_last_assistant_text` untouched (floor-pinned, do not mutate).
  - `<automated>` `env -u PYTHONPATH -u PYTHONHOME /usr/bin/python3 -m pytest tests/test_watcher.py -k "enrichment or order_desc or code_points" -x -q`
- **T3 expansion — AC5 omission, never fabrication.** Forced `/message` failure (`messages_exc`) ⇒ exactly one parseable single-line wake carrying status + `tree`, NO `parent_last_message`/`parent_last_message_id`, same exit code; partial/malformed `data` (non-list, entries without `content[]`) ⇒ same omission; interruption mid-helper cannot raise out of the wake path.
  - `<automated>` `env -u PYTHONPATH -u PYTHONHOME /usr/bin/python3 -m pytest tests/test_watcher.py -k "ac5 or enrichment_failure" -x -q`

### 13-04 — Documentation (AC8) · wave 4 · autonomous except the out-of-repo skill step

- **T1 `type="tracer"` — one doc target read end-to-end.** Update `plugin/README.md:161-162` arm-time paragraph + wake contract: parent-supervising status/exit, `tree.children`, `parent_last_message` bounds/omission, strict `idle > busy` predicate. Files: `plugin/README.md`.
  - `<automated>` `bash -c "grep -q 'parent_supervising' plugin/README.md && grep -q 'idle > time.busy' plugin/README.md"`
- **T2 expansion — ledger + requirements rows.** Record the enrichment use in `plugin/COVERAGE.md:15` message-route reason (keep the children row `:30` OPT-OUT/404); flip `.planning/REQUIREMENTS.md` WAKE-12/WAKE-13 rows to delivered and the traceability rows (`:118-119`) to Complete.
  - `<automated>` `bash -c "grep -q 'parent_last_message' plugin/COVERAGE.md && ! grep -E '^\| WAKE-1[23] \| Phase 13 \| Pending' .planning/REQUIREMENTS.md"`
- **T3 expansion — out-of-repo pilot skill (deliverable, NOT a repo commit).** Update `/root/.hermes/profiles/gsd-pm/skills/gsd/gsd-opencode-pilot/SKILL.md` wake-handling guidance with the parent-supervising contract (D-09/D-11: outside the repo — reference as deliverable, never `git add`). Record in the plan SUMMARY that this target is intentionally uncommitted.
  - `<automated>` `bash -c "grep -q 'parent_supervising' /root/.hermes/profiles/gsd-pm/skills/gsd/gsd-opencode-pilot/SKILL.md"` (out-of-repo check; excluded from any repo diff gate)

## Verification commands inherited verbatim (#2401, Phase 10 proven form)

- Affected quick run (per task commit): `env -u PYTHONPATH -u PYTHONHOME /usr/bin/python3 -m pytest tests/test_watcher.py tests/test_tree_watch.py tests/test_launch_session.py -x -q`
- Full suite (per wave merge / phase gate): `env -u PYTHONPATH -u PYTHONHOME /usr/bin/python3 -m pytest tests/ -q` — floor **≥286 passed / 16 skipped** plus new named tests [VERIFIED: 13-RESEARCH.md:274, 302 collected, 27.24s]
- Tool-count guard (locked at 12): `bash -c "test \"$(grep -c '^[[:space:]]*ctx\.register_tool(' plugin/__init__.py)\" -eq 12"`
- No new exit code: assert every new wake path returns one of {0,2,3} (source + offline exit assertions).

Every runnable `<automated>` in the plans gets a `<fails_when>` sibling (non-zero exit; `0 passed`; missing JSON line; two output lines where one is required; presence of a forbidden field/path). Baseline to record beside count gates: `[HEAD=286 passed, 16 skipped EXPECT>=286]`.

## Source coverage audit (GOAL / REQ / RESEARCH / CONTEXT)

| Source item | Covered by |
|---|---|
| ROADMAP SC1 (parent-supervising wake, tree children, next_action) | 13-02 |
| ROADMAP SC2 (`parent_last_message` + id, `?order=desc`, omission, exit unchanged) | 13-03 |
| ROADMAP SC3 (zero active children byte-for-byte) | 13-02 (AC3 golden FIRST) |
| ROADMAP SC4 (no `/children`, WAKE-10 scan) | 13-02 |
| ROADMAP SC5 (re-prompt/stale idle, both classifiers `idle > busy`) | 13-01 |
| ROADMAP SC6 (floor, one line, no duplicate `--tree` wake) | 13-01 T3, 13-02 T3, 13-03 T3 |
| ROADMAP SC7 (four doc targets) | 13-04 |
| WAKE-12 | 13-02, 13-03, 13-04 |
| WAKE-13 | 13-01, 13-04 |
| RESEARCH R1 (parent-supervising) | 13-02 T1/T2 |
| RESEARCH R2 (enrichment) | 13-03 T1/T2 |
| RESEARCH R3 (byte-compat) | 13-02 T1 |
| RESEARCH R4 (no new route) | 13-02 T2 |
| RESEARCH R5 (shared predicate) | 13-01 T1/T2 |
| RESEARCH R6 (suite/payload preservation) | 13-01 T3, 13-02 T3 |
| RESEARCH R7 (docs) | 13-04 |
| D-01 shared module | 13-01 T1/T2 |
| D-02 SPEC-locked semantics | 13-01 T2 matrix |
| D-03 both sites + WAKE-10 resolution, no second mechanism | 13-02 T1/T2 |
| D-04 additive representation within bounds | 13-02 T1/T3 |
| D-05 helper shape + SPEC bounds | 13-03 T1/T2 |
| D-06 omission only | 13-03 T3 |
| D-07 TDD evidence + floor preservation | every plan (`13-NN` evidence dirs, full-suite gate) |
| D-08 no duplicate wake surface | 13-02 T2 (AC7) |
| D-09 four doc targets | 13-04 |
| D-10 offline gate, live behind E-30 | every plan's `success_criteria`; 13-04 records the post-E-30 human item |
| D-11 branch/worktree lock | every plan's `objective`/constraints (no checkout/merge/push task exists) |
| Carried locks (12 tools, exit {0,2,3}, AF-1, AF-7, WAKE-06 ten keys + additive tail `tree` last, plugin-authored constants) | guards in 13-01 T3, 13-02 T1/T3, 13-03 T1/T3 |

No GOAL/REQ/RESEARCH/CONTEXT item is unplanned. Deferred Ideas (desktop watchers pane, multi-session watch, gateway relay, MQTT, generic dispatcher, issue #8/E-27/E-29 live re-observation, RESUME, TEST-03) appear in NO plan — including E-30 itself, which is a Phase-12 human item referenced only as a precondition.

## Open questions / assumptions / gaps — explicit dispositions (no silent drops)

| Item | Disposition |
|---|---|
| OQ1 — in-stream `DONE_EVENTS` branch in scope? | **IN SCOPE**, owned by 13-02 T2. Rationale: SPEC R1 requires classification "before emitting plain `done` — at both arm-time and event-driven done detection"; the branch (`watcher.py:2018-2027`) is the primary event-driven done path and the Gitea-#9 corruption scenario fires through it. D-03 does not forbid additional sites. |
| OQ2 — outcome mandatory or non-contradicting? | **Non-contradicting ("where available")**, encoded in 13-01 T2 matrix: `idle > busy` governs terminality; an outcome field, when present, must be in `TERMINAL_OUTCOMES` to corroborate but its absence does not block terminality. Do not over-tighten. |
| OQ3 — `tree.children` shape | **List of `{id, agent}` flat objects** under `tree.children` (membership + count contractual, order NOT, no invented cap). Rationale: simplest additive shape readable from the same `GET /session` scan; the 12-descendant budget test in 13-02 T3 proves the cap-free representation fits ≤1000 chars. Reversible (additive tail). |
| OQ4 — keep the `finish` gate? | **Dropped in the NEW helper** per SPEC literal wording; `_extract_final_text`/`_last_assistant_text` remain untouched (floor-pinned for oneshot). Owned by 13-03 T1/T2. |
| OQ5 | Does not exist: `13-RESEARCH.md § Open Questions` holds OQ1–OQ4 only. The nearest fifth open item is **A5 (blocked-first precedence)**; disposition below. Recorded here so the planner prompt's OQ5 reference is not left dangling. |
| A1 — `/message` entries carry an `id` for `parent_last_message_id` | Offline fixtures pin the field given a fixture `id` (13-03 T1); absent `id` ⇒ field omitted per AC5 (graceful). AC2's live clause is a **post-E-30 human item**, never claimed in-phase. |
| A2 — budget fits | Proven by the 13-02 T3 / (message included) 13-03 budget test: single line ≤1000 chars under `concise` with 12 descendants + 600-code-point message. |
| A3 — in-stream branch scope | Same as OQ1 (IN). |
| A4 — no floor test pins the old predicate | 13-01 T3 runs the full suite; any flipped expectation is edited to the SPEC-locked behavior and recorded in the plan SUMMARY (never deleted/xfailed/skipped — D-07). |
| A5 — blocked-first precedence | **Unchanged** this phase; 13-02 must not reorder `_check_api` (`watcher.py:1379-1402`). A parent with a pending form AND active children wakes `blocked` — SPEC R1 speaks only of "before emitting plain `done`". Recorded in 13-02 T2 acceptance. |
| PATTERNS gap 1 (in-stream scope) | = OQ1 → 13-02 T2 |
| PATTERNS gap 2 (outcome reading) | = OQ2 → 13-01 T2 |
| PATTERNS gap 3 (`tree` children shape) | = OQ3 → 13-02 T1/T3 |
| PATTERNS gap 4 (`finish` gate) | = OQ4 → 13-03 T1/T2 |
| PATTERNS gap 5 (Wave 0 fakes/evidence/golden-first) | 13-01 T1 (`tests/test_session_state.py`, evidence dir), 13-02 T1 (AC3 golden FIRST), 13-03 T1 (fake `/message` branch + pass-throughs) |
| PATTERNS gap 6 (payload budget test) | 13-02 T3 (tree) + 13-03 T2 (message bound) |
| PATTERNS gap 7 (A1 `id` presence) | A1 disposition above |
| PATTERNS gap 8 (A5 blocked-first) | A5 disposition above |

## Edge Coverage → `must_haves.truths` (9 resolved edges; 2 dismissed)

All resolved edges are explicit (the SPEC table carries no `backstop` verdict), so each becomes a plain-string truth in the owning plan — no structured backstop markers are fabricated. The two dismissed rows produce no truth; their reasons are preserved as `13-02` acceptance notes.

| SPEC edge (category / req) | Owning plan | Truth statement (must_haves) |
|---|---|---|
| adjacency / R1 | 13-02 | `time.updated` strictly after the parent `time.idle` corroborates an active child; equality does not; a descendant with terminal `outcome` is never active |
| empty / R1 | 13-02 | Zero active children yields the byte-for-byte pre-change `done` payload |
| empty / R2 | 13-03 | Missing text / empty message list ⇒ enrichment fields omitted, wake still emitted |
| encoding / R2 | 13-03 | `parent_last_message` ≤600 characters measured in code points with CR/LF stripped |
| concurrency / R2 | 13-03 | Any interruption or partial failure omits the fields and still emits exactly one wake, same exit code |
| unclassified / R3 | 13-02 | A terminal `outcome` child is never active regardless of timestamps (pinned by the byte-compat golden) |
| unclassified / R5 | 13-01 | Strict `idle > busy`; equal timestamps and never-ran sessions are never `done`, in BOTH classifiers |
| unclassified / R6 | 13-01 + 13-03 | Floor preserved (no test deleted/xfailed/skipped); new named tests added on top |
| unclassified / R7 | 13-04 | All four doc targets updated, including the out-of-repo pilot skill |
| ordering / R1 — **dismissed** | — | Child order in `tree` is not contractual (membership + count are) |
| unclassified / R4 — **dismissed** | — | Route availability is out of scope; AC4 pins the current 404 prohibition (owned by 13-02) |

## Prohibitions → `must_haves.prohibitions` (5 resolved; 4 dismissed)

Each resolved row lands in the owning plan's `must_haves.prohibitions` block (`statement` + `status: resolved` + `verification`) — never under `truths`. Dismissed rows are recorded with their reasons and produce no prohibition entry.

| SPEC prohibition | Owning plan | Verification |
|---|---|---|
| MUST NOT call `/session/{id}/children` in the new path | 13-02 | fake-client GET-path recording asserts no `/children` request |
| MUST NOT auto-answer a form, re-prompt, or auto-answer the parent | 13-02 (and 13-03 GET-only helper) | `fake.posts == []`; `next_action` constant forbids re-prompt+re-arm |
| MUST NOT alter the `done` payload when zero active children | 13-02 | AC3 byte-for-byte golden test (written FIRST) |
| MUST NOT fabricate `parent_last_message` on `/message` failure | 13-03 | AC5 forced-failure test: fields absent, exit code unchanged |
| MUST NOT change tool count (12), exit codes (0/2/3), or single-line JSON | 13-01 + 13-02 | 12-tool guard, exit-code assertions, single-line `capsys` + ≤1000-char budget test |
| Credentials / tmux / daemon / phantom-event prohibitions — **dismissed** | — | Reasons as in `13-SPEC.md` § Prohibitions (no config-loading path, project-wide locks, classification only, WAKE-01 regression already guards drift) |

## Security (workflow.security_enforcement active — ASVS L1, block_on=high)

Every PLAN.md carries a `<threat_model>` with STRIDE rows, severity, disposition and a specific mitigation. `T-13-SC` (supply chain) is present in every plan; no package installs exist (D-01 pure stdlib — attack surface nil, still listed). No existing PLAN.md files exist for this phase, so numbering starts at `T-13-01`.

| Threat ID | Plan | Category | Component | Severity | Disposition / mitigation |
|---|---|---|---|---|---|
| T-13-01 | 13-01 | Tampering | `_session_done` vs `_api_session_status` divergence | high | mitigate — single shared module + matrix asserted on both call sites |
| T-13-02 | 13-02 | Tampering (V5) | session-id interpolated into `/message` path | high | mitigate — `_validate_generic_id` (`^[A-Za-z0-9_-]+$`) before interpolation (T-10-17) |
| T-13-03 | 13-02 | Spoofing | server text steering `next_action` | high | mitigate — plugin-authored constant map only; enrichment text is DATA, never guidance (T-9-02) |
| T-13-04 | 13-02 | Repudiation | unexpected POST on the classification path (AF-7) | high | mitigate — GET-only path; fake records writes; `posts == []` assertion |
| T-13-05 | 13-03 | Repudiation | fabricated/degraded enrichment | high | mitigate — AC5 omission only, never fabrication |
| T-13-06 | 13-03 | Denial of Service | unbounded enrichment payload on concise budget | high | mitigate — ≤600 code points, CR/LF strip, single-line JSON, ≤1000-char budget test |
| T-13-SC | all | Tampering | npm/pip/cargo installs | high | accept-with-gate — no install tasks exist; package-legitimacy gate trivially satisfied (none) |

## Contribution detectors (decision record)

- **API coverage** (`workflow.api_coverage_gate`): ran the shipped detector over ROADMAP § Phase 13 — result `{"detected":false,"signals":[],"terms":{...}}`, exit 1 = a real "no integration" verdict (not `skipped`). **Checkpoint skipped, no `COVERAGE.md` matrix authored.** Correct by inspection: the phase consumes EXISTING OpenCode routes (`GET /session`, `GET /session/{id}/message`) with no new external API, SDK or service.
- **Assumption-delta** (`workflow.assumption_delta`): `gsd_run query assumption-delta scan 13 --json` → `{"detected":false,"signals":[]}`. **No decision block, no checkpoint.** (The phase adds an additive status, not a second identity/tenant/auth source.)
- **Schema push detection**: no ORM/schema files anywhere in scope (Python plugin, no `prisma/`, `drizzle/`, `supabase/`, entities/migrations) → **skipped silently**.
- **Security**: active → the table above; each plan's `<threat_model>` also lists trust boundaries (client→plugin→OpenCode serve) and the `T-13-SC` row.

## Artifacts this phase produces (MANDATORY section — list in each PLAN's objective as it lands)

**New symbols / files**
- `plugin/session_state.py` (NEW, stdlib only): `TERMINAL_OUTCOMES` tuple; `is_terminal(session) -> bool`; package-or-script import fallback.
- `tests/test_session_state.py` (NEW): predicate unit matrix (pure, zero I/O).
- `plugin/watcher.py` additions: `_active_children(sessions, root_members, parent_idle) -> list[dict]`-shaped pure classifier (exact name at plan time); enrichment helper taking the existing `client` (e.g. `_parent_last_message(client, session_id)` → `(text, message_id)`); `tree_state["children"]`; `tree.children` payload subfield; `_REARM_BY_STATUS["parent_supervising"] = "drop"`; `_NEXT_ACTION_BY_STATUS["parent_supervising"]` (plugin-authored constant forbidding re-prompt + re-arm).
- New additive status value `parent_supervising` emitted on **exit 2** (within the locked {0,2,3} contract; `stale`/`cancelled` precedent).
- New additive payload fields: `tree.children` (list of `{id, agent}`), `parent_last_message` (≤600 code points, CR/LF stripped), `parent_last_message_id`.
- `tests/test_watcher.py` extensions: `_FakeWatcherClient` `/message` branch + `messages`/`messages_exc`; optional additive GET-path recording (`get_paths`) for AC4; named tests W13-2/W13-3, AC1, AC2, AC4, AC5, AC7, budget.
- `tests/test_tree_watch.py` extensions: parent-supervising e2e, updated tree-shape golden, single-wake (AC7) test.
- `.gsd/tdd-evidence/13-01/`, `13-02/`, `13-03/` (RED→GREEN evidence per D-07).
- Doc deltas: `plugin/README.md`, `plugin/COVERAGE.md`, `.planning/REQUIREMENTS.md`; out-of-repo `gsd-opencode-pilot/SKILL.md` (deliverable, uncommitted).

**Not produced (locked out):** no new tool (12), no new exit code, no daemon, no `/session/{id}/children` call, no `GET /session/status` call, no gateway relay/MQTT, no schema/migration, no commit beyond the phase branch, no live-verification claim.

## Claim provenance

- `[VERIFIED: source]` — all line anchors re-checked at HEAD 2026-12-11 on `gsd/phase-13-wake-classification`: `_session_done` :873, `_check_api` :1379, `resolve_tree` :609, `_resolve_tree_members` :765, `_refresh_tree_members` :781, `_attach_tree` :824 (`"resolved"` :837), `_session_payload` :862, `DONE_EVENTS` branch :2018, arm-time :2184/:2201, `_build_payload` :2413, constants :191/:204, `_safe_line` :600; `tools._api_session_status` :915, `_extract_final_text` :1507, `_last_assistant_text` :1533, launch poll :1677; tracked paths confirmed by `git ls-files`; `plugin/session_state.py` absent; `.gsd/` absent in this worktree.
- `[CITED: doc]` — SPEC/CONTEXT/RESEARCH/PATTERNS/ROADMAP/REQUIREMENTS content (locked SHAs above); Context7 `/anomalyco/opencode` route facts (message newest-first `data`, `content[]`, children 404, `/session/status` 400) — cite-don't-re-verify.
- `[ASSUMED]` — helper/classifier identifiers not yet in source (`_active_children`, `_parent_last_message`, `get_paths`, `messages_by_session`); `parent_last_message_id` availability on live entries (A1); no invented child cap.

Out of scope for this run: no PLAN.md written, no file under `plugin/` or `tests/` modified, nothing staged/committed, no branch/merge/push operation.

## OUTLINE COMPLETE
