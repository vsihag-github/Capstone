"""spec/calibration.toml: what `rca calibrate` worked out (plan step 3). Generated and committed; optional until the first run.

Only the numbers that had to be tuned live here. Everything the specification states stays in shop.toml, and the per-query and
per-cell baselines are derived from the specification and the catalog on demand (they are deterministic), so they are not
copied here.
"""

from rca.core.spec.base import Frozen


class CalibrationSpec(Frozen):
    click_scale: float = 1.0  # multiplies every per-search click chance so the simulated baseline hits the click-share target
    cart_scale: float = 1.0  # the same for the add-to-cart chance per click
    delivery_sensitivity: float | None = None  # k in the checkout-start rule; None: use shop.toml's starting value
    checkout_start_scale: float = 1.0  # so the simulated baseline hits the checkout-start share
    notes: str = ""
