"""Subprocess-level CLI tests for the permission gate entry (10-11 / GATE-01).

Proves the documented permission CLI at the REAL file entry
(`python plugin/tools.py list-permissions …` / `answer-permission …`), not a
source substring: each test spawns `sys.executable plugin/tools.py …` against a
stdlib-only ThreadingHTTPServer stub wired through a temp HOME service.json and
HERMES_OPENCODE_PORT. Isolation (plan 10-11 boundary): the real service, the
real ~/.config/opencode/service.json and the real watcher state dir are never
read, contacted or written; no fixed port (bind 127.0.0.1:0); the stub password
never appears in captured stdout/stderr.
"""
import http.server
import itertools
import json
import os
import re
import subprocess
import sys
import threading
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
# The repo plugin/tools.py — never the installed mirror under ~/.hermes.
TOOLS_PY = REPO_ROOT / "plugin" / "tools.py"
STUB_PASSWORD = "stub-pw"

# Task 3 reads the plugin-authored escalation guidance constant in-process —
# the same repo-first sys.path pattern as tests/test_permission_gate.py. The
# CLI itself is ALWAYS exercised as a subprocess against the stub, never
# imported into this process; importing watcher only binds module paths
# (no service contact — proven by the gate file running under the real HOME).
if str(REPO_ROOT / "plugin") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "plugin"))

import watcher  # noqa: E402

# One pending request, the shape list-permissions reports.
_PERM_REQUEST = {"id": "per_1", "sessionID": "ses_stub1",
                 "action": "read", "resources": ["/root/x"]}


class _StubHandler(http.server.BaseHTTPRequestHandler):
    """Serves the OpenCode permission routes under the /api prefix the client
    builds (base_url http://<host>:<port>/api). Every request appends
    {"method", "path", "body", "auth"} to server.state["calls"]; `auth` is the
    raw Authorization header. Unknown routes answer 404."""

    def log_message(self, fmt, *args):  # silence per-request logging
        pass

    def _record(self, method, body=None):
        self.server.state["calls"].append({
            "method": method,
            "path": self.path,
            "body": body,
            "auth": self.headers.get("Authorization"),
        })

    def _send(self, obj, status=200):
        data = json.dumps(obj).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        state = self.server.state
        parts = [p for p in self.path.split("/") if p]
        if parts and parts[0] == "api":
            parts = parts[1:]
        self._record("GET")
        # Single request state: /session/<sid>/permission/<rid>
        if len(parts) == 4 and parts[0] == "session" and parts[2] == "permission":
            self._send(state.get("single_body", {}),
                       state.get("single_status", 200))
            return
        # Global pending list: /permission/request
        if parts == ["permission", "request"]:
            self._send({"data": state.get("permissions_global", [])})
            return
        # Per-session pending list: /session/<sid>/permission
        if len(parts) == 3 and parts[0] == "session" and parts[2] == "permission":
            self._send({"data": state.get("permissions_by_session",
                                          {}).get(parts[1], [])})
            return
        self._send({"error": "not found"}, 404)

    def do_POST(self):
        state = self.server.state
        length = int(self.headers.get("Content-Length", 0) or 0)
        raw = self.rfile.read(length) if length else b""
        try:
            body = json.loads(raw) if raw else None
        except Exception:
            body = None
        self._record("POST", body)
        parts = [p for p in self.path.split("/") if p]
        if parts and parts[0] == "api":
            parts = parts[1:]
        # Reply route: /session/<sid>/permission/<rid>/reply
        if len(parts) == 5 and parts[0] == "session" and parts[2] == "permission" \
                and parts[4] == "reply":
            self._send({"data": {}}, state.get("reply_status", 200))
            return
        self._send({"error": "not found"}, 404)


@pytest.fixture
def stub_service():
    """ThreadingHTTPServer stub on 127.0.0.1:0 (ephemeral — never a fixed
    port). Yields a namespace with `port`, `state` and `configure(**kwargs)`;
    torn down with shutdown + server_close + a bounded join."""
    state = {"calls": [], "permissions_by_session": {}, "permissions_global": [],
             "single_body": {}, "single_status": 200, "reply_status": 200}
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _StubHandler)
    server.state = state
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    class _Stub:
        pass

    stub = _Stub()
    stub.port = server.server_address[1]
    stub.state = state

    def configure(**kwargs):
        state.update(kwargs)

    stub.configure = configure
    yield stub
    server.shutdown()
    server.server_close()
    thread.join(timeout=5)


@pytest.fixture
def tmp_home(tmp_path):
    """Temp HOME with <home>/.config/opencode/service.json (hostname 127.0.0.1,
    password `stub-pw`, env object). config.py binds its default service paths
    from Path.home() AT IMPORT, so the HOME override must live on the subprocess
    environment — a monkeypatch of the parent process cannot reach it."""
    home = tmp_path / "home"
    cfg = home / ".config" / "opencode"
    cfg.mkdir(parents=True)
    (cfg / "service.json").write_text(json.dumps(
        {"hostname": "127.0.0.1", "password": STUB_PASSWORD, "env": {}}))
    return home


def clean_env(tmp_home, port):
    """Subprocess env: no PYTHONPATH/PYTHONHOME (the documented ABI pitfall —
    the gateway shell exports a 3.14 site-packages that breaks /usr/bin/python3
    imports), HOME pointed at the stub service.json, HERMES_OPENCODE_PORT at
    the stub; PATH left alone."""
    env = {k: v for k, v in os.environ.items()
           if k not in ("PYTHONPATH", "PYTHONHOME")}
    env["HOME"] = str(tmp_home)
    env["HERMES_OPENCODE_PORT"] = str(port)
    return env


def run_cli(args, tmp_home, port):
    """Spawn the real entry: sys.executable plugin/tools.py <args> …"""
    proc = subprocess.run(
        [sys.executable, str(TOOLS_PY), *args],
        env=clean_env(tmp_home, port), capture_output=True, text=True,
        timeout=60, cwd=str(REPO_ROOT))
    # Password-leak guard (T-10-58): the stub password never appears in any
    # captured stream.
    assert STUB_PASSWORD not in proc.stdout + proc.stderr, \
        "stub password leaked into CLI output"
    return proc


def json_lines(proc):
    """The non-empty stdout lines — fails loudly unless there is exactly one."""
    lines = [ln for ln in proc.stdout.splitlines() if ln.strip()]
    assert len(lines) == 1, \
        f"expected exactly one stdout JSON line, got {len(lines)}: {proc.stdout!r}"
    return lines


def parsed(proc):
    """json.loads of the single stdout line."""
    return json.loads(json_lines(proc)[0])


# --- Task 1 (tracer): list-permissions at the real entry ---------------------

def test_tracer_list_permissions_cli_exits_0_one_json_line(stub_service, tmp_home):
    """Tracer: `list-permissions --session-id ses_stub1` at the real __main__
    entry exits 0 and prints EXACTLY ONE parseable JSON line (status ok,
    count 1, empty False, the mapped request shape). The stub saw exactly one
    GET /api/session/ses_stub1/permission carrying Basic auth — the temp-HOME
    service.json password path was used."""
    stub_service.configure(permissions_by_session={"ses_stub1": [_PERM_REQUEST]})
    proc = run_cli(["list-permissions", "--session-id", "ses_stub1"],
                   tmp_home, stub_service.port)
    assert proc.returncode == 0, f"expected exit 0, got {proc.returncode}: {proc.stderr!r}"
    payload = parsed(proc)
    assert payload["status"] == "ok"
    assert payload["count"] == 1
    assert payload["empty"] is False
    assert payload["permissions"] == [
        {"session_id": "ses_stub1", "request_id": "per_1",
         "action": "read", "resources": ["/root/x"]}]
    calls = stub_service.state["calls"]
    assert len(calls) == 1, f"expected one stub call, got {calls!r}"
    assert calls[0]["method"] == "GET"
    assert calls[0]["path"] == "/api/session/ses_stub1/permission"
    assert (calls[0]["auth"] or "").startswith("Basic "), \
        "the stub call must carry Basic auth from the temp-HOME password"


def test_list_permissions_global_route_without_session_id(stub_service, tmp_home):
    """The same entry with no --session-id hits the global /permission/request
    route: exit 0, one JSON line, count 1."""
    stub_service.configure(permissions_global=[_PERM_REQUEST])
    proc = run_cli(["list-permissions"], tmp_home, stub_service.port)
    assert proc.returncode == 0, f"expected exit 0, got {proc.returncode}: {proc.stderr!r}"
    payload = parsed(proc)
    assert payload["status"] == "ok"
    assert payload["count"] == 1
    calls = stub_service.state["calls"]
    assert len(calls) == 1, f"expected one stub call, got {calls!r}"
    assert calls[0]["method"] == "GET"
    assert calls[0]["path"] == "/api/permission/request"


def test_list_permissions_invalid_id_exits_3_before_http(stub_service, tmp_home):
    """A path-steering session id is rejected with exit 3 and exactly one JSON
    line naming the field — validation runs before any HTTP (zero stub calls)."""
    proc = run_cli(["list-permissions", "--session-id", "ses_/bad"],
                   tmp_home, stub_service.port)
    assert proc.returncode == 3, f"expected exit 3, got {proc.returncode}: {proc.stderr!r}"
    payload = parsed(proc)
    assert payload["status"] == "error"
    assert "session_id" in payload["detail"]
    assert stub_service.state["calls"] == [], \
        "an invalid id must not reach the HTTP seam"


# --- Task 2: answer-permission at the real entry + the total exit contract ---

def _pending(request_id="per_10", session_id="ses_stub1"):
    return {"id": request_id, "sessionID": session_id,
            "action": "read", "resources": ["/root/x"]}


_ANSWER_ARGS = ["answer-permission", "--session-id", "ses_stub1",
                "--request-id", "per_10", "--decision", "once"]


def test_answer_permission_pending_answered_one_post(stub_service, tmp_home):
    """Pending request at the real entry: a GET check before EXACTLY one POST
    {"decision": "once"}; exit 0 with one JSON line (answered / replied true)."""
    stub_service.configure(permissions_by_session={"ses_stub1": [_pending()]},
                           single_body=_pending(), single_status=200,
                           reply_status=200)
    proc = run_cli(_ANSWER_ARGS, tmp_home, stub_service.port)
    assert proc.returncode == 0, f"expected exit 0, got {proc.returncode}: {proc.stderr!r}"
    payload = parsed(proc)
    assert payload["status"] == "answered"
    assert payload["decision"] == "once"
    assert payload["request_id"] == "per_10"
    assert payload["replied"] is True
    calls = stub_service.state["calls"]
    assert len(calls) == 2, f"expected exactly two calls (GET check + POST reply), got {calls!r}"
    assert calls[0]["method"] == "GET"
    assert calls[0]["path"] == "/api/session/ses_stub1/permission/per_10", \
        "check-before-answer GET runs first"
    assert calls[1]["method"] == "POST"
    assert calls[1]["path"] == "/api/session/ses_stub1/permission/per_10/reply"
    assert calls[1]["body"] == {"decision": "once"}


def test_answer_permission_404_reports_resolved_no_post(stub_service, tmp_home):
    """E-21 preserved at the real entry: a 404 on the state check reports
    status resolved, replied false, sends ZERO POSTs, exits 0 with one line."""
    stub_service.configure(single_status=404)
    proc = run_cli(_ANSWER_ARGS, tmp_home, stub_service.port)
    assert proc.returncode == 0, f"expected exit 0, got {proc.returncode}: {proc.stderr!r}"
    payload = parsed(proc)
    assert payload["status"] == "resolved"
    assert payload["replied"] is False
    posts = [c for c in stub_service.state["calls"] if c["method"] == "POST"]
    assert posts == [], "a resolved gate must never POST"


def test_answer_permission_http_rejection_exits_3(stub_service, tmp_home):
    """A reply the server rejects (409) exits 3 with one JSON line carrying
    status error and http_status 409 — never a usage dump, never exit 2."""
    stub_service.configure(single_body=_pending(), single_status=200,
                           reply_status=409)
    proc = run_cli(_ANSWER_ARGS, tmp_home, stub_service.port)
    assert proc.returncode == 3, f"expected exit 3, got {proc.returncode}: {proc.stderr!r}"
    payload = parsed(proc)
    assert payload["status"] == "error"
    assert payload["http_status"] == 409


def test_unreachable_service_exits_3_one_json_line(tmp_home):
    """An unreachable service (HERMES_OPENCODE_PORT on a bound-then-released
    socket) exits 3 with exactly one JSON line (status error)."""
    import socket
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()  # released -> connection refused
    proc = run_cli(_ANSWER_ARGS, tmp_home, port)
    assert proc.returncode == 3, f"expected exit 3, got {proc.returncode}: {proc.stderr!r}"
    payload = parsed(proc)
    assert payload["status"] == "error"


def test_usage_errors_exit_3_one_json_line(stub_service, tmp_home):
    """Argparse usage errors on BOTH mains exit 3 with exactly one JSON line
    (status error) and zero HTTP calls — the CR-01 unparseable failure mode
    (exit 2 + usage dump + empty stdout) cannot return."""
    cases = [
        ["answer-permission", "--session-id", "ses_stub1"],  # missing required flags
        ["answer-permission", "--session-id", "ses_stub1", "--request-id", "per_10",
         "--decision", "maybe"],  # invalid choice
        ["list-permissions", "--session-id"],  # missing value
        ["list-permissions", "--bogus"],  # unknown flag
    ]
    for args in cases:
        proc = run_cli(args, tmp_home, stub_service.port)
        assert proc.returncode == 3, \
            f"{args}: expected exit 3, got {proc.returncode}: {proc.stderr!r}"
        payload = parsed(proc)  # exactly one JSON line + password guard
        assert payload["status"] == "error"
    assert stub_service.state["calls"] == [], \
        "usage errors must not reach the HTTP seam"


def test_invalid_ids_exit_3_before_http(stub_service, tmp_home):
    """Path-steering ids at the real entry exit 3 with one JSON line naming the
    field — validation runs before any HTTP (zero stub calls) (T-10-59)."""
    cases = [
        (["answer-permission", "--session-id", "ses_a", "--request-id", "per/1",
          "--decision", "once"], "request_id"),
        (["answer-permission", "--session-id", "ses/a", "--request-id", "per_1",
          "--decision", "once"], "session_id"),
    ]
    for args, field in cases:
        proc = run_cli(args, tmp_home, stub_service.port)
        assert proc.returncode == 3, \
            f"{args}: expected exit 3, got {proc.returncode}: {proc.stderr!r}"
        payload = parsed(proc)
        assert payload["status"] == "error"
        assert field in payload["detail"]
    assert stub_service.state["calls"] == [], \
        "invalid ids must not reach the HTTP seam"


def test_permission_cli_help_exits_0(stub_service, tmp_home):
    """--help is NOT an error under the total contract: it keeps its own exit 0
    and a usage dump on stdout (parser.exit, never the JSON error path)."""
    for sub in ("answer-permission", "list-permissions"):
        proc = run_cli([sub, "--help"], tmp_home, stub_service.port)
        assert proc.returncode == 0, \
            f"{sub} --help: expected exit 0, got {proc.returncode}: {proc.stderr!r}"
        assert "usage:" in proc.stdout, f"{sub} --help printed no usage"
    assert stub_service.state["calls"] == []


# --- Task 3: the documented commands, executed verbatim ----------------------

# Placeholder tokens the README block may use, with their concrete
# substitutions. Adding a token to the README without adding it here fails the
# verbatim test loudly (unknown-token guard) — documentation drift cannot pass
# silently.
_README_BLOCK_TOKEN_MAP = {
    "<session-id>": "ses_stub1",
    "<request-id>": "per_10",
    "<text>": "hello",
    "once|always|reject": "once",
}

# The flags the escalation guidance documents for the answer CLI, with the
# concrete values substituted when the guidance is executed verbatim.
_GUIDANCE_DOC_FLAGS = ("--session-id", "--request-id", "--decision", "--message")
_GUIDANCE_FLAG_VALUES = {
    "--session-id": "ses_stub1",
    "--request-id": "per_10",
    "--decision": "once",
    "--message": "hello",
}


def _readme_cli_lines():
    """Every line of plugin/README.md whose stripped form starts with
    `python plugin/tools.py ` — the documented CLI invocations."""
    text = (REPO_ROOT / "plugin" / "README.md").read_text(encoding="utf-8")
    return [ln.strip() for ln in text.splitlines()
            if ln.strip().startswith("python plugin/tools.py ")]


def _substitute_readme_tokens(line):
    """Replace every known placeholder token. A leftover `<…>` placeholder or
    a `a|b|c` union with no map entry fails loudly (unknown-token guard)."""
    for token, value in _README_BLOCK_TOKEN_MAP.items():
        line = line.replace(token, value)
    leftovers = re.findall(r"<[^>]+>", line)
    leftovers += re.findall(r"\b\w+(?:\|\w+)+\b", line)
    if leftovers:
        raise AssertionError(
            f"unknown placeholder token(s) in the documented CLI line "
            f"{line!r}: {leftovers} — add them to _README_BLOCK_TOKEN_MAP")
    return line


def _expand_readme_line(line):
    """Yield every argv combination one documented line produces: required
    tokens plus each optional `[--flag …]` segment dropped or unwrapped.
    Fails loudly if a line yields more than four combinations."""
    tokens = _substitute_readme_tokens(line).split()
    assert tokens[:2] == ["python", "plugin/tools.py"], \
        f"documented line does not start with the invocation prefix: {line!r}"
    tokens = tokens[2:]
    required, optional_groups = [], []
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if tok.startswith("["):
            if tok.endswith("]") and len(tok) > 2:
                optional_groups.append([tok[1:-1]])
                i += 1
                continue
            group = [tok[1:]]
            i += 1
            closed = False
            while i < len(tokens):
                if tokens[i].endswith("]"):
                    group.append(tokens[i][:-1])
                    i += 1
                    closed = True
                    break
                group.append(tokens[i])
                i += 1
            if not closed:
                raise AssertionError(f"unterminated optional segment in {line!r}")
            optional_groups.append(group)
        else:
            required.append(tok)
            i += 1
    if len(optional_groups) > 2:
        raise AssertionError(
            f"documented line yields {2 ** len(optional_groups)} combinations "
            f"(more than four): {line!r}")
    for choice in itertools.product((False, True), repeat=len(optional_groups)):
        argv = list(required)
        for group, take in zip(optional_groups, choice):
            if take:
                argv.extend(group)
        yield argv


def test_documented_readme_commands_execute_verbatim(stub_service, tmp_home):
    """Every `python plugin/tools.py …` line documented in plugin/README.md
    executes verbatim against the stub — placeholders substituted, optional
    segments exercised in both the dropped and the unwrapped form — exit 0
    with exactly one JSON line each. An unknown placeholder token fails the
    test loudly."""
    stub_service.configure(
        permissions_by_session={"ses_stub1": [_pending()]},
        permissions_global=[_pending()],
        single_body=_pending(), single_status=200, reply_status=200)
    lines = _readme_cli_lines()
    assert lines, ("no `python plugin/tools.py …` line documented in "
                   "plugin/README.md")
    ran = 0
    for line in lines:
        for argv in _expand_readme_line(line):
            proc = run_cli(argv, tmp_home, stub_service.port)
            assert proc.returncode == 0, \
                f"{argv}: expected exit 0, got {proc.returncode}: {proc.stderr!r}"
            parsed(proc)  # exactly one JSON line + password-leak guard
            ran += 1
    assert ran >= 2, f"expected both subcommands documented, ran {ran} invocations"


def _guidance_argv(text, subcommand):
    """The argv the escalation guidance documents for `subcommand`: every flag
    following it (in order of appearance, restricted to the documented set),
    each substituted with a concrete value. The scan stops at the next
    subcommand name so the list half never inherits the answer half's flags."""
    start = text.index(subcommand) + len(subcommand)
    ends = [text.find(other, start)
            for other in ("list-permissions", "answer-permission")
            if other != subcommand]
    ends = [e for e in ends if e != -1]
    end = min(ends) if ends else len(text)
    flags = [f for f in re.findall(r"--[a-z]+(?:-[a-z]+)*", text[start:end])
             if f in _GUIDANCE_DOC_FLAGS]
    argv = [subcommand]
    for flag in flags:
        argv.extend([flag, _GUIDANCE_FLAG_VALUES[flag]])
    return argv


def test_next_action_commands_execute_verbatim(stub_service, tmp_home):
    """The permission-escalation guidance (watcher._NEXT_ACTION_PERMISSION_ESCALATION)
    names the CLI answer path; both halves execute verbatim against the stub —
    the list half (bare `list-permissions`, no flags documented for it) and the
    answer half (--session-id --request-id --decision --message, values
    substituted): exit 0 with exactly one JSON line each."""
    stub_service.configure(
        permissions_by_session={"ses_stub1": [_pending()]},
        permissions_global=[_pending()],
        single_body=_pending(), single_status=200, reply_status=200)
    text = watcher._NEXT_ACTION_PERMISSION_ESCALATION
    for subcommand in ("list-permissions", "answer-permission"):
        argv = _guidance_argv(text, subcommand)
        proc = run_cli(argv, tmp_home, stub_service.port)
        assert proc.returncode == 0, \
            f"{argv}: expected exit 0, got {proc.returncode}: {proc.stderr!r}"
        parsed(proc)  # exactly one JSON line + password-leak guard
