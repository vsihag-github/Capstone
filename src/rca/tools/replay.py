"""Replay published ranker settings over one catalog and one availability snapshot; never reads sealed truth."""

import sqlite3
from datetime import timedelta

import numpy as np
from pydantic import Field

from rca.core.constants import TOOL_LIMITS
from rca.core.ranking import Catalog, rank
from rca.tools.base import Result, Status, ToolArgs, ToolContext, ToolError, clean_text, tool
from rca.tools.changes import default_versions, ranker_versions


class ReplayArgs(ToolArgs):
    top_n: int = Field(default=20, ge=1, le=100)
    to_version: str | None = None
    from_version: str | None = None


def _availability(ctx: ToolContext, catalog: Catalog) -> tuple[np.ndarray, int]:
    """Use completed item hours only; partial current hours and future rows cannot describe the as-of snapshot."""
    state = ~catalog.in_stock.copy()
    hour = ctx.as_of.replace(minute=0, second=0, microsecond=0)
    rows = ctx.telemetry.execute(
        "SELECT item, impressions, unavailable_impressions FROM item_hour WHERE hour >= ? AND hour < ? "
        "AND item >= 0 ORDER BY hour, item",
        ((hour - timedelta(hours=24)).strftime("%Y-%m-%dT%H:00"), hour.strftime("%Y-%m-%dT%H:00")),
    ).fetchall()
    observed = set()
    for item, impressions, unavailable in rows:
        if item in catalog.product_row and impressions:
            state[catalog.product_row[item]] = unavailable >= impressions / 2
            observed.add(item)
    return state, len(observed)


@tool("replay_queries", ReplayArgs, provides=("n_queries", "quality_change_pct"))
def replay_queries(ctx: ToolContext, args: ReplayArgs) -> Result:
    if ctx.catalog_path is None:
        return Result.without(Status.NO_DATA, "the catalog is unavailable for query replay")
    versions = ranker_versions(ctx)
    if not versions:
        return Result.without(Status.NO_DATA, "no published ranker versions to replay")
    by_id = {version.id: version for version in versions}
    for asked in (args.to_version, args.from_version):
        if asked is not None and asked not in by_id:
            raise ToolError(f"ranker version {asked!r} is unknown or later than the as-of time")
    current, previous = default_versions(ctx, versions)
    new = by_id[args.to_version] if args.to_version else current
    old = by_id[args.from_version] if args.from_version else previous
    if old is None:
        return Result.without(Status.NO_DATA, "there is no previous ranker version")
    try:
        catalog = Catalog(ctx.catalog_path)
        unavailable, observed = _availability(ctx, catalog)
    except (sqlite3.Error, ValueError) as err:
        return Result.without(Status.ERROR, f"cannot load the published catalog: {err}")
    ids = np.argsort(-catalog.query_volume, kind="stable")[: args.top_n]
    comparisons = []
    for index in ids:
        query = catalog.query_ids[index]
        before = rank(catalog, query, old.settings, unavailable)
        after = rank(catalog, query, new.settings, unavailable)
        comparisons.append((int(index), before, after))
    if not comparisons:
        return Result.without(Status.NO_DATA, "there are no queries to replay")
    quality_base = sum(before.quality() for _, before, _ in comparisons) / len(comparisons)
    quality_now = sum(after.quality() for _, _, after in comparisons) / len(comparisons)

    def results(ranked):
        return [
            {
                "product_id": int(catalog.product_ids[row]),
                "title": clean_text(catalog.product_title[row], 100),
                "label": int(label),
                "good": int(label) >= TOOL_LIMITS.replay_good_label,
            }
            for row, label in zip(ranked.products[:5], ranked.labels[:5], strict=True)
        ]

    clearest = sorted(comparisons, key=lambda item: (item[2].quality() - item[1].quality(), item[0]))
    examples = [
        {
            "query_id": catalog.query_ids[i],
            "query": clean_text(catalog.query_text[i], 120),
            "before": results(before),
            "after": results(after),
        }
        for i, before, after in clearest[: TOOL_LIMITS.replay_side_by_side]
    ]
    numbers = {"n_queries": len(comparisons), "quality_base": quality_base, "quality_now": quality_now}
    if quality_base:
        numbers["quality_change_pct"] = (quality_base - quality_now) / quality_base * 100
    data = {
        "from_version": old.id,
        "to_version": new.id,
        "examples": examples,
        "availability_observed_items": observed,
        "availability_limit": (
            "untracked products keep catalog stock; tracked items use their latest completed hourly impression tally "
            "(a majority proxy, not a point-in-time inventory snapshot)"
        ),
    }
    summary = f"Replay {len(comparisons)} queries: quality {quality_now:.1%} vs {quality_base:.1%} with {old.id}"
    return Result(Status.OK, "", summary, numbers, data)
