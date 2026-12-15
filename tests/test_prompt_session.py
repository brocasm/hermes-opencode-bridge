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
                 prompt_stderr=""):
        self.agents = list(agents)
        self.get_seq = get_seq
        self.get_rc = get_rc
        self.prompt_rc = prompt_rc
        self.prompt_stderr = prompt_stderr
        self.invocations = []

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
            if self.get_rc != 0:
                return FakeProcess(stdout="", stderr="get boom",
                                   returncode=self.get_rc)
            env = {"id": "cli:agent:get",
                   "result": {"agent": {"name": argv[3],
                                        "agent_status": "idle",
                                        "state_change_seq": self.get_seq}},
                   "type": "agent_updated"}
            return FakeProcess(stdout=json.dumps(env), returncode=0)
        if step == "agent" and sub == "prompt":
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
    # D-01: PROMPT_SESSION_SCHEMA is ported verbatim from the installed tree.
    schema = schemas.PROMPT_SESSION_SCHEMA
    assert schema["type"] == "object"
    assert set(schema["properties"]) == {"agent_name", "session_id", "prompt"}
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
    # D-01: the installed 7-key contract is preserved exactly.
    fake = _install(monkeypatch, FakeHerdr(get_seq=7))
    raw = tools.prompt_session({"agent_name": "worker-1", "prompt": "go"})
    out = json.loads(raw)  # response is parseable JSON
    assert set(out) == {"status", "sent", "agent_name", "session_id",
                        "state_change_seq_before", "mode", "note"}
    assert out["state_change_seq_before"] == 7
    assert isinstance(out["note"], str) and out["note"]
    # Pre-prompt snapshot is a single `herdr agent get` before the prompt.
    assert len(fake.get_calls) == 1
    assert fake.invocations.index(fake.get_calls[0]) < \
        fake.invocations.index(fake.prompt_calls[0])


def test_pre_prompt_get_failure_leaves_before_none(monkeypatch):
    # Best-effort snapshot: a failing pre-prompt `agent get` never raises;
    # the prompt still goes out and state_change_seq_before stays None.
    fake = _install(monkeypatch, FakeHerdr(get_rc=1))
    out = json.loads(tools.prompt_session({"agent_name": "worker-1",
                                           "prompt": "go"}))
    assert out["status"] == "ok"
    assert out["sent"] is True
    assert out["state_change_seq_before"] is None
    assert len(fake.prompt_calls) == 1
