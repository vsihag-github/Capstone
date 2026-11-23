"""One report, two schemas (task G6): the validator's (`rca.agent.validator.Report`, what the agent writes and code checks) and
the screen's (`rca.ui.report.Report`, what the verdict and evidence pages render).

`to_screen` fills every placeholder from the cited evidence (code, never a model), decides ``validated`` by running the citation
validator, and spreads a claim that cites several evidence records over one screen claim per record (the screen keeps one
evidence id per claim; the extra ones are the ids ``<claim>#2``, ``<claim>#3`` ...). `from_screen` is the way back: sentences
come back as filled text (the numbers in them are those of the cited evidence, so the validator still accepts them), and
`evidence_from_screen` rebuilds minimal tool evidence from the screen's evidence list so a received report can be re-validated.

What the round trip keeps: investigation id, outcome (exact label, in ``abstain_reason`` for an abstention), ranked causes with
level and share, claims (sentence, cited evidence ids, quote), the uncertainty text (as ``headline``). What it loses: a claim's
``signal`` and the template form of its text (the screen only ever shows finished sentences).
"""

from collections.abc import Mapping

from rca.agent.validator import Claim as CheckedClaim
from rca.agent.validator import RankedCause as CheckedCause
from rca.agent.validator import Report as CheckedReport
from rca.agent.validator import render_claim, validate_report
from rca.core import constants
from rca.core.spec import Spec
from rca.tools import Evidence, Status
from rca.ui.report import Claim, EvidenceItem, RankedCause, Report

SCREEN_OUTCOMES = {
    constants.OUTCOME_NO_CONFIRMED_DROP: "no_confirmed_drop",
    constants.OUTCOME_NOT_YET_CONFIRMABLE: "not_yet_confirmable",
    constants.OUTCOME_CAUSE_UNKNOWN: "inconclusive",
    constants.OUTCOME_EVIDENCE_MISSING: "inconclusive",
}
SPLIT = "#"
MAX_TEXTS, MAX_TEXT_CHARS = 20, 500


def _texts(value: object) -> list[str]:
    """The strings the shop or corpus put into an evidence record (what a claim may quote), shown as untrusted plain text."""
    if isinstance(value, str):
        return [value[:MAX_TEXT_CHARS]]
    items = value.values() if isinstance(value, Mapping) else value if isinstance(value, list | tuple) else ()
    return [text for item in items for text in _texts(item)]


def evidence_item(evidence_id: str, evidence: Evidence, quotes: tuple[str, ...] = ()) -> EvidenceItem:
    """`quotes` (what claims quote from this evidence) always come first, so the list cap never cuts off a quoted text."""
    texts = list(dict.fromkeys([*quotes, *_texts(evidence.data)]))[:MAX_TEXTS]
    return EvidenceItem(
        id=evidence_id, tool=evidence.tool, summary=evidence.summary, numbers=dict(evidence.numbers), untrusted_text=texts,
        provisional=evidence.provisional,
    )


def quotes_of(report: CheckedReport, evidence_id: str) -> tuple[str, ...]:
    return tuple(c.quote[:MAX_TEXT_CHARS] for c in report.claims if c.quote and evidence_id in c.evidence_ids)


def to_screen(
    report: CheckedReport, evidence: Mapping[str, Evidence], *, incident_id: str, spec: Spec | None = None,
    retest_status: str = "pending", steps_used: int = 0, model_calls: int = 0, incomplete: bool = False,
) -> Report:
    """The screen's report. ``validated`` is true only when the validator finds no defect in the claims against the evidence."""
    defects = validate_report(report, evidence, spec)
    cited = list(dict.fromkeys(i for claim in report.claims for i in claim.evidence_ids if i in evidence))
    claims, by_signal = [], {}
    for claim in report.claims:
        sentence = claim.text if defects else render_claim(claim, evidence)
        ids = claim.evidence_ids or [""]
        for n, evidence_id in enumerate(ids):
            claims.append(Claim(
                id=claim.id if n == 0 else f"{claim.id}{SPLIT}{n + 1}", text=sentence, evidence_id=evidence_id,
                quote=(claim.quote or "") if n == 0 else "",
            ))
        if claim.signal:
            by_signal.setdefault(claim.signal.split(".", 1)[0], []).append(claim.id)
    abstains = report.outcome in SCREEN_OUTCOMES
    causes = [
        RankedCause(
            cause=c.cause, level=c.level, share=c.share, share_note="" if c.share is not None else "not determined",  # type: ignore[arg-type]
            claim_ids=by_signal.get(c.cause, []),
        )
        for c in report.causes
    ]
    return Report(
        incident_id=incident_id, investigation_id=report.investigation_id, outcome=SCREEN_OUTCOMES.get(report.outcome, "causes"),
        headline=report.uncertainty or "", causes=causes, claims=claims,
        evidence=[
            evidence_item(i, evidence[i], quotes_of(report, i))
            for i in cited
        ], retest={"status": retest_status},
        validated=not defects, incomplete=incomplete or bool(defects), abstain_reason=report.outcome if abstains else "",
        steps_used=steps_used, model_calls=model_calls,
    )


def _outcome_back(report: Report) -> str:
    if report.abstain_reason in SCREEN_OUTCOMES:
        return report.abstain_reason
    if report.outcome == "causes":
        return report.causes[0].cause if len(report.causes) == 1 else constants.OUTCOME_MULTI_CAUSE
    return {v: k for k, v in reversed(SCREEN_OUTCOMES.items())}.get(report.outcome, constants.OUTCOME_CAUSE_UNKNOWN)


def from_screen(report: Report) -> CheckedReport:
    """The validator's report from the screen's. Split claims (``<id>#n``) are merged back into one claim with several ids."""
    merged: dict[str, dict] = {}
    for claim in report.claims:
        base = claim.id.split(SPLIT, 1)[0]
        entry = merged.setdefault(base, {"text": claim.text, "ids": [], "quote": claim.quote or None})
        if claim.evidence_id and claim.evidence_id not in entry["ids"]:
            entry["ids"].append(claim.evidence_id)
    claims = tuple(CheckedClaim(id=i, text=e["text"], evidence_ids=e["ids"], quote=e["quote"]) for i, e in merged.items())
    causes = tuple(CheckedCause(cause=c.cause, level=c.level, share=c.share) for c in report.causes)
    return CheckedReport(
        investigation_id=report.investigation_id, outcome=_outcome_back(report), causes=causes, claims=claims,
        uncertainty=report.headline or None,
    )


def evidence_from_screen(report: Report) -> dict[str, Evidence]:
    """Minimal tool evidence from the screen's list: enough to re-run the citation validator (numbers, summary, quotable text)."""
    return {
        item.id: Evidence(
            tool=item.tool, args={}, as_of="", status=Status.OK, summary=item.summary, numbers=dict(item.numbers),
            data={"untrusted_text": list(item.untrusted_text)}, provisional=item.provisional,
        )
        for item in report.evidence
    }
