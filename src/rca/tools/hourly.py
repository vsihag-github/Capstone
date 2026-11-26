"""price_promo_history and inventory_stats (plan step 5): the hourly snapshots of prices, promotions and availability.

A snapshot labelled with an hour is the shop as it stood at the start of that hour, written then. The window's hours are
compared with the same hours of the previous 7 days. A gap in the inventory feed is a missing row, and a missing hour is
reported as missing, never as zero unavailable. For these tools an adverse change is a rise in prices and in the unavailable
share, and a fall in the share of items on promotion.
"""

import sqlite3
from collections import defaultdict
from datetime import datetime, timedelta

from rca.core.constants import LIMITS
from rca.telemetry.reader import floor_to
from rca.telemetry.schema import hour_key
from rca.tools.base import CategoryOrAll, Result, Status, ToolContext, WindowArgs, pct, tool
from rca.tools.changes import change_rows, describe_change

HOUR = timedelta(hours=1)


class SnapshotArgs(WindowArgs):
    category: CategoryOrAll = "all"


def window_hours(start: datetime, end: datetime) -> list[datetime]:
    """The snapshots a window covers: the one in force when it opened, and each hour that begins inside it."""
    hour, hours = start.replace(minute=0, second=0, microsecond=0), []
    while hour < end:
        hours.append(hour)
        hour += HOUR
    return hours


def snapshot_rows(
    ctx: ToolContext, table: str, columns: str, hours: list[datetime], category: str
) -> dict[datetime, list[tuple]]:
    """The rows of an hourly table for these hours and the same hours of each of the previous 7 days, by hour."""
    wanted = {h - timedelta(days=d): h for h in hours for d in range(LIMITS.history_days + 1)}
    marks = ", ".join("?" * len(wanted))
    where = f"hour IN ({marks})" + ("" if category == "all" else " AND category = ?")
    params = [hour_key(h) for h in wanted] + ([] if category == "all" else [category])
    rows = ctx.telemetry.execute(f"SELECT hour, {columns} FROM {table} WHERE {where}", params).fetchall()  # noqa: S608
    by_hour = defaultdict(list)
    for hour, *values in rows:
        by_hour[datetime.strptime(hour, "%Y-%m-%dT%H:00")].append(tuple(values))
    return by_hour


def baseline_hours(hour: datetime) -> list[datetime]:
    return [hour - timedelta(days=d) for d in range(1, LIMITS.history_days + 1)]


def mean(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None


def price_onset_comparisons(ctx: ToolContext, start: datetime, end: datetime, category: str) -> list[dict]:
    """Compare each category's last pre-onset snapshot with its first post-onset snapshot.

    Hourly snapshots describe state at the start of the hour; the snapshot in
    the onset hour can predate a mid-hour change. Never interpret it as post-change.
    """
    onset = ctx.incident.onset
    if onset is None or not (start < onset < end):
        return []
    after = onset.replace(minute=0, second=0, microsecond=0)
    if after < onset:
        after += HOUR
    before = after - HOUR
    if before < start.replace(minute=0, second=0, microsecond=0) or after >= end or after > ctx.as_of:
        return []
    before_rows = ctx.telemetry.execute(
        "SELECT category, price_index, promo_share FROM price_history WHERE hour = ? AND (? = 'all' OR category = ?)",
        (hour_key(before), category, category),
    ).fetchall()
    after_rows = ctx.telemetry.execute(
        "SELECT category, price_index, promo_share FROM price_history WHERE hour = ? AND (? = 'all' OR category = ?)",
        (hour_key(after), category, category),
    ).fetchall()
    earlier = {name: (price, promo) for name, price, promo in before_rows}
    later = {name: (price, promo) for name, price, promo in after_rows}
    if not earlier or earlier.keys() != later.keys():
        return []  # missing categories must not prove that nothing changed
    if not all(price > 0 and promo > 0 for price, promo in earlier.values()):
        return []
    return [
        {"category": name, "before_hour": hour_key(before), "after_hour": hour_key(after),
         "price_change_pct": (later[name][0] / price - 1) * 100,
         "promo_coverage_change_pct": (1 - later[name][1] / promo) * 100}
        for name, (price, promo) in sorted(earlier.items())
    ]


# ---------------------------------------------------------------------------------------------------------- price_promo_history
@tool("price_promo_history", SnapshotArgs, provides=("price_index_change_pct", "promo_coverage_change_pct"))
def price_promo_history(ctx: ToolContext, args: SnapshotArgs) -> Result:
    start, end = ctx.window(args.start, args.end)
    hours = window_hours(start, end)
    by_hour = snapshot_rows(ctx, "price_history", "price_index, promo_share", hours, args.category)
    series, now_price, now_promo, base_price, base_promo = [], [], [], [], []
    for hour in hours:
        rows = by_hour.get(hour, [])
        before = [row for past in baseline_hours(hour) for row in by_hour.get(past, [])]
        if not rows:
            continue
        price, promo = mean([r[0] for r in rows]), mean([r[1] for r in rows])
        series.append(
            {
                "hour": hour.isoformat(timespec="minutes"),
                "price_index": price,
                "promo_share": promo,
                "price_index_base": mean([r[0] for r in before]),
                "promo_share_base": mean([r[1] for r in before]),
            }
        )
        now_price.append(price)
        now_promo.append(promo)
        base_price += [r[0] for r in before]
        base_promo += [r[1] for r in before]
    if not series:
        return Result.without(Status.NO_DATA, "there is no price snapshot in the window", (start, end))
    if not base_price:
        return Result.without(
            Status.INSUFFICIENT_DATA, "there are no price snapshots from the previous days to compare with", (start, end)
        )
    price_now, price_base = mean(now_price), mean(base_price)
    promo_now, promo_base = mean(now_promo), mean(base_promo)
    numbers = {
        "price_index_now": price_now,
        "price_index_base": price_base,
        "price_index_change_pct": (price_now / price_base - 1) * 100,
        "promo_share_now": promo_now,
        "promo_share_base": promo_base,
    }
    if promo_base:
        numbers["promo_coverage_change_pct"] = pct(1 - promo_now / promo_base)
    try:
        changes = [describe_change(ctx, c) for c in change_rows(ctx, start, end, ["price_list", "promotion"])]
        log_status = "available"
    except sqlite3.Error:
        changes, log_status = [], "unavailable"
    where = "all categories" if args.category == "all" else args.category
    summary = (
        f"{where}: price index {price_now:.3f} against {price_base:.3f} at baseline, promotion coverage "
        f"{promo_now:.1%} against {promo_base:.1%}; {len(changes)} price or promotion change(s) logged"
    )
    comparisons = price_onset_comparisons(ctx, start, end, args.category)
    if comparisons:
        strongest = max(comparisons, key=lambda row: max(row["price_change_pct"], row["promo_coverage_change_pct"]))
        numbers["onset_price_change_pct"] = strongest["price_change_pct"]
        numbers["onset_promo_coverage_change_pct"] = strongest["promo_coverage_change_pct"]
        summary += (f"; onset snapshots in {strongest['category']}: price {strongest['price_change_pct']:+.1f}%, "
                    f"promotion coverage {strongest['promo_coverage_change_pct']:+.1f}% "
                    "(hourly timing; not an exact change time)")
    data = {"category": args.category, "series": series, "changes": changes, "change_log_status": log_status,
            "onset_comparisons": comparisons}
    return Result(Status.OK, "", summary, numbers, data, (start, end))


# ---------------------------------------------------------------------------------------------------------- inventory_stats
def _top_items(ctx: ToolContext, start: datetime, end: datetime, category: str) -> tuple[float | None, dict]:
    """How many of the 100 items most clicked in the baseline are unavailable now: (percent of those seen, detail)."""
    rules = ctx.spec.thresholds
    top_n = rules.signals["inventory.top_items_unavailable"]["top_n"]
    first_day = start.replace(minute=0, second=0, microsecond=0)
    clicked = ctx.telemetry.execute(
        "SELECT item, SUM(clicks) FROM item_hour WHERE hour >= ? AND hour < ? AND item >= 0 "
        "GROUP BY item ORDER BY SUM(clicks) DESC, item",
        (hour_key(first_day - timedelta(days=LIMITS.history_days)), hour_key(first_day)),
    ).fetchall()
    members = None
    if category != "all":
        if ctx.catalog_path is None:
            return None, {"top_items": "skipped: no catalog to tell which items belong to the category"}
        with sqlite3.connect(f"file:{ctx.catalog_path}?mode=ro", uri=True) as catalog:
            members = {row[0] for row in catalog.execute("SELECT id FROM products WHERE category = ?", (category,))}
    top = [item for item, clicks in clicked if clicks > 0 and (members is None or item in members)][:top_n]
    last = floor_to(end, 60)
    if not top or last <= first_day:
        return None, {"top_items": "skipped: no tracked clicks in the baseline, or no whole hour in the window"}
    marks = ", ".join("?" * len(top))
    rows = ctx.telemetry.execute(
        "SELECT item, SUM(impressions), SUM(unavailable_impressions) FROM item_hour "
        f"WHERE hour >= ? AND hour < ? AND item IN ({marks}) GROUP BY item",  # noqa: S608
        [hour_key(first_day), hour_key(last), *top],
    ).fetchall()
    seen = [(item, bad / shown) for item, shown, bad in rows if shown]
    if not seen:
        return None, {"top_items": "skipped: none of the usual top items was shown in the window"}
    unavailable = [item for item, share in seen if share >= rules.tools.top_item_unavailable_share]
    return len(unavailable) / len(seen) * 100, {
        "top_items_seen": len(seen),
        "top_items_unavailable": len(unavailable),
        "top_items_of": len(top),
    }


@tool(
    "inventory_stats",
    SnapshotArgs,
    provides=("unavailable_base_pct", "unavailable_now_pct", "unavailable_rise_points", "top_unavailable_pct"),
)
def inventory_stats(ctx: ToolContext, args: SnapshotArgs) -> Result:
    start, end = ctx.window(args.start, args.end)
    hours = window_hours(start, end)
    by_hour = snapshot_rows(ctx, "availability_hourly", "unavailable_share, items_total", hours, args.category)

    def share(rows: list[tuple]) -> float | None:
        items = sum(r[1] for r in rows)
        return sum(r[0] * r[1] for r in rows) / items if items else None

    series, missing, now_rows, base_rows = [], [], [], []
    for hour in hours:
        rows = by_hour.get(hour, [])
        before = [row for past in baseline_hours(hour) for row in by_hour.get(past, [])]
        if not rows:
            missing.append(hour.isoformat(timespec="minutes"))  # a gap: unknown, never zero
            continue
        series.append(
            {
                "hour": hour.isoformat(timespec="minutes"),
                "unavailable_share": share(rows),
                "unavailable_share_base": share(before),
            }
        )
        now_rows += rows
        base_rows += before
    data = {"category": args.category, "series": series, "missing_hours": missing}
    if not series:
        return Result.without(
            Status.NO_DATA,
            "there is no availability snapshot in the window (a gap in the inventory data)",
            (start, end),
            data=data,
        )
    if not base_rows:
        return Result.without(
            Status.INSUFFICIENT_DATA,
            "there are no availability snapshots from the previous days to compare with",
            (start, end),
            data=data,
        )
    now, base = share(now_rows), share(base_rows)
    numbers = {
        "unavailable_now_pct": now * 100,
        "unavailable_base_pct": base * 100,
        "unavailable_rise_points": (now - base) * 100,
        "unavailable_ratio": now / base if base else (1.0 if not now else 1e6),
        "missing_hours": len(missing),
    }
    top, detail = _top_items(ctx, start, end, args.category)
    data.update(detail)
    if top is not None:
        numbers["top_unavailable_pct"] = top
    where = "all categories" if args.category == "all" else args.category
    summary = f"{where}: {now:.1%} of items unavailable against {base:.1%} at baseline"
    summary += f"; {top:.0f}% of the usual top-100 clicked items" if top is not None else ""
    summary += f"; {len(missing)} hour(s) missing" if missing else ""
    return Result(Status.OK, "", summary, numbers, data, (start, end))
