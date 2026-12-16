"""Issue #17 — silent status-poll watchdog mode: offline acceptance tests.

Self-contained fakes (modelled on tests/test_permission_gate.py's _PGFakeClient
style, NOT imported): a GET-only httpx stand-in that records every method/path
and captures POSTs, plus a virtual clock that monkeypatches watcher's
``_poll_monotonic`` / ``_poll_sleep`` / ``_now_ms`` seams so no test ever
sleeps for real. Every test drives the REAL code path — ``watcher.main([...
"--poll" ...])`` (CLI) or ``watcher.run`` — never private helpers only.

RED phase note: the poll seams (``_poll_monotonic``, ``_poll_sleep``,
``_poll_interval``, ``_run_poll_watch``, ``POLL_*`` constants) do not exist
yet, so the clock fixture patches them with ``raising=False`` and the tests
fail on behavior assertions (unknown argparse flags / missing poll mode), not
on fixture errors.
"""
import json
import os
import sys
import time
from pathlib import Path

# Plugin source lives in the repo (plugin/) and is the source of truth; import
# repo-first so tests always exercise the committed code (mirrors conftest.py).
REPO_PLUGIN_DIR = Path(__file__).resolve().parents[1] / "plugin"
INSTALLED_PLUGIN_DIR = Path.home() / ".hermes" / "plugins" / "hermes-opencode-bridge"
PLUGIN_DIR = REPO_PLUGIN_DIR if REPO_PLUGIN_DIR.is_dir() else INSTALLED_PLUGIN_DIR
if str(PLUGIN_DIR) not in sys.path:
    sys.path.insert(0, str(PLUGIN_DIR))

import httpx  # noqa: E402
import pytest  # noqa: E402

import watcher  # noqa: E402
import tools  # noqa: E402


# --- horizon sentinel --------------------------------------------------------
class _HorizonReached(BaseException):
    """Terminator for a deterministic test run (never a real sleep)."""


# --- self-contained GET-only fake client -------------------------------------
class _PResp:
    def __init__(self, payload=None, status=200):
        self._payload = payload
        self.status_code = status

    def raise_for_status(self):
        if self.status_code >= 400:
            raise httpx.HTTPStatusError(
                "err", request=httpx.Request("GET", "/"),
                response=httpx.Response(self.status_code))

    def json(self):
        return self._payload

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class _PollFakeClient:
    """Lean stand-in for the httpx client the watcher uses.

    Routes (ALL GET): ``GET /session`` (scan list), ``GET /session/<sid>``
    (session payload), ``GET /session/<sid>/form`` (pending forms),
    ``GET /session/<sid>/permission`` (pending permissions). Every POST is
    recorded in ``posts`` — the poll path must never call it (AF-7).
    """

    def __init__(self, session=None, sessions=None, forms=None, permissions=None,
                 session_status=200, session_exc=None, form_exc=None,
                 perm_exc=None, scan_exc=None):
        self.session = session if session is not None else {"id": "ses_a"}
        self.sessions = sessions if sessions is not None else []
        self.forms = forms if forms is not None else []
        self.permissions = permissions if permissions is not None else []
        self.session_status = session_status
        self.session_exc = session_exc
        self.form_exc = form_exc
        self.perm_exc = perm_exc
        self.scan_exc = scan_exc
        self.posts = []
        self.methods = []
        self.get_paths = []

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def get(self, path, **kw):
        self.methods.append("GET")
        self.get_paths.append(path)
        if self.session_exc is not None and path == "/session/ses_a":
            raise self.session_exc
        if path == "/session":
            if self.scan_exc is not None:
                raise self.scan_exc
            return _PResp(payload={"data": self.sessions})
        if path == "/session/ses_a/form":
            if self.form_exc is not None:
                raise self.form_exc
            return _PResp(payload={"data": self.forms})
        if path == "/session/ses_a/permission":
            if self.perm_exc is not None:
                raise self.perm_exc
            return _PResp(payload={"data": self.permissions})
        if path == "/session/ses_a":
            return _PResp(payload={"data": self.session},
                           status=self.session_status)
        return _PResp(payload={"data": None}, status=404)

    def post(self, path, json=None, **kw):
        self.methods.append("POST")
        self.posts.append({"path": path, "json": json})
        return _PResp(payload={}, status=204)


def _fake_mock(monkeypatch, **kw):
    fake = _PollFakeClient(**kw)
    monkeypatch.setattr(watcher._client, "build_client", lambda **k: fake)
    monkeypatch.setattr(tools._client, "build_client", lambda **k: fake)
    return fake


# --- virtual clock ------------------------------------------------------------
class _FakeClock:
    """Monotonic + wall clock pair driven ONLY by the fake sleep seam."""

    def __init__(self, horizon_ms, monkeypatch, base_ms=1000):
        self.mono = [0.0]
        self.wall = [float(base_ms)]
        self.slept = []
        self.horizon_ms = horizon_ms
        monkeypatch.setattr(watcher, "_poll_monotonic",
                            lambda: self.mono[0], raising=False)

        def _sleep(seconds):
            self.slept.append(seconds)
            self.mono[0] += seconds
            self.wall[0] += seconds * 1000.0
            if self.wall[0] - base_ms >= self.horizon_ms:
                raise _HorizonReached()

        monkeypatch.setattr(watcher, "_poll_sleep", _sleep, raising=False)
        monkeypatch.setattr(watcher, "_now_ms",
                            lambda: int(self.wall[0]), raising=False)

    def set_interval(self, value, monkeypatch):
        """Pin the per-watch jitter draw to a fixed value (deterministic)."""
        monkeypatch.setattr(watcher, "_poll_interval",
                            lambda base_s, jitter_s: value, raising=False)


def _out_lines(capsys):
    out = capsys.readouterr().out
    return [ln for ln in out.splitlines() if ln.strip()]


def _one_line(capsys):
    lines = _out_lines(capsys)
    assert len(lines) == 1, f"expected exactly one stdout line, got {lines!r}"
    assert len(lines[0]) <= 1000, f"payload line too long: {len(lines[0])}"
    return json.loads(lines[0])


def _poll_argv(*extra, timeout_ms="600000", until="done,blocked"):
    return ["--session-id", "ses_a", "--poll", "--until", until,
            "--timeout-ms", timeout_ms, *extra]


def _session(outcome=None, busy=None, updated=1000, idle=None):
    t = {"updated": updated}
    if busy is not None:
        t["busy"] = busy
    if idle is not None:
        t["idle"] = idle
    s = {"id": "ses_a", "time": t}
    if outcome is not None:
        s["outcome"] = outcome
    return s


# 1. Transient gate resolved within one poll interval -> zero wake lines.
def test_poll_gate_resolved_within_one_interval_zero_wake_lines(
        monkeypatch, capsys, watches_dir):
    """A permission seen on poll 1 and gone by poll 2 must never wake."""
    clock = _FakeClock(120000, monkeypatch)
    clock.set_interval(20.0, monkeypatch)
    fake = _fake_mock(monkeypatch, session=_session(),
                      permissions=[{"id": "per_1"}])
    reads = {"n": 0}
    real_get = fake.get

    def get(path, **kw):
        if path.endswith("/permission") and path == "/session/ses_a/permission":
            reads["n"] += 1
            if reads["n"] >= 2:  # resolved from the 2nd poll onward
                fake.permissions = []
        return real_get(path, **kw)

    fake.get = get
    try:
        code = watcher.main(_poll_argv())
    except _HorizonReached:
        code = None
    lines = _out_lines(capsys)
    assert lines == [], f"transient gate must emit nothing, got {lines!r}"
    assert fake.posts == []


# 2. Two consecutive readable polls with the same gate -> exactly one wake.
def test_poll_gate_two_consecutive_polls_wakes_once_with_gate_id(
        monkeypatch, capsys, watches_dir):
    clock = _FakeClock(600000, monkeypatch)
    clock.set_interval(15.0, monkeypatch)
    fake = _fake_mock(monkeypatch, session=_session(),
                      permissions=[{"id": "per_1"}])
    try:
        code = watcher.main(_poll_argv())
    except _HorizonReached:
        code = None
    payload = _one_line(capsys)
    assert code == 0
    assert payload["status"] == "blocked"
    assert payload["matched"] == "blocked"
    assert payload["gate"] == "permission"
    assert payload["permission_id"] == "per_1"
    assert payload["form_confirmed"] is True
    assert payload["poll"]["reason"] == "gate"
    assert payload["poll"]["gate_id"] == "per_1"
    fp = payload["poll"]["fingerprint"]
    assert set(fp) == {"outcome", "time_busy", "time_idle", "time_updated",
                       "active_children", "pending_forms",
                       "pending_permissions"}
    assert fake.posts == []

    # Form variant: a pending form wins and carries gate "form".
    capsys.readouterr()
    watches_dir.mkdir(parents=True, exist_ok=True)
    fake2 = _fake_mock(monkeypatch, session=_session(),
                       forms=[{"id": "frm_1"}])
    try:
        watcher.main(_poll_argv("--watch-id", "watch-form"))
    except _HorizonReached:
        pass
    payload2 = _one_line(capsys)
    assert payload2["status"] == "blocked"
    assert payload2["gate"] == "form"
    assert payload2["poll"]["gate_id"] == "frm_1"
    assert "permission_id" not in payload2
    assert fake2.posts == []


# 3. Ten virtual minutes of unchanged fingerprint -> zero output.
def test_poll_unchanged_fingerprint_ten_minutes_zero_output(
        monkeypatch, capsys, watches_dir):
    clock = _FakeClock(600000, monkeypatch)
    clock.set_interval(15.0, monkeypatch)
    fake = _fake_mock(monkeypatch, session=_session(busy=1000))
    try:
        watcher.main(_poll_argv(timeout_ms="1800000"))
    except _HorizonReached:
        pass
    lines = _out_lines(capsys)
    assert lines == [], f"unchanged fingerprint must emit nothing, got {lines!r}"
    assert fake.posts == []
    # 600 s of polls at 15 s intervals: the fake slept ~40 times.
    assert len(clock.slept) >= 30


# 4. Stagnation: frozen time.updated + busy + no active child -> one stale wake.
def test_poll_stagnation_frozen_updated_busy_no_children_wakes_once(
        monkeypatch, capsys, watches_dir):
    clock = _FakeClock(120000, monkeypatch)
    clock.set_interval(15.0, monkeypatch)
    fake = _fake_mock(monkeypatch, session=_session(busy=1000, updated=1000))
    try:
        code = watcher.main(_poll_argv("--poll-stagnation-ms", "60000"))
    except _HorizonReached:
        code = None
    payload = _one_line(capsys)
    assert code == 2
    assert payload["status"] == "stale"
    assert payload["matched"] == "stale"
    assert payload["rearm"] == "drop"
    assert payload["poll"]["reason"] == "stagnation"
    assert payload["poll"]["fingerprint"]["time_updated"] == 1000
    stale = payload["stale"]
    assert stale["threshold_ms"] == 60000
    assert stale["source"] == "updated"
    assert stale["last_updated"] == 1000
    assert stale["age_ms"] > 60000
    assert fake.posts == []

    # Negatives: before the threshold there is no output; an active child,
    # busy false, or a terminal outcome each prevent the stagnation wake.
    capsys.readouterr()
    short = _FakeClock(59000, monkeypatch)
    short.set_interval(15.0, monkeypatch)
    fake = _fake_mock(monkeypatch, session=_session(busy=1000, updated=1000))
    try:
        watcher.main(_poll_argv("--poll-stagnation-ms", "60000",
                                "--watch-id", "watch-short"))
    except _HorizonReached:
        pass
    assert _out_lines(capsys) == []

    capsys.readouterr()
    child = _FakeClock(120000, monkeypatch)
    child.set_interval(15.0, monkeypatch)
    # The parent carries a numeric time.idle so _active_children can compare
    # child.updated against parent_idle (500): child counts active. The
    # child's `updated` must be within TREE_MAX_AGE_MS of the REAL clock —
    # resolve_tree's age filter runs on time.time(), not the fake wall clock.
    fresh_updated = int(time.time() * 1000)
    fake = _fake_mock(monkeypatch,
                      session=_session(busy=1000, updated=1000, idle=500),
                      sessions=[{"id": "ses_child", "parentID": "ses_a",
                                 "agent": "sub",
                                 "time": {"busy": 1000, "updated": fresh_updated}}])
    try:
        watcher.main(_poll_argv("--poll-stagnation-ms", "60000",
                                "--watch-id", "watch-child"))
    except _HorizonReached:
        pass
    assert _out_lines(capsys) == []

    capsys.readouterr()
    idle = _FakeClock(120000, monkeypatch)
    idle.set_interval(15.0, monkeypatch)
    fake = _fake_mock(monkeypatch, session=_session(busy=None, updated=1000))
    try:
        watcher.main(_poll_argv("--poll-stagnation-ms", "60000",
                                "--watch-id", "watch-idle"))
    except _HorizonReached:
        pass
    assert _out_lines(capsys) == []

    capsys.readouterr()
    term = _FakeClock(120000, monkeypatch)
    term.set_interval(15.0, monkeypatch)
    # session_state.is_terminal is the WAKE-13 strict rule: idle > busy, both
    # numeric. The done wake fires on the FIRST poll (before any fingerprint
    # is built), so `updated` only has to survive resolve_tree's real-clock
    # age filter for the membership scan — use a fresh timestamp.
    fresh_updated = int(time.time() * 1000)
    term_session = _session(outcome="succeeded", updated=fresh_updated, busy=500)
    term_session["time"]["idle"] = 1000
    fake = _fake_mock(monkeypatch, session=term_session)
    try:
        code = watcher.main(_poll_argv("--poll-stagnation-ms", "60000",
                                       "--watch-id", "watch-term"))
    except _HorizonReached:
        code = None
    payload = _one_line(capsys)
    assert code == 0
    assert payload["status"] == "done"
    assert payload["outcome"] == "succeeded"


# 5. Arm argv is token-free GET-only; per-watch jittered interval; registry.
def test_poll_argv_no_llm_get_only_and_jittered_interval(
        monkeypatch, capsys, watches_dir):
    # Fake the client BEFORE any tools.watch_session call: the explicit-session
    # existence probe runs inside watch_session and must never hit the network.
    _fake_mock(monkeypatch, session=_session())
    armed = json.loads(tools.watch_session(
        {"session_id": "ses_a", "poll": True}))
    assert armed["status"] == "armed"
    assert armed["poll"] is True
    assert armed["poll_base_s"] == 15.0
    assert armed["poll_jitter_s"] == 15.0
    assert armed["poll_stagnation_ms"] == 1800000
    cmd = armed["command"]
    assert "--poll" in cmd
    assert "--poll-base-s" in cmd and "--poll-jitter-s" in cmd
    assert "--poll-stagnation-ms" in cmd
    joined = " ".join(str(t) for t in cmd)
    for bad in ("herdr", "opencode run", "prompt"):
        assert bad not in joined
    # poll flags sit after --watch-id and before --until
    assert cmd.index("--poll") > cmd.index("--watch-id")
    assert cmd.index("--poll") < cmd.index("--until")

    # Running the poll path records GET-only requests and per-watch jitter.
    clock = _FakeClock(60000, monkeypatch)
    clock.set_interval(20.0, monkeypatch)
    fake = _fake_mock(monkeypatch, session=_session())
    try:
        watcher.main(_poll_argv("--poll-base-s", "20", "--poll-jitter-s", "5",
                                timeout_ms="300000"))
    except _HorizonReached:
        pass
    assert fake.methods == ["GET"] * len(fake.methods)
    assert fake.posts == []
    assert all(15.0 <= s <= 30.0 for s in clock.slept), clock.slept
    reg = watcher.read_registry()
    entry = reg.get("watch-ses_a") or {}
    assert entry.get("mode") == "poll"
    assert entry.get("poll_base_s") == 20.0
    assert entry.get("poll_jitter_s") == 5.0
    assert entry.get("poll_stagnation_ms") == 1800000
    assert entry.get("generation") == 1
    assert entry.get("until") == ["done", "blocked"]

    # Non-poll armed JSON keeps its existing key set (no poll keys).
    plain = json.loads(tools.watch_session({"session_id": "ses_a"}))
    assert plain["status"] == "armed"
    assert "poll" not in plain
    assert "poll_base_s" not in plain
    assert "--poll" not in plain["command"]


# 6. SSE watch + poll watch on the same session -> at most one wake.
def test_poll_and_sse_same_session_dedup_at_most_one_wake(
        monkeypatch, capsys, watches_dir):
    # (a) A live SSE sibling (different watch_id, alive pid) blocks the poll
    # arm: exit 2, one cancelled non-event line, no registry overwrite.
    watcher.write_registry_entry("watch-sse", {"pid": os.getpid(),
                                               "session_id": "ses_a",
                                               "mode": "sse"})
    fake = _fake_mock(monkeypatch, session=_session())
    code = watcher.main(_poll_argv())
    payload = _one_line(capsys)
    assert code == 2
    assert payload["status"] == "cancelled"
    assert "poll" not in payload
    assert fake.posts == []
    entry = watcher.read_registry().get("watch-ses_a")
    assert entry is None, "poll arm must not write when an SSE sibling is live"
    assert watcher.read_registry().get("watch-sse", {}).get("mode") == "sse"

    # (b) A live poll sibling blocks the SSE arm (watcher.main, no --poll).
    capsys.readouterr()
    watcher.write_registry_entry("watch-poll", {"pid": os.getpid(),
                                                "session_id": "ses_a",
                                                "mode": "poll"})
    code = watcher.main(["--session-id", "ses_a", "--watch-id", "watch-sse2",
                         "--until", "done,blocked", "--timeout-ms", "2000"])
    payload = _one_line(capsys)
    assert code == 2
    assert payload["status"] == "cancelled"
    assert fake.posts == []

    # (c) Same watch_id takeover: the poll arm bumps the generation over the
    # SSE entry; the displaced SSE waiter exits cancelled.
    capsys.readouterr()
    watcher.update_registry_entry("watch-sse", {"status": "cancelled"})
    # A horizon clock keeps the takeover deterministic: the poll arm keeps
    # watching after a successful takeover, so the run ends at the horizon.
    clock = _FakeClock(60000, monkeypatch)
    clock.set_interval(15.0, monkeypatch)
    try:
        watcher.main(_poll_argv("--watch-id", "watch-sse"))
    except _HorizonReached:
        pass
    entry = watcher.read_registry()["watch-sse"]
    assert entry["mode"] == "poll"
    assert entry["generation"] == 2

    # (d) An SSE sibling appearing between ticks suppresses the next poll
    # tick: exit 2 cancelled, no wake.
    capsys.readouterr()
    clock = _FakeClock(120000, monkeypatch)
    clock.set_interval(15.0, monkeypatch)
    fake = _fake_mock(monkeypatch, session=_session())
    watcher.update_registry_entry("watch-sse", {"status": "armed"})
    monkeypatch.setattr(watcher, "_live_sibling_watch",
                        lambda session_id, watch_id, mode:
                        {"mode": "sse"} if len(clock.slept) >= 2 else None,
                        raising=False)
    try:
        code = watcher.main(_poll_argv("--watch-id", "watch-late"))
    except _HorizonReached:
        code = None
    payload = _one_line(capsys)
    assert code == 2
    assert payload["status"] == "cancelled"
    assert fake.posts == []


# 7. Parameter validation and compatibility rejections.
def test_poll_param_validation_and_compatibility_rejections(monkeypatch):
    for bad in (-1.0, float("nan"), float("inf"), "abc", True):
        out = json.loads(tools.watch_session(
            {"session_id": "ses_a", "poll": True, "poll_base_s": bad}))
        assert out["status"] == "error"
        assert "poll_base_s" in out["detail"]
        assert "command" not in out
        out = json.loads(tools.watch_session(
            {"session_id": "ses_a", "poll": True, "poll_jitter_s": bad}))
        assert out["status"] == "error"
        assert "poll_jitter_s" in out["detail"]
        out = json.loads(tools.watch_session(
            {"session_id": "ses_a", "poll": True, "poll_stagnation_ms": bad}))
        assert out["status"] == "error"
        assert "poll_stagnation_ms" in out["detail"]

    out = json.loads(tools.watch_session(
        {"session_id": "ses_a", "poll": True, "watch_mode": "herdr"}))
    assert out["status"] == "error"
    out = json.loads(tools.watch_session(
        {"session_id": "ses_a", "poll": True, "tree": True}))
    assert out["status"] == "error"
    out = json.loads(tools.watch_session(
        {"session_id": "ses_a", "poll": True, "loop_through_blocked": True}))
    assert out["status"] == "error"

    # CLI rejects invalid poll values cleanly (argparse: non-zero, no trace).
    with pytest.raises(SystemExit):
        watcher.main(_poll_argv("--poll-base-s", "not-a-float"))
    with pytest.raises(SystemExit):
        watcher.main(_poll_argv("--poll-stagnation-ms", "not-an-int"))
    # Out-of-range values are plugin-authored errors, not tracebacks.
    code, result = watcher.run("ses_a", ["done", "blocked"], 60000,
                               poll=True, poll_base_s=-1.0)
    assert code == 3
    assert result["status"] == "error"
    code, result = watcher.run("ses_a", ["done", "blocked"], 60000,
                               poll=True, poll_jitter_s=True)
    assert code == 3
    assert result["status"] == "error"