import json
import os
import httpx
import pytest

import tools


def _mock_post(monkeypatch, status=200, body=None):
    calls = []

    class FakeResp:
        def __init__(self): self.status_code = status
        def raise_for_status(self):
            if self.status_code >= 400:
                raise httpx.HTTPStatusError("err", request=httpx.Request("POST", "/"), response=httpx.Response(self.status_code, text="bad"))
        def json(self): return body or {}
    class FakeClient:
        def __init__(self, *a, **kw): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def post(self, path, json=None):
            calls.append({"path": path, "json": json})
            return FakeResp()
    monkeypatch.setattr(tools._client, "build_client", lambda **kw: FakeClient())
    return calls


def test_success_posts_reply(monkeypatch):
    calls = _mock_post(monkeypatch, 200)
    out = json.loads(tools.answer_form({"session_id": "ses_1", "form_id": "f1", "answers": {"q": "a"}}))
    assert out["status"] == "ok"
    assert out["replied"] is True
    assert calls[0]["path"] == "/session/ses_1/form/f1/reply"
    assert calls[0]["json"] == {"answer": {"q": "a"}}


def test_escalate_skips_post(monkeypatch):
    calls = _mock_post(monkeypatch, 200)
    out = json.loads(tools.answer_form({"session_id": "ses_1", "form_id": "f1", "escalate": True, "recommendation": "use X"}))
    assert out["status"] == "escalate"
    assert out["recommendation"] == "use X"
    assert calls == []


def test_missing_answers_escalates(monkeypatch):
    calls = _mock_post(monkeypatch, 200)
    out = json.loads(tools.answer_form({"session_id": "ses_1", "form_id": "f1"}))
    assert out["status"] == "escalate"
    assert calls == []


def test_missing_ids_error():
    out = json.loads(tools.answer_form({"form_id": "f1"}))
    assert out["status"] == "error"
    assert "session_id" in out["detail"]


def test_400_surfaces_error(monkeypatch):
    _mock_post(monkeypatch, 400)
    out = json.loads(tools.answer_form({"session_id": "ses_1", "form_id": "f1", "answers": {"q": "a"}}))
    assert out["status"] == "error"
    assert out["http_status"] == 400


@pytest.mark.skipif(os.environ.get("HERMES_OPENCODE_LIVE") != "1", reason="live test opt-in")
def test_live_answer_form():
    out = json.loads(tools.answer_form({"session_id": "ses_live", "form_id": "form_live", "answers": {"q": "a"}}))
    assert out["status"] in ("ok", "error")
