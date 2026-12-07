import json
import os
import httpx
import pytest

import tools


def _mock_stream(monkeypatch, lines, status=200):
    class FakeResp:
        def __init__(self):
            self.status_code = status
        def raise_for_status(self):
            if self.status_code >= 400:
                raise httpx.HTTPStatusError("err", request=httpx.Request("GET", "/"), response=httpx.Response(self.status_code))
        def iter_lines(self):
            yield from lines

    class FakeStream:
        def __init__(self): pass
        def __enter__(self): return FakeResp()
        def __exit__(self, *a): return False

    class FakeClient:
        def __init__(self, *a, **kw): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def stream(self, method, path, params=None, timeout=None):
            self.last_params = params
            return FakeStream()

    monkeypatch.setattr(tools._client, "build_client", lambda **kw: FakeClient())


def _frame(session_id, etype="session.created"):
    return "data: " + json.dumps({"id": "ev1", "type": etype, "created": 1, "data": {"sessionID": session_id, "type": etype}})


def test_filters_and_skips(monkeypatch):
    lines = [
        ": keep-alive",
        "data: " + json.dumps({"data": {"type": "server.connected"}}),
        _frame("ses_a", "session.created"),
        _frame("ses_b", "session.status"),
        _frame("ses_a", "session.execution"),
        "not-a-data-line",
        "data: {bad json",
    ]
    _mock_stream(monkeypatch, lines)
    out = json.loads(tools.subscribe_events({"session_id": "ses_a", "max_events": 10, "max_wait_seconds": 1.0}))
    assert out["status"] == "ok"
    assert out["count"] == 2
    assert out["events"][0]["data"]["sessionID"] == "ses_a"
    assert out["truncated"] is False


def test_max_events_bound(monkeypatch):
    lines = [_frame("ses_a", "session.created") for _ in range(5)]
    _mock_stream(monkeypatch, lines)
    out = json.loads(tools.subscribe_events({"session_id": "ses_a", "max_events": 2, "max_wait_seconds": 1.0}))
    assert out["status"] == "ok"
    assert out["count"] == 2
    assert out["truncated"] is True


def test_wall_clock_deadline(monkeypatch):
    # Many frames; max_wait very small — returns partial or whatever got read.
    lines = [_frame("ses_a", "session.created") for _ in range(50)]
    _mock_stream(monkeypatch, lines)
    out = json.loads(tools.subscribe_events({"session_id": "ses_a", "max_events": 20, "max_wait_seconds": 0.5}))
    assert out["status"] == "ok"
    assert out["count"] <= 20


def test_empty_stream(monkeypatch):
    _mock_stream(monkeypatch, ["data: " + json.dumps({"data": {"type": "server.connected"}})])
    out = json.loads(tools.subscribe_events({"session_id": "ses_a", "max_events": 5, "max_wait_seconds": 0.5}))
    assert out["status"] == "ok"
    assert out["count"] == 0
    assert out["events"] == []


def test_http_error(monkeypatch):
    _mock_stream(monkeypatch, [], status=500)
    out = json.loads(tools.subscribe_events({"session_id": "ses_a", "max_events": 5, "max_wait_seconds": 0.5}))
    assert out["status"] == "error"
    assert out["detail"]


def test_missing_session_id():
    out = json.loads(tools.subscribe_events({}))
    assert out["status"] == "error"
    assert "session_id" in out["detail"]


def test_event_types_query_param(monkeypatch):
    captured = {}

    class FakeResp:
        def raise_for_status(self): pass
        def iter_lines(self): return iter([])
    class FakeStream:
        def __enter__(self): return FakeResp()
        def __exit__(self, *a): return False
    class FakeClient:
        def __init__(self): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def stream(self, method, path, params=None, timeout=None):
            captured["params"] = params
            return FakeStream()
    monkeypatch.setattr(tools._client, "build_client", lambda **kw: FakeClient())
    out = json.loads(tools.subscribe_events({"session_id": "ses_a", "event_types": ["session.created", "session.status"], "max_wait_seconds": 0.5}))
    assert out["status"] == "ok"
    # Repeated ("types", t) params — never a comma-joined value (HTTP 400 on
    # OpenCode v2.4.5; 09-RESEARCH.md Pitfall 7 / Live-Enum #3-#4).
    assert captured["params"] == [("types", "session.created"), ("types", "session.status")]
    assert all("," not in value for _, value in captured["params"])


@pytest.mark.skipif(os.environ.get("HERMES_OPENCODE_LIVE") != "1", reason="live test opt-in")
def test_live_subscribe_events():
    out = json.loads(tools.subscribe_events({"session_id": "nonexistent", "max_events": 1, "max_wait_seconds": 2}))
    assert out["status"] in {"ok", "error"}
