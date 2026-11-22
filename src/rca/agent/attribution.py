"""Attribution (T8): how much of the conversion loss each established cause explains. All arithmetic is code.

Idea. Orders per started session is the product of four stage rates (click share, add-to-cart per click, checkout start,
checkout completion), so the loss splits exactly by stage in log space: loss_s = -ln(rate_now / rate_base). Each stage's loss goes
to the cause whose home stage it is (`home_stages` in spec/causes.toml). Traffic mix has no home stage: its part is the mix share
that `mix_vs_rate` gives for the KPI (click x cart), taken out of the front-of-funnel stage losses first.

Two causes at one stage cannot be told apart from aggregate stage rates: they form a *group*, and every member is "not determined"
(the group's total share is still reported). A cause that has several home stages (price_promo) is read at the stages where the
footprint shows a loss; at a stage that a single-stage cause also claims, the multi-stage cause steps aside when another of its
own stages carries a loss.

The shares are then the Shapley split of the multiplicative model, v(S) = 1 - product of the factors in S, which is the same
convention the counterfactual truth uses (`phi_A = (v(A) + v(AB) - v(B)) / 2`, share = phi / v(all)). Loss that no established
cause owns is reported as `unexplained_share`, never given to a cause. Missing evidence gives status "unavailable", not zero.
"""

import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from itertools import combinations

from rca.core.spec import Spec
from rca.tools import Evidence

STAGES = ("click", "add_to_cart", "checkout_start", "checkout_completion")
RATE_KEY = {  # stage -> the name of its rate in the numbers of funnel_compare
    "click": "click_share",
    "add_to_cart": "cart_per_click",
    "checkout_start": "checkout_start_rate",
    "checkout_completion": "checkout_completion_rate",
}
P_KEY = {
    "click": "click_share_p_value",
    "add_to_cart": "cart_per_click_p_value",
    "checkout_start": "checkout_start_p_value",
    "checkout_completion": "checkout_completion_p_value",
}
FRONT = ("click", "add_to_cart")  # the stages the KPI (and so mix_vs_rate) covers
MIN_LOSS = 0.01  # a stage that fell by less than 1% is noise, not a footprint
P_MAX = 0.01  # the spec's p-value for a stage signature (spec/thresholds.toml)
TRAFFIC_MIX = "traffic_mix"
DETERMINED, NOT_DETERMINED, UNAVAILABLE, NO_FOOTPRINT = "determined", "not_determined", "unavailable", "no_footprint"


@dataclass(frozen=True)
class Footprint:
    """Whole-shop stage rates now and at baseline, and the mix share (0..1) of the KPI change when it is known."""

    rates_now: dict[str, float]  # by stage
    rates_base: dict[str, float]
    p_values: dict[str, float] = field(default_factory=dict)
    mix_share: float | None = None


@dataclass(frozen=True)
class Attribution:
    status: str  # determined, not_determined (a same-stage group exists) or unavailable
    shares: dict[str, float | None]  # per cause; None = not determined
    cause_status: dict[str, str]
    groups: tuple[tuple[tuple[str, ...], float], ...]  # (causes, their combined share) for each same-stage group
    unexplained_share: float
    total_loss: float  # 1 - conversion now / conversion at baseline
    stage_loss: dict[str, float]  # the log loss of each stage that fell (after the mix part is taken out)
    reason: str = ""

    @property
    def dominant(self) -> str | None:
        """The cause with the largest determined share; None when a group or unexplained loss is larger (or nothing is known)."""
        pool = {c: s for c, s in self.shares.items() if s is not None}
        best = max(pool, key=lambda c: (pool[c], c), default=None)
        if best is None:
            return None
        rivals = [g for _, g in self.groups] + [self.unexplained_share]
        return best if pool[best] >= max(rivals, default=0.0) else None


def footprint_from_evidence(funnel: Evidence | None, mix: Evidence | None = None) -> Footprint | None:
    """The footprint from the numbers of a whole-shop `funnel_compare` (and `mix_vs_rate`); None if the funnel gave no answer."""
    if funnel is None or funnel.status.value != "ok":
        return None
    now, base, p_values = {}, {}, {}
    for stage in STAGES:
        key = RATE_KEY[stage]
        if key in funnel.numbers and f"{key}_base" in funnel.numbers:
            now[stage], base[stage] = funnel.numbers[key], funnel.numbers[f"{key}_base"]
            if P_KEY[stage] in funnel.numbers:
                p_values[stage] = funnel.numbers[P_KEY[stage]]
    if not now:
        return None
    share = None
    if mix is not None and mix.status.value == "ok" and "mix_share_pct" in mix.numbers:
        share = mix.numbers["mix_share_pct"] / 100.0
    return Footprint(now, base, p_values, share)


def stage_losses(fp: Footprint) -> dict[str, float]:
    """The log loss of each stage that fell by at least MIN_LOSS and (when a p-value is known) with p below P_MAX."""
    out = {}
    for stage, now in fp.rates_now.items():
        base = fp.rates_base.get(stage)
        if not base or now <= 0 or base <= 0:
            continue
        loss = -math.log(now / base)
        if 1 - now / base >= MIN_LOSS and fp.p_values.get(stage, 0.0) < P_MAX:
            out[stage] = loss
    return out


def shapley(factors: dict[str, float]) -> dict[str, float]:
    """Exact Shapley values of v(S) = 1 - product of the factors in S, for a few players (k <= 4 here)."""
    players = list(factors)
    count = len(players)
    values = {}
    for player in players:
        others = [p for p in players if p != player]
        total = 0.0
        for size in range(count):
            weight = math.factorial(size) * math.factorial(count - size - 1) / math.factorial(count)
            for subset in combinations(others, size):
                without = math.prod(factors[p] for p in subset)
                total += weight * (without - without * factors[player])  # v(S + p) - v(S) = prod(S) * (1 - f_p)
        values[player] = total
    return values


def _claims(spec: Spec, causes: Iterable[str], lost: dict[str, float]) -> dict[str, set[str]]:
    """The stages each established cause is read at: its home stages that show a loss, with the step-aside rule for causes that
    have several home stages when a single-stage cause claims the same stage."""
    homes = {c: [s for s in spec.causes.cause[c].home_stages if s in STAGES] for c in causes if c != TRAFFIC_MIX}
    claims = {c: {s for s in stages if s in lost} for c, stages in homes.items()}
    for cause, stages in claims.items():
        if len(homes[cause]) < 2:
            continue
        for stage in sorted(stages):
            single_rival = any(len(homes[o]) == 1 and stage in homes[o] and stage in claims[o] for o in claims if o != cause)
            elsewhere = any(s != stage and s in lost for s in stages)
            if single_rival and elsewhere:
                claims[cause] = claims[cause] - {stage}
    return claims


def attribute(spec: Spec, causes: Sequence[str], fp: Footprint | None) -> Attribution:
    """The explained share of each cause in `causes` (the established ones, from the verdict)."""
    if fp is None or not fp.rates_now:
        return Attribution(
            UNAVAILABLE, dict.fromkeys(causes), dict.fromkeys(causes, UNAVAILABLE), (), 0.0, 0.0, {}, "no footprint"
        )
    lost = stage_losses(fp)
    mix_loss = 0.0
    if TRAFFIC_MIX in causes and fp.mix_share is not None:
        share = min(1.0, max(0.0, fp.mix_share))
        mix_loss = share * sum(lost.get(s, 0.0) for s in FRONT)
        lost = {s: (v * (1 - share) if s in FRONT else v) for s, v in lost.items()}
    claims = _claims(spec, causes, lost)
    owners: dict[str, list[str]] = {}
    for cause, stages in claims.items():
        for stage in stages:
            owners.setdefault(stage, []).append(cause)
    grouped = {c for c, stages in claims.items() if any(len(owners[s]) > 1 for s in stages)}
    # union the members that share a stage, so a chain of overlaps is one group
    groups: list[set[str]] = []
    for cause in sorted(grouped):
        touching = [g for g in groups if any(set(claims[cause]) & set(claims[m]) for m in g)]
        merged = {cause}.union(*touching) if touching else {cause}
        groups = [g for g in groups if g not in touching] + [merged]
    players: dict[str, float] = {}  # player -> its log loss
    members: dict[str, tuple[str, ...]] = {}
    skipped: dict[str, str] = {}
    for cause in causes:
        if cause == TRAFFIC_MIX:
            if fp.mix_share is None:
                skipped[cause] = UNAVAILABLE  # no mix_vs_rate answer: its part cannot be known, and is not zero
            else:
                players[cause], members[cause] = mix_loss, (cause,)
        elif cause not in grouped:
            if claims[cause]:
                players[cause], members[cause] = sum(lost[s] for s in claims[cause]), (cause,)
            else:
                skipped[cause] = NO_FOOTPRINT  # its home stages show no loss: nothing to give it
    for index, group in enumerate(groups):
        name = f"group{index}"
        stages = set().union(*(claims[m] for m in group))
        players[name], members[name] = sum(lost[s] for s in stages), tuple(sorted(group))
    explained = set().union(*(claims[c] for c in claims)) if claims else set()
    unexplained = sum(v for s, v in lost.items() if s not in explained)
    if unexplained > 0:
        players["unexplained"], members["unexplained"] = unexplained, ()
    total_log = sum(players.values())
    if total_log <= 0:
        return Attribution(
            UNAVAILABLE, dict.fromkeys(causes), dict.fromkeys(causes, UNAVAILABLE), (), 0.0, 0.0, lost, "no loss in any stage"
        )
    factors = {p: math.exp(-v) for p, v in players.items()}
    values = shapley(factors)
    whole = sum(values.values())  # = 1 - product of all factors: the conversion loss
    share = {p: values[p] / whole for p in players}
    shares: dict[str, float | None] = dict.fromkeys(causes)
    status = {c: skipped.get(c, DETERMINED) for c in causes}
    group_rows = []
    for name, names in members.items():
        if name == "unexplained":
            continue
        if len(names) == 1 and not name.startswith("group"):
            shares[names[0]] = share[name]
        else:
            group_rows.append((names, share[name]))
            for cause in names:
                status[cause] = NOT_DETERMINED
    overall = NOT_DETERMINED if group_rows else DETERMINED
    return Attribution(
        overall, shares, status, tuple(group_rows), share.get("unexplained", 0.0), whole, lost,
        "same-stage causes cannot be split" if group_rows else "",
    )  # fmt: skip
