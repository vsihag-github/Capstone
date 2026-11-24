"""Local, git-ignored model settings; never load credentials from incident or review evidence."""

import json
import os
import stat
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

FIELDS = ("LLM_API_KEY", "LLM_BASE_URL", "LLM_MODEL", "LLM_CA_CERT")


class ModelSettingsError(ValueError):
    pass


def path_for(data_dir: Path) -> Path:
    return data_dir / "model-settings.json"


def read(data_dir: Path) -> dict[str, str]:
    path = path_for(data_dir)
    if not path.exists():
        return {}
    if not path.is_file() or path.is_symlink() or stat.S_IMODE(path.stat().st_mode) & 0o077:
        raise ModelSettingsError("model settings must be a private regular file (chmod 600) inside data/")
    try:
        values = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, OSError) as exc:
        raise ModelSettingsError("model settings file is unreadable or invalid JSON") from exc
    if not isinstance(values, dict) or any(key not in FIELDS or not isinstance(value, str) for key, value in values.items()):
        raise ModelSettingsError("model settings must contain only supported string fields")
    return values


def validate(values: dict[str, str]) -> None:
    url = urlsplit(values.get("LLM_BASE_URL", ""))
    if url.scheme != "https" or not url.hostname or url.username or url.password or url.query or url.fragment:
        raise ModelSettingsError("LLM_BASE_URL must be an HTTPS endpoint without credentials, query or fragment")
    if not values.get("LLM_API_KEY", "").strip():
        raise ModelSettingsError("LLM_API_KEY is required")
    cert = values.get("LLM_CA_CERT", "")
    if cert and (not Path(cert).is_file() or not os.access(cert, os.R_OK)):
        raise ModelSettingsError("LLM_CA_CERT must be an existing readable file")


def write(data_dir: Path, values: dict[str, str]) -> Path:
    validate(values)
    data_dir.mkdir(parents=True, exist_ok=True)
    if data_dir.is_symlink():
        raise ModelSettingsError("data directory must not be a symlink")
    path = path_for(data_dir)
    if path.is_symlink():
        raise ModelSettingsError("refusing to replace a symlinked model settings file")
    fd, temporary = tempfile.mkstemp(prefix=".model-settings-", dir=data_dir)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            os.fchmod(stream.fileno(), 0o600)
            json.dump(values, stream)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return path
