"""Tool handlers for hermes-opencode-bridge."""
import argparse
import json
import math
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

import httpx

try:
    from . import client as _client
    from . import config as _config
    from . import session_state as _session_state
except ImportError:
    import client as _client
    import config as _config
    import session_state as _session_state


# --- Identifier validation (WR-01) -----------------------------------------
# session_id/form_id are interpolated into REST paths; reject anything that
# is not a well-formed id (no `/`, `..`, whitespace, or query/fragment chars)
# before it can steer a request to an unintended local API endpoint.
#
# Public tool boundaries use the STRICT `ses_...` rule (OpenCode session ids).
# Internal helpers that touch server-returned ids / test fakes (e.g. "sess1")
# use the GENERIC safe-segment rule: it still blocks path steering (`/`, `..`,
# whitespace, `?`, `#`) without assuming the `ses_` prefix.
_SESSION_ID_RE = re.compile(r"^ses_[A-Za-z0-9_-]+$")
_GENERIC_ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")


def _validate_session_id(value) -> str | None:
    """Return an error detail if `value` is not a well-formed OpenCode session id."""
    if not isinstance(value, str) or not _SESSION_ID_RE.match(value):
        return (f"session_id {value!r} has invalid format "
                "(expected ses_<id>; a herdr workspace/tab/pane id is not one; "
                "pass a ses_... id or agent_name)")
    return None


def _validate_form_id(value) -> str | None:
    if not isinstance(value, str) or not _GENERIC_ID_RE.match(value):
        return f"form_id {value!r} has invalid format"
    return None


def _validate_generic_id(value, name: str = "id") -> str | None:
    """Generic safe-segment guard for internal ids (no path steering chars)."""
    if not isinstance(value, str) or not _GENERIC_ID_RE.match(value):
        return f"{name} {value!r} has invalid format"
    return None


# GATE-01 (10-06): a permission request id is interpolated into the reply URL
# path. Mirror the watcher's ^per pattern, tightened to a path-safe charset (no
# "/", "..", whitespace, query or fragment) so a bad id can never steer a
# GET/POST to an unintended endpoint (T-10-29).
_PERMISSION_ID_RE = re.compile(r"^per[A-Za-z0-9_-]*$")


def _validate_request_id(value) -> str | None:
    """Return an error detail if `value` is not a well-formed permission id."""
    if not isinstance(value, str) or not _PERMISSION_ID_RE.match(value):
        return f"request_id {value!r} has invalid format (expected per_<id>)"
    return None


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
    err = _validate_session_id(session_id)
    if err:
        return json.dumps({"status": "error", "detail": err})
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


# TGATE-03 payload-file escape hatch (plan 16-02, D-09): hard size cap so a
# runaway file cannot tie up the plugin.
_PAYLOAD_FILE_MAX_BYTES = 1_000_000


def _read_payload_file(raw_path, param_name: str) -> tuple[str | None, str | None]:
    """Validate + synchronously read a TGATE-03 payload file (D-09).

    Returns ``(content, None)`` on success or ``(None, error_detail)`` on any
    failure. Path discipline (T-16-04..T-16-06):

    - non-str / empty / NUL-containing path → structured error;
    - any ``..`` component is rejected BEFORE filesystem access (traversal);
    - symlinks are rejected in ANY path component (no redirect following —
      WR-01: an intermediate symlinked directory does not redirect the read);
    - the path must resolve (strictly) to an existing regular file;
    - open-before-validate ordering (S-16-B): the file is opened FIRST (one
      O_NOFOLLOW fd); the per-component symlink walk, the strict resolve and
      an fd↔path inode identity check all run AFTER the open, so validation
      and read share ONE fd — no intermediate-swap window between check and
      read (any swap fails CLOSED as a structured error);
    - size is capped at ``_PAYLOAD_FILE_MAX_BYTES`` (checked via fstat on the
      open fd + a bounded read — WR-02: no stat→read TOCTOU window);
    - content must decode as strict UTF-8 and is returned VERBATIM (no strip).

    Error details name ``param_name`` but never dump file content.
    """
    if not isinstance(raw_path, str) or not raw_path.strip() or "\x00" in raw_path:
        return None, f"{param_name} must be a non-empty string path"
    path = Path(raw_path)
    if ".." in path.parts:
        return None, f"{param_name}: path traversal ('..' component) is not allowed"
    try:
        expanded = path.expanduser()
        # S-16-B: open FIRST, validate AFTER — the read is fd-bound and there
        # is no window between validation and read. O_NOFOLLOW pins the final
        # component; an intermediate swap AFTER the open cannot re-point the
        # fd, and the post-open walk + identity check below fail CLOSED on any
        # swap that would redirect the read (the pre-fix order walked/resolved
        # before the re-traversing open, leaving an intermediate-swap window).
        fd = os.open(expanded, os.O_RDONLY | os.O_NOFOLLOW)
    except OSError as e:
        return None, f"{param_name}: file not found or unreadable ({raw_path}): {e}"
    try:
        # WR-01 (re-run post-open): reject symlinked components ANYWHERE in the
        # chain — ``resolve(strict=True)`` follows intermediate symlinks by
        # design, so the walk runs on the literal (unresolved) path. An
        # intermediate swapped to a symlink after the open is caught here and
        # never followed.
        for component in (expanded, *expanded.parents):
            if component.is_symlink():
                return None, f"{param_name}: symlinks are not allowed ({raw_path})"
        resolved = expanded.resolve(strict=True)
        if not resolved.is_file():
            return None, (f"{param_name}: payload source must be a regular "
                          f"file ({raw_path})")
        # S-16-B identity check: the opened fd must still be the file the
        # (symlink-free) path denotes NOW. Any intermediate swap between the
        # open and here redirects resolve() elsewhere and the inode comparison
        # fails closed — validation and read share ONE fd.
        fd_stat = os.fstat(fd)
        path_stat = os.stat(resolved)
        if (fd_stat.st_dev, fd_stat.st_ino) != (path_stat.st_dev, path_stat.st_ino):
            return None, (f"{param_name}: path changed during validation "
                          f"(symlink swap rejected) ({raw_path})")
        # WR-02: size via fstat on the open fd + the bounded read below close
        # the stat→read cap race — a file that grows after the size check is
        # rejected, never read unbounded into memory.
        size = fd_stat.st_size
        if size > _PAYLOAD_FILE_MAX_BYTES:
            return None, (f"{param_name}: payload file exceeds the "
                          f"{_PAYLOAD_FILE_MAX_BYTES}-byte limit")
        # Bounded read: at most cap+1 bytes. Overflow is rejected, so the
        # cap holds even if the file grew between fstat and read.
        limit = _PAYLOAD_FILE_MAX_BYTES + 1
        chunks = []
        remaining = limit
        while remaining > 0:
            chunk = os.read(fd, remaining)
            if not chunk:
                break
            chunks.append(chunk)
            remaining -= len(chunk)
        data = b"".join(chunks)
    except OSError as e:
        return None, f"{param_name}: file not found or unreadable ({raw_path}): {e}"
    finally:
        os.close(fd)
    if len(data) > _PAYLOAD_FILE_MAX_BYTES:
        return None, (f"{param_name}: payload file exceeds the "
                      f"{_PAYLOAD_FILE_MAX_BYTES}-byte limit")
    try:
        return data.decode("utf-8"), None
    except UnicodeDecodeError:
        return None, f"{param_name}: file is not valid UTF-8"


def answer_form(params: dict | None = None, **kwargs) -> str:
    params = params or {}
    session_id = params.get("session_id") or kwargs.get("session_id")
    form_id = params.get("form_id") or kwargs.get("form_id")
    answers = params.get("answers") if "answers" in params else kwargs.get("answers")
    escalate = params.get("escalate", kwargs.get("escalate", False))
    recommendation = params.get("recommendation") or kwargs.get("recommendation") or ""
    reason = params.get("reason") or kwargs.get("reason") or ""
    if not session_id or not form_id:
        return json.dumps({"status": "error", "detail": "session_id and form_id are required",
                           **_answer_guidance("error")})
    err = _validate_session_id(session_id) or _validate_form_id(form_id)
    if err:
        return json.dumps({"status": "error", "detail": err,
                           **_answer_guidance("error")})
    answers_file = params.get("answers_file") if "answers_file" in params else kwargs.get("answers_file")
    if not escalate and not answers and answers_file is not None:
        # TGATE-03 escape hatch (D-07/D-08/D-09): explicit non-empty answers
        # win; otherwise read the file synchronously BEFORE any HTTP call.
        # Errors are structured (guidance tail preserved) — never a silent
        # escalate, never a POST (T-16-04..T-16-06).
        content, ferr = _read_payload_file(answers_file, "answers_file")
        if ferr is not None:
            return json.dumps({"status": "error", "detail": ferr,
                               **_answer_guidance("error")})
        try:
            parsed = json.loads(content)
        except ValueError:
            return json.dumps({"status": "error",
                               "detail": "answers_file content is not valid JSON",
                               **_answer_guidance("error")})
        if not isinstance(parsed, dict) or not parsed:
            return json.dumps({"status": "error",
                               "detail": "answers_file must contain a non-empty JSON object",
                               **_answer_guidance("error")})
        answers = parsed
    if escalate or not answers:
        return json.dumps({
            "status": "escalate",
            "session_id": session_id,
            "form_id": form_id,
            "recommendation": recommendation,
            "reason": reason or "low confidence — orchestrator must decide",
            **_answer_guidance("escalate"),
        })
    try:
        with _client.build_client() as c:
            resp = c.post(f"/session/{session_id}/form/{form_id}/reply", json={"answer": answers})
            resp.raise_for_status()
            return json.dumps({"status": "ok", "session_id": session_id, "form_id": form_id,
                               "replied": True, **_answer_guidance("ok")})
    except httpx.HTTPStatusError as e:
        detail = ""
        try:
            detail = e.response.text[:200]
        except Exception:
            detail = str(e)
        return json.dumps({"status": "error", "detail": f"rejected: {detail}",
                           "http_status": e.response.status_code,
                           **_answer_guidance("error")})
    except httpx.HTTPError as e:
        return json.dumps({"status": "error", "detail": str(e),
                           **_answer_guidance("error")})
    except Exception as e:
        return json.dumps({"status": "error", "detail": f"unexpected: {e}",
                           **_answer_guidance("error")})


def subscribe_events(params: dict | None = None, **kwargs) -> str:
    params = params or {}
    session_id = params.get("session_id") or kwargs.get("session_id")
    if not session_id:
        return json.dumps({"status": "error", "detail": "session_id is required"})
    err = _validate_session_id(session_id)
    if err:
        return json.dumps({"status": "error", "detail": err})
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
    query = None
    if event_types:
        if not isinstance(event_types, list) or not all(isinstance(t, str) for t in event_types):
            return json.dumps({"status": "error",
                               "detail": "event_types must be a list of strings"})
        # Repeated params, NEVER comma-joined: OpenCode v2.4.5 rejects a
        # comma-joined types value with HTTP 400 (09-RESEARCH.md Pitfall 7 /
        # Live-Enum #3-#4). httpx serialises the two-tuple list as repeated
        # ?types=<t>&types=<t> pairs; no single value can smuggle a filter
        # list (T-9-09).
        query = [("types", t) for t in event_types]

    events = []
    try:
        with _client.build_client() as c:
            # Finite read timeout (WR-02): a silent-but-open stream must not
            # hang past max_wait — the read times out and we return what we
            # collected (possibly nothing) instead of blocking forever.
            with c.stream("GET", "/event", params=query,
                          timeout=httpx.Timeout(connect=5.0, read=max_wait,
                                                write=5.0, pool=5.0)) as resp:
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
# blocked"). Possible values per `herdr agent wait --help`: idle, working,
# blocked, done, unknown. `stale` (WAKE-11 / 10-05) is OpenCode-mode ONLY — the
# herdr `agent wait` vocabulary has no liveness status, so watch_session rejects
# it in herdr mode before any probe (deterministic, no herdr needed on host).
_WATCH_STATUSES = ("idle", "working", "blocked", "done", "unknown", "stale")
_WATCH_DEFAULT_STATUSES = ["done", "blocked"]

# Issue #17 — silent status-poll watchdog parameters (opencode mode only).
# Defaults and clamps mirror watcher.py's POLL_* constants; the validation
# lives HERE so a bad value is rejected with a plugin-authored error before
# any argv or client work (WR-01 discipline, same shape as stale_after_ms).
_POLL_BASE_DEFAULT = 15.0
_POLL_JITTER_DEFAULT = 15.0
_POLL_STAGNATION_DEFAULT = 1800000
_POLL_BASE_MIN_S = 0.05
_POLL_BASE_MAX_S = 3600.0
_POLL_JITTER_MIN_S = 0.0
_POLL_JITTER_MAX_S = 3600.0
_POLL_STAGNATION_MIN_MS = 1000
_POLL_STAGNATION_MAX_MS = 86400000
_POLL_NOTE = ("poll mode: GET-only status watchdog — no LLM call, zero POSTs, "
              "nothing auto-answered (AF-7)")


def _validate_poll_params(params, kwargs):
    """Validate the issue #17 poll params → ``(values, error_detail)``.

    ``values`` is ``(poll, poll_base_s, poll_jitter_s, poll_stagnation_ms)``.
    A bool, non-numeric, non-finite, or out-of-range value is rejected with a
    plugin-authored detail naming the field; the caller returns status error
    with NO argv and NO client work (WR-01 discipline). Defaults: poll OFF,
    base 15.0 s, jitter 15.0 s, stagnation 1800000 ms.
    """
    poll = bool(params.get("poll", kwargs.get("poll", False)))
    raw_base = params.get("poll_base_s", kwargs.get("poll_base_s"))
    raw_jitter = params.get("poll_jitter_s", kwargs.get("poll_jitter_s"))
    raw_stag = params.get("poll_stagnation_ms", kwargs.get("poll_stagnation_ms"))
    if raw_base is None:
        raw_base = _POLL_BASE_DEFAULT
    if raw_jitter is None:
        raw_jitter = _POLL_JITTER_DEFAULT
    if raw_stag is None:
        raw_stag = _POLL_STAGNATION_DEFAULT

    def _num(value):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return None
        try:
            value = float(value)
        except (TypeError, ValueError):
            return None
        if not math.isfinite(value):
            return None
        return value

    base = _num(raw_base)
    if base is None or base < _POLL_BASE_MIN_S or base > _POLL_BASE_MAX_S:
        return None, (f"poll_base_s must be a finite number between "
                      f"{_POLL_BASE_MIN_S} and {_POLL_BASE_MAX_S}")
    jitter = _num(raw_jitter)
    if jitter is None or jitter < _POLL_JITTER_MIN_S or jitter > _POLL_JITTER_MAX_S:
        return None, (f"poll_jitter_s must be a finite number between "
                      f"{_POLL_JITTER_MIN_S} and {_POLL_JITTER_MAX_S}")
    stag = _num(raw_stag)
    if (stag is None or stag < _POLL_STAGNATION_MIN_MS
            or stag > _POLL_STAGNATION_MAX_MS):
        return None, (f"poll_stagnation_ms must be an integer between "
                      f"{_POLL_STAGNATION_MIN_MS} and {_POLL_STAGNATION_MAX_MS}")
    return (poll, base, jitter, int(stag)), None

# WAKE-04 armed-return guidance (D-03): plugin-authored constants ONLY —
# server-derived text is never interpolated into rearm/next_action (T-9-08).
# The wake payload's own rearm is authoritative (it overrides this hint):
# drop means do NOT re-arm; re-arm-fresh means answer the pending form
# first (list_pending_forms -> answer_form), then arm a fresh watch.
_ARMED_REARM_DEFAULT = "re-arm-fresh"
_ARMED_REARM_LOOP = "drop"
_NEXT_ACTION_ARMED_DEFAULT = (
    "Watch armed: it will wake once on a match. When it fires, obey the wake "
    "payload's rearm — 'drop' means the session is finished or the watch "
    "expired and the watcher must not be re-armed; 're-arm-fresh' means "
    "answer the pending form first (list_pending_forms, then answer_form) "
    "and only then arm a fresh watch."
)
_NEXT_ACTION_ARMED_LOOP = (
    "Watch armed in loop mode: it ends the whole blocked-to-done arc with "
    "one wake at done, so no re-arm is expected. On a mid-arc expiry "
    "inspect the session and decide explicitly before arming anything."
)

# WAKE-04 answer_form guidance (D-03): every answer_form return carries the
# rearm/next_action pair, so the orchestrator is told what to do next without
# parsing status text (T-9-08). Plugin-authored constants only. AF-7: the
# escalate guidance must never invite answering on the user's behalf, nor a
# re-arm while the form is still pending (it would wake immediately blocked).
_ANSWER_GUIDANCE = {
    "ok": ("re-arm-fresh",
          "Form answered. Re-arm with a fresh watch_session to catch done, "
          "or read the result via list_sessions if the agent already finished."),
    "escalate": ("drop",
                 "Escalated to the user: do not auto-answer (AF-7) and do not "
                 "re-arm until the user decides — re-arming a still-pending "
                 "form wakes immediately on blocked."),
    "error": ("drop",
              "The reply was not accepted. Inspect the form and the session, "
              "then decide explicitly before arming a fresh watch."),
}


def _answer_guidance(kind):
    """The (rearm, next_action) pair for an answer_form return (WAKE-04)."""
    rearm, next_action = _ANSWER_GUIDANCE[kind]
    return {"rearm": rearm, "next_action": next_action}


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
    # Lookup failures are surfaced, not swallowed (WR-03): a connectivity/
    # auth failure must not masquerade as "session not found".
    lookup_errors = []
    try:
        listed = json.loads(list_sessions())
    except Exception as e:
        listed = {}
        lookup_errors.append(f"opencode list_sessions failed: {e}")
    if listed.get("status") == "error":
        lookup_errors.append(f"opencode list_sessions error: {listed.get('detail')}")
    if listed.get("status") == "ok":
        for s in listed.get("sessions") or []:
            if isinstance(s, dict) and (s.get("agent") == agent_name or s.get("id") == agent_name):
                return s.get("id") or session_id, agent_name, None
    # Last resort: herdr agent list (legacy/manual agents). Only reached when
    # the OpenCode list does not know the label.
    try:
        agents = _herdr_result(["herdr", "agent", "list"], timeout=10.0)
    except Exception as e:
        agents = {}
        lookup_errors.append(f"herdr agent list failed: {e}")
    for ag in agents.get("agents") or []:
        if isinstance(ag, dict) and ag.get("name") == agent_name:
            return _session_id_from_agent(ag) or session_id, agent_name, None
    if lookup_errors:
        return None, agent_name, (
            f"could not resolve agent_name {agent_name!r} "
            f"({' ; '.join(lookup_errors)}); pass session_id directly")
    return session_id, agent_name, None


def watch_session(params: dict | None = None, **kwargs) -> str:
    """Arm a wake waiter on an OpenCode session (default) or herdr agent.

    ``launch_session`` is fire-and-forget: it registers no wake hook, so
    Hermes (the orchestrator) is NOT woken automatically when the agent
    reaches ``done`` or ``blocked`` (pending form/question). Pair
    ``launch_session`` with this tool:

    1. ``launch_session(...)`` → ``{agent_name, session_id}``
    2. ``watch_session({session_id})`` → ``{handle, command, watch_mode,
       wake_requires, rearm, next_action}`` — no process is spawned here,
       ``pid`` is None. The armed return carries the re-arm guidance
       (``rearm`` + ``next_action``); the wake payload's own ``rearm`` is
       authoritative: ``drop`` means do NOT re-arm.
    3. Run ``command`` as a background process with notify-on-complete (the
       Hermes gateway mechanism) → Hermes wakes when the waiter exits.
    4. On a ``blocked`` wake the agent is usually waiting on an ask-user
       form: ``list_pending_forms({session_id})`` → ``answer_form(...)``,
       then re-arm this watch. On a ``done`` wake, read the outcome via
       ``list_sessions`` / the session messages — or use
       ``oneshot_session`` when the answer is wanted in one tool call.

    OpenCode-native by default and token-free while waiting: the gateway
    runs the returned ``command`` (``python <plugin>/tools.py watch``,
    plugin/watcher.py) as a background terminal with notify-on-complete; it
    consumes the OpenCode SSE stream (``GET /event``, filtered to the
    session) and only falls back to API polling if the stream drops — zero
    LLM tokens either way; the LLM runs only at the wake. herdr is a *launch* workaround
    (OpenCode #6573 shell-tool freeze); the watcher does not depend on it.
    Pass ``watch_mode="herdr"`` for the legacy ``herdr agent wait`` waiter
    (requires an agent_name; herdr only). There is no cancel tool — the
    waiter self-terminates on an ``until`` match, timeout, or error.

    ``loop_through_blocked=True`` (per-call opt-in, default OFF — D-02) arms
    the bounded-loop arc (WAKE-05): a blocked match is a waypoint, not a wake;
    the watcher waits for form resolution (in-stream events, API form poll as
    fallback) and exits 0 exactly once at done — one wake for the whole arc,
    never at blocked. ``timeout_ms`` is then the total lifetime of the whole
    blocked->done arc (D-05); a mid-arc expiry exits 2 with the arc state and
    ``rearm: "drop"`` (D-06) — inspect the state before deciding, never
    auto-rearm. OpenCode mode only — herdr rejects the flag (exact detail).

    ``tree=True`` (per-call opt-in, default OFF — WAKE-10) widens the watch to
    the session's parentID descendant closure, resolved from ONE ``GET
    /session`` scan at arm time (there is no children route): a sub-agent's
    done/blocked event wakes THIS watch exactly once while the payload's
    ``session_id`` stays the root, and the wake carries an additive ``tree``
    coverage object (``root``/``resolved``/``coverage``/``fired_session_id``)
    on every exit. ``coverage`` is ``"full"`` when the last scan parsed and
    ``"degraded"`` when it failed — never a silent empty tree. A ``session
    .created`` event re-resolves the descendant set in place. OpenCode mode
    only — herdr rejects the flag (exact detail).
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

    # WAKE-11 / D-07 (10-05): stale_after_ms is the liveness threshold (ms) used
    # only when `stale` is in `until`. Parse + validate FIRST (before the
    # loop-mode done guarantee and any argv/client work): a bool, a non-int, or
    # a value outside 1000..86400000 is rejected with status error naming the
    # field and NO argv and NO client (WR-01). None -> the 1800000 (30 min) default.
    raw_stale = params.get("stale_after_ms", kwargs.get("stale_after_ms"))
    if raw_stale is None:
        stale_after_ms = 1800000
    elif (isinstance(raw_stale, int) and not isinstance(raw_stale, bool)
          and 1000 <= raw_stale <= 86400000):
        stale_after_ms = raw_stale
    else:
        return json.dumps({"status": "error",
                           "detail": "stale_after_ms must be an integer between 1000 and 86400000"})

    # WAKE-05 / D-02: loop_through_blocked is a PER-CALL opt-in (default OFF) —
    # no persistent config, no module-level state; each watch carries its own
    # decision. Loop mode always ends at done: guarantee done in until.
    loop_through_blocked = bool(params.get("loop_through_blocked",
                                           kwargs.get("loop_through_blocked", False)))
    if loop_through_blocked and "done" not in until:
        until = until + ["done"]

    # WAKE-10 / D-02: tree mode is a PER-CALL opt-in (default OFF) — no
    # persistent config, no module-level state. It widens the membership set
    # to the root's parentID descendant closure; the wake contract is
    # unchanged and an additive `tree` coverage object rides on every exit.
    tree = bool(params.get("tree", kwargs.get("tree", False)))

    try:
        timeout_ms = int(params.get("timeout_ms", kwargs.get("timeout_ms", 1800000)) or 1800000)
        timeout_ms = max(1000, min(86400000, timeout_ms))
    except Exception:
        timeout_ms = 1800000

    # Issue #17: poll mode is a PER-CALL opt-in (default OFF). Validate the
    # per-watch poll parameters BEFORE any branch/probe so a rejected value
    # is a deterministic plugin-authored error with NO argv and NO client
    # work (WR-01 discipline, same shape as stale_after_ms above).
    poll_vals, poll_err = _validate_poll_params(params, kwargs)
    if poll_err:
        return json.dumps({"status": "error", "detail": poll_err})
    poll, poll_base_s, poll_jitter_s, poll_stagnation_ms = poll_vals

    # Issue #17: tree and loop_through_blocked are SSE-only modes — the poll
    # watchdog has no tree closure and no blocked->done arc. Reject both as
    # deterministic plugin-authored errors BEFORE any probe (same WR-01
    # discipline as the stale/loop rejections in the herdr branch below).
    if poll:
        if tree:
            return json.dumps({"status": "error",
                               "detail": "tree is not supported in poll mode"})
        if loop_through_blocked:
            return json.dumps({"status": "error",
                               "detail": "loop_through_blocked is not supported in poll mode"})

    if watch_mode == "herdr":
        # Issue #17: the poll watchdog is OpenCode-native (it reads the
        # OpenCode session list, pending forms/permissions) — reject the
        # flag as the FIRST statement of the herdr branch, before the
        # agent_name/PATH/reachability probes, so the rejection is
        # deterministic and unit-testable on a host with no herdr (W-1).
        if poll:
            return json.dumps({"status": "error",
                               "detail": "poll is only supported in watch_mode='opencode'"})
        # WAKE-11 (10-05): `stale` is an OpenCode-native liveness signal (the
        # watcher polls GET /session time.updated age); the herdr `agent wait`
        # vocabulary has no such status. Reject as the FIRST statement of the
        # herdr branch — before the loop-mode rejection and the agent_name/PATH
        # probes — so the rejection is deterministic and unit-testable with no
        # herdr on the host (W-1).
        if "stale" in until:
            return json.dumps({"status": "error",
                               "detail": "until 'stale' is only supported in watch_mode='opencode'"})
        # WAKE-05: the loop arc is OpenCode-native (resolution events + form
        # poll). Reject the flag as the FIRST statement of the herdr branch —
        # before the agent_name/PATH/reachability probes — so the rejection is
        # deterministic and unit-testable on a host with no herdr (W-1).
        if loop_through_blocked:
            return json.dumps({"status": "error",
                               "detail": "loop_through_blocked is only supported in watch_mode='opencode'"})
        # D-01: watch_id is a registry key for the OpenCode-native watcher
        # only — reject a supplied id before building any herdr command
        # (deterministic; unit-testable without herdr on the host, W-1).
        if params.get("watch_id", kwargs.get("watch_id")):
            return json.dumps({"status": "error",
                               "detail": "watch_id is supported in watch_mode 'opencode' only"})
        # WAKE-10: the tree closure is resolved from the OpenCode session list
        # (GET /session) — herdr `agent wait` has no such mechanism. Reject as
        # part of the same deterministic first-statements block, before any
        # agent_name/PATH/reachability probe (W-1).
        if tree:
            return json.dumps({"status": "error",
                               "detail": "tree is only supported in watch_mode='opencode'"})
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
            # WAKE-04 armed guidance (herdr mode has no loop): the wake
            # payload's rearm is authoritative; next_action names both
            # outcomes (drop = do not re-arm; re-arm-fresh = answer the
            # pending form first, then re-arm).
            "rearm": _ARMED_REARM_DEFAULT,
            "next_action": _NEXT_ACTION_ARMED_DEFAULT,
            "handle": f"wait-{proc.pid}",
            "watch_id": None,
            "pid": proc.pid,
            "command": argv,
            "note": ("background waiter armed (token-free while waiting); pair with "
                     "notify-on-complete so the gateway wakes Hermes when it exits "
                     "(done/blocked, timeout, or error)"),
        })
    else:
        explicit_session_id = session_id if (session_id and not agent_name) else None
        if session_id:
            err = _validate_session_id(session_id)
            if err:
                return json.dumps({"status": "error", "detail": err})
        resolved_id, agent_name_out, err = _watch_resolve_session_id(agent_name, session_id)
        if err:
            return json.dumps({"status": "error", "detail": err})
        if not resolved_id:
            return json.dumps({"status": "error",
                               "detail": (f"no OpenCode session found for agent_name "
                                          f"{agent_name!r} (pass session_id, or watch_mode='herdr')")})
        session_id, agent_name = resolved_id, agent_name_out
        # IN-05: best-effort existence precheck only for an explicit
        # user-supplied session_id (not resolved via agent_name lookup).
        # 404 => clear error, don't arm. Transient/inconclusive => arm anyway
        # (fail-open); the watcher fails fast on an unknown session.
        if explicit_session_id:
            probe = _probe_session_exists(explicit_session_id)
            if probe == "not_found":
                return json.dumps({"status": "error",
                                   "detail": f"session {explicit_session_id!r} not found (not arming watcher)"})
        # D-01 registry key (WAKE-07): absent/empty → watch-<session_id>; a
        # supplied id is validated with the module-local generic guard before
        # it is ever interpolated into argv or a registry filename (WR-01).
        watch_id = params.get("watch_id", kwargs.get("watch_id"))
        if not watch_id:
            watch_id = f"watch-{session_id}"
        else:
            watch_id_err = _validate_generic_id(watch_id, "watch_id")
            if watch_id_err:
                return json.dumps({"status": "error", "detail": watch_id_err})
        # Run the waiter by FILE PATH, not `-m tools`: the armed command must
        # work from any cwd (the gateway runs it outside the plugin dir),
        # where `tools` is not importable. Executing tools.py directly puts
        # the plugin dir on sys.path[0] so `import watcher` resolves.
        # Flag order is contractual: --tree sits between --watch-id and
        # --until so a reader can see the arm's mode before its conditions.
        argv = [sys.executable, str(Path(__file__).resolve()), "watch",
                "--session-id", session_id,
                "--watch-id", watch_id]
        # Issue #17: the poll flags sit AFTER --watch-id and BEFORE --until
        # (contractual flag order — the arm's mode is visible before its
        # conditions), and ride ONLY when poll mode is on, so every non-poll
        # arm keeps its previous argv byte-for-byte.
        if poll:
            argv += ["--poll",
                     "--poll-base-s", str(poll_base_s),
                     "--poll-jitter-s", str(poll_jitter_s),
                     "--poll-stagnation-ms", str(poll_stagnation_ms)]
        if tree:
            argv.append("--tree")
        argv += ["--until", ",".join(until),
                 "--timeout-ms", str(timeout_ms)]
        # WAKE-11 (10-05): --stale-after-ms rides ONLY when `stale` is in until,
        # so every non-stale arm keeps its previous argv byte-for-byte.
        if "stale" in until:
            argv += ["--stale-after-ms", str(stale_after_ms)]
        if loop_through_blocked:
            argv.append("--loop-through-blocked")
        # AF-4 / Pitfall 3: opencode mode spawns NOTHING here — the gateway
        # background terminal running `command` is the single wake-capable
        # runtime (a duplicate detached waiter caused a production incident
        # on 2026-12-06).
        return json.dumps({
            "status": "armed",
            "agent_name": agent_name,
            "session_id": session_id,
            "watch_mode": watch_mode,
            "until": until,
            "timeout_ms": timeout_ms,
            # WAKE-04 armed guidance: loop mode ends the whole arc with one
            # wake (drop); the default arm wakes once on a match and the wake
            # payload's rearm is authoritative (next_action names both).
            "rearm": _ARMED_REARM_LOOP if loop_through_blocked else _ARMED_REARM_DEFAULT,
            "next_action": (_NEXT_ACTION_ARMED_LOOP if loop_through_blocked
                            else _NEXT_ACTION_ARMED_DEFAULT),
            "loop_through_blocked": loop_through_blocked,
            "tree": tree,
            # WAKE-11 (10-05) additive echo: the threaded liveness threshold when
            # `stale` is in until, otherwise None so a non-stale arm's contract
            # stays byte-identical (handle/pid/wake_requires unchanged).
            "stale_after_ms": stale_after_ms if "stale" in until else None,
            "watch_id": watch_id,
            "handle": f"watch-{session_id}",
            "pid": None,
            "command": argv,
            "wake_requires": "terminal(background=true, notify_on_complete=true)",
            "note": ("background waiter armed (token-free while waiting); pair with "
                     "notify-on-complete so the gateway wakes Hermes when it exits "
                     "(done/blocked, timeout, or error)"),
            # Issue #17 additive echo: the poll keys ride ONLY on a poll arm
            # (a non-poll arm's armed JSON keeps its exact previous key set —
            # strictly additive contract, same discipline as stale_after_ms).
            **({"poll": True, "poll_base_s": poll_base_s,
                "poll_jitter_s": poll_jitter_s,
                "poll_stagnation_ms": poll_stagnation_ms,
                "note": _POLL_NOTE} if poll else {}),
        })


# Plugin-authored guidance constant for cancel_watch (T-9-02 style: plugin-owned
# text only, never server-provided). A cancelled wake is a labeled non-event.
_CANCEL_WATCH_NOTE = ("Cancelled watch: the waiter exits as a labeled non-event "
                      "(status 'cancelled', rearm 'drop') — no done wake. "
                      "Re-arm only if a wait is still needed.")


def cancel_watch(params: dict | None = None, **kwargs) -> str:
    """Cancel a watch waiter: mark `cancelled` FIRST, then probe-then-SIGTERM.

    WAKE-07/08 (D-08): the registry mark is synchronous and lands BEFORE any
    signal, so a live waiter observes `cancelled` at its next displacement
    check and exits 2 as a labeled non-event instead of a misleading wake.
    The pid is only signalled after the os.kill(pid, 0) liveness probe
    succeeds — a recycled pid must never receive a signal (prohibition).
    Never raises to the caller.
    """
    params = params or {}
    watch_id = params.get("watch_id") or kwargs.get("watch_id")
    if not watch_id:
        return json.dumps({"status": "error", "detail": "watch_id is required"})
    err = _validate_generic_id(watch_id, "watch_id")
    if err:
        return json.dumps({"status": "error", "detail": err})
    try:
        from . import watcher as _watcher
    except ImportError:
        import watcher as _watcher
    try:
        registry = _watcher.read_registry()
        entry = registry.get(watch_id)
        if not isinstance(entry, dict):
            return json.dumps({"status": "not_found", "watch_id": watch_id,
                               "cancelled": False})
        pid = entry.get("pid")
        already = entry.get("status") == "cancelled"
        # Mark synchronously FIRST (before any signal): the displaced/cancelled
        # waiter must observe `cancelled` on its next displacement check.
        # update_registry_entry merges WITHOUT touching generation (D-01).
        _watcher.update_registry_entry(watch_id, {
            "status": "cancelled",
            "cancelled_at": int(time.time() * 1000),
            "cancelled_by": "cancel_watch",
        })
        # Probe BEFORE signalling: never signal a pid that is not alive
        # (recycled-pid prohibition, RESEARCH Pitfall 8).
        alive = _watcher.pid_alive(pid)
        signalled = False
        if alive and not already:
            try:
                os.kill(pid, signal.SIGTERM)
                signalled = True
            except (ProcessLookupError, PermissionError, OSError):
                signalled = False
        return json.dumps({
            "status": "cancelled",
            "watch_id": watch_id,
            "pid": pid,
            "alive": alive,
            "signalled": signalled,
            "already_cancelled": already,
            "note": _CANCEL_WATCH_NOTE,
        })
    except Exception as e:
        return json.dumps({"status": "error", "detail": f"unexpected: {e}"})


def list_watches(params: dict | None = None, **kwargs) -> str:
    """List registered watch waiters with a per-entry liveness probe (WAKE-08).

    Registry-backed (no HTTP): every entry gains `alive` via the non-delivering
    os.kill(pid, 0) probe — dead pids are reported, never hidden (Pitfall 8).
    A corrupt or empty registry reads as count 0, never as an error. Never
    raises to the caller.
    """
    try:
        from . import watcher as _watcher
    except ImportError:
        import watcher as _watcher
    try:
        registry = _watcher.read_registry()
        items = []
        for wid, entry in registry.items():
            if not isinstance(entry, dict):
                continue  # corrupt entry: skip, never raise
            items.append({"watch_id": wid, **entry,
                          "alive": _watcher.pid_alive(entry.get("pid"))})
        return json.dumps({"status": "ok", "count": len(items),
                           "watches": items, "empty": len(items) == 0})
    except httpx.HTTPError as e:
        return json.dumps({"status": "error", "detail": str(e)})
    except Exception as e:
        return json.dumps({"status": "error", "detail": f"unexpected: {e}"})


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
    """GET /session/{id} → session dict (``data`` unwrapped), or None.

    Uses the GENERIC safe-segment guard (not strict ``ses_``): this is an
    internal helper that may see server-returned ids and test fakes; the
    guard still blocks path steering before URL interpolation. Returns None
    on invalid input (fail-safe, existing contract).
    """
    if _validate_generic_id(session_id, "session_id"):
        return None
    try:
        with _client.build_client() as c:
            resp = c.get(f"/session/{session_id}")
            resp.raise_for_status()
            payload = resp.json()
            sess = payload.get("data", payload) if isinstance(payload, dict) else payload
            return sess if isinstance(sess, dict) else None
    except Exception:
        return None


def _probe_session_exists(session_id: str) -> str:
    """Best-effort existence probe for a user-supplied session id.

    Returns one of: ``"exists"``, ``"not_found"``, ``"inconclusive"``.
    - 404 => not_found (definitive; do not arm a watcher).
    - any other HTTP error / connectivity / timeout / invalid payload => inconclusive
      (fail-open so transient issues don't block arming; the watcher itself
      fails fast on a truly unknown session).
    Uses the strict public validator before touching the network/URL.
    """
    err = _validate_session_id(session_id)
    if err:
        # Caller should have validated already; treat as inconclusive to avoid
        # masking the public validator's message path.
        return "inconclusive"
    try:
        with _client.build_client() as c:
            resp = c.get(f"/session/{session_id}")
    except Exception:
        return "inconclusive"
    if resp.status_code == 404:
        return "not_found"
    if resp.status_code >= 400:
        return "inconclusive"
    try:
        payload = resp.json()
    except Exception:
        return "inconclusive"
    sess = payload.get("data", payload) if isinstance(payload, dict) else payload
    return "exists" if isinstance(sess, dict) else "inconclusive"


def _api_session_status(session: dict | None) -> str:
    """Map an api-mode session payload to done|working|unknown.

    Done = the WAKE-13 strict rule (13-SPEC.md W13-1, delegated to the
    single session_state predicate — D-01, never re-implemented here):
    ``time.idle`` strictly greater than ``time.busy``. Equal timestamps, a
    stale pre-re-prompt idle (issue #5 comment 4517), and a never-ran
    session (verified live 2026-12-06: neither timestamp) are never done.
    ``blocked`` is never returned here: the ``oneshot_session`` api-mode
    poll loop queries pending ask-user forms separately and assigns it —
    that mapping is the caller's responsibility. ``outcome`` is
    informational only (OQ2 permissive reading: it corroborates but never
    gates).
    """
    if not isinstance(session, dict):
        return "unknown"
    if _session_state.is_terminal(session):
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


# ---------------------------------------------------------------------------
# Bridge workspace topology (herdr mode): ONE shared workspace holds every
# launched agent as a named tab; the workspace itself is never closed.
# ---------------------------------------------------------------------------


def _bridge_workspace_id() -> str | None:
    """Id of the shared bridge workspace (exact label match), or None."""
    try:
        listed = _herdr_result(["herdr", "workspace", "list"], timeout=10.0)
    except Exception:
        return None
    label = _config.resolve_bridge_workspace_label()
    for ws in listed.get("workspaces") or []:
        if isinstance(ws, dict) and ws.get("label") == label:
            return ws.get("workspace_id")
    return None


def _ensure_bridge_workspace() -> str | None:
    """Return the shared bridge workspace id, creating it on first use.

    Serialised with a short file lock so two parallel launches cannot both
    create it; after taking the lock we re-read the list (double-checked)
    and only create when still absent.
    """
    import fcntl

    ws_id = _bridge_workspace_id()
    if ws_id:
        return ws_id
    label = _config.resolve_bridge_workspace_label()
    lock_path = Path.home() / ".local" / "state" / "hermes-opencode-bridge.lock"
    try:
        lock_path.parent.mkdir(parents=True, exist_ok=True)
        lock_fd = open(lock_path, "a+")
    except OSError:
        lock_fd = None
    try:
        if lock_fd is not None:
            fcntl.flock(lock_fd, fcntl.LOCK_EX)
        ws_id = _bridge_workspace_id()  # re-check under the lock
        if ws_id:
            return ws_id
        result = _herdr_result(
            ["herdr", "workspace", "create", "--label", label, "--no-focus"],
            timeout=30.0)
        ws = result.get("workspace") if isinstance(result.get("workspace"), dict) else {}
        return ws.get("workspace_id")
    finally:
        if lock_fd is not None:
            try:
                fcntl.flock(lock_fd, fcntl.LOCK_UN)
                lock_fd.close()
            except Exception:
                pass


def _create_bridge_tab(ws_id: str, agent_name: str, cwd: str | None) -> dict:
    """Create the agent's tab (label == agent_name) in the bridge workspace.

    Returns {tab_id, pane_id}. ``tab create`` returns result.tab and
    result.root_pane (same envelope shape as workspace create).
    """
    argv = ["herdr", "tab", "create", "--workspace", ws_id,
            "--label", agent_name, "--no-focus"]
    if cwd:
        argv += ["--cwd", cwd]
    result = _herdr_result(argv, timeout=30.0)
    tab = result.get("tab") if isinstance(result.get("tab"), dict) else {}
    root_pane = result.get("root_pane") if isinstance(result.get("root_pane"), dict) else {}
    pane_id = root_pane.get("pane_id")
    if not pane_id:
        pr = _herdr_result(["herdr", "pane", "list", "--workspace", ws_id], timeout=10.0)
        for p in pr.get("panes") or []:
            if isinstance(p, dict) and p.get("tab_id") == tab.get("tab_id"):
                pane_id = p.get("pane_id")
                break
    return {"tab_id": tab.get("tab_id"), "pane_id": pane_id}


def _close_tab(tab_id: str) -> bool:
    if not tab_id:
        return False
    try:
        _herdr_result(["herdr", "tab", "close", tab_id], timeout=15.0)
        return True
    except Exception:
        return False


def _gc_idle_bridge_tabs(ttl_ms: int | None = None) -> list[str]:
    """Close bridge tabs idle longer than the TTL. Token-free (no LLM).

    A tab is collectable when its label matches a known agent-name pattern,
    its herdr agent status is idle/done, and its OpenCode session has not
    been updated for > TTL (API ``time.updated``; the session itself stays
    governed by OpenCode config — only the herdr tab is closed). Tabs with
    unknown activity are left alone (fail-safe). Returns closed tab ids.
    """
    if ttl_ms is None:
        ttl_ms = _config.resolve_idle_tab_ttl_ms()
    ws_id = _bridge_workspace_id()
    if not ws_id:
        return []
    try:
        tabs = _herdr_result(["herdr", "tab", "list", "--workspace", ws_id], timeout=10.0)
    except Exception:
        return []
    try:
        agents = _herdr_result(["herdr", "agent", "list"], timeout=10.0)
    except Exception:
        agents = {}
    by_name = {}
    for ag in agents.get("agents") or []:
        if isinstance(ag, dict) and ag.get("name"):
            by_name[ag["name"]] = ag
    closed = []
    now_ms = time.time() * 1000.0
    for tab in tabs.get("tabs") or []:
        if not isinstance(tab, dict):
            continue
        label = tab.get("label")
        if not label or not _AGENT_NAME_RE.match(str(label)):
            continue  # not a bridge tab
        ag = by_name.get(label)
        if isinstance(ag, dict) and ag.get("agent_status") not in ("idle", "done", None):
            continue  # still working/blocked/unknown → keep
        if isinstance(ag, dict):
            sid = _session_id_from_agent(ag)
        else:
            sid = None
        if not sid:
            continue  # no session to judge activity by → keep (fail-safe)
        sess = _get_session(sid)
        if not isinstance(sess, dict):
            continue
        t = sess.get("time") if isinstance(sess.get("time"), dict) else {}
        updated = t.get("updated") or t.get("idle") or t.get("created") or 0
        try:
            updated = float(updated)
        except Exception:
            continue
        if now_ms - updated > ttl_ms and _close_tab(tab.get("tab_id")):
            closed.append(tab.get("tab_id"))
    return closed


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

    # Opportunistic GC of long-idle bridge tabs (token-free, best-effort):
    # runs before provisioning so stale tabs do not accumulate.
    try:
        _gc_idle_bridge_tabs()
    except Exception:
        pass

    try:
        # 1. Bridge workspace (shared, never closed) + one named tab per
        #    agent. The workspace is auto-created on first use; every launch
        #    reuses it. `tab create` returns result.tab / result.root_pane.
        try:
            ws_id = _ensure_bridge_workspace()
        except subprocess.TimeoutExpired:
            return json.dumps({"status": "error", "detail": "bridge workspace create timed out"})
        except Exception as e:
            return json.dumps({"status": "error", "detail": f"bridge workspace ensure failed ({e})"})
        if not ws_id:
            return json.dumps({"status": "error",
                               "detail": "bridge workspace ensure returned no workspace_id"})
        try:
            created = _create_bridge_tab(ws_id, agent_name, cwd)
        except subprocess.TimeoutExpired:
            return json.dumps({"status": "error", "detail": "bridge tab create timed out",
                               "workspace_id": ws_id})
        except json.JSONDecodeError:
            return json.dumps({"status": "error", "detail": "bridge tab create returned non-JSON output",
                               "workspace_id": ws_id})
        except RuntimeError as e:
            return json.dumps({"status": "error", "detail": f"bridge tab create failed ({e})",
                               "workspace_id": ws_id})
        tab_id = created.get("tab_id")
        pane_id = created.get("pane_id")
        if not pane_id:
            return json.dumps({"status": "error", "detail": "no pane available",
                               "workspace_id": ws_id, "tab_id": tab_id,
                               "bridge_workspace": True})

        # 2. agent start on the root pane → result.agent.{name, pane_id, interactive_ready, ...}
        agent_argv = ["herdr", "agent", "start", agent_name, "--kind", "opencode", "--pane", pane_id,
                      "--timeout", str(timeout), "--"] + explicit + agent_args
        try:
            r = subprocess.run(agent_argv, capture_output=True, text=True,
                                timeout=timeout / 1000.0 + 10)
        except subprocess.TimeoutExpired:
            return json.dumps({"status": "error", "detail": "agent start timed out",
                               "workspace_id": ws_id, "tab_id": tab_id,
                               "bridge_workspace": True})
        if r.returncode != 0:
            return json.dumps({"status": "error", "detail": f"agent start failed (exit {r.returncode}): {(r.stderr or '').strip()[:200]}",
                               "exit_code": r.returncode, "workspace_id": ws_id,
                               "tab_id": tab_id, "bridge_workspace": True})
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
                                   "workspace_id": ws_id, "tab_id": tab_id,
                                   "bridge_workspace": True})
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
               "bridge_workspace": True,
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


# S-15-A: bound for herdr passthrough fields (agent/title) entering the JSON
# response — trusted source, but coercion + length cap keep the sink
# predictable and the response small (Information Disclosure / DoS residual).
_PASSTHROUGH_STR_LIMIT = 256


def _passthrough_str(value):
    """Coerce a herdr passthrough field to a bounded str. None stays None
    (omission, never fabrication); non-str values are stringified and
    truncated to _PASSTHROUGH_STR_LIMIT characters."""
    if value is None:
        return None
    if not isinstance(value, str):
        value = str(value)
    return value[:_PASSTHROUGH_STR_LIMIT]


def _fresh_children(sessions, session_id):
    """Pure fresh-child classifier for the post-settle GET /session scan.

    D-05/D-06 (15-03): single-level ``parentID`` match — NO watcher import
    (watcher is a CLI module; only its algorithm is referenced). ``sessions``
    is the parsed GET /session payload (bare list or ``{"data": [...]}``
    wrapper); unusable input (non-list, falsy ``session_id``) yields ``[]`` —
    nothing is ever fabricated.

    An entry is fresh iff: it is a dict; ``parentID`` is a str equal to
    ``session_id``; ``outcome`` is falsy (a terminal outcome is never fresh);
    ``id`` is a non-empty str and not the parent itself. Returns
    ``[{"id", "agent", "title"}]`` (exactly those keys) sorted by ``created``
    descending with an id-descending tiebreak; ``created`` is sort-only
    (numeric strings parsed as float; non-numeric/bool → 0) and never appears
    in the output. A single fresh
    child stays a one-element array (D-05 array-always).
    """
    if not session_id:
        return []
    if isinstance(sessions, dict):
        sessions = sessions.get("data")
    if not isinstance(sessions, list):
        return []
    rows = []
    for entry in sessions:
        if not isinstance(entry, dict):
            continue
        sid = entry.get("id")
        if sid == session_id:  # the parent itself is never a child
            continue
        pid = entry.get("parentID")
        if not isinstance(pid, str) or pid != session_id:
            continue
        if entry.get("outcome"):  # truthy outcome → completed, not fresh
            continue
        if not isinstance(sid, str) or not sid:
            continue
        created = entry.get("created")
        # IN-02: numeric strings are parsed for ordering ("10" → 10.0); bool
        # is excluded (True is not a timestamp); anything non-numeric degrades
        # to 0 (sort-only, never fabricated into the output).
        if isinstance(created, bool):
            created = 0
        elif not isinstance(created, (int, float)):
            try:
                created = float(created)
            except (TypeError, ValueError):
                created = 0
        rows.append((created, sid,
                     {"id": sid,
                      "agent": _passthrough_str(entry.get("agent")),
                      "title": _passthrough_str(entry.get("title"))}))
    rows.sort(key=lambda row: (row[0], row[1]), reverse=True)
    return [row[2] for row in rows]


def prompt_session(params: dict | None = None, **kwargs) -> str:
    """Send a prompt to an EXISTING bridge agent (generic, no wrapper script).

    The prompt is a structured string argument, never a shell-interpolated CLI
    token: multi-line prompts with quotes/backticks/newlines are passed
    verbatim to `herdr agent prompt <name> <prompt>`. This removes the need for
    per-campaign scratch wrappers that patched sys.argv just to avoid shell
    quoting. For a NEW agent use launch_session(initial_prompt=...) instead.

    Accepts agent_name (tab label == agent name) and/or session_id (resolved to
    the agent via `herdr agent list`). Returns
    {status, sent, agent_name, session_id, state_change_seq_before, mode,
     state_change_seq_after, agent_status, settled, reason?} — bounded settle
    window: polls `herdr agent get` after the single prompt until the seq
    strictly exceeds the pre-prompt value or settle_timeout_ms expires.
    """
    params = params or {}
    agent_name = params.get("agent_name") or kwargs.get("agent_name")
    session_id = params.get("session_id") or kwargs.get("session_id")
    prompt = params.get("prompt", kwargs.get("prompt"))
    prompt_file = params.get("prompt_file") if "prompt_file" in params else kwargs.get("prompt_file")
    if prompt_file is not None and (not isinstance(prompt, str) or not prompt.strip()):
        # TGATE-03 escape hatch (D-07/D-08/D-09): an explicit non-empty prompt
        # wins; otherwise read the file synchronously BEFORE any herdr call.
        # Whitespace-only file content still fails the existing guard below
        # (byte-identical error style, zero herdr invocations).
        content, ferr = _read_payload_file(prompt_file, "prompt_file")
        if ferr is not None:
            return json.dumps({"status": "error", "detail": ferr})
        prompt = content
    if not isinstance(prompt, str) or not prompt.strip():
        return json.dumps({"status": "error",
                           "detail": "prompt must be a non-empty string"})
    if not agent_name and not session_id:
        return json.dumps({"status": "error",
                           "detail": "agent_name or session_id is required"})
    if agent_name and not _AGENT_NAME_RE.match(agent_name):
        return json.dumps({"status": "error",
                           "detail": "agent_name must match ^[a-z][a-z0-9_-]{0,31}$"})
    if session_id:
        err = _validate_session_id(session_id)
        if err:
            return json.dumps({"status": "error", "detail": err})
    # settle_timeout_ms: bool-first positive-int validation (Phase-14 IN-01)
    # BEFORE any herdr call — invalid values never reach the CLI (D-02,
    # SPEC unclassified-1, T-15-07). S-15-B: upper clamp 60000 ms (60 s) —
    # an unbounded settle window lets a caller tie up the plugin (DoS).
    raw_settle = params.get("settle_timeout_ms",
                            kwargs.get("settle_timeout_ms", 3000))
    if raw_settle is None:
        settle_timeout_ms = 3000  # D-02 default bound
    elif (isinstance(raw_settle, bool) or not isinstance(raw_settle, int)
            or raw_settle < 1 or raw_settle > 60000):
        return json.dumps({"status": "error",
                           "detail": ("settle_timeout_ms must be a positive "
                                      "integer between 1 and 60000 ms")})
    else:
        settle_timeout_ms = raw_settle

    # LAUNCH/RESUME EXCEPTION: herdr first. The API POST /session/{id}/prompt
    # historically failed to resume a session blocked on a running `shell`
    # tool call, and opencode v2.5.1 + herdr 0.9.5 carry no proof that this is
    # fixed. The launch path itself is herdr-first (bare TUI + agent prompt)
    # for the same reason. So resume follows launch: herdr first, and the API
    # is NOT attempted here — API-first applies to watch/forms/sessions/close.
    target = agent_name
    if shutil.which("herdr") is None:
        return json.dumps({"status": "error",
                           "detail": "herdr not on PATH (required for launch/resume path)"})
    if session_id and not target:
        try:
            agents = _herdr_result(["herdr", "agent", "list"], timeout=10.0)
        except Exception as e:
            return json.dumps({"status": "error",
                               "detail": f"herdr agent list failed ({e}); pass agent_name"})
        for ag in agents.get("agents") or []:
            if isinstance(ag, dict) and _session_id_from_agent(ag) == session_id and ag.get("name"):
                target = ag["name"]
                break
        if not target:
            return json.dumps({"status": "error",
                               "detail": f"no herdr agent found for session_id {session_id!r}; "
                                         f"pass agent_name"})
    if not target:
        return json.dumps({"status": "error",
                           "detail": "cannot resolve an existing session for prompt"})

    before = None
    observed_session_id = None
    try:
        info = _herdr_result(["herdr", "agent", "get", target], timeout=10.0)
        gagent = info.get("agent") if isinstance(info.get("agent"), dict) else {}
        # WR-02: validate the snapshot symmetrically with the poll guard —
        # only an int (not bool) is a provable seq. Anything else degrades to
        # the documented `before is None` never-settles path (D-04, Research
        # Pitfall 2) instead of a TypeError swallowed on every poll.
        raw_before = gagent.get("state_change_seq")
        if isinstance(raw_before, int) and not isinstance(raw_before, bool):
            before = raw_before
        observed_session_id = _session_id_from_agent(gagent)
    except Exception:
        pass
    try:
        _herdr_result(["herdr", "agent", "prompt", target, prompt], timeout=60.0)
    except Exception as e:
        return json.dumps({"status": "error", "agent_name": target,
                           "detail": f"herdr prompt failed: {e}"})
    # Bounded settle window (D-02/D-04, WAKE-14): poll `herdr agent get`
    # until state_change_seq strictly exceeds the pre-prompt value or the
    # deadline expires. Poll failures never raise (D-04, SPEC unclassified-2);
    # the deadline is checked before sleeping and the sleep is clamped to the
    # remaining time (T-15-05). `before` None (pre-prompt get failed) can
    # never settle (Research Pitfall 2).
    settle_deadline = time.time() + settle_timeout_ms / 1000.0
    last_seq = before
    last_status = None
    settled = False
    while True:
        try:
            # WR-01 / S-15-C: clamp the per-poll RPC timeout to the remaining
            # settle window so a hung herdr can never block past the bound
            # (WAKE-17); 0.05s floor keeps the subprocess timeout meaningful.
            gr = _herdr_result(["herdr", "agent", "get", target],
                               timeout=min(10.0, max(0.05,
                                                     settle_deadline - time.time())))
            gagent = gr.get("agent") if isinstance(gr.get("agent"), dict) else {}
            gseq = gagent.get("state_change_seq")
            # WR-03 / D-03: overwrite the last observed values only when the
            # poll actually yielded them — a degraded poll (agent object lacks
            # the field / null) must not erase what was previously observed.
            if gseq is not None:
                last_seq = gseq
            observed_status = gagent.get("status") or gagent.get("agent_status")
            if observed_status is not None:
                last_status = observed_status
            if not observed_session_id:
                # Additive backfill source (Open Question 2); only applied to
                # the response when the caller supplied no session_id (T-15-08).
                observed_session_id = _session_id_from_agent(gagent)
            if (before is not None and isinstance(gseq, int)
                    and not isinstance(gseq, bool) and gseq > before):
                settled = True
                break
        except Exception:
            pass  # D-04: poll failure falls through to the timeout path
        # IN-01: `settled or` was provably dead here (settled=True is
        # immediately followed by break, so it can never be True when this
        # check runs) — removed. The fast-path pin
        # test_settle_success_breaks_fast_path_before_deadline guards the
        # invariant the removal relies on.
        if time.time() >= settle_deadline:
            break
        time.sleep(min(0.25, max(0.0, settle_deadline - time.time())))

    response = {
        "status": "ok", "sent": True, "agent_name": target,
        # Additive backfill: observed agent_session fills session_id ONLY when
        # the caller supplied none — a caller-supplied value is never
        # overwritten (T-15-08, Research Open Question 2).
        "session_id": session_id or observed_session_id,
        "state_change_seq_before": before,
        "mode": "herdr",
        "state_change_seq_after": last_seq,
        "agent_status": last_status,
        "settled": settled,
        "note": "Launch/resume exception: herdr first (API /prompt cannot resume "
                "a session blocked on a running shell tool; no proof of a fix in "
                "opencode 2.5.1). Settle window: this call returns after the "
                "dispatch became observable (state_change_seq strictly exceeded "
                "the pre-prompt value) or after the bounded settle_timeout_ms "
                "expired. Residual race: a child may still appear after the "
                "window; callers must re-enumerate before re-prompting. "
                "Settling proves dispatch observability only — any agent "
                "activity bumps state_change_seq, so it is not prompt-specific "
                "causality.",
    }
    if not settled:
        response["reason"] = "settle_timeout"
    # Single read-only child scan AFTER the settle loop (D-05, WAKE-16):
    # exactly one GET /session via _client.build_client() (runtime
    # service.json Basic auth). Any failure (client build/get/raise_for_
    # status/json) or zero fresh children degrades to child_enumeration
    # "inconclusive" — never an error, never "no delegation" (T-15-10);
    # settle fields are never touched. No session id → inconclusive with NO
    # HTTP request at all. No POST/form/permission route is ever issued
    # (D-07, T-15-09); no retry, never raises.
    effective_session_id = session_id or observed_session_id
    if not effective_session_id:
        response["child_enumeration"] = "inconclusive"
    else:
        fresh = None
        try:
            with _client.build_client() as c:
                resp = c.get("/session")
                resp.raise_for_status()
                fresh = _fresh_children(resp.json(), effective_session_id)
        except Exception:
            fresh = None
        if fresh:
            response["fresh_children"] = fresh
        else:
            response["child_enumeration"] = "inconclusive"
    return json.dumps(response)


def close_session(params: dict | None = None, **kwargs) -> str:
    """Close a bridge agent's herdr tab (finished interactive sessions).

    ``launch_session`` in herdr mode runs each agent in a named tab of the
    shared ``hermes-bridge`` workspace; when the task is done, close that
    tab to keep the workspace tidy. The OpenCode session itself is NOT
    deleted — its lifetime is governed by OpenCode's own config; this only
    removes the herdr TUI tab (and the running agent process inside it).
    The shared bridge workspace is NEVER closed by this tool.

    Accepts ``agent_name`` (tab label == agent name) and/or ``session_id``
    (mapped to the agent via ``herdr agent list``). Also runs the idle-tab
    GC (> TTL, default 24h) opportunistically. Returns
    ``{status: ok|error, closed, agent_name?, session_id?, tab_id?,
    gc_closed: [...]}`` — ``closed: false`` when no matching bridge tab was
    found (already closed / never launched via the bridge).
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
    if shutil.which("herdr") is None:
        return json.dumps({"status": "error", "detail": "herdr not on PATH"})

    target_name = agent_name
    if session_id and not target_name:
        # session_id is matched only against herdr agent metadata (not
        # interpolated into a URL). Apply the GENERIC safe-segment guard
        # (rejects /, .., whitespace, ?/#) — not the strict ses_ prefix,
        # since server-returned/fake ids may use other shapes.
        err = _validate_generic_id(session_id, "session_id")
        if err:
            return json.dumps({"status": "error", "detail": err})
        try:
            agents = _herdr_result(["herdr", "agent", "list"], timeout=10.0)
        except Exception as e:
            return json.dumps({"status": "error",
                               "detail": f"herdr agent list failed ({e}); "
                                         "pass agent_name instead of session_id"})
        for ag in agents.get("agents") or []:
            if isinstance(ag, dict) and _session_id_from_agent(ag) == session_id and ag.get("name"):
                target_name = ag["name"]
                break
        if not target_name:
            return json.dumps({"status": "error",
                               "detail": (f"no herdr agent found for session_id {session_id!r}; "
                                          "pass agent_name or check `herdr agent list`")})

    ws_id = _bridge_workspace_id()
    closed = False
    tab_id = None
    if ws_id:
        try:
            tabs = _herdr_result(["herdr", "tab", "list", "--workspace", ws_id], timeout=10.0)
        except Exception:
            tabs = {}
        for tab in tabs.get("tabs") or []:
            if isinstance(tab, dict) and tab.get("label") == target_name:
                tab_id = tab.get("tab_id")
                closed = _close_tab(tab_id)
                break

    gc_closed = []
    try:
        gc_closed = _gc_idle_bridge_tabs()
    except Exception:
        gc_closed = []

    return json.dumps({
        "status": "ok",
        "closed": closed,
        "agent_name": target_name,
        "session_id": session_id,
        "tab_id": tab_id,
        "gc_closed": gc_closed,
        "note": (None if closed else
                 "no matching bridge tab found (already closed, or the agent was not "
                 "launched into the bridge workspace)"),
    })


_PILOT_EVENT_TYPES = [
    "session.status",
    "session.execution.succeeded",
    "session.execution.failed",
    "session.execution.interrupted",
]


def _resolve_session_id(params: dict) -> tuple[str | None, str | None]:
    session_id = params.get("session_id") or None
    if session_id:
        err = _validate_session_id(session_id)
        if err:
            return None, err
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
    """Fetch GET /session/{id}/message and extract the final assistant text.

    Uses the GENERIC safe-segment guard (not strict ``ses_``): internal helper
    fed server-returned ids / test fakes. Raises ValueError on invalid input;
    oneshot callers already catch Exception.
    """
    bad = _validate_generic_id(session_id, "session_id")
    if bad:
        raise ValueError(bad)
    with _client.build_client() as c:
        resp = c.get(f"/session/{session_id}/message")
        resp.raise_for_status()
        payload = resp.json()
        items = payload.get("data", []) if isinstance(payload, dict) else payload
        return _extract_final_text(items if isinstance(items, list) else [])


# --- read_session_messages (DOE-01..DOE-08) ---

def _entry_created_ms(entry):
    """Nested ``time.created`` epoch-ms of a message entry, or None.

    Never fabricates a timestamp from position or arrival order (A1).
    A bool is NOT a timestamp — bool subclasses int, so it is rejected
    BEFORE the int check (Pitfall 5).
    """
    if not isinstance(entry, dict):
        return None
    time = entry.get("time")
    if not isinstance(time, dict):
        return None
    created = time.get("created")
    if isinstance(created, bool) or not isinstance(created, (int, float)):
        return None
    return created


def _entry_text(entry):
    """Verbatim text of a message entry: ``content[]`` text parts joined
    with ``"\\n"`` in server order (D-01 — no strip, no truncation), falling
    back to the top-level ``text`` string for user-shape entries (A4),
    else ``""`` (no fabrication, NEG-3)."""
    if not isinstance(entry, dict):
        return ""
    content = entry.get("content")
    texts = [p["text"] for p in content
             if isinstance(p, dict) and p.get("type") == "text"
             and isinstance(p.get("text"), str)] if isinstance(content, list) else []
    if texts:
        return "\n".join(texts)
    top = entry.get("text")
    if isinstance(top, str):
        return top
    return ""


def _entry_tool_parts(entry):
    """Verbatim tool-part view of an entry: one ``{"name", "status"}`` dict
    per ``content[]`` part with ``type == "tool"``, in server order (D-11).

    ``name`` is read from the part top level; ``status`` from ``state`` when
    ``state`` is a dict, else None (A2 — a top-level ``status`` on the part
    is IGNORED). Only those two keys are copied — tool state bodies, text
    and reasoning parts never enter this list (T-14-12). A tool-free (or
    non-dict / content-less) entry yields ``[]`` — nothing fabricated
    (NEG-3)."""
    if not isinstance(entry, dict):
        return []
    content = entry.get("content")
    if not isinstance(content, list):
        return []
    parts = []
    for p in content:
        if not isinstance(p, dict) or p.get("type") != "tool":
            continue
        state = p.get("state")
        parts.append({"name": p.get("name"),
                      "status": state.get("status")
                      if isinstance(state, dict) else None})
    return parts


def _entry_sort_key(entry):
    """(created, id) tuple consumed with reverse=True: created descending,
    equal timestamps broken deterministically by message id descending
    (D-10, A7). Missing timestamps sort as oldest (None -> 0). The id is
    coerced to str (IN-02) so a numeric id mixed with string ids cannot
    raise TypeError in the tuple comparison — the ordering stays total."""
    return (_entry_created_ms(entry) or 0, str(entry.get("id") or ""))


def _compact_text(text: str) -> str:
    """Single-line-safe view (D-02, ``full_text: false``): collapse CR/LF,
    tabs and whitespace runs to single spaces. Collapse-only — no slicing,
    no length cap, never truncates (NEG-2)."""
    return " ".join(text.split())


# Closed role set (D-09): the full-mode predicate is data-driven off this
# mapping. "all" (and the absent/None default) means assistant+user ONLY —
# system/compaction/synthetic/skill/shell/switched rows never surface (A3).
_ROLE_TYPES = {"assistant": ("assistant",),
               "user": ("user",),
               "all": ("assistant", "user")}


def read_session_messages(params: dict | None = None, **kwargs) -> str:
    """Read a session's messages newest-first via exactly one GET (D-04).

    ``last_text_only: true`` returns the newest assistant text (14-02; no
    finish gate). ``full_text: false`` returns a whitespace-collapsed,
    single-line-safe view in both modes (14-02; never truncates).
    ``role`` scopes the full-mode list to the closed set {assistant, user,
    all} (14-03; validated before the fetch; ``last_text_only`` ignores it).
    ``include_tool_parts: true`` decorates each full-mode message with a
    verbatim ``tool_parts`` list of ``{name, status}`` objects (14-03;
    status from the part's ``state`` or None, ``[]`` when tool-free; the
    key is absent by default and ``last_text_only`` is unaffected).
    Synthetic ``idle`` rows and non assistant/user entries are excluded
    BEFORE sorting/slicing so ``limit`` counts real messages only (D-12,
    Pitfall 6). Independent handler: the ``_extract_final_text`` /
    ``_last_assistant_text`` helpers are NOT reused (NEG-4 — their finish
    gate, per-part strip and ``reversed()`` iteration are the wrong
    contract here).
    """
    params = params or {}
    # 1-2. session_id — STRICT gate before ANY URL interpolation (D-06,
    # T-10-17): invalid shape returns a structured error with ZERO requests.
    session_id = params.get("session_id") or kwargs.get("session_id")
    if not session_id:
        return json.dumps({"status": "error", "detail": "session_id is required"})
    err = _validate_session_id(session_id)
    if err:
        return json.dumps({"status": "error", "detail": err})
    # 3. limit — bool-is-int hazard checked FIRST (Pitfall 5); the named
    # precision tests for every rejected type land in 14-03, this guard
    # exists so the slice never crashes.
    limit = params.get("limit", kwargs.get("limit", 5))
    # An explicit JSON null resolves like the sibling optional params
    # (role -> "all", full_text -> True): the documented default applies
    # instead of a hard error. Only actual None hits this branch — True
    # stays untouched and is still rejected by the bool-first guard below.
    if limit is None:
        limit = 5
    if isinstance(limit, bool) or not isinstance(limit, int) or limit <= 0:
        return json.dumps({"status": "error",
                           "detail": "limit must be a positive integer"})
    # 4. role — closed set {assistant, user, all}, default "all" (D-09).
    # Validated BEFORE the fetch so an unknown role issues zero requests
    # (D-07, T-14-11). None maps to the default; the isinstance guard keeps
    # an unhashable caller value off the membership test.
    role = params.get("role", kwargs.get("role", "all"))
    if role is None:
        role = "all"
    if not isinstance(role, str) or role not in _ROLE_TYPES:
        return json.dumps({"status": "error",
                           "detail": "role must be assistant, user, or all"})
    last_text_only = params.get("last_text_only",
                                kwargs.get("last_text_only", False))
    include_tool_parts = params.get("include_tool_parts",
                                    kwargs.get("include_tool_parts", False))
    full_text = params.get("full_text", kwargs.get("full_text", True))
    # None resolves like the documented default for each flag — only a
    # literal false selects compaction (D-02). Absent/None behavior is
    # unchanged by the strict guard below.
    if last_text_only is None:
        last_text_only = False
    if include_tool_parts is None:
        include_tool_parts = False
    if full_text is None:
        full_text = True
    # 4b. Boolean flags — STRICT bool validation (IN-01), consistent with
    # the limit/role boundary above: the schema declares all three as
    # boolean, so a present non-bool (e.g. string "false" or int 0/1 —
    # truthiness would silently flip the mode) is a structured error with
    # ZERO requests, validated BEFORE the fetch like role.
    if not isinstance(last_text_only, bool):
        return json.dumps({"status": "error",
                           "detail": "last_text_only must be a boolean"})
    if not isinstance(include_tool_parts, bool):
        return json.dumps({"status": "error",
                           "detail": "include_tool_parts must be a boolean"})
    if not isinstance(full_text, bool):
        return json.dumps({"status": "error",
                           "detail": "full_text must be a boolean"})
    try:
        # 5. Exactly ONE GET, no query string, no retry, no polling
        # (D-05, NEG-7).
        with _client.build_client() as c:
            resp = c.get(f"/session/{session_id}/message")
            resp.raise_for_status()
            payload = resp.json()
        # 6. Envelope unwrap (mirrors the _last_assistant_text expression
        # shape; NOT a reuse of the helper).
        items = payload.get("data", []) if isinstance(payload, dict) else payload
        if not isinstance(items, list):
            return json.dumps({"status": "error",
                               "detail": "unexpected messages payload"})
        # 6b. last_text_only view (14-02, D-03/D-04/D-07): newest ASSISTANT
        # entry carrying >=1 text part, chosen by (time.created, id)
        # descending — NOT "the last server entry" (server order is not
        # guaranteed newest-first, Pitfall 4). No finish gate; tool- or
        # reasoning-only entries are ineligible by construction; idle rows
        # are excluded (the assistant-only predicate subsumes D-12 here).
        # Independent of _extract_final_text / _last_assistant_text (NEG-4).
        if last_text_only:
            candidates = [e for e in items
                          if isinstance(e, dict)
                          and e.get("type") == "assistant"
                          and _entry_text(e) != ""]
            if not candidates:
                # Structured empty — exactly two keys, nothing fabricated
                # (D-07/NEG-3).
                return json.dumps({"status": "empty",
                                   "session_id": session_id})
            best = max(candidates, key=_entry_sort_key)
            text = _entry_text(best)
            if not full_text:
                text = _compact_text(text)
            return json.dumps({"status": "ok", "session_id": session_id,
                               "text": text,
                               "created": _entry_created_ms(best),
                               "message_id": best.get("id")})
        # 7. Filter BEFORE sort/slice (Pitfall 6): skip non-dict entries,
        # synthetic idle rows FIRST (defence-in-depth, D-12), then any type
        # outside the resolved role's set (D-09/A3 — data-driven off
        # _ROLE_TYPES; "all" = assistant+user only).
        entries = [e for e in items
                   if isinstance(e, dict)
                   and e.get("type") != "idle"
                   and e.get("type") in _ROLE_TYPES[role]]
        # 8. Newest-first client-side sort (D-10), then client-side slice
        # (D-08) — no padding when limit exceeds the available count.
        entries.sort(key=_entry_sort_key, reverse=True)
        entries = entries[:limit]
        messages = []
        for e in entries:
            text = _entry_text(e)
            if not full_text:
                text = _compact_text(text)
            message = {"id": e.get("id"), "role": e.get("type"),
                       "created": _entry_created_ms(e), "text": text}
            # D-11: tool_parts attaches ONLY under a truthy
            # include_tool_parts — when false the key stays absent entirely
            # (never None, never []).
            if include_tool_parts:
                message["tool_parts"] = _entry_tool_parts(e)
            messages.append(message)
        return json.dumps({"status": "ok", "session_id": session_id,
                           "messages": messages, "count": len(messages)})
    except httpx.HTTPError as e:
        return json.dumps({"status": "error", "detail": str(e)})
    except Exception as e:
        return json.dumps({"status": "error", "detail": f"unexpected: {e}"})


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
    5. ``herdr tab close <tab>`` (the agent's tab in the shared bridge
       workspace — the workspace itself is never closed) unless
       ``keep_workspace`` (api mode: no tab exists; ``tab_closed`` and its
       alias ``workspace_closed`` stay false).

    Returns JSON ``{status: ok|blocked|timeout|error, result, agent_name,
    session_id, workspace_id, tab_id, agent_status, tab_closed,
    workspace_closed, ...}``. Never crashes.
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
        return launched_raw  # verbatim: carries workspace_id/tab_id for orphan cleanup
    workspace_id = launched.get("workspace_id")
    tab_id = launched.get("tab_id")
    session_id = launched.get("session_id")
    launch_mode = launched.get("launch_mode") or "herdr"

    out: dict = {"agent_name": agent_name, "session_id": session_id,
                 "workspace_id": workspace_id, "tab_id": tab_id,
                 "result": None, "launch_mode": launch_mode}
    if launched.get("note"):
        out["launch_note"] = launched["note"]

    def _close_tab_now() -> bool:
        # Close the agent's TAB in the shared bridge workspace — never the
        # workspace itself (it holds every other agent's tabs).
        if keep_workspace:
            return False
        if tab_id:
            return _close_tab(tab_id)
        # Fallback: resolve the tab by label (agent_name) in the bridge ws.
        ws_id = _bridge_workspace_id()
        if not ws_id:
            return False
        try:
            tabs = _herdr_result(["herdr", "tab", "list", "--workspace", ws_id], timeout=10.0)
        except Exception:
            return False
        for tab in tabs.get("tabs") or []:
            if isinstance(tab, dict) and tab.get("label") == agent_name:
                return _close_tab(tab.get("tab_id"))
        return False

    def _close_fields() -> dict:
        closed = _close_tab_now()
        # `workspace_closed` kept as a compat alias of `tab_closed`.
        return {"tab_closed": closed, "workspace_closed": closed}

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
                                   f"{timeout_ms} ms (api mode: no tab to close; "
                                   "the session stays alive)"),
                        "tab_closed": False, "workspace_closed": False})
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
                                   f"{timeout_ms} ms; tab left open for inspection "
                                   f"(close manually with herdr tab close {tab_id})"),
                        "tab_closed": False, "workspace_closed": False})
            return json.dumps(out)
        if wait_status.startswith("error"):
            out.update({"status": "error", "detail": wait_status})
            out.update(_close_fields())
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
                               "answer via answer_form or inspect the tab"),
                    "pending_forms": pending})
        out.update(_close_fields())
        return json.dumps(out)

    # done (or status unknown after a successful wait): extract the answer.
    if session_id:
        try:
            out["result"] = _last_assistant_text(session_id)
        except Exception as e:
            out["result_error"] = str(e)
    out.update({"status": "ok"})
    out.update(_close_fields())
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


class _PermissionCLIParser(argparse.ArgumentParser):
    """argparse parser for the permission CLIs, with their TOTAL exit contract.

    The permission CLIs publish a total contract: exit 0 with exactly one
    parseable JSON line on success, 3 with one JSON line on ANY error — invalid
    ids, HTTP rejection, unreadable service, and argparse usage errors alike.
    argparse's default error path exits 2 with a usage dump on stderr and
    nothing on stdout: that unparseable failure is exactly the mode CR-01
    produced. ``error`` therefore prints one JSON object (status error, detail
    combining the prog name and the argparse message) to stdout and raises
    SystemExit(3). ``--help`` is not an error and keeps its own exit 0 via
    ``parser.exit`` (never routed through ``error``).
    """

    def error(self, message):
        print(json.dumps({"status": "error",
                          "detail": f"{self.prog}: {message}"}))
        raise SystemExit(3)


def _answer_permission_main(argv=None) -> int:
    """CLI: answer one pending OpenCode permission request (GATE-01 / 10-06).

    ``python <plugin>/tools.py answer-permission --session-id <id> --request-id
    <id> --decision once|always|reject [--message <text>]``. Checks current state
    first (a 404 means already resolved — no POST), then replies. ``once`` is the
    safe per-request decision; ``always`` persists project allow rules and
    ``reject`` also rejects sibling requests of the same message, so both are
    PO-only and the reply carries a plugin-authored note. Exit contract (total,
    10-11): exit 0 on answered/resolved, 3 on ANY error — invalid ids, an HTTP
    rejection, an unreadable service, or an argparse usage error — emitting
    exactly one JSON line on stdout in both cases. Never raises out of the
    function for handled errors.
    """
    parser = _PermissionCLIParser(
        prog="answer-permission",
        description="Answer a pending OpenCode permission request.")
    parser.add_argument("--session-id", required=True,
                        help="OpenCode session id (ses_...) holding the request")
    parser.add_argument("--request-id", required=True,
                        help="permission request id (per_...)")
    parser.add_argument("--decision", required=True,
                        choices=["once", "always", "reject"],
                        help="once: this request only; always: persist a project "
                             "allow rule (PO-only); reject: refuse (PO-only)")
    parser.add_argument("--message", default=None,
                        help="rejection message (forwarded ONLY for --decision reject)")
    # 10-11 / CR-01: parse the TAIL — the __main__ dispatch consumed
    # sys.argv[1] (the subcommand token); argparse must never see it.
    args = parser.parse_args(argv if argv is not None else sys.argv[2:])
    # Validate BOTH ids before any path interpolation (T-10-29).
    err = (_validate_session_id(args.session_id)
           or _validate_request_id(args.request_id))
    if err:
        print(json.dumps({"status": "error", "detail": err,
                          "session_id": args.session_id,
                          "request_id": args.request_id}))
        return 3
    try:
        with _client.build_client() as c:
            # E-21 check-before-answer: read the request state first.
            try:
                check = c.get(f"/session/{args.session_id}/"
                              f"permission/{args.request_id}")
                check.raise_for_status()
            except httpx.HTTPStatusError as e:
                if e.response.status_code == 404:
                    # Already answered/rejected elsewhere — nothing to do.
                    print(json.dumps({"status": "resolved", "replied": False,
                                      "session_id": args.session_id,
                                      "request_id": args.request_id,
                                      "decision": args.decision}))
                    return 0
                raise
            body = {"decision": args.decision}
            if args.decision == "reject" and args.message is not None:
                body["message"] = args.message
            resp = c.post(f"/session/{args.session_id}/permission/"
                          f"{args.request_id}/reply", json=body)
            resp.raise_for_status()
            out = {"status": "answered", "decision": args.decision,
                   "session_id": args.session_id, "request_id": args.request_id,
                   "replied": True}
            if args.decision == "always":
                out["note"] = ("'always' persists a project allow rule — PO-only; "
                               "it widens future automatic answers for this action.")
            elif args.decision == "reject":
                out["note"] = ("'reject' also rejects sibling pending requests "
                               "carrying the same message — PO-only.")
            print(json.dumps(out))
            return 0
    except httpx.HTTPStatusError as e:
        detail = ""
        try:
            detail = e.response.text[:200]
        except Exception:
            detail = str(e)
        print(json.dumps({"status": "error", "detail": f"rejected: {detail}",
                          "http_status": e.response.status_code,
                          "session_id": args.session_id,
                          "request_id": args.request_id,
                          "decision": args.decision}))
        return 3
    except httpx.HTTPError as e:
        print(json.dumps({"status": "error", "detail": str(e),
                          "session_id": args.session_id,
                          "request_id": args.request_id,
                          "decision": args.decision}))
        return 3
    except Exception as e:
        print(json.dumps({"status": "error", "detail": f"unexpected: {e}",
                          "session_id": args.session_id,
                          "request_id": args.request_id,
                          "decision": args.decision}))
        return 3


def _list_permissions_main(argv=None) -> int:
    """CLI: list pending OpenCode permission requests (GATE-01 / 10-06).

    ``python <plugin>/tools.py list-permissions [--session-id <id>]`` — with a
    session id, GET /session/<id>/permission; otherwise the global
    GET /permission/request. Prints one JSON object {status, count, permissions
    [{session_id, request_id, action, resources}], empty}. Exit 0 on success, 3
    on an error. Never raises out of the function.
    """
    parser = _PermissionCLIParser(
        prog="list-permissions",
        description="List pending OpenCode permission requests.")
    parser.add_argument("--session-id", default=None,
                        help="list only this session's pending permissions")
    # 10-11 / CR-01: parse the TAIL — the __main__ dispatch consumed
    # sys.argv[1] (the subcommand token); argparse must never see it.
    args = parser.parse_args(argv if argv is not None else sys.argv[2:])
    session_id = args.session_id
    if session_id is not None:
        err = _validate_session_id(session_id)
        if err:
            print(json.dumps({"status": "error", "detail": err}))
            return 3
        path = f"/session/{session_id}/permission"
    else:
        path = "/permission/request"
    try:
        with _client.build_client() as c:
            resp = c.get(path)
            resp.raise_for_status()
            payload = resp.json()
            items = payload.get("data", []) if isinstance(payload, dict) else payload
            if not isinstance(items, list):
                items = []
            perms = []
            for raw in items:
                if not isinstance(raw, dict):
                    continue
                perms.append({
                    "session_id": raw.get("sessionID") or session_id,
                    "request_id": raw.get("id"),
                    "action": raw.get("action"),
                    "resources": raw.get("resources"),
                })
            print(json.dumps({"status": "ok", "count": len(perms),
                              "permissions": perms, "empty": len(perms) == 0}))
            return 0
    except httpx.HTTPError as e:
        print(json.dumps({"status": "error", "detail": str(e)}))
        return 3
    except Exception as e:
        print(json.dumps({"status": "error", "detail": f"unexpected: {e}"}))
        return 3


if __name__ == "__main__" and len(sys.argv) > 1:
    if sys.argv[1] == "watch":
        sys.exit(_watch_main())
    elif sys.argv[1] == "answer-permission":
        # 10-11: pass the tail explicitly so the dispatch consumes the
        # subcommand token even if a future edit drops the in-function default.
        sys.exit(_answer_permission_main(sys.argv[2:]))
    elif sys.argv[1] == "list-permissions":
        sys.exit(_list_permissions_main(sys.argv[2:]))
