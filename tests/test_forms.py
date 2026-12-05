import json
import os
import httpx
import pytest

import tools


def _mock_client(monkeypatch, payload, status=200):
    class FakeResp:
        def __init__(self): self.status_code = status
        def raise_for_status(self):
            if self.status_code >= 400:
                raise httpx.HTTPStatusError("err", request=httpx.Request("GET", "/"), response=httpx.Response(self.status_code))
        def json(self): return payload
    class FakeClient:
        def __init__(self, *a, **kw): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def get(self, path): return FakeResp()
    monkeypatch.setattr(tools._client, "build_client", lambda **kw: FakeClient())


def test_dict_with_data_and_fields(monkeypatch):
    _mock_client(monkeypatch, {"data": [
        {"id": "f1", "sessionID": "ses_1", "title": "Confirm?", "metadata": {"k": "v"}, "fields": [{"name": "x"}]},
    ]})
    out = json.loads(tools.list_pending_forms({"session_id": "ses_1"}))
    assert out["status"] == "ok"
    assert out["count"] == 1
    assert out["forms"][0]["session_id"] == "ses_1"
    assert out["forms"][0]["fields"] == [{"name": "x"}]
    assert out["empty"] is False


def test_bare_array(monkeypatch):
    _mock_client(monkeypatch, [{"id": "f1", "sessionID": "ses_1"}])
    out = json.loads(tools.list_pending_forms({"session_id": "ses_1"}))
    assert out["status"] == "ok"
    assert out["count"] == 1


def test_empty(monkeypatch):
    _mock_client(monkeypatch, {"data": []})
    out = json.loads(tools.list_pending_forms({"session_id": "ses_1"}))
    assert out["status"] == "ok"
    assert out["count"] == 0
    assert out["empty"] is True


def test_missing_session_id():
    out = json.loads(tools.list_pending_forms({}))
    assert out["status"] == "error"
    assert "session_id" in out["detail"]


def test_http_error(monkeypatch):
    monkeypatch.setattr(tools._client, "build_client", lambda **kw: (_ for _ in ()).throw(httpx.ConnectError("boom")))
    out = json.loads(tools.list_pending_forms({"session_id": "ses_1"}))
    assert out["status"] == "error"
    assert "boom" in out["detail"]


@pytest.mark.skipif(os.environ.get("HERMES_OPENCODE_LIVE") != "1", reason="live test opt-in")
def test_live_list_pending_forms():
    out = json.loads(tools.list_pending_forms({"session_id": "ses_live"}))
    assert out["status"] in ("ok", "error")
