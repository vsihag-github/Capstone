"""Rule-based baseline through the harness (task G4): the rule-based baseline `rca.agent.rule_baseline`, run on a gold world.

The request holds only ``item_id, split, world, context`` (see `rca.harness.worlds`). This adapter opens the tool context,
runs the 0-LLM checklist and the verdict engine, and returns the harness `SystemOutput` shape:

* ``outcome``: a cause or "Multi-cause" is ``cause_list``; "No confirmed drop" and "Inconclusive: not yet confirmable" keep their
  own names; "Inconclusive: cause unknown" and "...evidence missing or conflicting" are both ``inconclusive``;
* ``ranked``: the established causes (Medium or better), best first, with their level and the attribution share when determined
  (same-stage members are "not determined": share None). Causes Rule-based baseline does not claim are not listed;
* ``cited_artifacts``: none. The rule-based baseline reads no text, so it cannot pass the decisive-artifact check of a
  text-decisive item.
"""

from pathlib import Path

from rca.agent import rule_baseline
from rca.harness.gold import LABEL_OUTCOMES

CORPUS = Path(__file__).resolve().parents[4] / "corpus"


def to_output(result: rule_baseline.RuleBaselineResult) -> dict:
    outcome = LABEL_OUTCOMES.get(result.outcome, "cause_list")
    shares = result.attribution.shares if result.attribution else {}
    levels = {cause: level for cause, level, _ in result.ranked}
    ranked = []
    if outcome == "cause_list":
        ranked = [{"cause": c, "share": shares.get(c), "confidence": levels[c]} for c in result.verdict.established]
    return {
        "outcome": outcome, "ranked": ranked, "confidence": ranked[0]["confidence"] if ranked else None,
        "steps": 0, "tool_calls": result.tool_calls,
        "trace": {
            "tools_called": [e.tool for e in result.evidence], "verdict_outcome": result.outcome,
            "notes": list(result.verdict.notes),
        },
    }


def run_item(request: dict) -> dict:
    context = request.get("context")
    if context is None:  # the detector never raised an incident: no investigation would have been queued
        return {"outcome": "inconclusive", "completed": False, "error": "the detector raised no incident for this world"}
    tool_context = request["world"].tool_context(context)
    try:
        return to_output(rule_baseline.run(tool_context, CORPUS))
    finally:
        tool_context.telemetry.close()


run_item.needs_world = True  # type: ignore[attr-defined]
