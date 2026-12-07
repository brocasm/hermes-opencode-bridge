"""Offline tests for the phase-9 wake waiter (plugin/watcher.py).

Fake OpenCode client patched at ``watcher._client.build_client``; no live
server needed. Live drift guards opt in via ``HERMES_OPENCODE_LIVE=1``.
"""
import json
import os
import sys
from pathlib import Path

# Plugin source lives in the repo (plugin/) and is the source of truth; the
# installed copy under ~/.hermes/plugins is a deployment of it. Import
# repo-first so tests always exercise the committed code — and so a stale
# installed copy cannot shadow repo modules via sys.path order (collection
# of test_smoke_e2e.py can leave its dir first on sys.path).
REPO_PLUGIN_DIR = Path(__file__).resolve().parents[1] / "plugin"
INSTALLED_PLUGIN_DIR = Path.home() / ".hermes" / "plugins" / "hermes-opencode-bridge"
PLUGIN_DIR = REPO_PLUGIN_DIR if REPO_PLUGIN_DIR.is_dir() else INSTALLED_PLUGIN_DIR
sys.path.insert(0, str(PLUGIN_DIR))

import httpx  # noqa: E402
import pytest  # noqa: E402

import tools  # noqa: E402
import watcher  # noqa: E402


class _FakeResp:
    def __init__(self, payload=None, lines=None, status=200):
        self._payload = payload
        self._lines = lines or []
        self.status_code = status

    def raise_for_status(self):
        if self.status_code >= 400:
            raise httpx.HTTPStatusError(
                "err", request=httpx.Request("GET", "/"),
                response=httpx.Response(self.status_code))

    def json(self):
        return self._payload

    def iter_lines(self):
        yield from self._lines

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class _FakeWatcherClient:
    """Stand-in for the httpx client the watcher uses.

    Implements ``get`` (session payload + pending-form list) and ``stream``
    (SSE lines from canned frames), capturing the params of the last stream
    call so wire-format tests can assert the repeated-``types`` format.
    """

    def __init__(self, session=None, forms=None, frames=None):
        self.session = session if session is not None else {"id": "ses_a"}
        self.forms = forms if forms is not None else []
        self.frames = frames if frames is not None else []
        self.last_params = None

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def get(self, path, **kw):
        if path.endswith("/form"):
            return _FakeResp(payload={"data": self.forms})
        return _FakeResp(payload={"data": self.session})

    def stream(self, method, path, params=None, timeout=None, **kw):
        self.last_params = params
        lines = ["data: " + json.dumps(f) for f in self.frames]
        return _FakeResp(lines=lines)


def _mock_watcher(monkeypatch, frames=None, session=None, forms=None):
    """Patch watcher._client.build_client with a fake client; returns it."""
    fake = _FakeWatcherClient(session=session, forms=forms, frames=frames or [])
    monkeypatch.setattr(watcher._client, "build_client", lambda **kw: fake)
    return fake


def _done_frame(session_id, etype="session.execution.succeeded"):
    """Live-verified v2.4.5 envelope for a done event (data.sessionID)."""
    return {"id": "evt_1", "created": 1796666807000, "type": etype,
            "data": {"sessionID": session_id}}


def _form_created_frame(session_id):
    """Live-verified v2.4.5 form.created: id nested at data.form.sessionID,
    no top-level data.sessionID."""
    return {"id": "evt_2", "created": 1796666807000, "type": "form.created",
            "data": {"form": {"id": "form_1", "sessionID": session_id}}}


def test_tracer_watch_to_wake_one_line(monkeypatch, capsys):
    """Tracer (WAKE-01/WAKE-02): arm → gateway command → watcher → one line.

    watch_session spawns nothing (pid None, Popen raises if called); the
    returned command drives watcher.main, and a single session.execution.
    succeeded event wakes with exactly one stdout line of valid JSON.
    """
    _mock_watcher(monkeypatch, frames=[_done_frame("ses_a")])
    monkeypatch.setattr(tools, "_probe_session_exists", lambda sid: "inconclusive")

    def _no_spawn(*a, **kw):
        raise AssertionError("opencode mode must not spawn a process")

    monkeypatch.setattr(tools.subprocess, "Popen", _no_spawn)
    armed = json.loads(tools.watch_session({"session_id": "ses_a", "timeout_ms": 2000}))
    assert armed["status"] == "armed"
    assert armed["pid"] is None
    argv = armed["command"]
    assert argv[2] == "watch"

    code = watcher.main(argv[3:])
    out = capsys.readouterr().out
    assert code == 0
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert len(lines) == 1, f"expected exactly one stdout line, got {lines!r}"
    payload = json.loads(lines[0])
    assert payload["status"] == "done"
    assert payload["matched"] == "done"
    assert payload["fired_event"] == "session.execution.succeeded"
    assert payload["rearm"] == "drop"
    assert payload["session_id"] == "ses_a"
