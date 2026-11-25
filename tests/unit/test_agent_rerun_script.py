"""The run-2 script's STOP message for a missing index names a command that works on a clean checkout (review m4)."""

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "tools" / "agent_rerun_heldout.sh"


def _suggested_command() -> list[str]:
    line = next(line for line in SCRIPT.read_text(encoding="utf-8").splitlines() if "data/corpus.db is missing" in line)
    match = re.search(r"run: uv run (rca build-corpus[^;)]*)", line)
    assert match, line
    return match.group(1).split()


def test_the_stop_message_names_the_flag_a_clean_checkout_needs():
    assert "--allow-incomplete" in _suggested_command()


def test_the_suggested_command_passes_validation_on_this_checkout():
    command = [*_suggested_command(), "--check"]
    done = subprocess.run([sys.executable, "-m", "rca.cli", *command[1:]], cwd=ROOT, capture_output=True, text=True, timeout=300)
    assert done.returncode == 0, done.stderr
