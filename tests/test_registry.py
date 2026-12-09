"""Offline tests for the watch registry + cursor state (plugin/watcher.py).

Phase 10 (WAKE-07): the registry entry and the per-watch cursor are the disk
state that makes "delivered once" a property of the state dir, not of the
process lifetime. All state is isolated to a tmp dir by the ``watches_dir``
fixture (tests/conftest.py) — tests never touch the real
~/.local/state/hermes-opencode-bridge/watches/.
"""
import json
import signal
import sys
from pathlib import Path

# Plugin source lives in the repo (plugin/) and is the source of truth; import
# repo-first so a stale installed copy under ~/.hermes/plugins can never
# shadow the committed code (same rationale as test_watcher.py).
REPO_PLUGIN_DIR = Path(__file__).resolve().parents[1] / "plugin"
INSTALLED_PLUGIN_DIR = Path.home() / ".hermes" / "plugins" / "hermes-opencode-bridge"
PLUGIN_DIR = REPO_PLUGIN_DIR if REPO_PLUGIN_DIR.is_dir() else INSTALLED_PLUGIN_DIR
sys.path.insert(0, str(PLUGIN_DIR))

import tools  # noqa: E402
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


def test_cancel_watch_marks_and_signals(watches_dir, monkeypatch):
    """10-02 (WAKE-07/08, D-08): cancel_watch marks the registry entry
    `cancelled` FIRST, then probes liveness and sends SIGTERM only to a live
    pid. The fake os.kill inspects the registry AT SIGNAL TIME, proving the
    mark landed before any signal — a live waiter observes `cancelled` at its
    next displacement check and exits as a labeled non-event, never as a
    misleading done/blocked wake."""
    watcher.write_registry_entry(
        "watch-a", {"pid": 4242, "session_id": "ses_a", "tree_root": "ses_a",
                    "tree": False, "until": ["done", "blocked"]})

    calls = []
    seen_at_signal = {}

    def fake_kill(pid, sig):
        calls.append((pid, sig))
        if sig == 0:
            return  # liveness probe succeeds -> pid_alive True
        # SIGTERM: read the registry at call time — the cancelled mark must
        # already be on disk (mark-before-signal, WAKE-07/08).
        reg = json.loads((watches_dir / "registry.json").read_text())
        seen_at_signal["status"] = reg["watch-a"]["status"]

    monkeypatch.setattr(watcher.os, "kill", fake_kill)

    result = json.loads(tools.cancel_watch({"watch_id": "watch-a"}))

    assert result["status"] == "cancelled"
    assert result["watch_id"] == "watch-a"
    assert result["pid"] == 4242
    assert result["alive"] is True
    assert result["signalled"] is True
    assert result["already_cancelled"] is False
    # probe first, then exactly one SIGTERM — never a blind signal
    assert calls == [(4242, 0), (4242, signal.SIGTERM)]
    # the mark was already on disk when SIGTERM was sent
    assert seen_at_signal.get("status") == "cancelled"
    entry = watcher.read_registry()["watch-a"]
    assert entry["status"] == "cancelled"
    assert entry["cancelled_by"] == "cancel_watch"
    assert isinstance(entry["cancelled_at"], int)
    assert entry["generation"] == 1  # the mark never touches generation (D-01)


def test_cancel_watch_dead_pid_no_signal(watches_dir, monkeypatch):
    """10-02 (WAKE-07/08, RESEARCH Pitfall 8): a dead pid is still marked
    `cancelled`, but NEVER signalled — the os.kill(pid, 0) probe raises
    ProcessLookupError, so cancel_watch reports alive false / signalled
    false and no signal leaves the process (a recycled pid must not be
    signalled)."""
    watcher.write_registry_entry(
        "watch-a", {"pid": 999999, "session_id": "ses_a", "tree_root": "ses_a",
                    "tree": False, "until": ["done", "blocked"]})

    calls = []

    def fake_kill(pid, sig):
        calls.append((pid, sig))
        raise ProcessLookupError(pid)

    monkeypatch.setattr(watcher.os, "kill", fake_kill)

    result = json.loads(tools.cancel_watch({"watch_id": "watch-a"}))

    assert result["status"] == "cancelled"
    assert result["alive"] is False
    assert result["signalled"] is False
    # only the probe was attempted; no SIGTERM ever left the process
    assert calls == [(999999, 0)]
    entry = watcher.read_registry()["watch-a"]
    assert entry["status"] == "cancelled"


def test_cancel_watch_unknown_id_not_found(watches_dir, monkeypatch):
    """10-02: cancelling an unknown watch_id is not_found — no registry
    write, no signal, no raise."""
    calls = []
    monkeypatch.setattr(watcher.os, "kill",
                        lambda pid, sig: calls.append((pid, sig)))

    result = json.loads(tools.cancel_watch({"watch_id": "unknown"}))

    assert result["status"] == "not_found"
    assert result["watch_id"] == "unknown"
    assert result["cancelled"] is False
    assert calls == []
    assert not (watches_dir / "registry.json").exists()


def test_cancel_watch_rejects_path_steering(watches_dir, monkeypatch):
    """10-02 (WR-01/WAKE-07): watch_id is caller-supplied text used as a
    registry key and a pid source — `../escape` fails the generic charset
    guard with an error naming watch_id; no registry read/write, no signal."""
    calls = []
    monkeypatch.setattr(watcher.os, "kill",
                        lambda pid, sig: calls.append((pid, sig)))

    result = json.loads(tools.cancel_watch({"watch_id": "../escape"}))

    assert result["status"] == "error"
    assert "watch_id" in result["detail"]
    assert calls == []
    assert not (watches_dir / "registry.json").exists()


def test_list_watches_reports_alive(watches_dir, monkeypatch):
    """10-02 (WAKE-08): list_watches reports every registry entry with an
    `alive` flag from the pid probe — true for a live pid, false for a dead
    one (probe monkeypatched; dead pids are reported, never hidden)."""
    watcher.write_registry_entry(
        "watch-a", {"pid": 4242, "session_id": "ses_a", "tree_root": "ses_a",
                    "tree": False, "until": ["done"]})
    watcher.write_registry_entry(
        "watch-b", {"pid": 999999, "session_id": "ses_b", "tree_root": "ses_b",
                    "tree": False, "until": ["done"]})

    def fake_kill(pid, sig):
        if pid == 4242:
            return  # probe succeeds -> alive
        raise ProcessLookupError(pid)

    monkeypatch.setattr(watcher.os, "kill", fake_kill)

    result = json.loads(tools.list_watches({}))

    assert result["status"] == "ok"
    assert result["count"] == 2
    assert result["empty"] is False
    by_id = {w["watch_id"]: w for w in result["watches"]}
    assert by_id["watch-a"]["alive"] is True
    assert by_id["watch-b"]["alive"] is False
    assert by_id["watch-a"]["session_id"] == "ses_a"
    assert by_id["watch-b"]["generation"] == 1


def test_list_watches_empty(watches_dir, monkeypatch):
    """10-02 (WAKE-08): an empty (or missing) registry lists zero watches
    without raising — count 0, empty true, and no pid is probed."""
    calls = []
    monkeypatch.setattr(watcher.os, "kill",
                        lambda pid, sig: calls.append((pid, sig)))

    result = json.loads(tools.list_watches({}))

    assert result["status"] == "ok"
    assert result["count"] == 0
    assert result["watches"] == []
    assert result["empty"] is True
    assert calls == []


def test_concurrent_cancel_idempotent(watches_dir, monkeypatch):
    """10-02 Task 3 (flagged edge WAKE-08/concurrent-cancels): cancel_watch
    is idempotent. The first cancel marks + signals the live pid; a second
    cancel of the already-`cancelled` entry returns already_cancelled true,
    sends NO second signal (the liveness probe still runs — it feeds the
    `alive` report — but signals nothing twice), and never errors."""
    watcher.write_registry_entry(
        "watch-a", {"pid": 4242, "session_id": "ses_a", "tree_root": "ses_a",
                    "tree": False, "until": ["done", "blocked"]})

    calls = []

    def fake_kill(pid, sig):
        calls.append((pid, sig))
        if sig == 0:
            return  # liveness probe succeeds -> live pid

    monkeypatch.setattr(watcher.os, "kill", fake_kill)

    first = json.loads(tools.cancel_watch({"watch_id": "watch-a"}))
    assert first["status"] == "cancelled"
    assert first["alive"] is True
    assert first["signalled"] is True
    assert first["already_cancelled"] is False

    second = json.loads(tools.cancel_watch({"watch_id": "watch-a"}))
    assert second["status"] == "cancelled"
    assert second["already_cancelled"] is True
    assert second["signalled"] is False  # no second signal
    assert second["alive"] is True

    # Exactly one SIGTERM ever left the process; the sig-0 probe ran once per
    # cancel (needed for the alive report) but signalled nothing twice.
    assert sum(1 for _, sig in calls if sig == signal.SIGTERM) == 1
    entry = watcher.read_registry()["watch-a"]
    assert entry["status"] == "cancelled"
    assert entry["generation"] == 1  # cancels never bump the arm generation
    assert entry["cancelled_by"] == "cancel_watch"


def test_list_watches_corrupt_registry_count_zero(watches_dir, monkeypatch):
    """10-02 Task 3 (RESEARCH Pitfall 8): a corrupt registry.json reads as
    empty — read_registry() returns {} and list_watches reports count 0
    without raising; no pid is probed when there are no entries."""
    p = watches_dir / "registry.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("{not json", encoding="utf-8")

    def fake_kill(pid, sig):  # pragma: no cover - no entry, no probe
        raise AssertionError("no pid should be probed for a corrupt registry")

    monkeypatch.setattr(watcher.os, "kill", fake_kill)

    assert watcher.read_registry() == {}
    result = json.loads(tools.list_watches({}))
    assert result["status"] == "ok"
    assert result["count"] == 0
    assert result["watches"] == []
    assert result["empty"] is True
