"""The live, rule-based report (rule-based baseline, 0 model calls): code-written template claims over the stored evidence.

This is the reporter the live demo uses until the language-model agent exists (docs/deviations.md, 2026-11-23). Nothing here
writes free text: every sentence is a template from `spec/causes.toml` (`supports_claim` / `contradicts_claim`) whose numbers are
placeholders that code fills from the cited evidence, and the only quotes are notes a tool returned. `validate_report` runs
over the result; a claim that does not validate is left out (and counted in the report's uncertainty line), never shown.

An abstention (No confirmed drop, Inconclusive: ...) is reported as that label with its reason and no ranked cause.
"""

import json
from pathlib import Path
from string import Formatter

from rca.agent.rule_baseline import RuleBaselineResult
from rca.agent.validator import Claim, RankedCause, Report, validate_claim, validate_report
from rca.agent.verdict import CONTRADICTS, SUPPORTS
from rca.core.constants import OUTCOME_MULTI_CAUSE
from rca.core.spec import Spec
from rca.tools import Evidence
from rca.ui import report_adapter
from rca.ui.report import Report as ScreenReport

LABEL = "Rule-based report (rule-based baseline, 0 model calls). A language-model explanation is not used."
NO_MODEL = (
    "This report is rule-based: code applied the written rules, no language model was called, "
    "and no model-written explanation is shown."
)


def _change_note(evidence: Evidence, types: tuple[str, ...]) -> str | None:
    """The note of the logged change of one of `types` closest to the onset, verbatim (None when there is none)."""
    changes = [c for c in evidence.data.get("changes", []) if isinstance(c, dict) and c.get("type") in types and c.get("note")]
    if evidence.tool != "change_log" or not changes:
        return None
    return str(min(changes, key=lambda c: abs(c.get("minutes_before_onset") or 0))["note"])


def _text(spec: Spec, signal, supports: bool, evidence: Evidence) -> str:
    """The spec's template, unless it needs a number this evidence does not hold: then a plain sentence without a number."""
    text = signal.supports_claim if supports else signal.contradicts_claim
    names = {name for _, name, _, _ in Formatter().parse(text or "") if name}
    if names <= set(evidence.numbers):
        return text
    types = spec.thresholds.signals.get(signal.id, {}).get("change_types")
    if supports and types:
        return f"A {' or '.join(types)} change is logged in the alignment window around the drop's onset."
    return ""


def _claims(
    spec: Spec, result: RuleBaselineResult, ids: list[str], evidence: dict[str, Evidence]
) -> tuple[list[Claim], list[str]]:
    signals = {s.id: s for cause in spec.causes.cause.values() for s in cause.signals}
    claims: list[Claim] = []
    dropped: list[str] = []
    for cause in result.verdict.established:
        for label in result.verdict.labels:
            if label.cause != cause or label.label not in (SUPPORTS, CONTRADICTS) or label.evidence_index is None:
                continue
            signal = signals[label.signal]
            evidence_id = ids[label.evidence_index]
            text = _text(spec, signal, label.label == SUPPORTS, evidence[evidence_id])
            if not text:
                dropped.append(f"{cause}:{label.signal}: no sentence can be written from the numbers this evidence holds")
                continue
            types = tuple(spec.thresholds.signals.get(label.signal, {}).get("change_types", ()))
            quote = _change_note(evidence[evidence_id], types) if label.label == SUPPORTS and types else None
            claim = Claim(
                id=f"{cause}:{label.signal}", text=text, evidence_ids=[evidence_id], quote=quote, signal=label.signal
            )
            if quote and validate_claim(claim, evidence, spec):
                claim = claim.model_copy(update={"quote": None})
            problems = validate_claim(claim, evidence, spec)
            if problems:
                dropped += [f"{claim.id}: {d.code} ({d.detail})" for d in problems]
            else:
                claims.append(claim)
    return claims, dropped


def build_report(
    investigation_id: str, result: RuleBaselineResult, ids: list[str], evidence: dict[str, Evidence], spec: Spec
) -> tuple[Report, list[str]]:
    """The checked report and the claims that were left out. `ids[i]` is the stored id of `result.evidence[i]`."""
    outcome = result.outcome
    established = list(result.verdict.established) if outcome == OUTCOME_MULTI_CAUSE or outcome in spec.causes.cause else []
    shares = result.attribution.shares if result.attribution else {}
    causes = [
        RankedCause(cause=c.cause, level=c.level, share=shares.get(c.cause))
        for c in result.verdict.causes
        if c.cause in established
    ]
    claims, dropped = _claims(spec, result, ids, evidence) if causes else ([], [])
    notes = [*result.verdict.notes, result.retest.reason] if not causes else []
    if causes and dropped:
        notes.append(f"{len(dropped)} claim(s) failed the citation check and are not shown")
    notes = [n for n in dict.fromkeys(n for n in notes if n)]
    report = Report(
        investigation_id=investigation_id, outcome=outcome, causes=causes, claims=claims,
        uncertainty=" ".join([NO_MODEL, *notes]),
    )  # fmt: skip
    return report, dropped


def screen_report(
    investigation_id: str, incident_id: str, result: RuleBaselineResult, ids: list[str], evidence: dict[str, Evidence], spec: Spec
) -> tuple[ScreenReport, list[str]]:
    """(the screen's report, the defects found and the claims left out). A report with a defect is never served as validated."""
    checked, dropped = build_report(investigation_id, result, ids, evidence, spec)
    defects = [f"{d.code}({d.claim_id})" for d in validate_report(checked, evidence, spec)]
    screen = report_adapter.to_screen(
        checked, evidence, incident_id=incident_id, spec=spec, retest_status=result.retest.status,
        steps_used=len(ids), model_calls=0,
    )  # fmt: skip
    return screen, [*defects, *dropped]


def write_replay(replay_dir: Path, investigation_id: str, screen: ScreenReport) -> Path:
    """A recording the Replay page reads: {"label", "report"}. A presenter can show a finished run without the wait."""
    replay_dir.mkdir(parents=True, exist_ok=True)
    path = replay_dir / f"{investigation_id}.json"
    payload = {"label": f"{investigation_id}: {LABEL}", "report": screen.model_dump(mode="json")}
    path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")
    return path
