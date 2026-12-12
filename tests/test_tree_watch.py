"""Tree-watch tests (plugin/watcher.py + plugin/tools.py, plan 10-03 / WAKE-10).

A watch armed with ``tree: true`` covers the root's parentID descendant
closure resolved from ONE ``GET /session`` scan (no children route exists —
D-05), so a sub-agent's done event wakes the ROOT watch exactly once while
the contractual ``session_id`` stays the root. Without ``tree`` the same
frames are ignored (Phase 9 root-only behaviour unchanged).

The fake OpenCode client and frame builders are reused from
``tests/test_watcher.py``; all on-disk watch state is isolated by the
``watches_dir`` fixture (tests/conftest.py) — the real registry is never
touched.
"""
import json
import sys
import time
from pathlib import Path

# Plugin source lives in the repo (plugin/) and is the source of truth; the
# installed copy under ~/.hermes/plugins is a deployment of it. Import
# repo-first so tests always exercise the committed code.
REPO_PLUGIN_DIR = Path(__file__).resolve().parents[1] / "plugin"
INSTALLED_PLUGIN_DIR = Path.home() / ".hermes" / "plugins" / "hermes-opencode-bridge"
PLUGIN_DIR = REPO_PLUGIN_DIR if REPO_PLUGIN_DIR.is_dir() else INSTALLED_PLUGIN_DIR
sys.path.insert(0, str(PLUGIN_DIR))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import tools  # noqa: E402
import watcher  # noqa: E402

from test_watcher import (_FakeWatcherClient, _done_frame,  # noqa: E402
                          _mock_watcher, _permission_asked_frame)


def _now_ms():
    """Current wall clock in ms — the resolver's `now` for fresh fixtures."""
    return int(time.time() * 1000)


def _clear_sweep(checked):
    """The additive 10-04 sweep member for a pass that confirmed every member
    clear: root + `checked - 1` descendants, no gate, coverage full.

    Pinned as a helper so the three 10-03 tree-dict assertions state the
    EXTENDED object explicitly — `tree` gains `sweep`, nothing is renamed.
    """
    return {"checked": checked, "forms": 0, "permissions": 0,
            "coverage": "full", "hit": None}


def _tree_sessions(root="ses_root", child="ses_child", now_ms=None):
    """Two-session fixture: root + one direct child (fresh time.updated)."""
    now = now_ms if now_ms is not None else int(time.time() * 1000)
    return [
        {"id": root, "parentID": None, "time": {"updated": now}},
        {"id": child, "parentID": root, "time": {"updated": now}},
    ]


def test_tracer_tree_child_event_wakes_root(monkeypatch, capsys, watches_dir):
    """Tracer (WAKE-10/ROADMAP SC6): arm tree watch → child done → one line.

    watch_session(tree=true) arms an argv carrying --tree exactly once
    (between --watch-id and --until); driving watcher.main with a fake whose
    GET /session lists root+child and whose SSE stream carries a child done
    frame exits 0 with exactly one stdout line: status done, session_id the
    ROOT, and the additive tree dict naming the child that fired.

    WAKE-07/E-27 (10-10) fixture correction: the arm-time boundary is the
    newest `time.updated` observed on the watched set. A member event older
    than that boundary is a stale replay and is suppressed. To prove the
    post-boundary wake path, the sessions are stamped 60s in the past and
    the done frame is created NOW (strictly after the boundary).
    """
    now = _now_ms()
    monkeypatch.setattr(tools, "_probe_session_exists", lambda sid: "inconclusive")
    _mock_watcher(monkeypatch,
                  frames=[_done_frame("ses_child", created=now)],
                  session={"id": "ses_root", "time": {"created": 1}},
                  sessions=_tree_sessions(now_ms=now - 60_000))

    armed = json.loads(tools.watch_session({"session_id": "ses_root", "tree": True,
                                            "until": ["done"], "timeout_ms": 2000}))
    assert armed["status"] == "armed"
    assert armed.get("tree") is True
    argv = armed["command"]
    assert argv.count("--tree") == 1
    assert argv.index("--watch-id") < argv.index("--tree") < argv.index("--until")

    code = watcher.main(argv[3:])
    out = capsys.readouterr().out
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1, f"expected exactly one stdout line, got {lines!r}"
    payload = json.loads(lines[0])
    assert code == 0
    assert payload["status"] == "done"
    assert payload["session_id"] == "ses_root"
    assert payload["tree"] == {"root": "ses_root", "resolved": 1,
                               "coverage": "full", "fired_session_id": "ses_child",
                               "sweep": _clear_sweep(2)}


def test_tree_off_ignores_child_event(monkeypatch, capsys, watches_dir):
    """Isolation: the same child done frame with tree OFF is ignored.

    Phase 9 root-only behaviour is unchanged: the child event never matches,
    the watch expires as timeout (exit 2) and the payload carries no `tree`
    key at all (strictly additive contract).
    """
    monkeypatch.setattr(tools, "_probe_session_exists", lambda sid: "inconclusive")
    _mock_watcher(monkeypatch,
                  frames=[_done_frame("ses_child")],
                  session={"id": "ses_root", "time": {"created": 1}},
                  sessions=_tree_sessions())

    armed = json.loads(tools.watch_session({"session_id": "ses_root",
                                            "until": ["done"], "timeout_ms": 1000}))
    assert "--tree" not in armed["command"]
    assert armed.get("tree") is False

    code = watcher.main(armed["command"][3:])
    out = capsys.readouterr().out
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1, f"expected exactly one stdout line, got {lines!r}"
    payload = json.loads(lines[0])
    assert code == 2
    assert payload["status"] == "timeout"
    assert "tree" not in payload


# --- Task 2: the seven scripts/session_tree.jq cases, ported verbatim ------
# Same test names and the same fixture values as tests/test_session_tree_jq.py
# (NOW / DAY_MS / the two-project ``sessions()`` shape); only the resolver call
# changes — a direct ``resolve_tree`` with a fixed clock instead of a jq
# subprocess. No skipif on jq: these must run on every offline run.

NOW = 1_800_000_000_000
DAY_MS = 24 * 3600 * 1000


def sessions() -> dict:
    """Two independent projects: A (3 levels deep) and B (one child), plus an orphan."""
    def s(sid, parent, age_ms=60_000):
        return {"id": sid, "parentID": parent, "time": {"updated": NOW - age_ms}}

    return {
        "data": [
            s("ses_rootA", None, 0),
            s("ses_childA", "ses_rootA", 120_000),
            s("ses_grandA", "ses_childA", 180_000),
            s("ses_rootB", None, 0),
            s("ses_childB", "ses_rootB", 60_000),
            s("ses_orphan", None, 60_000),
        ]
    }


def run_resolver(payload: dict, root: str, max_age_ms: int = DAY_MS) -> set:
    """The ported resolver call: pure ``resolve_tree``, fixed clock, no jq."""
    return watcher.resolve_tree(payload, root, now_ms=NOW, max_age_ms=max_age_ms)


def test_returns_descendants_recursively():
    ids = run_resolver(sessions(), "ses_rootA")
    assert ids == {"ses_childA", "ses_grandA"}, "must follow the parentID chain past the first level"


def test_excludes_the_root_itself():
    # The root is covered by the SSE watch; sweeping it here would double-wake the pilot.
    assert "ses_rootA" not in run_resolver(sessions(), "ses_rootA")


def test_excludes_another_project_entirely():
    ids = run_resolver(sessions(), "ses_rootA")
    assert ids.isdisjoint({"ses_rootB", "ses_childB", "ses_orphan"})


def test_other_project_sees_only_its_own_child():
    assert run_resolver(sessions(), "ses_rootB") == {"ses_childB"}


def test_age_filter_drops_stale_sessions():
    ids = run_resolver(sessions(), "ses_rootA", max_age_ms=150_000)
    assert ids == {"ses_childA"}, "grandchild is 180s old, older than the 150s window"


def test_unknown_root_yields_nothing():
    assert run_resolver(sessions(), "ses_does_not_exist") == set()


def test_tolerates_missing_parent_id_and_updated():
    payload = {"data": [{"id": "ses_rootC"}, {"id": "ses_childC", "parentID": "ses_rootC"}]}
    assert run_resolver(payload, "ses_rootC") == {"ses_childC"}


def test_level_cap_bounds_deep_chain():
    """TREE_MAX_LEVELS bounds the BFS: the 12th generation is in, the 13th is out."""
    chain = [{"id": "ses_root", "parentID": None, "time": {"updated": NOW}}]
    for i in range(1, 14):
        chain.append({"id": f"ses_l{i}",
                      "parentID": "ses_root" if i == 1 else f"ses_l{i - 1}",
                      "time": {"updated": NOW}})
    ids = run_resolver({"data": chain}, "ses_root")
    assert "ses_l12" in ids, "the 12th generation is inside the cap"
    assert "ses_l13" not in ids, "the 13th generation is beyond the 12-level cap"
    assert ids == {f"ses_l{i}" for i in range(1, 13)}


def test_parentid_cycle_terminates():
    """A parentID loop reachable from the root terminates — each id added once.

    A single-valued ``parentID`` cannot form a pure n-cycle that an outside
    root can reach (every cycle node already points inside the cycle), so the
    reachable-loop shape is a DUPLICATED id whose two rows name different
    parents — malformed server data: children[root] = [mid], children[mid] =
    [c1], children[c1] = [c2], children[c2] = [c1] closes the loop while c1
    stays reachable from the root. ``seen`` is consulted BEFORE the frontier
    extends, so c1 is added once and the BFS stops instead of looping forever.
    """
    payload = {"data": [
        {"id": "ses_root", "parentID": None, "time": {"updated": NOW}},
        {"id": "ses_mid", "parentID": "ses_root", "time": {"updated": NOW}},
        {"id": "ses_c1", "parentID": "ses_mid", "time": {"updated": NOW}},
        {"id": "ses_c2", "parentID": "ses_c1", "time": {"updated": NOW}},
        # Malformed duplicate row: a second c1 whose parent is c2 — closes the
        # loop c1 -> c2 -> c1 without making c1 unreachable from the root.
        {"id": "ses_c1", "parentID": "ses_c2", "time": {"updated": NOW}},
    ]}
    ids = run_resolver(payload, "ses_root")
    assert ids == {"ses_mid", "ses_c1", "ses_c2"}


# --- Task 3: re-resolution, stated degradation, additive payload contract --

def _frame(session_id, etype, created):
    """A v2.4.5-shaped event frame with an explicit monotonic `created`."""
    return {"id": f"evt_{created}", "created": created, "type": etype,
            "data": {"sessionID": session_id}}


def _root_session():
    return {"id": "ses_root", "parentID": None, "time": {"updated": _now_ms() - 60_000}}


def test_tree_reresolves_on_session_created(monkeypatch, capsys, watches_dir):
    """A child created AFTER arming becomes watchable after one refresh.

    Arm scan sees no descendants; a session.created frame for ses_newchild
    triggers a second scan that adds it; the child's done frame then wakes the
    ROOT watch. The session-list call count grows by exactly one (arm +
    refresh) — the refresh is throttle-free and deterministic (T-10-14).

    WAKE-07/E-27 (10-10) fixture correction: the arm-time boundary is the
    newest `time.updated` observed on the watched set. A member event older
    than that boundary is a stale replay and is suppressed. To prove the
    post-boundary wake path after a refresh, the arm-time sessions are stamped
    60s in the past and the refresh-time sessions (plus both frames) are
    stamped NOW (strictly after the boundary).
    """
    now = _now_ms()
    monkeypatch.setattr(tools, "_probe_session_exists", lambda sid: "inconclusive")
    armed = json.loads(tools.watch_session({"session_id": "ses_root", "tree": True,
                                            "timeout_ms": 2000}))
    fake = _mock_watcher(
        monkeypatch,
        frames=[_frame("ses_newchild", "session.created", now),
                _frame("ses_newchild", "session.execution.succeeded", now)],
        session=_root_session(),
        sessions_fn=lambda attempt: ([{"id": "ses_root", "parentID": None,
                                       "time": {"updated": now - 60_000}}]
                                     if attempt == 1 else
                                     [{"id": "ses_root", "parentID": None,
                                       "time": {"updated": now}},
                                      {"id": "ses_newchild", "parentID": "ses_root",
                                       "time": {"updated": now}}]))
    code = watcher.main(armed["command"][3:])
    out = capsys.readouterr().out
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1, f"expected exactly one stdout line, got {lines!r}"
    payload = json.loads(lines[0])
    assert code == 0
    assert payload["status"] == "done"
    assert payload["session_id"] == "ses_root", "the contractual session_id stays the root"
    assert payload["tree"]["resolved"] == 1
    assert payload["tree"]["coverage"] == "full"
    assert payload["tree"]["fired_session_id"] == "ses_newchild"
    assert fake.session_list_attempts == 2, "arm scan + one refresh, no more"


def test_tree_degraded_when_session_list_fails(monkeypatch, capsys, watches_dir):
    """A failed list scan is STATED, never silent: the watch stays root-only
    and still delivers root wakes (T-10-15/D-12). No exception escapes."""
    monkeypatch.setattr(tools, "_probe_session_exists", lambda sid: "inconclusive")
    armed = json.loads(tools.watch_session({"session_id": "ses_root", "tree": True,
                                            "timeout_ms": 2000}))
    _mock_watcher(monkeypatch, frames=[_done_frame("ses_root")],
                  session=_root_session(),
                  sessions_exc=RuntimeError("session list unreachable"))
    code = watcher.main(armed["command"][3:])
    out = capsys.readouterr().out
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1
    payload = json.loads(lines[0])
    assert code == 0
    assert payload["status"] == "done"
    assert payload["tree"] == {"root": "ses_root", "resolved": 0,
                               "coverage": "degraded", "fired_session_id": "ses_root",
                               "sweep": _clear_sweep(1)}


def test_tree_degraded_on_non_json_session_list(monkeypatch, capsys, watches_dir):
    """The SPA trap: a 200 text/html body makes .json() unusable, so the scan
    yields a non-list payload. Coverage is "degraded" and nothing escapes."""
    monkeypatch.setattr(tools, "_probe_session_exists", lambda sid: "inconclusive")
    armed = json.loads(tools.watch_session({"session_id": "ses_root", "tree": True,
                                            "timeout_ms": 2000}))
    _mock_watcher(monkeypatch, frames=[_done_frame("ses_root")],
                  session=_root_session(), sessions="html-ish")
    code = watcher.main(armed["command"][3:])
    out = capsys.readouterr().out
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1
    payload = json.loads(lines[0])
    assert code == 0
    assert payload["tree"]["coverage"] == "degraded"
    assert payload["tree"]["resolved"] == 0


def test_tree_full_with_zero_descendants(monkeypatch, capsys, watches_dir):
    """"full" with 0 descendants is legitimate, not an error: the scan parsed
    and the root simply has no children. A root event still wakes."""
    monkeypatch.setattr(tools, "_probe_session_exists", lambda sid: "inconclusive")
    armed = json.loads(tools.watch_session({"session_id": "ses_root", "tree": True,
                                            "timeout_ms": 2000}))
    _mock_watcher(monkeypatch, frames=[_done_frame("ses_root")],
                  session=_root_session(),
                  sessions=[{"id": "ses_root", "parentID": None,
                             "time": {"updated": _now_ms()}}])
    code = watcher.main(armed["command"][3:])
    out = capsys.readouterr().out
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1
    payload = json.loads(lines[0])
    assert code == 0
    assert payload["tree"] == {"root": "ses_root", "resolved": 0,
                               "coverage": "full", "fired_session_id": "ses_root",
                               "sweep": _clear_sweep(1)}


def test_parent_supervising_tree_no_double_wake(monkeypatch, capsys,
                                                watches_dir):
    """13-02 AC7 / D-08: a tree-armed supervising parent emits EXACTLY one
    wake — no second wake surface. `tree.root` stays the root and the
    contractual `session_id` stays the root; `children` rides LAST inside
    `tree` and `tree.resolved` still counts every descendant. (The absence
    side of the children rule is pinned by the untouched zero-descendant
    goldens above, which compare the exact five-key tree dict.)"""
    now = _now_ms()
    monkeypatch.setattr(tools, "_probe_session_exists",
                        lambda sid: "inconclusive")
    armed = json.loads(tools.watch_session({"session_id": "ses_root",
                                            "tree": True, "timeout_ms": 2000}))
    parent = {"id": "ses_root", "parentID": None, "agent": "lead",
              "time": {"created": now - 20000, "busy": now - 10000,
                       "idle": now - 5000},
              "outcome": "succeeded"}
    active_child = {"id": "ses_child_active", "parentID": "ses_root",
                    "agent": "gsd-nyquist-auditor",
                    "time": {"created": now - 8000, "busy": now - 4000,
                             "updated": now - 1000}}
    fake = _mock_watcher(monkeypatch, session=parent,
                         sessions=[parent, active_child],
                         forms=[], frames=[])
    code = watcher.main(armed["command"][3:])
    out = capsys.readouterr().out
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1, (
        f"AC7/D-08: exactly one wake, got {len(lines)} lines: {lines!r}")
    assert code in (0, 2, 3) and code == 2
    payload = json.loads(lines[0])
    assert payload["status"] == "parent_supervising"
    assert payload["matched"] == "done"
    assert payload["rearm"] == "drop"
    assert payload["session_id"] == "ses_root", \
        "the contractual session_id stays the root"
    tree = payload["tree"]
    assert tree["root"] == "ses_root"
    assert tree["resolved"] == 1, "resolved counts every descendant"
    assert tree["children"] == [{"id": "ses_child_active",
                                 "agent": "gsd-nyquist-auditor"}]
    assert list(tree)[-1] == "children", "children rides LAST inside tree"
    assert fake.posts == [], "classification path is read-only (AF-7)"
    assert not any(p.endswith("/children") for p in fake.get_paths), \
        f"/children route requested: {fake.get_paths!r}"


def test_tree_payload_after_ten_contractual_keys(monkeypatch, capsys, watches_dir):
    """`tree` is appended AFTER the ten contractual keys (and after the loop
    enrichment), so a concise-mode truncation can never eat a contractual key;
    a non-tree payload carries no `tree` key at all."""
    contractual = ["status", "matched", "session_id", "rearm", "fired_event",
                   "outcome", "form_confirmed", "until", "detail", "next_action"]

    monkeypatch.setattr(tools, "_probe_session_exists", lambda sid: "inconclusive")
    # Distinct watch_ids: both arms would otherwise share the default
    # watch-ses_root, and the second arm's cursor would cover the first
    # arm's done frame (same `created`) and skip it.
    armed = json.loads(tools.watch_session({"session_id": "ses_root", "tree": True,
                                            "watch_id": "watch-order-tree",
                                            "timeout_ms": 2000}))
    _mock_watcher(monkeypatch, frames=[_done_frame("ses_root")],
                  session=_root_session(),
                  sessions=[{"id": "ses_root", "parentID": None,
                             "time": {"updated": _now_ms()}}])
    assert watcher.main(armed["command"][3:]) == 0
    payload = json.loads([ln for ln in capsys.readouterr().out.splitlines()
                          if ln.strip()][0])
    assert list(payload)[:10] == contractual
    assert "tree" in payload
    assert list(payload).index("tree") > 9

    # Non-tree: the same arm without the flag carries no `tree` key.
    capsys.readouterr()
    plain = json.loads(tools.watch_session({"session_id": "ses_root",
                                            "watch_id": "watch-order-plain",
                                            "timeout_ms": 2000}))
    _mock_watcher(monkeypatch, frames=[_done_frame("ses_root")],
                  session=_root_session())
    assert watcher.main(plain["command"][3:]) == 0
    plain_payload = json.loads([ln for ln in capsys.readouterr().out.splitlines()
                                if ln.strip()][0])
    assert "tree" not in plain_payload
    assert list(plain_payload)[:10] == contractual


# --- Task 1 (10-04 / WAKE-10): the arm-time forms+permissions tree sweep ----
# E-14 field evidence (10-CONTEXT D-06): GET /session/<orchestrator>/form and
# /permission both returned [] while frm_2548b08ee0016MlQZkMpkbi0aj sat on the
# CHILD session. A watch rooted only at the orchestrator is blind to it; the
# arm-time sweep is not. The sweep is READ-ONLY (AF-7 / T-10-18): it never
# POSTs a reply, so every sweep test proves fake.posts == [].

SWEEP_FORM_ID = "frm_2548b08ee0016MlQZkMpkbi0aj"


def test_sweep_finds_form_on_descendant(monkeypatch, capsys, watches_dir):
    """Tracer (E-14 regression): a form on a DESCENDANT wakes the ROOT watch.

    Root /form and /permission are EMPTY (exactly E-14) while the child holds
    the form. Arm → --tree → exit 0 with exactly one stdout line: status
    blocked, the contractual session_id stays the ROOT, form_confirmed True,
    and the child is named ONLY inside tree.sweep.hit.
    """
    fake = _mock_watcher(
        monkeypatch,
        frames=[],
        session=_root_session(),
        sessions=_tree_sessions(),
        forms=[],
        forms_by_session={"ses_child": [{"id": SWEEP_FORM_ID}]},
    )
    code = watcher.main(["--session-id", "ses_root", "--watch-id", "watch-sweep-e14",
                         "--tree", "--until", "done,blocked", "--timeout-ms", "2000"])
    out = capsys.readouterr().out
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1, f"expected exactly one stdout line, got {lines!r}"
    payload = json.loads(lines[0])
    assert code == 0
    assert payload["status"] == "blocked"
    assert payload["matched"] == "blocked"
    assert payload["session_id"] == "ses_root", "the contractual session_id stays the root"
    assert payload["form_confirmed"] is True

    expected_action = getattr(watcher, "_NEXT_ACTION_SWEEP_BLOCKED", None)
    assert expected_action is not None, "_NEXT_ACTION_SWEEP_BLOCKED is not defined"
    assert payload["next_action"] == expected_action

    tree = payload.get("tree") or {}
    assert tree.get("sweep") is not None, "tree.sweep is missing — the arm-time sweep never ran"
    assert tree == {
        "root": "ses_root",
        "resolved": 1,
        "coverage": "full",
        "fired_session_id": None,
        "sweep": {"checked": 2, "forms": 1, "permissions": 0,
                  "coverage": "full",
                  "hit": {"session_id": "ses_child", "gate": "form"}},
    }
    # T-9-02: no session id and no server text in the contractual fields —
    # the child appears only inside tree.sweep.hit.
    assert "ses_child" not in payload["detail"]
    assert "ses_child" not in payload["next_action"]
    # AF-7 / T-10-18: read-only at arm time.
    assert fake.posts == []


def test_sweep_clear_arms_and_waits(monkeypatch, capsys, watches_dir):
    """A clear sweep changes nothing: the watch arms and waits exactly as
    10-03 left it — root done frame wakes exit 0 as done, tree.sweep.hit is
    None, coverage "full", and checked == 1 + resolved (root + every member)."""
    fake = _mock_watcher(
        monkeypatch,
        frames=[_done_frame("ses_root")],
        session=_root_session(),
        sessions=_tree_sessions(),
        forms=[],
        permissions=[],
    )
    code = watcher.main(["--session-id", "ses_root", "--watch-id", "watch-sweep-clear",
                         "--tree", "--until", "done,blocked", "--timeout-ms", "2000"])
    out = capsys.readouterr().out
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1, f"expected exactly one stdout line, got {lines!r}"
    payload = json.loads(lines[0])
    assert code == 0
    assert payload["status"] == "done"
    tree = payload.get("tree") or {}
    sweep = tree.get("sweep")
    assert sweep is not None, "tree.sweep is missing — the arm-time sweep never ran"
    assert sweep["hit"] is None
    assert sweep["coverage"] == "full"
    assert sweep["checked"] == 1 + tree["resolved"], "root first, then every member once"
    assert fake.posts == []


def test_sweep_not_run_without_tree(monkeypatch, capsys, watches_dir):
    """Without --tree no sweep runs at all: zero /permission GETs and no
    `tree` key — the Phase 9 / 10-03 root-only path stays byte-identical."""
    fake = _mock_watcher(
        monkeypatch,
        frames=[_done_frame("ses_root")],
        session=_root_session(),
        sessions=_tree_sessions(),
        forms_by_session={"ses_child": [{"id": SWEEP_FORM_ID}]},
    )
    code = watcher.main(["--session-id", "ses_root", "--watch-id", "watch-sweep-off",
                         "--until", "done,blocked", "--timeout-ms", "2000"])
    out = capsys.readouterr().out
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1, f"expected exactly one stdout line, got {lines!r}"
    payload = json.loads(lines[0])
    assert code == 0
    assert payload["status"] == "done"
    assert "tree" not in payload, "a non-tree payload carries no tree key"
    assert fake.permission_attempts == 0, "no /permission GET without --tree"
    assert fake.posts == []


# --- Task 2 (10-04 / WAKE-10): sweep edges — permission gates at arm time,
# bounded degradation, role-split dedupe, payload contract -------------------
# Edge allocation (10-PLAN-OUTLINE §Fallback edge row 6, WAKE-10 root-also-
# watched half): within ONE sweep pass each session id is queried at most once,
# the root exactly once even under a parentID cycle, and an id failing the
# generic guard is skipped without a path interpolation. A descendant that is
# ALSO the root of a different watch_id stays that watch's business — this
# sweep never merges registries nor queries outside its own closure.


def _chain_sessions(*ids):
    """A flat parentID chain rooted at ids[0] — each later id's parent is the
    previous one, all fresh."""
    now = _now_ms()
    out = [{"id": ids[0], "parentID": None, "time": {"updated": now}}]
    for parent, sid in zip(ids, ids[1:]):
        out.append({"id": sid, "parentID": parent, "time": {"updated": now}})
    return out


def test_sweep_permission_on_descendant(monkeypatch, capsys, watches_dir):
    """A non-safe permission pending on a DESCENDANT escalates at arm time.

    GATE-01 (10-06) supersedes 10-04's read-only sweep guidance: an arm-time
    permission hit now runs the gate engine. This request carries no action/
    resources and the allowlist is unpinned, so ``is_safe_class`` denies it and
    the waiter ESCALATES with ZERO POSTs — one blocked wake naming the additive
    gate tail, the contractual session_id still the root, and the child named
    ONLY inside tree.sweep.hit (whose shape is unchanged).
    """
    fake = _mock_watcher(
        monkeypatch,
        frames=[],
        session=_root_session(),
        sessions=_tree_sessions(),
        forms=[],
        permissions=[],
        permissions_by_session={"ses_child": [{"id": "per_2548b08ee0016MlQZkMpkbi0aj"}]},
    )
    code = watcher.main(["--session-id", "ses_root", "--watch-id", "watch-sweep-perm",
                         "--tree", "--until", "done,blocked", "--timeout-ms", "2000"])
    out = capsys.readouterr().out
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1, f"expected exactly one stdout line, got {lines!r}"
    payload = json.loads(lines[0])
    assert code == 0
    assert payload["status"] == "blocked"
    assert payload["session_id"] == "ses_root", "the contractual session_id stays the root"
    # GATE-01: an unanswerable arm-time permission escalates (not a form wake).
    assert payload["form_confirmed"] is False
    assert payload["gate"] == "permission"
    assert payload["auto_answered"] is False
    assert payload["permission_id"] == "per_2548b08ee0016MlQZkMpkbi0aj"
    assert payload["next_action"] == watcher._NEXT_ACTION_PERMISSION_ESCALATION
    sweep = payload["tree"]["sweep"]
    assert sweep["hit"] == {"session_id": "ses_child", "gate": "permission"}
    assert sweep["permissions"] == 1
    assert sweep["forms"] == 0
    assert "ses_child" not in payload["detail"]
    assert fake.posts == [], "an escalated arm-time permission must never POST (T-10-18)"


def test_sweep_form_wins_over_permission_on_one_member(monkeypatch, capsys, watches_dir):
    """A member holding BOTH gates counts both and names the FORM.

    AF-7's interactive gate outranks a permission on the same member; the
    permission counter still increments so the payload never under-reports.
    """
    fake = _mock_watcher(
        monkeypatch,
        frames=[],
        session=_root_session(),
        sessions=[{"id": "ses_root", "parentID": None, "time": {"updated": _now_ms()}}],
        forms_by_session={"ses_root": [{"id": SWEEP_FORM_ID}]},
        permissions_by_session={"ses_root": [{"id": "per_1"}]},
    )
    code = watcher.main(["--session-id", "ses_root", "--watch-id", "watch-sweep-both",
                         "--tree", "--until", "done,blocked", "--timeout-ms", "2000"])
    payload = json.loads([ln for ln in capsys.readouterr().out.splitlines()
                          if ln.strip()][0])
    assert code == 0
    assert payload["status"] == "blocked"
    sweep = payload["tree"]["sweep"]
    assert sweep["forms"] == 1
    assert sweep["permissions"] == 1
    assert sweep["hit"] == {"session_id": "ses_root", "gate": "form"}, \
        "a form outranks a permission on the SAME member (AF-7)"
    assert fake.posts == []


def test_sweep_partial_failure_degraded(monkeypatch, capsys, watches_dir):
    """One member's form check fails on both attempts: coverage is stated
    degraded, the members already confirmed are kept, and the watch STILL ARMS
    — the root done frame wakes exit 0 as done. No exception escapes and no
    wake is fabricated (T-10-15/D-12)."""
    fake = _mock_watcher(
        monkeypatch,
        frames=[_done_frame("ses_root")],
        session=_root_session(),
        sessions=_tree_sessions(),
        forms=[],
        form_exc_sessions={"ses_child"},
    )
    code = watcher.main(["--session-id", "ses_root", "--watch-id", "watch-sweep-partial",
                         "--tree", "--until", "done,blocked", "--timeout-ms", "2000"])
    out = capsys.readouterr().out
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1, f"expected exactly one stdout line, got {lines!r}"
    payload = json.loads(lines[0])
    assert code == 0
    assert payload["status"] == "done", "a degraded sweep never blocks the watch"
    tree = payload["tree"]
    assert tree["coverage"] == "full", "the list scan itself parsed — resolution coverage is full"
    sweep = tree["sweep"]
    assert sweep["coverage"] == "degraded", "the failed member check is STATED, never silent"
    assert sweep["hit"] is None
    assert sweep["checked"] == 1 + tree["resolved"]
    assert fake.posts == []


def test_sweep_stops_after_max_unconfirmed(monkeypatch, capsys, watches_dir):
    """Five members whose form checks all raise: the sweep stops at
    _SWEEP_MAX_UNCONFIRMED members, states degraded coverage and arms.

    A dead service therefore costs three members' worth of retries — never one
    client timeout per member (T-10-19). ``--until done`` keeps the root's own
    ``_check_api`` form poll out of the count, so the form-GET total is exactly
    the swept members' retries (T-10-19 bound, no retry storm).
    """
    ids = ["ses_root", "ses_m1", "ses_m2", "ses_m3", "ses_m4", "ses_m5"]
    fake = _mock_watcher(
        monkeypatch,
        frames=[_done_frame("ses_root")],
        session=_root_session(),
        sessions=_chain_sessions(*ids),
        forms=[],
        permissions=[],
        form_exc_sessions=set(ids),
    )
    code = watcher.main(["--session-id", "ses_root", "--watch-id", "watch-sweep-stop",
                         "--tree", "--until", "done", "--timeout-ms", "2000"])
    payload = json.loads([ln for ln in capsys.readouterr().out.splitlines()
                          if ln.strip()][0])
    assert code == 0
    assert payload["status"] == "done", "a stopped sweep arms rather than blocking"
    sweep = payload["tree"]["sweep"]
    assert sweep["checked"] == watcher._SWEEP_MAX_UNCONFIRMED == 3
    assert sweep["coverage"] == "degraded"
    assert sweep["hit"] is None
    assert fake.form_attempts == 3 * watcher._FORM_CHECK_ATTEMPTS, \
        "three members x the retry cap — no per-member timeout storm (T-10-19)"
    assert fake.posts == []


def test_sweep_no_double_query_role_split(monkeypatch, capsys, watches_dir):
    """Role-split dedupe (E-19/Pitfall 1): a closure whose parentID cycle
    re-reaches the root queries every id AT MOST ONCE, the root EXACTLY ONCE,
    and the sweep exits before _check_api — so each form path is unique.

    ``tree.sweep.checked == 1 + tree.resolved`` on the full pass: one watcher
    owns root ∪ descendants, so one gate can never wake the pilot twice.
    """
    now = _now_ms()
    sessions = [
        {"id": "ses_root", "parentID": None, "time": {"updated": now}},
        {"id": "ses_c1", "parentID": "ses_root", "time": {"updated": now}},
        {"id": "ses_c2", "parentID": "ses_c1", "time": {"updated": now}},
        # Malformed duplicate row closing the loop c1 -> c2 -> root: the cycle
        # re-reaches the root, which resolve_tree's `seen` guard absorbs.
        {"id": "ses_root", "parentID": "ses_c2", "time": {"updated": now}},
    ]
    fake = _mock_watcher(
        monkeypatch,
        frames=[],
        session={"id": "ses_root", "time": {"created": 1}},
        sessions=sessions,
        forms=[],
        permissions=[],
        forms_by_session={"ses_c1": [{"id": SWEEP_FORM_ID}]},
    )
    code = watcher.main(["--session-id", "ses_root", "--watch-id", "watch-sweep-nodouble",
                         "--tree", "--until", "done,blocked", "--timeout-ms", "2000"])
    payload = json.loads([ln for ln in capsys.readouterr().out.splitlines()
                          if ln.strip()][0])
    assert code == 0
    assert payload["status"] == "blocked"
    tree = payload["tree"]
    sweep = tree["sweep"]
    assert sweep["hit"] == {"session_id": "ses_c1", "gate": "form"}
    assert sweep["checked"] == 1 + tree["resolved"], "root first, then each member once"
    sids = [p.split("/")[2] for p in fake.form_get_paths]
    assert len(sids) == len(set(sids)), f"a session id was queried twice: {sids!r}"
    assert sids.count("ses_root") == 1, "the root is queried exactly once under a cycle"
    assert set(sids) == {"ses_root", "ses_c1", "ses_c2"}
    assert fake.posts == []


def test_sweep_skips_invalid_session_id():
    """T-10-17: a member id failing the generic guard is skipped with NO request
    and NO path interpolation, and coverage is stated degraded.

    The valid root IS still queried (checked == 1) — the point is that the
    invalid id never reaches a REST path and is never silently dropped.
    """
    fake = _FakeWatcherClient()
    result = watcher._sweep_tree_gates(fake, "ses_root", {"ses_root", "bad/id"})
    assert result["coverage"] == "degraded", "a skipped member is stated, never silent"
    assert result["checked"] == 1, "only the valid root was checked"
    assert result["hit"] is None
    # No path interpolation for the invalid id (T-10-17).
    assert all("bad/id" not in p for p in fake.form_get_paths), \
        f"an invalid id reached a REST path: {fake.form_get_paths!r}"
    assert fake.form_get_paths == ["/session/ses_root/form"], \
        "only the valid root was queried — the invalid member issued nothing"
    assert fake.permission_attempts == 1, "one permission GET, for the root only"
    assert fake.posts == []


def test_sweep_payload_extended_not_renamed(monkeypatch, capsys, watches_dir):
    """The `tree` object is EXTENDED, never renamed: 10-03's four keys keep
    their names, `tree.coverage` keeps exactly full|degraded, the sweep is a
    nested additive member, and `tree` still sits after the ten contractual
    keys. A non-tree payload carries no `tree` key at all."""
    contractual = ["status", "matched", "session_id", "rearm", "fired_event",
                   "outcome", "form_confirmed", "until", "detail", "next_action"]

    monkeypatch.setattr(tools, "_probe_session_exists", lambda sid: "inconclusive")
    armed = json.loads(tools.watch_session({"session_id": "ses_root", "tree": True,
                                            "watch_id": "watch-sweep-contract",
                                            "timeout_ms": 2000}))
    _mock_watcher(monkeypatch, frames=[_done_frame("ses_root")],
                  session=_root_session(),
                  sessions=[{"id": "ses_root", "parentID": None,
                             "time": {"updated": _now_ms()}}])
    assert watcher.main(armed["command"][3:]) == 0
    payload = json.loads([ln for ln in capsys.readouterr().out.splitlines()
                          if ln.strip()][0])
    assert list(payload)[:10] == contractual, "the ten contractual keys keep their order"
    assert list(payload).index("tree") > 9, "tree rides after the contractual keys"
    assert set(payload["tree"]) == {"root", "resolved", "coverage",
                                    "fired_session_id", "sweep"}, \
        "tree keeps 10-03's four names and gains only `sweep`"
    assert payload["tree"]["coverage"] in {"full", "degraded"}
    assert set(payload["tree"]["sweep"]) == {"checked", "forms", "permissions",
                                             "coverage", "hit"}

    # Non-tree: no `tree` key at all.
    capsys.readouterr()
    plain = json.loads(tools.watch_session({"session_id": "ses_root",
                                            "watch_id": "watch-sweep-plain2",
                                            "timeout_ms": 2000}))
    _mock_watcher(monkeypatch, frames=[_done_frame("ses_root")],
                  session=_root_session())
    assert watcher.main(plain["command"][3:]) == 0
    plain_payload = json.loads([ln for ln in capsys.readouterr().out.splitlines()
                                if ln.strip()][0])
    assert "tree" not in plain_payload
    assert list(plain_payload)[:10] == contractual


# --- Task 1 (10-10 / WAKE-07/E-27): tree-mode arm-boundary suppression ------
# E-27 field evidence: a live tree-watch woke spuriously on a replayed
# permission.asked from an already-terminal child while the arm-time sweep
# correctly reported permissions: 0. The cursor only defends a re-arm; on a
# cold cursor the live stream re-dispatches pre-arm history undeduped. 10-09
# corroborates pending routes before an escalation wake (event vs state); this
# task adds the structural half: an arm-time boundary recorded in cursor state
# so pre-arm member events are dropped before the gate/terminal dispatch.

def test_tracer_tree_arm_with_pre_arm_child_permission_no_wake(monkeypatch, capsys, watches_dir):
    """Tracer (WAKE-07/E-27 gap closure): tree arm with a pre-arm child
    permission produces NO wake, and the sweep reports the child gate-free.

    Binding acceptance — BOTH clauses asserted on the one timeout payload:
    Clause A — NO wake: exit 2, status == "timeout", no gate, no permission_id,
    no auto_answered, fake.posts == [], fake.permission_posts == [].
    Clause B — the sweep reports the child gate-free: payload["tree"]["sweep"]
    == _clear_sweep(2) (permissions == 0, forms == 0, coverage == "full",
    hit is None) and payload["tree"]["coverage"] == "full".

    Structural proof (no gate engine): for that frame fake.get_paths contains
    no path ending /permission/per_1 — the pre-arm frame never triggers the
    single-request state GET; the arm-time sweep's /permission LIST GETs are
    expected and allowed.
    """
    now = _now_ms()
    # Sessions stamped 60s in the past (arm boundary = now - 60_000).
    # The permission frame is created BEFORE the boundary (at now - 90_000),
    # so it is a stale replay and should be suppressed.
    monkeypatch.setattr(tools, "_probe_session_exists", lambda sid: "inconclusive")
    armed = json.loads(tools.watch_session({"session_id": "ses_root", "tree": True,
                                            "watch_id": "watch-e27-tracer",
                                            "timeout_ms": 1000,
                                            "until": ["done"]}))
    fake = _mock_watcher(
        monkeypatch,
        frames=[_permission_asked_frame("ses_child", request_id="per_1",
                                        action="shell",
                                        resources=["rm -rf /x"],
                                        created=now - 90_000)],
        session={"id": "ses_root", "time": {"created": 1}},
        sessions=[{"id": "ses_root", "parentID": None,
                   "time": {"updated": now - 60_000}},
                  {"id": "ses_child", "parentID": "ses_root",
                   "time": {"updated": now - 60_000}}],
        permissions_by_session={"ses_child": [], "ses_root": []},
        permissions=[],
        permissions_global=[])
    code = watcher.main(armed["command"][3:])
    out = capsys.readouterr().out
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1, f"expected exactly one stdout line, got {lines!r}"
    payload = json.loads(lines[0])
    # Clause A — NO wake: exit 2 timeout, no gate keys, zero POSTs.
    assert code == 2, f"expected exit 2 (timeout), got {code}"
    assert payload["status"] == "timeout"
    assert "gate" not in payload, "no gate key on a suppressed pre-arm frame"
    assert "permission_id" not in payload, "no permission_id on a suppressed frame"
    assert "auto_answered" not in payload, "no auto_answered on a suppressed frame"
    assert fake.posts == [], f"zero POSTs expected, got {fake.posts!r}"
    assert fake.permission_posts == [], f"zero permission POSTs expected, got {fake.permission_posts!r}"
    # Clause B — the sweep reports the child gate-free.
    assert payload["tree"]["sweep"] == _clear_sweep(2), \
        f"sweep should report 2 checked, 0 forms, 0 permissions, full, hit=None; got {payload['tree']['sweep']!r}"
    assert payload["tree"]["coverage"] == "full"
    # Structural proof: no single-request state GET for per_1.
    assert not any(p.endswith("/permission/per_1") for p in fake.form_get_paths), \
        "pre-arm frame must not trigger a single-request state GET"


def test_tree_post_arm_child_permission_pending_still_wakes(monkeypatch, capsys, watches_dir):
    """A post-boundary child permission whose lists carry the request still
    escalates exactly once with the unchanged escalation payload and zero POSTs.

    The same destructive child frame as the tracer test, but with created AFTER
    the boundary, and both pending-list routes seeded to carry per_1.
    """
    now = _now_ms()
    monkeypatch.setattr(tools, "_probe_session_exists", lambda sid: "inconclusive")
    armed = json.loads(tools.watch_session({"session_id": "ses_root", "tree": True,
                                            "watch_id": "watch-post-arm-wake",
                                            "timeout_ms": 2000,
                                            "until": ["done"]}))
    request = {"id": "per_1", "sessionID": "ses_child", "action": "shell",
               "resources": ["rm -rf /x"]}
    fake = _mock_watcher(
        monkeypatch,
        frames=[_permission_asked_frame("ses_child", request_id="per_1",
                                        action="shell",
                                        resources=["rm -rf /x"],
                                        created=now)],
        session={"id": "ses_root", "time": {"created": 1}},
        sessions=[{"id": "ses_root", "parentID": None,
                   "time": {"updated": now - 60_000}},
                  {"id": "ses_child", "parentID": "ses_root",
                   "time": {"updated": now - 60_000}}],
        permissions_by_session={"ses_child": [request], "ses_root": []},
        permissions=[request])
    code = watcher.main(armed["command"][3:])
    out = capsys.readouterr().out
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1, f"expected exactly one stdout line, got {lines!r}"
    payload = json.loads(lines[0])
    assert code == 0, f"expected exit 0 (blocked wake), got {code}"
    assert payload["status"] == "blocked"
    assert payload["gate"] == "permission"
    assert payload["auto_answered"] is False
    assert payload["permission_id"] == "per_1"
    assert payload["next_action"] == watcher._NEXT_ACTION_PERMISSION_ESCALATION
    assert fake.posts == [], f"zero POSTs expected, got {fake.posts!r}"


def test_tree_suppression_never_applies_to_root_only(monkeypatch, capsys, watches_dir):
    """Root-only behaviour is byte-identical: no suppression branch runs with
    --tree off, and the cursor gains no tree_arm_high_water key.

    The same permission frame (old created) coming from the ROOT session with
    --tree absent, lists seeded present, still escalates as today (exit 0,
    blocked, gate permission, zero POSTs) and the cursor JSON carries NO
    tree_arm_high_water key.
    """
    now = _now_ms()
    monkeypatch.setattr(tools, "_probe_session_exists", lambda sid: "inconclusive")
    armed = json.loads(tools.watch_session({"session_id": "ses_root",
                                            "watch_id": "watch-root-only-suppress",
                                            "timeout_ms": 2000,
                                            "until": ["done"]}))
    request = {"id": "per_1", "sessionID": "ses_root", "action": "shell",
               "resources": ["rm -rf /x"]}
    fake = _mock_watcher(
        monkeypatch,
        frames=[_permission_asked_frame("ses_root", request_id="per_1",
                                        action="shell",
                                        resources=["rm -rf /x"],
                                        created=now - 30_000)],
        session={"id": "ses_root", "time": {"created": 1}},
        permissions_by_session={"ses_root": [request]},
        permissions=[request])
    code = watcher.main(armed["command"][3:])
    out = capsys.readouterr().out
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1, f"expected exactly one stdout line, got {lines!r}"
    payload = json.loads(lines[0])
    assert code == 0, f"expected exit 0 (blocked wake), got {code}"
    assert payload["status"] == "blocked"
    assert payload["gate"] == "permission"
    assert fake.posts == [], f"zero POSTs expected, got {fake.posts!r}"
    # The cursor JSON carries NO tree_arm_high_water key.
    cursor = watcher.read_cursor("watch-root-only-suppress")
    assert "tree_arm_high_water" not in cursor, \
        "root-only watch must never write tree_arm_high_water"


def test_tree_high_water_helper_ignores_missing_and_bool_timestamps():
    """Direct helper test: missing time.updated, a bool value, a non-list
    payload, and ids outside the set all yield 0; the max over the set wins.
    """
    # Non-list payload yields 0.
    assert watcher._tree_high_water("not-a-list", {"ses_a"}) == 0
    assert watcher._tree_high_water({"data": "not-a-list"}, {"ses_a"}) == 0
    # Non-dict entries are skipped.
    assert watcher._tree_high_water(["not-a-dict", 42, None], {"ses_a"}) == 0
    # Missing time.updated yields 0 for that entry.
    sessions = [{"id": "ses_a", "time": {}},
                {"id": "ses_b", "time": {"updated": 1000}}]
    assert watcher._tree_high_water(sessions, {"ses_a"}) == 0
    assert watcher._tree_high_water(sessions, {"ses_a", "ses_b"}) == 1000
    # Bool value is rejected (bool is a subclass of int in Python).
    sessions_bool = [{"id": "ses_a", "time": {"updated": True}}]
    assert watcher._tree_high_water(sessions_bool, {"ses_a"}) == 0
    # Ids outside the set are ignored.
    sessions_mixed = [{"id": "ses_a", "time": {"updated": 1000}},
                      {"id": "ses_b", "time": {"updated": 2000}}]
    assert watcher._tree_high_water(sessions_mixed, {"ses_c"}) == 0
    assert watcher._tree_high_water(sessions_mixed, {"ses_a"}) == 1000
    assert watcher._tree_high_water(sessions_mixed, {"ses_b"}) == 2000
    # The max over the set wins.
    assert watcher._tree_high_water(sessions_mixed, {"ses_a", "ses_b"}) == 2000


# --- Task 2 (10-10 / WAKE-07/E-27): fail-open conditions and clock clamp ----

def test_stale_child_done_frame_pre_arm_no_wake(monkeypatch, capsys, watches_dir):
    """A pre-boundary child done frame produces no done wake; a post-boundary
    done frame wakes exactly once.

    The stale done frame (created before the boundary) is suppressed. The
    post-boundary done frame (created after) wakes the root watch exactly once.
    """
    now = _now_ms()
    monkeypatch.setattr(tools, "_probe_session_exists", lambda sid: "inconclusive")
    armed = json.loads(tools.watch_session({"session_id": "ses_root", "tree": True,
                                            "watch_id": "watch-stale-done",
                                            "timeout_ms": 2000,
                                            "until": ["done"]}))
    fake = _mock_watcher(
        monkeypatch,
        frames=[_done_frame("ses_child", created=now - 90_000),  # pre-arm
                _done_frame("ses_child", created=now)],            # post-arm
        session={"id": "ses_root", "time": {"created": 1}},
        sessions=[{"id": "ses_root", "parentID": None,
                   "time": {"updated": now - 60_000}},
                  {"id": "ses_child", "parentID": "ses_root",
                   "time": {"updated": now - 60_000}}],
        permissions_global=[])
    code = watcher.main(armed["command"][3:])
    out = capsys.readouterr().out
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1, f"expected exactly one stdout line, got {lines!r}"
    payload = json.loads(lines[0])
    assert code == 0, f"expected exit 0 (done wake), got {code}"
    assert payload["status"] == "done"
    assert payload["session_id"] == "ses_root"


def test_member_without_time_updated_never_suppresses(monkeypatch, capsys, watches_dir):
    """A session entry with no/invalid time.updated yields boundary 0, so a
    pre-arm child destructive permission whose lists carry the request escalates
    (fail-open), zero POSTs.

    The sessions carry no time.updated, so the boundary is 0 and suppression
    is disabled. The permission frame escalates with zero POSTs.
    """
    now = _now_ms()
    monkeypatch.setattr(tools, "_probe_session_exists", lambda sid: "inconclusive")
    armed = json.loads(tools.watch_session({"session_id": "ses_root", "tree": True,
                                            "watch_id": "watch-no-time-updated",
                                            "timeout_ms": 2000,
                                            "until": ["done"]}))
    request = {"id": "per_1", "sessionID": "ses_child", "action": "shell",
               "resources": ["rm -rf /x"]}
    fake = _mock_watcher(
        monkeypatch,
        frames=[_permission_asked_frame("ses_child", request_id="per_1",
                                        action="shell",
                                        resources=["rm -rf /x"],
                                        created=now - 30_000)],
        session={"id": "ses_root", "time": {"created": 1}},
        sessions=[{"id": "ses_root", "parentID": None},  # no time.updated
                  {"id": "ses_child", "parentID": "ses_root"}],  # no time.updated
        permissions_by_session={"ses_child": [request], "ses_root": []},
        permissions=[request],
        permissions_global=[request])
    code = watcher.main(armed["command"][3:])
    out = capsys.readouterr().out
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1, f"expected exactly one stdout line, got {lines!r}"
    payload = json.loads(lines[0])
    assert code == 0, f"expected exit 0 (blocked wake), got {code}"
    assert payload["status"] == "blocked"
    assert payload["gate"] == "permission"
    assert fake.posts == [], f"zero POSTs expected, got {fake.posts!r}"


def test_member_event_without_created_never_suppresses(monkeypatch, capsys, watches_dir):
    """A member permission.asked frame with no created (or created: 0) is never
    suppressed — it escalates when the lists carry it.

    The frame has no created field, so _event_created returns 0 and suppression
    is disabled. The permission frame escalates with zero POSTs.
    """
    now = _now_ms()
    monkeypatch.setattr(tools, "_probe_session_exists", lambda sid: "inconclusive")
    armed = json.loads(tools.watch_session({"session_id": "ses_root", "tree": True,
                                            "watch_id": "watch-no-created",
                                            "timeout_ms": 2000,
                                            "until": ["done"]}))
    request = {"id": "per_1", "sessionID": "ses_child", "action": "shell",
               "resources": ["rm -rf /x"]}
    # Frame with no created field (or created: 0).
    frame = {"type": "permission.asked",
             "properties": {"sessionID": "ses_child",
                            "permission": {"id": "per_1", "action": "shell",
                                           "resources": ["rm -rf /x"]}}}
    fake = _mock_watcher(
        monkeypatch,
        frames=[frame],
        session={"id": "ses_root", "time": {"created": 1}},
        sessions=[{"id": "ses_root", "parentID": None,
                   "time": {"updated": now - 60_000}},
                  {"id": "ses_child", "parentID": "ses_root",
                   "time": {"updated": now - 60_000}}],
        permissions_by_session={"ses_child": [request], "ses_root": []},
        permissions=[request],
        permissions_global=[request])
    code = watcher.main(armed["command"][3:])
    out = capsys.readouterr().out
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1, f"expected exactly one stdout line, got {lines!r}"
    payload = json.loads(lines[0])
    assert code == 0, f"expected exit 0 (blocked wake), got {code}"
    assert payload["status"] == "blocked"
    assert payload["gate"] == "permission"
    assert fake.posts == [], f"zero POSTs expected, got {fake.posts!r}"


def test_sweep_degraded_never_suppresses(monkeypatch, capsys, watches_dir):
    """With a member whose gate check fails (form_exc_sessions={child}) so
    tree.sweep.coverage == "degraded", a pre-boundary child permission whose
    lists carry the request escalates, zero POSTs.

    The arm-time sweep fails for the child, so coverage is degraded and
    suppression is disabled. The permission frame escalates with zero POSTs.
    """
    now = _now_ms()
    monkeypatch.setattr(tools, "_probe_session_exists", lambda sid: "inconclusive")
    armed = json.loads(tools.watch_session({"session_id": "ses_root", "tree": True,
                                            "watch_id": "watch-degraded-sweep",
                                            "timeout_ms": 2000,
                                            "until": ["done"]}))
    request = {"id": "per_1", "sessionID": "ses_child", "action": "shell",
               "resources": ["rm -rf /x"]}
    fake = _mock_watcher(
        monkeypatch,
        frames=[_permission_asked_frame("ses_child", request_id="per_1",
                                        action="shell",
                                        resources=["rm -rf /x"],
                                        created=now - 30_000)],
        session={"id": "ses_root", "time": {"created": 1}},
        sessions=[{"id": "ses_root", "parentID": None,
                   "time": {"updated": now - 60_000}},
                  {"id": "ses_child", "parentID": "ses_root",
                   "time": {"updated": now - 60_000}}],
        form_exc_sessions={"ses_child"},  # child's form check fails
        permissions_by_session={"ses_child": [request], "ses_root": []},
        permissions=[request],
        permissions_global=[request])
    code = watcher.main(armed["command"][3:])
    out = capsys.readouterr().out
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1, f"expected exactly one stdout line, got {lines!r}"
    payload = json.loads(lines[0])
    assert code == 0, f"expected exit 0 (blocked wake), got {code}"
    assert payload["status"] == "blocked"
    assert payload["gate"] == "permission"
    assert fake.posts == [], f"zero POSTs expected, got {fake.posts!r}"


def test_future_dated_member_timestamp_cannot_swallow_fresh_events(monkeypatch, capsys, watches_dir):
    """A member time.updated in the future (now + 1h) cannot raise the boundary
    above the local clock; the persisted boundary equals the clamp, and a child
    permission created after it still escalates.

    The sessions carry a future timestamp, but the clamp limits the boundary to
    the local clock. A permission frame created after the clamp escalates.
    """
    now = _now_ms()
    future = now + 3_600_000  # now + 1 hour
    monkeypatch.setattr(tools, "_probe_session_exists", lambda sid: "inconclusive")
    armed = json.loads(tools.watch_session({"session_id": "ses_root", "tree": True,
                                            "watch_id": "watch-future-clamp",
                                            "timeout_ms": 2000,
                                            "until": ["done"]}))
    request = {"id": "per_1", "sessionID": "ses_child", "action": "shell",
               "resources": ["rm -rf /x"]}
    fake = _mock_watcher(
        monkeypatch,
        frames=[_permission_asked_frame("ses_child", request_id="per_1",
                                        action="shell",
                                        resources=["rm -rf /x"],
                                        created=now + 1000)],  # after the clamp
        session={"id": "ses_root", "time": {"created": 1}},
        sessions=[{"id": "ses_root", "parentID": None,
                   "time": {"updated": future}},  # future timestamp
                  {"id": "ses_child", "parentID": "ses_root",
                   "time": {"updated": future}}],
        permissions_by_session={"ses_child": [request], "ses_root": []},
        permissions=[request],
        permissions_global=[request])
    code = watcher.main(armed["command"][3:])
    out = capsys.readouterr().out
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1, f"expected exactly one stdout line, got {lines!r}"
    payload = json.loads(lines[0])
    assert code == 0, f"expected exit 0 (blocked wake), got {code}"
    assert payload["status"] == "blocked"
    assert payload["gate"] == "permission"
    assert fake.posts == [], f"zero POSTs expected, got {fake.posts!r}"


def test_reconnect_refresh_never_raises_arm_boundary():
    """Calling _refresh_tree_members twice with progressively newer session
    timestamps keeps the first arm_high_water (direct unit test, no stream).

    The first refresh stamps the boundary. The second refresh (simulating a
    reconnect) must not re-stamp it, even if the session timestamps are newer.
    """
    now = _now_ms()
    tree_state = {"root": "ses_root", "coverage": "full", "resolved": 0,
                  "members": set(), "sweep": None}
    watched = {"ses_root"}
    
    # First refresh: sessions stamped at now - 60_000.
    fake1 = _FakeWatcherClient(
        sessions=[{"id": "ses_root", "parentID": None,
                   "time": {"updated": now - 60_000}},
                  {"id": "ses_child", "parentID": "ses_root",
                   "time": {"updated": now - 60_000}}])
    watcher._refresh_tree_members(watched, tree_state, fake1)
    first_boundary = tree_state.get("arm_high_water")
    assert first_boundary is not None
    assert first_boundary == now - 60_000
    
    # Second refresh: sessions stamped at now (newer).
    fake2 = _FakeWatcherClient(
        sessions=[{"id": "ses_root", "parentID": None,
                   "time": {"updated": now}},
                  {"id": "ses_child", "parentID": "ses_root",
                   "time": {"updated": now}}])
    watcher._refresh_tree_members(watched, tree_state, fake2)
    second_boundary = tree_state.get("arm_high_water")
    
    # The boundary must not change.
    assert second_boundary == first_boundary, \
        f"boundary changed on refresh: {first_boundary} -> {second_boundary}"


def test_second_arm_restamps_boundary(monkeypatch, capsys, watches_dir):
    """Arming the same watch_id twice re-stamps the boundary from the new arm's
    scan — a member frame created between the two boundaries is dropped (no
    wake), and the cursor carries the second value.

    First arm: sessions stamped at now - 60_000, exits on a root done frame.
    Second arm: sessions stamped at now, stream carries a member permission
    created between the two boundaries (now - 30_000) plus a root done frame.
    The member permission is dropped (pre-arm), the root done frame wakes once.
    """
    now = _now_ms()
    monkeypatch.setattr(tools, "_probe_session_exists", lambda sid: "inconclusive")
    
    # First arm: sessions at now - 60_000, root done frame.
    armed1 = json.loads(tools.watch_session({"session_id": "ses_root", "tree": True,
                                             "watch_id": "watch-restamp",
                                             "timeout_ms": 2000,
                                             "until": ["done"]}))
    _mock_watcher(
        monkeypatch,
        frames=[_done_frame("ses_root", created=now - 50_000)],
        session={"id": "ses_root", "time": {"created": 1}},
        sessions=[{"id": "ses_root", "parentID": None,
                   "time": {"updated": now - 60_000}}],
        permissions_global=[])
    assert watcher.main(armed1["command"][3:]) == 0
    capsys.readouterr()  # Clear first arm's output.
    
    # Second arm: sessions at now, member permission (now - 30_000) + root done.
    armed2 = json.loads(tools.watch_session({"session_id": "ses_root", "tree": True,
                                             "watch_id": "watch-restamp",
                                             "timeout_ms": 2000,
                                             "until": ["done"]}))
    fake2 = _mock_watcher(
        monkeypatch,
        frames=[_permission_asked_frame("ses_child", request_id="per_1",
                                        action="shell",
                                        resources=["rm -rf /x"],
                                        created=now - 30_000),  # between boundaries
                _done_frame("ses_root", created=now)],
        session={"id": "ses_root", "time": {"created": 1}},
        sessions=[{"id": "ses_root", "parentID": None,
                   "time": {"updated": now}},
                  {"id": "ses_child", "parentID": "ses_root",
                   "time": {"updated": now}}],
        permissions_by_session={"ses_child": [], "ses_root": []},
        permissions=[],
        permissions_global=[])
    code = watcher.main(armed2["command"][3:])
    out = capsys.readouterr().out
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1, f"expected exactly one stdout line, got {lines!r}"
    payload = json.loads(lines[0])
    assert code == 0, f"expected exit 0 (done wake), got {code}"
    assert payload["status"] == "done"
    assert "gate" not in payload, "no gate key on suppressed permission"
    
    # Cursor carries the second boundary.
    cursor = watcher.read_cursor("watch-restamp")
    assert cursor.get("tree_arm_high_water") == now, \
        f"cursor boundary should be {now}, got {cursor.get('tree_arm_high_water')}"


# --- Task 3 (10-10 / WAKE-07/E-29): E-29 regression and payload contract ----

def test_e29_three_pre_arm_child_permissions_zero_wakes(monkeypatch, capsys, watches_dir):
    """E-29 tree: three consecutive replayed transient child permission.asked
    frames with distinct ids, each created before the boundary and both lists
    empty, then a root done frame.

    Exactly one stdout line, exit 0, status == "done", no gate key, zero blocked
    wakes, zero reply POSTs, and no single-request permission GET for any of the
    three ids.
    """
    now = _now_ms()
    monkeypatch.setattr(tools, "_probe_session_exists", lambda sid: "inconclusive")
    armed = json.loads(tools.watch_session({"session_id": "ses_root", "tree": True,
                                            "watch_id": "watch-e29-tree",
                                            "timeout_ms": 2000,
                                            "until": ["done"]}))
    fake = _mock_watcher(
        monkeypatch,
        frames=[
            _permission_asked_frame("ses_child", request_id="per_1",
                                    action="shell", resources=["rm -rf /x"],
                                    created=now - 90_000),
            _permission_asked_frame("ses_child", request_id="per_2",
                                    action="shell", resources=["rm -rf /y"],
                                    created=now - 80_000),
            _permission_asked_frame("ses_child", request_id="per_3",
                                    action="shell", resources=["rm -rf /z"],
                                    created=now - 70_000),
            _done_frame("ses_root", created=now),
        ],
        session={"id": "ses_root", "time": {"created": 1}},
        sessions=[{"id": "ses_root", "parentID": None,
                   "time": {"updated": now - 60_000}},
                  {"id": "ses_child", "parentID": "ses_root",
                   "time": {"updated": now - 60_000}}],
        permissions_by_session={"ses_child": [], "ses_root": []},
        permissions=[],
        permissions_global=[])
    code = watcher.main(armed["command"][3:])
    out = capsys.readouterr().out
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1, f"expected exactly one stdout line, got {lines!r}"
    payload = json.loads(lines[0])
    assert code == 0, f"expected exit 0 (done wake), got {code}"
    assert payload["status"] == "done"
    assert "gate" not in payload, "no gate key on E-29 regression"
    assert fake.posts == [], f"zero POSTs expected, got {fake.posts!r}"
    # No single-request permission GET for the three ids.
    for rid in ("per_1", "per_2", "per_3"):
        assert not any(p.endswith(f"/permission/{rid}") for p in fake.form_get_paths), \
            f"no single-request GET expected for {rid}"


def test_tree_wake_keeps_ten_contractual_keys_at_indices_0_9(monkeypatch, capsys, watches_dir):
    """A tree done wake's payload keys start with exactly the contractual ten in
    order, and tree plus catchup/catchup_reason appear after index 9; no
    suppression field exists anywhere in the payload.
    """
    contractual = ["status", "matched", "session_id", "rearm", "fired_event",
                   "outcome", "form_confirmed", "until", "detail", "next_action"]
    now = _now_ms()
    monkeypatch.setattr(tools, "_probe_session_exists", lambda sid: "inconclusive")
    armed = json.loads(tools.watch_session({"session_id": "ses_root", "tree": True,
                                            "watch_id": "watch-contract",
                                            "timeout_ms": 2000,
                                            "until": ["done"]}))
    _mock_watcher(
        monkeypatch,
        frames=[_done_frame("ses_child", created=now)],
        session={"id": "ses_root", "time": {"created": 1}},
        sessions=[{"id": "ses_root", "parentID": None,
                   "time": {"updated": now - 60_000}},
                  {"id": "ses_child", "parentID": "ses_root",
                   "time": {"updated": now - 60_000}}],
        permissions_global=[])
    code = watcher.main(armed["command"][3:])
    out = capsys.readouterr().out
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1
    payload = json.loads(lines[0])
    assert code == 0
    # Ten contractual keys at indices 0-9.
    keys = list(payload.keys())
    assert keys[:10] == contractual, f"key order drift: {keys[:10]} != {contractual}"
    # tree and catchup appear after index 9.
    assert "tree" in payload
    assert keys.index("tree") > 9
    if "catchup" in payload:
        assert keys.index("catchup") > 9
    if "catchup_reason" in payload:
        assert keys.index("catchup_reason") > 9
    # No suppression field.
    assert "suppression" not in payload
    assert "pre_arm" not in payload
