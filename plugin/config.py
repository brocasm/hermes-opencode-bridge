"""Service config loading for hermes-opencode-bridge.

Discovery order (see .planning/bugs/2026-12-05-live-smoke-herdr-envelope.md):
1. HERMES_OPENCODE_PORT env knob (port only)
2. ~/.local/state/opencode/service.json — written by `opencode serve`;
   shape: {"id","version","url":"http://0.0.0.0:<port>","pid","password"}
   (wildcard bind hosts are rewritten to 127.0.0.1)
3. ~/.config/opencode/service.json — hostname/password/env only, no port
   (last-resort fallback; DEFAULT_PORT applies)

Credentials are read at runtime from these files, never hardcoded, never
logged and never echoed (repr() is masked on every config model).
"""
import json
import os
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from pydantic import BaseModel, Field

DEFAULT_SERVICE_JSON = Path.home() / ".config" / "opencode" / "service.json"
STATE_SERVICE_JSON = Path.home() / ".local" / "state" / "opencode" / "service.json"
DEFAULT_PORT = 4096
_WILDCARD_HOSTS = {"0.0.0.0", "::", "*", ""}

LAUNCH_MODES = ("herdr", "api")
DEFAULT_API_AGENT = "build"

# herdr launch topology: ONE shared bridge workspace (label below) holding
# one tab per launched agent (tab label == agent_name). The workspace is
# never closed by the bridge; finished tasks close their tab. Tabs whose
# agent has been idle/done longer than the TTL are garbage-collected (the
# OpenCode session itself is governed by OpenCode's own config).
BRIDGE_WORKSPACE_LABEL = "hermes-bridge"
IDLE_TAB_TTL_MS = 24 * 60 * 60 * 1000


def resolve_bridge_workspace_label() -> str:
    raw = (os.environ.get("HERMES_BRIDGE_WORKSPACE") or "").strip()
    return raw or BRIDGE_WORKSPACE_LABEL


def resolve_idle_tab_ttl_ms() -> int:
    raw = (os.environ.get("HERMES_IDLE_TAB_TTL_MS") or "").strip()
    try:
        return int(raw) if raw else IDLE_TAB_TTL_MS
    except ValueError:
        return IDLE_TAB_TTL_MS


def resolve_api_agent() -> str:
    """OpenCode agent name for api-mode launches (issue #4).

    POST /session's ``agent`` must be an EXISTING OpenCode agent name
    (verified live 2026-12-06: an arbitrary label like ``hermes-foo``
    is accepted at creation but the first prompt ends with
    ``outcome: failed`` and zero tokens — the server cannot run an
    unknown agent). ``HERMES_API_AGENT`` overrides; default ``build``.
    This is independent of the caller's logical ``agent_name`` (a
    bridge-level label), which api mode cannot honor as an agent name.
    """
    raw = (os.environ.get("HERMES_API_AGENT") or "").strip()
    return raw or DEFAULT_API_AGENT


def resolve_launch_mode() -> tuple[str, str | None]:
    """Resolve the session-launch mode (issue #4).

    ``HERMES_LAUNCH_MODE=api`` selects the REST-native launch (no herdr);
    anything else — unset, empty, or an invalid value — falls back to
    ``"herdr"`` (the default: herdr TUI launch avoids the OpenCode
    subagent shell-tool freeze seen with REST-only creation, upstream
    bug #6573). Returns ``(mode, note)`` where ``note`` is set only when
    the env value was present but invalid (so callers can surface it
    instead of silently ignoring the operator's intent).
    """
    raw = os.environ.get("HERMES_LAUNCH_MODE")
    if raw is None or raw.strip() == "":
        return "herdr", None
    mode = raw.strip().lower()
    if mode in LAUNCH_MODES:
        return mode, None
    return "herdr", (f"HERMES_LAUNCH_MODE={raw!r} is not one of {LAUNCH_MODES}; "
                     "falling back to 'herdr'")


class ServiceConfig(BaseModel):
    hostname: str
    password: str
    env: dict[str, str] = Field(default_factory=dict)

    def __repr__(self) -> str:  # never leak the password
        return f"ServiceConfig(hostname={self.hostname!r}, env={self.env!r}, password='***')"


class StateServiceConfig(BaseModel):
    """~/.local/state/opencode/service.json shape (password masked in repr)."""
    id: str | None = None
    version: str | None = None
    url: str | None = None
    pid: int | None = None
    password: str

    def __repr__(self) -> str:  # never leak the password
        return (f"StateServiceConfig(url={self.url!r}, id={self.id!r}, "
                f"version={self.version!r}, password='***')")


class ResolvedService(BaseModel):
    """Fully-resolved service location; password masked in repr."""
    host: str
    port: int
    password: str
    source: str  # provenance only: "env-port" | "state-url" | "config-fallback"

    def __repr__(self) -> str:  # never leak the password
        return f"ResolvedService(host={self.host!r}, port={self.port}, source={self.source!r}, password='***')"


class ServiceDiscoveryError(RuntimeError):
    """Raised when no usable service config can be resolved."""


def load_config(path: str | Path | None = None) -> ServiceConfig:
    """Load and validate ~/.config/opencode/service.json. Defaults to the live path."""
    src = Path(path) if path is not None else DEFAULT_SERVICE_JSON
    raw: Any = src.read_text(encoding="utf-8")
    data = json.loads(raw)
    return ServiceConfig.model_validate(data)


def load_state_config(path: str | Path | None = None) -> StateServiceConfig:
    """Load and validate ~/.local/state/opencode/service.json (the `opencode serve` state file)."""
    src = Path(path) if path is not None else STATE_SERVICE_JSON
    raw: Any = src.read_text(encoding="utf-8")
    data = json.loads(raw)
    return StateServiceConfig.model_validate(data)


def _rewrite_host(host: str | None) -> str:
    """Rewrite wildcard bind addresses (0.0.0.0, ::) to loopback."""
    h = (host or "").strip().strip("[]")
    if h in _WILDCARD_HOSTS:
        return "127.0.0.1"
    return h


def _url_host_port(url: str) -> tuple[str, int]:
    parsed = urlparse(url if "://" in url else f"http://{url}")
    host = _rewrite_host(parsed.hostname)
    try:
        port = parsed.port or DEFAULT_PORT
    except ValueError:
        port = DEFAULT_PORT
    return host, port


def resolve_service(env_port: str | int | None = None,
                    state_path: str | Path | None = None,
                    config_path: str | Path | None = None) -> ResolvedService:
    """Resolve host/port/password for the OpenCode serve API.

    Order: HERMES_OPENCODE_PORT env → state-file url (wildcard rewritten to
    127.0.0.1) → config-file fallback (no port; DEFAULT_PORT). The password
    comes from the state file when present, else the config file. Raises
    ServiceDiscoveryError when nothing usable is found. Never logs the password.
    """
    if env_port is None:
        env_port = os.environ.get("HERMES_OPENCODE_PORT")

    state = None
    state_err = None
    try:
        state = load_state_config(state_path)
    except FileNotFoundError:
        pass
    except Exception as e:
        state_err = str(e)

    cfg = None
    cfg_err = None
    try:
        cfg = load_config(config_path)
    except FileNotFoundError:
        pass
    except Exception as e:
        cfg_err = str(e)

    password = (state.password if state else None) or (cfg.password if cfg else None)
    if not password:
        raise ServiceDiscoveryError(
            "no service.json with a password found "
            f"(state={state_path if state_path is not None else STATE_SERVICE_JSON}"
            f"{'; ' + state_err if state_err else ''}; "
            f"config={config_path if config_path is not None else DEFAULT_SERVICE_JSON}"
            f"{'; ' + cfg_err if cfg_err else ''})"
        )

    if env_port not in (None, ""):
        try:
            return ResolvedService(host="127.0.0.1", port=int(env_port),
                                   password=password, source="env-port")
        except (TypeError, ValueError):
            pass  # invalid env value → fall through to the state file url

    if state is not None and state.url:
        host, port = _url_host_port(state.url)
        return ResolvedService(host=host, port=port, password=password, source="state-url")

    if cfg is not None:
        return ResolvedService(host=_rewrite_host(cfg.hostname), port=DEFAULT_PORT,
                               password=password, source="config-fallback")

    raise ServiceDiscoveryError("no service config available (no state url, no config file)")
