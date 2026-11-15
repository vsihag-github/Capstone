"""Settings come from the environment only and never prompt (plan step 0, D12, D9 P1)."""

import pytest

from rca.core.config import ConfigError, Settings


def test_defaults_with_an_empty_environment():
    s = Settings.from_env({})
    assert s.llm_model == "Qwen/Qwen3-8B"
    assert (s.world_port, s.investigator_port) == (8100, 8200)
    assert str(s.data_dir) == "data" and s.display_tz == "UTC" and not s.demo_mode


def test_nothing_configured_means_the_no_ai_state_not_a_crash():
    s = Settings.from_env({})
    assert not s.llm_configured
    assert s.missing_llm_variables() == ["LLM_API_KEY", "LLM_BASE_URL"]


def test_configured_when_key_and_url_are_present():
    s = Settings.from_env({"LLM_API_KEY": "k", "LLM_BASE_URL": "https://host:1/v1/"})
    assert s.llm_configured and s.missing_llm_variables() == []
    assert s.llm_base_url == "https://host:1/v1"  # a trailing slash is dropped


def test_only_the_missing_variable_is_named():
    assert Settings.from_env({"LLM_API_KEY": "k"}).missing_llm_variables() == ["LLM_BASE_URL"]


def test_every_setting_can_be_overridden():
    s = Settings.from_env(
        {
            "LLM_MODEL": "m",
            "LLM_CA_CERT": "/c.crt",
            "RCA_DATA_DIR": "/tmp/x",
            "RCA_WORLD_PORT": "9001",
            "RCA_INVESTIGATOR_PORT": "9002",
            "RCA_DISPLAY_TZ": "Asia/Kolkata",
            "RCA_DEMO_MODE": "1",
        }
    )
    assert (s.llm_model, s.llm_ca_cert, str(s.data_dir)) == ("m", "/c.crt", "/tmp/x")
    assert (s.world_port, s.investigator_port, s.display_tz, s.demo_mode) == (9001, 9002, "Asia/Kolkata", True)
    assert str(s.display_zone) == "Asia/Kolkata"
    assert str(s.log_dir) == "/tmp/x/logs"


def test_the_key_never_appears_in_the_repr():
    s = Settings.from_env({"LLM_API_KEY": "super-secret-key-123"})
    assert "super-secret-key-123" not in repr(s) and "super-secret-key-123" not in str(s)


@pytest.mark.parametrize(
    "name,value",
    [
        ("RCA_WORLD_PORT", "abc"),
        ("RCA_INVESTIGATOR_PORT", "70000"),
        ("RCA_DISPLAY_TZ", "Mars/Base"),
    ],
)
def test_unusable_values_fail_loudly(name, value):
    with pytest.raises(ConfigError, match=name):
        Settings.from_env({name: value})
