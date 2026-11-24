"""Rule-based baseline (T7): the code-owned checklist, the real tools and the verdict engine. No model call at all.

It is the baseline the agent has to beat and it is a system in its own right: same 13 tools, same budget (at most 20 tool calls),
deterministic (the same evidence always gives the same verdict). It reads no text artifact and no corpus document (text signals
stay `not_run`), so it uses no embedding endpoint either.

How the checklist of `agent/checklist.py` is used, and what is changed (recorded in docs/review/streams/s2.md):
* `plan(..., without_rag=True)` gives the calls and their order. Its window (onset minus 3 hours to now) is kept for nothing
  but the
  change log (stretched to the 6-hour look-back the contradiction rule needs): the statistics tools read a window as "now" and
  compare it with the baseline, so a window that is mostly the quiet hours before the drop dilutes the effect several times over.
  Statistics windows therefore start at the trigger bucket (or the estimated onset) and end at the as-of time.
* The hourly tools (inventory, price) take the category of the primary slice when it is one, so a one-category fault is not
  averaged
  over five categories; they start at the hour of the trigger.
* `config_diff` and `replay_queries`, which the checklist defers, are added: the tools find the two newest ranker versions
  themselves.
"""

from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from pathlib import Path

from rca.agent.attribution import Attribution, attribute, footprint_from_evidence
from rca.agent.checklist import Check, plan
from rca.agent.retest import Retest
from rca.agent.retest import run as retest
from rca.agent.verdict import Situation, Verdict, decide
from rca.core.constants import LIMITS
from rca.telemetry.reader import floor_to, naive_utc
from rca.tools import Evidence, ToolContext, call_tool

MAX_TOOLS = 20
SYSTEM = "rules"
HOURLY = {"inventory_stats", "price_promo_history"}
STATS = {"funnel_compare", "segment_breakdown", "mix_vs_rate", "latency_stats", "checkout_diagnostics", "kpi_timeseries"}


@dataclass(frozen=True)
class RuleBaselineResult:
    outcome: str
    ranked: tuple[tuple[str, str, int], ...]  # (cause, level, score), best first
    verdict: Verdict
    retest: Retest
    evidence: tuple[Evidence, ...]
    tool_calls: int
    attribution: Attribution | None = None
    llm_calls: int = 0
    system: str = SYSTEM

    def to_dict(self) -> dict:
        return {
            "system": self.system, "outcome": self.outcome, "ranked": [list(r) for r in self.ranked],
            "tool_calls": self.tool_calls, "llm_calls": self.llm_calls, "retest": asdict(self.retest),
            "verdict": self.verdict.to_dict(), "attribution": self.attribution and asdict(self.attribution), 
            "evidence": [e.model_dump(mode="json") for e in self.evidence],
        }  # fmt: skip


def _stats_start(ctx: ToolContext) -> datetime:
    anchor = ctx.incident.trigger_bucket or ctx.incident.onset or (ctx.as_of - timedelta(minutes=30))
    start = floor_to(naive_utc(anchor), LIMITS.bucket_minutes)
    return min(start, ctx.as_of - timedelta(minutes=LIMITS.bucket_minutes))


def checks(ctx: ToolContext, corpus: Path) -> list[Check]:
    """The rule-based calls: the checklist's, with windows that fit each tool, plus the two deferred ranker tools."""
    stats_from = _stats_start(ctx)
    hour_from = stats_from.replace(minute=0, second=0, microsecond=0)
    primary = ctx.incident.slices[0] if ctx.incident.slices else "all"
    category = primary.split(":", 1)[1] if primary.startswith("category:") else "all"
    lookback = timedelta(hours=ctx.spec.thresholds.alignment.contradict_lookback_hours)
    onset = naive_utc(ctx.incident.onset or ctx.incident.started or ctx.as_of)
    out = []
    for check in plan(ctx, corpus, without_rag=True):
        args = dict(check.args)
        if check.tool == "change_log":
            args["start"] = max(
                onset - lookback, ctx.as_of - timedelta(hours=ctx.spec.thresholds.tools.window_max_hours)
            ).isoformat()
        elif check.tool in HOURLY:
            args["start"] = min(hour_from, ctx.as_of - timedelta(minutes=LIMITS.bucket_minutes)).isoformat()
            args["category"] = category
        elif check.tool in STATS:
            args["start"] = stats_from.isoformat()
        out.append(Check(check.tool, args, check.signals))
    whole = {"start": stats_from.isoformat(), "end": ctx.as_of.isoformat()}
    if primary != "all":  # attribution reads the whole shop, not the slice the alarm came from
        out.append(Check("funnel_compare", {**whole, "slice": "all"}, ()))
    out.append(Check("mix_vs_rate", {**whole, "dimension": "cells"}, ()))
    out.append(Check("config_diff", {}, ("ranking.config_diff_material",)))
    out.append(Check("replay_queries", {}, ("ranking.replay_quality_drop",)))
    return out


def run(ctx: ToolContext, corpus: Path) -> RuleBaselineResult:
    """One investigation: re-test, tools, verdict. Deterministic for a given telemetry and context."""
    seen = retest(ctx)
    calls = checks(ctx, corpus)
    if len(calls) > MAX_TOOLS:
        raise ValueError("checklist exceeds the tool budget")
    evidence = tuple(call_tool(check.tool, check.args, ctx) for check in calls)
    return judge(ctx, evidence, seen)


def judge(ctx: ToolContext, evidence: tuple[Evidence, ...], seen: Retest) -> RuleBaselineResult:
    """The verdict step alone: labels, ranking, outcome and attribution over evidence that is already collected.

    `run` calls it, and so does the live collector (`rca.agent.runner`), which stores each tool result as it goes and may
    finish the investigation in a later pass once the re-test has settled."""
    situation = Situation(ctx.incident.onset, ctx.incident.trigger_bucket, seen.status)
    verdict = decide(ctx.spec, evidence, situation)
    shop = next((e for e in evidence if e.tool == "funnel_compare" and e.args.get("slice") == "all"), None)
    cells = next((e for e in evidence if e.tool == "mix_vs_rate" and e.args.get("dimension") == "cells"), None)
    attribution = attribute(ctx.spec, verdict.established, footprint_from_evidence(shop, cells)) if verdict.established else None
    ranked = tuple((c.cause, c.level, c.score) for c in verdict.causes)
    return RuleBaselineResult(verdict.outcome, ranked, verdict, seen, evidence, len(evidence), attribution)
