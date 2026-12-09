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
