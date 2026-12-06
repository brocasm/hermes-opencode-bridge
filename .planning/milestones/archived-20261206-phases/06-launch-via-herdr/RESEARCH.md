# Phase 6: Launch via herdr — Research

**Researched:** 2026-12-05
**Domain:** herdr CLI subprocess invocation from a Hermes Agent plugin (TUI-mode launch of OpenCode agents)
**Confidence:** HIGH (CLI syntax verified against installed herdr binary; test pattern mirrors existing phases)

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions / Auto-answered context (autonomous run)
- Infra/CLI phase.
- Deliverable: `launch_session` tool registered via register(ctx): spawns an OpenCode session/agent via `herdr` CLI (TUI mode) with agent/model/reasoning-effort params; launched session reachable via session.list.
- Runtime config from ~/.config/opencode/service.json — never hardcode.
- Plugin source at ~/.hermes/plugins/hermes-opencode-bridge/; tests at tests/test_launch_session.py.
- MVP tracer-first; TDD; live smoke opt-in.

### Deferred Ideas (OUT OF SCOPE)
- (none)
</user_constraints>

## Summary

Phase 6 adds `launch_session(agent, model, reasoning_effort, ...)`. The mechanism is NOT pure REST: it delegates to the `herdr` CLI subprocess which creates a pane/tab/workspace, starts an OpenCode agent inside that pane, and returns once the agent is detected. The plugin must invoke herdr as a subprocess (not via HTTP), capture stdout JSON, parse identifiers, and surface session reachability.

**Primary recommendation:** `launch_session` runs `herdr workspace create` (or `pane run`) → `herdr agent start <name> --kind opencode --pane <ID> -- <agent-args...>` via `subprocess.run(..., capture_output=True, text=True, timeout=...)`, parses JSON output, and returns `{status, session/agent name, pane_id, workspace_id, raw}`. Tests mock `subprocess.run`; live smoke is opt-in.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Tool registration | Hermes plugin host | — | register(ctx) |
| herdr CLI invocation | Plugin (subprocess) | herdr binary/server | TUI-mode launch, not REST |
| Agent/model/effort args | Plugin | herdr/opencode | pass through as agent-args |
| Session reachability check | HTTP client (httpx) | opencode serve | reuse Phase 2 list_sessions |

## Standard Stack

| Library | Version | Purpose |
|---------|---------|---------|
| stdlib `subprocess` | — | invoke herdr (no new deps) |
| stdlib `json` | — | parse herdr JSON output |
| pytest | 8.x (existing) | tests |

No new packages.

## Package Legitimacy Audit

No new external packages.

## Architecture Patterns

### Launch flow (verified against installed herdr)
1. `herdr --help` → herdr is a terminal workspace manager; commands talk to the current session socket.
2. Requires `HERDR_ENV=1` (the plugin runs inside a Herdr-managed pane). Check `os.environ.get("HERDR_ENV") == "1"` before invoking.
3. `herdr workspace create [--cwd PATH] [--label TEXT] [--env KEY=VALUE] [--no-focus]` → returns JSON with workspace id.
4. `herdr tab create --workspace <ID> [--cwd] [--label]` → returns JSON with tab id.
5. `herdr pane list --workspace <ID>` → returns panes; or `herdr pane split --current --direction down` to create a pane in current workspace.
6. `herdr agent start <NAME> --kind opencode --pane <ID> [--timeout MS] [-- <agent-args...>]` → starts an interactive agent in an existing pane at a shell prompt; blocks until the agent is detected; default timeout 30000ms, max 300000ms. Success = expected agent detected in the same terminal and ready for input. Names match `[a-z][a-z0-9_-]{0,31}` and must be unique among live agents.
7. Pass-through args after `--` forward to the agent executable (e.g. `opencode --model <model> --reasoning <effort>` — exact opencode flag syntax is NOT verified this session; confirm before hardcoding).

### Key CLI behaviors (verified)
- Most control commands return JSON. Read identifiers from JSON output, don't predict them.
- `agent start` is the blocking/readiness-wait step; it does not create layout (use pane/tab/workspace commands for that).
- `herdr agent list` / `herdr agent get <target>` / `herdr agent wait <target> --until STATUS [--timeout MS]` for post-launch verification.
- `agent wait --until done` is NOT proof of job completion (idle/done means ready for input; background tasks may still run).

### Anti-pattern
- Do NOT use `opencode serve` REST API to launch agents when launched from inside a Herdr pane — that's the pure-API path explicitly out of scope (bug #6573).

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Spawning OpenCode in a terminal | custom TUI spawn | herdr agent start | herdr validates agent identity/lifecycle |
| Pane/tab layout | custom tmux/herdr orchestration | herdr workspace/tab/pane commands | topology management |

## Common Pitfalls

1. **herdr not installed / HERDR_ENV missing** — check `shutil.which("herdr")` and `os.environ.get("HERDR_ENV")`; return structured error rather than crash.
2. **Herdr not running** — `herdr workspace create` fails if server socket absent; surface stderr + exit code.
3. **Blocking wait** — `agent start` can block up to 300s; always pass explicit `--timeout` and use `subprocess.run(timeout=...)`.
4. **Output parsing** — output is JSON but schemas vary by subcommand; always `json.loads` with try/except and fall back to raw stdout.
5. **Agent name collisions** — names must be unique among live agents and match the regex; generate unique names (e.g. timestamped) or surface herdr's error.
6. **exit codes** — herdr may return non-zero with stderr message; parse both streams, never assume success on exit 0 alone.
7. **Model/effort flags** — exact opencode CLI flags (`--model`, `--reasoning` or similar) are NOT verified this session; do not hardcode without confirmation. Launch tool should accept agent_args as passthrough rather than baking in flags.

## Code Examples

```python
import json, shutil, subprocess

def launch_session(params=None, **kwargs):
    params = params or {}
    agent_name = params.get("agent_name") or f"opencode-{int(time.time())}"
    kind = params.get("kind", "opencode")
    pane = params.get("pane_id")
    agent_args = params.get("agent_args", [])
    timeout_ms = int(params.get("timeout_ms", 30000))
    if shutil.which("herdr") is None:
        return json.dumps({"status": "error", "detail": "herdr not on PATH"})
    if os.environ.get("HERDR_ENV") != "1":
        return json.dumps({"status": "error", "detail": "not running inside Herdr pane"})
    try:
        proc = subprocess.run(
            ["herdr", "agent", "start", agent_name, "--kind", kind, "--pane", pane, "--timeout", str(timeout_ms), "--"] + agent_args,
            capture_output=True, text=True, timeout=timeout_ms/1000 + 5,
        )
    except subprocess.TimeoutExpired:
        return json.dumps({"status": "error", "detail": "agent start timed out"})
    return json.dumps({"status": "ok" if proc.returncode == 0 else "error",
                        "exit_code": proc.returncode, "stdout": proc.stdout, "stderr": proc.stderr})
```

## Testing Strategy

- Unit tests (`tests/test_launch_session.py`): monkeypatch `subprocess.run` (or plugin's subprocess seam) with a FakeProcess returning canned stdout/stderr/returncode. Cover: success, non-zero exit, herdr missing (which returns None), HERDR_ENV missing, TimeoutExpired, JSON parse failure.
- Live smoke: opt-in via env var (e.g. `HERMES_HERDR_SMOKE=1`); skipped by default. Uses real herdr to launch a throwaway agent and asserts `herdr agent list` output / session appears via HTTP `GET /session`.
- Mirror Phase 5 test pattern (monkeypatch + FakeClient).

## Environment Availability

| Dependency | Available | Version | Fallback |
|------------|-----------|---------|----------|
| herdr CLI | ✓ (in PATH) | installed | — |
| HERDR_ENV | ✗ in this shell | — | plugin must check at runtime |
| opencode serve | assumed running | — | — |

**Missing dependencies with no fallback:** HERDR_ENV must be set at runtime or the launch tool returns structured error.

## State of the Art

- herdr `agent start` blocks until agent ready (not fire-and-forget); use explicit timeouts.
- `agent wait --until done` is not proof of job completion.

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | Exact opencode CLI flags for model/reasoning effort | Architecture | Launch tool must pass agent_args as passthrough rather than hardcode |
| A2 | herdr workspace/tab/pane JSON output schema | Architecture | Parse JSON defensively, fall back to raw stdout |

## Open Questions

1. **Exact opencode launch flags** (`--model`, `--reasoning`, effort) — not verified this session. Planner should add a confirmation step or pass agent_args through unchanged.

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest 8.x (existing) |
| Quick run | `pytest tests/test_launch_session.py -x` |

### Phase Requirements → Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| LAUNCH-01 | Launch tool spawns agent via herdr | unit | `pytest tests/test_launch_session.py -x` | ❌ Wave 0 |

### Wave 0 Gaps
- tests/test_launch_session.py — covers LAUNCH-01

## Security Domain

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V5 Input Validation | yes | validate agent_name regex, agent_args list type |
| V2 Authentication | — | runtime service.json (Phase 1) |

## Sources

- Verified against installed herdr binary via --help (workspace, tab, pane, agent subcommands)
- Phase 5 RESEARCH.md / tools.py pattern

## Metadata
**Confidence breakdown:**
- CLI syntax: HIGH — verified against installed binary
- Test strategy: HIGH — mirrors existing phases
- OpenCode launch flags: LOW — not verified
**Research date:** 2026-12-05
**Valid until:** 30 days
