---
created: 2026-12-06T22:30:00
title: Prevent throwaway wrapper scripts; add generic tool dispatcher
area: tooling
severity: minor
files:
  - plugin/tools.py
  - plugin/__init__.py
  - plugin/README.md
  - tests/
  - /root/.config/opencode/skills/hermes-opencode-bridge/SKILL.md (repo copy if vendored)
---

## Problem

Agents create one-off throwaway Python scripts in scratch to invoke existing bridge handlers instead of calling the Hermes tool or a generic entrypoint. Example observed (2026-12-06, gsd-pm scratch):

```py
import sys, json
sys.path.insert(0, '/root/.hermes/plugins/hermes-opencode-bridge')
import tools
name = sys.argv[1]
print(tools.close_session({"agent_name": name}))
```

Why this is bad:
- duplicates an already-registered Hermes tool (`close_session`) and bypasses tool schema/dispatch/logging;
- hardcodes install paths and assumes handler signature (`params` dict) — easy to get wrong (positional args fail with `'str' object has no attribute 'get'`);
- creates disposable script sprawl (`close_agent.py`, etc.) with no reuse/discoverability;
- hides the “supported” invocation path from future agents.

## Solution

TBD — define before implementation:
- **Rule (docs/skill):** never write throwaway wrapper scripts to call bridge/plugin handlers. Use the Hermes tool directly. For shell-only contexts, use one generic dispatcher command (no new file).
- **Generic dispatcher (single entrypoint):** extend `plugin/tools.py` `__main__` beyond `watch` with a generic subcommand, e.g. `python tools.py call <tool_name> --json '{"agent_name":"..."}'` (or `--params-file`). Dispatches to registered handlers by name; returns JSON; no per-call scripts.
- **Tool-first guidance:** update `hermes-opencode-bridge` SKILL.md / README with an explicit pitfall + the canonical invocation forms (Hermes tool > `tools.py call ...` > never throwaway script).
- **Parity with existing pattern:** `watch` is already the right generic detached subcommand model; `call` generalizes it for non-detached one-shot handler invocation.
- **Guardrail (optional):** a small test or lint note asserting the dispatcher supports registered tool names; doc check in skill.

## Scope note (milestone v1.1)

Candidate for v1.1 "Session Wake & Resume" as operator-ergonomics guardrail (small, prevents supervision drift). To be confirmed during requirements/plan: either fold into an existing tooling/watcher plan or track as a small standalone plan.
