"""Read stream S1's frozen gold set (`eval/`) into the harness types, without changing a frozen file (task G1).

S1 wrote the files in its own vocabulary; the harness (S3) was written against `schema.py`. This module is the one translation:

* an incident row has ``id`` (not ``item_id``) and the families ``single``, ``text_decisive``, ``evidence_missing`` (the harness
  names are ``single_numeric``, ``single_text``, ``missing``); the rest of the row (the injected fault, the seed, the effects)
  is kept whole under ``gold`` because only the runner needs it to rebuild the world. A system never receives it (see `worlds`);
* the truth row holds the pass rule, the cause list, a verdict label, and for compounds the counterfactual shares;
* retrieval queries live in ``gold/retrieval.jsonl`` and their relevance *rules* (not record ids) in ``truth/retrieval_relevance.jsonl``.

Nothing here reads held-out truth to decide anything; it maps fields.
"""

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from rca.core import constants
from rca.harness.schema import IncidentItem, Outcome, TruthRow, read_jsonl

FAMILY_MAP = {
    "single": "single_numeric",
    "text_decisive": "single_text",
    "compound": "compound",
    "outside": "outside",
    "transient": "transient",
    "evidence_missing": "missing",
}
LABEL_OUTCOMES: dict[str, Outcome] = {
    constants.OUTCOME_NO_CONFIRMED_DROP: "no_confirmed_drop",
    constants.OUTCOME_CAUSE_UNKNOWN: "inconclusive",
    constants.OUTCOME_EVIDENCE_MISSING: "inconclusive",
    constants.OUTCOME_NOT_YET_CONFIRMABLE: "not_yet_confirmable",
}
GOLD_INCIDENTS, TRUTH_INCIDENTS = "gold/incidents.jsonl", "truth/incidents.jsonl"
GOLD_RETRIEVAL, TRUTH_RETRIEVAL = "gold/retrieval.jsonl", "truth/retrieval_relevance.jsonl"


def is_s1_row(row: dict) -> bool:
    return "id" in row and "item_id" not in row


def harness_family(s1_family: str) -> str:
    try:
        return FAMILY_MAP[s1_family]
    except KeyError:
        raise ValueError(f"unknown gold family {s1_family!r}") from None


def item_from_row(row: dict) -> IncidentItem:
    """One gold incident row as an `IncidentItem`; the whole S1 row rides along under ``gold`` for the runner."""
    return IncidentItem(
        item_id=row["id"], split=row["split"], family=harness_family(row["family"]),  # type: ignore[arg-type]
        pass_rule=row["incident"]["truth"]["pass_rule"], gold=row,  # the gold spec repeats the pass rule S1 seals in the truth row
    )


def expected_outcome(row: dict) -> Outcome:
    """The harness outcome a correct system gives: a verdict label wins; otherwise a cause list (single or multi-cause)."""
    label = LABEL_OUTCOMES.get(row.get("outcome", ""))
    if label:
        return label
    if row.get("causes"):
        return "cause_list"
    raise ValueError(f"{row.get('id')}: outcome {row.get('outcome')!r} with no causes")


def truth_from_row(row: dict) -> TruthRow:
    """One truth row as a `TruthRow`. Shares are the Shapley shares of the compound's counterfactual (the estimator's convention)."""
    counterfactual = row.get("counterfactual") or {}
    shares = counterfactual.get("shapley") if counterfactual.get("status") == "determined" else None
    return TruthRow(
        item_id=row["id"], causes=list(row.get("causes", [])), expected_outcome=expected_outcome(row), shares=shares,
        same_stage=bool(counterfactual.get("same_stage", False)),
        decisive_artifact_groups=list(row.get("decisive_artifact_groups", [])),
    )


def load_items(eval_dir: Path, split: str | None = None) -> list[IncidentItem]:
    rows = read_jsonl(Path(eval_dir) / GOLD_INCIDENTS)
    items = [item_from_row(row) if is_s1_row(row) else IncidentItem.model_validate(row) for row in rows]
    return [item for item in items if split is None or item.split == split]


def load_truth(eval_dir: Path) -> dict[str, TruthRow]:
    rows = read_jsonl(Path(eval_dir) / TRUTH_INCIDENTS)
    truths = [truth_from_row(row) if is_s1_row(row) else TruthRow.model_validate(row) for row in rows]
    return {truth.item_id: truth for truth in truths}


# --- retrieval --------------------------------------------------------------------------------------------------------------


class GoldQuery(BaseModel):
    """One frozen retrieval query. ``structured`` is the symptom summary a detector would write; ``text`` the symptom phrasing."""

    model_config = ConfigDict(extra="allow")
    query_id: str
    incident: str
    subtype: Literal["generated", "free"]
    text: str
    structured: str | None = None
    runbooks: list[str] = Field(default_factory=list)  # reference documents that are relevant
    cause_set: list[str] = Field(default_factory=list)  # an incident record is relevant when its causes equal this set
    cause_less: bool = False
    pending_labels: bool = False  # the 30 free-written queries wait for pooled human judging: no rule-based relevance


def query_from_rows(row: dict, relevance_row: dict) -> GoldQuery:
    relevance = relevance_row["relevance"]
    rule = relevance.get("relevance_rule") or {}
    return GoldQuery(
        query_id=row["id"], incident=row["incident"], subtype=row["subtype"], text=row["text"],
        structured=(row.get("data") or {}).get("structured"), runbooks=list(rule.get("runbooks", [])),
        cause_set=list(rule.get("cause_set", [])), cause_less=bool(rule.get("cohort") == "cause_less"),
        pending_labels=relevance.get("relevance") == "pending_pooled_judging",
        prior_cause_set=list((relevance.get("prior_rule") or {}).get("cause_set", [])),
    )


def load_queries(eval_dir: Path) -> list[GoldQuery]:
    """All 80 retrieval queries joined with their sealed relevance rules."""
    rules = {row["id"]: row for row in read_jsonl(Path(eval_dir) / TRUTH_RETRIEVAL)}
    return [query_from_rows(row, rules[row["id"]]) for row in read_jsonl(Path(eval_dir) / GOLD_RETRIEVAL)]
