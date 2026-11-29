"""Foundation only: ordered, bounded code plan and durable append-only checkpoints."""

import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

import pytest

from rca.agent.checklist import ordered_signals, plan
from rca.agent.store import InvestigationStore
from rca.core.clock import FakeClock
from rca.core.spec import get_spec
from rca.telemetry.reader import naive_utc
from rca.tools import Evidence, IncidentContext, Status, ToolContext

ROOT = Path(__file__).resolve().parents[2]


def tool_context(tmp_path):
    db = sqlite3.connect(tmp_path / "telemetry.db")
    onset = datetime(2026, 11, 15, 10, tzinfo=UTC)
    ctx = ToolContext(
        db, get_spec(), onset.replace(hour=11), IncidentContext(onset=onset, slices=("all",)), corpus_path=tmp_path / "corpus.db"
    )
    return ctx


def test_order_matches_seven_runbooks_and_baseline_can_skip_retrieval(tmp_path):
    ctx = tool_context(tmp_path)
    try:
        signals = ordered_signals(ctx.spec, ROOT / "corpus")
        assert len(signals) == len(ctx.spec.causes.all_signals()) == 30
        assert signals[0] == ("ranking.change_in_log", "change_log")
        checks = plan(ctx, ROOT / "corpus")
        assert len(checks) <= 20
        assert all(check.tool != "search_docs" for check in checks)
        assert len([check for check in checks if check.tool == "change_log"]) == 1
        change_args = next(check.args for check in checks if check.tool == "change_log")
        assert change_args["start"] == "2026-11-15T07:00:00"
        final_end = ctx.final_end(True)
        assert final_end < naive_utc(ctx.as_of)  # the newest bucket is still provisional, so the window stops one bucket short
        assert change_args["end"] == final_end.isoformat()
        assert "kind" not in change_args
        assert next(check.args for check in checks if check.tool == "segment_breakdown")["dimension"] == "device"
        assert "kind" not in next(check.args for check in checks if check.tool == "funnel_compare")
        assert any(set(check.signals) == {"inventory.unavailable_rise", "inventory.top_items_unavailable"} for check in checks)
        ctx.incident = IncidentContext(onset=datetime(2026, 11, 15, 10, tzinfo=UTC), slices=("category:apparel",))
        apparel_checks = plan(ctx, ROOT / "corpus")
        assert next(check.args for check in apparel_checks if check.tool == "inventory_stats")["category"] == "apparel"
        assert next(check.args for check in apparel_checks if check.tool == "price_promo_history")["category"] == "apparel"
        assert all(check.tool not in {"replay_queries", "config_diff", "search_evidence_text"} for check in checks)
        assert all(check.tool != "search_docs" for check in plan(ctx, ROOT / "corpus", without_rag=True))
    finally:
        ctx.telemetry.close()


def test_runbook_drift_is_rejected(tmp_path):
    spec = get_spec()
    folder = tmp_path / "reference"
    folder.mkdir()
    for cause in spec.causes.cause.values():
        path = ROOT / "corpus/reference" / f"{cause.runbook}.md"
        (folder / path.name).write_bytes(path.read_bytes())
    target = folder / "rb-ranking.md"
    target.write_text(target.read_text().replace('"ranking.change_in_log", ', ""))
    with pytest.raises(ValueError, match="runbook checklist differs"):
        ordered_signals(spec, tmp_path)


def test_review_request_is_durable_read_only_and_not_a_verdict(tmp_path):
    path = tmp_path / "investigator.db"
    store = InvestigationStore(path)
    assert store.start("INV-review", "incident-review")
    assert store.claim("INV-review")
    assert store.request_human_review("INV-review", "ranking unavailable", incomplete=True)
    assert not store.request_human_review("INV-review", "repeat")
    assert not store.start("INV-other", "incident-review")
    row = InvestigationStore(path).get("INV-review")
    assert row["state"] == "awaiting_human_review" and row["report"] is None and row["outcome"] is None
    assert [review["id"] for review in store.reviews_pending()] == ["INV-review"]
    assert store.next_pending() is None
    events = store.events_after(0, "INV-review")
    assert [event["type"] for event in events] == ["investigation_queued", "investigation_started", "review_requested"]
    assert json.loads(events[-1]["payload"])["incomplete"] is True


def test_checkpoints_events_and_restart_are_durable(tmp_path):
    clock = FakeClock(datetime(2026, 11, 15, tzinfo=UTC))
    path = tmp_path / "investigator.db"
    store = InvestigationStore(path, clock)
    assert store.start("run-1", "incident-1", corpus_version="v1")
    assert not store.start("run-2", "incident-1")
    evidence = Evidence(
        tool="change_log",
        args={},
        as_of=clock.now().isoformat(),
        status=Status.OK,
        summary="published change",
        numbers={"n_changes": 1},
    )
    evidence_id = store.add_evidence("run-1", evidence)
    store.checkpoint("run-1", "checks", [evidence_id], tool_calls=1)
    store.checkpoint("run-1", "checks", [evidence_id], tool_calls=1)
    assert store.interrupt_running() == ["run-1"]
    reopened = InvestigationStore(path, clock)
    row = reopened.get("run-1")
    assert row["state"] == "interrupted" and row["tool_calls"] == 1
    assert json.loads(row["checkpoint"]) == {"steps": ["checks"], "evidence_ids": [evidence_id]}
    events = reopened.events_after(0, "run-1")
    assert [event["type"] for event in events] == [
        "investigation_queued",
        "tool_result",
        "step_finished",
        "investigation_interrupted",
    ]
    assert [event["seq"] for event in events] == sorted(event["seq"] for event in events)
