---
phase: 10-watch-lifecycle-ops
reviewed: 2026-12-09T00:00:00Z
depth: standard
files_reviewed: 7
files_reviewed_list:
  - plugin/COVERAGE.md
  - plugin/README.md
  - plugin/tools.py
  - plugin/watcher.py
  - tests/test_permission_cli.py
  - tests/test_permission_gate.py
  - tests/test_watcher.py
findings:
  critical: 1
  warning: 4
  info: 4
  total: 9
  necessity: 0
status: issues_found
---

# Phase 10: Incremental Code Review Report (re-review after plans 10-09 / 10-10 / 10-11)

**Reviewed:** 2026-12-09T00:00:00Z
**Depth:** standard
**Files Reviewed:** 7
**Diff base:** `bd67d89` (13 commits: WAKE-07 both-route corroboration, arm-boundary suppression, permission CLI argv/exit contract)
**Status:** issues_found

## Summary

The three plans land real fixes: the CLI argv-tail bug (CR-01 of 10-11) is genuinely fixed and proven at the real entry by subprocess tests; the WR-04 answer-cap now counts only actual answers; the both-route corroboration is fail-closed on unreadable lists and covered by dedicated fail-closed tests. The documentation (README/COVERAGE) matches the implementation on every claim I checked, and the arm-boundary suppression gates are correctly fail-open (double `full` coverage requirement, strict `<`, stamp-once, clock clamp).

However, the new wake-time corroboration introduced a **proven** fail-closed regression: the corroboration step prefers a *sticky* `perm_state["permission_id"]` from an earlier gate over the current frame's own id, so a later malformed/invalid-id frame can have its fail-closed escalation suppressed and its cursor advanced (verified live with a probe against `watcher.main`). Three further warnings cover a confirmed-empty reading of an unexpected response schema, a wake published with a stale/missing `permission_id`, and a double-corroboration flap window. No necessity findings; the necessity reference was read.

The BLOCKER must be fixed before this phase ships — it silently swallows exactly the frames the fail-closed doctrine says must escalate.

## Critical Issues

### CR-01: Sticky `perm_state["permission_id"]` suppresses the fail-closed escalation of frames that carry no id of their own

**File:** `plugin/watcher.py:1967-1976` (SSE wake-time path) and `plugin/watcher.py:2094-2102` (arm-time sweep path)
**Category:** wake-time corroboration / fail-closed contract (T-10-29, T-10-32)

**Issue:** The corroboration block derives the id to corroborate from `_cid = perm_state.get("permission_id")` FIRST, falling back to the current frame's `request.get("id")` only when the sticky value is `None`. `perm_state["permission_id"]` is set by every gate-engine outcome (auto-answer, resolved, cap breach, unsafe class) and is reset only on a suppression — so it is a *stale* id from an earlier frame whenever the current frame has none of its own. Two reachable shapes hit this:

1. **Malformed `permission.asked` frame after any handled gate.** The comment at the site says a malformed frame (request is `None`) skips corroboration and escalates fail-closed — but the code instead corroborates the *previous* gate's rid. If that rid is no longer pending (it was just auto-answered / resolved / answered by the PO), `_corroborate_permission_pending` returns `"empty"`, the escalation is suppressed, and the cursor is advanced past the malformed frame so it can never re-fire.
2. **Sweep member gate whose id fails the `^per` regex.** `_first_pending_permission_request` (1252-1274) only requires a non-empty string id, and `_handle_permission_gate`'s invalid-rid branch (1200-1202) escalates *without* setting `permission_id` — so the stale rid (e.g. from a replayed root gate) is corroborated against the *member's* pending lists and can suppress the member's fail-closed escalation.

**Proof (live probe, real `watcher.main`, repo test fake):** a safe permission `per_1` auto-answered (sticky `permission_id = "per_1"`) followed by a malformed frame (`data` has no id) produced **exit 2 timeout, no blocked wake, and `cursor["last_created"]` advanced to the malformed frame's `created`**. Expected per T-10-29/T-10-32: a blocked wake for the unparseable gate. Repro script preserved at `/tmp/opencode/probe_f1.py`.

**Fix:** Corroborate only the CURRENT frame's rid; never read the sticky state:

```python
# SSE path — replace the _cid derivation
_cur = request.get("id") if isinstance(request, dict) else None
if isinstance(_cur, str) and _validate_permission_id(_cur) is None:
    if _corroborate_permission_pending(client, ev_sid, _cur) == "empty":
        perm_state["permission_id"] = None
        _advance_cursor(cursor, ev)
        write_cursor(watch_id, cursor)
        return None
# arm-time sweep path — same change, with the member rid from the sweep handoff
```

and add a regression test: a resolved/auto-answered gate followed by a malformed frame must still produce the blocked wake.

## Warnings

### WR-01: Escalation wake for a malformed frame publishes the previous gate's `permission_id`

**File:** `plugin/watcher.py:1984-1993` (and mirrored at 2110-2112 / 2132-2134)

**Issue:** The escalation payload tail reads `_pid = perm_state.get("permission_id")` — the sticky value. When the triggering frame is malformed or carries an invalid id (no rid of its own), the wake publishes the *previous* gate's rid: the PO is told the gate is `per_X` and is pointed at `answer-permission --request-id per_X`, when the actual escalation is an unparseable frame. Misleading guidance on exactly the path that needs a human decision.
**Fix:** Publish the id only when it comes from the current frame; omit the key otherwise (the gate engine already handles the valid-id case).

### WR-02: `_pending_list_carries_request` reads a 2xx dict body without a `data` key as a confirmed empty list

**File:** `plugin/watcher.py:1077-1101`

**Issue:** `items = payload.get("data", []) if isinstance(payload, dict) else payload` — a 200 response shaped `{"foo": ...}` (unexpected schema) defaults to `[]` and returns `"empty"`, i.e. **confirmed empty**, which suppresses the wake. This contradicts the helper's own doctrine/T-10-49 ("a malformed/non-list body is unreadable, NEVER an empty list") — the non-list-body case is handled, but the missing-key dict case is silently read as empty. No test covers a dict body without `data`.
**Fix:**
```python
data = payload.get("data", None) if isinstance(payload, dict) else payload
if not isinstance(data, list):
    return "unconfirmed"
```
plus a fake test seeding a 2xx `{"error": None}` body that must escalate (unconfirmed), not suppress.

### WR-03: After a corroborated-empty arm-time suppression, the re-sweep escalation wake loses its `permission_id`

**File:** `plugin/watcher.py:2101, 2126-2135`

**Issue:** The suppress branch resets `perm_state["permission_id"] = None`; the re-sweep's remaining-permission branch then wakes without re-running the gate engine, so `_pid = perm_state.get("permission_id")` is `None` — the second pending gate's wake carries `gate: "permission"` but **no `permission_id`**, violating the gate-tail contract ("permission_id names the request when a permission gate escalates") and leaving the PO without the id to answer.
**Fix:** Before building the `_hit2` wake, resolve the rid from the re-sweep hit (`_first_pending_permission_request(client, member)` or carry the first hit's request id through the suppression path), and set `perm_state["permission_id"]` to it.

### WR-04: Pre-arm corroborated-present escalations are corroborated twice — redundant GETs and a flap window that can suppress a just-confirmed gate

**File:** `plugin/watcher.py:1933-1946` then `1967-1976`

**Issue:** A pre-arm permission frame corroborates "present" in the pre-arm branch, which then falls through to the CR-02 block that corroborates the *same* rid a second time (4 GETs per pre-arm escalation). If the second read flaps to "empty" (gate resolved in the milliseconds between the two reads), the gate just confirmed present is suppressed — inconsistent with the first read's verdict and with the flap-per-frame discipline proven by `test_flap_empty_then_present_never_suppresses`.
**Fix:** When the pre-arm branch already corroborated "present", pass the verdict through (escalate directly, skip the second corroboration) — or have the pre-arm branch set the outcome that bypasses the wake-time corroboration block.

## Info

### IN-01: `tree_arm_high_water` is persisted to the cursor but never read

**File:** `plugin/watcher.py:2062`

**Issue:** The boundary key is written before the sweep and asserted by `tests/test_tree_watch.py`, but no plugin code ever reads it — on re-arm the boundary is re-stamped from a fresh scan, so the persisted value is dead state, while README presents the persistence as load-bearing.
**Fix:** Either drop the key or mark it observability-only in README ("persisted for diagnostics; a re-arm always re-stamps").

### IN-02: README's blanket exit contract omits the `--help` carve-out

**File:** `plugin/README.md` (permission CLI exit contract paragraph), `plugin/tools.py` (parser.exit carve-out), `tests/test_permission_cli.py:361-369`

**Issue:** The contract says exit 0 ⇔ exactly one parseable JSON line; `--help` exits 0 with a usage dump on stdout. The carve-out exists in code comments and a dedicated test but not in the README contract text.
**Fix:** Add one sentence: "`--help` is the documented exception: exit 0 with a usage dump, never a JSON line."

### IN-03: Pre-arm events are consumed without a cursor advance — deliberate, but every re-delivery re-pays the corroboration GETs

**File:** `plugin/watcher.py:1902-1906, 1938-1946`

**Issue:** Pre-arm non-permission events and pre-arm corroborated-empty permissions return `None` without advancing the cursor (documented in README as "no wake, no cursor advance"). Correct as designed, but any re-delivery source re-runs the (bounded) both-route corroboration each time.
**Fix:** None required; consider a per-arc set of already-suppressed pre-arm ids if a re-delivery source ever appears.

### IN-04: Verbatim guidance runner exercises `--message` with `--decision once`, a pairing the CLI ignores

**File:** `tests/test_permission_cli.py:488-504, 507-523`

**Issue:** `_GUIDANCE_FLAG_VALUES` always substitutes `--message hello`, and the guidance scan picks up the reject-only flag, so the verbatim run sends `--message` with `--decision once` — which the CLI silently drops (`tools.py` forwards `message` only for reject). The reject+`--message` pairing is only covered in-process (`test_permission_gate.py:932-943`), not at the subprocess entry the verbatim tests exist to prove.
**Fix:** Substitute `--message` only when the substituted `--decision` is `reject` (or run both pairings).

---

_Reviewed: 2026-12-09T00:00:00Z_
_Reviewer: the agent (gsd-code-reviewer)_
_Depth: standard_
_Note: incremental re-review; superseded findings from the previous review have been dropped where plans 10-09/10-10/10-11 resolved them. Probe repro: `/tmp/opencode/probe_f1.py`; full working notes: `/tmp/opencode/review-notes-phase10.md`._
