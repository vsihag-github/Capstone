"""The fault knobs: how an injected cause changes the world (plan step 2).

Each knob changes the state of the shop through `World`, exactly as an operator or a release would, and writes the change-log
entry a real team would have written (or none, where a real one would not). A knob never marks the world as "faulty": that
knowledge lives only in the sealed truth, written by the operator.

`plan_fault` turns a fault from the specification into `Step`s: a plain-language description (what the operator preview shows)
and the function that does it. The preview and the real injection use the same steps, so they cannot disagree.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from rca.core.constants import CATEGORIES
from rca.core.spec.incidents import Fault
from rca.shop.world import PRIMARY, PROMO_CODE, World
from rca.telemetry.changelog import QUIRK_CHANGE_LOG_EMPTY, QUIRK_INVENTORY_GAP

# Who a real change-log entry would name for each kind of change. Never "fault" or "injector".
AUTHORS = {
    "ranker_config": "search-relevance",
    "feed_sync": "feed-service",
    "campaign": "marketing",
    "price_list": "pricing",
    "promotion": "merchandising",
    "deploy": "ci-pipeline",
    "shipping_policy": "fulfilment-ops",
    "app_release": "mobile-ci",
}


class NotRecoverable(ValueError):
    """The fault ends only by an operator's fix (`until_fixed`), not by time."""


@dataclass(frozen=True)
class Applied:
    """What a knob did: enough to describe it, to record it in the truth and to undo it."""

    knob: str
    undo: dict
    change_id: str | None
    knobs: dict


@dataclass(frozen=True)
class Step:
    when_minutes: float  # from the start of the injection
    describe: str
    run: Callable[[World], Applied]


def scope(categories: list[str] | None) -> list[str]:
    return list(categories) if categories else list(CATEGORIES)


def where(categories: list[str] | None) -> str:
    return ", ".join(categories) if categories else "all categories"


# ----------------------------------------------------------------------------------------------------------------- the knobs
def ranker_weights(world: World, settings: dict[str, float], categories: list[str] | None) -> Applied:
    current = world.settings_for(scope(categories)[0])
    changed = ", ".join(f"{name} {current[name]:g} -> {value:g}" for name, value in settings.items())
    previous = {c: world.ranker_current[c] for c in scope(categories)}
    _, change = world.ranker_new_version(
        settings, categories, AUTHORS["ranker_config"], f"Ranker config updated: {changed}", from_fault=True
    )
    return Applied("ranker_weights", {"previous": previous}, change, dict(settings))


def inventory_oos(world: World, share: float, categories: list[str] | None, label: str) -> Applied:
    cats = scope(categories)
    note = f"Inventory feed sync failed for {', '.join(cats)}: supplier file was rejected"
    change = world.feed_fail(cats, share, label, AUTHORS["feed_sync"], note)
    return Applied("inventory_oos", {"categories": cats}, change, {"unavailable_share": share})


def traffic_campaign(world: World, tail_share: float, android_share: float) -> Applied:
    mix = world.spec.shop.campaign_mix(tail_share, android_share)
    note = f"Marketing campaign launched: paid search for long-tail queries, {android_share:.0%} of sessions on Android"
    change = world.campaign_start(mix, AUTHORS["campaign"], note, from_fault=True)
    return Applied("traffic_campaign", {}, change, {"tail_share": tail_share, "android_share": android_share})


def price_push(world: World, multiplier: float, categories: list[str] | None) -> Applied:
    cats, previous = scope(categories), world.price_list_id
    change = world.price_push(
        dict.fromkeys(cats, multiplier), AUTHORS["price_list"], f"Price list update applied to {', '.join(cats)}", True
    )
    return Applied("price_push", {"previous_price_list": previous}, change, {"price_multiplier": multiplier})


def promotions_end(world: World, keep_share: float, categories: list[str] | None, label: str) -> Applied:
    cats, previous = scope(categories), world.schedule_id
    note = f"Promotion schedule updated for {', '.join(cats)}: promotions ended early"
    change = world.promotions_reduce(keep_share, cats, label, AUTHORS["promotion"], note, True)
    return Applied("promotions_end", {"previous_schedule": previous}, change, {"promotion_coverage_multiplier": keep_share})


def promo_code_expiry(world: World, order_share: float, leave_share: float) -> Applied:
    """The code reaches its end date and the checkout starts to reject it. That is not a logged change."""
    world.promo_code_set_shares(PROMO_CODE, order_share, leave_share)
    world.promo_code_set_end(PROMO_CODE, world.clock.now())
    return Applied("promo_code_expiry", {}, None, {"promo_code_order_share": order_share, "promo_code_leave_share": leave_share})


def latency_deploy(world: World, factor: float, version: str) -> Applied:
    previous = world.service_version("search")
    change = world.deploy("search", version.lstrip("v"), factor, AUTHORS["deploy"], f"Search service {version} deployed", True)
    return Applied("latency_deploy", {"previous_version": previous}, change, {"slowdown_factor": factor})


def latency_degrade(world: World, factor: float) -> Applied:
    """The search service gets slower with no deploy (a noisy neighbour, a node restart). Nothing is logged."""
    old = world.latency_degrade("search", factor)
    return Applied("latency_degrade", {"previous_factor": old}, None, {"slowdown_factor": factor})


def delivery_policy(world: World, threshold: float, fee: float) -> Applied:
    previous = world.delivery_id
    note = f"Shipping policy update: free delivery from {threshold:g}, delivery fee {fee:g}"
    change = world.delivery_new(threshold, fee, AUTHORS["shipping_policy"], note, True)
    return Applied("delivery_policy", {"previous": previous}, change, {"free_delivery_threshold": threshold, "delivery_fee": fee})


def payment_failure(world: World, share: float) -> Applied:
    """The payment provider starts to fail on the primary route. The shop's own log records no change."""
    old = world.payment_failure[PRIMARY]
    world.payment_set_failure(PRIMARY, share)
    return Applied("payment_failure", {"route": PRIMARY, "previous_probability": old}, None, {"primary_failure_share": share})


def device_break(world: World, device: str, stage: str, factor: float) -> Applied:
    """An app release breaks one step for one device. The release is in the change log as a plain app release."""
    world.device_factor_set(device, **{"cart_factor" if stage == "add_to_cart" else "click_factor": factor})
    change = world.telemetry.publish_change(
        "app_release",
        f"{device}-app",
        "previous",
        "latest",
        AUTHORS["app_release"],
        f"{device} app release published",
        from_fault=True,
    )
    return Applied("device_break", {"device": device, "stage": stage}, change, {"factor": factor})


def data_gap(world: World, start: datetime, end: datetime) -> None:
    world.telemetry.add_quirk(QUIRK_INVENTORY_GAP, start, end)


def change_log_gap(world: World, start: datetime, end: datetime) -> None:
    world.telemetry.add_quirk(QUIRK_CHANGE_LOG_EMPTY, start, end)


def recover(world: World, applied: Applied) -> None:
    """End a fault by time, as the world itself would (silently). Only the knobs a duration fault uses can do this."""
    if applied.knob == "latency_degrade":
        world.latency_degrade("search", applied.undo["previous_factor"])
    else:
        raise NotRecoverable(f"{applied.knob} ends only when an operator fixes it")


# --------------------------------------------------------------------------------------------------------------------- the plan
def plan_fault(world: World, fault: Fault, label: str) -> list[Step]:
    """The steps of one fault of the specification, in the order they happen."""
    knobs, categories, at = fault.knobs, fault.slice.categories or None, fault.start_offset_minutes
    cats = where(categories)
    current = world.settings_for(scope(categories)[0])
    if fault.outside:
        outside = world.spec.causes.outside[fault.outside]
        (factor,) = knobs.values()
        return [
            Step(
                at,
                f"{outside.mechanism}: the {outside.stage.replace('_', ' ')} step for {outside.device} falls to {factor:g}x",
                lambda w: device_break(w, outside.device, outside.stage, factor),
            )
        ]
    match fault.cause:
        case "ranking":
            words = ", ".join(f"{k} {current[k]:g} -> {v:g}" for k, v in knobs.items())
            return [Step(at, f"Ranker config changes ({cats}): {words}", lambda w: ranker_weights(w, knobs, categories))]
        case "inventory":
            now = f"{max(world.unavailable_share(c) for c in scope(categories)):.1%}"
            return [
                Step(
                    at,
                    f"Inventory feed fails ({cats}): items unavailable go from {now} to {knobs['unavailable_share']:.0%}",
                    lambda w: inventory_oos(w, knobs["unavailable_share"], categories, label),
                )
            ]
        case "traffic_mix":
            return [
                Step(
                    at,
                    f"Campaign: tail queries to {knobs['tail_share']:.0%}, Android to {knobs['android_share']:.0%} of traffic",
                    lambda w: traffic_campaign(w, knobs["tail_share"], knobs["android_share"]),
                )
            ]
        case "price_promo":
            return _price_promo_steps(world, fault, categories, cats, label)
        case "latency":
            if fault.deployment:
                return [
                    Step(
                        at,
                        f"Search deployment {fault.deployment}: every search {knobs['slowdown_factor']:g}x slower",
                        lambda w: latency_deploy(w, knobs["slowdown_factor"], fault.deployment),
                    )
                ]
            return [
                Step(
                    at,
                    f"Search service {knobs['slowdown_factor']:g}x slower with no deploy",
                    lambda w: latency_degrade(w, knobs["slowdown_factor"]),
                )
            ]
        case "delivery_fee":
            threshold = knobs.get("free_delivery_threshold", world.delivery_threshold)
            fee = knobs.get("delivery_fee", world.delivery_fee_amount)
            return [
                Step(
                    at,
                    f"Delivery policy: free delivery from {threshold:g} (now {world.delivery_threshold:g}), fee {fee:g}",
                    lambda w: delivery_policy(w, threshold, fee),
                )
            ]
        case "payment_failure":
            return [
                Step(
                    at,
                    f"Primary payment route fails {knobs['primary_failure_share']:.0%} of payments",
                    lambda w: payment_failure(w, knobs["primary_failure_share"]),
                )
            ]
    raise ValueError(f"no knob for fault {fault.kind!r}")


def _price_promo_steps(world: World, fault: Fault, categories: list[str] | None, cats: str, label: str) -> list[Step]:
    knobs, at, steps = fault.knobs, fault.start_offset_minutes, []
    if "price_multiplier" in knobs:
        steps.append(
            Step(
                at,
                f"Prices in {cats} x {knobs['price_multiplier']:g}",
                lambda w: price_push(w, knobs["price_multiplier"], categories),
            )
        )
    if "promotion_coverage_multiplier" in knobs:
        keep = knobs["promotion_coverage_multiplier"]
        steps.append(
            Step(
                at,
                f"Promotions in {cats} cut to {keep:.0%} of today's coverage",
                lambda w: promotions_end(w, keep, categories, label),
            )
        )
    if "promo_code_order_share" in knobs:
        order, leave = (
            knobs["promo_code_order_share"],
            knobs.get("promo_code_leave_share", world.spec.shop.scale.promo_code_leave_share),
        )
        steps.append(
            Step(
                at,
                f"Promo code {PROMO_CODE} expires: {order:.0%} of orders use it, {leave:.0%} of those shoppers leave",
                lambda w: promo_code_expiry(w, order, leave),
            )
        )
    return steps
