"""Map each catalog action to the shop's admin routes: the forward route and its undo (the shop's `reapply` route).

The shop's guard is `expected_current`: the route refuses (409) when the live value is not the one the plan was made against.
An undo applies the value that was just replaced, so it is the same operation with the two values swapped. Nothing here talks to
the network; it only builds `(path, body)` pairs. Required step params per action are listed in `REQUIRED`.
"""

from typing import Any

from rca.remediation.plan import Step

REQUIRED = {
    "ranker_config_rollback": ("to_version", "expected_current"),
    "service_deploy_rollback": ("service", "to_version", "expected_current"),
    "price_promo_restore": ("expected_current",),  # plus exactly one of price_list_id, promotion_schedule_id, promo_code
    "inventory_feed_resync": ("categories",),
    "delivery_threshold_restore": ("to_version", "expected_current"),
    "payment_route_switch": ("route", "expected_current"),
}
_PRICE_KEYS = ("price_list_id", "promotion_schedule_id", "promo_code")


class UnsupportedStep(ValueError):
    """The step's action or params cannot be mapped to an admin route. Raised before anything is sent."""


def check(step: Step) -> None:
    if step.action not in REQUIRED:
        raise UnsupportedStep(f"action {step.action!r} has no admin route")
    missing = [key for key in REQUIRED[step.action] if key not in step.params]
    if missing:
        raise UnsupportedStep(f"step {step.n} ({step.action}) is missing params {missing}")
    if step.action == "price_promo_restore" and sum(step.params.get(key) is not None for key in _PRICE_KEYS) != 1:
        raise UnsupportedStep(f"step {step.n}: give exactly one of {', '.join(_PRICE_KEYS)}")


def _swap(params: dict[str, Any], field: str) -> dict[str, Any]:
    return {**params, field: params["expected_current"], "expected_current": params[field]}


def forward(step: Step) -> tuple[str, dict[str, Any]]:
    check(step)
    p = dict(step.params)
    return {
        "ranker_config_rollback": "/admin/ranker/rollback",
        "service_deploy_rollback": "/admin/deploy/rollback",
        "price_promo_restore": "/admin/prices/restore",
        "inventory_feed_resync": "/admin/inventory/resync",
        "delivery_threshold_restore": "/admin/delivery/restore",
        "payment_route_switch": "/admin/payment/route",
    }[step.action], p


def undo(step: Step, change_id: str | None = None) -> tuple[str, dict[str, Any]]:
    """The reverse request. An inventory re-sync is undone by its own change id (so `change_id` is required for that action)."""
    check(step)
    p = dict(step.params)
    if step.action == "ranker_config_rollback":
        return "/admin/ranker/reapply", _swap(p, "to_version")
    if step.action == "service_deploy_rollback":
        return "/admin/deploy/reapply", _swap(p, "to_version")
    if step.action == "delivery_threshold_restore":
        return "/admin/delivery/reapply", _swap(p, "to_version")
    if step.action == "payment_route_switch":
        return "/admin/payment/reapply", _swap(p, "route")
    if step.action == "price_promo_restore":
        if p.get("promo_code") is not None:  # the old end date comes back; the guard value is what the restore set it to
            return "/admin/prices/reapply", {
                **p,
                "promo_code_end": p["expected_current"],
                "expected_current": p.get("promo_code_end"),
            }
        field = "price_list_id" if p.get("price_list_id") is not None else "promotion_schedule_id"
        return "/admin/prices/reapply", _swap(p, field)
    if not change_id:
        raise UnsupportedStep("an inventory re-sync is undone by its change id, which was not recorded")
    return "/admin/inventory/reapply", {"change_id": change_id}
