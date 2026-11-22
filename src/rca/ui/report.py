"""The report JSON the screens expect from the verdict engine and agent loop (S2 `validator`, agent `reporter`).

This is the contract on the UI side: an investigation that finished and passed the citation validator is served as one `Report`.
`validated` is set only by the validator (code), never by the model. Numbers in `text` fields were filled in by code from
`evidence[].numbers`; the UI shows them as given and never computes one. `share` is the explained share per cause (a fraction in
0..1) from the attribution estimator, or None with `share_note` ("not determined") when same-stage causes cannot be separated.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Level = Literal["High", "Medium", "Low"]
Outcome = Literal["causes", "inconclusive", "no_confirmed_drop", "not_yet_confirmable", "traffic_mix"]


class EvidenceItem(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str
    tool: str
    summary: str
    numbers: dict[str, float] = {}
    untrusted_text: list[str] = []  # quoted shop or corpus text (ticket, log line, change note): shown as plain text only
    provisional: bool = False


class Claim(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str
    text: str
    stance: Literal["supports", "contradicts", "neutral"] = "supports"
    evidence_id: str
    quote: str = ""  # verbatim from the evidence, checked by the validator


class RankedCause(BaseModel):
    model_config = ConfigDict(extra="ignore")
    cause: str
    level: Level
    share: float | None = Field(default=None, ge=0, le=1)
    share_note: str = ""
    claim_ids: list[str] = []


class Report(BaseModel):
    model_config = ConfigDict(extra="ignore")
    incident_id: str
    investigation_id: str
    outcome: Outcome
    headline: str = ""
    causes: list[RankedCause] = []
    claims: list[Claim] = []
    evidence: list[EvidenceItem] = []
    retest: dict = {}  # {"status": "confirmed" | "not_confirmed" | "pending", ...}: the plan builder reads status
    validated: bool = False
    incomplete: bool = False
    abstain_reason: str = ""
    steps_used: int = 0
    model_calls: int = 0
    synthetic: bool = True  # every number in this project is from the synthetic shop; a real feed would set False

    def evidence_by_id(self) -> dict[str, EvidenceItem]:
        return {item.id: item for item in self.evidence}

    def to_plan_dict(self) -> dict:
        """The dict `rca.remediation.plan.propose` takes."""
        return {
            "incident_id": self.incident_id,
            "outcome": "inconclusive" if self.outcome != "causes" else self.causes[0].cause if self.causes else None,
            "incomplete": self.incomplete or not self.validated,
            "retest": self.retest,
            "claims": {c.id: {"evidence_id": c.evidence_id} for c in self.claims},
            "causes": [{"cause": c.cause, "level": c.level, "claim_ids": c.claim_ids} for c in self.causes],
        }

    def dangling_citations(self) -> list[str]:
        """Claim ids that cite evidence the report does not contain (a validated report has none)."""
        known = self.evidence_by_id()
        return [c.id for c in self.claims if c.evidence_id not in known]
