"""Stream S6 (G6): the validator's report and the screen's report are one thing in two shapes; the adapter converts both ways."""

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

from rca.agent.validator import Claim, RankedCause, Report, render_report, validate_report  # noqa: E402
from rca.core import constants  # noqa: E402
from rca.core.spec import load_spec  # noqa: E402
from rca.tools import Evidence, Status  # noqa: E402
from rca.ui import report_adapter as adapter  # noqa: E402
from rca.ui.report import Report as ScreenReport  # noqa: E402


def evidence() -> dict[str, Evidence]:
    return {
        "E1": Evidence(
            tool="change_log", args={}, as_of="2026-01-01T02:00", status=Status.OK,
            summary="ranker v42 activated 14 minutes before the drop", numbers={"minutes_before": 14.0},
            data={"entries": [{"note": "Ranker config updated to v42"}]},
        ),
        "E2": Evidence(
            tool="funnel_compare", args={}, as_of="2026-01-01T02:00", status=Status.OK,
            summary="search to click fell; other stages flat", numbers={"click_before": 0.65, "click_after": 0.52},
        ),
    }


def checked(**changes) -> Report:
    base = {
        "investigation_id": "INV-1", "outcome": "ranking", "uncertainty": "One cause, high confidence.",
        "causes": (RankedCause(cause="ranking", level="High", share=0.9), ),
        "claims": (
            Claim(id="C1", text="The ranker changed {minutes_before} minutes before the drop.", evidence_ids=["E1"],
                  quote="Ranker config updated to v42", signal="ranking.change_in_log"),
            Claim(id="C2", text="Click share went from {click_before} to {click_after} and {minutes_before} minutes after.",
                  evidence_ids=["E2", "E1"], signal="ranking.click_share_drop"),
        ),
    }
    return Report(**{**base, **changes})


SPEC = load_spec()


def test_the_fixture_report_passes_the_validator():
    assert validate_report(checked(), evidence(), SPEC) == []


def test_a_validated_report_goes_to_the_screen_with_numbers_filled_by_code():
    screen = adapter.to_screen(checked(), evidence(), incident_id="7", spec=SPEC, retest_status="confirmed", steps_used=0)
    assert screen.validated and not screen.incomplete and screen.retest == {"status": "confirmed"}
    assert screen.claims[0].text == "The ranker changed 14 minutes before the drop."
    assert "0.65 to 0.52" in screen.claims[1].text and "{" not in screen.claims[1].text
    assert [c.id for c in screen.claims] == ["C1", "C2", "C2#2"] and screen.dangling_citations() == []
    assert screen.causes[0].claim_ids == ["C1", "C2"] and screen.outcome == "causes"
    assert {e.id for e in screen.evidence} == {"E1", "E2"}
    assert "Ranker config updated to v42" in screen.evidence_by_id()["E1"].untrusted_text


def test_round_trip_keeps_causes_shares_outcome_and_sentences_and_revalidates():
    original = checked()
    screen = adapter.to_screen(original, evidence(), incident_id="7", spec=SPEC)
    back = adapter.from_screen(ScreenReport.model_validate(screen.model_dump()))  # also through the screen's own validation
    assert back.investigation_id == original.investigation_id and back.outcome == original.outcome
    assert back.causes == original.causes and back.uncertainty == original.uncertainty
    assert [(c.id, c.evidence_ids, c.quote) for c in back.claims] == [(c.id, c.evidence_ids, c.quote) for c in original.claims]
    # the sentences come back finished, and the validator still accepts them against the rebuilt evidence
    rebuilt = adapter.evidence_from_screen(screen)
    assert validate_report(back, rebuilt, SPEC) == []
    assert render_report(back, rebuilt, SPEC) == render_report(original, evidence(), SPEC)


@pytest.mark.parametrize("label,screen_outcome", [
    (constants.OUTCOME_NO_CONFIRMED_DROP, "no_confirmed_drop"),
    (constants.OUTCOME_NOT_YET_CONFIRMABLE, "not_yet_confirmable"),
    (constants.OUTCOME_CAUSE_UNKNOWN, "inconclusive"),
    (constants.OUTCOME_EVIDENCE_MISSING, "inconclusive"),
])
def test_abstentions_keep_their_exact_label_both_ways(label, screen_outcome):
    report = checked(outcome=label, causes=(), claims=(), uncertainty=None)
    screen = adapter.to_screen(report, {}, incident_id="7", spec=SPEC)
    assert screen.outcome == screen_outcome and screen.abstain_reason == label and screen.causes == []
    assert adapter.from_screen(screen).outcome == label


def test_multi_cause_goes_back_as_multi_cause_and_same_stage_shares_stay_not_determined():
    causes = (RankedCause(cause="ranking", level="High", share=None), RankedCause(cause="latency", level="Medium", share=None))
    report = checked(outcome=constants.OUTCOME_MULTI_CAUSE, causes=causes)
    screen = adapter.to_screen(report, evidence(), incident_id="7", spec=SPEC)
    assert [c.share_note for c in screen.causes] == ["not determined", "not determined"]
    assert adapter.from_screen(screen).outcome == constants.OUTCOME_MULTI_CAUSE
    assert adapter.from_screen(screen).causes == report.causes


@pytest.mark.parametrize("defect", ["wrong_id", "altered_number", "bad_quote", "uncited"])
def test_a_report_with_a_defect_is_never_marked_validated(defect):
    first = checked().claims[0]
    broken = {
        "wrong_id": first.model_copy(update={"evidence_ids": ["E9"]}),
        "altered_number": first.model_copy(update={"text": "The ranker changed 99 minutes before the drop."}),
        "bad_quote": first.model_copy(update={"quote": "never written anywhere"}),
        "uncited": first.model_copy(update={"evidence_ids": []}),
    }[defect]
    report = checked(claims=(broken, *checked().claims[1:]))
    assert validate_report(report, evidence(), SPEC)
    screen = adapter.to_screen(report, evidence(), incident_id="7", spec=SPEC)
    assert not screen.validated and screen.incomplete and screen.to_plan_dict()["incomplete"] is True


def _verdict_script(payload):
    from rca.ui.report import Report as UiReport
    from rca.ui.screens import render_verdict

    render_verdict(UiReport.model_validate(payload))


def test_a_validated_report_renders_on_the_verdict_screen():
    screen = adapter.to_screen(checked(), evidence(), incident_id="7", spec=SPEC, retest_status="confirmed")
    at = AppTest.from_function(_verdict_script, args=(screen.model_dump(),), default_timeout=10).run()
    assert not at.exception and not at.warning
    rows = at.dataframe[0].value
    assert list(rows["cause"]) and list(rows["explained share"]) == ["90%"] and list(rows["claims"]) == ["C1, C2"]


def test_an_abstention_renders_without_a_cause_and_a_defective_report_is_flagged():
    unknown = checked(outcome=constants.OUTCOME_CAUSE_UNKNOWN, causes=(), claims=())
    abstain = adapter.to_screen(unknown, {}, incident_id="7", spec=SPEC)
    at = AppTest.from_function(_verdict_script, args=(abstain.model_dump(),), default_timeout=10).run()
    assert not at.exception and any(constants.OUTCOME_CAUSE_UNKNOWN in i.value for i in at.info) and len(at.dataframe) == 0
    broken = checked().claims[0].model_copy(update={"quote": "nope"})
    bad = adapter.to_screen(checked(claims=(broken,)), evidence(), incident_id="7")
    at = AppTest.from_function(_verdict_script, args=(bad.model_dump(),), default_timeout=10).run()
    assert any("not passed the citation check" in w.value for w in at.warning)
