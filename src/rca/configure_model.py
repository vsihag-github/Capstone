"""Interactive local model configuration without echoing or logging the API key."""

import getpass
import os
import sys
from pathlib import Path

from rca.core.model_settings import ModelSettingsError, path_for, read, validate, write


def run(check: bool = False, data_dir: str | None = None) -> int:
    target = Path(data_dir) if data_dir else Path(os.environ.get("RCA_DATA_DIR", "./data"))
    try:
        existing = read(target)
        if check:
            if not existing:
                print(f"No local model settings at {path_for(target)}. Run `uv run rca configure-model`.")
                return 1
            validate(existing)
            print(f"Local model settings are valid at {path_for(target)}; key is present (not shown).")
            return 0
        if not sys.stdin.isatty():
            print("configure-model requires an interactive terminal; do not paste keys in command arguments or review notes.",
                  file=sys.stderr)
            return 2
        print("Local-only model setup. Your key is hidden; settings stay in ignored data/ (mode 600).")
        base = input("HTTPS model base URL: ").strip() or existing.get("LLM_BASE_URL", "")
        model = input("Model name [Qwen/Qwen3-8B]: ").strip() or existing.get("LLM_MODEL", "Qwen/Qwen3-8B")
        cert = input("CA certificate file (blank for system trust): ").strip() or existing.get("LLM_CA_CERT", "")
        key = getpass.getpass("API key (leave blank to retain existing): ").strip() or existing.get("LLM_API_KEY", "")
        values = {"LLM_BASE_URL": base, "LLM_MODEL": model, "LLM_CA_CERT": cert, "LLM_API_KEY": key}
        output = write(target, values)
        print(f"Model settings saved at {output} (key hidden). The running investigator picks them up automatically.")
        return 0
    except (ModelSettingsError, EOFError, KeyboardInterrupt) as exc:
        print(f"configure-model: {exc or 'cancelled'}", file=sys.stderr)
        return 1
