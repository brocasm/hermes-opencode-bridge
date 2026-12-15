import json
import os
import httpx
import pytest

import schemas
import tools


def _mock_form_client(monkeypatch, pending=None):
    """Stateful fake HTTP client for forms: post records {path, json} and
    clears pending; get returns {"data": pending}."""
    calls = []
    state = {"pending": list(pending or [])}

    class FakeResp:
        def __init__(self, payload=None): self._payload = payload or {}
        @property
        def status_code(self): return 200
        def raise_for_status(self): return None
        def json(self): return self._payload

    class FakeClient:
        def __init__(self, *a, **kw): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def get(self, path):
            return FakeResp({"data": state["pending"]})
        def post(self, path, json=None):
            calls.append({"path": path, "json": json})
            state["pending"] = []
            return FakeResp({})
    monkeypatch.setattr(tools._client, "build_client", lambda **kw: FakeClient())
    return calls, state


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


def test_answer_form_accented_reason_consumes_form_and_pending_count_zero(monkeypatch):
    # issue #16 guard: the schema must expose reason as a string under
    # parameters (schema-guided emission guard, TGATE-02/D-01 — fails RED
    # today because no schema has a parameters wrapper yet).
    assert schemas.ANSWER_SCHEMA["parameters"]["properties"]["reason"]["type"] == "string"
    # issue #16 guard: an accented reason + answers POST succeeds, consumes
    # the pending form (count 1 -> 0), and the accented answer value is
    # preserved exactly in the recorded POST body.
    calls, state = _mock_form_client(monkeypatch, pending=[
        {"id": "form_1", "sessionID": "ses_1", "title": "Confirm",
         "fields": [{"id": "q", "label": "Q"}]}])
    before = json.loads(tools.list_pending_forms({"session_id": "ses_1"}))
    assert before["status"] == "ok"
    assert before["count"] == 1
    out = json.loads(tools.answer_form({
        "session_id": "ses_1", "form_id": "form_1",
        "answers": {"q": "valeur accentuée"},
        "reason": "accord validé — café crème"}))
    assert out["status"] == "ok"
    assert out["replied"] is True
    assert len(calls) == 1  # exactly one POST
    assert calls[0]["path"] == "/session/ses_1/form/form_1/reply"
    assert calls[0]["json"] == {"answer": {"q": "valeur accentuée"}}
    after = json.loads(tools.list_pending_forms({"session_id": "ses_1"}))
    assert after["status"] == "ok"
    assert after["count"] == 0  # SPEC boundary TGATE-02
    assert after["empty"] is True


@pytest.mark.skipif(os.environ.get("HERMES_OPENCODE_LIVE") != "1", reason="live test opt-in")
def test_live_answer_form():
    out = json.loads(tools.answer_form({"session_id": "ses_live", "form_id": "form_live", "answers": {"q": "a"}}))
    assert out["status"] in ("ok", "error")
