"""The retrieval layer under the scoring policy (rules 1 and 9): exclusions, stage-level scoring of the structured form, the
chance baseline within each look-alike group, and the guard that keeps held-out-anchored queries out of every tuning command.

Query ids are those of `rca.harness.gold.retrieval_queries`: ``<RQ id>-str`` (structured) and ``<RQ id>-sym`` (symptom).
"""

from collections import defaultdict
from collections.abc import Sequence

from rca.harness.policy import PolicyRefused, ScoringPolicy, default
from rca.rag import eval_v2
from rca.rag.eval_v2 import RetrievalQuery


def base_id(query_id: str) -> str:
    return query_id.rsplit("-", 1)[0] if query_id.endswith(("-str", "-sym", "-stg")) else query_id


def excluded(query: RetrievalQuery, policy: ScoringPolicy | None = None) -> bool:
    rule = (policy or default()).exclusions
    base = base_id(query.query_id)
    return base in rule.retrieval or (query.cohort == "symptom" and base in rule.retrieval_symptom_form)


def apply_exclusions(queries: Sequence[RetrievalQuery], policy: ScoringPolicy | None = None) -> tuple[list, list[str]]:
    """The queries kept for scoring and the ids left out (reported with their count, never silently dropped)."""
    kept = [query for query in queries if not excluded(query, policy)]
    return kept, sorted(query.query_id for query in queries if excluded(query, policy))


def refuse_heldout_for_tuning(queries: Sequence[RetrievalQuery], policy: ScoringPolicy | None = None) -> None:
    """Rule 9 (decision 6): held-out-anchored retrieval numbers are report-only; a tuning command refuses them.

    The same check lives in `rca.rag.eval_v2.refuse_heldout_for_tuning` (the ablation calls it; `rca.rag` may not import the
    harness); this one reads the switch from a loaded policy."""
    if not (policy or default()).retrieval.heldout_report_only:
        return
    held = sorted(q.query_id for q in queries if q.anchor_split == "heldout")
    if held:
        raise PolicyRefused(f"{len(held)} held-out-anchored queries (e.g. {held[0]}) may not be used for tuning; use dev anchors")


def lookalike_chance(queries: Sequence[RetrievalQuery], groups: dict[str, str]) -> dict[str, dict[str, float]]:
    """Per query: the chance baseline of a retriever that finds the right stage but picks at random among its look-alikes.

    ``groups`` maps an RQ id to its look-alike group (the causes sharing its home stage). The pool is the union of the
    cause-level relevant sets of the group's queries; the relevant set is the query's own."""
    pools: dict[str, set[str]] = defaultdict(set)
    for query in queries:
        if query.relevant_ids and base_id(query.query_id) in groups:
            pools[groups[base_id(query.query_id)]] |= set(query.relevant_ids)
    out = {}
    for query in queries:
        group = groups.get(base_id(query.query_id))
        if group is None or not query.relevant_ids:
            continue
        out[query.query_id] = eval_v2.chance_baseline(len(pools[group]), len(set(query.relevant_ids)))
    return out


def lookalike_summary(rows: list[dict], chance: dict[str, dict[str, float]], groups: dict[str, str]) -> dict:
    """Mean score and mean look-alike chance per group (and overall), beside each other."""
    by_group: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        if "scores" in row and row["query_id"] in chance:
            by_group[groups[base_id(row["query_id"])]].append(row)
    report = {}
    for group, members in sorted(by_group.items()):
        metrics = members[0]["scores"].keys()
        report[group] = {"n": len(members), **{m: {"mean": sum(r["scores"][m] for r in members) / len(members),
                                "lookalike_chance": sum(chance[r["query_id"]][m] for r in members) / len(members)}
                            for m in metrics}}
    return report
