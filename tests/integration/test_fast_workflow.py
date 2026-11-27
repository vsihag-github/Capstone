"""Offline rehearsals: abstention when unsupported; bounded RAG when a hypothesis is supported."""

import importlib.util
import json
from pathlib import Path

from rca.agent.checklist import plan
from rca.agent.store import InvestigationStore
from rca.core.constants import LIMITS
from rca.telemetry import reader
from rca.tools.base import Evidence, IncidentContext, ToolContext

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


def test_checklist_uses_only_final_session_buckets(tmp_path):
    from datetime import UTC, datetime

    from telemetry_fixture import make_history

    spec = fast_workflow.SPEC
    make_history(tmp_path / "telemetry.db", spec, days=8, seed=11)
    as_of = datetime(2026, 1, 8, 12, 21, tzinfo=UTC)
    ctx = ToolContext.open(tmp_path, spec, as_of,
                           IncidentContext(onset=fast_workflow.FAULT_AT,
                                           trigger_bucket=fast_workflow.FAULT_AT, slices=("all",)))
    try:
        checks = plan(ctx, fast_workflow.ROOT / "corpus")
        final = reader.last_final_end(as_of, LIMITS.bucket_minutes, LIMITS.session_window_minutes)
        assert final.isoformat() == "2026-01-08T12:15:00"
        assert checks and all(check.args["end"] == final.isoformat() for check in checks)
        assert all(check.args["end"] <= ctx.as_of.isoformat() for check in checks)
    finally:
        ctx.telemetry.close()


def test_cause_backed_alarm_reaches_dated_rag_and_inconclusive_report(tmp_path):
    result = fast_workflow.run(tmp_path, rag=True)
    events = result["events"]
    assert result["synthetic_only"] is True and result["retest"] == "confirmed"
    assert result["state"] == "report_ready" and result["model_calls"] == 1
    assert events.index("ranking_validated") < events.index("historical_hints_started") < \
           events.index("historical_hints_result") < events.index("report_ready")
    hints, report = result["historical_hints"], result["report"]
    assert hints["status"] == "ok" and hints["version"] and hints["as_of"] == "2026-01-08T12:00:00"
    assert 1 <= len(hints["documents"]) <= 3
    assert all(doc["historical_hint_only"] and doc["date"] < "2026-01-08" for doc in hints["documents"])
    assert report["outcome"] == "inconclusive" and report["validated"] is False
    assert report["historical_hints"]["document_ids"] == [doc["id"] for doc in hints["documents"]]
    store = InvestigationStore(tmp_path / "investigator.db")
    labels = [json.loads(event["payload"]) for event in store.events_after(0, "INV-1")
              if event["type"] == "evidence_labelled"]
    assert any(item["signal"] == "price.change_in_log" and item["label"] == "supports" for item in labels)
    assert all(item["label"] != "supports" for item in labels if item["signal"].startswith("text."))
    for candidate in report["ranked_hypotheses"]:
        for support in candidate["supports"]:
            for identifier in support["evidence_ids"]:
                record = next(row for row in store.evidence_for("INV-1") if row["id"] == identifier)
                evidence = Evidence.model_validate_json(record["record"])
                assert evidence.status == "ok" and not evidence.provisional
    assert "Historical RAG hints — not incident evidence" in result["html"]
    assert "Inconclusive evidence report" in result["html"]
    from rca.remediation.plan import propose
    assert propose(report, fast_workflow.SPEC, fingerprint={}, verified_active={}, targets={}) is None


def test_offline_snapshot_cannot_be_mistaken_for_a_live_ui():
    html = '<link rel="stylesheet" href="/static/app.css"><body class="x"><main id="main"' \
           '<form action="/review"><button>Approve</button></form><a href="/investigations/INV-1">detail</a>'
    output = fast_workflow.snapshot(html)
    assert "OFFLINE SYNTHETIC TEST" in output
    assert "<style>" in output and 'href="/static/app.css"' not in output
    assert "<form" not in output and 'href="/investigations/INV-1"' not in output
    assert "Offline snapshot: review actions are disabled" in output
    assert Path(fast_workflow.ROOT / "src/rca/console/static/app.css").is_file()
