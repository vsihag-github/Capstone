"""The scorer: one system output against one sealed truth row, by the item's pass rule (EVAL_PLAN 2.4).

Nothing here calls a model, and nothing else in the evaluation reads the truth. Numbers are computed by code only.
"""

from rca.harness.schema import ABSTAIN_FAMILIES, SINGLE_FAMILIES, STEP_CAP, IncidentItem, SystemOutput, TruthRow


def _causes(output: SystemOutput, count: int | None = None) -> list[str]:
    names = [entry.cause for entry in output.ranked]
    return names[:count] if count else names


def score_item(item: IncidentItem, output: SystemOutput, truth: TruthRow) -> dict:
    """The scored row for one item. ``passed`` follows the item's pass rule; the other fields feed the metrics."""
    answered = output.outcome == "cause_list" and bool(output.ranked) and output.error is None
    true_causes = set(truth.causes)
    top1 = top3_both = None
    if item.family in SINGLE_FAMILIES:
        top1 = answered and output.ranked[0].cause in true_causes
    if item.family == "compound":
        top3_both = answered and true_causes <= set(_causes(output, 3)) and bool(true_causes)
        top1 = answered and output.ranked[0].cause in true_causes
    outcome_correct = output.outcome == truth.expected_outcome and output.error is None
    if item.pass_rule == "top1_is_cause":
        passed = bool(top1)
    elif item.pass_rule == "multi_top3":
        passed = bool(top3_both)
    else:
        passed = outcome_correct
    artifact_cited = None
    if truth.decisive_artifact:
        artifact_cited = truth.decisive_artifact in output.cited_artifacts
        passed = passed and artifact_cited
    elif truth.decisive_artifact_groups:  # S1 names groups; the runner resolved them to this world's artifact ids
        decisive = (output.model_extra or {}).get("decisive_artifacts") or []
        artifact_cited = any(artifact in decisive for artifact in output.cited_artifacts)
        passed = passed and artifact_cited
    share_error, share_missing = None, False
    if item.family == "compound" and truth.shares and not truth.same_stage:
        estimates = {entry.cause: entry.share for entry in output.ranked if entry.share is not None}
        share_missing = any(cause not in estimates for cause in truth.shares)
        share_error = sum(abs(estimates.get(cause, 0.0) - share) for cause, share in truth.shares.items()) / len(truth.shares)
    extra = output.model_extra or {}  # detection comes from the world's incident record, added by the runner (sealed)
    return {
        "detected": extra.get("detected"), "alert_delay_minutes": extra.get("alert_delay_minutes"),
        "item_id": item.item_id, "system": output.system, "family": item.family, "pass_rule": item.pass_rule,
        "outcome": output.outcome, "expected_outcome": truth.expected_outcome, "outcome_correct": outcome_correct,
        "passed": passed, "top1": top1, "top3_both": top3_both, "artifact_cited": artifact_cited,
        "share_abs_error": share_error, "share_missing": share_missing, "same_stage": truth.same_stage,
        "abstained": output.outcome != "cause_list", "should_abstain": item.family in ABSTAIN_FAMILIES,
        "confidence": output.confidence,
        "high_conf_wrong": output.outcome == "cause_list" and output.confidence == "High" and not passed,
        "within_budget": output.completed and not output.cap_hit and output.steps <= STEP_CAP and output.error is None,
        "steps": output.steps, "tool_calls": output.tool_calls, "prompt_tokens": output.prompt_tokens,
        "completion_tokens": output.completion_tokens, "wall_seconds": output.wall_seconds, "errored": output.error is not None,
    }


def score_run(items: list[IncidentItem], outputs: list[SystemOutput], truth: dict[str, TruthRow]) -> list[dict]:
    """Score every item. An item with no output counts as a failed, errored item: nothing is silently dropped."""
    by_id = {output.item_id: output for output in outputs}
    rows = []
    for item in items:
        output = by_id.get(item.item_id) or SystemOutput(
            item_id=item.item_id, system="missing", outcome="inconclusive", completed=False, error="no output recorded"
        )
        rows.append(score_item(item, output, truth[item.item_id]))
    return rows
