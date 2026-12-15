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


# --- TGATE-03 escape hatch: answers_file (plan 16-02, D-07/D-08/D-09) ------


def test_answers_file_reads_json_payload_verbatim(monkeypatch, tmp_path):
    # Exact identity: accented UTF-8 JSON object from disk reaches the POST
    # body verbatim, the pending form is consumed (count 1 -> 0), exactly
    # one POST occurs (TGATE-02 boundary + TGATE-03 encoding).
    payload = json.dumps({"q": "réponse accentuée", "long": "é" * 600},
                         ensure_ascii=False)
    p = tmp_path / "answers.json"
    p.write_text(payload, encoding="utf-8")
    calls, state = _mock_form_client(monkeypatch, pending=[
        {"id": "form_1", "sessionID": "ses_1", "title": "Confirm",
         "fields": [{"id": "q", "label": "Q"}]}])
    out = json.loads(tools.answer_form({"session_id": "ses_1",
                                        "form_id": "form_1",
                                        "answers_file": str(p)}))
    assert out["status"] == "ok"
    assert out["replied"] is True
    assert len(calls) == 1  # exactly one POST
    assert calls[0]["path"] == "/session/ses_1/form/form_1/reply"
    assert calls[0]["json"] == {"answer": {"q": "réponse accentuée",
                                           "long": "é" * 600}}
    after = json.loads(tools.list_pending_forms({"session_id": "ses_1"}))
    assert after["status"] == "ok"
    assert after["count"] == 0
    assert after["empty"] is True


def test_answers_file_missing_empty_or_invalid_returns_error_no_post(monkeypatch, tmp_path):
    # D-07: missing / empty / whitespace-only / invalid JSON / non-object /
    # empty-object payloads are ALL structured errors with the guidance tail
    # — never a silent escalate, never a POST.
    calls, state = _mock_form_client(monkeypatch, pending=[
        {"id": "form_1", "sessionID": "ses_1", "title": "Confirm",
         "fields": [{"id": "q", "label": "Q"}]}])
    empty = tmp_path / "empty.json"
    empty.write_text("", encoding="utf-8")
    whitespace = tmp_path / "whitespace.json"
    whitespace.write_text("  \n", encoding="utf-8")
    badjson = tmp_path / "bad.json"
    badjson.write_text("{not json", encoding="utf-8")
    arr = tmp_path / "arr.json"
    arr.write_text("[1, 2]", encoding="utf-8")
    emptyobj = tmp_path / "emptyobj.json"
    emptyobj.write_text("{}", encoding="utf-8")
    cases = [str(tmp_path / "missing.json"), str(empty), str(whitespace),
             str(badjson), str(arr), str(emptyobj)]
    for i, path in enumerate(cases):
        out = json.loads(tools.answer_form({"session_id": f"ses_{i}",
                                            "form_id": f"form_{i}",
                                            "answers_file": path}))
        assert out["status"] == "error", (path, out)
        assert out.get("detail")
        # Guidance tail preserved on every file-path error (contract).
        assert "rearm" in out and "next_action" in out
    assert calls == []


def test_answers_file_rejects_traversal_and_symlink(monkeypatch, tmp_path):
    # D-09 / T-16-04: `..` rejected before resolution even with an existing
    # target; symlinks rejected outright; zero POSTs.
    calls, state = _mock_form_client(monkeypatch, pending=[
        {"id": "form_1", "sessionID": "ses_1", "title": "Confirm",
         "fields": [{"id": "q", "label": "Q"}]}])
    sub = tmp_path / "sub"
    sub.mkdir()
    valid = sub / "valid.json"
    valid.write_text(json.dumps({"q": "a"}), encoding="utf-8")
    traversal = str(tmp_path / "sub" / ".." / "valid.json")
    out = json.loads(tools.answer_form({"session_id": "ses_1",
                                        "form_id": "form_1",
                                        "answers_file": traversal}))
    assert out["status"] == "error"
    assert out.get("detail")
    link = tmp_path / "link.json"
    os.symlink(valid, link)
    out = json.loads(tools.answer_form({"session_id": "ses_1",
                                        "form_id": "form_1",
                                        "answers_file": str(link)}))
    assert out["status"] == "error"
    assert out.get("detail")
    assert calls == []


def test_answers_file_rejects_symlinked_directory_component(monkeypatch, tmp_path):
    # WR-01: symlink discipline applies to EVERY path component — a symlinked
    # INTERMEDIATE directory must not redirect the read even when the final
    # component is a regular file; zero POSTs.
    calls, state = _mock_form_client(monkeypatch, pending=[
        {"id": "form_1", "sessionID": "ses_1", "title": "Confirm",
         "fields": [{"id": "q", "label": "Q"}]}])
    real = tmp_path / "real"
    real.mkdir()
    valid = real / "valid.json"
    valid.write_text(json.dumps({"q": "a"}), encoding="utf-8")
    linkdir = tmp_path / "linkdir"
    os.symlink(real, linkdir)
    out = json.loads(tools.answer_form({"session_id": "ses_1",
                                        "form_id": "form_1",
                                        "answers_file": str(linkdir / "valid.json")}))
    assert out["status"] == "error"
    assert out.get("detail")
    assert "answers_file" in out["detail"]
    assert calls == []


def test_answers_file_intermediate_swap_between_walk_and_open_rejected(monkeypatch, tmp_path):
    # S-16-B: TOCTOU residual of WR-02 — the intermediate-component swap
    # window (answers_file side). An intermediate directory swapped to a
    # symlink between the validation walk and the re-traversing open must not
    # redirect the read. Simulated deterministically inside the Path.resolve
    # hook; structured error naming answers_file, ZERO POSTs.
    import pathlib
    import shutil
    calls, state = _mock_form_client(monkeypatch, pending=[
        {"id": "form_1", "sessionID": "ses_1", "title": "Confirm",
         "fields": [{"id": "q", "label": "Q"}]}])
    sub = tmp_path / "sub"
    sub.mkdir()
    answers = sub / "answers.json"
    answers.write_text(json.dumps({"q": "a"}), encoding="utf-8")
    evil = tmp_path / "evil"
    evil.mkdir()
    (evil / "answers.json").write_text(json.dumps({"q": "evil"}), encoding="utf-8")
    real_resolve = pathlib.Path.resolve
    swapped = {"done": False}

    def resolve_then_swap(self, *a, **kw):
        if not swapped["done"] and self == answers:
            swapped["done"] = True
            # Race: intermediate directory swapped to a symlink at resolve time.
            shutil.rmtree(sub)
            os.symlink(evil, sub)
        return real_resolve(self, *a, **kw)

    monkeypatch.setattr(pathlib.Path, "resolve", resolve_then_swap)
    out = json.loads(tools.answer_form({"session_id": "ses_1",
                                        "form_id": "form_1",
                                        "answers_file": str(answers)}))
    assert out["status"] == "error"
    assert "answers_file" in out["detail"]
    assert calls == []


def test_answers_file_size_cap_boundary_and_oversize(monkeypatch, tmp_path):
    # WR-03: the 1 MB cap is an advertised contract path for answers_file
    # too. Boundary: exactly-at-cap VALID JSON is accepted (one POST);
    # cap+1 is a structured error naming answers_file + the limit with ZERO
    # POSTs (the cap fires before json.loads).
    calls, state = _mock_form_client(monkeypatch, pending=[
        {"id": "form_1", "sessionID": "ses_1", "title": "Confirm",
         "fields": [{"id": "q", "label": "Q"}]}])
    cap = tools._PAYLOAD_FILE_MAX_BYTES
    # Compute the JSON overhead from an empty template (the empty VALUE adds
    # 0 chars, so template length = overhead) so the payload lands on
    # EXACTLY cap bytes regardless of separator spacing.
    overhead = len(json.dumps({"q": ""}, ensure_ascii=False).encode("utf-8"))
    at_cap_payload = json.dumps({"q": "x" * (cap - overhead)},
                                ensure_ascii=False)
    assert len(at_cap_payload.encode("utf-8")) == cap
    p = tmp_path / "at-cap.json"
    p.write_text(at_cap_payload, encoding="utf-8")
    out = json.loads(tools.answer_form({"session_id": "ses_1",
                                        "form_id": "form_1",
                                        "answers_file": str(p)}))
    assert out["status"] == "ok"
    assert len(calls) == 1
    over = tmp_path / "over-cap.json"
    over.write_bytes(b"a" * (cap + 1))
    out = json.loads(tools.answer_form({"session_id": "ses_1",
                                        "form_id": "form_1",
                                        "answers_file": str(over)}))
    assert out["status"] == "error"
    assert "answers_file" in out["detail"]
    assert "limit" in out["detail"]
    assert len(calls) == 1  # oversize file: no POST


def test_answers_file_non_utf8_returns_error_no_post(monkeypatch, tmp_path):
    # WR-03: the strict-UTF-8 path is advertised for BOTH hatches but was
    # previously tested only for prompt_file. Binary content hits the UTF-8
    # guard BEFORE json.loads — structured error naming answers_file, ZERO
    # POSTs, never a silent escalate.
    calls, state = _mock_form_client(monkeypatch, pending=[
        {"id": "form_1", "sessionID": "ses_1", "title": "Confirm",
         "fields": [{"id": "q", "label": "Q"}]}])
    bad = tmp_path / "bad.bin"
    bad.write_bytes(b"\xff\xfe bad")
    out = json.loads(tools.answer_form({"session_id": "ses_1",
                                        "form_id": "form_1",
                                        "answers_file": str(bad)}))
    assert out["status"] == "error"
    assert "answers_file" in out["detail"]
    assert "UTF-8" in out["detail"]
    assert calls == []


def test_answers_file_nul_byte_path_rejected_no_post(monkeypatch, tmp_path):
    # WR-03: the NUL-byte path guard applies to answers_file — structured
    # error naming answers_file BEFORE any filesystem access, ZERO POSTs.
    calls, state = _mock_form_client(monkeypatch, pending=[
        {"id": "form_1", "sessionID": "ses_1", "title": "Confirm",
         "fields": [{"id": "q", "label": "Q"}]}])
    good = tmp_path / "good.json"
    good.write_text(json.dumps({"q": "a"}), encoding="utf-8")
    nul_path = str(good) + "\x00.json"
    out = json.loads(tools.answer_form({"session_id": "ses_1",
                                        "form_id": "form_1",
                                        "answers_file": nul_path}))
    assert out["status"] == "error"
    assert "answers_file" in out["detail"]
    assert calls == []


def test_explicit_answers_wins_over_answers_file(monkeypatch, tmp_path):
    # D-08 precedence: explicit non-empty answers win; the file (even a
    # missing one) is never read.
    calls, state = _mock_form_client(monkeypatch, pending=[
        {"id": "form_1", "sessionID": "ses_1", "title": "Confirm",
         "fields": [{"id": "q", "label": "Q"}]}])
    out = json.loads(tools.answer_form({"session_id": "ses_1",
                                        "form_id": "form_1",
                                        "answers": {"q": "explicit"},
                                        "answers_file": str(tmp_path / "missing.json")}))
    assert out["status"] == "ok"
    assert len(calls) == 1
    assert calls[0]["json"] == {"answer": {"q": "explicit"}}
