"""The metrics of EVAL_PLAN 2.4, computed from scored rows. Every number comes from code, with an interval where it has one."""

from rca.harness import stats
from rca.harness.schema import ABSTAIN_FAMILIES, SINGLE_FAMILIES

LABEL = "synthetic data (simulated shop); not real-world accuracy"
LEVELS = ("High", "Medium", "Low")


def _flags(rows: list[dict], key: str) -> list[float]:
    return [1.0 if row[key] else 0.0 for row in rows if row[key] is not None]


def _mean(rows: list[dict], key: str) -> dict:
    return stats.bootstrap_mean(_flags(rows, key)).as_dict()


def compute_metrics(rows: list[dict]) -> dict:
    """Aggregate one system's scored rows. Same-stage compound pairs stay out of the share error and are counted."""
    singles = [row for row in rows if row["family"] in SINGLE_FAMILIES]
    compounds = [row for row in rows if row["family"] == "compound"]
    shares = [row for row in compounds if row["share_abs_error"] is not None]
    abstain_correct = [1.0 if row["abstained"] and row["should_abstain"] else 0.0 for row in rows]
    abstained = [1.0 if row["abstained"] else 0.0 for row in rows]
    should = [1.0 if row["should_abstain"] else 0.0 for row in rows]
    tool_calls = [float(row["tool_calls"]) for row in rows]
    tokens = [float(row["prompt_tokens"] + row["completion_tokens"]) for row in rows]
    delays = [float(row["alert_delay_minutes"]) for row in rows if row.get("alert_delay_minutes") is not None]
    calibration = {}
    for level in LEVELS:
        answered = [row for row in rows if row["confidence"] == level and not row["abstained"]]
        calibration[level] = {"n": len(answered), "accuracy": stats.bootstrap_mean(_flags(answered, "passed")).as_dict()}
    return {
        "data_label": LABEL,
        "n_items": len(rows),
        "n_errored": sum(row["errored"] for row in rows),
        "detection_rate": stats.bootstrap_mean(_flags([r for r in rows if r.get("detected") is not None], "detected")).as_dict(),
        "alert_delay_minutes_mean": stats.bootstrap_mean(delays).as_dict(),
        "alert_delay_median": stats.percentile(delays, 50),
        "alert_delay_p90": stats.percentile(delays, 90),
        "alert_delay_n": len(delays),
        "pass_rate": _mean(rows, "passed"),
        "outcome_accuracy": _mean(rows, "outcome_correct"),
        "top1_recall_single": _mean(singles, "top1"),
        "top3_recall_compound": _mean(compounds, "top3_both"),
        "share_mae_compound": stats.bootstrap_mean([row["share_abs_error"] for row in shares]).as_dict(),
        "share_items_same_stage_excluded": sum(1 for row in compounds if row["same_stage"]),
        "share_items_missing_estimate": sum(1 for row in shares if row["share_missing"]),
        "abstention_precision": stats.bootstrap_ratio(abstain_correct, abstained).as_dict(),
        "abstention_recall": stats.bootstrap_ratio(abstain_correct, should).as_dict(),
        "high_confidence_wrong_rate": _mean(rows, "high_conf_wrong"),
        "calibration": calibration,
        "completion_within_budget": _mean(rows, "within_budget"),
        "tool_calls_mean": stats.bootstrap_mean(tool_calls).as_dict(),
        "tool_calls_p90": stats.percentile(tool_calls, 90),
        "tokens_per_item_mean": stats.bootstrap_mean(tokens).as_dict(),
        "wall_seconds_mean": stats.bootstrap_mean([float(row["wall_seconds"]) for row in rows]).as_dict(),
        "by_family": {
            family: {"n": len(group), "pass_rate": _mean(group, "passed")}
            for family in (*SINGLE_FAMILIES, "compound", *ABSTAIN_FAMILIES)
            if (group := [row for row in rows if row["family"] == family])
        },
    }


BINARY = ("passed", "top1", "top3_both", "outcome_correct", "abstained")


def compare_systems(first: list[dict], second: list[dict], *, metric: str = "passed") -> dict:
    """Paired comparison on the items both systems have: a bootstrap interval of the difference and an exact McNemar test.

    A claim 'first beats second' needs the interval's lower bound above 0; differences inside the interval are not claimed.
    """
    other = {row["item_id"]: row for row in second}
    pairs = [(row[metric], other[row["item_id"]][metric]) for row in first if row["item_id"] in other]
    pairs = [(bool(a), bool(b)) for a, b in pairs if a is not None and b is not None]
    a, b = [x for x, _ in pairs], [y for _, y in pairs]
    return {
        "metric": metric,
        "n_pairs": len(pairs),
        "difference": stats.paired_bootstrap([float(x) for x in a], [float(y) for y in b]).as_dict(),
        "mcnemar": stats.mcnemar_exact(a, b),
    }
