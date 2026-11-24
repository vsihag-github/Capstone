"""Model credentials are private, ignored, validated and live-reloadable."""

import os

import pytest

from rca.core.config import ConfigError, get_settings
from rca.core.model_settings import ModelSettingsError, read, write


@pytest.fixture
def values(tmp_path):
    cert = tmp_path / "cert.pem"
    cert.write_text("not a real cert")
    return {"LLM_API_KEY": "test-secret", "LLM_BASE_URL": "https://model.example/v1",
            "LLM_MODEL": "Qwen/Qwen3-8B", "LLM_CA_CERT": str(cert)}


def test_private_settings_are_loaded_without_restart_and_env_overrides(tmp_path, monkeypatch, values):
    data_dir = tmp_path / "data"
    monkeypatch.setenv("RCA_DATA_DIR", str(data_dir))
    path = write(data_dir, values)
    assert os.stat(path).st_mode & 0o777 == 0o600
    assert read(data_dir) == values
    assert get_settings().llm_configured and get_settings().llm_api_key == "test-secret"
    monkeypatch.setenv("LLM_MODEL", "override")
    assert get_settings().llm_model == "override"
    assert "test-secret" not in repr(get_settings())


def test_invalid_certificate_or_insecure_url_cannot_be_persisted(tmp_path, values):
    with pytest.raises(ModelSettingsError, match="HTTPS"):
        write(tmp_path, {**values, "LLM_BASE_URL": "http://model.example/v1"})
    with pytest.raises(ModelSettingsError, match="LLM_CA_CERT"):
        write(tmp_path, {**values, "LLM_CA_CERT": str(tmp_path / "missing")})
    assert not (tmp_path / "model-settings.json").exists()


def test_reject_public_file_and_symlink(tmp_path, monkeypatch, values):
    data_dir = tmp_path / "data"
    path = write(data_dir, values)
    monkeypatch.setenv("RCA_DATA_DIR", str(data_dir))
    path.chmod(0o644)
    with pytest.raises(ConfigError, match="chmod 600"):
        get_settings()
    path.unlink()
    external = tmp_path / "external.json"
    external.write_text("{}")
    path.symlink_to(external)
    with pytest.raises(ModelSettingsError, match="private regular file"):
        read(data_dir)
    with pytest.raises(ModelSettingsError, match="symlinked"):
        write(data_dir, values)
