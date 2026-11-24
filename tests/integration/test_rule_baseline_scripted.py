"""Rule-based baseline on the 13 scripted incidents, on the real simulator and operator (T6 + T7 acceptance).

Synthetic data. Each incident is injected 60 minutes into a continued simulation; the real detector raises it and the tools read
what the shop would have published (see tests/s2_world.py). The as-of time is 70 minutes after the onset, so the hourly snapshots
have caught up (at 40 minutes the inventory snapshot can still predate the fault, and the engine says so: see the lag test).
Limits, measured and recorded in docs/review/streams/s2.md: the backfill engine writes no route-labelled payment attempts, no
code-labelled promo errors and no text artifacts of the live shop, so those signals are `unavailable` here.
"""

import shutil
from pathlib import Path

import pytest

import s2_world as world
from rca.agent import rule_baseline
from rca.core.constants import OUTCOME_CAUSE_UNKNOWN, OUTCOME_EVIDENCE_MISSING, OUTCOME_MULTI_CAUSE, OUTCOME_NO_CONFIRMED_DROP
from rca.core.spec import load_spec

CORPUS = Path(__file__).resolve().parents[2] / "corpus"
AS_OF = 130
INCIDENTS = {i.id: i for i in load_spec().checklist.incident}
SHOULD_PASS = [i for i in INCIDENTS if i != "CL-13"]  # CL-13's second cause: see the xfail below


@pytest.fixture(scope="module")
def results(real_history_folder, tmp_path_factory):
    out = {}
    for label in INCIDENTS:
        work = tmp_path_factory.mktemp(label)
        data = world.build(real_history_folder, work, label, 60, 3, 1)
        opened = world.open_incident(data, AS_OF)
        try:
            out[label] = rule_baseline.run(opened.ctx, CORPUS), rule_baseline.run(opened.ctx, CORPUS)
        finally:
            opened.ctx.telemetry.close()
        shutil.rmtree(work, ignore_errors=True)
    return out


def check(label: str, result: rule_baseline.RuleBaselineResult) -> None:
    truth = INCIDENTS[label].truth
    top3 = [c for c, _, _ in result.ranked[:3]]
    if truth.pass_rule == "top1_is_cause":
        assert result.ranked[0][0] == truth.causes[0] and result.outcome == truth.causes[0]
    elif truth.pass_rule == "multi_top3":
        assert set(truth.causes) <= set(top3)
    else:
        assert result.outcome == truth.outcome


@pytest.mark.parametrize("label", SHOULD_PASS)
def test_scripted_incident_gives_its_pass_rule_outcome(results, label):
    check(label, results[label][0])


@pytest.mark.xfail(
    strict=True, reason="price_promo's promo-code evidence (code-labelled errors) is not written by the backfill engine"
)
def test_cl13_second_cause_is_found(results):
    check("CL-13", results["CL-13"][0])


def test_cl13_names_the_delivery_fee_first(results):
    assert results["CL-13"][0].ranked[0][0] == "delivery_fee"


def test_every_run_is_deterministic_in_budget_and_model_free(results):
    for label, (first, second) in results.items():
        assert first.to_dict() == second.to_dict(), label
        assert first.llm_calls == 0 and first.tool_calls <= 20, label


def test_the_special_outcomes_are_the_expected_labels(results):
    assert results["CL-08"][0].outcome == OUTCOME_CAUSE_UNKNOWN
    assert results["CL-09"][0].outcome == OUTCOME_EVIDENCE_MISSING
    assert results["CL-10"][0].outcome == OUTCOME_NO_CONFIRMED_DROP
    assert results["CL-06"][0].outcome == OUTCOME_MULTI_CAUSE


def test_single_cause_incidents_attribute_everything_they_explain_to_that_cause(results):
    for label in ("CL-01", "CL-05"):
        att = results[label][0].attribution
        assert att is not None and att.shares[INCIDENTS[label].truth.causes[0]] >= 0.8, label
