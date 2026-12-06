"""Tool handlers for hermes-opencode-bridge."""
import json
import sys
from pathlib import Path

import httpx

try:
    from . import client as _client
    from . import config as _config
except ImportError:
    import client as _client
    import config as _config


def health_check(params: dict | None = None, **kwargs) -> str:
    try:
        with _client.build_client() as c:
            resp = c.get("/session")
            resp.raise_for_status()
            data = resp.json()
            items = data.get("data", []) if isinstance(data, dict) else data
            count = len(items) if isinstance(items, list) else None
            return json.dumps({"status": "ok", "session_count": count})
    except httpx.HTTPError as e:
        return json.dumps({"status": "error", "detail": str(e)})
    except Exception as e:
        return json.dumps({"status": "error", "detail": f"unexpected: {e}"})


try:
    from . import schemas as _schemas
except ImportError:
    import schemas as _schemas


def _flatten(raw: dict) -> dict:
    model = raw.get("model") or {}
    time = raw.get("time") or {}
    return {
        "id": raw.get("id"),
        "agent": raw.get("agent"),
        "model_id": model.get("id") if isinstance(model, dict) else None,
        "provider_id": model.get("providerID") if isinstance(model, dict) else None,
        "outcome": raw.get("outcome"),
        "title": raw.get("title"),
        "created_ms": time.get("created") if isinstance(time, dict) else None,
        "updated_ms": time.get("updated") if isinstance(time, dict) else None,
    }


def list_sessions(params: dict | None = None, **kwargs) -> str:
    try:
        with _client.build_client() as c:
            resp = c.get("/session")
            resp.raise_for_status()
            payload = resp.json()
            items = payload.get("data", []) if isinstance(payload, dict) else payload
            sessions = []
            skipped = 0
            for item in items or []:
                try:
                    sessions.append(_schemas.SessionModel.model_validate(_flatten(item)))
                except Exception:
                    skipped += 1
                    continue
            return json.dumps({
                "status": "ok",
                "count": len(sessions),
                "skipped": skipped,
                "sessions": [s.model_dump() for s in sessions],
                "empty": len(sessions) == 0,
            })
    except httpx.HTTPError as e:
        return json.dumps({"status": "error", "detail": str(e)})
    except Exception as e:
        return json.dumps({"status": "error", "detail": f"unexpected: {e}"})


def list_pending_forms(params: dict | None = None, **kwargs) -> str:
    params = params or {}
    session_id = params.get("session_id") or kwargs.get("session_id")
    if not session_id:
        return json.dumps({"status": "error", "detail": "session_id is required"})
    try:
        with _client.build_client() as c:
            resp = c.get(f"/session/{session_id}/form")
            resp.raise_for_status()
            payload = resp.json()
            items = payload.get("data", []) if isinstance(payload, dict) else payload
            forms = []
            skipped = 0
            for raw in items or []:
                try:
                    forms.append(_schemas.FormModel.model_validate({
                        "id": raw.get("id"),
                        "session_id": raw.get("sessionID") or session_id,
                        "title": raw.get("title", ""),
                        "metadata": raw.get("metadata"),
                        "fields": raw.get("fields") or [],
                    }))
                except Exception:
                    skipped += 1
                    continue
            return json.dumps({
                "status": "ok",
                "count": len(forms),
                "skipped": skipped,
                "forms": [f.model_dump() for f in forms],
                "empty": len(forms) == 0,
            })
    except httpx.HTTPError as e:
        return json.dumps({"status": "error", "detail": str(e)})
    except Exception as e:
        return json.dumps({"status": "error", "detail": f"unexpected: {e}"})


def answer_form(params: dict | None = None, **kwargs) -> str:
    params = params or {}
    session_id = params.get("session_id") or kwargs.get("session_id")
    form_id = params.get("form_id") or kwargs.get("form_id")
    answers = params.get("answers") if "answers" in params else kwargs.get("answers")
    escalate = params.get("escalate", kwargs.get("escalate", False))
    recommendation = params.get("recommendation") or kwargs.get("recommendation") or ""
    reason = params.get("reason") or kwargs.get("reason") or ""
    if not session_id or not form_id:
        return json.dumps({"status": "error", "detail": "session_id and form_id are required"})
    if escalate or not answers:
        return json.dumps({
            "status": "escalate",
            "session_id": session_id,
            "form_id": form_id,
            "recommendation": recommendation,
            "reason": reason or "low confidence — orchestrator must decide",
        })
    try:
        with _client.build_client() as c:
            resp = c.post(f"/session/{session_id}/form/{form_id}/reply", json={"answer": answers})
            resp.raise_for_status()
            return json.dumps({"status": "ok", "session_id": session_id, "form_id": form_id, "replied": True})
    except httpx.HTTPStatusError as e:
        detail = ""
        try:
            detail = e.response.text[:200]
        except Exception:
            detail = str(e)
        return json.dumps({"status": "error", "detail": f"rejected: {detail}", "http_status": e.response.status_code})
    except httpx.HTTPError as e:
        return json.dumps({"status": "error", "detail": str(e)})
    except Exception as e:
        return json.dumps({"status": "error", "detail": f"unexpected: {e}"})


def subscribe_events(params: dict | None = None, **kwargs) -> str:
    import time
    import httpx

    params = params or {}
    session_id = params.get("session_id") or kwargs.get("session_id")
    if not session_id:
        return json.dumps({"status": "error", "detail": "session_id is required"})
    try:
        max_events = int(params.get("max_events", 20) or 20)
        max_events = max(1, min(100, max_events))
    except Exception:
        max_events = 20
    try:
        max_wait = float(params.get("max_wait_seconds", 5.0) or 5.0)
        max_wait = max(0.5, min(60.0, max_wait))
    except Exception:
        max_wait = 5.0
    event_types = params.get("event_types") or kwargs.get("event_types")
    query = {}
    if event_types:
        query["types"] = ",".join(event_types)

    events = []
    try:
        with _client.build_client() as c:
            with c.stream("GET", "/event", params=query,
                          timeout=httpx.Timeout(connect=5.0, read=None, write=None, pool=5.0)) as resp:
                resp.raise_for_status()
                deadline = time.time() + max_wait
                for line in resp.iter_lines():
                    if len(events) >= max_events or time.time() >= deadline:
                        break
                    if not line:
                        continue
                    if line.startswith(":"):
                        continue
                    if not line.startswith("data: "):
                        continue
                    try:
                        ev = json.loads(line[6:])
                    except Exception:
                        continue
                    data = ev.get("data") if isinstance(ev, dict) else None
                    if not isinstance(data, dict):
                        continue
                    if data.get("sessionID") != session_id:
                        continue
                    events.append(ev)
        truncated = len(events) >= max_events
        return json.dumps({"status": "ok", "count": len(events), "events": events, "truncated": truncated})
    except Exception as e:
        out = {"status": "error", "detail": str(e)}
        if events:
            out["events"] = events
        return json.dumps(out)


import os
import re
import shutil
import subprocess
import time

_AGENT_NAME_RE = re.compile(r"^[a-z][a-z0-9_-]{0,31}$")


def _envelope_result(stdout: str) -> dict:
    """Parse a herdr RPC envelope and return its ``result`` payload.

    herdr 0.9.5 wraps every response as ``{"id": "cli:<cmd>", "result": {...},
    "type": ...}``. Resource ids live inside ``result.*`` — the top-level ``id``
    is the CLI command name and must never be used as a resource id
    (see .planning/bugs/2026-12-05-live-smoke-herdr-envelope.md).
    """
    env = json.loads(stdout)
    if not isinstance(env, dict) or not isinstance(env.get("result"), dict):
        raise RuntimeError("response envelope has no result object")
    return env["result"]


def _herdr_result(argv: list[str], timeout: float = 30.0) -> dict:
    """Run a herdr CLI command and return its envelope ``result`` payload."""
    r = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
    if r.returncode != 0:
        detail = (r.stderr or r.stdout or "").strip()
        raise RuntimeError(f"exit {r.returncode}: {detail}")
    if not r.stdout.strip():
        raise RuntimeError("empty output")
    return _envelope_result(r.stdout)


def _herdr_reachable(timeout: float = 5.0) -> tuple[bool, str]:
    """Probe herdr server reachability — the only launch prerequisite besides
    the binary on PATH (issue #3).

    herdr runs as a standalone server (systemd service), so the CLI works from
    ANY process — including Hermes sessions spawned from chat platforms
    (Discord/Telegram/API) that are NOT inside a herdr pane. The old
    ``HERDR_ENV=1`` hard guard blocked exactly that primary orchestration use
    case. ``HERDR_ENV=1`` remains an optional fast-path: when the caller is
    already inside a herdr pane we skip the probe entirely.
    """
    if os.environ.get("HERDR_ENV") == "1":
        return True, "HERDR_ENV fast-path"
    try:
        r = subprocess.run(["herdr", "agent", "list"], capture_output=True,
                           text=True, timeout=timeout)
    except (subprocess.TimeoutExpired, OSError) as e:
        return False, f"herdr server not reachable (tried: herdr agent list): {e}"
    if r.returncode != 0:
        detail = (r.stderr or r.stdout or "").strip()[:200]
        return False, f"herdr server not reachable (tried: herdr agent list): exit {r.returncode}: {detail}"
    return True, "herdr agent list ok"


def _session_id_from_agent(agent: dict) -> str | None:
    """Extract the OpenCode session id from an herdr agent payload.

    ``agent_session`` is null immediately after start and populated seconds
    later; it arrives as a typed value ``{"value": "ses_..."}`` (a bare string
    is tolerated defensively).
    """
    if not isinstance(agent, dict):
        return None
    sess = agent.get("agent_session")
    if isinstance(sess, dict):
        val = sess.get("value")
        return str(val) if val else None
    if isinstance(sess, str) and sess:
        return sess
    return None


# herdr agent wait --until accepts a single status per flag; repeat the flag
# per status (herdr 0.9.5: `--until done blocked` fails with "unknown option:
# blocked"). Possible values per `herdr agent wait --help`:
_WATCH_STATUSES = ("idle", "working", "blocked", "done", "unknown")
_WATCH_DEFAULT_STATUSES = ["done", "blocked"]


def _watch_resolve_session_id(agent_name, session_id):
    """Resolve (session_id, agent_name) for watch_session. OpenCode-first.

    Returns (session_id, agent_name, error_detail). ``session_id`` wins when
    given (OpenCode-native path). ``agent_name`` alone is resolved through
    the OpenCode session list first — herdr is only consulted as a fallback
    when the caller explicitly asks for the herdr waiter (or when no
    OpenCode session matches the label).
    """
    if session_id and not str(session_id).startswith("ses_"):
        return None, agent_name, (
            f"{session_id!r} does not look like an OpenCode session id "
            "(a herdr workspace id like w14 or a pane id is not one); pass a "
            "ses_... session id or an agent_name instead")
    if session_id:
        return session_id, agent_name, None
    # agent_name only: OpenCode session list first (herdr-agnostic).
    try:
        listed = json.loads(list_sessions())
    except Exception:
        listed = {}
    if listed.get("status") == "ok":
        for s in listed.get("sessions") or []:
            if isinstance(s, dict) and (s.get("agent") == agent_name or s.get("id") == agent_name):
                return s.get("id") or session_id, agent_name, None
    # Last resort: herdr agent list (legacy/manual agents). Only reached when
    # the OpenCode list does not know the label.
    try:
        agents = _herdr_result(["herdr", "agent", "list"], timeout=10.0)
    except Exception:
        agents = {}
    for ag in agents.get("agents") or []:
        if isinstance(ag, dict) and ag.get("name") == agent_name:
            return _session_id_from_agent(ag) or session_id, agent_name, None
    return session_id, agent_name, None


def watch_session(params: dict | None = None, **kwargs) -> str:
    """Arm a wake waiter on an OpenCode session (default) or herdr agent.

    ``launch_session`` is fire-and-forget: it registers no wake hook, so
    Hermes (the orchestrator) is NOT woken automatically when the agent
    reaches ``done`` or ``blocked`` (pending form/question). Pair
    ``launch_session`` with this tool:

    1. ``launch_session(...)`` → ``{agent_name, session_id}``
    2. ``watch_session({session_id})`` → ``{handle, pid, command, watch_mode}``
    3. Run ``command`` as a background process with notify-on-complete (the
       Hermes gateway mechanism) → Hermes wakes when the waiter exits.
    4. On a ``blocked`` wake the agent is usually waiting on an ask-user
       form: ``list_pending_forms({session_id})`` → ``answer_form(...)``,
       then re-arm this watch. On a ``done`` wake, read the outcome via
       ``list_sessions`` / the session messages — or use
       ``oneshot_session`` when the answer is wanted in one tool call.

    OpenCode-native by default and token-free while waiting: a detached
    ``python <plugin>/tools.py watch`` subprocess (plugin/watcher.py)
    consumes the OpenCode SSE stream (``GET /event``, filtered to the
    session) and only
    falls back to API polling if the stream drops — zero LLM tokens either
    way; the LLM runs only at the wake. herdr is a *launch* workaround
    (OpenCode #6573 shell-tool freeze); the watcher does not depend on it.
    Pass ``watch_mode="herdr"`` for the legacy ``herdr agent wait`` waiter
    (requires an agent_name; herdr only). There is no cancel tool — the
    waiter self-terminates on an ``until`` match, timeout, or error.
    """
    params = params or {}
    agent_name = params.get("agent_name") or kwargs.get("agent_name")
    session_id = params.get("session_id") or kwargs.get("session_id")
    if not agent_name and not session_id:
        return json.dumps({"status": "error",
                           "detail": "agent_name or session_id is required"})
    if agent_name and not _AGENT_NAME_RE.match(agent_name):
        return json.dumps({"status": "error",
                           "detail": "agent_name must match ^[a-z][a-z0-9_-]{0,31}$"})

    watch_mode = str(params.get("watch_mode", kwargs.get("watch_mode", "opencode")) or "opencode").lower()
    if watch_mode not in ("opencode", "herdr"):
        return json.dumps({"status": "error",
                           "detail": "watch_mode must be 'opencode' (default) or 'herdr'"})

    until = params.get("until", kwargs.get("until"))
    if until is None:
        until = list(_WATCH_DEFAULT_STATUSES)
    if isinstance(until, str):
        until = [until]
    if not isinstance(until, list) or not until or not all(isinstance(u, str) for u in until):
        return json.dumps({"status": "error",
                           "detail": "until must be a non-empty list of status strings"})
    invalid = [u for u in until if u not in _WATCH_STATUSES]
    if invalid:
        return json.dumps({"status": "error",
                           "detail": (f"invalid until status(es) {invalid}; "
                                      f"valid: {', '.join(_WATCH_STATUSES)}")})
    # de-duplicate, preserve order
    until = list(dict.fromkeys(until))

    try:
        timeout_ms = int(params.get("timeout_ms", kwargs.get("timeout_ms", 1800000)) or 1800000)
        timeout_ms = max(1000, min(86400000, timeout_ms))
    except Exception:
        timeout_ms = 1800000

    if watch_mode == "herdr":
        if not agent_name:
            return json.dumps({"status": "error",
                               "detail": "watch_mode='herdr' requires agent_name "
                                         "(herdr wait targets the agent name)"})
        if shutil.which("herdr") is None:
            return json.dumps({"status": "error", "detail": "herdr not on PATH"})
        reachable, probe_detail = _herdr_reachable()
        if not reachable:
            return json.dumps({"status": "error", "detail": probe_detail})
        argv = ["herdr", "agent", "wait", agent_name]
        for status in until:
            argv += ["--until", status]
        argv += ["--timeout", str(timeout_ms)]
    else:
        if session_id and not str(session_id).startswith("ses_"):
            return json.dumps({"status": "error",
                               "detail": (f"{session_id!r} does not look like an OpenCode "
                                          "session id (a herdr workspace id like w14 is not "
                                          "one); pass a ses_... id or an agent_name")})
        resolved_id, agent_name_out, err = _watch_resolve_session_id(agent_name, session_id)
        if err:
            return json.dumps({"status": "error", "detail": err})
        if not resolved_id:
            return json.dumps({"status": "error",
                               "detail": (f"no OpenCode session found for agent_name "
                                          f"{agent_name!r} (pass session_id, or watch_mode='herdr')")})
        session_id, agent_name = resolved_id, agent_name_out
        # Run the waiter by FILE PATH, not `-m tools`: the armed command must
        # work from any cwd (the gateway runs it outside the plugin dir),
        # where `tools` is not importable. Executing tools.py directly puts
        # the plugin dir on sys.path[0] so `import watcher` resolves.
        argv = [sys.executable, str(Path(__file__).resolve()), "watch",
                "--session-id", session_id,
                "--until", ",".join(until),
                "--timeout-ms", str(timeout_ms)]

    try:
        proc = subprocess.Popen(argv, stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                start_new_session=True)
    except OSError as e:
        return json.dumps({"status": "error", "detail": f"failed to arm wake waiter: {e}"})
    return json.dumps({
        "status": "armed",
        "agent_name": agent_name,
        "session_id": session_id,
        "watch_mode": watch_mode,
        "until": until,
        "timeout_ms": timeout_ms,
        "handle": f"wait-{proc.pid}",
        "pid": proc.pid,
        "command": argv,
        "note": ("background waiter armed (token-free while waiting); pair with "
                 "notify-on-complete so the gateway wakes Hermes when it exits "
                 "(done/blocked, timeout, or error)"),
    })


def _api_session_payload(agent_name: str, model: str | None) -> dict:
    """POST /session body for api-mode launch (issue #4).

    Verified live (2026-12-06): ``agent`` and ``model`` are honored;
    ``directory`` is silently IGNORED (the session lands in the opencode
    server cwd) — callers must not expect a per-session directory knob.
    ``model`` accepts ``"<provider>/<id>"`` (the launch_session string
    form) and maps to ``{"id": ..., "providerID": ...}``; a bare id
    without provider maps to ``{"id": ...}`` only.

    ``agent`` must be an EXISTING OpenCode agent (config.resolve_api_agent,
    env ``HERMES_API_AGENT``, default ``build``): an arbitrary label is
    accepted at creation but the first prompt fails with outcome=failed.
    ``agent_name`` (the bridge's logical label) is NOT used as the agent.
    """
    payload: dict = {"agent": _config.resolve_api_agent()}
    if model:
        m = str(model)
        if "/" in m:
            provider, _, mid = m.partition("/")
            payload["model"] = {"id": mid, "providerID": provider}
        else:
            payload["model"] = {"id": m}
    return payload


def _get_session(session_id: str) -> dict | None:
    """GET /session/{id} → session dict (``data`` unwrapped), or None."""
    try:
        with _client.build_client() as c:
            resp = c.get(f"/session/{session_id}")
            resp.raise_for_status()
            payload = resp.json()
            sess = payload.get("data", payload) if isinstance(payload, dict) else payload
            return sess if isinstance(sess, dict) else None
    except Exception:
        return None


def _api_session_status(session: dict | None) -> str:
    """Map an api-mode session payload to done|blocked|working|unknown.

    Done = ``time.idle`` set after ``time.busy`` (verified live 2026-12-06:
    a session that never ran has neither; a running one has ``busy``
    without ``idle``; finished adds ``idle``). A pending ask-user form
    means blocked. ``outcome`` is informational only.
    """
    if not isinstance(session, dict):
        return "unknown"
    t = session.get("time") if isinstance(session.get("time"), dict) else {}
    if t.get("idle") and t.get("busy", 0) > t.get("created", 0):
        return "done"
    return "working"


def _launch_session_api(agent_name: str, model: str | None,
                        initial_prompt: str | None, note: str | None = None,
                        timeout_s: float = 30.0) -> str:
    """REST-native launch (issue #4): POST /session → POST /prompt.

    Same JSON contract as herdr mode (workspace_id/tab_id/pane_id null,
    ``launch_mode: "api"``, ``interactive_ready: true`` — the session
    exists immediately, no readiness gate). Verified live 2026-12-06:
    POST /session ``{"agent": ..., "model": {"id", "providerID"}}`` → 200
    with session id; POST /session/{id}/prompt ``{"text": ...}`` → 200.
    Never crashes.
    """
    try:
        timeout_s = max(1.0, min(300.0, float(timeout_s or 30.0)))
    except Exception:
        timeout_s = 30.0
    try:
        with _client.build_client(timeout=timeout_s) as c:
            resp = c.post("/session", json=_api_session_payload(agent_name, model))
            resp.raise_for_status()
            payload = resp.json()
            sess = payload.get("data", payload) if isinstance(payload, dict) else payload
            session_id = sess.get("id") if isinstance(sess, dict) else None
            if not session_id:
                return json.dumps({"status": "error",
                                   "detail": f"session create returned no id: {str(payload)[:200]}",
                                   "launch_mode": "api"})
            if initial_prompt:
                pr = c.post(f"/session/{session_id}/prompt",
                            json={"text": initial_prompt})
                pr.raise_for_status()
            api_agent = _config.resolve_api_agent()
            out = {"status": "ok", "agent_name": agent_name, "workspace_id": None,
                   "tab_id": None, "pane_id": None, "session_id": session_id,
                   "agent_id": session_id, "interactive_ready": True,
                   "agent_status": "working" if initial_prompt else "idle",
                   "session_pending": False, "launch_mode": "api",
                   "api_agent": api_agent}
            if api_agent != agent_name:
                suffix = (f"api agent '{api_agent}' used (agent_name is a bridge "
                          f"label, not an OpenCode agent; override with HERMES_API_AGENT)")
                note = (note + "; " + suffix) if note else suffix
            if note:
                out["note"] = note
            return json.dumps(out)
    except httpx.HTTPStatusError as e:
        detail = ""
        try:
            detail = e.response.text[:200]
        except Exception:
            detail = str(e)
        return json.dumps({"status": "error",
                           "detail": f"api launch failed ({e.response.status_code}): {detail}",
                           "launch_mode": "api"})
    except httpx.HTTPError as e:
        return json.dumps({"status": "error", "detail": f"api launch failed: {e}",
                           "launch_mode": "api"})
    except Exception as e:
        return json.dumps({"status": "error", "detail": f"unexpected: {e}",
                           "launch_mode": "api"})


def launch_session(params: dict | None = None, **kwargs) -> str:
    params = params or {}
    agent_name = params.get("agent_name") or kwargs.get("agent_name")
    if not agent_name:
        return json.dumps({"status": "error", "detail": "agent_name is required"})
    if not _AGENT_NAME_RE.match(agent_name):
        return json.dumps({"status": "error", "detail": "agent_name must match ^[a-z][a-z0-9_-]{0,31}$"})

    agent_args = params.get("agent_args", kwargs.get("agent_args", []))
    if not isinstance(agent_args, list) or not all(isinstance(a, str) for a in agent_args):
        return json.dumps({"status": "error", "detail": "agent_args must be a list of strings"})

    # initial_prompt: sent via `herdr agent prompt` once the TUI is
    # interactive-ready — NEVER through agent start args (passing --prompt to
    # `herdr agent start` breaks herdr's readiness gate and times out
    # systematically; confirmed live 2026-12-05). The OpenCode session only
    # comes into existence after the first prompt lands, so the session-id
    # poll runs only after that prompt.
    initial_prompt = params.get("initial_prompt", kwargs.get("initial_prompt"))
    if initial_prompt is not None and not isinstance(initial_prompt, str):
        return json.dumps({"status": "error", "detail": "initial_prompt must be a string"})

    # cwd: workspace working directory (herdr workspace create --cwd). Without
    # it the workspace inherits the herdr server cwd — which drags the agent
    # into whatever project lives there.
    cwd = params.get("cwd", kwargs.get("cwd"))
    if cwd is not None and (not isinstance(cwd, str) or not os.path.isdir(cwd)):
        return json.dumps({"status": "error", "detail": "cwd must be an existing directory"})

    try:
        timeout = int(params.get("readiness_timeout", 30000) or 30000)
        timeout = max(1000, min(300000, timeout))
    except Exception:
        timeout = 30000

    model = params.get("model") or kwargs.get("model")
    reasoning_effort = params.get("reasoning_effort") or kwargs.get("reasoning_effort")

    # Launch mode (issue #4): "herdr" (default) drives a herdr TUI workspace;
    # "api" creates the session REST-natively (POST /session + /prompt) with
    # no herdr involvement. The JSON contract is identical in both modes
    # (workspace_id/tab_id/pane_id are null in api mode).
    launch_mode, mode_note = _config.resolve_launch_mode()
    if launch_mode == "api":
        if cwd:
            mode_note = (mode_note + "; " if mode_note else "") + \
                "cwd ignored in api mode (POST /session has no directory knob; " \
                "the session inherits the opencode server cwd)"
        ignored = [name for name, val in (("agent_args", agent_args),
                                           ("reasoning_effort", reasoning_effort)) if val]
        if ignored:
            mode_note = (mode_note + "; " if mode_note else "") + \
                f"{', '.join(ignored)} ignored in api mode (no TUI agent start)"
        return _launch_session_api(agent_name, model, initial_prompt,
                                    note=mode_note, timeout_s=timeout / 1000.0)

    if shutil.which("herdr") is None:
        return json.dumps({"status": "error", "detail": "herdr not on PATH"})
    reachable, probe_detail = _herdr_reachable()
    if not reachable:
        return json.dumps({"status": "error", "detail": probe_detail})
    explicit = []
    if model:
        explicit += ["--model", str(model)]
    if reasoning_effort:
        explicit += ["--reasoning-effort", str(reasoning_effort)]

    try:
        # 1. workspace create — a fresh workspace already has 1 tab + 1 pane,
        #    so no separate `tab create` step is needed. Ids come from
        #    result.workspace.workspace_id / result.tab.tab_id / result.root_pane.pane_id.
        try:
            ws_argv = ["herdr", "workspace", "create", "--label", f"hermes-{agent_name}", "--no-focus"]
            if cwd:
                ws_argv += ["--cwd", cwd]
            result = _herdr_result(ws_argv)
        except subprocess.TimeoutExpired:
            return json.dumps({"status": "error", "detail": "workspace create timed out"})
        except json.JSONDecodeError:
            return json.dumps({"status": "error", "detail": "workspace create returned non-JSON output"})
        except RuntimeError as e:
            return json.dumps({"status": "error", "detail": f"workspace create failed ({e})"})
        workspace = result.get("workspace") if isinstance(result.get("workspace"), dict) else {}
        tab = result.get("tab") if isinstance(result.get("tab"), dict) else {}
        root_pane = result.get("root_pane") if isinstance(result.get("root_pane"), dict) else {}
        ws_id = workspace.get("workspace_id")
        tab_id = tab.get("tab_id")
        pane_id = root_pane.get("pane_id")
        if not ws_id:
            return json.dumps({"status": "error",
                               "detail": "workspace create envelope missing result.workspace.workspace_id"})
        if not pane_id:
            # fallback: pane list → result.panes[0].pane_id
            try:
                pr = _herdr_result(["herdr", "pane", "list", "--workspace", ws_id])
                panes = pr.get("panes")
                if isinstance(panes, list) and panes and isinstance(panes[0], dict):
                    pane_id = panes[0].get("pane_id")
            except Exception:
                pane_id = None
        if not pane_id:
            return json.dumps({"status": "error", "detail": "no pane available", "workspace_id": ws_id})

        # 2. agent start on the root pane → result.agent.{name, pane_id, interactive_ready, ...}
        agent_argv = ["herdr", "agent", "start", agent_name, "--kind", "opencode", "--pane", pane_id,
                      "--timeout", str(timeout), "--"] + explicit + agent_args
        try:
            r = subprocess.run(agent_argv, capture_output=True, text=True,
                                timeout=timeout / 1000.0 + 10)
        except subprocess.TimeoutExpired:
            return json.dumps({"status": "error", "detail": "agent start timed out", "workspace_id": ws_id})
        if r.returncode != 0:
            return json.dumps({"status": "error", "detail": f"agent start failed (exit {r.returncode}): {r.stderr.strip()}",
                               "exit_code": r.returncode, "stderr": r.stderr, "workspace_id": ws_id})
        agent_info: dict = {}
        try:
            agent_result = _envelope_result(r.stdout) if r.stdout.strip() else {}
            if isinstance(agent_result.get("agent"), dict):
                agent_info = agent_result["agent"]
        except Exception:
            agent_info = {}

        # 3. defensive readiness wait: the start response should already carry
        #    interactive_ready=true (herdr's gate waits for it), but confirm
        #    via `agent get` if it doesn't.
        if not agent_info.get("interactive_ready"):
            ready_deadline = time.time() + timeout / 1000.0
            while time.time() < ready_deadline:
                try:
                    gr = _herdr_result(["herdr", "agent", "get", agent_name])
                    gagent = gr.get("agent") if isinstance(gr.get("agent"), dict) else {}
                    if gagent:
                        agent_info = gagent
                    if agent_info.get("interactive_ready"):
                        break
                except Exception:
                    pass
                if time.time() >= ready_deadline:
                    break
                time.sleep(2.0)

        # 4. session id: the start response usually does NOT carry it
        #    (agent_session is null on a pristine TUI and only populates after
        #    the first prompt). With initial_prompt: send it via
        #    `herdr agent prompt`, THEN poll `agent get` until
        #    result.agent.agent_session.value is non-null (bounded deadline).
        session_id = _session_id_from_agent(agent_info)
        note = None
        if initial_prompt:
            try:
                _herdr_result(["herdr", "agent", "prompt", agent_name, initial_prompt],
                              timeout=60.0)
            except Exception as e:
                return json.dumps({"status": "error",
                                   "detail": f"initial prompt delivery failed ({e})",
                                   "workspace_id": ws_id})
            poll_deadline = time.time() + timeout / 1000.0
            while not session_id:
                try:
                    gr = _herdr_result(["herdr", "agent", "get", agent_name])
                    gagent = gr.get("agent") if isinstance(gr.get("agent"), dict) else {}
                    session_id = _session_id_from_agent(gagent)
                except Exception:
                    pass
                if session_id or time.time() >= poll_deadline:
                    break
                time.sleep(2.0)
            if not session_id:
                note = ("no OpenCode session id within the readiness window — the session "
                        "is created only once the first prompt is processed; re-poll "
                        f"`herdr agent get {agent_name}` later")
        elif not session_id:
            note = ("bare TUI: no OpenCode session exists until the first prompt — send one "
                    "via `herdr agent prompt <name>` and read agent_session.value from "
                    f"`herdr agent get {agent_name}`")

        out = {"status": "ok", "agent_name": agent_name, "workspace_id": ws_id,
               "tab_id": tab_id, "pane_id": pane_id, "session_id": session_id,
               "agent_id": session_id,
               "interactive_ready": bool(agent_info.get("interactive_ready")),
               "agent_status": agent_info.get("agent_status"),
               "session_pending": session_id is None,
               "launch_mode": "herdr"}
        if note:
            out["note"] = note
        elif mode_note:
            out["note"] = mode_note
        return json.dumps(out)
    except subprocess.TimeoutExpired:
        return json.dumps({"status": "error", "detail": "agent start timed out"})
    except Exception as e:
        return json.dumps({"status": "error", "detail": f"unexpected: {e}"})


_PILOT_EVENT_TYPES = [
    "session.status",
    "session.execution.succeeded",
    "session.execution.failed",
    "session.execution.interrupted",
]


def _resolve_session_id(params: dict) -> tuple[str | None, str | None]:
    session_id = params.get("session_id") or None
    if session_id:
        return session_id, None
    agent_name = params.get("agent_name") or None
    if not agent_name:
        return None, "session_id or agent_name is required"
    try:
        out = json.loads(list_sessions())
    except Exception as e:
        return None, f"list_sessions failed: {e}"
    if out.get("status") != "ok":
        return None, out.get("detail") or "list_sessions failed"
    sessions = out.get("sessions") or []
    for s in sessions:
        if not isinstance(s, dict):
            continue
        if s.get("agent") == agent_name or s.get("id") == agent_name:
            return s.get("id"), None
    return None, f"session not found for agent_name {agent_name!r}"


def pilot_workflow(params: dict | None = None, **kwargs) -> str:
    params = params or {}
    workflow_name = params.get("workflow_name") or kwargs.get("workflow_name")
    if not workflow_name:
        return json.dumps({"status": "error", "detail": "workflow_name is required"})
    try:
        max_wait = float(params.get("max_wait_seconds", 30) or 30)
        max_wait = max(0.5, min(60.0, max_wait))
    except Exception:
        max_wait = 30.0
    session_id, err = _resolve_session_id(params)
    if not session_id:
        return json.dumps({"status": "error", "detail": err or "session not found"})
    try:
        sub = json.loads(subscribe_events({"session_id": session_id, "max_wait_seconds": max_wait, "event_types": _PILOT_EVENT_TYPES}))
    except Exception as e:
        return json.dumps({"status": "error", "detail": f"subscribe_events parse failure: {e}"})
    if sub.get("status") == "error" and not sub.get("events"):
        return json.dumps({"status": "error", "detail": sub.get("detail") or "subscribe_events failed"})
    events = sub.get("events") or []
    terminal = [e for e in events if isinstance(e, dict) and str(e.get("type", "")).startswith("session.execution.")]
    if terminal or len(events) > 0:
        return json.dumps({"status": "launched", "session_id": session_id, "events": events, "terminal_events": terminal})
    delegate = bool(params.get("delegate_on_stuck", kwargs.get("delegate_on_stuck", False)))
    response = {"status": "stuck", "session_id": session_id, "events": events, "delegated": False}
    if delegate:
        try:
            new_sess = json.loads(delegate_new_session({"workflow_name": workflow_name, "workflow_prompt": f"Run {workflow_name}"}))
            response["delegated"] = True
            response["new_session"] = new_sess
        except Exception as e:
            response["delegated"] = False
            response["delegate_error"] = str(e)
    return json.dumps(response)


def _slugify(name: str) -> str:
    s = re.sub(r"[^a-z0-9_-]+", "-", name.lower()).strip("-")
    s = re.sub(r"^[^a-z]+", "", s)
    s = (s or "wf")[:32]
    s = s.lstrip("-") or "wf"
    if not re.match(r"^[a-z]", s):
        s = "w" + s
    return s


def _extract_final_text(messages: list) -> str | None:
    """Last non-empty assistant text part from a session message list.

    Message shape (verified live against GET /api/session/{id}/message):
    ``{type: "assistant", finish: <str|null>, content: [{type, text}, ...]}``
    — text parts only (reasoning/tool parts carry no final answer). Returns
    None when no finished assistant text exists yet.
    """
    if not isinstance(messages, list):
        return None
    for msg in reversed(messages):
        if not isinstance(msg, dict) or msg.get("type") != "assistant":
            continue
        if not msg.get("finish"):
            continue
        content = msg.get("content")
        if not isinstance(content, list):
            continue
        texts = [str(p.get("text") or "").strip() for p in content
                 if isinstance(p, dict) and p.get("type") == "text" and p.get("text")]
        texts = [t for t in texts if t]
        if texts:
            return "\n".join(texts)
    return None


def _last_assistant_text(session_id: str) -> str | None:
    """Fetch GET /session/{id}/message and extract the final assistant text."""
    with _client.build_client() as c:
        resp = c.get(f"/session/{session_id}/message")
        resp.raise_for_status()
        payload = resp.json()
        items = payload.get("data", []) if isinstance(payload, dict) else payload
        return _extract_final_text(items if isinstance(items, list) else [])


def _oneshot_wait(argv: list[str], timeout_s: float) -> tuple[int | None, str]:
    """Run a blocking `herdr agent wait` and classify its outcome.

    Returns (exit_code, status) where status is:
      - "done"    — exit 0 (matched --until; the agent reached done/blocked —
                    callers distinguish via agent get)
      - "timeout" — subprocess TimeoutExpired
      - "error"   — exit != 0 (herdr error / waiter timeout flag fired)
    """
    try:
        r = subprocess.run(argv, capture_output=True, text=True, timeout=timeout_s)
    except subprocess.TimeoutExpired:
        return None, "timeout"
    if r.returncode == 0:
        return 0, "done"
    detail = (r.stderr or r.stdout or "").strip()[:200]
    return r.returncode, f"error: exit {r.returncode}: {detail}"


def oneshot_session(params: dict | None = None, **kwargs) -> str:
    """Fire-and-forget one-shot task: launch → wait → read → close.

    ``launch_session`` + ``watch_session`` leaves the agent running and wakes
    Hermes on done/blocked — right for interactive oversight, overkill when
    the caller just wants the answer inside one tool call. This tool composes
    the full lifecycle synchronously:

    1. ``agent_name`` (auto ``oneshot-<6 digits>``) validated like launch.
    2. ``launch_session({agent_name, initial_prompt: prompt, ...})`` — any
       launch failure returns its JSON verbatim (incl. workspace_id so the
       caller can close an orphan).
    3. Wait for completion — herdr mode: blocking ``herdr agent wait
       --until done --until blocked`` (repeat-flag syntax); api mode
       (issue #4): poll ``GET /session/{id}`` + pending forms, no waiter.
    4. Final status (``agent get`` in herdr mode); when ``done`` the answer
       is extracted from the OpenCode session messages
       (``GET /session/{id}/message``, last finished assistant text).
       When ``blocked`` the answer is null and ``pending_forms`` lists any
       ask-user form awaiting ``answer_form``.
    5. ``herdr workspace close <id>`` unless ``keep_workspace`` (api mode:
       no workspace exists, ``workspace_closed`` stays false).

    Returns JSON ``{status: ok|blocked|timeout|error, result, agent_name,
    session_id, workspace_id, agent_status, workspace_closed, ...}``.
    Never crashes.
    """
    params = params or {}
    prompt = params.get("prompt", kwargs.get("prompt"))
    if not prompt or not isinstance(prompt, str):
        return json.dumps({"status": "error", "detail": "prompt is required"})
    agent_name = params.get("agent_name") or kwargs.get("agent_name")
    if not agent_name:
        agent_name = "oneshot-" + str(int(time.time() * 1000))[-6:]
    if not _AGENT_NAME_RE.match(agent_name):
        return json.dumps({"status": "error",
                           "detail": "agent_name must match ^[a-z][a-z0-9_-]{0,31}$"})
    try:
        timeout_ms = int(params.get("timeout_ms", kwargs.get("timeout_ms", 1800000)) or 1800000)
        timeout_ms = max(1000, min(86400000, timeout_ms))
    except Exception:
        timeout_ms = 1800000
    keep_workspace = bool(params.get("keep_workspace", kwargs.get("keep_workspace", False)))
    agent_args = params.get("agent_args", kwargs.get("agent_args", []))
    if not isinstance(agent_args, list) or not all(isinstance(a, str) for a in agent_args):
        return json.dumps({"status": "error", "detail": "agent_args must be a list of strings"})

    launch_params: dict = {"agent_name": agent_name, "initial_prompt": prompt,
                           "agent_args": agent_args}
    for key in ("model", "reasoning_effort", "cwd"):
        val = params.get(key, kwargs.get(key))
        if val:
            launch_params[key] = val
    launched_raw = launch_session(launch_params)
    try:
        launched = json.loads(launched_raw)
    except Exception:
        return json.dumps({"status": "error",
                           "detail": f"launch_session returned non-JSON output: {launched_raw[:200]}"})
    if launched.get("status") != "ok":
        return launched_raw  # verbatim: carries workspace_id for orphan cleanup
    workspace_id = launched.get("workspace_id")
    session_id = launched.get("session_id")
    launch_mode = launched.get("launch_mode") or "herdr"

    out: dict = {"agent_name": agent_name, "session_id": session_id,
                 "workspace_id": workspace_id, "result": None,
                 "launch_mode": launch_mode}
    if launched.get("note"):
        out["launch_note"] = launched["note"]

    def _close_workspace() -> bool:
        if keep_workspace or not workspace_id:
            return False
        try:
            _herdr_result(["herdr", "workspace", "close", workspace_id], timeout=15.0)
            return True
        except Exception:
            return False

    if launch_mode == "api":
        # No herdr waiter exists in api mode: poll the session until it
        # stops being busy (time.idle set) or a pending form appears.
        # Status then flows through the same blocked/done handling below.
        deadline = time.time() + timeout_ms / 1000.0
        agent_status = "working"
        while time.time() < deadline:
            sess = _get_session(session_id) if session_id else None
            agent_status = _api_session_status(sess)
            if agent_status == "done":
                break
            if session_id:
                try:
                    pend = json.loads(list_pending_forms({"session_id": session_id})).get("forms") or []
                except Exception:
                    pend = []
                if pend:
                    agent_status = "blocked"
                    break
            time.sleep(2.0)
        else:
            agent_status = "timeout"
        out["agent_status"] = agent_status
        if agent_status == "timeout":
            out.update({"status": "timeout",
                        "detail": (f"session {session_id} did not reach done/blocked within "
                                   f"{timeout_ms} ms (api mode: no workspace to close; "
                                   "the session stays alive)"),
                        "workspace_closed": False})
            return json.dumps(out)
    else:
        wait_argv = ["herdr", "agent", "wait", agent_name,
                     "--until", "done", "--until", "blocked",
                     "--timeout", str(timeout_ms)]
        exit_code, wait_status = _oneshot_wait(wait_argv, timeout_ms / 1000.0 + 30.0)
        out["wait_exit_code"] = exit_code

        if wait_status == "timeout":
            out.update({"status": "timeout",
                        "detail": (f"agent {agent_name} did not reach done/blocked within "
                                   f"{timeout_ms} ms; workspace left open for inspection "
                                   f"(close manually with herdr workspace close {workspace_id})"),
                        "workspace_closed": False})
            return json.dumps(out)
        if wait_status.startswith("error"):
            out.update({"status": "error", "detail": wait_status,
                        "workspace_closed": _close_workspace()})
            return json.dumps(out)

        try:
            gr = _herdr_result(["herdr", "agent", "get", agent_name], timeout=10.0)
            gagent = gr.get("agent") if isinstance(gr.get("agent"), dict) else {}
            agent_status = gagent.get("agent_status")
        except Exception:
            agent_status = None
        out["agent_status"] = agent_status

    if agent_status == "blocked":
        pending: list = []
        if session_id:
            try:
                pending = json.loads(list_pending_forms({"session_id": session_id})).get("forms") or []
            except Exception:
                pending = []
        out.update({"status": "blocked",
                    "detail": ("agent is blocked (likely awaiting an ask-user form); "
                               "answer via answer_form or inspect the workspace"),
                    "pending_forms": pending,
                    "workspace_closed": _close_workspace()})
        return json.dumps(out)

    # done (or status unknown after a successful wait): extract the answer.
    if session_id:
        try:
            out["result"] = _last_assistant_text(session_id)
        except Exception as e:
            out["result_error"] = str(e)
    out.update({"status": "ok",
                "workspace_closed": _close_workspace()})
    if out["result"] is None and "result_error" not in out:
        out["note"] = ("no finished assistant text found in session messages; "
                       "the agent may still be producing output — inspect the "
                       "session or use herdr agent read")
    return json.dumps(out)


def delegate_new_session(params: dict | None = None, **kwargs) -> str:
    params = params or {}
    workflow_name = params.get("workflow_name") or kwargs.get("workflow_name")
    if not workflow_name:
        return json.dumps({"status": "error", "detail": "workflow_name is required"})
    workflow_prompt = params.get("workflow_prompt") or kwargs.get("workflow_prompt") or f"Run {workflow_name}"
    workflow_prompt = str(workflow_prompt).lstrip("/")
    new_agent_name = params.get("new_agent_name") or kwargs.get("new_agent_name")
    if not new_agent_name:
        suffix = str(int(time.time() * 1000))[-6:]
        base = _slugify(workflow_name)[:25]
        new_agent_name = f"{base}-{suffix}"[:32]
        if not _AGENT_NAME_RE.match(new_agent_name):
            new_agent_name = "wf-" + str(int(time.time() * 1000))[-6:]
    if not _AGENT_NAME_RE.match(new_agent_name):
        return json.dumps({"status": "error", "detail": "new_agent_name invalid"})
    # initial_prompt (NOT agent_args --prompt): passing --prompt through
    # `herdr agent start` breaks herdr's readiness gate (confirmed live
    # 2026-12-05); launch_session sends it via `herdr agent prompt` once the
    # TUI is interactive-ready.
    model = params.get("model") or kwargs.get("model")
    reasoning_effort = params.get("reasoning_effort") or kwargs.get("reasoning_effort")
    launch_params = {"agent_name": new_agent_name, "initial_prompt": workflow_prompt}
    if model:
        launch_params["model"] = model
    if reasoning_effort:
        launch_params["reasoning_effort"] = reasoning_effort
    try:
        return launch_session(launch_params)
    except Exception as e:
        return json.dumps({"status": "error", "detail": f"unexpected: {e}"})


def _watch_main(argv=None) -> int:
    """Entry point for the detached OpenCode wake waiter subprocess.

    ``python <plugin>/tools.py watch --session-id <id> --until done,blocked
    --timeout-ms <ms>`` — armed by watch_session (opencode mode); the
    waiter itself lives in plugin/watcher.py (SSE + API fallback,
    token-free). Exits 0 on an ``until`` match, 2 on timeout, 3 on error.
    Invoked by file path (not ``-m``) so it works from any cwd.
    """
    try:
        from . import watcher as _watcher
    except ImportError:
        import watcher as _watcher
    return _watcher.main(list(argv) if argv is not None else sys.argv[2:])


if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "watch":
    sys.exit(_watch_main())
