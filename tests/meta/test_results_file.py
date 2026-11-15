"""`pytest` writes data/test-results.json with counts by folder; the pipeline map in step 10 reads it (plan step 0)."""

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_a_test_run_writes_counts_by_folder(tmp_path):
    env = {**os.environ, "RCA_DATA_DIR": str(tmp_path)}
    subprocess.run(
        [sys.executable, "-m", "pytest", "tests/unit/test_constants.py", "-q", "-p", "no:cacheprovider"],
        cwd=ROOT,
        env=env,
        capture_output=True,
        check=True,
    )
    results = json.loads((tmp_path / "test-results.json").read_text())
    assert set(results["by_folder"]) == {"unit", "integration", "edge", "browser", "meta"}
    assert results["by_folder"]["unit"]["passed"] == 8
    assert results["by_folder"]["unit"]["failed"] == 0
    assert results["generated_at"].endswith("+00:00")
