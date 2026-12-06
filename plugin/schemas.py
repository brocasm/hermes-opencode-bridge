HEALTH_CHECK_SCHEMA = {
    "type": "object",
    "properties": {},
    "required": [],
    "description": "Health check: GET /api/session and return status + session count",
}

from pydantic import BaseModel


class SessionModel(BaseModel):
    id: str
    agent: str | None = None
    model_id: str | None = None
    provider_id: str | None = None
    outcome: str | None = None
    title: str | None = None
    created_ms: int | None = None
    updated_ms: int | None = None


SESSION_SCHEMA = {
    "type": "object",
    "properties": {},
    "required": [],
    "description": "List OpenCode sessions: GET /api/session and return status, count, sessions (agent/model/outcome per session)",
}

class FormModel(BaseModel):
    id: str
    session_id: str
    title: str = ""
    metadata: dict | None = None
    fields: list[dict] = []


FORM_SCHEMA = {
    "type": "object",
    "properties": {"session_id": {"type": "string", "description": "OpenCode session id"}},
    "required": ["session_id"],
    "description": "List pending ask-user forms for a session",
}

ANSWER_SCHEMA = {
    "type": "object",
    "properties": {
        "session_id": {"type": "string", "description": "OpenCode session id"},
        "form_id": {"type": "string", "description": "OpenCode form id"},
        "answers": {"type": "object", "description": "Record<string, string|number|boolean|string[]>"},
        "escalate": {"type": "boolean", "default": False, "description": "If true, do not POST; return escalate"},
        "recommendation": {"type": "string", "description": "OpenViking-grounded recommendation"},
        "reason": {"type": "string", "description": "Reason for escalation"},
    },
    "required": ["session_id", "form_id"],
    "description": "Answer a pending ask-user form via the form-reply endpoint",
}

SUBSCRIBE_EVENTS_SCHEMA = {
    "type": "object",
    "properties": {
        "session_id": {"type": "string", "description": "OpenCode session id"},
        "max_events": {"type": "integer", "default": 20, "description": "max events to collect"},
        "max_wait_seconds": {"type": "number", "default": 5.0, "description": "wall-clock deadline in seconds"},
        "event_types": {"type": "array", "items": {"type": "string"}, "description": "filter event types; passed as comma-joined types query param"},
    },
    "required": ["session_id"],
    "description": "Subscribe to the OpenCode SSE event stream, filtered to a session",
}

class EventModel(BaseModel):
    id: str | None = None
    type: str | None = None
    created: int | None = None
    data: dict | None = None

LAUNCH_SESSION_SCHEMA = {
    "type": "object",
    "properties": {
        "agent_name": {"type": "string", "description": "Agent name (^[a-z][a-z0-9_-]{0,31}$)"},
        "model": {"type": "string", "description": "Model to pass to opencode agent (best-effort)"},
        "reasoning_effort": {"type": "string", "description": "Reasoning effort (best-effort)"},
        "agent_args": {"type": "array", "items": {"type": "string"}, "description": "Args passed verbatim after `--`"},
        "readiness_timeout": {"type": "integer", "default": 30000, "description": "Readiness timeout in ms (clamp 1000..300000)"},
        "initial_prompt": {"type": "string", "description": "Optional first prompt, sent via `herdr agent prompt` once the TUI is interactive-ready (NEVER through agent start args); the tool then polls agent get for the OpenCode session id. Omit for a bare TUI (no session exists until the first prompt)."},
        "cwd": {"type": "string", "description": "Optional workspace working directory (herdr workspace create --cwd, must exist). Without it the workspace inherits the herdr server cwd."},
    },
    "required": ["agent_name"],
    "description": "Launch a new OpenCode agent via the herdr CLI (workspace create → bare TUI agent start → optional initial_prompt via agent prompt → poll agent get for session id). Reachability is probed via `herdr agent list` (HERDR_ENV=1 is an optional fast-path; the herdr server is needed, not a herdr pane). Fire-and-forget: pair with watch_session to be woken on done/blocked (issue #3).",
}

WATCH_SESSION_SCHEMA = {
    "type": "object",
    "properties": {
        "agent_name": {"type": "string", "description": "herdr agent name (^[a-z][a-z0-9_-]{0,31}$) — from launch_session"},
        "session_id": {"type": "string", "description": "OpenCode session id (resolved to the herdr agent name via list_sessions when agent_name is omitted)"},
        "until": {"type": "array", "items": {"type": "string"}, "default": ["done", "blocked"], "description": "Statuses to wait for (idle|working|blocked|done|unknown); each is passed as a repeat --until flag"},
        "timeout_ms": {"type": "integer", "default": 1800000, "description": "Waiter timeout in ms (clamp 1000..86400000); the waiter exits non-zero on timeout"},
    },
    "required": [],
    "description": "Arm a background herdr agent-wait wake: spawns `herdr agent wait <agent> --until <each> --timeout <ms>` detached and returns {handle, pid, command}. Pair with notify-on-complete so the Hermes gateway wakes on done/blocked — launch_session alone never wakes the orchestrator (issue #3).",
}

PILOT_WORKFLOW_SCHEMA = {
    "type": "object",
    "properties": {
        "workflow_name": {"type": "string", "description": "GSD workflow name (plain-text, opaque)"},
        "session_id": {"type": "string", "description": "OpenCode session id"},
        "agent_name": {"type": "string", "description": "Agent name to resolve via list_sessions"},
        "delegate_on_stuck": {"type": "boolean", "default": False},
        "max_wait_seconds": {"type": "number", "default": 30, "description": "wall-clock deadline (clamp 0.5..60)"},
    },
    "required": ["workflow_name"],
    "description": "Pilot a GSD workflow launched via herdr: verify it launched or delegate a new session if stuck",
}
