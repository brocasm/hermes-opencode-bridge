import pytest
from pydantic import ValidationError
import config


def test_load_fixture(fixture_service):
    cfg = config.load_config(fixture_service)
    assert cfg.hostname == "127.0.0.1"
    assert cfg.password == "test-pw"
    assert cfg.env == {"X": "y"}


def test_missing_password_raises(tmp_path):
    p = tmp_path / "service.json"
    p.write_text('{"hostname":"127.0.0.1"}')
    with pytest.raises(ValidationError):
        config.load_config(p)
