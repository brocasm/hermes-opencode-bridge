"""Offline tests for read_session_messages (Phase 14, plan 14-01).

Wave-0 harness: richer fixture than tests/test_watcher.py::_message_entry —
adds nested ``time.created`` timestamps, tool parts with ``state`` nesting,
user-shape top-level ``text``, synthetic ``idle`` rows and optional
``content`` (Pitfalls 1-3 / Assumptions A1/A3/A4). Monkeypatching goes
through ``tools._client.build_client`` only — never ``watcher._client``.

Suite floors: baseline 332 passed / 16 skipped; this file adds 13 (Task 1)
then 3 more (Task 3) named tests. Full-mode slice only — ``last_text_only``,
``full_text=false``, ``include_tool_parts`` and ``role`` filtering land in
14-02 / 14-03.
"""
import json
import sys
from pathlib import Path

import httpx

# Plugin source lives in the repo (plugin/) and is the source of truth; the
# installed copy under ~/.hermes/plugins is a deployment of it. Import
# repo-first so tests always exercise the committed code (same convention as
# tests/test_install.py and tests/conftest.py).
REPO_PLUGIN_DIR = Path(__file__).resolve().parents[1] / "plugin"
sys.path.insert(0, str(REPO_PLUGIN_DIR))

import schemas  # noqa: E402
import tools  # noqa: E402


def _msg(entry_id, texts=(), created=None, entry_type="assistant",
         tool_parts=(), top_text=None, finish="stop"):
    """Build one server ``data`` entry (richer than the watcher fixture base).

    ``time`` is omitted when ``created`` is None (absent-timestamp shape);
    each ``texts`` item becomes a ``{"type": "text", "text": ...}`` part in
    order; each ``tool_parts`` tuple becomes ``{"type": "tool", id, name,
    state: {"status": ...}}`` (status lives INSIDE ``state`` — A2);
    ``top_text`` sets a top-level ``"text"`` string (user shape — A4);
    ``content`` is omitted when there are no parts and no ``top_text``.
    """
    entry = {"id": entry_id, "type": entry_type}
    if created is not None:
        entry["time"] = {"created": created}
    content = []
    for text in texts:
        content.append({"type": "text", "text": text})
    for n, (name, status) in enumerate(tool_parts):
        content.append({"type": "tool", "id": f"prt_{n}", "name": name,
                        "state": {"status": status}})
    if content:
        entry["content"] = content
    if top_text is not None:
        entry["text"] = top_text
    if finish is not None:
        entry["finish"] = finish
    return entry


class _FakeResp:
    def __init__(self, payload, status):
        self.payload = payload
        self.status_code = status

    def raise_for_status(self):
        if self.status_code >= 400:
            raise httpx.HTTPStatusError(
                "server error",
                request=httpx.Request("GET", "/"),
                response=httpx.Response(self.status_code))

    def json(self):
        return self.payload


class FakeMessagesClient:
    """Records every request; serves GET /session/<id>/message offline.

    ``get_paths`` records every GET path verbatim (query included), ``posts``
    every POST, ``message_attempts`` the int count of /message GETs and
    ``message_requests`` the raw paths ending in /message. The query-stripped
    suffix ``/message`` is matched BEFORE any generic ``/session/<id>``
    fallback so a /message GET can never be served the session payload.
    """

    def __init__(self, payload, status=200):
        self.payload = payload
        self.status = status
        self.get_paths = []
        self.posts = []
        self.message_attempts = 0
        self.message_requests = []

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def get(self, path):
        self.get_paths.append(path)
        raw = path.split("?", 1)[0]
        if raw.endswith("/message"):
            self.message_attempts += 1
            self.message_requests.append(path)
            return _FakeResp(self.payload, self.status)
        # Generic /session/<id> fallback — never hit by this tool (D-05:
        # exactly one /message GET per call), kept for harness completeness.
        return _FakeResp({"data": []}, self.status)

    def post(self, path, json=None, **kw):
        self.posts.append(path)
        return _FakeResp({}, 204)


def _call(monkeypatch, payload, params, status=200):
    """Patch tools._client.build_client and invoke the handler once."""
    fake = FakeMessagesClient(payload, status=status)
    monkeypatch.setattr(tools._client, "build_client", lambda **kw: fake)
    return json.loads(tools.read_session_messages(params)), fake


def test_schema_declares_doe01_parameters():
    s = schemas.READ_SESSION_MESSAGES_SCHEMA
    props = s["parameters"]["properties"]
    assert set(props.keys()) == {"session_id", "limit", "role",
                                 "last_text_only", "include_tool_parts",
                                 "full_text"}
    assert s["parameters"]["required"] == ["session_id"]
    assert props["limit"]["default"] == 5
    assert props["role"]["default"] == "all"
    assert props["last_text_only"]["default"] is False
    assert props["include_tool_parts"]["default"] is False
    assert props["full_text"]["default"] is True


def test_full_mode_returns_newest_first(monkeypatch):
    # Fixture supplied OLDEST-first with distinct time.created values; the
    # client-side sort must return them newest-first (D-10, Pitfall 4).
    entries = [
        _msg("m_1", texts=["first"], created=100),
        _msg("m_2", texts=["second"], created=200),
        _msg("m_3", texts=["third"], created=300),
    ]
    out, fake = _call(monkeypatch, {"data": entries},
                      {"session_id": "ses_x"})
    assert out["status"] == "ok"
    assert [m["id"] for m in out["messages"]] == ["m_3", "m_2", "m_1"]
    assert out["count"] == 3
    assert fake.message_attempts == 1


def test_full_mode_stable_on_equal_timestamps(monkeypatch):
    # Three entries sharing one time.created: tie-break is message id
    # descending (A7/D-10) — deterministic, not arrival order.
    entries = [
        _msg("m_0", texts=["zero"], created=500),
        _msg("m_a", texts=["ay"], created=500),
        _msg("m_b", texts=["bee"], created=500),
    ]
    out, _ = _call(monkeypatch, {"data": entries},
                   {"session_id": "ses_x"})
    assert [m["id"] for m in out["messages"]] == ["m_b", "m_a", "m_0"]


def test_full_mode_excludes_idle_and_system_rows(monkeypatch):
    # Synthetic idle rows and non assistant/user types never appear (D-12,
    # A3); count equals the assistant+user rows only.
    entries = [
        _msg("m_1", texts=["a"], created=100),                      # assistant
        _msg("idle_1", entry_type="idle", created=150),             # synthetic
        _msg("sys_1", texts=["s"], created=175, entry_type="system"),
        _msg("u_1", top_text="user says hi", created=200,
             entry_type="user"),
        _msg("idle_2", entry_type="idle", created=250),             # synthetic
    ]
    out, _ = _call(monkeypatch, {"data": entries},
                   {"session_id": "ses_x"})
    assert out["status"] == "ok"
    assert [m["id"] for m in out["messages"]] == ["u_1", "m_1"]
    assert out["count"] == 2
    assert all(m["role"] in ("assistant", "user") for m in out["messages"])


def test_full_mode_limit_defaults_to_five(monkeypatch):
    # Seven real messages + idle rows: default limit 5 returns exactly the
    # five newest REAL messages (D-08, Pitfall 6 — idle rows never count).
    entries = []
    for i in range(7):
        entries.append(_msg(f"m_{i}", texts=[f"text {i}"], created=100 + i))
        entries.append(_msg(f"idle_{i}", entry_type="idle", created=100 + i))
    out, _ = _call(monkeypatch, {"data": entries},
                   {"session_id": "ses_x"})
    assert out["status"] == "ok"
    assert out["count"] == 5
    assert [m["id"] for m in out["messages"]] == ["m_6", "m_5", "m_4",
                                                  "m_3", "m_2"]


def test_full_mode_limit_custom_and_above_available(monkeypatch):
    entries = [
        _msg("m_1", texts=["a"], created=100),
        _msg("m_2", texts=["b"], created=200),
        _msg("m_3", texts=["c"], created=300),
    ]
    out, _ = _call(monkeypatch, {"data": entries},
                   {"session_id": "ses_x", "limit": 2})
    assert [m["id"] for m in out["messages"]] == ["m_3", "m_2"]
    assert out["count"] == 2
    # limit larger than available: all three, no padding, no error (R1).
    out2, _ = _call(monkeypatch, {"data": entries},
                    {"session_id": "ses_x", "limit": 50})
    assert out2["status"] == "ok"
    assert out2["count"] == 3
    assert [m["id"] for m in out2["messages"]] == ["m_3", "m_2", "m_1"]


def test_full_mode_empty_session_returns_empty_list(monkeypatch):
    out, fake = _call(monkeypatch, {"data": []}, {"session_id": "ses_x"})
    assert out["status"] == "ok"
    assert out["messages"] == []
    assert out["count"] == 0
    assert out["session_id"] == "ses_x"
    assert fake.message_attempts == 1


def test_single_get_without_query_params(monkeypatch):
    entries = [_msg("m_1", texts=["a"], created=100)]
    out, fake = _call(monkeypatch, {"data": entries},
                      {"session_id": "ses_x"})
    assert out["status"] == "ok"
    assert len(fake.get_paths) == 1
    assert fake.get_paths[0] == "/session/ses_x/message"
    assert fake.message_attempts == 1
    assert fake.message_requests == ["/session/ses_x/message"]


def test_get_only_zero_posts(monkeypatch):
    entries = [_msg("m_1", texts=["a"], created=100)]
    out, fake = _call(monkeypatch, {"data": entries},
                      {"session_id": "ses_x"})
    assert out["status"] == "ok"
    assert fake.posts == []


def test_invalid_session_id_issues_zero_requests(monkeypatch):
    for bad in ("../escape", "w14"):
        out, fake = _call(monkeypatch, {"data": []},
                          {"session_id": bad})
        assert out["status"] == "error", bad
        assert out["detail"], bad
        assert fake.get_paths == [], bad
        assert fake.posts == [], bad


def test_server_error_returns_structured_error(monkeypatch):
    out, fake = _call(monkeypatch, {"data": []},
                      {"session_id": "ses_x"}, status=404)
    assert out["status"] == "error"
    assert out["detail"]
    # The error text carries transport detail only — never message bodies.
    assert "messages" not in out


def test_non_list_payload_returns_structured_error(monkeypatch):
    out, fake = _call(monkeypatch, {"data": {"oops": 1}},
                      {"session_id": "ses_x"})
    assert out["status"] == "error"
    assert out["detail"]
    assert "messages" not in out


def test_missing_session_id_returns_structured_error(monkeypatch):
    out, fake = _call(monkeypatch, {"data": []}, {})
    assert out["status"] == "error"
    assert fake.get_paths == []
    assert fake.posts == []


# --- Task 3: mixed message shapes (user top-level text, absent timestamps,
# --- empty content) — A1/A3/A4 carry-over, D-01/D-07, Pitfall 5.

def test_user_message_top_level_text_returned(monkeypatch):
    # User entries carry a TOP-LEVEL text string, not content[] (A4,
    # Pitfall 3): the handler must still return that exact string.
    entries = [
        _msg("u_1", top_text="hello from user", created=100,
             entry_type="user"),
        _msg("m_1", texts=["assistant reply"], created=200),
    ]
    out, _ = _call(monkeypatch, {"data": entries},
                   {"session_id": "ses_x"})
    assert out["status"] == "ok"
    by_id = {m["id"]: m for m in out["messages"]}
    assert by_id["u_1"]["text"] == "hello from user"
    assert by_id["u_1"]["role"] == "user"
    # Newest-first order holds across entries with and without content[].
    assert [m["id"] for m in out["messages"]] == ["m_1", "u_1"]


def test_missing_or_non_numeric_created_is_none(monkeypatch):
    # Absent time key, string created, and JSON true created all yield
    # created None — never a fabricated timestamp (A1, Pitfall 5: bool
    # subclasses int, so true is NOT a number).
    entries = [
        _msg("m_no_time", texts=["a"]),                       # no time key
        _msg("m_str", texts=["b"], created="not-a-number"),  # string
        _msg("m_bool", texts=["c"], created=True),           # bool trap
        _msg("m_real", texts=["d"], created=999),
    ]
    out, _ = _call(monkeypatch, {"data": entries},
                   {"session_id": "ses_x"})
    assert out["status"] == "ok"
    assert out["count"] == 4
    by_id = {m["id"]: m for m in out["messages"]}
    assert by_id["m_no_time"]["created"] is None
    assert by_id["m_str"]["created"] is None
    assert by_id["m_bool"]["created"] is None
    assert by_id["m_real"]["created"] == 999
    # Entries lacking timestamps sort as the oldest; the real one is newest.
    assert out["messages"][0]["id"] == "m_real"


def test_assistant_message_without_content_yields_empty_text(monkeypatch):
    # content absent OR [] → text "" and the message is STILL returned
    # (no crash, no dropped message, no fabricated text).
    entries = [
        _msg("m_no_content", texts=[], created=100),  # content omitted
        {"id": "m_empty_list", "type": "assistant",
         "time": {"created": 150}, "content": []},   # explicit empty list
        _msg("m_real", texts=["x"], created=200),
    ]
    out, _ = _call(monkeypatch, {"data": entries},
                   {"session_id": "ses_x"})
    assert out["status"] == "ok"
    assert out["count"] == 3
    by_id = {m["id"]: m for m in out["messages"]}
    assert by_id["m_no_content"]["text"] == ""
    assert by_id["m_empty_list"]["text"] == ""
    assert by_id["m_real"]["text"] == "x"


# --- 14-02 Task 1: last_text_only view (D-03, D-04, D-07, D-09, D-12).
# --- Selection: newest ASSISTANT entry with >=1 text part, no finish gate,
# --- chosen by (time.created, id) descending — never "last server entry".

def test_last_text_only_returns_newest_assistant_fields(monkeypatch):
    entries = [
        _msg("m_old", texts=["earlier answer"], created=100),
        _msg("m_new", texts=["newest answer"], created=200),
    ]
    out, fake = _call(monkeypatch, {"data": entries},
                      {"session_id": "ses_x", "last_text_only": True})
    assert out == {"status": "ok", "session_id": "ses_x",
                   "text": "newest answer", "created": 200,
                   "message_id": "m_new"}
    assert set(out) == {"status", "session_id", "text", "created",
                        "message_id"}
    # Read-only and single-fetch (NEG-7): zero POSTs, exactly one GET.
    assert fake.posts == []
    assert len(fake.get_paths) == 1


def test_last_text_only_skips_trailing_user_and_idle(monkeypatch):
    # AC2 trap: the session's final server entry need NOT be an assistant —
    # a trailing user message and a synthetic idle row must be skipped and
    # the newest assistant text still returned.
    entries = [
        _msg("m_1", texts=["answer"], created=100),
        _msg("u_1", top_text="follow-up", created=300, entry_type="user"),
        _msg("idle_1", entry_type="idle", created=400),
    ]
    out, fake = _call(monkeypatch, {"data": entries},
                      {"session_id": "ses_x", "last_text_only": True})
    assert out["text"] == "answer"
    assert out["created"] == 100
    assert out["message_id"] == "m_1"
    assert fake.posts == []
    assert len(fake.get_paths) == 1


def test_last_text_only_selects_by_created_not_server_position(monkeypatch):
    # Server order inverted relative to time (newest FIRST in the list):
    # selection is by (time.created, id) descending, not list position
    # (Pitfall 4 — server order is not guaranteed newest-first).
    entries = [
        _msg("m_new", texts=["newest"], created=200),
        _msg("m_old", texts=["older"], created=100),
    ]
    out, fake = _call(monkeypatch, {"data": entries},
                      {"session_id": "ses_x", "last_text_only": True})
    assert out["text"] == "newest"
    assert out["message_id"] == "m_new"
    assert fake.posts == []
    assert len(fake.get_paths) == 1


def test_last_text_only_skips_tool_only_assistant(monkeypatch):
    # An assistant entry whose content holds only a tool part is never
    # eligible and contributes no text (T-14-10).
    entries = [
        _msg("m_text", texts=["real answer"], created=100),
        _msg("m_tool", created=500, tool_parts=(("bash", "completed"),)),
    ]
    out, fake = _call(monkeypatch, {"data": entries},
                      {"session_id": "ses_x", "last_text_only": True})
    assert out["text"] == "real answer"
    assert out["message_id"] == "m_text"
    assert fake.posts == []
    assert len(fake.get_paths) == 1


def test_last_text_only_has_no_finish_gate(monkeypatch):
    # D-03: NO finish gate — an assistant message carrying text with
    # finish absent or null is still the selected message (differs from
    # _extract_final_text, which requires truthy finish — NEG-4).
    unfinished = _msg("m_unfinished", texts=["unfinished answer"],
                      created=600, finish=None)
    finished = _msg("m_finished", texts=["earlier"], created=500)
    out, fake = _call(monkeypatch, {"data": [unfinished, finished]},
                      {"session_id": "ses_x", "last_text_only": True})
    assert out["text"] == "unfinished answer"
    assert out["created"] == 600
    assert out["message_id"] == "m_unfinished"
    assert fake.posts == []
    assert len(fake.get_paths) == 1
    # Variant: the finish key present with an EXPLICIT None value (not
    # just absent) — same selection, still no gate.
    explicit_none = dict(unfinished, id="m_explicit_none",
                         time={"created": 700}, finish=None)
    out2, fake2 = _call(monkeypatch, {"data": [explicit_none, finished]},
                        {"session_id": "ses_x", "last_text_only": True})
    assert out2["text"] == "unfinished answer"
    assert out2["created"] == 700
    assert out2["message_id"] == "m_explicit_none"
    assert fake2.posts == []
    assert len(fake2.get_paths) == 1


def test_last_text_only_no_assistant_text_is_empty(monkeypatch):
    # D-07/NEG-3: structured empty — exactly two keys, nothing fabricated.
    entries = [
        _msg("u_1", top_text="hi", created=100, entry_type="user"),
        _msg("idle_1", entry_type="idle", created=200),
    ]
    out, fake = _call(monkeypatch, {"data": entries},
                      {"session_id": "ses_x", "last_text_only": True})
    assert out == {"status": "empty", "session_id": "ses_x"}
    assert "text" not in out
    assert "created" not in out
    assert "message_id" not in out
    assert fake.posts == []
    assert len(fake.get_paths) == 1


def test_last_text_only_verbatim_over_1000_chars(monkeypatch):
    # NEG-2 / D-01: the selected text is returned code-point-exact — no
    # strip, no truncation — even past the 1000-code-point mark.
    long_text = ("A" * 700) + "é" + "\n" + ("B" * 500)  # 1202 code points
    assert len(long_text) == 1202
    entries = [_msg("m_1", texts=[long_text], created=100)]
    out, fake = _call(monkeypatch, {"data": entries},
                      {"session_id": "ses_x", "last_text_only": True})
    assert out["text"] == long_text
    assert len(out["text"]) > 1000
    assert fake.posts == []
    assert len(fake.get_paths) == 1


# --- 14-02 Task 3: full_text semantics + separator/contrast locks
# --- (D-01, D-02; SPEC Edge Coverage R3 backstop).

_PADDED = "  first\tline\r\nsecond   line  "


def test_full_text_true_is_code_point_verbatim(monkeypatch):
    # Lock: full_text default (absent/True/None) is code-point-exact —
    # no strip, no whitespace collapse (NEG-2 applies to the true path).
    entries = [_msg("m_1", texts=[_PADDED], created=100)]
    out, fake = _call(monkeypatch, {"data": entries},
                      {"session_id": "ses_x"})
    assert out["messages"][0]["text"] == _PADDED
    assert fake.posts == []
    assert len(fake.get_paths) == 1
    # Explicit None resolves like the default (only literal false compacts).
    out_none, _ = _call(monkeypatch, {"data": entries},
                        {"session_id": "ses_x", "full_text": None})
    assert out_none["messages"][0]["text"] == _PADDED
    out2, fake2 = _call(monkeypatch, {"data": entries},
                        {"session_id": "ses_x", "last_text_only": True})
    assert out2["text"] == _PADDED
    assert fake2.posts == []
    assert len(fake2.get_paths) == 1


def test_full_text_false_collapses_whitespace_without_truncation(monkeypatch):
    # D-02: full_text false collapses CR/LF/tabs/whitespace runs to single
    # spaces and NEVER truncates.
    entries = [_msg("m_1", texts=["line1\r\nline2\t\tline3   line4"],
                    created=100)]
    out, _ = _call(monkeypatch, {"data": entries},
                   {"session_id": "ses_x", "full_text": False})
    assert out["messages"][0]["text"] == "line1 line2 line3 line4"
    # 400-word fixture joined by mixed whitespace — compaction preserves
    # every word and stays >1000 chars (no wake-bound slicing).
    original = ("\r\n\t ").join(f"w{i}" for i in range(400))
    entries2 = [_msg("m_2", texts=[original], created=200)]
    out2, _ = _call(monkeypatch, {"data": entries2},
                    {"session_id": "ses_x", "full_text": False})
    text = out2["messages"][0]["text"]
    assert text == " ".join(original.split())
    assert "\r" not in text and "\n" not in text and "\t" not in text
    assert len(text.split()) == 400
    assert len(text) > 1000
    # Cross-mode: last_text_only + full_text false compacts; default verbatim.
    multi = [_msg("m_3", texts=["alpha\r\nbeta"], created=300)]
    out3, _ = _call(monkeypatch, {"data": multi},
                    {"session_id": "ses_x", "last_text_only": True,
                     "full_text": False})
    assert out3["text"] == "alpha beta"
    out4, _ = _call(monkeypatch, {"data": multi},
                    {"session_id": "ses_x", "last_text_only": True})
    assert out4["text"] == "alpha\r\nbeta"


def test_multi_text_part_separator_is_single_newline(monkeypatch):
    # Held-out backstop (SPEC Edge Coverage R3): two text parts joined by
    # exactly one "\n" — no spaces substituted, no trailing separator.
    entries = [_msg("m_1", texts=["alpha", "beta"], created=100)]
    out, _ = _call(monkeypatch, {"data": entries}, {"session_id": "ses_x"})
    text = out["messages"][0]["text"]
    assert text == "alpha\nbeta"
    assert text != "alpha beta"
    assert text != "alpha\nbeta\n"
    # Padded parts stay verbatim — one "\n" between them, no strip.
    entries2 = [_msg("m_2", texts=["  padded  ", "tail"], created=200)]
    out2, _ = _call(monkeypatch, {"data": entries2}, {"session_id": "ses_x"})
    assert out2["messages"][0]["text"] == "  padded  \ntail"


def test_extract_final_text_contract_unchanged_and_tool_is_verbatim(monkeypatch):
    # Contrast pin (NEG-4): _extract_final_text keeps its finish gate and
    # per-part strip; read_session_messages does neither.
    padded = {"type": "assistant", "finish": "stop",
              "content": [{"type": "text", "text": "  padded  "}]}
    assert tools._extract_final_text([padded]) == "padded"
    unfinished = {"type": "assistant",
                  "content": [{"type": "text", "text": "  padded  "}]}
    assert tools._extract_final_text([unfinished]) is None
    # Same entry shapes through the tool: verbatim text, no finish gate.
    out, _ = _call(monkeypatch, {"data": [_msg("m_pad", texts=["  padded  "],
                                               created=100)]},
                   {"session_id": "ses_x", "last_text_only": True})
    assert out["text"] == "  padded  "
    entries = [_msg("m_pad", texts=["  padded  "], created=100),
               _msg("m_unf", texts=["unfinished"], created=200, finish=None)]
    out2, _ = _call(monkeypatch, {"data": entries},
                    {"session_id": "ses_x", "last_text_only": True})
    assert out2["message_id"] == "m_unf"
    assert out2["text"] == "unfinished"


# --- 14-03 Task 1: role filter + role validation (D-09, A3, D-07) ---


def test_role_user_returns_only_user_messages(monkeypatch):
    # role "user" returns ONLY type=="user" rows; the assistant, system and
    # synthetic idle rows never surface (D-09, A3).
    entries = [
        _msg("m_a", texts=["answer"], created=300),
        _msg("m_u", top_text="question", created=200, entry_type="user"),
        _msg("m_s", texts=["sys"], created=100, entry_type="system"),
        _msg("m_i", created=50, entry_type="idle"),
    ]
    out, fake = _call(monkeypatch, {"data": entries},
                      {"session_id": "ses_x", "role": "user"})
    assert out["status"] == "ok"
    assert [m["id"] for m in out["messages"]] == ["m_u"]
    assert out["count"] == 1
    assert fake.posts == []
    assert len(fake.get_paths) == 1


def test_role_assistant_returns_only_assistant_messages(monkeypatch):
    # role "assistant" returns ONLY type=="assistant" rows.
    entries = [
        _msg("m_a", texts=["answer"], created=300),
        _msg("m_u", top_text="question", created=200, entry_type="user"),
        _msg("m_s", texts=["sys"], created=100, entry_type="system"),
        _msg("m_i", created=50, entry_type="idle"),
    ]
    out, fake = _call(monkeypatch, {"data": entries},
                      {"session_id": "ses_x", "role": "assistant"})
    assert out["status"] == "ok"
    assert [m["id"] for m in out["messages"]] == ["m_a"]
    assert out["count"] == 1
    assert fake.posts == []
    assert len(fake.get_paths) == 1


def test_role_all_and_absent_role_return_assistant_and_user_only(monkeypatch):
    # A3 pin: role "all" (and the absent-role default) means type in
    # {assistant, user} ONLY — system and idle rows never appear under any
    # role value (D-12 exclusion stays defence-in-depth).
    entries = [
        _msg("m_a", texts=["answer"], created=300),
        _msg("m_u", top_text="question", created=200, entry_type="user"),
        _msg("m_s", texts=["sys"], created=100, entry_type="system"),
        _msg("m_i", created=50, entry_type="idle"),
    ]
    out_absent, fake1 = _call(monkeypatch, {"data": entries},
                              {"session_id": "ses_x"})
    out_all, fake2 = _call(monkeypatch, {"data": entries},
                           {"session_id": "ses_x", "role": "all"})
    ids_absent = [m["id"] for m in out_absent["messages"]]
    ids_all = [m["id"] for m in out_all["messages"]]
    assert ids_absent == ["m_a", "m_u"]  # newest-first
    assert ids_all == ["m_a", "m_u"]
    assert out_absent["count"] == 2
    assert out_all["count"] == 2
    assert "m_s" not in ids_absent and "m_i" not in ids_absent
    assert "m_s" not in ids_all and "m_i" not in ids_all
    assert fake1.posts == [] and fake2.posts == []
    assert len(fake1.get_paths) == 1 and len(fake2.get_paths) == 1


def test_unknown_role_returns_structured_error_with_zero_requests(monkeypatch):
    # Closed set: an unknown role returns the D-07 error envelope and
    # issues ZERO requests (D-09, T-14-11).
    entries = [_msg("m_a", texts=["answer"], created=300)]
    out, fake = _call(monkeypatch, {"data": entries},
                      {"session_id": "ses_x", "role": "everything"})
    assert out["status"] == "error"
    assert out["detail"]
    assert fake.get_paths == []
    assert fake.posts == []


def test_last_text_only_ignores_role(monkeypatch):
    # D-09 interaction lock (14-02 hand-off): last_text_only ignores role —
    # a newer user message is still skipped, the newest ASSISTANT text is
    # returned in the exact five-key ok shape.
    entries = [
        _msg("m_new", texts=["final answer"], created=500),
        _msg("m_ask", top_text="later question", created=900,
             entry_type="user"),
    ]
    out, fake = _call(monkeypatch, {"data": entries},
                      {"session_id": "ses_x", "last_text_only": True,
                       "role": "user"})
    assert out["status"] == "ok"
    assert out["text"] == "final answer"
    assert out["message_id"] == "m_new"
    assert set(out) == {"status", "session_id", "text", "created",
                        "message_id"}
    assert fake.posts == []
    assert len(fake.get_paths) == 1


# --- 14-03 Task 3: include_tool_parts extraction + limit precision ---


def test_include_tool_parts_default_omits_key(monkeypatch):
    # D-11 default: false → the tool_parts key is absent entirely (never
    # None, never []) — in full mode AND the last_text_only five-key shape.
    entry = _msg("m_a", texts=["working"], created=300,
                 tool_parts=(("bash", "completed"),))
    out, fake = _call(monkeypatch, {"data": [entry]},
                      {"session_id": "ses_x"})
    assert out["status"] == "ok"
    assert all("tool_parts" not in m for m in out["messages"])
    assert fake.posts == []
    assert len(fake.get_paths) == 1
    out2, fake2 = _call(monkeypatch, {"data": [entry]},
                        {"session_id": "ses_x", "last_text_only": True,
                         "include_tool_parts": True})
    assert set(out2) == {"status", "session_id", "text", "created",
                         "message_id"}
    assert fake2.posts == []
    assert len(fake2.get_paths) == 1


def test_include_tool_parts_true_returns_verbatim_names_and_status_in_server_order(monkeypatch):
    # D-11 / R4: verbatim {name, status} objects in server order.
    entry = _msg("m_a", texts=["working"], created=300,
                 tool_parts=(("bash", "completed"), ("edit", "running")))
    out, fake = _call(monkeypatch, {"data": [entry]},
                      {"session_id": "ses_x", "include_tool_parts": True})
    assert out["status"] == "ok"
    assert out["messages"][0]["tool_parts"] == [
        {"name": "bash", "status": "completed"},
        {"name": "edit", "status": "running"},
    ]
    assert fake.posts == []
    assert len(fake.get_paths) == 1


def test_include_tool_parts_tool_free_message_yields_empty_list(monkeypatch):
    # R4 adjacency edge: a message with no tool parts yields tool_parts []
    # — no crash, no invented entries; both messages still present.
    entries = [
        _msg("m_u", top_text="question", created=200, entry_type="user"),
        _msg("m_a", texts=["answer"], created=100),
    ]
    out, fake = _call(monkeypatch, {"data": entries},
                      {"session_id": "ses_x", "include_tool_parts": True})
    assert out["status"] == "ok"
    assert out["count"] == 2
    for m in out["messages"]:
        assert m["tool_parts"] == []
    assert fake.posts == []
    assert len(fake.get_paths) == 1


def test_tool_part_status_comes_from_state_not_top_level(monkeypatch):
    # A2 pin: name is top-level on the part; status lives INSIDE state.
    # A top-level status on the part is IGNORED; a part with no state key
    # yields status None.
    entry = _msg("m_a", texts=["x"], created=100)
    entry["content"] = [
        {"type": "text", "text": "x"},
        {"type": "tool", "id": "prt_1", "name": "bash",
         "status": "ignored", "state": {"status": "completed"}},
        {"type": "tool", "id": "prt_2", "name": "edit"},
    ]
    out, fake = _call(monkeypatch, {"data": [entry]},
                      {"session_id": "ses_x", "include_tool_parts": True})
    assert out["status"] == "ok"
    assert out["messages"][0]["tool_parts"] == [
        {"name": "bash", "status": "completed"},
        {"name": "edit", "status": None},
    ]
    assert fake.posts == []
    assert len(fake.get_paths) == 1


def test_limit_rejects_bool_float_string_and_nonpositive(monkeypatch):
    # D-08 / T-14-11: bool rejected BEFORE the int check (bool subclasses
    # int), then non-int, then <= 0 — every bad limit is a structured error
    # with zero requests issued.
    for bad in [True, 5.0, "5", 0, -1]:
        out, fake = _call(monkeypatch, {"data": []},
                          {"session_id": "ses_x", "limit": bad})
        assert out["status"] == "error", f"limit={bad!r} must be rejected"
        assert out["detail"]
        assert fake.get_paths == []
        assert fake.posts == []


def test_limit_null_resolves_to_default_five(monkeypatch):
    # WR-02: an explicit JSON null on limit resolves like the sibling
    # optional params role/full_text — the documented default 5 applies
    # (seven real messages → five newest) instead of a hard error. The
    # bool-first precision order is untouched: True is still rejected by
    # test_limit_rejects_bool_float_string_and_nonpositive above.
    entries = [_msg(f"m_{i}", texts=[f"text {i}"], created=100 + i)
               for i in range(7)]
    out, fake = _call(monkeypatch, {"data": entries},
                      {"session_id": "ses_x", "limit": None})
    assert out["status"] == "ok"
    assert out["count"] == 5
    assert [m["id"] for m in out["messages"]] == ["m_6", "m_5", "m_4",
                                                   "m_3", "m_2"]
    assert len(fake.get_paths) == 1
    assert fake.posts == []


def test_numeric_id_mixed_with_string_ids_sorts_without_error(monkeypatch):
    # IN-02: _entry_sort_key coerces the id to str, so a numeric id among
    # string ids cannot raise TypeError in the tuple comparison (the outer
    # except would otherwise turn the whole call into "unexpected: ...").
    # Equal created values force the id tie-break: descending order is
    # still (created, id) — "m_b" > "7" lexicographically on equal times.
    entries = [
        _msg("m_a", texts=["newest"], created=300),
        _msg("m_b", texts=["tie string"], created=200),
        _msg(7, texts=["tie numeric"], created=200),
        _msg("m_0", texts=["oldest"], created=100),
    ]
    out, fake = _call(monkeypatch, {"data": entries},
                      {"session_id": "ses_x"})
    assert out["status"] == "ok"
    assert [m["id"] for m in out["messages"]] == ["m_a", "m_b", 7, "m_0"]
    assert len(fake.get_paths) == 1
    assert fake.posts == []


def test_bool_flags_reject_non_bool_values_with_zero_requests(monkeypatch):
    # IN-01: last_text_only / include_tool_parts / full_text are validated
    # like limit/role — the schema declares them boolean, so a present
    # non-bool is a structured error with ZERO requests. Truthiness
    # coercion is gone: string "false" must not select verbatim mode and
    # int 0 must not silently select compaction.
    for flag in ("last_text_only", "include_tool_parts", "full_text"):
        for bad in ("false", "true", 0, 1):
            out, fake = _call(monkeypatch, {"data": []},
                              {"session_id": "ses_x", flag: bad})
            assert out["status"] == "error", f"{flag}={bad!r} must be rejected"
            assert out["detail"]
            assert fake.get_paths == []
            assert fake.posts == []


def test_bool_flags_accept_valid_bools_and_none_defaults(monkeypatch):
    # IN-01 counterpart: the valid bool paths still work, and absent/None
    # keeps the documented defaults exactly (last_text_only=false,
    # include_tool_parts=false, full_text=true).
    entries = [_msg("m_1", texts=["line1\nline2"], created=100)]

    # All three valid bools in one call: full_text=False compacts,
    # include_tool_parts=True decorates (tool-free message -> []).
    out, fake = _call(monkeypatch, {"data": entries},
                      {"session_id": "ses_x", "last_text_only": False,
                       "include_tool_parts": True, "full_text": False})
    assert out["status"] == "ok"
    assert out["messages"][0]["text"] == "line1 line2"
    assert out["messages"][0]["tool_parts"] == []
    assert len(fake.get_paths) == 1 and fake.posts == []

    # Omitted flags and explicit None each resolve to the documented
    # defaults: verbatim text, tool_parts key absent, full mode.
    for params in ({"session_id": "ses_x"},
                   {"session_id": "ses_x", "last_text_only": None,
                    "include_tool_parts": None, "full_text": None}):
        out, fake = _call(monkeypatch, {"data": entries}, params)
        assert out["status"] == "ok"
        assert out["messages"][0]["text"] == "line1\nline2"
        assert "tool_parts" not in out["messages"][0]
        assert len(fake.get_paths) == 1 and fake.posts == []

    # last_text_only=True still returns the newest assistant text.
    out, fake = _call(monkeypatch, {"data": entries},
                      {"session_id": "ses_x", "last_text_only": True})
    assert out["status"] == "ok"
    assert out["text"] == "line1\nline2"
    assert len(fake.get_paths) == 1 and fake.posts == []
