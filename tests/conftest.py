import sys
from pathlib import Path
import pytest

# Plugin source lives in the repo (plugin/) and is the source of truth; the
# installed copy under ~/.hermes/plugins is a deployment of it. Import
# repo-first so tests always exercise the committed code.
REPO_PLUGIN_DIR = Path(__file__).resolve().parents[1] / "plugin"
INSTALLED_PLUGIN_DIR = Path.home() / ".hermes" / "plugins" / "hermes-opencode-bridge"
PLUGIN_DIR = REPO_PLUGIN_DIR if REPO_PLUGIN_DIR.is_dir() else INSTALLED_PLUGIN_DIR
sys.path.insert(0, str(PLUGIN_DIR))


@pytest.fixture
def fixture_service(tmp_path):
    p = tmp_path / "service.json"
    p.write_text('{"hostname":"127.0.0.1","password":"test-pw","env":{"X":"y"}}')
    return p


@pytest.fixture
def watches_dir(tmp_path, monkeypatch):
    """Isolate the watcher's on-disk state (registry + cursors) to tmp_path.

    Import watcher inside the fixture body: this module already inserted the
    repo plugin dir on sys.path at import time, and fixture-time import keeps
    test modules that never touch the watcher decoupled from it. watcher.py
    must read WATCHES_DIR as a module global at call time — never bind it as
    a default argument — for this monkeypatch to take effect.
    """
    import watcher

    p = tmp_path / "watches"
    # raising=False keeps the fixture loadable before watcher defines
    # WATCHES_DIR (RED phase); once the constant exists it is overridden and
    # restored exactly like any other monkeypatch.
    monkeypatch.setattr(watcher, "WATCHES_DIR", p, raising=False)
    return p
