"""Settings, read from environment variables only (plan step 0, decision D12). The app never prompts for a key.

If a model variable is missing the app still starts and runs in the "no AI explanation available" state (D9 P1).
"""

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from rca.core.constants import DEFAULT_LLM_MODEL, INVESTIGATOR_PORT_DEFAULT, LLM_ENV_VARS, WORLD_PORT_DEFAULT


class ConfigError(ValueError):
    """A setting is present but unusable (for example a port that is not a number)."""


def _port(environ: Mapping[str, str], name: str, default: int) -> int:
    raw = environ.get(name, "").strip()
    if not raw:
        return default
    try:
        port = int(raw)
    except ValueError:
        raise ConfigError(f"{name} must be a whole number, got {raw!r}") from None
    if not 0 <= port <= 65535:
        raise ConfigError(f"{name} must be between 0 and 65535, got {port}")
    return port


@dataclass(frozen=True)
class Settings:
    llm_api_key: str = field(default="", repr=False)  # never printed, not even by accident
    llm_base_url: str = ""
    llm_model: str = DEFAULT_LLM_MODEL
    llm_ca_cert: str = ""
    data_dir: Path = Path("./data")
    world_port: int = WORLD_PORT_DEFAULT
    investigator_port: int = INVESTIGATOR_PORT_DEFAULT
    display_tz: str = "UTC"
    demo_mode: bool = False
    simulator: bool = True  # RCA_SIMULATOR=0 starts the shop with no shoppers

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> "Settings":
        env = os.environ if environ is None else environ
        tz = env.get("RCA_DISPLAY_TZ", "").strip() or "UTC"
        try:
            ZoneInfo(tz)
        except (ZoneInfoNotFoundError, ValueError):
            raise ConfigError(f"RCA_DISPLAY_TZ is not a known time zone: {tz!r}") from None
        return cls(
            llm_api_key=env.get("LLM_API_KEY", "").strip(),
            llm_base_url=env.get("LLM_BASE_URL", "").strip().rstrip("/"),
            llm_model=env.get("LLM_MODEL", "").strip() or DEFAULT_LLM_MODEL,
            llm_ca_cert=env.get("LLM_CA_CERT", "").strip(),
            data_dir=Path(env.get("RCA_DATA_DIR", "").strip() or "./data"),
            world_port=_port(env, "RCA_WORLD_PORT", WORLD_PORT_DEFAULT),
            investigator_port=_port(env, "RCA_INVESTIGATOR_PORT", INVESTIGATOR_PORT_DEFAULT),
            display_tz=tz,
            demo_mode=env.get("RCA_DEMO_MODE", "").strip().lower() in {"1", "true", "yes"},
            simulator=env.get("RCA_SIMULATOR", "").strip().lower() not in {"0", "false", "no"},
        )

    @property
    def llm_configured(self) -> bool:
        return not self.missing_llm_variables()

    def missing_llm_variables(self) -> list[str]:
        present = {"LLM_API_KEY": self.llm_api_key, "LLM_BASE_URL": self.llm_base_url}
        return [name for name in LLM_ENV_VARS if not present[name]]

    @property
    def display_zone(self) -> ZoneInfo:
        return ZoneInfo(self.display_tz)

    @property
    def log_dir(self) -> Path:
        return self.data_dir / "logs"


def get_settings() -> Settings:
    """Read environment and private local model settings afresh; never inspect reviewer text."""
    from rca.core.model_settings import ModelSettingsError, read

    data_dir = Path(os.environ.get("RCA_DATA_DIR", "").strip() or "./data")
    try:
        local = read(data_dir)
        if local:
            from rca.core.model_settings import validate

            validate(local)
    except ModelSettingsError as exc:
        raise ConfigError(str(exc)) from exc
    return Settings.from_env({**local, **os.environ})
