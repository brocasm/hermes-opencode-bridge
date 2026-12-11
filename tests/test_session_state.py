"""Offline tests for plugin/session_state.py (WAKE-13, phase 13).

The single terminal predicate consumed by BOTH classifiers
(watcher._session_done and tools._api_session_status). The module under
test is pure stdlib — zero I/O, zero clock reads (D-01) — so these tests
need no fixtures beyond the repo-first plugin import.
"""
import sys
from pathlib import Path

# Plugin source lives in the repo (plugin/) and is the source of truth;
# import repo-first so tests always exercise the committed code (same
# discipline as tests/test_watcher.py).
REPO_PLUGIN_DIR = Path(__file__).resolve().parents[1] / "plugin"
INSTALLED_PLUGIN_DIR = Path.home() / ".hermes" / "plugins" / "hermes-opencode-bridge"
PLUGIN_DIR = REPO_PLUGIN_DIR if REPO_PLUGIN_DIR.is_dir() else INSTALLED_PLUGIN_DIR
sys.path.insert(0, str(PLUGIN_DIR))

import pytest  # noqa: E402


def test_w13_predicate_smoke():
    """W13-1 smoke (T1): strict idle > busy; equal, stale, never-ran and
    garbage inputs are never terminal."""
    import session_state

    # idle strictly after busy -> terminal
    assert session_state.is_terminal({"time": {"idle": 5, "busy": 3}}) is True
    # equal timestamps -> never terminal (R5)
    assert session_state.is_terminal({"time": {"idle": 5, "busy": 5}}) is False
    # stale pre-re-prompt idle (idle predates the latest busy) -> never terminal
    assert session_state.is_terminal({"time": {"idle": 3, "busy": 5}}) is False
    # never ran (only created) -> never terminal (R5)
    assert session_state.is_terminal({"time": {"created": 1}}) is False
    # garbage shapes -> never terminal, never raises
    assert session_state.is_terminal(None) is False
    assert session_state.is_terminal({}) is False
    assert session_state.is_terminal({"time": "x"}) is False
