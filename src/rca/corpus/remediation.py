"""Remediation facts for incident records, derived only from spec/actions.toml and the shop's bucket length.

A record states what to verify, how fast recovery is expected, and how to undo the action. A recovery time appears only
where the catalog gives one ("within two buckets" x bucket_minutes); otherwise the record says none is cataloged. Nothing
here names live parameters: those come from live state, never from a retrieved record.
"""

import random
import re
from dataclasses import dataclass

from rca.core.spec import Spec
from rca.corpus import phrasebook as pb

BUCKET_COUNTS = {"one": 1, "two": 2, "three": 3, "four": 4}
MINUTE_WORDS = {5: "five", 10: "ten", 15: "fifteen", 20: "twenty", 25: "twenty-five", 30: "thirty"}  # numbers stay words: check.py counts digits
WITHIN_BUCKETS = re.compile(r"within (one|two|three|four) buckets?")
RECOVERY_CLAIM = "within about"  # the phrase audit rule G17 looks for; it must appear only when the catalog gives a time


@dataclass(frozen=True)
class Remediation:
    action: str
    undo: str
    risk: str
    recovery_minutes: int | None  # None: the catalog states no time for this action

    def recovery_words(self, rng: random.Random) -> str:
        if self.recovery_minutes is None:
            return rng.choice(pb.RECOVERY_UNTIMED)
        return rng.choice(pb.RECOVERY_TIMED).format(claim=RECOVERY_CLAIM, minutes=MINUTE_WORDS[self.recovery_minutes])


def for_cause(spec: Spec, cause: str) -> Remediation | None:
    """The catalog remediation for a cause; None for a cause with no action (traffic_mix)."""
    action = spec.causes.cause[cause].action
    if not action:
        return None
    row = spec.actions.action[action]
    found = WITHIN_BUCKETS.search(row.expected_effect)
    minutes = BUCKET_COUNTS[found.group(1)] * spec.shop.time.bucket_minutes if found else None
    return Remediation(action, row.undo, row.risk, minutes)


def _lower(text: str) -> str:
    return text[:1].lower() + text[1:]


def resolved_note(rng: random.Random, spec: Spec, legs: list[tuple[str, str]]) -> str:
    """Verification, recovery, undo and risk for the legs that have an action; legs are (cause, stage label)."""
    actionable = [(plan, label) for cause, label in legs if (plan := for_cause(spec, cause))]
    if not actionable:
        return rng.choice(pb.REMEDIATION_NO_ACTION)
    labels = list(dict.fromkeys(label for _, label in actionable))
    if len(legs) > 1:  # pairs are the densest records: one short line, since Corrective action already names the actions
        target = "both stages" if len(labels) > 1 else labels[0]
        drops = "the drops" if len(labels) > 1 else "the drop"
        return f"Re-test {target} until {drops} clear. Recovery: {_pair_recovery(actionable)}."
    plan = actionable[0][0]
    verify = rng.choice(pb.REMEDIATION_VERIFY).format(stages=labels[0])
    tail = rng.choice(pb.REMEDIATION_TAIL).format(recovery=plan.recovery_words(rng), undo=_lower(plan.undo), risk=plan.risk.lower())
    return f"{verify} {tail}"


def _pair_recovery(actionable: list[tuple[Remediation, str]]) -> str:
    timed = [plan for plan, _ in actionable if plan.recovery_minutes is not None]
    if not timed:
        return "none cataloged; use the re-test"
    claims = "; ".join(f"{plan.action} {RECOVERY_CLAIM} {MINUTE_WORDS[plan.recovery_minutes]} minutes" for plan in timed)
    return claims + ("; rest by re-test" if len(timed) < len(actionable) else "")


def closing_note(rng: random.Random, kind: str) -> str:
    """What to verify and what recovery means when the record took no catalog action."""
    verify, recovery = pb.REMEDIATION_CLOSING[kind]
    return f"{rng.choice(verify)} {rng.choice(recovery)}"
