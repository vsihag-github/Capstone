"""spec/calibration.toml: what `rca calibrate` worked out (plan step 3). Generated and committed; optional until the first run.

Only the numbers that had to be tuned live here. Everything the specification states stays in shop.toml, and the per-query and
per-cell baselines are derived from the specification and the catalog on demand (they are deterministic), so they are not
copied here. The four sensitivities are overrides of the starting values in `[behaviour]` of shop.toml; `Spec.behaviour` is the
one place that applies them.
"""

from rca.core.spec.base import Frozen


class CalibrationSpec(Frozen):
    click_scale: float = 1.0  # multiplies every per-search click chance so the simulated baseline hits the click-share target
    cart_scale: float = 1.0  # the same for the add-to-cart chance per click
    checkout_start_scale: float = 1.0  # so the simulated baseline hits the checkout-start share
    # sensitivities: None keeps shop.toml's starting value
    relevance_exponent: float | None = None  # how strongly worse results lower the click chance
    patience_scale_ms: float | None = None  # how fast shoppers lose patience beyond the free response time
    price_elasticity: float | None = None  # how strongly a price rise lowers the add-to-cart chance
    delivery_fee_sensitivity: float | None = None  # k in the checkout-start rule
    notes: str = ""

    def sensitivities(self) -> dict[str, float]:
        """The sensitivities that were tuned, by their name in `[behaviour]`."""
        names = ("relevance_exponent", "patience_scale_ms", "price_elasticity", "delivery_fee_sensitivity")
        return {name: getattr(self, name) for name in names if getattr(self, name) is not None}
