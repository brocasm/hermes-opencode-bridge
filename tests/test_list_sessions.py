import json
import os
import httpx
import pytest

import tools


def _mock_client(monkeypatch, payload, status=200):
    class FakeResp:
        def __init__(self):
            self.status_code = status
        def raise_for_status(self):
            if self.status_code >= 400:
                raise httpx.HTTPStatusError("err", request=httpx.Request("GET", "/"), response=httpx.Response(self.status_code))
        def json(self):
            return payload
    class FakeClient:
        def __init__(self, *a, **kw): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def get(self, path): return FakeResp()
    monkeypatch.setattr(tools._client, "build_client", lambda **kw: FakeClient())


def test_bare_dict_with_data(monkeypatch):
    _mock_client(monkeypatch, {"data": [
        {"id": "ses_1", "agent": "a", "model": {"id": "m", "providerID": "p"}, "time": {"created": 1, "updated": 2}, "outcome": "succeeded"},
        {"id": "ses_2"},
    ]})
    out = json.loads(tools.list_sessions())
    assert out["status"] == "ok"
    assert len(out["sessions"]) == 2
    assert out["empty"] is False
    assert out["sessions"][0]["model_id"] == "m"
    assert out["sessions"][0]["provider_id"] == "p"
    assert out["sessions"][0]["created_ms"] == 1
    assert out["sessions"][0]["updated_ms"] == 2


def test_bare_array_response(monkeypatch):
    _mock_client(monkeypatch, [{"id": "ses_1"}])
    out = json.loads(tools.list_sessions())
    assert out["status"] == "ok"
    assert out["count"] == 1


def test_empty_data(monkeypatch):
    _mock_client(monkeypatch, {"data": []})
    out = json.loads(tools.list_sessions())
    assert out["status"] == "ok"
    assert out["count"] == 0
    assert out["empty"] is True


def test_http_error(monkeypatch):
    def _raise(**kw):
        raise httpx.ConnectError("boom")
    monkeypatch.setattr(tools._client, "build_client", lambda **kw: (_ for _ in ()).throw(httpx.ConnectError("boom")))
    out = json.loads(tools.list_sessions())
    assert out["status"] == "error"
    assert "boom" in out["detail"]


@pytest.mark.skipif(os.environ.get("HERMES_OPENCODE_LIVE") != "1", reason="live test opt-in")
def test_live_list_sessions():
    out = json.loads(tools.list_sessions())
    assert out["status"] == "ok"


def test_malformed_item_skipped(monkeypatch):
    _mock_client(monkeypatch, {"data": [
        {"id": "ses_ok"},
        {"agent": "no-id"},
        42,
    ]})
    out = json.loads(tools.list_sessions())
    assert out["status"] == "ok"
    assert out["count"] == 1
    assert out["skipped"] == 2
    assert out["sessions"][0]["id"] == "ses_ok"


def test_skipped_zero_when_all_valid(monkeypatch):
    _mock_client(monkeypatch, [{"id": "ses_1"}])
    out = json.loads(tools.list_sessions())
    assert out["skipped"] == 0
