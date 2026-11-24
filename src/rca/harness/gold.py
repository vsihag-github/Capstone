"""Read stream S1's frozen gold set (`eval/`) into the harness types, without changing a frozen file (task G1).

S1 wrote the files in its own vocabulary; the harness (S3) was written against `schema.py`. This module is the one translation:

* an incident row has ``id`` (not ``item_id``) and the families ``single``, ``text_decisive``, ``evidence_missing`` (the harness
  names are ``single_numeric``, ``single_text``, ``missing``); the rest of the row (the injected fault, the seed, the effects)
  is kept whole under ``gold`` because only the runner needs it
  to rebuild the world. A system never receives it (see `worlds`);
* the truth row holds the pass rule, the cause list, a verdict label, and for compounds the counterfactual shares;
* retrieval queries live in ``gold/retrieval.jsonl``; their relevance *rules* in ``truth/retrieval_relevance.jsonl``.

Nothing here reads held-out truth to decide anything; it maps fields.
"""

import json
import sqlite3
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
        pass_rule=row["incident"]["truth"]["pass_rule"], gold=row,  # the gold spec repeats the sealed pass rule
    )


def expected_outcome(row: dict) -> Outcome:
    """The harness outcome a correct system gives: a verdict label wins; otherwise a cause list (single or multi)."""
    label = LABEL_OUTCOMES.get(row.get("outcome", ""))
    if label:
        return label
    if row.get("causes"):
        return "cause_list"
    raise ValueError(f"{row.get('id')}: outcome {row.get('outcome')!r} with no causes")


def truth_from_row(row: dict) -> TruthRow:
    """One truth row as a `TruthRow`; shares are the Shapley shares of the compound's counterfactual (the estimator's)."""
    counterfactual = row.get("counterfactual") or {}
    shares = counterfactual.get("shapley") if counterfactual.get("status") == "determined" else None
    return TruthRow(
        item_id=row["id"], causes=list(row.get("causes", [])), expected_outcome=expected_outcome(row), shares=shares,
        same_stage=bool(counterfactual.get("same_stage", False)),
        share_spread=(counterfactual.get("spread") or {}).get("shapley") if shares else None,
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
    symptom_runbooks: list[str] = Field(default_factory=list)  # symptom text names a stage only: its causes' runbooks
    symptom_cause_any: list[str] = Field(default_factory=list)  # ... an incident record is relevant if it shares any
    pending_labels: bool = False  # the 30 free-written queries wait for pooled human judging: no rule-based relevance


def query_from_rows(row: dict, relevance_row: dict) -> GoldQuery:
    relevance = relevance_row["relevance"]
    rule = relevance.get("relevance_rule") or {}
    return GoldQuery(
        query_id=row["id"], incident=row["incident"], subtype=row["subtype"], text=row["text"],
        structured=(row.get("data") or {}).get("structured"), runbooks=list(rule.get("runbooks", [])),
        cause_set=list(rule.get("cause_set", [])),
        symptom_runbooks=list((relevance.get("symptom_rule") or {}).get("runbooks", [])),
        symptom_cause_any=list((relevance.get("symptom_rule") or {}).get("cause_any", [])),
        cause_less=bool(rule.get("cohort") == "cause_less"),
        pending_labels=relevance.get("relevance") == "pending_pooled_judging",
        prior_cause_set=list((relevance.get("prior_rule") or {}).get("cause_set", [])),
    )


def load_queries(eval_dir: Path) -> list[GoldQuery]:
    """All 80 retrieval queries joined with their sealed relevance rules."""
    rules = {row["id"]: row for row in read_jsonl(Path(eval_dir) / TRUTH_RETRIEVAL)}
    return [query_from_rows(row, rules[row["id"]]) for row in read_jsonl(Path(eval_dir) / GOLD_RETRIEVAL)]


# --- retrieval relevance: the rule resolved against an index ---------------------------------------------------------------

CAP = 5  # EVAL_PLAN 2.2: the gold set is capped at 5 per query so recall@5 can reach 1
AS_OF = "2026-01-01"  # the gold worlds start here (snapshot.py); every corpus record is older


def _facts(gold_row: dict) -> set[str]:
    """Categories, devices and query types an incident touches (its fault slices): the card facts the nearest-record rule uses."""
    found: set[str] = set()
    for fault in gold_row["incident"].get("faults", []):
        slice_ = fault.get("slice") or {}
        for key in ("categories", "devices", "queries"):
            found |= set(slice_.get(key) or [])
    return found


def resolve_relevant(
    index_path: Path, query: GoldQuery, facts: set[str], as_of: str = AS_OF, cap: int = CAP, symptom: bool = False
) -> list[str]:
    """The query's relevant records: its runbook(s), then up to ``cap`` minus those incident records whose cause set equals the
    rule's, nearest first by overlap of categories, devices and query types with the incident's facts, newer first on ties."""
    wanted, books = set(query.cause_set), query.runbooks
    if symptom and query.symptom_cause_any:  # the stage-level rule of the symptom phrasing (GOLD_PRESCREEN 2.1)
        wanted, books = set(query.symptom_cause_any), query.symptom_runbooks
    with sqlite3.connect(f"file:{Path(index_path).resolve()}?mode=ro", uri=True) as db:
        rows = db.execute(
            "SELECT id, type, date, causes, categories, devices, query_types FROM docs WHERE date < ?", [as_of]
        ).fetchall()
    present = {row[0] for row in rows}
    runbooks = sorted(doc for doc in books if doc in present)
    near = []
    for doc, kind, day, causes, categories, devices, query_types in rows:
        have_causes = set(json.loads(causes))
        if kind != "incident" or not (have_causes & wanted if symptom and query.symptom_cause_any else have_causes == wanted):
            continue
        have = {*json.loads(categories), *json.loads(devices), *json.loads(query_types)}
        score = len(have & facts) / len(have | facts) if have | facts else 0.0
        near.append((-score, "".join(chr(255 - ord(c)) for c in day), doc))
    return runbooks[:cap] + [doc for _, _, doc in sorted(near)][: max(0, cap - len(runbooks))]


def retrieval_queries(eval_dir: Path, index_path: Path, only: str = "generated", stage_level: bool = False) -> list:
    """The generated queries as `RetrievalQuery` objects, one per phrasing (structured and symptom), relevance rules resolved.

    With ``stage_level`` only the structured form is returned (id suffix ``-stg``), scored against the stage-level rule
    (``symptom_rule``) instead of its cause set (scoring policy rule 9). Every query carries its anchor's split."""
    from rca.rag.eval_v2 import RetrievalQuery

    rows = read_jsonl(Path(eval_dir) / GOLD_INCIDENTS)
    facts = {row["id"]: _facts(row) for row in rows}
    split = {row["id"]: row["split"] for row in rows}
    out = []
    for query in load_queries(eval_dir):
        if query.subtype != only:
            continue
        forms = (("structured", query.structured, True),) if stage_level else (
            ("structured", query.structured, False), ("symptom", query.text, True))
        for cohort, text, by_stage in forms:
            suffix = "stg" if stage_level else cohort[:3]
            relevant = [] if query.cause_less else resolve_relevant(index_path, query, facts[query.incident], symptom=by_stage)
            out.append(RetrievalQuery(
                query_id=f"{query.query_id}-{suffix}", text=text or "", as_of=AS_OF, cohort=cohort,  # type: ignore[arg-type]
                relevant_ids=relevant, cause_less=query.cause_less, anchor_split=split.get(query.incident),
            ))
    return out


def lookalike_groups(eval_dir: Path) -> dict[str, str]:
    """RQ id -> its look-alike group: the causes that share its home stage (the symptom rule's ``cause_any``)."""
    return {q.query_id: ",".join(sorted(q.symptom_cause_any)) for q in load_queries(eval_dir) if q.symptom_cause_any}


def main(argv: list[str] | None = None) -> int:
    """`python -m rca.harness.gold --index data/corpus.db`: retrieval evaluation v2 on the frozen generated queries (G5)."""
    import argparse

    from rca.harness import retrieval_policy
    from rca.harness.policy import file_sha256 as policy_sha
    from rca.rag import eval_v2
    from rca.rag.embed import default_encoder

    parser = argparse.ArgumentParser(description="Retrieval evaluation v2 on the frozen generated queries, rule-based relevance")
    parser.add_argument("--eval-dir", type=Path, default=Path("eval"))
    parser.add_argument("--index", type=Path, required=True, help="a corpus index built with the same encoder")
    parser.add_argument("--out", type=Path, default=Path("data/eval/retrieval_v2.json"))
    args = parser.parse_args(argv)
    queries, excluded = retrieval_policy.apply_exclusions(retrieval_queries(args.eval_dir, args.index))
    stage, _ = retrieval_policy.apply_exclusions(retrieval_queries(args.eval_dir, args.index, stage_level=True))
    groups = lookalike_groups(args.eval_dir)
    structured = [q for q in queries if q.cohort == "structured"]
    chance = retrieval_policy.lookalike_chance(structured, groups)
    dev_ids = {q.query_id for q in queries if q.anchor_split == "dev"}
    encoder = default_encoder()
    report: dict = {
        "data_label": "synthetic corpus and queries (rule-based relevance, capped at 5 per query); no human label",
        "n_queries": len(queries), "relevant_per_query": sorted({len(q.relevant_ids) for q in queries}), "modes": {},
        "excluded": {"n": len(excluded), "ids": excluded, "policy_sha256": policy_sha()},
        "heldout_anchored": "report only: no tuning command accepts these queries (scoring policy rule 9)",
    }
    for mode in ("keyword", "vector", "hybrid"):
        rows = eval_v2.evaluate_config(args.index, queries, mode, encoder=encoder)
        dev = [r for r in rows if r["query_id"] in dev_ids]
        stage_rows = eval_v2.evaluate_config(args.index, stage, mode, encoder=encoder)
        report["modes"][mode] = {
            "all_generated": eval_v2.summarise(rows), "dev_incidents_only": eval_v2.summarise(dev),
            "structured_stage_level": eval_v2.summarise(stage_rows),
            "structured_lookalike_chance": retrieval_policy.lookalike_summary(rows, chance, groups),
        }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
