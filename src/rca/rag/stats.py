"""Small statistics the evaluation plan names: bootstrap intervals, a paired bootstrap, exact McNemar, Cohen's kappa.

They live in the retrieval package because the retrieval evaluation needs them and this package may not depend on the harness;
the harness re-exports them from its own stats module.

All resampling uses a fixed seed and 10,000 resamples, so a number printed twice is the same number.
"""

from collections import Counter
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from math import comb

import numpy as np

RESAMPLES = 10_000
SEED = 20261124
ALPHA = 0.05


@dataclass(frozen=True)
class Interval:
    point: float | None
    low: float | None
    high: float | None
    n: int

    def as_dict(self) -> dict:
        return asdict(self)


def _empty(n: int = 0) -> Interval:
    return Interval(None, None, None, n)


def _draws(n: int, resamples: int, seed: int) -> np.ndarray:
    return np.random.default_rng(seed).integers(0, n, size=(resamples, n))


def _percentiles(values: np.ndarray, alpha: float) -> tuple[float, float]:
    low, high = np.percentile(values, [100 * alpha / 2, 100 * (1 - alpha / 2)])
    return float(low), float(high)


def bootstrap_mean(values: Sequence[float], *, resamples: int = RESAMPLES, seed: int = SEED, alpha: float = ALPHA) -> Interval:
    """Percentile bootstrap interval of the mean over items. Empty input gives an empty interval, never a made-up number."""
    data = np.asarray(values, dtype=float)
    if data.size == 0:
        return _empty()
    low, high = _percentiles(data[_draws(data.size, resamples, seed)].mean(axis=1), alpha)
    return Interval(float(data.mean()), low, high, int(data.size))


def bootstrap_ratio(
    numerator: Sequence[float], denominator: Sequence[float], *,
    resamples: int = RESAMPLES, seed: int = SEED, alpha: float = ALPHA,
) -> Interval:
    """Interval of sum(numerator) / sum(denominator) (precision and recall): items are resampled as pairs."""
    num, den = np.asarray(numerator, dtype=float), np.asarray(denominator, dtype=float)
    if num.shape != den.shape:
        raise ValueError("numerator and denominator must have one entry per item")
    if num.size == 0 or den.sum() == 0:
        return _empty(int(num.size))
    draws = _draws(num.size, resamples, seed)
    totals, bases = num[draws].sum(axis=1), den[draws].sum(axis=1)
    ratios = totals[bases > 0] / bases[bases > 0]
    low, high = _percentiles(ratios, alpha)
    return Interval(float(num.sum() / den.sum()), low, high, int(num.size))


def paired_bootstrap(
    a: Sequence[float], b: Sequence[float], *, resamples: int = RESAMPLES, seed: int = SEED, alpha: float = ALPHA
) -> Interval:
    """Interval of mean(a - b) over the same items. A claim 'a beats b' needs the lower bound above 0."""
    if len(a) != len(b):
        raise ValueError("paired samples must have the same length")
    return bootstrap_mean(np.asarray(a, dtype=float) - np.asarray(b, dtype=float), resamples=resamples, seed=seed, alpha=alpha)


def mcnemar_exact(a: Sequence[bool], b: Sequence[bool]) -> dict:
    """Exact two-sided McNemar test on paired binary outcomes (binomial on the discordant pairs)."""
    if len(a) != len(b):
        raise ValueError("paired samples must have the same length")
    only_a = sum(1 for x, y in zip(a, b, strict=True) if x and not y)
    only_b = sum(1 for x, y in zip(a, b, strict=True) if y and not x)
    discordant = only_a + only_b
    if discordant == 0:
        p_value = 1.0
    else:
        tail = sum(comb(discordant, i) for i in range(min(only_a, only_b) + 1)) / 2**discordant
        p_value = min(1.0, 2 * tail)
    return {"only_a": only_a, "only_b": only_b, "discordant": discordant, "p_value": p_value}


def cohen_kappa(a: Sequence, b: Sequence) -> float | None:
    """Cohen's kappa for two raters. None when chance agreement is 1 (one label throughout): kappa is then undefined."""
    if len(a) != len(b) or not a:
        raise ValueError("raters need the same, non-zero number of labels")
    n = len(a)
    observed = sum(x == y for x, y in zip(a, b, strict=True)) / n
    ca, cb = Counter(a), Counter(b)
    chance = sum(ca[label] * cb[label] for label in ca) / n**2
    if chance >= 1.0:
        return None
    return (observed - chance) / (1 - chance)


def bootstrap_kappa(
    a: Sequence, b: Sequence, *, resamples: int = RESAMPLES, seed: int = SEED, alpha: float = ALPHA
) -> Interval:
    """Interval of Cohen's kappa over items (wide for 30 items: about +/-0.25)."""
    n = len(a)
    point = cohen_kappa(a, b)
    if n == 0 or point is None:
        return _empty(n)
    left, right = np.asarray(a, dtype=object), np.asarray(b, dtype=object)
    draws = _draws(n, resamples, seed)
    values = [k for k in (cohen_kappa(left[row].tolist(), right[row].tolist()) for row in draws) if k is not None]
    if not values:
        return Interval(point, None, None, n)
    low, high = _percentiles(np.asarray(values), alpha)
    return Interval(point, low, high, n)


def percentile(values: Sequence[float], q: float) -> float | None:
    return float(np.percentile(np.asarray(values, dtype=float), q)) if len(values) else None
