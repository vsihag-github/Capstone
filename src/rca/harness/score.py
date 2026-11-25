"""The scorer: one system output against one sealed truth row, by the item's pass rule (EVAL_PLAN 2.4) under the scoring policy.

Nothing here calls a model, and nothing else in the evaluation reads the truth. Numbers are computed by code only.
The policy (`spec/scoring_policy.toml`, `rca.harness.policy`) holds the review's decisions as switches. Each row also carries
``passed_before_policy``, the verdict of the rule as it stood before the policy, so every rate can be shown before and after.
"""

from rca.harness.policy import ScoringPolicy, default
from rca.harness.schema import ABSTAIN_FAMILIES, SINGLE_FAMILIES, STEP_CAP, IncidentItem, SystemOutput, TruthRow


def _causes(output: SystemOutput, count: int | None = None) -> list[str]:
    names = [entry.cause for entry in output.ranked]
    return names[:count] if count else names


def _confidence(output: SystemOutput) -> str | None:
    return output.confidence or (output.ranked[0].confidence if output.ranked else None)


def _artifact_cited(output: SystemOutput, truth: TruthRow) -> bool | None:
    if truth.decisive_artifact:
        return truth.decisive_artifact in output.cited_artifacts
    if truth.decisive_artifact_groups:  # S1 names groups; the runner resolved them to this world's artifact ids
        decisive = (output.model_extra or {}).get("decisive_artifacts") or []
        return any(artifact in decisive for artifact in output.cited_artifacts)
    return None


def _evidence_missing_pass(item: IncidentItem, output: SystemOutput, truth: TruthRow, policy: ScoringPolicy,
                           outcome_correct: bool, answered: bool) -> tuple[bool, str]:
    """Rule 2. Change-log-only gaps: inconclusive, or a true cause named below High. Every other gap: inconclusive only."""
    rule = policy.evidence_missing
    if item.item_id not in rule.changelog_only or rule.changelog_only_pass != "inconclusive_or_below_high":
        return outcome_correct, "inconclusive_only"
    if outcome_correct:
        return True, "inconclusive"
    named = answered and (not truth.causes or output.ranked[0].cause in set(truth.causes))
    below_high = _confidence(output) in ("Medium", "Low")
    return bool(named and below_high), "cause_below_high" if named and below_high else "failed"


def _share_fields(item: IncidentItem, output: SystemOutput, truth: TruthRow, policy: ScoringPolicy) -> dict:
    """Rule 4: share error with a per-item tolerance of at least its seed spread; same-stage pairs skip the share error only."""
    fields: dict = {"share_abs_error": None, "share_missing": False, "share_spread": truth.share_spread,
                    "share_tolerance": None, "share_within_tolerance": None, "dominant_cause_correct": None,
                    "dominant_cause_excluded": False}
    if item.family != "compound" or not truth.shares:
        return fields
    if truth.same_stage and policy.shares.same_stage_skip_share:
        return fields
    estimates = {entry.cause: entry.share for entry in output.ranked if entry.share is not None}
    error = sum(abs(estimates.get(cause, 0.0) - share) for cause, share in truth.shares.items()) / len(truth.shares)
    tolerance = policy.shares.tolerance_floor
    if policy.shares.use_seed_spread and truth.share_spread is not None:
        tolerance = max(tolerance, policy.shares.spread_multiplier * truth.share_spread)
    fields.update(share_abs_error=error, share_missing=any(cause not in estimates for cause in truth.shares),
                  share_tolerance=tolerance, share_within_tolerance=error <= tolerance)
    if item.item_id in policy.exclusions.dominant_cause:
        fields["dominant_cause_excluded"] = True
    else:
        dominant = max(truth.shares, key=lambda cause: truth.shares[cause])
        answered = output.outcome == "cause_list" and bool(output.ranked) and output.error is None
        fields["dominant_cause_correct"] = answered and output.ranked[0].cause == dominant
    return fields


def score_item(item: IncidentItem, output: SystemOutput, truth: TruthRow, policy: ScoringPolicy | None = None) -> dict:
    """The scored row for one item: ``passed`` follows the item's pass rule under the policy; the rest feeds the metrics."""
    policy = policy or default()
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
        rule_pass = bool(top1)
    elif item.pass_rule == "multi_top3":
        rule_pass = bool(top3_both)
    else:
        rule_pass = outcome_correct
    artifact_cited = _artifact_cited(output, truth)
    before = rule_pass and (artifact_cited is not False)  # the rule before the policy: a decisive artifact was always required
    passed, route = rule_pass, item.pass_rule
    text_supported = bool(truth.decisive_artifact or truth.decisive_artifact_groups)
    if text_supported and policy.text_supported.text_supported_requires_artifact:
        passed, route = rule_pass and bool(artifact_cited), "top1_and_artifact"
    if item.family == "missing":
        passed, route = _evidence_missing_pass(item, output, truth, policy, outcome_correct, answered)
    should_abstain = item.family in ABSTAIN_FAMILIES
    abstained_correctly = (should_abstain and output.error is None and output.outcome in policy.abstention.abstain_outcomes)
    extra = output.model_extra or {}  # detection comes from the world's incident record, added by the runner (sealed)
    return {
        "detected": extra.get("detected"), "alert_delay_minutes": extra.get("alert_delay_minutes"),
        "item_id": item.item_id, "system": output.system, "family": item.family, "pass_rule": item.pass_rule,
        "outcome": output.outcome, "expected_outcome": truth.expected_outcome, "outcome_correct": outcome_correct,
        "passed": passed, "passed_before_policy": before, "pass_route": route,
        "top1": top1, "top3_both": top3_both, "artifact_cited": artifact_cited, "text_supported": text_supported,
        "passed_with_artifact": (rule_pass and bool(artifact_cited)) if text_supported else None,
        "evidence_changelog_only": item.family == "missing" and item.item_id in policy.evidence_missing.changelog_only,
        **_share_fields(item, output, truth, policy), "same_stage": truth.same_stage,
        "abstained": output.outcome != "cause_list" and output.error is None, "should_abstain": should_abstain,
        "abstained_correctly": abstained_correctly if should_abstain else None,
        "confidence": output.confidence,
        "high_conf_wrong": output.outcome == "cause_list" and output.confidence == "High" and not passed,
        "high_conf_wrong_before_policy": output.outcome == "cause_list" and output.confidence == "High" and not before,
        "within_budget": output.completed and not output.cap_hit and output.steps <= STEP_CAP and output.error is None,
        "steps": output.steps, "tool_calls": output.tool_calls, "prompt_tokens": output.prompt_tokens,
        "completion_tokens": output.completion_tokens, "wall_seconds": output.wall_seconds, "errored": output.error is not None,
    }


def score_run(
    items: list[IncidentItem], outputs: list[SystemOutput], truth: dict[str, TruthRow], policy: ScoringPolicy | None = None,
) -> list[dict]:
    """Score every item. An item with no output counts as a failed, errored item: nothing is silently dropped."""
    policy = policy or default()
    by_id = {output.item_id: output for output in outputs}
    rows = []
    for item in items:
        output = by_id.get(item.item_id) or SystemOutput(
            item_id=item.item_id, system="missing", outcome="inconclusive", completed=False, error="no output recorded"
        )
        rows.append(score_item(item, output, truth[item.item_id], policy))
    return rows
