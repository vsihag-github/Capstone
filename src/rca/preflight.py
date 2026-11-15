"""`rca preflight`: is this machine ready? Step 0 checks the basics; step 13 adds the model endpoint and the demo checks."""

import os
import sys
from dataclasses import dataclass
from pathlib import Path

from rca.core.config import Settings
from rca.launcher import port_in_use
from rca.setup_model import MODEL_DIR_NAME, verify_model_files


@dataclass(frozen=True)
class Check:
    name: str
    ok: bool
    detail: str
    required: bool = True


def run_checks(settings: Settings, models_dir: Path) -> list[Check]:
    checks = [Check("python", sys.version_info >= (3, 12), f"Python {sys.version.split()[0]} (needs 3.12 or newer)")]
    try:
        settings.data_dir.mkdir(parents=True, exist_ok=True)
        writable = os.access(settings.data_dir, os.W_OK)
    except OSError:
        writable = False
    checks.append(Check("data folder", writable, f"{settings.data_dir} is {'writable' if writable else 'not writable'}"))
    for name, port in (("world port", settings.world_port), ("investigator port", settings.investigator_port)):
        busy = port_in_use(port)
        checks.append(Check(name, not busy, f"{port} is {'already in use' if busy else 'free'}"))
    ok, detail = verify_model_files(models_dir / MODEL_DIR_NAME)
    checks.append(Check("embedding model", ok, detail if ok else f"{detail}; run `rca setup-model`"))
    missing = settings.missing_llm_variables()
    checks.append(
        Check(
            "language model",
            not missing,
            "configured" if not missing else f"{' and '.join(missing)} not set (the app still runs, without AI explanations)",
            required=False,
        )
    )
    return checks


def report(checks: list[Check]) -> int:
    for check in checks:
        mark = "ok  " if check.ok else ("FAIL" if check.required else "warn")
        print(f"[{mark}] {check.name}: {check.detail}")
    failed = [c for c in checks if c.required and not c.ok]
    print("Ready." if not failed else f"{len(failed)} required check(s) failed.")
    return 1 if failed else 0
