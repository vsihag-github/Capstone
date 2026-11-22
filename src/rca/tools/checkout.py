"""Checkout diagnostics from published event aggregates and change entries (never private shop state)."""

import re
import sqlite3
from collections import Counter
from datetime import datetime, timedelta
from typing import Literal

import numpy as np

from rca.telemetry.schema import minute_key
from rca.tools.base import Result, Status, ToolContext, WindowArgs, clean_text, tool
from rca.tools.changes import change_rows, describe_change, parse_ts
from rca.tools.logs import error_lines
from rca.tools.stats import pooled_baseline, read_window, totals, two_proportion_p

_POLICY = re.compile(r"free over ([0-9]+(?:\.[0-9]+)?), fee ([0-9]+(?:\.[0-9]+)?)")


class CheckoutArgs(WindowArgs):
    kind: Literal["delivery_fee", "promo_codes", "payment"]


def _observations(ctx: ToolContext, start: datetime, end: datetime, metric: str) -> Counter[str] | None:
    """None means old telemetry has no dimensional table; an empty Counter means no observations in this window."""
    try:
        rows = ctx.telemetry.execute(
            "SELECT dimension, SUM(n) FROM checkout_observations WHERE minute >= ? AND minute < ? "
            "AND metric = ? GROUP BY dimension ORDER BY dimension",
            (minute_key(start), minute_key(end), metric),
        ).fetchall()
    except sqlite3.OperationalError as exc:
        if "no such table" not in str(exc):
            raise
        return None
    return Counter({dimension: n for dimension, n in rows})


def _baseline_observations(ctx: ToolContext, start: datetime, end: datetime, metric: str) -> Counter[str] | None:
    counts: Counter[str] = Counter()
    for day in range(1, 8):
        shift = timedelta(days=day)
        if ctx.excluded(start - shift, end - shift):
            continue
        observed = _observations(ctx, start - shift, end - shift, metric)
        if observed is None:
            return None
        counts.update(observed)
    return counts


def _ratio(now: int, total: int, before: int, base_total: int) -> tuple[float, float, float]:
    current, baseline = now / total, before / base_total
    return current, baseline, current / baseline if baseline else (1.0 if not current else float("inf"))


@tool(
    "checkout_diagnostics",
    CheckoutArgs,
    provides=(
        "threshold_now",
        "threshold_base",
        "fee_now",
        "fee_base",
        "route_failure_pct",
        "route_failure_ratio",
        "promo_error_ratio",
        "code_end_minutes_before_onset",
    ),
)
def checkout_diagnostics(ctx: ToolContext, args: CheckoutArgs) -> Result:
    start, end = ctx.window(args.start, args.end)
    _, upto, provisional = ctx.clip_to_final(start, end, False)
    if upto <= start:
        return Result.without(Status.NO_DATA, "no final checkout bucket yet", (start, end), provisional=True)
    mask = np.ones(len(ctx.cells), dtype=bool)
    now = totals(read_window(ctx, start, upto), mask)
    baseline, used = pooled_baseline(ctx, start, upto, mask)
    if not used or not baseline["ev_checkout_starts"]:
        return Result.without(Status.INSUFFICIENT_DATA, "no checkout baseline in the previous days", (start, upto))
    if not now["ev_checkout_starts"]:
        return Result.without(Status.NO_DATA, "no checkout starts in the window", (start, upto))
    numbers = {}
    data = {"kind": args.kind, "limits": []}
    if args.kind == "delivery_fee":
        changes = [describe_change(ctx, c) for c in change_rows(ctx, start - timedelta(hours=48), upto, ["shipping_policy"])]
        data["changes"] = changes
        charged = _observations(ctx, start, upto, "cart_fee")
        base_charged = _baseline_observations(ctx, start, upto, "cart_fee")
        if charged and base_charged:
            numbers["fee_charged_pct"] = 100 * charged["charged"] / sum(charged.values())
            numbers["fee_charged_base_pct"] = 100 * base_charged["charged"] / sum(base_charged.values())
            data["fee_coverage"] = "checkout starts with a recorded fee (not all add-to-cart events)"
        else:
            data["limits"].append("No comparable published fee observations; share of carts charged a fee is unavailable.")
        if changes:
            latest = changes[-1]
            current = _POLICY.search(latest["to"] or "")
            previous = next(
                (_POLICY.search(c["to"] or "") for c in reversed(changes[:-1]) if _POLICY.search(c["to"] or "")), None
            )
            if current:
                numbers.update(threshold_now=float(current[1]), fee_now=float(current[2]))
            if previous:
                numbers.update(threshold_base=float(previous[1]), fee_base=float(previous[2]))
        rate, base_rate = now["ev_orders"] / now["ev_checkout_starts"], baseline["ev_orders"] / baseline["ev_checkout_starts"]
        numbers["checkout_exit_pct"] = (1 - rate) * 100
        numbers["checkout_exit_base_pct"] = (1 - base_rate) * 100
        summary = f"Checkout exit {1 - rate:.1%} versus {1 - base_rate:.1%} baseline; {len(changes)} shipping-policy entries"
    elif args.kind == "promo_codes":
        rate, base_rate, ratio = _ratio(
            now["ev_promo_code_errors"],
            now["ev_checkout_starts"],
            baseline["ev_promo_code_errors"],
            baseline["ev_checkout_starts"],
        )
        numbers.update(promo_error_pct=rate * 100, promo_error_base_pct=base_rate * 100)
        if np.isfinite(ratio):
            numbers["promo_error_ratio"] = ratio
        else:
            data["limits"].append("No promo-code errors in baseline: a finite rate ratio is unavailable.")
        data["changes"] = [
            describe_change(ctx, c)
            for c in change_rows(ctx, start - timedelta(hours=48), upto, ["promotion"])
            if c["target"].startswith("promo-code:")
        ]
        errors = _observations(ctx, start, upto, "promo_error")
        expired = _observations(ctx, start, upto, "promo_expired")
        code_ends = {}
        for change in change_rows(ctx, start - timedelta(days=8), upto, ["promotion"]):
            if change["target"].startswith("promo-code:"):
                code = change["target"].removeprefix("promo-code:")
                try:
                    code_ends[code] = parse_ts(change["to"]) if change["to"] not in (None, "None") else None
                except ValueError:
                    continue
        if errors:
            data["top_failing_codes"] = [
                {
                    "code": clean_text(code, 40),
                    "untrusted": True,
                    "errors": count,
                    "expired_errors": (expired or Counter())[code],
                    "published_end": code_ends[code].isoformat() if code in code_ends and code_ends[code] else None,
                }
                for code, count in sorted(errors.items(), key=lambda row: (-row[1], row[0]))[:5]
            ]
            if sum(errors.values()) != now["ev_promo_code_errors"]:
                data["limits"].append("Code counts cover only instrumented live events; pooled errors include unlabelled events.")
            for code, _count in sorted(errors.items(), key=lambda row: (-row[1], row[0])):
                if code in code_ends and code_ends[code] and ctx.incident.onset is not None:
                    numbers["code_end_minutes_before_onset"] = (ctx.incident.onset - code_ends[code]).total_seconds() / 60
                    break
        else:
            data["limits"].append("No published code-labelled errors; top failing codes and expiry are unavailable.")
        summary = f"Promo-code errors {rate:.2%} of checkout starts versus {base_rate:.2%} baseline"
    else:
        rate, base_rate, ratio = _ratio(
            now["ev_payment_failures"], now["ev_checkout_starts"], baseline["ev_payment_failures"], baseline["ev_checkout_starts"]
        )
        numbers.update(payment_failure_pct=rate * 100, payment_failure_base_pct=base_rate * 100)
        attempts = _observations(ctx, start, upto, "payment_attempt")
        failures = _observations(ctx, start, upto, "payment_failure")
        base_attempts = _baseline_observations(ctx, start, upto, "payment_attempt")
        base_failures = _baseline_observations(ctx, start, upto, "payment_failure")
        routes = {}
        for route in ("primary", "backup"):
            if (
                attempts
                and base_attempts
                and attempts[route]
                and base_attempts[route]
                and failures is not None
                and base_failures is not None
            ):
                current, previous, comparison = _ratio(
                    failures[route], attempts[route], base_failures[route], base_attempts[route]
                )
                routes[route] = {
                    "attempts": attempts[route],
                    "failures": failures[route],
                    "failure_pct": current * 100,
                    "baseline_pct": previous * 100,
                }
                numbers[f"{route}_failure_pct"] = current * 100
                if np.isfinite(comparison):
                    numbers[f"{route}_failure_ratio"] = comparison
        data["routes"] = routes
        if "primary" in routes:
            numbers["route_failure_pct"] = routes["primary"]["failure_pct"]
            if "primary_failure_ratio" in numbers:
                numbers["route_failure_ratio"] = numbers["primary_failure_ratio"]
        if np.isfinite(ratio):
            numbers["payment_failure_ratio"] = ratio
        else:
            data["limits"].append("No payment failures in baseline: a finite rate ratio is unavailable.")
        p_value = two_proportion_p(
            now["ev_payment_failures"],
            now["ev_checkout_starts"],
            baseline["ev_payment_failures"],
            baseline["ev_checkout_starts"],
            "up",
        )
        if p_value is not None:
            numbers["payment_failure_p_value"] = p_value
        data["error_lines"] = error_lines(ctx, "payment", start, upto)
        if not routes:
            data["limits"].append(
                "No comparable route-labelled payment attempts; only pooled failures per checkout start are available."
            )
        if attempts and sum(attempts.values()) != now["ev_orders"] + now["ev_payment_failures"]:
            data["limits"].append("Route-labelled attempts do not cover every pooled payment event in this window.")
        summary = (
            f"Payment failures {rate:.2%} per checkout start versus {base_rate:.2%} baseline; {len(routes)} comparable routes"
        )
    return Result(Status.OK, "", summary, numbers, data, (start, upto), None, provisional)
