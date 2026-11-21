"""Validate an LLM-proposed cause order without ranking causes in code.

This is a gate, not an investigator: callers must first label real signals and perform a fresh-data re-test.
No cause is ever selected or reordered by this module.
"""

from collections import Counter
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from rca.core.spec import Spec


class SignalFinding(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    signal: str
    label: Literal["supports", "contradicts", "neutral", "unavailable"]
    evidence_ids: tuple[str, ...] = ()
    aligned: bool = False
    reason: str = ""


class Candidate(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    cause: str
    confidence: Literal["high", "medium", "low"]
    supports: tuple[str, ...] = ()  # signal IDs, not free-form text
    contradicts: tuple[str, ...] = ()
    rationale: str = Field(min_length=1, max_length=1000)


class Ranking(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    abstain: bool
    candidates: tuple[Candidate, ...] = ()  # model's order is preserved
    uncertainty: str = Field(default="", max_length=1000)


def validate_ranking(
    proposal: Ranking,
    findings: dict[str, SignalFinding],
    spec: Spec,
    *,
    retest_status: str,
    investigation_id: str,
    evidence_ids: set[str],
) -> list[str]:
    """Return all gate failures; neither change the model order nor create a verdict."""
    errors: list[str] = []
    if retest_status != "confirmed":
        errors.append("fresh-data re-test is not confirmed")
    if proposal.abstain:
        if proposal.candidates:
            errors.append("abstention cannot include a ranking")
        return errors
    if not proposal.candidates:
        errors.append("a ranking needs at least one candidate or explicit abstention")
    counts = Counter(candidate.cause for candidate in proposal.candidates)
    if any(count > 1 for count in counts.values()):
        errors.append("duplicate cause in ranking")
    for candidate in proposal.candidates:
        cause = spec.causes.cause.get(candidate.cause)
        if cause is None:
            errors.append(f"unknown cause: {candidate.cause}")
            continue
        specified = {signal.id: signal for signal in cause.signals}
        labelled_supports = []
        labelled_contradicts = []
        missing_critical = []
        for signal_id, definition in specified.items():
            finding = findings.get(signal_id)
            if finding is None or finding.label == "unavailable":
                if definition.critical:
                    missing_critical.append(signal_id)
                continue
            if finding.signal != signal_id:
                errors.append(f"finding ID mismatch: {signal_id}")
            if any(not eid.startswith(investigation_id + ":E") or eid not in evidence_ids for eid in finding.evidence_ids):
                errors.append(f"foreign or missing evidence for {signal_id}")
            if finding.label in ("supports", "contradicts") and not finding.evidence_ids:
                errors.append(f"uncited signal: {signal_id}")
            if finding.label == "supports":
                labelled_supports.append(signal_id)
            if finding.label == "contradicts":
                labelled_contradicts.append(signal_id)
        for signal_id in candidate.supports:
            if signal_id not in labelled_supports:
                errors.append(f"unsupported citation for {candidate.cause}: {signal_id}")
        for signal_id in candidate.contradicts:
            if signal_id not in labelled_contradicts:
                errors.append(f"invalid contradiction for {candidate.cause}: {signal_id}")
        if set(labelled_contradicts) - set(candidate.contradicts):
            errors.append(f"unacknowledged counter-evidence for {candidate.cause}")
        cited_supports = set(candidate.supports) & set(labelled_supports)
        if candidate.confidence == "high":
            aligned = any(specified[sid].aligned and findings[sid].aligned for sid in cited_supports)
            distinct_sources = {eid for sid in cited_supports for eid in findings[sid].evidence_ids}
            if len(cited_supports) < 2 or len(distinct_sources) < 2 or not aligned or missing_critical or labelled_contradicts:
                errors.append(f"high confidence gate failed for {candidate.cause}")
        if candidate.confidence == "medium" and not cited_supports:
            errors.append(f"medium confidence needs cited supporting evidence for {candidate.cause}")
    return errors
