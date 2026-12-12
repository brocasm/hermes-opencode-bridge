"""Retroactive Nyquist gap tests (phase-13 validation audit, 2026-12-12).

Two genuine gaps found when auditing the 13-VALIDATION draft map against the
real suite:

- AC2's "next_action stays plugin-authored constant" was asserted on the
  plain supervising wake but never on an ENRICHED one (13-03 attaches
  `parent_last_message` at the same return sites).
- AC3's byte-for-byte zero-active-children golden covered the ARM-TIME site
  only; the EVENT-DRIVEN done site (in-stream DONE_EVENTS) had no pin that
  child resolution (terminal children only) leaves the done payload
  unperturbed.

Both tests are behavioral and can fail; helpers are reused from
tests/test_watcher.py (additive import — no existing file modified).
"""
import json
import sys
import time
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
# test_watcher.py helpers live in the same (non-package) directory.
sys.path.insert(0, str(TESTS_DIR))

# Plugin source lives in the repo (plugin/) and is the source of truth;
# repo-first import discipline identical to tests/test_watcher.py.
REPO_PLUGIN_DIR = TESTS_DIR.parent / "plugin"
INSTALLED_PLUGIN_DIR = Path.home() / ".hermes" / "plugins" / "hermes-opencode-bridge"
PLUGIN_DIR = REPO_PLUGIN_DIR if REPO_PLUGIN_DIR.is_dir() else INSTALLED_PLUGIN_DIR
sys.path.insert(0, str(PLUGIN_DIR))

import test_watcher as tw  # noqa: E402  (imports watcher/tools via helpers)


def _supervising_rows(now):
    """The issue-#9 arm-time supervising shape (terminal parent + active child)."""
    parent = {"id": "ses_a",
              "time": {"created": now - 20000, "busy": now - 10000,
                       "idle": now - 5000},
              "outcome": "succeeded"}
    active_child = {"id": "ses_child_active", "parentID": "ses_a",
                    "agent": "gsd-nyquist-auditor",
                    "time": {"created": now - 8000, "busy": now - 4000,
                             "updated": now - 1000}}
    return parent, active_child


def _one_line(capsys):
    out = capsys.readouterr().out
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1, f"expected exactly one stdout line, got {lines!r}"
    return lines[0]


def test_ac2_next_action_constant_survives_enrichment(monkeypatch, capsys,
                                                      watches_dir):
    """AC2 clause: enrichment is DATA — attaching `parent_last_message`
    must NOT alter `next_action`. The enriched parent_supervising wake
    carries exactly the same plugin-authored `next_action` as the plain
    (un-enriched) supervising wake for the identical fixture, and that
    action still forbids BOTH re-prompting and re-arming. Fails if any
    enrichment path ever rewrites/branches the next_action string."""
    now = int(time.time() * 1000)
    parent, active_child = _supervising_rows(now)

    # Plain supervising wake (no /message data — enrichment omits entirely).
    tw._mock_watcher(monkeypatch, session=parent,
                     sessions=[parent, active_child], forms=[], frames=[])
    code_plain = tw.watcher.main(["--session-id", "ses_a", "--timeout-ms",
                                  "5000"])
    payload_plain = json.loads(_one_line(capsys))
    assert payload_plain["status"] == "parent_supervising"
    assert "parent_last_message" not in payload_plain
    assert code_plain == 2

    # Same fixture WITH a qualifying /message entry (enrichment rides).
    fake = tw._mock_watcher(monkeypatch, session=parent,
                            sessions=[parent, active_child], forms=[],
                            frames=[],
                            messages=[tw._message_entry("msg_2",
                                                        "handoff text")])
    code = tw.watcher.main(["--session-id", "ses_a", "--timeout-ms", "5000"])
    payload = json.loads(_one_line(capsys))
    assert payload["status"] == "parent_supervising"
    assert payload["parent_last_message"] == "handoff text"
    assert payload["parent_last_message_id"] == "msg_2"
    assert code == code_plain == 2
    # THE GAP: next_action is the same plugin-authored constant, unchanged.
    assert payload["next_action"] == payload_plain["next_action"], \
        "enrichment must not alter next_action (AC2: data only)"
    na = payload["next_action"].lower()
    assert "re-prompt" in na, "next_action must forbid re-prompting"
    assert "re-arm" in na, "next_action must forbid re-arming"
    assert fake.posts == [], "enrichment path is read-only (AF-7)"


def test_ac3_event_driven_done_unperturbed_by_terminal_children(monkeypatch,
                                                                capsys,
                                                                watches_dir):
    """AC3 event-driven clause: on the in-stream DONE_EVENTS site, a session
    whose WAKE-10 scan finds only TERMINAL descendants (zero active
    children) emits the SAME done payload, byte-for-byte, as a scan that
    finds nothing at all — child resolution is additive-only and can never
    perturb the pre-change done payload. Also pins: no `children` key, no
    enrichment keys, `outcome` preserved, exit 0, one line, zero POSTs.

    Each variant runs on its OWN session id so the two runs get isolated
    replay cursors (one shared id would let run B's replay skip run A's
    DONE frame and fall to the SSE-close fallback instead)."""
    now = int(time.time() * 1000)

    def _rows(sid):
        working = {"id": sid,
                   "time": {"created": now - 20000, "busy": now - 10000}}
        terminal = {"id": sid,
                    "time": {"created": now - 20000, "busy": now - 10000,
                             "idle": now - 5000},
                    "outcome": "succeeded"}
        return working, terminal

    # Variant A: the scan sees the terminal descendant (zero ACTIVE children).
    working_a, terminal_a = _rows("ses_a")
    terminal_child = {"id": "ses_child_done", "parentID": "ses_a",
                      "outcome": "succeeded",
                      "time": {"busy": now - 9000, "idle": now - 8000,
                               "updated": now - 7000}}
    fake_a = tw._mock_watcher(monkeypatch, session=working_a,
                              sessions=[working_a, terminal_child], forms=[],
                              frames=[tw._done_frame("ses_a")])
    tw._term_wrapper(monkeypatch, fake_a, terminal_a)
    code_a = tw.watcher.main(["--session-id", "ses_a", "--timeout-ms",
                              "5000"])
    line_a = _one_line(capsys)
    assert code_a == 0

    # Variant B: an empty session list — the scan finds nothing.
    working_b, terminal_b = _rows("ses_b")
    fake_b = tw._mock_watcher(monkeypatch, session=working_b, sessions=[],
                              forms=[], frames=[tw._done_frame("ses_b")])
    tw._term_wrapper(monkeypatch, fake_b, terminal_b)
    code_b = tw.watcher.main(["--session-id", "ses_b", "--timeout-ms",
                              "5000"])
    line_b = _one_line(capsys)
    assert code_b == 0

    payload_a = json.loads(line_a)
    payload_b = json.loads(line_b)
    assert payload_a["session_id"] == "ses_a"
    assert payload_b["session_id"] == "ses_b"
    # The contractual session_id is per-session by design; every OTHER key
    # must be byte-identical — child resolution (terminal descendants seen)
    # is additive-only and can never perturb the done payload.
    payload_a.pop("session_id"), payload_b.pop("session_id")
    assert payload_a == payload_b, (
        "zero-active-children event-site done must be identical regardless "
        "of what the child scan saw:\nA=%r\nB=%r" % (line_a, line_b))
    assert payload_a["fired_event"] == "session.execution.succeeded", \
        "both variants must take the SAME (in-stream DONE) site"
    assert payload_a["status"] == "done"
    assert payload_a["outcome"] == "succeeded", "outcome must be preserved"
    assert "children" not in payload_a, "no children key on a plain done wake"
    assert "parent_last_message" not in payload_a
    assert "parent_last_message_id" not in payload_a
    assert fake_a.posts == [] and fake_b.posts == [], \
        "classification path is read-only (AF-7)"
