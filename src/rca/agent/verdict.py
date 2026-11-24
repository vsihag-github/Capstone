"""The verdict engine (T6): signal labels, confidence level, ranking and outcome, all in code.

No model and no arithmetic by a model. Input: the tool `Evidence` records an investigation collected, the incident context
(estimated onset, trigger bucket) and the status of the re-test. Output: a `Verdict` holding one `Label` per signal of
`spec/causes.toml`, a `CauseVerdict` (level, score, counts) per cause, the ranking and the outcome class. Every threshold is read
from `spec/thresholds.toml` (the signal evaluators are in `verdict_signals.py`).

Rules in one place
------------------
* A label is `supports`, `contradicts`, `neutral` or `unavailable`. A tool that gave no answer, a number a tool did not provide,
  or a tool that was not run is `unavailable` with a reason from `UNAVAILABLE_REASONS`. **Unavailable is never read as zero or as
  a contradiction**: it weighs nothing, and when the signal is critical it blocks High.
* Weight: a time-aligned signal weighs `levels.weight_aligned` (2), any other `levels.weight_other` (1).
  score = weight of supports - weight of contradicts.
* High (the spec's rubric): at least `high_min_supports` supports, at least `high_min_aligned_supports` of them time-aligned, no
  contradicts, every critical signal available. Medium (our definition; the spec leaves it open): score > 0, no critical signal
  contradicts, and at least one support that is critical or time-aligned. Low: everything else.
* Ranking: level, then score, then the fixed `tie_break.order` as the last resort.
* Outcome: re-test `recovered` -> No confirmed drop; `waiting` / `not_yet_confirmable` -> not yet confirmable; `unavailable` ->
  evidence missing. With a confirmed drop: one cause at Medium or better -> that cause; two or more -> Multi-cause; none ->
  "evidence missing or conflicting" when a supported cause lacks a critical signal (or most signals are unavailable), else
  "cause unknown".
"""

from collections.abc import Sequence
from dataclasses import asdict, dataclass, field

from rca.agent.verdict_signals import (
    CONTRADICTS,
    NEUTRAL,
    SUPPORTS,
    TEXT_PREFIX,
    UNAVAILABLE,
    Box,
    Label,
    Situation,
    label_signal,
)
from rca.core.constants import (
    CONFIDENCE_LEVELS,
    OUTCOME_CAUSE_UNKNOWN,
    OUTCOME_EVIDENCE_MISSING,
    OUTCOME_MULTI_CAUSE,
    OUTCOME_NO_CONFIRMED_DROP,
    OUTCOME_NOT_YET_CONFIRMABLE,
)
from rca.core.spec import Spec
from rca.tools import Evidence

__all__ = [
    "CONTRADICTS",
    "NEUTRAL",
    "SUPPORTS",
    "UNAVAILABLE",
    "CauseVerdict",
    "Label",
    "Situation",
    "Verdict",
    "decide",
    "grade",
    "rank",
]

LEVEL_RANK = {"High": 3, "Medium": 2, "Low": 1}


@dataclass(frozen=True)
class CauseVerdict:
    cause: str
    level: str
    score: int
    supports: int
    contradicts: int
    aligned_supports: int
    critical_unavailable: tuple[str, ...]
    critical_contradicted: tuple[str, ...]
    supporting: tuple[str, ...]
    contradicting: tuple[str, ...]
    unavailable: tuple[str, ...]


@dataclass(frozen=True)
class Verdict:
    outcome: str  # a cause id, "Multi-cause", or an outcome label from rca.core.constants
    causes: tuple[CauseVerdict, ...]  # all seven, ranked
    labels: tuple[Label, ...]
    established: tuple[str, ...]  # the causes at Medium or better, in rank order
    notes: tuple[str, ...] = field(default=())

    @property
    def ranked(self) -> list[str]:
        return [c.cause for c in self.causes]

    def to_dict(self) -> dict:
        return asdict(self)


# ------------------------------------------------------------------------------------------------------------ confidence
def grade(spec: Spec, cause_id: str, labels: Sequence[Label]) -> CauseVerdict:
    """The level of one cause from its labels. Pure function of the labels, monotone in contradictions."""
    levels = spec.thresholds.levels
    mine = [lab for lab in labels if lab.cause == cause_id]
    weight = {True: levels.weight_aligned, False: levels.weight_other}
    sup = [lab for lab in mine if lab.label == SUPPORTS]
    con = [lab for lab in mine if lab.label == CONTRADICTS]
    score = sum(weight[lab.aligned] for lab in sup) - sum(weight[lab.aligned] for lab in con)
    aligned_supports = sum(lab.aligned for lab in sup)
    crit_missing = tuple(lab.signal for lab in mine if lab.critical and lab.label == UNAVAILABLE)
    crit_against = tuple(lab.signal for lab in con if lab.critical)
    if (
        len(sup) >= levels.high_min_supports
        and aligned_supports >= levels.high_min_aligned_supports
        and not con
        and not crit_missing
    ):
        level = "High"
    elif score > 0 and not crit_against and any(lab.critical or lab.aligned for lab in sup):
        level = "Medium"
    else:
        level = "Low"
    if sup and all(lab.signal.startswith(TEXT_PREFIX) for lab in sup):  # text alone caps a cause (UC2 safeguard 3)
        cap = spec.thresholds.text.text_only_cap
        level = cap if LEVEL_RANK[level] > LEVEL_RANK[cap] else level
    assert level in CONFIDENCE_LEVELS
    return CauseVerdict(
        cause_id, level, score, len(sup), len(con), aligned_supports, crit_missing, crit_against,
        tuple(lab.signal for lab in sup), tuple(lab.signal for lab in con),
        tuple(lab.signal for lab in mine if lab.label == UNAVAILABLE and not lab.signal.startswith(TEXT_PREFIX)),
    )  # fmt: skip


def rank(spec: Spec, verdicts: Sequence[CauseVerdict]) -> list[CauseVerdict]:
    """Level, then score, then the fixed tie order (a cause missing from the order goes last, by name)."""
    order = {name: i for i, name in enumerate(spec.thresholds.tie_break.order)}
    return sorted(verdicts, key=lambda v: (-LEVEL_RANK[v.level], -v.score, order.get(v.cause, len(order)), v.cause))


# --------------------------------------------------------------------------------------------------------------- outcome
def outcome_of(
    retest: str, ranked: Sequence[CauseVerdict], labels: Sequence[Label]
) -> tuple[str, tuple[str, ...], tuple[str, ...]]:
    established = tuple(v.cause for v in ranked if LEVEL_RANK[v.level] >= LEVEL_RANK["Medium"])
    if retest == "recovered":
        return OUTCOME_NO_CONFIRMED_DROP, established, ("the re-test did not confirm the drop",)
    if retest in ("waiting", "not_yet_confirmable"):
        return OUTCOME_NOT_YET_CONFIRMABLE, established, ("the drop is not yet confirmable",)
    if retest != "confirmed":
        return OUTCOME_EVIDENCE_MISSING, established, (f"the re-test is {retest}",)
    if len(established) == 1:
        return established[0], established, ()
    if len(established) > 1:
        return OUTCOME_MULTI_CAUSE, established, ()
    supported_but_blind = [v for v in ranked if v.supports and v.critical_unavailable]
    numeric = [lab for lab in labels if not lab.signal.startswith(TEXT_PREFIX)]
    mostly_blind = sum(lab.label == UNAVAILABLE for lab in numeric) * 2 > len(numeric)
    if supported_but_blind or mostly_blind:
        return (
            OUTCOME_EVIDENCE_MISSING,
            established,
            ("a supported cause lacks a critical signal, or most signals are unavailable",),
        )
    return OUTCOME_CAUSE_UNKNOWN, established, ("no cause reaches Medium",)


def decide(
    spec: Spec, evidence: Sequence[Evidence], situation: Situation, *, text: dict[str, tuple[str, str, int | None]] | None = None
) -> Verdict:
    """Label every signal, grade every cause, rank them and say what the outcome is.

    `text` is for the agent: text findings its code has gated (see `verdict_signals.label_signal`). Without it (the rule-based
    baseline) every text signal is unavailable, exactly as before."""
    box = Box(spec, evidence, situation)
    labels = tuple(
        label_signal(box, cause_id, signal, text) for cause_id, cause in spec.causes.cause.items() for signal in cause.signals
    )
    ranked = rank(spec, [grade(spec, cause_id, labels) for cause_id in spec.causes.cause])
    outcome, established, notes = outcome_of(situation.retest, ranked, labels)
    return Verdict(outcome, tuple(ranked), labels, established, notes)
