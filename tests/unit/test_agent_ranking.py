"""A proposed order is validated, never computed or silently rearranged by code."""

from rca.agent.ranking import Candidate, Ranking, SignalFinding, validate_ranking
from rca.core.spec import get_spec

INV = "INV-test"


def test_ranking_preserves_model_order_and_rejects_unacknowledged_counter_evidence():
    spec = get_spec()
    causes = list(spec.causes.cause)
    first, second = causes[:2]
    first_signal = spec.causes.cause[first].signals[0].id
    second_signal = spec.causes.cause[second].signals[0].id
    evidence = {f"{INV}:E1", f"{INV}:E2"}
    findings = {
        first_signal: SignalFinding(signal=first_signal, label="supports", evidence_ids=(f"{INV}:E1",), aligned=True),
        second_signal: SignalFinding(signal=second_signal, label="supports", evidence_ids=(f"{INV}:E2",), aligned=True),
    }
    proposal = Ranking(
        abstain=False,
        candidates=(
            Candidate(cause=second, confidence="medium", supports=(second_signal,), rationale="second first"),
            Candidate(cause=first, confidence="medium", supports=(first_signal,), rationale="first second"),
        ),
    )
    assert validate_ranking(
        proposal, findings, spec, retest_status="confirmed", investigation_id=INV, evidence_ids=evidence
    ) == []
    assert [candidate.cause for candidate in proposal.candidates] == [second, first]
    changed = dict(findings)
    changed[first_signal] = SignalFinding(signal=first_signal, label="contradicts", evidence_ids=(f"{INV}:E1",))
    errors = validate_ranking(proposal, changed, spec, retest_status="confirmed", investigation_id=INV, evidence_ids=evidence)
    assert any("unsupported citation" in error for error in errors)
    assert any("unacknowledged counter-evidence" in error for error in errors)


def test_ranking_rejects_high_without_critical_signal_and_foreign_evidence():
    spec = get_spec()
    cause, details = next(iter(spec.causes.cause.items()))
    signal_id = details.signals[0].id
    findings = {signal_id: SignalFinding(signal=signal_id, label="supports", evidence_ids=("OTHER:E1",), aligned=True)}
    proposal = Ranking(
        abstain=False, candidates=(Candidate(cause=cause, confidence="high", supports=(signal_id,), rationale="x"),)
    )
    errors = validate_ranking(
        proposal, findings, spec, retest_status="confirmed", investigation_id=INV, evidence_ids={"OTHER:E1"}
    )
    assert any("foreign or missing evidence" in error for error in errors)
    assert any("high confidence gate failed" in error for error in errors)
    assert any("fresh-data re-test" in error for error in validate_ranking(
        proposal, findings, spec, retest_status="recovered", investigation_id=INV, evidence_ids={"OTHER:E1"}
    ))


def test_low_cause_without_cited_support_is_not_a_diagnosis():
    proposal = Ranking(abstain=False, candidates=(Candidate(cause="inventory", confidence="low", rationale="guess"),))
    errors = validate_ranking(
        proposal, {}, get_spec(), retest_status="confirmed", investigation_id=INV, evidence_ids=set()
    )
    assert "ranked cause needs cited supporting evidence: inventory" in errors


def test_abstention_has_no_candidate():
    proposal = Ranking(abstain=True)
    assert validate_ranking(proposal, {}, get_spec(), retest_status="confirmed", investigation_id=INV, evidence_ids=set()) == []
    conflicting = Ranking(abstain=True, candidates=(Candidate(cause="inventory", confidence="low", rationale="x"),))
    assert "abstention cannot include a ranking" in validate_ranking(
        conflicting, {}, get_spec(), retest_status="confirmed", investigation_id=INV, evidence_ids=set()
    )
