"""The live rule-based report on scripted incidents of the real simulator (synthetic data): CL-01 (a cause), CL-10 (no drop).

The collector stores the evidence, the rule-based verdict decides, code writes template claims, and the validator checks them.
The routes then serve the stored report and, for the ranking cause, a remediation plan built from the published change log.
"""

import json
import shutil
from datetime import UTC, timedelta

import pytest
from fastapi.testclient import TestClient

import s2_world as world
from rca.agent import live_report, rule_baseline
from rca.agent.queue import CORPUS
from rca.agent.runner import collect
from rca.agent.store import InvestigationStore
from rca.agent.validator import validate_report
from rca.console.app import app
from rca.core.clock import FakeClock
from rca.core.constants import OUTCOME_NO_CONFIRMED_DROP
from rca.core.spec import load_spec
from rca.tools import Evidence
from rca.ui import report_adapter
from rca.ui.report import Report

AS_OF = 130


def investigate(history, tmp_path_factory, label):
    work = tmp_path_factory.mktemp(label)
    data = world.build(history, work, label, 60, 3, 1)
    opened = world.open_incident(data, AS_OF)
    store = InvestigationStore(data / "investigator.db", FakeClock(opened.ctx.as_of.replace(tzinfo=UTC) + timedelta(minutes=1)))
    try:
        collect(f"INV-{label}", str(opened.incident_id), opened.ctx, store, CORPUS)
        direct = rule_baseline.run(opened.ctx, CORPUS)
    finally:
        opened.ctx.telemetry.close()
    return data, store, direct, work


@pytest.fixture(scope="module")
def cl01(real_history_folder, tmp_path_factory):
    data, store, direct, work = investigate(real_history_folder, tmp_path_factory, "CL-01")
    yield data, store, direct
    shutil.rmtree(work, ignore_errors=True)


@pytest.fixture(scope="module")
def cl10(real_history_folder, tmp_path_factory):
    data, store, direct, work = investigate(real_history_folder, tmp_path_factory, "CL-10")
    yield data, store, direct
    shutil.rmtree(work, ignore_errors=True)


def test_the_live_verdict_is_the_rule_baseline_verdict(cl01):
    _, store, direct = cl01
    row = store.get("INV-CL-01")
    assert row["state"] == "completed" and row["outcome"] == direct.outcome == "ranking"
    assert row["model_calls"] == 0


def test_the_report_names_ranking_with_cited_template_claims_that_validate(cl01):
    _, store, _ = cl01
    report = Report.model_validate(store.report_for("INV-CL-01"))
    assert report.outcome == "causes" and [c.cause for c in report.causes][:1] == ["ranking"]
    assert report.validated and not report.incomplete and report.model_calls == 0
    assert report.retest["status"] == "confirmed" and report.dangling_citations() == []
    assert report.claims and all(c.evidence_id.startswith("INV-CL-01:E") for c in report.claims)
    assert "rule-based" in report.headline and "no language model" in report.headline
    assert any(c.quote for c in report.claims), "the change-log claim carries the note word for word"
    records = {i["id"]: Evidence.model_validate_json(i["record"]) for i in store.evidence_for("INV-CL-01")}
    assert set(item.id for item in report.evidence) <= set(records)
    # the validator, run again over the screen's report, finds no defect (numbers and quotes are the evidence's)
    again = report_adapter.from_screen(report)
    assert validate_report(again, report_adapter.evidence_from_screen(report), load_spec()) == []


def test_a_replay_recording_has_the_format_the_replay_page_reads(cl01, tmp_path):
    _, store, _ = cl01
    screen = Report.model_validate(store.report_for("INV-CL-01"))
    path = live_report.write_replay(tmp_path / "replays", "INV-CL-01", screen)
    data = json.loads(path.read_text())
    assert set(data) == {"label", "report"} and "rule-based" in data["label"]
    assert Report.model_validate(data["report"]) == screen


def test_no_confirmed_drop_is_reported_as_that_and_never_as_a_diagnosis(cl10):
    _, store, direct = cl10
    report = Report.model_validate(store.report_for("INV-CL-10"))
    assert store.get("INV-CL-10")["outcome"] == direct.outcome == OUTCOME_NO_CONFIRMED_DROP
    assert report.outcome == "no_confirmed_drop" and report.causes == [] and report.claims == []
    assert report.validated and report.abstain_reason == OUTCOME_NO_CONFIRMED_DROP


@pytest.fixture
def client(cl01, monkeypatch):
    data, store, _ = cl01
    previous = app.state.investigations
    app.state.investigations = store
    monkeypatch.setenv("RCA_DATA_DIR", str(data))
    yield TestClient(app)
    app.state.investigations = previous


def test_report_route_serves_the_stored_report_and_404s_until_it_exists(client, cl01):
    _, store, _ = cl01
    served = client.get("/api/investigations/INV-CL-01/report")
    assert served.status_code == 200 and served.json() == store.report_for("INV-CL-01")
    assert client.get("/api/investigations/INV-nope/report").status_code == 404
    assert store.start("INV-queued", "999")
    assert client.get("/api/investigations/INV-queued/report").status_code == 404


def test_plan_route_proposes_a_ranker_rollback_from_the_published_change_log(client):
    plan = client.get("/api/investigations/INV-CL-01/plan")
    assert plan.status_code == 200
    body = plan.json()
    assert body["status"] == "proposed" and body["approve_phrase"] == f"APPROVE {body['hash'][:8]}"
    assert [s["action"] for s in body["steps"]] == ["ranker_config_rollback"]
    assert body["steps"][0]["cause"] == "ranking" and " to " in body["steps"][0]["target"]
    assert client.get("/api/investigations/INV-CL-01/plan").json()["hash"] == body["hash"]  # recorded once, same plan on reload
    wrong = client.post("/api/investigations/INV-CL-01/approve", json={"approver": "Asha Rao", "typed": "approve"})
    assert wrong.status_code == 409 and wrong.json()["detail"]["code"] == "phrase"
    assert client.post("/api/investigations/INV-CL-01/execute").status_code == 409  # nothing runs without approval


def test_no_plan_for_an_abstention(cl10, monkeypatch):
    data, store, _ = cl10
    previous = app.state.investigations
    app.state.investigations = store
    monkeypatch.setenv("RCA_DATA_DIR", str(data))
    try:
        assert TestClient(app).get("/api/investigations/INV-CL-10/plan").status_code == 404
    finally:
        app.state.investigations = previous


def test_followup_says_the_model_is_needed_and_does_not_make_up_an_answer(client, monkeypatch):
    for name in ("LLM_API_KEY", "LLM_BASE_URL"):
        monkeypatch.delenv(name, raising=False)
    answer = client.post("/api/investigations/INV-CL-01/followup", json={"question": "Why?"}).json()
    assert answer["abstained"] is True and answer["citations"] == [] and answer["model_calls"] == 0
    assert "language model" in answer["answer"] and "not configured" in answer["answer"]
    assert client.post("/api/investigations/INV-nope/followup", json={"question": "Why?"}).status_code == 404


