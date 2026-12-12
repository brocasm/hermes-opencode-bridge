import sys
from pathlib import Path

# Plugin source lives in the repo (plugin/) and is the source of truth; the
# installed copy under ~/.hermes/plugins is a deployment of it. Import
# repo-first so tests always exercise the committed code.
REPO_PLUGIN_DIR = Path(__file__).resolve().parents[1] / "plugin"
INSTALLED_PLUGIN_DIR = Path.home() / ".hermes" / "plugins" / "hermes-opencode-bridge"
PLUGIN_DIR = REPO_PLUGIN_DIR if REPO_PLUGIN_DIR.is_dir() else INSTALLED_PLUGIN_DIR
sys.path.insert(0, str(PLUGIN_DIR))

# Repo-first imports so identity assertions below compare against the same
# module objects plugin/__init__.py resolves (conftest.py does the same).
import schemas  # noqa: E402
import tools  # noqa: E402


def test_plugin_yaml_exists():
    p = PLUGIN_DIR / "plugin.yaml"
    assert p.exists()
    text = p.read_text()
    assert "hermes-opencode-bridge" in text


def test_register_exposes_tool():
    import importlib.util
    spec = importlib.util.spec_from_file_location("h_init", PLUGIN_DIR / "__init__.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert callable(mod.register)

    calls = []

    class FakeCtx:
        def register_tool(self, **kwargs):
            calls.append(kwargs)

    mod.register(FakeCtx())
    # DOE-08/AC8 (phase 14) supersedes the phase-10 D-02 "12 tools" lock:
    # read_session_messages is the 13th registered tool (permission tools
    # stay CLI-only, never registered). The deploy gate asserts this count.
    assert len(calls) == 13
    assert calls[0]["name"] == "health_check"
    assert callable(calls[0]["handler"])
    assert calls[1]["name"] == "list_sessions"
    assert callable(calls[1]["handler"])
    assert calls[2]["name"] == "list_pending_forms"
    assert callable(calls[2]["handler"])
    assert calls[3]["name"] == "answer_form"
    assert callable(calls[3]["handler"])
    # Phase 14-01 addition (DOE-01): the 13th registration wires the new
    # schema + handler verbatim.
    assert calls[12]["name"] == "read_session_messages"
    assert callable(calls[12]["handler"])
    assert calls[12]["handler"] is tools.read_session_messages
    assert calls[12]["schema"] is schemas.READ_SESSION_MESSAGES_SCHEMA


def test_register_exposes_subscribe_events():
    import importlib.util
    spec = importlib.util.spec_from_file_location("h_init2", PLUGIN_DIR / "__init__.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    calls = []

    class FakeCtx:
        def register_tool(self, **kwargs):
            calls.append(kwargs)

    mod.register(FakeCtx())
    assert calls[4]["name"] == "subscribe_events"
    assert callable(calls[4]["handler"])
    assert calls[6]["name"] == "watch_session"
    assert callable(calls[6]["handler"])
    assert calls[7]["name"] == "close_session"
    assert callable(calls[7]["handler"])
    # Phase 10-02 additions (D-02): registered right after the watch pair.
    assert calls[8]["name"] == "cancel_watch"
    assert callable(calls[8]["handler"])
    assert calls[9]["name"] == "list_watches"
    assert callable(calls[9]["handler"])
    assert calls[10]["name"] == "oneshot_session"
    assert callable(calls[10]["handler"])
