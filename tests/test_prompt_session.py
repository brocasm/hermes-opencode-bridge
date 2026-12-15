import json
import sys
from pathlib import Path
import pytest

# Plugin source lives in the repo (plugin/) and is the source of truth; the
# installed copy under ~/.hermes/plugins is a deployment of it. Import
# repo-first so tests always exercise the committed code.
REPO_PLUGIN_DIR = Path(__file__).resolve().parents[1] / "plugin"
INSTALLED_PLUGIN_DIR = Path.home() / ".hermes" / "plugins" / "hermes-opencode-bridge"
PLUGIN_DIR = REPO_PLUGIN_DIR if REPO_PLUGIN_DIR.is_dir() else INSTALLED_PLUGIN_DIR
sys.path.insert(0, str(PLUGIN_DIR))

import schemas  # noqa: E402
import tools  # noqa: E402


class FakeProcess:
    def __init__(self, stdout="", stderr="", returncode=0):
        self.stdout = stdout
        self.stderr = stderr
        self.returncode = returncode


class FakeHerdr:
    """Offline recorder for the herdr CLI used by ``prompt_session``.

    Captures every argv passed to ``tools.subprocess.run`` in ``invocations``
    and answers herdr 0.9.5 RPC envelopes ``{"id": "cli:<cmd>", "result":
    {...}, "type": ...}`` for ``agent list`` / ``agent get`` / ``agent
    prompt``. Any unexpected argv raises AssertionError — the tool may only
    issue read (list/get) plus the single initial prompt call. Configurable:
    agent list entries, ``agent get`` seq/rc (best-effort snapshot failure),
    prompt rc/stderr (failure path).
    """

    def __init__(self, agents=(), get_seq=7, get_rc=0, prompt_rc=0,
                 prompt_stderr="", post_get_seq=None, post_get_rc=0,
                 get_agent_session=None):
        self.agents = list(agents)
        self.get_seq = get_seq
        self.get_rc = get_rc
        self.prompt_rc = prompt_rc
        self.prompt_stderr = prompt_stderr
        # Settle-window configuration (15-02): the pre-prompt snapshot keeps
        # get_rc/get_seq (plus optional typed get_agent_session); every
        # `agent get` AFTER the initial `agent prompt` is served from
        # post_get_seq — a per-call list of {state_change_seq, agent_status,
        # agent_session?} snapshots indexed by post-prompt get count (last
        # entry repeats). post_get_rc fails those polls. Default (no
        # post_get_seq): every post-prompt get reports state_change_seq
        # bumped by one — dispatch observable on the first poll.
        self.post_get_seq = post_get_seq
        self.post_get_rc = post_get_rc
        self.get_agent_session = get_agent_session
        self.invocations = []
        self._prompted = False
        self._post_count = 0

    @property
    def list_calls(self):
        return [a for a in self.invocations if a[1:3] == ["agent", "list"]]

    @property
    def get_calls(self):
        return [a for a in self.invocations if a[1:3] == ["agent", "get"]]

    @property
    def prompt_calls(self):
        return [a for a in self.invocations if a[1:3] == ["agent", "prompt"]]

    def run(self, argv, **kwargs):
        self.invocations.append(list(argv))
        step = argv[1] if len(argv) > 1 else ""
        sub = argv[2] if len(argv) > 2 else ""
        if step == "agent" and sub == "list":
            env = {"id": "cli:agent:list",
                   "result": {"agents": self.agents},
                   "type": "agent_list"}
            return FakeProcess(stdout=json.dumps(env), returncode=0)
        if step == "agent" and sub == "get":
            if not self._prompted:
                if self.get_rc != 0:
                    return FakeProcess(stdout="", stderr="get boom",
                                       returncode=self.get_rc)
                agent = {"name": argv[3],
                         "agent_status": "idle",
                         "state_change_seq": self.get_seq}
                if self.get_agent_session is not None:
                    agent["agent_session"] = self.get_agent_session
                env = {"id": "cli:agent:get",
                       "result": {"agent": agent},
                       "type": "agent_updated"}
                return FakeProcess(stdout=json.dumps(env), returncode=0)
            # Post-prompt poll (settle window): configured failure mode first.
            self._post_count += 1
            if self.post_get_rc != 0:
                return FakeProcess(stdout="", stderr="get boom",
                                   returncode=self.post_get_rc)
            if self.post_get_seq is not None:
                snap = self.post_get_seq[min(self._post_count - 1,
                                             len(self.post_get_seq) - 1)]
                seq = snap.get("state_change_seq", self.get_seq + 1)
                status = snap.get("agent_status", "idle")
                agent = {"name": argv[3], "agent_status": status,
                         "state_change_seq": seq}
                if snap.get("agent_session") is not None:
                    agent["agent_session"] = snap["agent_session"]
            else:
                agent = {"name": argv[3],
                         "agent_status": "idle",
                         "state_change_seq": self.get_seq + 1}
            env = {"id": "cli:agent:get",
                   "result": {"agent": agent},
                   "type": "agent_updated"}
            return FakeProcess(stdout=json.dumps(env), returncode=0)
        if step == "agent" and sub == "prompt":
            self._prompted = True
            if self.prompt_rc != 0:
                return FakeProcess(stdout="", stderr=self.prompt_stderr,
                                   returncode=self.prompt_rc)
            env = {"id": "cli:agent:prompt",
                   "result": {"type": "ok"},
                   "type": "prompt_submitted"}
            return FakeProcess(stdout=json.dumps(env), returncode=0)
        raise AssertionError(f"unexpected argv {argv}")


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    """Non-herdr context by default (issue #3): fake CLI answers probes."""
    monkeypatch.delenv("HERDR_ENV", raising=False)
    monkeypatch.setattr(tools.shutil, "which", lambda name: "/usr/bin/herdr")


def _install(monkeypatch, fake):
    """Point ``tools.subprocess.run`` at the recorder — never a real herdr."""
    monkeypatch.setattr(tools.subprocess, "run", fake.run)
    return fake


def test_schema_declares_prompt_session_contract():
    # D-01: PROMPT_SESSION_SCHEMA is ported verbatim from the installed tree;
    # 15-02 (D-02) adds settle_timeout_ms additively — existing properties and
    # required stay unchanged.
    schema = schemas.PROMPT_SESSION_SCHEMA
    assert schema["type"] == "object"
    assert set(schema["properties"]) == {"agent_name", "session_id", "prompt",
                                         "settle_timeout_ms"}
    assert schema["required"] == ["prompt"]
    assert schema["properties"]["prompt"]["type"] == "string"
    # The prompt is documented as the verbatim instruction (multi-line safe).
    assert "verbatim" in schema["properties"]["prompt"]["description"]


def test_prompt_required_non_empty(monkeypatch):
    # Validation-before-call discipline (D-02 / Phase 14 IN-01): zero herdr
    # invocations for any invalid prompt.
    fake = _install(monkeypatch, FakeHerdr())
    for params in ({}, {"prompt": ""}, {"prompt": "   "}):
        out = json.loads(tools.prompt_session(params))
        assert out["status"] == "error"
        assert out.get("detail")
    assert fake.invocations == []


def test_agent_name_or_session_id_required(monkeypatch):
    fake = _install(monkeypatch, FakeHerdr())
    out = json.loads(tools.prompt_session({"prompt": "hi"}))
    assert out["status"] == "error"
    assert fake.invocations == []


def test_invalid_agent_name_rejected_before_any_herdr_call(monkeypatch):
    # Arg/flag injection gate (T-15-01): the regex shape is named in the
    # error and no herdr call is issued.
    fake = _install(monkeypatch, FakeHerdr())
    for name in ("../bad", "Upper", "-flag"):
        out = json.loads(tools.prompt_session({"agent_name": name,
                                               "prompt": "hi"}))
        assert out["status"] == "error"
        assert "^[a-z][a-z0-9_-]{0,31}$" in out["detail"]
    assert fake.invocations == []


def test_invalid_session_id_rejected_before_any_herdr_call(monkeypatch):
    # Strict ses_ gate (T-15-01): path-steering and non-ses ids rejected
    # before any herdr call.
    fake = _install(monkeypatch, FakeHerdr())
    for sid in ("../escape", "w14"):
        out = json.loads(tools.prompt_session({"session_id": sid,
                                               "prompt": "hi"}))
        assert out["status"] == "error"
    assert fake.invocations == []


def test_herdr_missing_on_path_returns_error(monkeypatch):
    monkeypatch.setattr(tools.shutil, "which", lambda name: None)
    fake = FakeHerdr()
    monkeypatch.setattr(tools.subprocess, "run", fake.run)
    out = json.loads(tools.prompt_session({"agent_name": "worker-1",
                                           "prompt": "go"}))
    assert out["status"] == "error"
    detail = out["detail"].lower()
    assert "herdr" in detail and "path" in detail
    assert fake.invocations == []


def test_session_id_resolved_via_agent_list(monkeypatch):
    fake = _install(monkeypatch, FakeHerdr(
        agents=[{"name": "worker-1",
                 "agent_session": {"value": "ses_resolved"}}]))
    out = json.loads(tools.prompt_session({"session_id": "ses_resolved",
                                           "prompt": "go"}))
    assert out["status"] == "ok"
    assert out["sent"] is True
    assert out["agent_name"] == "worker-1"
    assert out["session_id"] == "ses_resolved"
    assert out["mode"] == "herdr"
    assert len(fake.prompt_calls) == 1
    assert fake.prompt_calls[0][3] == "worker-1"


def test_unknown_session_id_returns_error(monkeypatch):
    fake = _install(monkeypatch, FakeHerdr(
        agents=[{"name": "worker-1",
                 "agent_session": {"value": "ses_other"}}]))
    out = json.loads(tools.prompt_session({"session_id": "ses_missing",
                                           "prompt": "go"}))
    assert out["status"] == "error"
    assert fake.prompt_calls == []


def test_prompt_passed_verbatim_as_single_argv_token(monkeypatch):
    # D-01/D-07 argv passthrough: no shell interpolation, multi-line/quotes/
    # backticks arrive byte-identical as ONE argv token. Backstop (must-have):
    # with agent_name given the tool never calls `herdr agent list`.
    prompt = 'line one\nline "two" `three` & $FOUR\n'
    fake = _install(monkeypatch, FakeHerdr())
    out = json.loads(tools.prompt_session({"agent_name": "worker-1",
                                           "prompt": prompt}))
    assert out["status"] == "ok"
    assert len(fake.prompt_calls) == 1
    argv = fake.prompt_calls[0]
    assert argv[:4] == ["herdr", "agent", "prompt", "worker-1"]
    assert argv[4] == prompt
    assert len(argv) == 5
    assert fake.list_calls == []


def test_prompt_failure_returns_structured_error(monkeypatch):
    # Failure path: structured error, no exception escapes, detail carries
    # the herdr CLI error only (T-15-03: the prompt is never echoed).
    fake = _install(monkeypatch, FakeHerdr(prompt_rc=2, prompt_stderr="boom"))
    out = json.loads(tools.prompt_session({"agent_name": "worker-1",
                                           "prompt": "do it"}))
    assert out["status"] == "error"
    assert out["agent_name"] == "worker-1"
    assert out["detail"]
    assert "do it" not in out["detail"]


def test_success_response_contract_keys(monkeypatch):
    # D-01: the installed 7-key contract is preserved (15-02/D-03 adds
    # state_change_seq_after, agent_status and settled additively).
    fake = _install(monkeypatch, FakeHerdr(get_seq=7))
    raw = tools.prompt_session({"agent_name": "worker-1", "prompt": "go",
                                "settle_timeout_ms": 500})
    out = json.loads(raw)  # response is parseable JSON
    assert {"status", "sent", "agent_name", "session_id",
            "state_change_seq_before", "mode", "note"} <= set(out)
    assert out["state_change_seq_before"] == 7
    assert isinstance(out["note"], str) and out["note"]
    # The pre-prompt snapshot is the FIRST `herdr agent get`, before the
    # prompt; settle polling happens after the send.
    assert fake.get_calls
    assert fake.invocations.index(fake.get_calls[0]) < \
        fake.invocations.index(fake.prompt_calls[0])


def test_pre_prompt_get_failure_leaves_before_none(monkeypatch):
    # Best-effort snapshot: a failing pre-prompt `agent get` never raises;
    # the prompt still goes out and state_change_seq_before stays None.
    fake = _install(monkeypatch, FakeHerdr(get_rc=1))
    out = json.loads(tools.prompt_session({"agent_name": "worker-1",
                                           "prompt": "go",
                                           "settle_timeout_ms": 100}))
    assert out["status"] == "ok"
    assert out["sent"] is True
    assert out["state_change_seq_before"] is None
    assert len(fake.prompt_calls) == 1


# ---------------------------------------------------------------------------
# Phase 15 plan 15-02: bounded settle window (WAKE-14/15/17, D-02/D-03/D-04)
# ---------------------------------------------------------------------------

def test_settle_success_seq_advances(monkeypatch):
    # WAKE-14/15: post-prompt gets 10, 10, 11 against pre-prompt 10 →
    # settled on the strict `>` bump; polling stops at the 11 tick.
    fake = _install(monkeypatch, FakeHerdr(
        get_seq=10,
        post_get_seq=[{"state_change_seq": 10, "agent_status": "idle"},
                      {"state_change_seq": 10, "agent_status": "idle"},
                      {"state_change_seq": 11, "agent_status": "busy"}]))
    out = json.loads(tools.prompt_session(
        {"agent_name": "worker-1", "prompt": "hi", "settle_timeout_ms": 2000}))
    assert out["status"] == "ok"
    assert out["sent"] is True
    assert out["settled"] is True
    assert out["state_change_seq_before"] == 10
    assert out["state_change_seq_after"] == 11
    assert out["agent_status"] == "busy"
    assert "reason" not in out
    # Exactly one prompt send; get polling stopped after the settling tick
    # (1 pre-prompt + 3 post-prompt gets, no further polls).
    assert len(fake.prompt_calls) == 1
    assert len(fake.get_calls) == 4


def test_settle_timeout_never_bumps(monkeypatch):
    # WAKE-17/D-04: seq never exceeds before → timeout shape, never raises.
    fake = _install(monkeypatch, FakeHerdr(
        get_seq=10,
        post_get_seq=[{"state_change_seq": 10, "agent_status": "busy"}]))
    out = json.loads(tools.prompt_session(
        {"agent_name": "worker-1", "prompt": "hi", "settle_timeout_ms": 120}))
    assert out["status"] == "ok"
    assert out["sent"] is True
    assert out["settled"] is False
    assert out["reason"] == "settle_timeout"
    assert out["state_change_seq_before"] == 10
    assert out["state_change_seq_after"] == 10
    assert out["agent_status"] == "busy"
    assert len(fake.prompt_calls) == 1


def test_settle_response_fields_both_paths(monkeypatch):
    # WAKE-15/D-03/D-04: both paths carry the installed 7 keys PLUS
    # state_change_seq_after, agent_status and settled.
    installed = {"status", "sent", "agent_name", "session_id",
                 "state_change_seq_before", "mode", "note"}
    added = {"state_change_seq_after", "agent_status", "settled"}
    _install(monkeypatch, FakeHerdr(
        get_seq=10,
        post_get_seq=[{"state_change_seq": 11, "agent_status": "busy"}]))
    settled = json.loads(tools.prompt_session(
        {"agent_name": "worker-1", "prompt": "hi", "settle_timeout_ms": 2000}))
    assert installed <= set(settled) and added <= set(settled)
    assert settled["mode"] == "herdr"
    assert settled["settled"] is True
    assert "reason" not in settled
    _install(monkeypatch, FakeHerdr(
        get_seq=10,
        post_get_seq=[{"state_change_seq": 10, "agent_status": "idle"}]))
    timeout = json.loads(tools.prompt_session(
        {"agent_name": "worker-1", "prompt": "hi", "settle_timeout_ms": 120}))
    assert installed <= set(timeout) and added <= set(timeout)
    assert timeout["settled"] is False
    assert timeout["reason"] == "settle_timeout"


def test_settle_adjacency_seq_equal_is_not_settled(monkeypatch):
    # SPEC adjacency edge: seq == before for the whole window is NOT settled;
    # before+1 on the first post-prompt get IS settled (strict `>`).
    _install(monkeypatch, FakeHerdr(
        get_seq=10,
        post_get_seq=[{"state_change_seq": 10, "agent_status": "idle"}]))
    out = json.loads(tools.prompt_session(
        {"agent_name": "worker-1", "prompt": "hi", "settle_timeout_ms": 60}))
    assert out["settled"] is False
    assert out["reason"] == "settle_timeout"
    bumped = _install(monkeypatch, FakeHerdr(
        get_seq=10,
        post_get_seq=[{"state_change_seq": 11, "agent_status": "busy"}]))
    out = json.loads(tools.prompt_session(
        {"agent_name": "worker-1", "prompt": "hi", "settle_timeout_ms": 2000}))
    assert out["settled"] is True
    assert out["state_change_seq_after"] == 11
    assert len(bumped.prompt_calls) == 1


def test_settle_timeout_validation_rejects_invalid_values_before_herdr(monkeypatch):
    # D-02 / SPEC unclassified-1 / Phase-14 IN-01 bool-first discipline:
    # invalid settle_timeout_ms → structured error with ZERO herdr
    # invocations; explicit None resolves to the default and succeeds.
    for bad in (0, -1, True, False, "3000", 1.5):
        fake = _install(monkeypatch, FakeHerdr())
        out = json.loads(tools.prompt_session(
            {"agent_name": "worker-1", "prompt": "hi",
             "settle_timeout_ms": bad}))
        assert out["status"] == "error", f"value {bad!r} must be rejected"
        assert out.get("detail")
        assert fake.invocations == [], f"value {bad!r} must not reach herdr"
    fake = _install(monkeypatch, FakeHerdr())
    out = json.loads(tools.prompt_session(
        {"agent_name": "worker-1", "prompt": "hi", "settle_timeout_ms": None}))
    assert out["status"] == "ok"
    assert out["settled"] is True


def test_settle_schema_exposes_default_3000():
    # D-02 additive schema: settle_timeout_ms integer default 3000 with a
    # non-empty description; existing properties and required unchanged.
    props = schemas.PROMPT_SESSION_SCHEMA["properties"]
    settle = props["settle_timeout_ms"]
    assert settle["type"] == "integer"
    assert settle["default"] == 3000
    assert settle.get("description")
    assert props["agent_name"]["type"] == "string"
    assert props["session_id"]["type"] == "string"
    assert props["prompt"]["type"] == "string"
    assert schemas.PROMPT_SESSION_SCHEMA["required"] == ["prompt"]


def test_settle_elapsed_within_bound(monkeypatch):
    # WAKE-17 prohibition: never blocks past the configured bound (hard
    # tolerance 0.2s); the sleep before the next poll is clamped to the
    # remaining deadline.
    import time as _time
    fake = _install(monkeypatch, FakeHerdr(
        get_seq=10,
        post_get_seq=[{"state_change_seq": 10, "agent_status": "idle"}]))
    start = _time.monotonic()
    out = json.loads(tools.prompt_session(
        {"agent_name": "worker-1", "prompt": "hi", "settle_timeout_ms": 120}))
    elapsed = _time.monotonic() - start
    assert out["settled"] is False
    assert elapsed < 0.120 + 0.2, f"elapsed {elapsed:.3f}s exceeds bound"


def test_settle_poll_count_bounded_by_deadline(monkeypatch):
    # D-02 interval: a fixed 250 ms poll interval with remaining-time clamp
    # cannot spin unbounded — post-prompt gets stay within the 120 ms bound
    # (>=1, <=4) and the single initial prompt is never duplicated.
    fake = _install(monkeypatch, FakeHerdr(
        get_seq=10,
        post_get_seq=[{"state_change_seq": 10, "agent_status": "idle"}]))
    out = json.loads(tools.prompt_session(
        {"agent_name": "worker-1", "prompt": "hi", "settle_timeout_ms": 120}))
    assert out["settled"] is False
    post_gets = len(fake.get_calls) - 1  # minus the pre-prompt snapshot get
    assert 1 <= post_gets <= 4, f"unbounded polling: {post_gets} post gets"
    assert len(fake.prompt_calls) == 1


# ---------------------------------------------------------------------------
# Phase 15 plan 15-02 task 3: edge pins (before-None, poll failure,
# session_id backfill/preserve, residual-race note) — Pitfall 2, SPEC
# unclassified-2, Research Open Questions 1 & 2, WAKE-19.
# ---------------------------------------------------------------------------

def test_settle_before_none_never_settles(monkeypatch):
    # Pitfall 2 / D-04: a failed pre-prompt get leaves before None — the
    # tool can never claim settled; it resolves to the timeout shape with
    # the last observed seq, never raising.
    fake = _install(monkeypatch, FakeHerdr(
        get_rc=1,
        post_get_seq=[{"state_change_seq": 5, "agent_status": "idle"}]))
    out = json.loads(tools.prompt_session(
        {"agent_name": "worker-1", "prompt": "hi", "settle_timeout_ms": 120}))
    assert out["status"] == "ok"
    assert out["settled"] is False
    assert out["reason"] == "settle_timeout"
    assert out["state_change_seq_before"] is None
    assert out["state_change_seq_after"] == 5  # last observed
    assert len(fake.prompt_calls) == 1


def test_settle_get_failure_mid_poll_takes_timeout_path(monkeypatch):
    # SPEC unclassified-2 / D-04: every post-prompt get fails → the timeout
    # path, bounded and never raising.
    fake = _install(monkeypatch, FakeHerdr(get_seq=10, post_get_rc=1))
    out = json.loads(tools.prompt_session(
        {"agent_name": "worker-1", "prompt": "hi", "settle_timeout_ms": 120}))
    assert out["status"] == "ok"
    assert out["settled"] is False
    assert out["reason"] == "settle_timeout"
    post_gets = len(fake.get_calls) - 1
    assert 1 <= post_gets <= 4, f"unbounded polling: {post_gets} post gets"
    assert len(fake.prompt_calls) == 1


def test_session_id_backfilled_from_agent_get(monkeypatch):
    # Research Open Question 2 / D-03 additive: caller supplied only
    # agent_name — the observed agent_session fills session_id.
    fake = _install(monkeypatch, FakeHerdr(
        get_agent_session={"value": "ses_observed"}))
    out = json.loads(tools.prompt_session(
        {"agent_name": "worker-1", "prompt": "hi", "settle_timeout_ms": 200}))
    assert out["status"] == "ok"
    assert out["agent_name"] == "worker-1"
    assert out["session_id"] == "ses_observed"
    assert len(fake.prompt_calls) == 1


def test_caller_session_id_never_overwritten(monkeypatch):
    # T-15-08 / Open Question 2: a caller-supplied session_id is returned
    # unchanged even when the observed payload differs.
    fake = _install(monkeypatch, FakeHerdr(
        get_agent_session={"value": "ses_other"}))
    out = json.loads(tools.prompt_session(
        {"agent_name": "worker-1", "session_id": "ses_caller",
         "prompt": "hi", "settle_timeout_ms": 200}))
    assert out["status"] == "ok"
    assert out["session_id"] == "ses_caller"
    assert len(fake.prompt_calls) == 1


def test_note_documents_residual_race_and_observability_causality(monkeypatch):
    # WAKE-19 / Open Question 1: the note pins the residual race (re-enumerate
    # before re-prompting) and observability-only causality on BOTH paths.
    _install(monkeypatch, FakeHerdr(
        get_seq=10,
        post_get_seq=[{"state_change_seq": 11, "agent_status": "busy"}]))
    settled = json.loads(tools.prompt_session(
        {"agent_name": "worker-1", "prompt": "hi", "settle_timeout_ms": 2000}))
    _install(monkeypatch, FakeHerdr(
        get_seq=10,
        post_get_seq=[{"state_change_seq": 10, "agent_status": "idle"}]))
    timeout = json.loads(tools.prompt_session(
        {"agent_name": "worker-1", "prompt": "hi", "settle_timeout_ms": 120}))
    for out in (settled, timeout):
        note = out["note"].lower()
        assert "residual race" in note
        assert "re-enumerate" in note
        assert "not prompt-specific" in note
