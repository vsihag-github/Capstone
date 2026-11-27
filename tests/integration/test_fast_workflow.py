"""Offline end-to-end false-alarm rehearsal: confirmed drop, honest cause abstention."""

import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "tools" / "fast_workflow.py"
SPEC = importlib.util.spec_from_file_location("fast_workflow", SCRIPT)
fast_workflow = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(fast_workflow)


def test_synthetic_alarm_reaches_review_without_a_fabricated_cause(tmp_path):
    result = fast_workflow.run(tmp_path)
    events = result["events"]
    assert result["synthetic_only"] is True
    assert result["retest"] == "confirmed"
    assert result["state"] == "awaiting_human_review" and result["report"] is None
    assert result["tool_calls"] > 0 and result["model_calls"] == 1
    for kind in ("investigation_queued", "retest_result", "ranking_proposed", "review_requested"):
        assert kind in events
    assert events.index("retest_result") < events.index("ranking_proposed") < events.index("review_requested")
    for kind in ("ranking_validated", "historical_hints_result", "report_ready"):
        assert kind not in events
    assert "Human review required" in result["html"]
    assert "no diagnosis" in result["html"].lower()
    assert (tmp_path / "investigator.db").exists()  # only the caller's isolated directory


def test_offline_snapshot_cannot_be_mistaken_for_a_live_ui():
    html = '<link rel="stylesheet" href="/static/app.css"><body class="x"><main id="main"' \
           '<form action="/review"><button>Approve</button></form><a href="/investigations/INV-1">detail</a>'
    output = fast_workflow.snapshot(html)
    assert "OFFLINE SYNTHETIC TEST" in output
    assert "<style>" in output and 'href="/static/app.css"' not in output
    assert "<form" not in output and 'href="/investigations/INV-1"' not in output
    assert "Offline snapshot: review actions are disabled" in output
    assert Path(fast_workflow.ROOT / "src/rca/console/static/app.css").is_file()
