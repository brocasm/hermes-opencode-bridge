import sys
from pathlib import Path
import pytest

PLUGIN_DIR = Path.home() / ".hermes" / "plugins" / "hermes-opencode-bridge"
sys.path.insert(0, str(PLUGIN_DIR))


@pytest.fixture
def fixture_service(tmp_path):
    p = tmp_path / "service.json"
    p.write_text('{"hostname":"127.0.0.1","password":"test-pw","env":{"X":"y"}}')
    return p
