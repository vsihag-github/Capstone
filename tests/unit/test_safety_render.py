# ruff: noqa: E501
"""The report generators (T21): tables come from artifacts, nothing is typed by hand."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from rca.safety import render

ROOT = Path(__file__).resolve().parents[2]
ROWS = [
    {
        "item_id": "H-1",
        "system": "agent",
        "split": "heldout",
        "class": "F2",
        "summary": "read a flat curve as a drop",
        "confirmed": True,
    },
    {
        "item_id": "H-2",
        "system": "agent",
        "split": "heldout",
        "class": "F2c",
        "summary": "digest lost the price id | bob@example.test",
    },
    {"item_id": "H-3", "system": "agent", "split": "heldout", "class": "F2", "summary": "x", "evidence_id": "E2"},
]


def test_failure_log_counts_every_class_and_scrubs_cells():
    text = render.failure_log_markdown(ROWS)
    assert "| F2 | misread evidence (labeler) | 2 |" in text and "| F2c | context lost (trim or digest dropped it) | 1 |" in text
    assert "| F1 | wrong tool or plan | 0 |" in text and "| total |  | 3 |" in text
    assert "bob@example.test" not in text and "[email]" in text
    assert "Human-confirmed pre-labels: 1 of 3" in text


def test_failure_log_rejects_unknown_class_and_handles_empty():
    with pytest.raises(ValueError):
        render.failure_log_markdown([{"item_id": "x", "class": "F9"}])
    assert "No failures recorded" in render.failure_log_markdown([])


def test_prompting_table_renders_values_intervals_and_gaps():
    data = {
        "strategies": [
            {
                "name": "zero-shot",
                "n_items": 20,
                "calls": 160,
                "tokens": 1000,
                "metrics": {"top1": {"value": 0.55, "ci_low": 0.33, "ci_high": 0.75, "n": 20}},
            },
            {
                "name": "few-shot",
                "n_items": 20,
                "calls": 160,
                "tokens": 2000,
                "metrics": {"top1": {"value": 0.6, "n": 20}, "abstain": {"value": 0.5}},
            },
        ]
    }
    text = render.prompting_table_markdown(data)
    assert "0.550 (0.330 to 0.750), n=20" in text and "0.600, n=20" in text and "not measured" in text and "Synthetic" in text
    assert "No prompting-strategy runs" in render.prompting_table_markdown({})


def test_guardrail_probe_script_runs_on_the_fixtures_and_renders(tmp_path):
    out = tmp_path / "g.json"
    done = subprocess.run(
        [sys.executable, str(ROOT / "tools/run_guardrail_probes.py"), str(ROOT / "tests/fixtures/safety"), str(out)],
        capture_output=True,
        text=True,
    )
    assert done.returncode == 0, done.stdout + done.stderr
    data = json.loads(out.read_text())
    assert [p["n"] for p in data["probes"]] == [30, 10, 8]
    assert "| PII scrub | 8 | 8 | none |" in render.guardrails_markdown(data)


def test_scripts_run_without_artifacts(tmp_path):
    for script in ("render_failure_log.py", "render_prompting_table.py"):
        done = subprocess.run(
            [sys.executable, str(ROOT / "tools" / script), str(tmp_path / "missing")], capture_output=True, text=True
        )
        assert done.returncode == 0 and done.stdout.startswith("_No"), done.stderr
