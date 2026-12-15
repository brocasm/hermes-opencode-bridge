import sys
from pathlib import Path

# Plugin source lives in the repo (plugin/) and is the source of truth; the
# installed copy under ~/.hermes/plugins is a deployment of it. Import
# repo-first so tests always exercise the committed code.
REPO_PLUGIN_DIR = Path(__file__).resolve().parents[1] / "plugin"
INSTALLED_PLUGIN_DIR = Path.home() / ".hermes" / "plugins" / "hermes-opencode-bridge"
PLUGIN_DIR = REPO_PLUGIN_DIR if REPO_PLUGIN_DIR.is_dir() else INSTALLED_PLUGIN_DIR
sys.path.insert(0, str(PLUGIN_DIR))

import schemas  # noqa: E402

# D-06: EXPLICIT 14-name list — a 15th tool without the wrapper also fails
# this guard, and the list is auditable in review. Never dir()/introspection
# for the shape enumeration itself.
SCHEMA_NAMES = (
    "HEALTH_CHECK_SCHEMA", "SESSION_SCHEMA", "FORM_SCHEMA", "ANSWER_SCHEMA",
    "SUBSCRIBE_EVENTS_SCHEMA", "LAUNCH_SESSION_SCHEMA", "PROMPT_SESSION_SCHEMA",
    "CLOSE_SESSION_SCHEMA", "WATCH_SESSION_SCHEMA", "CANCEL_WATCH_SCHEMA",
    "LIST_WATCHES_SCHEMA", "ONESHOT_SESSION_SCHEMA", "PILOT_WORKFLOW_SCHEMA",
    "READ_SESSION_MESSAGES_SCHEMA",
)


def test_all_14_schemas_have_parameters_wrapper():
    # D-01/D-02/D-04 + issue #16: the Hermes registry validates and projects
    # schema["parameters"] verbatim; a schema WITHOUT the parameters wrapper
    # registers silently and the Anthropic path substitutes _EMPTY_SCHEMA,
    # leaving the model with no argument schema (malformed JSON on long /
    # non-ASCII payloads). Every schema — empty ones included (D-02, no
    # per-tool exception) — must serve the wrapper shape:
    # {"type": "object", "description": str,
    #  "parameters": {"type": "object", "properties": dict, "required": list}}
    assert len(SCHEMA_NAMES) == 14
    for name in SCHEMA_NAMES:
        s = getattr(schemas, name)
        assert isinstance(s, dict), name
        assert s["type"] == "object", name
        assert isinstance(s.get("parameters"), dict), name
        assert s["parameters"].get("type") == "object", name
        assert isinstance(s["parameters"].get("properties"), dict), name
        assert isinstance(s["parameters"].get("required"), list), name
        assert isinstance(s.get("description"), str) and s["description"], name


def test_14_name_list_is_exact():
    # D-06: the explicit list pins the exact exported set — unique, every
    # name exists as a *_SCHEMA constant, no extra or missing name.
    assert len(SCHEMA_NAMES) == len(set(SCHEMA_NAMES))
    for name in SCHEMA_NAMES:
        assert name.endswith("_SCHEMA"), name
        assert hasattr(schemas, name), name
    exposed = {n for n in dir(schemas) if n.endswith("_SCHEMA")}
    assert exposed == set(SCHEMA_NAMES)


def test_answer_schema_content_identity():
    # D-04 content-identity lock: the re-shape moves content under
    # parameters but must not drop or alter anything. Plan 16-02 adds the
    # ONE sanctioned D-08 property `answers_file` (optional string, NOT
    # required); every other pin below is unchanged.
    p = schemas.ANSWER_SCHEMA["parameters"]["properties"]
    assert set(p) == {"session_id", "form_id", "answers", "answers_file",
                      "escalate", "recommendation", "reason"}
    assert schemas.ANSWER_SCHEMA["parameters"]["required"] == ["session_id",
                                                               "form_id"]
    assert p["answers_file"]["type"] == "string"
    assert "answers_file" not in schemas.ANSWER_SCHEMA["parameters"]["required"]
    assert p["session_id"]["type"] == "string"
    assert p["form_id"]["type"] == "string"
    assert p["answers"]["type"] == "object"
    assert p["escalate"]["type"] == "boolean"
    assert p["escalate"]["default"] is False
    assert p["recommendation"]["type"] == "string"
    assert p["reason"]["type"] == "string"


def test_prompt_session_schema_content_identity():
    # D-04 content-identity lock for the TGATE-01 path. Plan 16-02 adds the
    # ONE sanctioned D-08 property `prompt_file` (optional string, NOT
    # required); every other pin below is unchanged.
    p = schemas.PROMPT_SESSION_SCHEMA["parameters"]["properties"]
    assert set(p) == {"agent_name", "session_id", "prompt", "prompt_file",
                      "settle_timeout_ms"}
    assert schemas.PROMPT_SESSION_SCHEMA["parameters"]["required"] == ["prompt"]
    assert p["prompt_file"]["type"] == "string"
    assert "prompt_file" not in schemas.PROMPT_SESSION_SCHEMA["parameters"]["required"]
    assert p["prompt"]["type"] == "string"
    # The prompt is documented as the verbatim instruction (multi-line safe).
    assert "verbatim" in p["prompt"]["description"]
    assert p["settle_timeout_ms"]["type"] == "integer"
    assert p["settle_timeout_ms"]["default"] == 3000
    assert p["agent_name"]["type"] == "string"
    assert p["session_id"]["type"] == "string"
