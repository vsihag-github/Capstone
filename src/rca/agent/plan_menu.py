"""The agent's menu of checks: stable ids, arguments written by code, the causes each check bears on.

The planner (a small model) picks ids, never arguments or windows: a window the model wrote could dilute the signal several times
over (the rule-based baseline's windows are mandatory, AGENT_DESIGN.md section 4). Each id names one tool call, so the same id
twice is the same call and is blocked as a repeat. Ids:

    funnel:<slice>   segment:<stage>:<dimension>   mix:<dimension>   checkout:<kind>   inventory:<category>   price:<category>
    latency:<category>   change_log   config_diff   replay   kpi:<slice>   text:<cause>   text:custom   docs   zoom:E<n>

The rule-based checks (`rule_baseline.checks`) keep their exact arguments; the extra drill-downs use the same statistics window
(from the trigger bucket). Nothing here reads the truth or calls a model."""

import re
from dataclasses import dataclass, field
from datetime import timedelta
from pathlib import Path

from rca.agent import rule_baseline
from rca.agent.checklist import Check, ordered_signals
from rca.core.constants import CATEGORIES, LIMITS, MONITORS, TOOL_LIMITS
from rca.telemetry.reader import naive_utc
from rca.tools import ToolContext

ZOOM = "zoom"
CAUSES_OF_STAGE = {  # which causes a stage drill-down bears on (home stages from spec/causes.toml; kpi for the broad causes)
    "kpi": ("traffic_mix", "latency", "ranking", "inventory"),
    "checkout_start": ("delivery_fee",),
    "checkout_completion": ("payment_failure", "price_promo"),
}
CAUSES_OF_TOOL = {
    "funnel_compare": ("ranking", "inventory", "price_promo", "delivery_fee", "payment_failure"),
    "mix_vs_rate": ("traffic_mix",),
    "inventory_stats": ("inventory",),
    "price_promo_history": ("price_promo",),
    "latency_stats": ("latency",),
    "config_diff": ("ranking",),
    "replay_queries": ("ranking",),
    "kpi_timeseries": (),
    "search_docs": (),
}
_WORDS = re.compile(r"[A-Za-z]+")


@dataclass(frozen=True)
class Item:
    id: str
    tool: str
    args: dict = field(default_factory=dict, hash=False)
    causes: tuple[str, ...] = ()
    signals: tuple[str, ...] = ()
    critical: bool = False
    checklist: bool = False  # one of the rule-based baseline's checks


def item_id(tool: str, args: dict) -> str:
    """The stable id of a tool call (the same call always has the same id)."""
    if tool == "funnel_compare":
        return f"funnel:{args.get('slice', 'all')}"
    if tool == "kpi_timeseries":
        return f"kpi:{args.get('slice', 'all')}"
    if tool == "segment_breakdown":
        return f"segment:{args.get('stage', 'kpi')}:{args.get('dimension')}"
    if tool == "mix_vs_rate":
        return f"mix:{args.get('dimension', 'cells')}"
    if tool == "checkout_diagnostics":
        return f"checkout:{args.get('kind')}"
    short = {"inventory_stats": "inventory", "price_promo_history": "price", "latency_stats": "latency"}
    if tool in short:
        return f"{short[tool]}:{args.get('category', 'all')}"
    return {"change_log": "change_log", "config_diff": "config_diff", "replay_queries": "replay", "search_docs": "docs"}.get(
        tool, tool
    )


def _causes(spec, tool: str, args: dict, signals: tuple[str, ...]) -> tuple[str, ...]:
    from_signals = tuple(dict.fromkeys(cause for cause, s in spec.causes.all_signals() if s.id in signals))
    if from_signals:
        return from_signals
    if tool == "segment_breakdown":
        return CAUSES_OF_STAGE.get(args.get("stage", "kpi"), ())
    return CAUSES_OF_TOOL.get(tool, ())


def _critical(spec, signals: tuple[str, ...]) -> bool:
    return any(s.critical for _, s in spec.causes.all_signals() if s.id in signals)


def checklist_items(ctx: ToolContext, corpus: Path) -> list[Item]:
    """The rule-based baseline's calls, in its order, as menu items."""
    out = []
    for check in rule_baseline.checks(ctx, corpus):
        out.append(_from_check(ctx, check, checklist=True))
    return out


def _from_check(ctx: ToolContext, check: Check, *, checklist: bool) -> Item:
    signals = tuple(check.signals)
    return Item(
        item_id(check.tool, check.args),
        check.tool,
        dict(check.args),
        _causes(ctx.spec, check.tool, check.args, signals),
        signals,
        _critical(ctx.spec, signals),
        checklist,
    )


def text_window(ctx: ToolContext) -> dict:
    onset = naive_utc(ctx.incident.onset or ctx.incident.started or ctx.as_of)
    start = onset - timedelta(minutes=LIMITS.text_window_minutes)
    start = max(start, ctx.as_of - timedelta(hours=ctx.spec.thresholds.tools.window_max_hours))
    start = min(start, ctx.as_of - timedelta(minutes=LIMITS.bucket_minutes))
    return {"start": start.isoformat(), "end": ctx.as_of.isoformat()}


def clean_query(words: str | None) -> str:
    """Letters only, at most the tool's query length: model words never carry symbols into a tool call."""
    text = " ".join(_WORDS.findall(words or ""))
    return text[: TOOL_LIMITS.text_query_chars].strip()


def text_item(ctx: ToolContext, cause: str, query: str) -> Item:
    args = {**text_window(ctx), "query": query}
    if cause == "custom":
        return Item("text:custom", "search_evidence_text", args)
    return Item(f"text:{cause}", "search_evidence_text", args, (cause,), (f"text.{cause}",))


def docs_item(ctx: ToolContext) -> Item:
    primary = ctx.incident.slices[0] if ctx.incident.slices else "all"
    return Item(
        "docs", "search_docs", {"query": f"conversion drop {primary.replace(':', ' ')}"[:120], "document_type": "incident"}
    )


def extra_items(ctx: ToolContext, queries: dict[str, str], *, with_docs: bool) -> list[Item]:
    """The drill-downs beyond the checklist: segments, funnel slices, per-category hourly tools, text per cause, documents."""
    stats_from = rule_baseline._stats_start(ctx)
    window = {"start": stats_from.isoformat(), "end": ctx.as_of.isoformat()}
    hour = min(stats_from.replace(minute=0, second=0, microsecond=0), ctx.as_of - timedelta(minutes=LIMITS.bucket_minutes))
    hourly = {"start": hour.isoformat(), "end": ctx.as_of.isoformat()}
    spec, out = ctx.spec, []
    for stage in ("kpi", "checkout_start", "checkout_completion"):
        for dimension in ("device", "category", "query"):
            args = {**window, "dimension": dimension, "stage": stage}
            out.append(Item(item_id("segment_breakdown", args), "segment_breakdown", args, CAUSES_OF_STAGE[stage]))
    for slice_id in MONITORS:
        args = {**window, "slice": slice_id}
        out.append(Item(item_id("funnel_compare", args), "funnel_compare", args, CAUSES_OF_TOOL["funnel_compare"]))
    for dimension in ("query", "category", "device", "cells"):
        args = {**window, "dimension": dimension}
        out.append(Item(item_id("mix_vs_rate", args), "mix_vs_rate", args, ("traffic_mix",)))
    for tool in ("inventory_stats", "price_promo_history", "latency_stats"):
        for category in ("all", *CATEGORIES):
            args = {**(window if tool == "latency_stats" else hourly), "category": category}
            signals = tuple(s.id for _, s in spec.causes.all_signals() if s.tool == tool)
            out.append(Item(item_id(tool, args), tool, args, CAUSES_OF_TOOL[tool], signals, _critical(spec, signals)))
    for cause in spec.causes.cause:
        out.append(text_item(ctx, cause, queries.get(cause, cause.replace("_", " "))))
    if with_docs:
        out.append(docs_item(ctx))
    return out


@dataclass
class Menu:
    """All the calls this investigation may make, by id. `available` is what the planner is shown."""

    items: dict[str, Item]
    order: list[str]  # runbook order of the critical and checklist items, for the code fallback

    def get(self, wanted: str) -> Item | None:
        return self.items.get(wanted)

    def available(self, done: set[str], top: tuple[str, ...], catalog: str, limit: int) -> list[Item]:
        """Unrun items, critical first; with `top2` only those that bear on the given causes (plus the shop-wide drill-downs)."""
        fresh = [item for key, item in self.items.items() if key not in done]
        if catalog == "top2" and top:
            fresh = [item for item in fresh if set(item.causes) & set(top) or item.id in ("docs", "segment:kpi:category")]
        rank = {key: i for i, key in enumerate(self.order)}
        fresh.sort(key=lambda item: (not item.critical, not item.checklist, rank.get(item.id, len(rank)), item.id))
        return fresh[:limit]

    def runbook_next(self, done: set[str]) -> Item | None:
        """The code fallback: the next unchecked critical check in runbook order, then the next unrun checklist item."""
        for key in self.order:
            item = self.items[key]
            if key not in done and item.critical:
                return item
        for key in self.order:
            if key not in done and self.items[key].checklist:
                return self.items[key]
        return None


def runbook_order(ctx: ToolContext, corpus: Path, items: dict[str, Item]) -> list[str]:
    """Item ids in the dated runbooks' signal order (the spec's order without a corpus), then the rest of the checklist."""
    try:
        ordered = [signal for signal, _ in ordered_signals(ctx.spec, corpus)]
    except (OSError, ValueError):
        ordered = [s.id for _, s in ctx.spec.causes.all_signals()]
    out: list[str] = []
    for signal in ordered:
        key = next((k for k, item in items.items() if item.checklist and signal in item.signals), None)
        if key and key not in out:
            out.append(key)
    out += [k for k, item in items.items() if item.checklist and k not in out]
    return out


def build_menu(ctx: ToolContext, corpus: Path, queries: dict[str, str], *, with_docs: bool) -> Menu:
    items: dict[str, Item] = {}
    for item in checklist_items(ctx, corpus):
        items.setdefault(item.id, item)
    for item in extra_items(ctx, queries, with_docs=with_docs):
        items.setdefault(item.id, item)
    return Menu(items, runbook_order(ctx, corpus, items))


def core_ids(items: list[Item]) -> list[str]:
    """The `core` first round: the primary and shop-wide funnel, the change log and the cell mix (attribution needs them)."""
    wanted = [i.id for i in items if i.checklist and (i.tool in ("funnel_compare", "change_log") or i.id == "mix:cells")]
    return list(dict.fromkeys(wanted))
