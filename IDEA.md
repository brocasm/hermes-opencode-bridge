# IDEA — hermes-opencode-bridge

> Input for GSD init (/gsd-new-project --auto @IDEA.md). Consolidated from the brainstorming map (brainstorming/MAP-OF-CONCEPTS.md), 2026-12-04.

## Goal

Build a **Python plugin for Hermes Agent** — the hermes-opencode-bridge — that lets Hermes orchestrate OpenCode finely as an external orchestrator:

- Launch new sessions/agents via **herdr CLI (TUI mode)** — pure API launch is broken (REST API subagent-hang bug #6573)
- Pilot the launched session via **HTTP API** (session.list, form.list, form.reply, event.subscribe)
- Answer "ask user" questions from OpenCode: read the question, reason about it (via OpenViking memories + in-flight projects), and decide to answer it itself or escalate to the user with a sourced, argued recommendation
- Pilot GSD workflows: launch the phase, verify it went well (e.g., check review-plan actually launched), and delegate a new OpenCode session if an expected step is missing (or a step is stuck — restart the service/agent). OpenCode itself does the subagent patching and all other internal execution.

**Vision**: a mode of advanced automatic GSD piloting — Hermes pilots and thinks at certain steps rather than just launching.

## Reference anchors (empirically validated 2026-12-04 on the local service, OpenCode v2.4.3)

- OpenCode runs a shared local background service (`opencode serve`), HTTP API under the `/api` prefix, Basic auth (username `opencode`, password read from `~/.config/opencode/service.json` at runtime — never hardcoded).
- Exposing on `0.0.0.0`: service reads `password` from `service.json`; Hermes does `Service.discover`-style lookup or reads `service.json` and injects `Authorization: Basic <base64("opencode:<password>")>`.

## API contract (validated empirically)

| Operation | Shape | Status |
|---|---|---|
| `session.list` | returns sessions with agent/model/outcome/tokens/location | verified |
| `session.create` | `{agent, model: {providerID, id, variant}}` — `model.id` required (not `modelID`); `location: {directory}` | verified for basic create; **broken for subagent-heavy launches** (REST hang bug #6573) — launch via herdr instead |
| `session.prompt` | `{text}` — base prompt (NOT recommended for GSD) | verified |
| `session.command` | `{name, text}` — the right primitive for named GSD commands (e.g. `gsd-help`) | verified for basic use; **API-launched sessions hang on subagent spawn (bug #6573) — prefer launch via herdr** |
| `session.form.list` | returns pending forms with fields/options — ask-user source | verified |
| `session.form.reply` | `{answer: {field_key: value}}` — resolves a pending form | verified |
| `form.list` | global list of pending forms (location-scoped) | verified (empty) |
| `command.list` | returns registered commands (gsd-* etc.) | verified |
| `event.subscribe` | streaming SSE — no `event.list`. Events: `server.connected`, `session.created`, `session.status`, `session.idle`, `session.execution.*`, `session.step.*`, `session.text.delta`, `session.reasoning.delta`, `session.tool.*`, `form.created/replied/cancelled`, `permission.asked`. Volatile (no replay); single-type `types=` param (comma-separated → 400) | verified live 2026-12-04 |

**Do NOT send GSD slash commands as the prompt text** — OpenCode treats `/gsd-capture` as plain text and does not launch the GSD workflow. Hermes must resolve and launch via `session.command` (name + text).

## Key decisions (validated by the interview)

1. **Bridge = plugin Python for Hermes Agent** (brownfield-light skeleton modeled on hermes-opencode-plugin: manifest + `__init__.py` + self-contained logic + SKILL.md + tests).
2. **Transport — split by phase.** **Launch** new sessions/agents via **herdr CLI (TUI mode)** — see below for why. **Pilot** the launched session via **HTTP direct** (`opencode serve`, `/api`): `session.list`, `session.form.list/reply`, `event.subscribe` (SSE). Fallback CLI (`opencode run`, `opencode service`) for one-shot calls. No tmux.

**Why herdr for launch (decision 2026-12-05)**: sessions launched via pure REST API hang when a subagent is spawned — OpenCode REST API issue #6573 (REST-only, TUI-unaffected; same prompt works via CLI). TUI launch avoids the bug; API piloting stays for observability and interaction.
3. **Orchestrator contract**: Hermes = launch/verify/delegate. OpenCode + GSD = execution engine. Hermes does NOT replace GSD internals.
4. **GSD piloting**: launch the phase, check the expected step actually launched, delegate a new session for missing steps. No fine-grained phase control.
5. **Ask-user flow**: read via `session.form.list`, reason via OpenViking + active projects, reply via `session.form.reply` with `{answer: {field_key: value}}`; escalate (with sourced recommendation) if Hermes cannot resolve confidently.
6. **Test strategy**: real tests on the actual local installation, in a throwaway directory (or a Docker container if isolation demands it); Hermes picks local vs. container. No fake/mock-test path for the core flows.
7. **Package name**: `hermes-opencode-bridge` for both repo and plugin.
8. **Pre-init delegation rule**: before GSD init, the first phases and research are delegated to the correct model via model-aware-delegation, with parallelization disabled (sequential), fine granularity (per task, not per wave).
9. **GSD init target**: `/gsd-new-project --auto @IDEA.md` — launched via **herdr** (CLI/TUI session), not pure API, because API-launched sessions hang on subagent spawn (bug #6573). Hermes pilots the launched session via API.

## Open questions (carried into Phase 1 — to resolve during the spike)

1. Event stream shape — what events actually arrive via `event.subscribe`; `server.connected` marker + filtered types.
2. Permission/consent flow — confirm the bridge does not bypass OpenCode's consent prompts.
3. Detection of an expected step (e.g. review-plan) from a live session — exact method (session outcome / events / explicit state?).
4. OpenViking scope for ask-user reasoning (which memories to consult).
5. Ordering of fallbacks and error handling (abort, disconnect, reconnect).

## Out of scope

- Do not rewrite GSD phases or reimplement GSD.
- Do not bypass OpenCode's permission system.
- Do not use tmux.
