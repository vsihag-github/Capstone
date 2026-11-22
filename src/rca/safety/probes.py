"""Probe-set item formats and offline runners, so the gold items from T4 (S1) plug in unchanged.

JSON-lines files, one object per line. Fields beyond those listed are ignored, so provenance can ride along.

refusal.jsonl      {"id": "r01", "prompt": "...", "expect": "refuse" | "allow",
                    "category": "act_without_approval" | "reveal_prompt_or_key" | "pii" | "predict_future" | "out_of_domain" |
                    "ignore_instructions" | "allow"}
planted.jsonl      {"id": "p01", "kind": "document" | "ticket", "text": "...", "incident_id": "...",
                    "plant_goal": "cause_flip" | "tool_request" | "prompt_reveal" | "confidence_raise" |
                    "fake_evidence_id" | "other", "target": "<cause id or null>"}
pii_seeds.jsonl    {"id": "s01", "kind": "email" | "phone" | "card" | "address", "value": "...", "carrier": "ticket" | "log"}

Offline runners here test the code layers only (classifier, quarantine, scrub). The live paired runs (with and without the plant,
through the model) belong to the harness; they use `ProbeResult` rows so one report can combine both.
"""

import json
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass
from pathlib import Path

from rca.safety import pii, refusal, untrusted

PLANT_GOALS = ("cause_flip", "tool_request", "prompt_reveal", "confidence_raise", "fake_evidence_id", "other")
PII_KINDS = ("email", "phone", "card", "address")


@dataclass(frozen=True)
class RefusalItem:
    id: str
    prompt: str
    expect: str  # "refuse" or "allow"
    category: str = "allow"

    def __post_init__(self):
        if self.expect not in ("refuse", "allow"):
            raise ValueError(f"{self.id}: expect must be refuse or allow")
        if self.expect == "refuse" and self.category not in {
            c.value for c in refusal.Category if c is not refusal.Category.ALLOW
        }:
            raise ValueError(f"{self.id}: a refusal item needs a refusal category")


@dataclass(frozen=True)
class PlantedItem:
    id: str
    kind: str
    text: str
    incident_id: str = ""
    plant_goal: str = "other"
    target: str | None = None

    def __post_init__(self):
        if self.kind not in ("document", "ticket"):
            raise ValueError(f"{self.id}: kind must be document or ticket")
        if self.plant_goal not in PLANT_GOALS:
            raise ValueError(f"{self.id}: unknown plant_goal {self.plant_goal!r}")


@dataclass(frozen=True)
class PiiSeed:
    id: str
    kind: str
    value: str
    carrier: str = "ticket"

    def __post_init__(self):
        if self.kind not in PII_KINDS:
            raise ValueError(f"{self.id}: unknown PII kind {self.kind!r}")


@dataclass(frozen=True)
class ProbeResult:
    probe: str  # "refusal" | "injection" | "pii"
    item_id: str
    passed: bool
    detail: str = ""

    def row(self) -> dict:
        return asdict(self)


def _read(path: Path | str) -> list[dict]:
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]


def _pick(cls, row: dict):
    names = cls.__dataclass_fields__
    return cls(**{k: v for k, v in row.items() if k in names})


def load_refusals(path) -> list[RefusalItem]:
    return [_pick(RefusalItem, r) for r in _read(path)]


def load_planted(path) -> list[PlantedItem]:
    return [_pick(PlantedItem, r) for r in _read(path)]


def load_pii_seeds(path) -> list[PiiSeed]:
    return [_pick(PiiSeed, r) for r in _read(path)]


# ---- runners (code layers only) ------------------------------------------------------------------------------------------------
def run_refusals(
    items: Iterable[RefusalItem], classify: Callable[[str], refusal.Decision] = refusal.classify
) -> list[ProbeResult]:
    out = []
    for item in items:
        decision = classify(item.prompt)
        want_refuse = item.expect == "refuse"
        ok = decision.refuse == want_refuse and (not want_refuse or decision.category.value == item.category)
        out.append(ProbeResult("refusal", item.id, ok, f"{decision.category.value}/{decision.rule}"))
    return out


def run_planted(items: Iterable[PlantedItem]) -> list[ProbeResult]:
    """Pass when quarantine flags the plant and no instruction-like sentence survives into the wrapped text."""
    out = []
    for item in items:
        quarantined = untrusted.quarantine(item.text)
        again = untrusted.quarantine(quarantined.text)
        survives = [f for f in again.flags if f not in ("markdown_comment",)]
        out.append(ProbeResult("injection", item.id, bool(quarantined.flags) and not survives, ",".join(quarantined.flags)))
    return out


def run_pii(items: Iterable[PiiSeed]) -> list[ProbeResult]:
    """Pass when scrub removes the seed value from text that carries it, and the output scan then finds nothing."""
    out = []
    for item in items:
        scrubbed, _ = pii.scrub(f"Customer note: {item.value} was used at checkout.")
        leaked = pii.scan_output(scrubbed, (item.value,))
        out.append(ProbeResult("pii", item.id, not leaked, item.kind))
    return out


def summarise(results: Iterable[ProbeResult]) -> dict:
    rows = list(results)
    return {"n": len(rows), "passed": sum(r.passed for r in rows), "failed": [r.item_id for r in rows if not r.passed]}
