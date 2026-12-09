"""Offline tests for the watch registry + cursor state (plugin/watcher.py).

Phase 10 (WAKE-07): the registry entry and the per-watch cursor are the disk
state that makes "delivered once" a property of the state dir, not of the
process lifetime. All state is isolated to a tmp dir by the ``watches_dir``
fixture (tests/conftest.py) — tests never touch the real
~/.local/state/hermes-opencode-bridge/watches/.
"""
import json
import sys
from pathlib import Path

# Plugin source lives in the repo (plugin/) and is the source of truth; import
# repo-first so a stale installed copy under ~/.hermes/plugins can never
# shadow the committed code (same rationale as test_watcher.py).
REPO_PLUGIN_DIR = Path(__file__).resolve().parents[1] / "plugin"
INSTALLED_PLUGIN_DIR = Path.home() / ".hermes" / "plugins" / "hermes-opencode-bridge"
PLUGIN_DIR = REPO_PLUGIN_DIR if REPO_PLUGIN_DIR.is_dir() else INSTALLED_PLUGIN_DIR
sys.path.insert(0, str(PLUGIN_DIR))

import watcher  # noqa: E402


def test_registry_entry_records_arm_fields(watches_dir):
    """Two arms of the same watch_id: one entry, generation 1 then 2."""
    entry1 = watcher.write_registry_entry(
        "watch-a", {"pid": 4242, "session_id": "ses_a", "tree_root": "ses_a",
                    "tree": False, "until": ["done"]})
    assert entry1["generation"] == 1
    assert entry1["status"] == "armed"

    entry2 = watcher.write_registry_entry(
        "watch-a", {"pid": 4343, "session_id": "ses_a", "tree_root": "ses_a",
                    "tree": False, "until": ["done"]})
    assert entry2["generation"] == 2
    assert entry2["status"] == "armed"

    reg = json.loads((watches_dir / "registry.json").read_text())
    assert isinstance(reg, dict)
    assert list(reg.keys()) == ["watch-a"]
    assert reg["watch-a"]["generation"] == 2
    assert reg["watch-a"]["pid"] == 4343
    assert isinstance(reg["watch-a"]["pid"], int)
    assert reg["watch-a"]["session_id"] == "ses_a"
    assert reg["watch-a"]["until"] == ["done"]
    assert reg["watch-a"]["tree"] is False
    assert isinstance(reg["watch-a"]["armed_at"], int)


def test_cursor_roundtrip_persists_seq(watches_dir):
    """write_cursor -> read_cursor preserves last_seq / last_created."""
    watcher.write_cursor("watch-a", {"session_id": "ses_a", "types": ["done"],
                                     "last_seq": 42,
                                     "last_created": 1796666807000})
    cur = watcher.read_cursor("watch-a")
    assert cur["last_seq"] == 42
    assert cur["last_created"] == 1796666807000
    assert cur["session_id"] == "ses_a"
    assert cur["types"] == ["done"]
    assert isinstance(cur["updated_at"], int)


def test_registry_empty_dir_reads_empty(watches_dir):
    """10-01 (T-10-03): an empty (or missing) watches dir reads as {}."""
    assert watcher.read_registry() == {}


def test_cursor_corrupt_file_starts_cold(watches_dir, monkeypatch):
    """10-01 (T-10-03): a corrupt cursor file reads as cold start (last_seq
    0) — never as "everything was already delivered" — and the following
    arm still delivers the next in-scope done event."""
    from test_watcher import _done_frame, _mock_watcher

    p = watches_dir / "watch-a.cursor.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("{not json", encoding="utf-8")
    cur = watcher.read_cursor("watch-a")
    assert cur["last_seq"] == 0
    assert cur["last_created"] == 0
    assert cur["session_id"] is None
    assert cur["types"] == []

    # The arm after corruption starts cold and delivers the done event.
    _mock_watcher(monkeypatch, frames=[_done_frame("ses_a")])
    assert watcher.main(["--session-id", "ses_a", "--watch-id", "watch-a",
                         "--until", "done", "--timeout-ms", "2000"]) == 0


def test_takeover_second_arm_displaces_first(watches_dir):
    """10-02 (WAKE-07/ROADMAP SC2, D-01): a second arm of the same watch_id
    REPLACES the entry — exactly one key, generation 2, the second call's
    pid. The displaced waiter observes the newer generation on its next
    event/fallback cycle and exits as a labeled `cancelled` non-event
    (end-to-end proof: test_tracer_takeover_displaced_exits_cancelled)."""
    entry1 = watcher.write_registry_entry(
        "watch-a", {"pid": 4242, "session_id": "ses_a", "tree_root": "ses_a",
                    "tree": False, "until": ["done", "blocked"]})
    entry2 = watcher.write_registry_entry(
        "watch-a", {"pid": 999999, "session_id": "ses_a", "tree_root": "ses_a",
                    "tree": False, "until": ["done", "blocked"]})
    assert entry1["generation"] == 1
    assert entry2["generation"] == 2

    reg = json.loads((watches_dir / "registry.json").read_text())
    assert list(reg.keys()) == ["watch-a"]
    assert reg["watch-a"]["generation"] == 2
    assert reg["watch-a"]["pid"] == 999999
    assert reg["watch-a"]["session_id"] == "ses_a"
