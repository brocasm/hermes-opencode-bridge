import sys
from pathlib import Path

PLUGIN_DIR = Path.home() / ".hermes" / "plugins" / "hermes-opencode-bridge"
sys.path.insert(0, str(PLUGIN_DIR))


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
    assert len(calls) == 10
    assert calls[0]["name"] == "health_check"
    assert callable(calls[0]["handler"])
    assert calls[1]["name"] == "list_sessions"
    assert callable(calls[1]["handler"])
    assert calls[2]["name"] == "list_pending_forms"
    assert callable(calls[2]["handler"])
    assert calls[3]["name"] == "answer_form"
    assert callable(calls[3]["handler"])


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
    assert calls[8]["name"] == "oneshot_session"
    assert callable(calls[8]["handler"])
