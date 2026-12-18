import logging

import pytest

from approval_gate.protocol import ProtocolError, parse_request
from approval_gate.risk import RiskPolicy

from conftest import demo_request

CONFIG = """
default = "medium"
[services.demo]
risk = "low"
actions.export = "high"
[services."calendar.work"]
risk = "high"
"""


@pytest.fixture
def policy(tmp_path):
    path = tmp_path / "risk.toml"
    path.write_text(CONFIG)
    return RiskPolicy(path)


def test_action_beats_service_beats_default(policy):
    assert policy.level("demo", "export") == "high"
    assert policy.level("demo", "read") == "low"
    assert policy.level("calendar.work", "read") == "high"
    assert policy.level("other", "read") == "medium"


def test_hint_can_raise_but_not_lower(policy):
    assert policy.level("demo", "read", "high") == "high"
    assert policy.level("demo", "export", "low") == "high"
    assert policy.level("other", "read", "low") == "medium"


def test_missing_file_means_medium(tmp_path):
    assert RiskPolicy(tmp_path / "none.toml").level("demo", "read") == "medium"
    assert RiskPolicy(None).level("demo", "read", "high") == "high"


@pytest.mark.parametrize("text", ["default = 'extreme'", "[services.demo]\nrisk = 3",
                                  "services = 1", "not toml ===",
                                  "[services.demo]\nactions.read = 'none'"])
def test_bad_file_means_medium_with_a_warning(tmp_path, caplog, text):
    path = tmp_path / "risk.toml"
    path.write_text(text)
    with caplog.at_level(logging.WARNING, "approval_gate"):
        assert RiskPolicy(path).level("demo", "read") == "medium"
    assert "ignoring" in caplog.text


def test_file_is_reread_when_it_changes(tmp_path):
    import os
    path = tmp_path / "risk.toml"
    path.write_text('default = "low"')
    p = RiskPolicy(path)
    assert p.level("demo", "read") == "low"
    path.write_text('default = "high"')
    st = path.stat()
    os.utime(path, (st.st_atime, st.st_mtime + 10))
    assert p.level("demo", "read") == "high"


def test_request_risk_hint_is_validated():
    assert parse_request(demo_request(risk="high")).risk == "high"
    assert parse_request(demo_request()).risk is None
    assert "risk" not in parse_request(demo_request()).to_json()
    with pytest.raises(ProtocolError):
        parse_request(demo_request(risk="extreme"))
