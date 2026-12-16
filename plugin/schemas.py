HEALTH_CHECK_SCHEMA = {
    "type": "object",
    "description": "Health check: GET /api/session and return status + session count",
    "parameters": {
        "type": "object",
        "properties": {},
        "required": [],
    },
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
    "description": "List OpenCode sessions: GET /api/session and return status, count, sessions (agent/model/outcome per session)",
    "parameters": {
        "type": "object",
        "properties": {},
        "required": [],
    },
}

class FormModel(BaseModel):
    id: str
    session_id: str
    title: str = ""
    metadata: dict | None = None
    fields: list[dict] = []


FORM_SCHEMA = {
    "type": "object",
    "description": "List pending ask-user forms for a session",
    "parameters": {
        "type": "object",
        "properties": {"session_id": {"type": "string", "description": "OpenCode session id"}},
        "required": ["session_id"],
    },
}

ANSWER_SCHEMA = {
    "type": "object",
    "description": "Answer a pending ask-user form via the form-reply endpoint. Every return carries rearm + next_action: rearm 're-arm-fresh' after a successful reply, 'drop' when escalated or on error — never auto-answer (AF-7); the user decides on escalation.",
    "parameters": {
        "type": "object",
        "properties": {
            "session_id": {"type": "string", "description": "OpenCode session id"},
            "form_id": {"type": "string", "description": "OpenCode form id"},
            "answers": {"type": "object", "description": "Record<string, string|number|boolean|string[]>"},
            "answers_file": {"type": "string", "description": "Optional path to a UTF-8 JSON file containing the non-empty answers object (sanctioned TGATE-03 file escape hatch). Used only when answers is absent or empty; an explicit non-empty answers wins. Missing, empty, unreadable or invalid JSON returns a structured error before any HTTP call — never a silent escalate."},
            "escalate": {"type": "boolean", "default": False, "description": "If true, do not POST; return escalate"},
            "recommendation": {"type": "string", "description": "OpenViking-grounded recommendation"},
            "reason": {"type": "string", "description": "Reason for escalation"},
        },
        "required": ["session_id", "form_id"],
    },
}

SUBSCRIBE_EVENTS_SCHEMA = {
    "type": "object",
    "description": "ONE-SHOT bounded poll of the OpenCode SSE event stream, filtered to a session: collects up to max_events within max_wait_seconds then returns. It does NOT register a wake — nothing re-invokes it between turns. For an event-driven wake on done/blocked use watch_session (gateway-run OpenCode-native waiter paired with notify-on-complete, issues #2/#3).",
    "parameters": {
        "type": "object",
        "properties": {
            "session_id": {"type": "string", "description": "OpenCode session id (ses_... — a herdr workspace id like w14 is NOT a session id and yields count 0)"},
            "max_events": {"type": "integer", "default": 20, "description": "max events to collect"},
            "max_wait_seconds": {"type": "number", "default": 5.0, "description": "wall-clock deadline in seconds"},
            "event_types": {"type": "array", "items": {"type": "string"}, "description": "filter event types; each type is sent as its own repeated types query parameter (a comma-joined value is rejected by OpenCode v2.4.5 with HTTP 400)"},
        },
        "required": ["session_id"],
    },
}

class EventModel(BaseModel):
    id: str | None = None
    type: str | None = None
    created: int | None = None
    data: dict | None = None

LAUNCH_SESSION_SCHEMA = {
    "type": "object",
    "description": "Launch a new OpenCode agent. Mode via HERMES_LAUNCH_MODE (issue #4): 'herdr' (default) = herdr CLI — ONE shared bridge workspace (label hermes-bridge, auto-created, never closed) holding one named TAB per agent (tab label == agent_name) → bare TUI agent start → optional initial_prompt via agent prompt → poll agent get for session id; reachability probed via `herdr agent list`, HERDR_ENV=1 optional fast-path. Response carries bridge_workspace:true + tab_id; workspace_id is the SHARED bridge workspace — never close it, close the tab instead (close_session). 'api' = REST-native (POST /session + /prompt, no herdr; workspace_id/tab_id/pane_id null, api_agent in response; cwd/agent_args/reasoning_effort ignored but noted). Same JSON contract in both modes (launch_mode field). Fire-and-forget in herdr mode: pair with watch_session on done/blocked; close finished tabs with close_session (idle tabs >24h are GC'd).",
    "parameters": {
        "type": "object",
        "properties": {
            "agent_name": {"type": "string", "description": "Agent name (^[a-z][a-z0-9_-]{0,31}$)"},
            "model": {"type": "string", "description": "Model to pass to opencode agent (best-effort)"},
            "reasoning_effort": {"type": "string", "description": "Reasoning effort (best-effort)"},
            "agent_args": {"type": "array", "items": {"type": "string"}, "description": "Args passed verbatim after `--`"},
            "readiness_timeout": {"type": "integer", "default": 30000, "description": "Readiness timeout in ms (clamp 1000..300000)"},
            "initial_prompt": {"type": "string", "description": "Optional first prompt, sent via `herdr agent prompt` once the TUI is interactive-ready (NEVER through agent start args); the tool then polls agent get for the OpenCode session id. Omit for a bare TUI (no session exists until the first prompt)."},
            "cwd": {"type": "string", "description": "Optional agent working directory (herdr tab create --cwd in herdr mode, must exist). Without it the tab inherits the herdr server cwd."},
        },
        "required": ["agent_name"],
    },
}

PROMPT_SESSION_SCHEMA = {
    "type": "object",
    "description": "Send a prompt to an EXISTING agent — the structured replacement for per-campaign scratch wrappers. LAUNCH/RESUME EXCEPTION: herdr first here (API POST /session/{id}/prompt historically could not resume a session blocked on a running shell tool; no proof of a fix in opencode 2.5.1). API-first remains the rule for watch/forms/sessions/close. Prompt is a JSON string argument, never shell-interpolated. For a NEW agent use launch_session (herdr-first initial_prompt). Bounded settle window (issue #15): after the single prompt, polls herdr agent get every 250 ms until state_change_seq strictly exceeds the pre-prompt value or settle_timeout_ms expires (default 3000); the response adds state_change_seq_after, agent_status and settled (+ reason:\"settle_timeout\" on timeout). Residual race: a child may still appear after the window; callers must re-enumerate before re-prompting. Settling proves dispatch observability only — any agent activity bumps state_change_seq, so it is not prompt-specific causality. Returns {status, sent, agent_name, session_id, state_change_seq_before, state_change_seq_after, agent_status, settled, mode: herdr, note}.",
    "parameters": {
        "type": "object",
        "properties": {
            "agent_name": {"type": "string", "description": "Existing agent name (tab label, ^[a-z][a-z0-9_-]{0,31}$)"},
            "session_id": {"type": "string", "description": "OpenCode session id (ses_...); resolved to the agent via herdr agent list when agent_name omitted"},
            "prompt": {"type": "string", "description": "Instruction to send verbatim (multi-line/quotes/backticks safe)"},
            "prompt_file": {"type": "string", "description": "Optional path to a UTF-8 file whose entire contents are sent verbatim as the prompt (sanctioned TGATE-03 file escape hatch). Used only when prompt is absent or empty; an explicit non-empty prompt wins. Missing, empty or unreadable file returns a structured error before any herdr call."},
            "settle_timeout_ms": {"type": "integer", "default": 3000, "description": "Maximum wait for the herdr agent get state_change_seq snapshot to strictly exceed the pre-prompt value (ms; positive integer 1..60000, S-15-B upper clamp); bounded settle window, 250 ms poll interval; on timeout returns settled:false + reason:\"settle_timeout\"."},
        },
        "required": ["prompt"],
    },
}

CLOSE_SESSION_SCHEMA = {
    "type": "object",
    "description": "Close a finished agent's herdr TAB in the shared bridge workspace (never the workspace itself). The OpenCode session is not deleted (OpenCode config governs its lifetime). Also GCs bridge tabs idle >24h (HERMES_IDLE_TAB_TTL_MS). Returns {closed, agent_name, session_id, tab_id, gc_closed[]}.",
    "parameters": {
        "type": "object",
        "properties": {
            "agent_name": {"type": "string", "description": "Agent whose bridge tab to close (tab label == agent_name, ^[a-z][a-z0-9_-]{0,31}$)"},
            "session_id": {"type": "string", "description": "OpenCode session id (ses_...); resolved to the agent via herdr agent list when agent_name is omitted"},
        },
        "required": [],
    },
}

WATCH_SESSION_SCHEMA = {
    "type": "object",
    "description": "Arm a wake waiter and return {handle, pid: null, command, wake_requires, rearm, next_action} — opencode mode spawns nothing (pid is null); the gateway runs command as a background terminal with notify-on-complete. Default (opencode mode): a token-free OpenCode-native waiter on the OpenCode SSE stream — herdr is only a launch workaround and is not needed to watch. Re-arm rule: obey the wake payload's rearm — 'drop' means do NOT re-arm (the session is finished or the watch expired); 're-arm-fresh' means answer the pending form first (list_pending_forms, then answer_form) and only then arm a fresh watch. launch_session alone never wakes the orchestrator (issues #2/#3). On blocked wake, check list_pending_forms(session_id) and answer_form if a form is pending. Blocked wakes carry an additive `gate`: 'form' (answer via list_pending_forms + answer_form) or 'permission'. A permission gate of the pinned safe class is auto-answered `once` by the waiter with NO wake — the run's terminal wake then carries `auto_answered: 'once'` + `permission_id`; `always` and any destructive/unknown/unreadable class are PO-only and escalate with zero POSTs. List and answer permission gates through the `list-permissions` / `answer-permission` CLI subcommands (not registered tools).",
    "parameters": {
        "type": "object",
        "properties": {
            "agent_name": {"type": "string", "description": "Agent label (^[a-z][a-z0-9_-]{0,31}$) — from launch_session; resolved to an OpenCode session id via the session list (herdr as fallback). Ignored for routing when session_id is given, except in herdr watch_mode."},
            "session_id": {"type": "string", "description": "OpenCode session id (ses_...) — preferred; watches the session directly via the OpenCode event stream"},
            "watch_id": {"type": "string", "description": "Registry key for this watch (charset ^[A-Za-z0-9_-]+$). Default watch-<session_id>. The watcher persists its registry entry (pid, session_id, until, status, generation) under ~/.local/state/hermes-opencode-bridge/watches/registry.json keyed by watch_id; re-arming the same watch_id REPLACES the entry (generation+1) rather than adding a second watch. OpenCode mode only — herdr mode rejects watch_id."},
            "watch_mode": {"type": "string", "default": "opencode", "description": "'opencode' (default): gateway-run OpenCode-native waiter consuming the OpenCode SSE stream (GET /event) filtered to the session + API-poll fallback — token-free, no herdr. 'herdr': legacy `herdr agent wait` waiter (requires agent_name)."},
            "until": {"type": "array", "items": {"type": "string"}, "default": ["done", "blocked"], "description": "Statuses to wait for (idle|working|blocked|done|unknown|stale); in herdr mode each becomes a repeat --until flag. `stale` (WAKE-11 / 10-05) is OpenCode-mode only — herdr rejects it — and wakes when the session's time.updated age exceeds stale_after_ms (status 'stale', exit 2). The status set is persisted in the registry entry and drives the cursor's type list (the SSE subscription filter)."},
            "timeout_ms": {"type": "integer", "default": 1800000, "description": "Waiter timeout in ms (clamp 1000..86400000); the waiter exits non-zero on timeout. In loop mode (loop_through_blocked=true) it is the TOTAL lifetime of the whole blocked-to-done arc (D-05) — there is no separate loop timeout; a mid-arc expiry exits 2 carrying the arc state (last_status, blocked_reached) and rearm 'drop'."},
            "loop_through_blocked": {"type": "boolean", "default": False, "description": "Per-call opt-in (default false; no persistent config — D-02) for the bounded-loop arc (WAKE-05): when true the watcher does NOT wake on blocked — it records the waypoint, waits for form resolution (form.replied / form.cancelled / permission.replied in-stream, API form poll as fallback), keeps listening until done, and emits exactly ONE wake for the whole blocked-to-done arc. Supported in watch_mode 'opencode' only; herdr rejects the flag."},
            "tree": {"type": "boolean", "default": False, "description": "Per-call opt-in (default false; no persistent config — D-02) for tree coverage (WAKE-10): when true the watch covers the session's FULL parentID descendant closure, resolved from ONE GET /session scan at arm time (no children route exists) and re-resolved in place on every session.created event. A sub-agent's done/blocked event then wakes THIS watch exactly once while the payload's session_id stays the root, and every wake carries an additive tree object {root, resolved, coverage, fired_session_id} — coverage is 'full' when the last scan parsed (0 descendants included) and 'degraded' when it failed, never a silent empty tree. Descendants older than 24h are excluded; the root is never in the swept set. Supported in watch_mode 'opencode' only; herdr rejects the flag."},
            "stale_after_ms": {"type": "integer", "default": 1800000, "description": "Liveness threshold in ms (clamp 1000..86400000), used ONLY when `until` contains `stale` (WAKE-11 / 10-05 / D-07). Age is `now - time.updated` (wall-clock epoch ms); a STRICTLY greater age wakes with status 'stale' + exit 2 and an additive stale object {age_ms, threshold_ms, last_updated, source}. OpenCode mode only — herdr rejects `stale`."},
            "poll": {"type": "boolean", "default": False, "description": "Issue #17: silent status-poll watchdog mode (default false — the SSE stream stays the default, byte-for-byte unchanged). GET-only, token-free: no LLM call, zero POSTs, nothing auto-answered (AF-7). Same wake vocabulary — terminal outcome (done, exit 0), a pending form/permission confirmed on TWO consecutive readable polls (blocked, exit 0, informational only), or stagnation (stale, exit 2: outcome null, time.busy still set, time.updated frozen past poll_stagnation_ms, no active child) — and every poll wake carries an additive `poll` tail {fingerprint (7 keys: outcome, time_busy, time_idle, time_updated, active_children, pending_forms, pending_permissions), reason, poll_count, gate_id?} appended last (after catchup/catchup_reason). Emits NOTHING while the fingerprint is unchanged or when a gate appears and disappears within one poll interval. Shares the watch registry with the SSE waiter: cross-mode dedup via the registry means SSE + poll watches on the same session id never double-wake. OpenCode mode only — herdr mode, tree and loop_through_blocked reject the flag. Per-watch parameters poll_base_s / poll_jitter_s / poll_stagnation_ms are stored in the watch's registry entry."},
            "poll_base_s": {"type": "number", "default": 15.0, "description": "Issue #17 poll-mode parameter: base poll interval in seconds (finite number 0.05..3600, default 15.0). Per-watch — stored in the watch's registry entry, never a shared constant. Ignored unless poll is true."},
            "poll_jitter_s": {"type": "number", "default": 15.0, "description": "Issue #17 poll-mode parameter: bounded random jitter in seconds (finite number 0..3600, default 15.0) — every poll interval lands in [poll_base_s, poll_base_s + poll_jitter_s], drawn per tick. Per-watch, stored in the registry entry. Ignored unless poll is true."},
            "poll_stagnation_ms": {"type": "integer", "default": 1800000, "description": "Issue #17 poll-mode parameter: stagnation threshold in ms (1000..86400000, default 1800000 = 30 minutes) — a wake fires when the session is busy with no active child and time.updated stays frozen strictly past this age. Per-watch, stored in the registry entry. Ignored unless poll is true."},
        },
        "required": [],
    },
}

CANCEL_WATCH_SCHEMA = {
    "type": "object",
    "description": "Cancel a watch waiter: marks the registry entry 'cancelled' FIRST (synchronous — a live waiter observes the mark at its next displacement check and exits 2 as a labeled non-event, no done wake), then probes the recorded pid with os.kill(pid, 0) and sends SIGTERM ONLY if the probe succeeds — a recycled pid is never signalled. Returns {status: cancelled|not_found|error, watch_id, pid, alive, signalled, already_cancelled, note}.",
    "parameters": {
        "type": "object",
        "properties": {
            "watch_id": {"type": "string", "description": "Registry key of the watch to cancel (charset ^[A-Za-z0-9_-]+$; default watch-<session_id> as issued by watch_session)"},
        },
        "required": ["watch_id"],
    },
}

LIST_WATCHES_SCHEMA = {
    "type": "object",
    "description": "List registered watch waiters: reads the local registry (watch_id -> entry) and reports each entry with an 'alive' flag from a non-delivering pid probe (os.kill(pid, 0)) — dead pids are reported, never hidden. Returns {status, count, watches, empty}; a corrupt or empty registry yields count 0 without raising.",
    "parameters": {
        "type": "object",
        "properties": {},
        "required": [],
    },
}

ONESHOT_SESSION_SCHEMA = {
    "type": "object",
    "description": "Run a one-shot task end-to-end: launch_session(prompt) → wait for done/blocked (herdr: blocking `herdr agent wait --until done --until blocked`; api mode: poll GET /session/{id} + pending forms) → extract the agent's final answer from the OpenCode session messages → close the agent's TAB in the shared bridge workspace (herdr mode only; workspace_closed alias kept) → return {status: ok|blocked|timeout, result, agent_name, session_id, workspace_id, tab_id, tab_closed, launch_mode, ...}. Use for fire-and-forget tasks where the answer is wanted in THIS tool call. For interactive/long-lived agents use launch_session + watch_session instead. If the agent blocks on a pending form, status=blocked and pending_forms lists it (answer separately via answer_form).",
    "parameters": {
        "type": "object",
        "properties": {
            "prompt": {"type": "string", "description": "Task for the one-shot agent (required). Sent via herdr agent prompt once ready."},
            "agent_name": {"type": "string", "description": "Agent name (^[a-z][a-z0-9_-]{0,31}$). Auto-generated as oneshot-<6 digits> when omitted."},
            "model": {"type": "string", "description": "Model to pass to opencode agent (best-effort)"},
            "reasoning_effort": {"type": "string", "description": "Reasoning effort (best-effort)"},
            "agent_args": {"type": "array", "items": {"type": "string"}, "description": "Args passed verbatim after `--`"},
            "cwd": {"type": "string", "description": "Optional workspace working directory (must exist)"},
            "timeout_ms": {"type": "integer", "default": 1800000, "description": "Total budget ms (clamp 1000..86400000): launch readiness + wait for done/blocked. On timeout the workspace is left open for inspection (status=timeout)."},
            "keep_workspace": {"type": "boolean", "default": False, "description": "If true, do not close the agent's herdr TAB after completion (debug/inspect the final pane output). The shared bridge workspace is never closed either way."},
        },
        "required": ["prompt"],
    },
}

PILOT_WORKFLOW_SCHEMA = {
    "type": "object",
    "description": "Pilot a GSD workflow launched via herdr: verify it launched or delegate a new session if stuck",
    "parameters": {
        "type": "object",
        "properties": {
            "workflow_name": {"type": "string", "description": "GSD workflow name (plain-text, opaque)"},
            "session_id": {"type": "string", "description": "OpenCode session id"},
            "agent_name": {"type": "string", "description": "Agent name to resolve via list_sessions"},
            "delegate_on_stuck": {"type": "boolean", "default": False},
            "max_wait_seconds": {"type": "number", "default": 30, "description": "wall-clock deadline (clamp 0.5..60)"},
        },
        "required": ["workflow_name"],
    },
}

READ_SESSION_MESSAGES_SCHEMA = {
    "type": "object",
    "description": "read_session_messages — read-only: retrieve a session's messages (transcript / history) via exactly one GET /session/{id}/message. Returns messages newest-first, synthetic idle rows and non assistant/user entries excluded, text parts verbatim. Modes: last_text_only=true returns only the newest assistant text ({status, session_id, text, created, message_id}, or {status: empty} when none); full mode (default) returns the newest-first list scoped by role and optionally decorated with per-message tool_parts via include_tool_parts=true; full_text=false yields a whitespace-collapsed single-line-safe view (never truncated). Read-only and GET-only: never writes, never prompts, never answers forms. Limitations: only the server's default first page is read; messages still held outside that page (e.g. not yet committed to the session store) are not included.",
    "parameters": {
        "type": "object",
        "properties": {
            "session_id": {"type": "string", "description": "OpenCode session id of the ses_... form (strict shape gate runs before any request; a herdr workspace/tab/pane id is not one)"},
            "limit": {"type": "integer", "default": 5, "description": "Number of newest messages returned; applied client-side after filtering (positive integer only; an explicit null resolves to the default 5)"},
            "role": {"type": "string", "default": "all", "description": "One of assistant | user | all — scopes full-mode results; last_text_only ignores it; unknown value is a structured error"},
            "last_text_only": {"type": "boolean", "default": False, "description": "true = return only the newest assistant text ({status, session_id, text, created, message_id}; structured {status: empty} when none)"},
            "include_tool_parts": {"type": "boolean", "default": False, "description": "true = decorate each full-mode message with tool_parts [{name, status}] (status from state.status, [] when tool-free); key absent when false"},
            "full_text": {"type": "boolean", "default": True, "description": "true = verbatim code points; false = whitespace-collapsed single-line-safe view (never truncated)"},
        },
        "required": ["session_id"],
    },
}
