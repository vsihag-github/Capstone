"""Code-owned ordered investigation plan. Retrieval belongs after a verified diagnosis."""

import tomllib
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path

from rca.core.spec import Spec
from rca.telemetry.reader import naive_utc
from rca.tools import REGISTRY, ToolContext


@dataclass(frozen=True)
class Check:
    tool: str
    args: dict
    signals: tuple[str, ...] = ()


def ordered_signals(spec: Spec, corpus: Path) -> list[tuple[str, str]]:
    """Use the dated runbooks' ordered checklist; fail closed if it drifts from the spec."""
    ordered = []
    for cause_id, cause in spec.causes.cause.items():
        path = corpus / "reference" / f"{cause.runbook}.md"
        raw = path.read_text(encoding="utf-8")
        if not raw.startswith("+++\n"):
            raise ValueError(f"invalid runbook: {cause.runbook}")
        meta = tomllib.loads(raw.split("+++", 2)[1])
        expected = {signal.id: signal.tool for signal in cause.signals}
        if meta.get("id") != cause.runbook or meta.get("cause") != cause_id:
            raise ValueError(f"wrong runbook for {cause_id}")
        ids = meta.get("checklist", [])
        if len(ids) != len(expected) or set(ids) != set(expected):
            raise ValueError(f"runbook checklist differs from specification: {cause_id}")
        ordered.extend((signal_id, expected[signal_id]) for signal_id in ids)
    return ordered


def plan(ctx: ToolContext, corpus: Path, *, without_rag: bool = False) -> list[Check]:
    """Merge identical tool calls; defer version-dependent replay/diff until versions are available."""
    start = naive_utc(ctx.incident.onset or ctx.incident.started or ctx.as_of) - timedelta(hours=3)
    # Session-attributed comparisons must stop at the last *final* bucket. A window ending
    # at wall-clock now is always provisional and makes every cause signal unavailable.
    end = ctx.final_end(True)
    if end - start > timedelta(hours=ctx.spec.thresholds.tools.window_max_hours):
        start = end - timedelta(hours=ctx.spec.thresholds.tools.window_max_hours)
    if end - start < timedelta(minutes=5):
        start = end - timedelta(minutes=5)
    window = {"start": start.isoformat(), "end": end.isoformat()}
    primary = ctx.incident.slices[0] if ctx.incident.slices else "all"
    ordered = (
        [(signal.id, signal.tool) for _, signal in ctx.spec.causes.all_signals()]
        if without_rag
        else ordered_signals(ctx.spec, corpus)
    )
    calls: dict[tuple[str, str], list[str]] = {}
    args_by_key: dict[tuple[str, str], dict] = {}
    for signal_id, tool in ordered:
        if tool in {"search_evidence_text", "config_diff", "replay_queries"}:
            continue  # these require the text round or observed ranker versions; do not guess
        args = dict(window)
        if tool in {"kpi_timeseries", "funnel_compare"}:
            args["slice"] = primary
        elif tool == "segment_breakdown":
            args.update(stage="kpi", dimension="device")
        elif tool == "mix_vs_rate":
            args["dimension"] = "device"
        elif tool in {"price_promo_history", "inventory_stats", "latency_stats"}:
            # Inspect the affected category when known; otherwise price checks
            # publish per-category changes rather than diluting them into a shop mean.
            args["category"] = (
                primary.partition(":")[2]
                if tool in {"inventory_stats", "price_promo_history"} and primary.startswith("category:") else "all"
            )
        elif tool == "checkout_diagnostics":
            args["kind"] = (
                "payment"
                if signal_id.startswith("payment_failure.")
                else "delivery_fee"
                if signal_id.startswith("delivery_fee.")
                else "promo_codes"
            )
        elif tool != "change_log":
            raise ValueError(f"no code-owned arguments for tool: {tool}")
        if tool not in REGISTRY:
            raise ValueError(f"unregistered tool: {tool}")
        validated = REGISTRY[tool].args.model_validate(args).model_dump(mode="json")
        key = (tool, str(sorted(validated.items())))
        calls.setdefault(key, []).append(signal_id)
        args_by_key[key] = validated
    checks = [Check(call_key[0], args_by_key[call_key], tuple(signals)) for call_key, signals in calls.items()]
    return checks
