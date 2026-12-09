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

from test_watcher import _done_frame, _mock_watcher  # noqa: E402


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
    """
    monkeypatch.setattr(tools, "_probe_session_exists", lambda sid: "inconclusive")
    _mock_watcher(monkeypatch,
                  frames=[_done_frame("ses_child")],
                  session={"id": "ses_root", "time": {"created": 1}},
                  sessions=_tree_sessions())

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
                               "coverage": "full", "fired_session_id": "ses_child"}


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
