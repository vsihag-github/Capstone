"""Report schema and citation validator (T9). Code checks every claim; the model never fills a number.

A report is a list of claims. A claim is a sentence with `{placeholders}` for numbers, the ids of the evidence it rests on, and
optionally a verbatim quote. Code fills the placeholders from the cited evidence (`render_claim`), so a number in a finished
report is a number a tool returned. The validator rejects:

* `uncited_claim`            a claim with no evidence id;
* `unknown_evidence_id`      an id that is not in this investigation's evidence (wrong or invented id);
* `unknown_placeholder`      a `{name}` that is not a number of any cited evidence (or a format spec such as `{x:.2f}`);
* `altered_number`           a literal number in the text that no cited evidence holds (the model typed one);
* `quote_not_verbatim`       a quote that does not occur word for word (whitespace collapsed) in a cited evidence;
* `wrong_tool`               a claim for a signal whose tool is not among the cited evidence;
* `unknown_signal`           a claim naming a signal that is not in `spec/causes.toml`;
* `bad_outcome`, `unknown_cause`, `bad_level`  the headline of the report is not one the rules can produce.

Nothing here reads the clock, the network or the sealed truth.
"""

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from string import Formatter

from pydantic import BaseModel, ConfigDict, Field

from rca.core.constants import CONFIDENCE_LEVELS, OUTCOME_LABELS
from rca.core.spec import Spec
from rca.tools import Evidence

UNCITED, UNKNOWN_ID, UNKNOWN_PLACEHOLDER = "uncited_claim", "unknown_evidence_id", "unknown_placeholder"
ALTERED_NUMBER, QUOTE, WRONG_TOOL, UNKNOWN_SIGNAL = "altered_number", "quote_not_verbatim", "wrong_tool", "unknown_signal"
BAD_OUTCOME, UNKNOWN_CAUSE, BAD_LEVEL = "bad_outcome", "unknown_cause", "bad_level"
DEFECTS = (
    UNCITED,
    UNKNOWN_ID,
    UNKNOWN_PLACEHOLDER,
    ALTERED_NUMBER,
    QUOTE,
    WRONG_TOOL,
    UNKNOWN_SIGNAL,
    BAD_OUTCOME,
    UNKNOWN_CAUSE,
    BAD_LEVEL,
)

_NUMBER = re.compile(r"(?<![\w.])-?\d+(?:[.,]\d+)*(?:[eE][+-]?\d+)?")
_SPACE = re.compile(r"\s+")


class Claim(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    text: str  # numbers appear as {names} of the cited evidence; code fills them
    evidence_ids: list[str] = Field(default_factory=list)
    quote: str | None = None  # a verbatim quote from a cited evidence (a ticket, a change note ...)
    signal: str | None = None  # the signal of spec/causes.toml the claim reports, when it reports one


class RankedCause(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    cause: str
    level: str
    share: float | None = None  # explained share (code-computed), None when not determined


class Report(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    investigation_id: str
    outcome: str  # a cause id, or an outcome label from rca.core.constants
    causes: list[RankedCause] = Field(default_factory=list)
    claims: list[Claim] = Field(default_factory=list)
    uncertainty: str | None = None


@dataclass(frozen=True)
class Defect:
    code: str
    claim_id: str | None
    detail: str


def fmt(value: float) -> str:
    """One way to print a tool number (4 significant digits), used by the filler and by the checker, so they cannot disagree."""
    if float(value).is_integer() and abs(value) < 1e15:
        return str(int(value))
    rounded = float(f"{value:.4g}")
    return f"{rounded:.0f}" if 1e4 <= abs(rounded) < 1e15 else f"{value:.4g}"


def _norm(text: str) -> str:
    return _SPACE.sub(" ", text).strip()


def _strings(value: object):
    if isinstance(value, str):
        yield value
    elif isinstance(value, Mapping):
        for item in value.values():
            yield from _strings(item)
    elif isinstance(value, list | tuple):
        for item in value:
            yield from _strings(item)


def quotable(evidence: Evidence) -> list[str]:
    """The strings a claim may quote: the summary and every string the tool put in `data` (notes, snippets, log lines)."""
    return [_norm(s) for s in (evidence.summary, evidence.reason, *_strings(evidence.data)) if s]


def _numbers_in(text: str) -> set[str]:
    return {m.group().replace(",", "") for m in _NUMBER.finditer(text)}


def _equal(a: str, b: str) -> bool:
    try:
        return float(a) == float(b)
    except ValueError:
        return a == b


def known_numbers(evidence: Evidence) -> set[str]:
    """Every number a claim may state about this evidence: the tool numbers (as printed by `fmt`) and the digits the tool wrote
    in its one-line summary, its reason, its window and its session count. Numbers deep in `data` are not allowed: a claim that
    needs one must quote it, or the tool must publish it as a number."""
    found = {fmt(v) for v in evidence.numbers.values()}
    found |= _numbers_in(evidence.summary) | _numbers_in(evidence.reason)
    found |= _numbers_in(json.dumps({"window": evidence.window, "n": evidence.n_sessions}, default=str))
    return found


def placeholders(text: str) -> list[tuple[str, str | None]]:
    """(name, format_spec) of every field in the text; a literal brace that does not parse counts as a bad placeholder."""
    try:
        return [(name, spec) for _, name, spec, _ in Formatter().parse(text) if name is not None]
    except ValueError:
        return [("<unparsable>", None)]


def render_claim(claim: Claim, evidence: Mapping[str, Evidence]) -> str:
    """The sentence with every placeholder filled from the cited evidence. Raises KeyError if one cannot be (validate first)."""
    values: dict[str, str] = {}
    for evidence_id in claim.evidence_ids:
        for name, value in evidence[evidence_id].numbers.items():
            values.setdefault(name, fmt(value))
    return claim.text.format_map(values)


def validate_claim(claim: Claim, evidence: Mapping[str, Evidence], spec: Spec | None = None) -> list[Defect]:
    found: list[Defect] = []

    def bad(code: str, detail: str) -> None:
        found.append(Defect(code, claim.id, detail))

    if not claim.evidence_ids:
        bad(UNCITED, "the claim cites no evidence")
        return found
    unknown = [i for i in claim.evidence_ids if i not in evidence]
    if unknown:
        bad(UNKNOWN_ID, f"not in this investigation: {', '.join(unknown)}")
        return found
    cited = [evidence[i] for i in claim.evidence_ids]
    available = {name for item in cited for name in item.numbers}
    allowed = set().union(*(known_numbers(item) for item in cited))
    literal = []
    for part, name, field_spec, _ in _fields(claim.text):
        literal.append(part)
        if name is not None and (name not in available or field_spec):
            bad(UNKNOWN_PLACEHOLDER, f"{{{name}{':' + field_spec if field_spec else ''}}} is not a number of the cited evidence")
    signal = None
    if claim.signal is not None and spec is not None:
        signal = next((s for c in spec.causes.cause.values() for s in c.signals if s.id == claim.signal), None)
        if signal is None:
            bad(UNKNOWN_SIGNAL, f"no signal {claim.signal!r} in the specification")
        elif signal.tool not in {item.tool for item in cited}:
            bad(WRONG_TOOL, f"{claim.signal} is read from {signal.tool}, which is not among the cited evidence")
        else:
            allowed |= _numbers_in(
                signal.supports_claim + " " + (signal.contradicts_claim or "")
            )  # thresholds the template names
    for token in sorted(_numbers_in(" ".join(literal))):
        if not any(_equal(token, other) for other in allowed):
            bad(ALTERED_NUMBER, f"{token} is not a number of the cited evidence")
    if claim.quote is not None:
        wanted = _norm(claim.quote)
        if not wanted or not any(wanted in text for item in cited for text in quotable(item)):
            bad(QUOTE, "the quote does not occur word for word in the cited evidence")
    return found


def _fields(text: str):
    """(literal text before the field, field name or None, format spec, conversion) for each piece of the template."""
    try:
        yield from Formatter().parse(text)
    except ValueError:
        yield ("", "<unparsable>", "", None)


def validate_report(report: Report, evidence: Mapping[str, Evidence], spec: Spec | None = None) -> list[Defect]:
    """Every defect of the report (empty means it may be shown). Claim ids must be unique."""
    found: list[Defect] = []
    if report.outcome not in OUTCOME_LABELS and (spec is None or report.outcome not in spec.causes.cause):
        found.append(Defect(BAD_OUTCOME, None, f"{report.outcome!r} is not a cause or an outcome label"))
    for ranked in report.causes:
        if spec is not None and ranked.cause not in spec.causes.cause:
            found.append(Defect(UNKNOWN_CAUSE, None, f"unknown cause {ranked.cause!r}"))
        if ranked.level not in CONFIDENCE_LEVELS:
            found.append(Defect(BAD_LEVEL, None, f"unknown level {ranked.level!r}"))
    seen: set[str] = set()
    for claim in report.claims:
        if claim.id in seen:
            found.append(Defect(UNCITED, claim.id, "duplicate claim id"))
        seen.add(claim.id)
        found += validate_claim(claim, evidence, spec)
    return found


def render_report(report: Report, evidence: Mapping[str, Evidence], spec: Spec | None = None) -> list[str]:
    """The finished sentences, only for a report with no defect."""
    defects = validate_report(report, evidence, spec)
    if defects:
        raise ValueError("report has defects: " + "; ".join(f"{d.code}({d.claim_id})" for d in defects))
    return [render_claim(claim, evidence) for claim in report.claims]
