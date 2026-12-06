"""httpx client for the OpenCode serve API.

base_url: http://<host>:<port>/api
auth: Basic ("opencode", pw) — username is a constant; password resolved at
runtime (never logged). Host/port/password discovery lives in
config.resolve_service: HERMES_OPENCODE_PORT env →
~/.local/state/opencode/service.json url (0.0.0.0 rewritten to 127.0.0.1) →
~/.config/opencode/service.json fallback (no port; DEFAULT_PORT).
"""
import httpx

try:
    from . import config as _config
except ImportError:  # direct import
    import config as _config

AUTH_USERNAME = "opencode"

# Backwards-compatible alias; discovery defaults live in config.py now.
DEFAULT_PORT = _config.DEFAULT_PORT


def build_client(port: int | None = None, timeout: float = 10.0) -> httpx.Client:
    svc = _config.resolve_service(env_port=port)
    return httpx.Client(
        base_url=f"http://{svc.host}:{svc.port}/api",
        auth=(AUTH_USERNAME, svc.password),
        timeout=timeout,
    )
