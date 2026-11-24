"""The metrics of EVAL_PLAN 2.4, computed from scored rows. Every number comes from code, with an interval where it has one."""

from rca.harness import stats
from rca.harness.policy import ScoringPolicy, default
from rca.harness.schema import ABSTAIN_FAMILIES, SINGLE_FAMILIES

LABEL = "synthetic data (simulated shop); not real-world accuracy"
LEVELS = ("High", "Medium", "Low")


def _flags(rows: list[dict], key: str) -> list[float]:
    return [1.0 if row[key] else 0.0 for row in rows if row.get(key) is not None]


def _mean(rows: list[dict], key: str) -> dict:
    return stats.bootstrap_mean(_flags(rows, key)).as_dict()


def _count(rows: list[dict], key: str) -> int:
    return sum(1 for row in rows if row.get(key))


def _abstention_row(rows: list[dict]) -> dict:
    correct = [1.0 if row["abstained"] and row["should_abstain"] else 0.0 for row in rows]
    return {"n": len(rows), "pass_rate": _mean(rows, "passed"), "pass_rate_before_policy": _mean(rows, "passed_before_policy"),
            "abstention_precision": stats.bootstrap_ratio(correct, [1.0 if r["abstained"] else 0.0 for r in rows]).as_dict(),
            "abstention_recall": stats.bootstrap_ratio(correct, [1.0 if r["should_abstain"] else 0.0 for r in rows]).as_dict()}


def policy_effects(rows: list[dict], policy: ScoringPolicy | None = None) -> dict:
    """Every number a policy rule changes, beside its value before the rule (rules 1-5 of `spec/scoring_policy.toml`)."""
    policy = policy or default()
    text = [row for row in rows if row.get("text_supported")]
    missing = [row for row in rows if row["family"] == "missing"]
    changelog = [row for row in missing if row.get("evidence_changelog_only")]
    shares = [row for row in rows if row.get("share_abs_error") is not None]
    spreads = [row["share_spread"] for row in shares if row.get("share_spread") is not None]
    dominant = [row for row in rows if row.get("dominant_cause_correct") is not None]
    abstain = [row for row in rows if row["should_abstain"]]
    return {
        "policy_sha256": policy.sha256,
        "pass_rate": {"after": _mean(rows, "passed"), "before": _mean(rows, "passed_before_policy"),
                      "items_changed": sum(1 for r in rows if r["passed"] != r.get("passed_before_policy", r["passed"]))},
        "high_confidence_wrong_rate": {"after": _mean(rows, "high_conf_wrong"),
                                       "before": _mean(rows, "high_conf_wrong_before_policy")},
        "text_supported": {  # rule 3, CONTESTED: both readings side by side
            "n": len(text), "requires_artifact": policy.text_supported.text_supported_requires_artifact,
            "pass_rate": _mean(text, "passed"), "pass_rate_before_policy": _mean(text, "passed_before_policy"),
            "top1_rate": _mean(text, "top1"), "artifact_cited_rate": _mean(text, "artifact_cited"),
            "pass_with_artifact_cited_rate": _mean(text, "passed_with_artifact"),
        },
        "evidence_missing": {  # rule 2: the change-log-only items are their own row
            "changelog_only": {**_abstention_row(changelog), "rule": policy.evidence_missing.changelog_only_pass,
                               "passed_by_cause_below_high": sum(r.get("pass_route") == "cause_below_high" for r in changelog)},
            "other": {**_abstention_row([r for r in missing if not r.get("evidence_changelog_only")]),
                      "rule": policy.evidence_missing.other_pass},
        },
        "shares": {  # rule 4: share error beside the seed spread; same-stage pairs not scored on share
            "n": len(shares), "share_mae": stats.bootstrap_mean([r["share_abs_error"] for r in shares]).as_dict(),
            "spread_mean": stats.bootstrap_mean(spreads).as_dict(),
            "within_tolerance_rate": _mean(shares, "share_within_tolerance"),
            "per_item": [{"item_id": r["item_id"], "share_abs_error": r["share_abs_error"], "spread": r.get("share_spread"),
                          "tolerance": r.get("share_tolerance")} for r in shares],
            "same_stage_not_scored": sum(1 for r in rows if r["family"] == "compound" and r["same_stage"]),
        },
        "dominant_cause_correct": {  # rule 1 (GH-38) applies to this metric only
            "rate": _mean(dominant, "dominant_cause_correct"), "n": len(dominant),
            "excluded": _count(rows, "dominant_cause_excluded"),
            "excluded_ids": sorted(r["item_id"] for r in rows if r.get("dominant_cause_excluded")),
        },
        "abstained_correctly": {  # rule 5: beside the exact-outcome pass rate of the abstain family
            "rate": _mean(abstain, "abstained_correctly"), "n": len(abstain),
            "exact_outcome_pass_rate": _mean(abstain, "passed"),
        },
    }


def compute_metrics(rows: list[dict], policy: ScoringPolicy | None = None) -> dict:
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
        "policy": policy_effects(rows, policy),
        "by_family": {
            family: {"n": len(group), "pass_rate": _mean(group, "passed"),
                     "pass_rate_before_policy": _mean(group, "passed_before_policy")}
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
