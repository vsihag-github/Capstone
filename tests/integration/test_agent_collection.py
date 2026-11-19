"""Collect evidence through actual read-only tools without inventing a verdict."""

import json
from pathlib import Path

from rca.agent.runner import collect
from rca.agent.store import InvestigationStore
from tools_fixture import build, context

CORPUS = Path(__file__).resolve().parents[2] / "corpus"


def test_collection_persists_tool_evidence_but_never_claims_a_cause(tmp_path):
    folder = build(tmp_path)
    ctx = context(folder)
    store = InvestigationStore(folder / "investigator.db")
    try:
        result = collect("investigation-1", "incident-1", ctx, store, CORPUS, without_rag=True)
        assert result.incomplete
        assert "re-test" in result.reason
        row = store.get("investigation-1")
        assert row["report"] is None and row["outcome"] is None
        assert row["tool_calls"] == len(result.evidence_ids) <= 20
        assert json.loads(row["checkpoint"])["steps"] == ["checks"]
        events = store.events_after(0, "investigation-1")
        assert sum(event["type"] == "tool_result" for event in events) == row["tool_calls"]
        assert events[-1]["type"] == "incomplete"
        assert row["state"] == "incomplete"
    finally:
        ctx.telemetry.close()
