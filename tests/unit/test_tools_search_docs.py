"""Step-6 integration: the tool uses the incident cutoff, not the later model-call time."""

from datetime import timedelta
from pathlib import Path

from rca.tools import call_tool
from tools_fixture import AS_OF, build, context


def test_search_docs_has_a_structured_missing_index(tmp_path):
    ctx = context(build(tmp_path))
    result = call_tool("search_docs", {"query": "stock-out"}, ctx)
    assert result.status == "error" and "corpus index" in result.reason
    ctx.telemetry.close()


def test_search_docs_passes_incident_time_and_filters_and_marks_hints(tmp_path, monkeypatch):
    ctx = context(build(tmp_path))
    ctx.corpus_path = Path(tmp_path / "corpus.db")
    ctx.incident = ctx.incident.__class__(onset=AS_OF - timedelta(hours=2), started=AS_OF - timedelta(hours=1))
    captured = {}

    def retrieve(**kwargs):
        captured.update(kwargs)
        return {
            "status": "ok",
            "version": "version-1",
            "results": [{"id": "inc-001", "type": "incident", "hint": True, "untrusted": True, "text": "Past symptom only"}],
        }

    monkeypatch.setattr("rca.rag.search.search_docs", retrieve)
    evidence = call_tool("search_docs", {"query": "stock-out", "cause": "inventory"}, ctx)
    assert evidence.status == "ok" and evidence.data["version"] == "version-1"
    assert evidence.data["documents"][0]["hint"] is True
    assert captured["as_of"] == AS_OF - timedelta(hours=2)
    assert captured["cause"] == "inventory"
    ctx.telemetry.close()


def test_search_docs_no_match_does_not_claim_no_effect(tmp_path, monkeypatch):
    ctx = context(build(tmp_path))
    ctx.corpus_path = Path(tmp_path / "corpus.db")
    monkeypatch.setattr(
        "rca.rag.search.search_docs",
        lambda **_: {
            "status": "no_data",
            "message": "no documents found",
            "version": "v1",
            "results": [],
        },
    )
    evidence = call_tool("search_docs", {"query": "unfamiliar symptoms"}, ctx)
    assert evidence.status == "no_data" and evidence.unavailable_reason == "no_data_in_window"
    assert evidence.data["documents"] == []
    ctx.telemetry.close()
