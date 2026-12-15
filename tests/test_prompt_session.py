import json
import os
import sys
from pathlib import Path
import httpx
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
                 get_agent_session=None, events=None):
        self.agents = list(agents)
        self.get_seq = get_seq
        self.get_rc = get_rc
        self.prompt_rc = prompt_rc
        self.prompt_stderr = prompt_stderr
        # 15-03: optional shared event log ("get"/"prompt") for the
        # scan-ordering proof; default None keeps existing behaviour.
        self.events = events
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
        if self.events is not None and len(argv) > 2:
            if argv[1] == "agent" and argv[2] in ("get", "prompt"):
                self.events.append(argv[2])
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
                # Lazy default: dict.get evaluates the default eagerly, which
                # would compute get_seq + 1 even when the snapshot HAS the key
                # (TypeError for a non-int get_seq — WR-02 RED scenario).
                seq = (snap["state_change_seq"] if "state_change_seq" in snap
                       else self.get_seq + 1)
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
    props = schema["parameters"]["properties"]
    # Plan 16-02 (D-08): the sanctioned optional `prompt_file` property is
    # the ONE permitted content addition; every other pin is unchanged.
    assert set(props) == {"agent_name", "session_id", "prompt", "prompt_file",
                          "settle_timeout_ms"}
    assert schema["parameters"]["required"] == ["prompt"]
    assert props["prompt"]["type"] == "string"
    # The prompt is documented as the verbatim instruction (multi-line safe).
    assert "verbatim" in props["prompt"]["description"]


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


def test_settle_timeout_ms_upper_clamp_rejects_before_herdr(monkeypatch):
    # S-15-B: settle_timeout_ms carries an upper clamp (60000 ms = 60 s).
    # Values above the cap are rejected with a structured error BEFORE any
    # herdr invocation — an unbounded settle window lets a caller tie up the
    # plugin (DoS residual). Boundary 60000 is accepted.
    fake = _install(monkeypatch, FakeHerdr())
    out = json.loads(tools.prompt_session(
        {"agent_name": "worker-1", "prompt": "hi", "settle_timeout_ms": 60001}))
    assert out["status"] == "error", "60001 must be rejected by the upper clamp"
    assert "60000" in out["detail"]  # error message states the cap
    assert fake.invocations == [], "clamp must fire before any herdr invocation"
    # Boundary: 60000 is accepted and settles (first poll advances seq)
    fake2 = _install(monkeypatch, FakeHerdr(
        get_seq=1, post_get_seq=[{"state_change_seq": 2, "agent_status": "busy"}]))
    out2 = json.loads(tools.prompt_session(
        {"agent_name": "worker-1", "prompt": "hi", "settle_timeout_ms": 60000}))
    assert out2["status"] == "ok"
    assert out2["settled"] is True


def test_settle_schema_exposes_default_3000():
    # D-02 additive schema: settle_timeout_ms integer default 3000 with a
    # non-empty description; existing properties and required unchanged.
    props = schemas.PROMPT_SESSION_SCHEMA["parameters"]["properties"]
    settle = props["settle_timeout_ms"]
    assert settle["type"] == "integer"
    assert settle["default"] == 3000
    assert settle.get("description")
    assert props["agent_name"]["type"] == "string"
    assert props["session_id"]["type"] == "string"
    assert props["prompt"]["type"] == "string"
    assert schemas.PROMPT_SESSION_SCHEMA["parameters"]["required"] == ["prompt"]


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


def test_settle_hung_poll_timeout_clamped_to_remaining_window(monkeypatch):
    # WR-01 / S-15-C: a hung herdr poll must not block past the settle bound.
    # The per-poll subprocess timeout is clamped to the remaining window
    # (min(10.0, max(0.05, deadline - now))); the fake simulates the hang by
    # sleeping the granted timeout and raising TimeoutExpired. A poll that
    # outlives the window still returns within the bound.
    import time as _time
    fake = _install(monkeypatch, FakeHerdr(
        get_seq=10,
        post_get_seq=[{"state_change_seq": 10, "agent_status": "idle"}]))
    calls = []
    real_run = fake.run

    def hanging_run(argv, **kwargs):
        calls.append((list(argv), kwargs.get("timeout")))
        granted = kwargs.get("timeout")
        if (granted is not None and fake._prompted
                and len(argv) > 2 and argv[2] == "get"):
            _time.sleep(min(0.25, granted))  # simulate the hung RPC
            raise tools.subprocess.TimeoutExpired(cmd=argv, timeout=granted)
        return real_run(argv, **kwargs)

    monkeypatch.setattr(tools.subprocess, "run", hanging_run)
    start = _time.monotonic()
    out = json.loads(tools.prompt_session(
        {"agent_name": "worker-1", "prompt": "hi", "settle_timeout_ms": 120}))
    elapsed = _time.monotonic() - start
    assert out["status"] == "ok"
    assert out["settled"] is False
    assert elapsed < 0.120 + 0.25, f"hung poll outlived the bound: {elapsed:.3f}s"
    gets = [(a, t) for a, t in calls if a[1:3] == ["agent", "get"]]
    assert len(gets) >= 2  # pre-prompt snapshot + at least one hung poll
    pre_timeout, poll_timeouts = gets[0][1], [t for _, t in gets[1:]]
    assert pre_timeout == 10.0  # snapshot outside the window keeps the 10s RPC timeout
    for t in poll_timeouts:
        assert t is not None
        assert 0.05 <= t <= 0.15, f"poll timeout {t} not clamped to remaining window"


def test_settle_non_int_before_snapshot_degrades_to_never_settles(monkeypatch):
    # WR-02: the pre-prompt snapshot is validated symmetrically with the poll
    # guard (int, not bool). A non-int seq (e.g. the string "7") is an
    # unprovable snapshot → the documented `before is None` never-settles
    # path; it must NOT raise TypeError inside every poll (silently swallowed)
    # and must NOT echo the raw non-int in state_change_seq_before.
    fake = _install(monkeypatch, FakeHerdr(
        get_seq="7",
        post_get_seq=[{"state_change_seq": 8, "agent_status": "busy"}]))
    out = json.loads(tools.prompt_session(
        {"agent_name": "worker-1", "prompt": "hi", "settle_timeout_ms": 120}))
    assert out["status"] == "ok"
    assert out["settled"] is False
    assert out["reason"] == "settle_timeout"
    assert out["state_change_seq_before"] is None  # unprovable → None, never "7"
    assert out["state_change_seq_after"] == 8  # last observed poll still reported
    assert len(fake.prompt_calls) == 1
    # bool snapshots degrade the same way (bool-first discipline, Phase-14 IN-01)
    fake_bool = _install(monkeypatch, FakeHerdr(
        get_seq=True,
        post_get_seq=[{"state_change_seq": 2, "agent_status": "idle"}]))
    out_bool = json.loads(tools.prompt_session(
        {"agent_name": "worker-1", "prompt": "hi", "settle_timeout_ms": 120}))
    assert out_bool["settled"] is False
    assert out_bool["state_change_seq_before"] is None


def test_settle_degraded_poll_keeps_last_observed_values(monkeypatch):
    # WR-03 / D-03: a poll that SUCCEEDS but yields no seq/status (fields
    # null/absent from the agent object) must not overwrite the last observed
    # values with None — the timeout path reports the last real observation.
    fake = _install(monkeypatch, FakeHerdr(
        get_seq=10,
        post_get_seq=[
            {"state_change_seq": None, "agent_status": None},  # degraded poll 1
            {"state_change_seq": 10, "agent_status": "busy"},  # good poll (seq equal → not settled)
            {"state_change_seq": None, "agent_status": None},  # degraded poll 2 → timeout
        ]))
    out = json.loads(tools.prompt_session(
        {"agent_name": "worker-1", "prompt": "hi", "settle_timeout_ms": 400}))
    assert out["settled"] is False
    assert out["reason"] == "settle_timeout"
    # last observed values survive the degraded polls that followed them
    assert out["state_change_seq_after"] == 10
    assert out["agent_status"] == "busy"
    assert len(fake.get_calls) == 4  # pre-prompt snapshot + 3 polls


def test_settle_success_breaks_fast_path_before_deadline(monkeypatch):
    # IN-01 pin: the settled fast-path must break out of the poll loop
    # immediately. The dead `settled or` operand at the deadline check is
    # removed as provably dead (settled=True is immediately followed by
    # break, so it can never be True when the check runs) — this pin guards
    # the invariant the removal relies on: a successful settle returns well
    # before the deadline without burning the full window. Refactor pin:
    # passes before AND after the removal (no behavior change → RED N/A).
    import time as _time
    fake = _install(monkeypatch, FakeHerdr(
        get_seq=10,
        post_get_seq=[{"state_change_seq": 11, "agent_status": "busy"}]))
    start = _time.monotonic()
    out = json.loads(tools.prompt_session(
        {"agent_name": "worker-1", "prompt": "hi", "settle_timeout_ms": 2000}))
    elapsed = _time.monotonic() - start
    assert out["settled"] is True
    assert out["state_change_seq_after"] == 11
    assert elapsed < 1.0, f"settled fast-path waited {elapsed:.3f}s of a 2s window"
    assert len(fake.get_calls) == 2  # pre-prompt snapshot + one successful poll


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


# ---------------------------------------------------------------------------
# Phase 15 plan 15-03: fresh-child enumeration after the settle window
# (WAKE-16/18, D-05/D-06/D-07). FakeHttp is the offline httpx.Client
# stand-in injected via monkeypatched tools._client.build_client — it
# records every request path and POST (the read-only proof asserts
# fake.posts == [], tests/test_tree_watch.py precedent), serves a
# configured /session payload (bare list or {"data": [...]}) or raises a
# configured exception. The autouse _http_offline fixture keeps EVERY test
# in this file offline: the post-settle child scan must never touch a real
# server; individual tests install their own FakeHttp on top.
# ---------------------------------------------------------------------------


class FakeResponse:
    """httpx.Response stand-in: raise_for_status honours the status code."""

    def __init__(self, payload=None, status_code=200):
        self._payload = payload
        self.status_code = status_code

    def raise_for_status(self):
        if self.status_code >= 400:
            request = httpx.Request("GET", "http://fake/api/session")
            raise httpx.HTTPStatusError(f"status {self.status_code}",
                                        request=request, response=self)

    def json(self):
        return self._payload


class FakeHttp:
    """Offline recorder standing in for ``_client.build_client()``."""

    def __init__(self, session_payload=None, raise_on_get=None,
                 status_code=200, events=None):
        # Default: an empty session list → zero fresh children → the scan
        # resolves to child_enumeration "inconclusive" (never fabricates).
        self.session_payload = [] if session_payload is None else session_payload
        self.raise_on_get = raise_on_get
        self.status_code = status_code
        self.events = events  # optional shared event log ("scan" per GET /session)
        self.get_paths = []
        self.posts = []

    def get(self, url, **kwargs):
        self.get_paths.append(url)
        if self.events is not None:
            self.events.append("scan")
        if self.raise_on_get is not None:
            raise self.raise_on_get
        return FakeResponse(self.session_payload, status_code=self.status_code)

    def post(self, url, *args, **kwargs):
        # Recorded, never silently served: the read-only proof asserts
        # posts == [] — any write path fails the assertion.
        self.posts.append(url)
        return FakeResponse({}, status_code=200)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def _install_http(monkeypatch, fake):
    """Point ``tools._client.build_client`` at the recorder — never real HTTP."""
    monkeypatch.setattr(tools._client, "build_client", lambda **kw: fake)
    return fake


@pytest.fixture(autouse=True)
def _http_offline(monkeypatch):
    """Default offline client for every test in this file (15-03): an empty
    /session list. Tests that pin scan behaviour install their own FakeHttp."""
    return _install_http(monkeypatch, FakeHttp())


def _fresh_child_payload():
    """One fresh child under ses_target (outcome absent → falsy → fresh)."""
    return {"data": [
        {"id": "ses_target", "agent": "root", "title": "parent", "created": 1},
        {"id": "ses_child", "parentID": "ses_target", "agent": "worker",
         "title": "delegated", "outcome": None, "created": 10},
    ]}


def test_fresh_children_numeric_string_created_sorts_bool_excluded():
    # IN-02: a numeric-string `created` (e.g. "10") is parsed as a float for
    # ordering — newest-first sorting must not silently degrade to 0 just
    # because the timestamp arrived as a string. bool is excluded (True is
    # not a timestamp); non-numeric strings still degrade to 0.
    payload = {"data": [
        {"id": "ses_a", "parentID": "ses_parent", "created": "10"},
        {"id": "ses_b", "parentID": "ses_parent", "created": 5},
        {"id": "ses_c", "parentID": "ses_parent", "created": "abc"},
        {"id": "ses_d", "parentID": "ses_parent", "created": True},
        {"id": "ses_e", "parentID": "ses_parent", "created": 7},
    ]}
    rows = tools._fresh_children(payload, "ses_parent")
    ids = [r["id"] for r in rows]
    # newest-first: "10" (→10.0) > 7 > 5 > 0-degraded group (tiebreak id-desc)
    assert ids[0] == "ses_a", f"numeric-string created not sorted by value: {ids}"
    assert ids[1] == "ses_e"
    assert ids[2] == "ses_b"
    assert ids[3:] == ["ses_d", "ses_c"]  # 0-group tiebroken id-descending
    # created stays sort-only (never in the output — D-05 shape)
    assert all("created" not in r for r in rows)


def test_fresh_children_passthrough_agent_title_bounded_and_str():
    # S-15-A: agent/title passthrough from herdr entries is coerced to str
    # and length-bounded before it enters the JSON response (trusted source,
    # bounded sink — Information Disclosure / DoS residual). None stays None
    # (omission, never fabrication).
    payload = {"data": [
        {"id": "ses_x", "parentID": "ses_parent",
         "agent": {"nested": "dict"}, "title": "x" * 1000},
        {"id": "ses_y", "parentID": "ses_parent",
         "agent": None, "title": None},
    ]}
    rows = tools._fresh_children(payload, "ses_parent")
    by_id = {r["id"]: r for r in rows}
    assert isinstance(by_id["ses_x"]["agent"], str)  # dict coerced, not leaked raw
    assert len(by_id["ses_x"]["title"]) == 256  # bounded truncation
    assert by_id["ses_x"]["title"] == "x" * 256
    assert by_id["ses_y"]["agent"] is None  # None stays None (no fabrication)
    assert by_id["ses_y"]["title"] is None


def test_fresh_children_newest_first_and_shape(monkeypatch):
    # D-05/WAKE-16: fresh_children is [{id, agent, title}] (exactly those
    # keys), newest created first with id-descending tiebreak; completed
    # (truthy outcome) and foreign-parent entries are excluded; when found,
    # child_enumeration is absent.
    fake_http = _install_http(monkeypatch, FakeHttp(session_payload={"data": [
        {"id": "ses_target", "agent": "root", "title": "parent", "created": 50},
        {"id": "c_old", "parentID": "ses_target", "outcome": None,
         "created": 100, "agent": "a", "title": "t1"},
        {"id": "c_new", "parentID": "ses_target", "created": 300,
         "agent": "b", "title": "t2"},  # outcome absent → falsy → fresh
        {"id": "c_done", "parentID": "ses_target", "outcome": "succeeded",
         "created": 400, "agent": "c", "title": "t3"},
        {"id": "c_foreign", "parentID": "ses_other", "created": 500,
         "agent": "d", "title": "t4"},
    ]}))
    _install(monkeypatch, FakeHerdr())
    out = json.loads(tools.prompt_session(
        {"agent_name": "worker-1", "session_id": "ses_target",
         "prompt": "hi", "settle_timeout_ms": 500}))
    assert out["status"] == "ok"
    assert out["fresh_children"] == [
        {"id": "c_new", "agent": "b", "title": "t2"},
        {"id": "c_old", "agent": "a", "title": "t1"},
    ]
    assert all(set(c) == {"id", "agent", "title"} for c in out["fresh_children"])
    assert "child_enumeration" not in out
    assert fake_http.get_paths == ["/session"]  # exactly one scan
    assert fake_http.posts == []


def test_single_fresh_child_is_still_an_array(monkeypatch):
    # D-05 array-always pin (supersedes the SPEC edge-row object variant):
    # one fresh child is still a one-element array.
    _install_http(monkeypatch, FakeHttp(session_payload=_fresh_child_payload()))
    _install(monkeypatch, FakeHerdr())
    out = json.loads(tools.prompt_session(
        {"agent_name": "worker-1", "session_id": "ses_target",
         "prompt": "hi", "settle_timeout_ms": 500}))
    assert isinstance(out["fresh_children"], list)
    assert len(out["fresh_children"]) == 1
    assert out["fresh_children"][0] == {"id": "ses_child", "agent": "worker",
                                        "title": "delegated"}


def test_no_fresh_child_is_inconclusive(monkeypatch):
    # SPEC empty / D-05: zero fresh children → child_enumeration
    # "inconclusive" (never "no delegation", never an error); settle fields
    # untouched; no fresh_children key.
    _install_http(monkeypatch, FakeHttp(session_payload={"data": [
        {"id": "ses_target", "agent": "root", "title": "parent", "created": 1},
        {"id": "c_done", "parentID": "ses_target", "outcome": "succeeded",
         "created": 2, "agent": "c", "title": "t"},
        {"id": "c_foreign", "parentID": "ses_other", "created": 3,
         "agent": "d", "title": "t"},
    ]}))
    _install(monkeypatch, FakeHerdr())
    out = json.loads(tools.prompt_session(
        {"agent_name": "worker-1", "session_id": "ses_target",
         "prompt": "hi", "settle_timeout_ms": 500}))
    assert out["status"] == "ok"
    assert out["child_enumeration"] == "inconclusive"
    assert "fresh_children" not in out
    assert out["settled"] is True  # settle fields unaffected


def test_child_scan_failure_is_inconclusive(monkeypatch):
    # SPEC unclassified-3 / D-05: scan failure (client build/get/raise) →
    # child_enumeration "inconclusive", status ok, no exception, settled
    # unchanged — never an error, never "no delegation".
    _install_http(monkeypatch, FakeHttp(raise_on_get=httpx.ConnectError("boom")))
    _install(monkeypatch, FakeHerdr())
    out = json.loads(tools.prompt_session(
        {"agent_name": "worker-1", "session_id": "ses_target",
         "prompt": "hi", "settle_timeout_ms": 500}))
    assert out["status"] == "ok"
    assert out["child_enumeration"] == "inconclusive"
    assert "fresh_children" not in out
    assert out["settled"] is True


def test_fresh_children_filters_outcome_and_parent_mismatch(monkeypatch):
    # D-05 defensive matrix (T-15-11): malformed/non-dict entries, missing
    # or non-str parentID, empty parentID, foreign parent, truthy outcomes,
    # missing/empty id, parent-itself entry — all excluded; the one fresh
    # entry with outcome "" (falsy) qualifies; nothing ever raises.
    _install_http(monkeypatch, FakeHttp(session_payload={"data": [
        "not-a-dict",
        42,
        {"id": "ses_target", "parentID": "ses_target", "agent": "root"},  # parent itself
        {"agent": "noparent", "title": "missing parentID"},
        {"id": "bad_pid", "parentID": 123, "agent": "x"},          # non-str parentID
        {"id": "empty_pid", "parentID": "", "agent": "x"},          # empty parentID
        {"id": "foreign", "parentID": "ses_other", "agent": "x"},  # another session
        {"id": "done", "parentID": "ses_target", "outcome": "succeeded", "agent": "x"},
        {"id": "failed", "parentID": "ses_target", "outcome": "failed", "agent": "x"},
        {"parentID": "ses_target", "agent": "no-id"},               # id missing
        {"id": "", "parentID": "ses_target", "agent": "empty-id"},  # id empty
        {"id": "c_fresh", "parentID": "ses_target", "outcome": "",
         "agent": "worker", "title": "fresh", "created": 7},        # falsy outcome → fresh
    ]}))
    _install(monkeypatch, FakeHerdr())
    out = json.loads(tools.prompt_session(
        {"agent_name": "worker-1", "session_id": "ses_target",
         "prompt": "hi", "settle_timeout_ms": 500}))
    assert out["status"] == "ok"
    assert out["fresh_children"] == [{"id": "c_fresh", "agent": "worker",
                                      "title": "fresh"}]


def test_child_scan_supports_bare_list_and_data_wrapper(monkeypatch):
    # Pattern 4 defensive unwrap: a bare JSON list and a {"data": [...]}
    # wrapper carrying the same fresh child produce the same fresh_children.
    child = {"id": "ses_child", "parentID": "ses_target", "agent": "worker",
             "title": "delegated", "outcome": None, "created": 10}
    _install_http(monkeypatch, FakeHttp(session_payload=[child]))
    _install(monkeypatch, FakeHerdr())
    bare = json.loads(tools.prompt_session(
        {"agent_name": "worker-1", "session_id": "ses_target",
         "prompt": "hi", "settle_timeout_ms": 500}))
    _install_http(monkeypatch, FakeHttp(session_payload={"data": [child]}))
    _install(monkeypatch, FakeHerdr())
    wrapped = json.loads(tools.prompt_session(
        {"agent_name": "worker-1", "session_id": "ses_target",
         "prompt": "hi", "settle_timeout_ms": 500}))
    assert bare["fresh_children"] == wrapped["fresh_children"] == [
        {"id": "ses_child", "agent": "worker", "title": "delegated"}]


def test_empty_session_list_is_inconclusive(monkeypatch):
    # SPEC edge row (empty/WAKE-16): an empty /session payload — bare list or
    # {"data": []} wrapper — resolves to child_enumeration "inconclusive"
    # (never "no delegation", never an error); settle fields untouched, no
    # fresh_children key, exactly one scan, zero POSTs.
    _install_http(monkeypatch, FakeHttp(session_payload=[]))
    _install(monkeypatch, FakeHerdr())
    bare = json.loads(tools.prompt_session(
        {"agent_name": "worker-1", "session_id": "ses_target",
         "prompt": "hi", "settle_timeout_ms": 500}))
    assert bare["status"] == "ok"
    assert bare["settled"] is True
    assert bare["child_enumeration"] == "inconclusive"
    assert "fresh_children" not in bare
    _install_http(monkeypatch, FakeHttp(session_payload={"data": []}))
    _install(monkeypatch, FakeHerdr())
    wrapped = json.loads(tools.prompt_session(
        {"agent_name": "worker-1", "session_id": "ses_target",
         "prompt": "hi", "settle_timeout_ms": 500}))
    assert wrapped["child_enumeration"] == "inconclusive"
    assert "fresh_children" not in wrapped


def test_child_scan_failure_does_not_affect_settled(monkeypatch):
    # SPEC unclassified-3: settled happy path + scan failure → settled stays
    # True, seq strictly advanced, child_enumeration "inconclusive".
    _install_http(monkeypatch, FakeHttp(raise_on_get=httpx.ConnectError("boom")))
    fake = _install(monkeypatch, FakeHerdr(
        get_seq=10,
        post_get_seq=[{"state_change_seq": 11, "agent_status": "busy"}]))
    out = json.loads(tools.prompt_session(
        {"agent_name": "worker-1", "session_id": "ses_target",
         "prompt": "hi", "settle_timeout_ms": 2000}))
    assert out["status"] == "ok"
    assert out["settled"] is True
    assert out["state_change_seq_after"] > out["state_change_seq_before"]
    assert out["child_enumeration"] == "inconclusive"
    assert "fresh_children" not in out
    assert len(fake.prompt_calls) == 1


# ---------------------------------------------------------------------------
# Phase 15 plan 15-03 task 3: read-only request-log proof, scan ordering,
# backfilled-session scan and no-session inconclusive (WAKE-18, D-05/D-07,
# SPEC WAKE-18 acceptance — one prompt, N gets, one GET /session, zero writes).
# ---------------------------------------------------------------------------

def test_read_only_request_log_settle_window(monkeypatch):
    # WAKE-18/D-07: one `herdr agent prompt` (verbatim, single argv token),
    # every other herdr call a read, exactly one GET /session (no query
    # string), zero POSTs, zero form/permission routes.
    fake_http = _install_http(monkeypatch, FakeHttp())
    # agent_session present → a session id IS resolvable, so the D-05 scan
    # runs and the request log can prove it (the no-session short-circuit is
    # pinned separately by test_no_session_id_marks_inconclusive_without_scan).
    fake = _install(monkeypatch, FakeHerdr(get_seq=7,
                                           get_agent_session={"value": "ses_target"}))
    out = json.loads(tools.prompt_session(
        {"agent_name": "worker-1", "prompt": "go", "settle_timeout_ms": 500}))
    assert out["status"] == "ok"
    assert out["settled"] is True
    assert len(fake.prompt_calls) == 1
    argv = fake.prompt_calls[0]
    assert argv[:4] == ["herdr", "agent", "prompt", "worker-1"]
    assert argv[4] == "go" and len(argv) == 5
    for call in fake.invocations:
        assert call[1:3] in (["agent", "get"], ["agent", "prompt"]), \
            f"non-read herdr invocation: {call!r}"
    assert len(fake.get_calls) >= 1  # pre-prompt snapshot + settle polls
    assert fake_http.get_paths == ["/session"]
    assert fake_http.posts == []
    assert not any("/form" in p or "/permission" in p
                   for p in fake_http.get_paths), \
        f"gate/form route requested: {fake_http.get_paths!r}"


def test_child_scan_runs_once_after_settle_loop(monkeypatch):
    # D-05: the single GET /session scan happens AFTER the settle loop on
    # BOTH paths (settled and timeout) — combined event order proves the
    # prompt precedes the scan and the scan is the last event (no scan
    # during polling).
    events = []
    fake = _install(monkeypatch, FakeHerdr(
        get_seq=7, get_agent_session={"value": "ses_target"}, events=events))
    fake_http = _install_http(monkeypatch, FakeHttp(events=events))
    settled_out = json.loads(tools.prompt_session(
        {"agent_name": "worker-1", "prompt": "hi", "settle_timeout_ms": 500}))
    assert settled_out["settled"] is True
    assert events.count("scan") == 1
    assert events[-1] == "scan", f"scan is not last: {events!r}"
    assert "scan" not in events[:events.index("prompt")]
    # Timeout path: same ordering guarantee.
    events2 = []
    fake2 = _install(monkeypatch, FakeHerdr(
        get_seq=7, get_agent_session={"value": "ses_target"},
        post_get_seq=[{"state_change_seq": 7, "agent_status": "busy"}],
        events=events2))
    fake_http2 = _install_http(monkeypatch, FakeHttp(events=events2))
    timeout_out = json.loads(tools.prompt_session(
        {"agent_name": "worker-1", "prompt": "hi", "settle_timeout_ms": 120}))
    assert timeout_out["settled"] is False
    assert timeout_out["reason"] == "settle_timeout"
    assert events2.count("scan") == 1
    assert events2[-1] == "scan", f"scan is not last: {events2!r}"
    assert events2.index("prompt") < len(events2) - 1
    assert fake_http.get_paths == ["/session"]
    assert fake_http2.get_paths == ["/session"]
    assert fake_http.posts == [] and fake_http2.posts == []


def test_child_scan_uses_backfilled_session_id(monkeypatch):
    # D-05 + Research Open Question 2: caller gave only agent_name; the
    # scan matches the backfilled agent_session id.
    _install(monkeypatch, FakeHerdr(
        get_agent_session={"value": "ses_observed"}))
    fake_http = _install_http(monkeypatch, FakeHttp(session_payload=[
        {"id": "ses_child", "parentID": "ses_observed", "agent": "worker",
         "title": "delegated", "outcome": None, "created": 10},
    ]))
    out = json.loads(tools.prompt_session(
        {"agent_name": "worker-1", "prompt": "hi", "settle_timeout_ms": 300}))
    assert out["status"] == "ok"
    assert out["session_id"] == "ses_observed"
    assert out["fresh_children"] == [{"id": "ses_child", "agent": "worker",
                                      "title": "delegated"}]
    assert "child_enumeration" not in out
    assert fake_http.get_paths == ["/session"]


def test_no_session_id_marks_inconclusive_without_scan(monkeypatch):
    # No session id resolvable (caller none + agent payloads expose no
    # agent_session) → child_enumeration "inconclusive" and ZERO HTTP
    # requests — the scan never runs without a parent id (never fabricate).
    _install(monkeypatch, FakeHerdr())  # default: no agent_session anywhere
    fake_http = _install_http(monkeypatch, FakeHttp())
    out = json.loads(tools.prompt_session(
        {"agent_name": "worker-1", "prompt": "hi", "settle_timeout_ms": 200}))
    assert out["status"] == "ok"
    assert out["child_enumeration"] == "inconclusive"
    assert "fresh_children" not in out
    assert fake_http.get_paths == []
    assert fake_http.posts == []




def test_prompt_session_never_posts_to_rest_api(monkeypatch):
    # WAKE-18 / T-15-04: full success path — settled + a fresh child served
    # — must issue ZERO POSTs to the REST API. prompt_session is herdr-only
    # (launch/resume exception): POST /session/{id}/prompt is never attempted,
    # the only HTTP request is the single read-only GET /session child scan,
    # and no recorded path carries a "/prompt" or "/session/" (write/route)
    # shape. Read-only guarantee pinned end-to-end (D-07).
    fake = _install(monkeypatch, FakeHerdr(get_seq=7,
                                           get_agent_session={"value": "ses_target"}))
    fake_http = _install_http(monkeypatch, FakeHttp(session_payload=_fresh_child_payload()))
    out = json.loads(tools.prompt_session(
        {"agent_name": "worker-1", "prompt": "go", "settle_timeout_ms": 500}))
    # Full success: settled, and the scan actually resolved the fresh child.
    assert out["status"] == "ok"
    assert out["settled"] is True
    assert out["fresh_children"] == [
        {"id": "ses_child", "agent": "worker", "title": "delegated"}]
    # Exactly one herdr prompt (the initial send); every other herdr call a read.
    assert len(fake.prompt_calls) == 1
    for call in fake.invocations:
        assert call[1:3] in (["agent", "get"], ["agent", "prompt"]), \
            f"non-read herdr invocation: {call!r}"
    # Zero POSTs — no REST prompt attempt, no form/permission reply.
    assert fake_http.posts == []
    # Exactly one GET /session (the child scan), and no write/route shape
    # in any recorded path.
    assert fake_http.get_paths == ["/session"]
    assert not any("/prompt" in p or "/session/" in p for p in fake_http.get_paths), \
        f"REST prompt/session-route shape requested: {fake_http.get_paths!r}"


def test_prompt_integrity_long_accented_payload_roundtrip(monkeypatch):
    # issue #16 guard: the schema must expose prompt as a string under
    # parameters (schema-guided emission guard, TGATE-01/D-01 — fails RED
    # today because no schema has a parameters wrapper yet).
    assert schemas.PROMPT_SESSION_SCHEMA["parameters"]["properties"]["prompt"]["type"] == "string"
    # issue #16 guard: a long, multi-line, accented + emoji prompt must reach
    # `herdr agent prompt` byte-exact as a single argv token — never re-encoded,
    # truncated, or shell-mangled. The integrity guards are the schema-shape
    # assertion above and the argv code-point/byte identity assertions below.
    # IN-01: a json.dumps/json.loads self-roundtrip was removed — it cannot
    # fail for any string and issue #16's failure occurred DOWNSTREAM of that
    # layer (registry projection → Anthropic _EMPTY_SCHEMA → model emission),
    # so the roundtrip proved nothing about the wire path it claimed to model.
    parts = ["l" * 97, "é", "é", "é", "中", "✓", "\n"] * 25
    prompt = "".join(parts)
    assert len(prompt) > 500  # >500 code points incl. accents + emoji
    assert len(prompt.encode("utf-8")) > len(prompt)  # multi-byte content
    params = {"agent_name": "worker-1", "prompt": prompt}
    fake = _install(monkeypatch, FakeHerdr(agents=[]))
    out = json.loads(tools.prompt_session(params))
    assert out["status"] == "ok"
    calls = fake.prompt_calls
    assert len(calls) == 1
    argv = calls[0]
    assert argv[:3] == ["herdr", "agent", "prompt"]
    assert argv[4] == prompt  # code-point equality
    assert argv[4].encode("utf-8") == prompt.encode("utf-8")  # byte equality
    assert len(argv[4]) == len(prompt)

    # Short accented companion rides the same path identically (TGATE-01).
    short_prompt = "résumé ✓\nsecond line"
    fake2 = _install(monkeypatch, FakeHerdr(agents=[]))
    out2 = json.loads(tools.prompt_session(
        {"agent_name": "worker-1", "prompt": short_prompt}))
    assert out2["status"] == "ok"
    assert fake2.prompt_calls[0][4] == short_prompt

    # Empty/null prompts rejected before any herdr invocation (unchanged gate).
    fake3 = FakeHerdr(agents=[])
    monkeypatch.setattr(tools.subprocess, "run", fake3.run)
    for bad in ({}, {"prompt": ""}, {"prompt": "   "}, {"prompt": None}):
        out3 = json.loads(tools.prompt_session(
            {"agent_name": "worker-1", **bad}))
        assert out3["status"] == "error"
        assert out3["detail"] == "prompt must be a non-empty string"
    assert fake3.invocations == []


# --- TGATE-03 escape hatch: prompt_file (plan 16-02, D-07/D-08/D-09) -------
# Payload longer than the 500-code-point issue threshold, accented, with an
# emoji and a trailing newline: exact code-point/byte identity must survive
# the disk read and arrive as the SINGLE herdr agent-prompt argv token.
_PROMPT_FILE_PAYLOAD = ("rapport d'activité été 🚀 — café, façade, résumé " * 12) + "\n"


def test_prompt_file_reads_payload_verbatim(monkeypatch, tmp_path):
    payload = _PROMPT_FILE_PAYLOAD
    assert len(payload) >= 500  # issue #16 threshold guard
    p = tmp_path / "prompt.txt"
    p.write_text(payload, encoding="utf-8")
    fake = _install(monkeypatch, FakeHerdr(agents=[]))
    out = json.loads(tools.prompt_session({"agent_name": "worker-1",
                                           "prompt_file": str(p),
                                           "settle_timeout_ms": 200}))
    assert out["status"] == "ok"
    assert len(fake.prompt_calls) == 1
    # Exact identity: code points AND UTF-8 bytes, trailing newline included.
    assert fake.prompt_calls[0][4] == payload
    assert fake.prompt_calls[0][4].encode("utf-8") == payload.encode("utf-8")


def test_prompt_file_missing_returns_error_no_herdr(monkeypatch, tmp_path):
    # D-07: a missing payload file is a structured error, never silent success.
    fake = _install(monkeypatch, FakeHerdr(agents=[]))
    out = json.loads(tools.prompt_session({"agent_name": "worker-1",
                                           "prompt_file": str(tmp_path / "does-not-exist.txt"),
                                           "settle_timeout_ms": 200}))
    assert out["status"] == "error"
    assert out.get("detail")
    assert "prompt_file" in out["detail"]
    assert fake.invocations == []


def test_prompt_file_empty_returns_error_no_herdr(monkeypatch, tmp_path):
    # SPEC Edge Coverage empty/TGATE-03: empty AND whitespace-only files both
    # error (the existing non-empty guard applies to the READ content) with
    # zero herdr invocations.
    fake = _install(monkeypatch, FakeHerdr(agents=[]))
    empty = tmp_path / "empty.txt"
    empty.write_text("", encoding="utf-8")
    whitespace = tmp_path / "whitespace.txt"
    whitespace.write_text("   \n", encoding="utf-8")
    for p in (empty, whitespace):
        out = json.loads(tools.prompt_session({"agent_name": "worker-1",
                                               "prompt_file": str(p),
                                               "settle_timeout_ms": 200}))
        assert out["status"] == "error"
        assert out.get("detail")
    assert fake.invocations == []


def test_prompt_file_unreadable_non_utf8_or_directory_returns_error_no_herdr(monkeypatch, tmp_path):
    # D-09: invalid UTF-8 bytes and directory targets are structured errors,
    # never herdr calls.
    fake = _install(monkeypatch, FakeHerdr(agents=[]))
    bad = tmp_path / "bad.bin"
    bad.write_bytes(b"\xff\xfe bad")
    for target in (str(bad), str(tmp_path)):
        out = json.loads(tools.prompt_session({"agent_name": "worker-1",
                                               "prompt_file": target,
                                               "settle_timeout_ms": 200}))
        assert out["status"] == "error"
        assert out.get("detail")
        assert "prompt_file" in out["detail"]
    assert fake.invocations == []


def test_prompt_file_rejects_traversal_and_symlink(monkeypatch, tmp_path):
    # D-09 / T-16-04: a `..` component is rejected BEFORE resolution even
    # though the target exists, and symlinks are rejected outright.
    fake = _install(monkeypatch, FakeHerdr(agents=[]))
    sub = tmp_path / "sub"
    sub.mkdir()
    secret = sub / "secret.txt"
    secret.write_text("top-secret payload", encoding="utf-8")
    traversal = str(tmp_path / "sub" / ".." / "secret.txt")
    out = json.loads(tools.prompt_session({"agent_name": "worker-1",
                                           "prompt_file": traversal,
                                           "settle_timeout_ms": 200}))
    assert out["status"] == "error"
    assert out.get("detail")
    assert "prompt_file" in out["detail"]
    link = tmp_path / "link.txt"
    os.symlink(secret, link)
    out = json.loads(tools.prompt_session({"agent_name": "worker-1",
                                           "prompt_file": str(link),
                                           "settle_timeout_ms": 200}))
    assert out["status"] == "error"
    assert out.get("detail")
    assert "prompt_file" in out["detail"]
    assert fake.invocations == []


def test_prompt_file_rejects_symlinked_directory_component(monkeypatch, tmp_path):
    # WR-01: symlink discipline applies to EVERY path component — a symlinked
    # INTERMEDIATE directory must not redirect the read even when the final
    # component is a regular file (the docstring's "no redirect following"
    # claim and T-16-04..T-16-06 reject redirect-following as a class).
    fake = _install(monkeypatch, FakeHerdr(agents=[]))
    real = tmp_path / "real"
    real.mkdir()
    secret = real / "payload.txt"
    secret.write_text("top-secret payload", encoding="utf-8")
    linkdir = tmp_path / "linkdir"
    os.symlink(real, linkdir)
    out = json.loads(tools.prompt_session({"agent_name": "worker-1",
                                           "prompt_file": str(linkdir / "payload.txt"),
                                           "settle_timeout_ms": 200}))
    assert out["status"] == "error"
    assert out.get("detail")
    assert "prompt_file" in out["detail"]
    assert fake.invocations == []


def test_prompt_file_growth_after_stat_cannot_defeat_cap(monkeypatch, tmp_path):
    # WR-02: TOCTOU cap race — the file grows between the cap check and the
    # read. The bounded fd read (fstat on the open fd + at most cap+1 bytes)
    # must still reject the oversize payload, never read it unbounded into
    # memory. Simulated deterministically: Path.stat lies about the size
    # (concurrent growth after the check); the real file stays oversize.
    import types
    import pathlib
    big = tmp_path / "big.bin"
    big.write_bytes(b"x" * (tools._PAYLOAD_FILE_MAX_BYTES + 10))
    real_stat = pathlib.Path.stat

    def lying_stat(self, *a, **kw):
        st = real_stat(self, *a, **kw)
        # A stat-based cap check sees a tiny size; the fd-based check does not.
        return types.SimpleNamespace(st_size=1, st_mode=st.st_mode)

    monkeypatch.setattr(pathlib.Path, "stat", lying_stat)
    fake = _install(monkeypatch, FakeHerdr(agents=[]))
    out = json.loads(tools.prompt_session({"agent_name": "worker-1",
                                           "prompt_file": str(big),
                                           "settle_timeout_ms": 200}))
    assert out["status"] == "error"
    assert "prompt_file" in out["detail"]
    assert "limit" in out["detail"]
    assert fake.invocations == []


def test_prompt_file_symlink_swap_between_resolve_and_open_rejected(monkeypatch, tmp_path):
    # WR-02: symlink swap between resolve and read — O_NOFOLLOW on the open
    # must reject the swapped link instead of silently following it. The file
    # is a regular file at check time; the swap happens inside resolve().
    import pathlib
    payload = tmp_path / "payload.txt"
    payload.write_text("original", encoding="utf-8")
    target = tmp_path / "target.txt"
    target.write_text("swapped-secret", encoding="utf-8")
    real_resolve = pathlib.Path.resolve
    swapped = {"done": False}

    def resolve_then_swap(self, *a, **kw):
        r = real_resolve(self, *a, **kw)
        if not swapped["done"] and self.name == "payload.txt":
            payload.unlink()
            os.symlink(target, payload)
            swapped["done"] = True
        return r

    monkeypatch.setattr(pathlib.Path, "resolve", resolve_then_swap)
    fake = _install(monkeypatch, FakeHerdr(agents=[]))
    out = json.loads(tools.prompt_session({"agent_name": "worker-1",
                                           "prompt_file": str(payload),
                                           "settle_timeout_ms": 200}))
    assert out["status"] == "error"
    assert "prompt_file" in out["detail"]
    assert fake.invocations == []


def test_prompt_file_intermediate_swap_between_walk_and_open_rejected(monkeypatch, tmp_path):
    # S-16-B: TOCTOU residual of WR-02 — the intermediate-component swap
    # window. The per-component walk and resolve() run BEFORE the re-traversing
    # os.open(), and O_NOFOLLOW only covers the FINAL component: an intermediate
    # directory swapped to a symlink in that window could redirect the read.
    # Simulated deterministically: the swap happens inside the Path.resolve
    # hook (after the walk has passed, before the open in the pre-fix order).
    # The read must NEVER follow the swapped intermediate — structured error
    # naming prompt_file, zero herdr calls.
    import pathlib
    import shutil
    sub = tmp_path / "sub"
    sub.mkdir()
    payload = sub / "payload.txt"
    payload.write_text("original", encoding="utf-8")
    evil = tmp_path / "evil"
    evil.mkdir()
    (evil / "payload.txt").write_text("evil-redirected", encoding="utf-8")
    real_resolve = pathlib.Path.resolve
    swapped = {"done": False}

    def resolve_then_swap(self, *a, **kw):
        if not swapped["done"] and self == payload:
            swapped["done"] = True
            # Race: intermediate directory swapped to a symlink at resolve time.
            shutil.rmtree(sub)
            os.symlink(evil, sub)
        return real_resolve(self, *a, **kw)

    monkeypatch.setattr(pathlib.Path, "resolve", resolve_then_swap)
    fake = _install(monkeypatch, FakeHerdr(agents=[]))
    out = json.loads(tools.prompt_session({"agent_name": "worker-1",
                                           "prompt_file": str(payload),
                                           "settle_timeout_ms": 200}))
    assert out["status"] == "error"
    assert "prompt_file" in out["detail"]
    assert fake.invocations == []


def test_prompt_file_size_cap_boundary_and_oversize(monkeypatch, tmp_path):
    # WR-03: the 1 MB cap is an advertised contract path (README: oversize
    # paths return a structured error with ZERO herdr calls). Boundary:
    # exactly-at-cap is ACCEPTED (payload delivered verbatim); cap+1 is a
    # structured error naming prompt_file + the limit, with no herdr call.
    fake = _install(monkeypatch, FakeHerdr(agents=[]))
    at_cap = tmp_path / "at-cap.txt"
    at_cap.write_bytes(b"a" * tools._PAYLOAD_FILE_MAX_BYTES)
    out = json.loads(tools.prompt_session({"agent_name": "worker-1",
                                           "prompt_file": str(at_cap),
                                           "settle_timeout_ms": 200}))
    assert out["status"] == "ok"
    assert len(fake.prompt_calls) == 1
    assert fake.prompt_calls[0][4] == "a" * tools._PAYLOAD_FILE_MAX_BYTES
    over = tmp_path / "over-cap.txt"
    over.write_bytes(b"a" * (tools._PAYLOAD_FILE_MAX_BYTES + 1))
    out = json.loads(tools.prompt_session({"agent_name": "worker-1",
                                           "prompt_file": str(over),
                                           "settle_timeout_ms": 200}))
    assert out["status"] == "error"
    assert "prompt_file" in out["detail"]
    assert "limit" in out["detail"]
    assert len(fake.prompt_calls) == 1  # oversize file: no herdr call


def test_prompt_file_nul_byte_path_rejected_no_herdr(monkeypatch, tmp_path):
    # WR-03: the NUL-byte path guard is an advertised contract path — a path
    # containing \x00 is a structured error naming prompt_file BEFORE any
    # filesystem access and any herdr call (zero invocations).
    fake = _install(monkeypatch, FakeHerdr(agents=[]))
    good = tmp_path / "good.txt"
    good.write_text("payload", encoding="utf-8")
    nul_path = str(good) + "\x00.txt"
    out = json.loads(tools.prompt_session({"agent_name": "worker-1",
                                           "prompt_file": nul_path,
                                           "settle_timeout_ms": 200}))
    assert out["status"] == "error"
    assert "prompt_file" in out["detail"]
    assert fake.invocations == []


def test_prompt_explicit_wins_over_prompt_file(monkeypatch, tmp_path):
    # D-08 precedence: an explicit non-empty prompt wins and the file is
    # never read (a missing file must not matter).
    fake = _install(monkeypatch, FakeHerdr(agents=[]))
    out = json.loads(tools.prompt_session({"agent_name": "worker-1",
                                           "prompt": "explicit prompt",
                                           "prompt_file": str(tmp_path / "does-not-exist.txt"),
                                           "settle_timeout_ms": 200}))
    assert out["status"] == "ok"
    assert len(fake.prompt_calls) == 1
    assert fake.prompt_calls[0][4] == "explicit prompt"

