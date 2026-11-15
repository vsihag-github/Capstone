"""Synthetic telemetry for the detector tests: binomial counts per minute and per cell, with an optional step fault.

Plain draws from the specification's own cell shares and rates (flat over the day), which is exactly the model the detector's
maths assumes, so a test can say precisely what the detector should and should not do. Real simulated history is used in the
integration tests; this is for the fast ones.
"""

import shutil
import sqlite3
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

from rca.core.spec import Spec
from rca.telemetry.schema import METRICS_SCHEMA, MINUTE_FIELDS

START = datetime(2026, 1, 1)  # the first minute of every synthetic history (naive UTC, like the tables)
SESSIONS_PER_MINUTE = 555.6  # 33,300 sessions an hour, the shop's scale
CHECKOUT_START_RATE, COMPLETION_RATE = 0.55, 0.88
FIELD = {name: i for i, name in enumerate(MINUTE_FIELDS)}


@dataclass(frozen=True)
class Fault:
    """A step change from `start` (to `end`, or for good) in the cells where `cells` holds: each number multiplies a rate."""

    start: datetime
    end: datetime | None = None
    cells: Callable[[tuple[str, str, str]], bool] = lambda cell: True
    click: float = 1.0
    cart: float = 1.0  # add-to-cart per click
    checkout_start: float = 1.0
    completion: float = 1.0


def rows(
    spec: Spec, first: datetime, minutes: int, seed: int, fault: Fault | None = None, volume: float = 1.0, gaps: Sequence = ()
) -> list[tuple]:
    rng = np.random.default_rng(seed)
    cells, shares, rates = spec.shop.cells(), spec.shop.cell_shares(), spec.shop.cell_rates()
    stamps = [first + timedelta(minutes=i) for i in range(minutes)]
    lam = np.array([shares[c] for c in cells]) * SESSIONS_PER_MINUTE * volume
    click, cart = (np.array([rates[c][i] for c in cells]) for i in (0, 1))
    hit = np.zeros((minutes, len(cells)), dtype=bool)
    if fault:
        inside = np.array([fault.cells(c) for c in cells])
        live = np.array([fault.start <= t and (fault.end is None or t < fault.end) for t in stamps])
        hit = live[:, None] & inside[None, :]

    def scaled(base, factor):
        return base * np.where(hit, factor, 1.0)

    sessions = rng.poisson(lam, size=(minutes, len(cells)))
    clicks = rng.binomial(sessions, scaled(click, fault.click if fault else 1.0))
    carts = rng.binomial(clicks, scaled(cart, fault.cart if fault else 1.0))
    starts = rng.binomial(carts, scaled(np.full(len(cells), CHECKOUT_START_RATE), fault.checkout_start if fault else 1.0))
    orders = rng.binomial(starts, scaled(np.full(len(cells), COMPLETION_RATE), fault.completion if fault else 1.0))
    counts = np.zeros((minutes, len(cells), len(MINUTE_FIELDS)), dtype=np.int64)
    for name, values in (
        ("sess_started", sessions), ("sess_click", clicks), ("sess_atc", carts),
        ("ev_carts", carts), ("ev_checkout_starts", starts), ("ev_orders", orders),
    ):  # fmt: skip
        counts[:, :, FIELD[name]] = values
    gone = {t for (a, b) in gaps for t in stamps if a <= t < b}
    out = []
    for m, c in zip(*np.nonzero(counts.any(axis=2)), strict=True):
        if stamps[m] not in gone:
            out.append((stamps[m].strftime("%Y-%m-%dT%H:%M"), *cells[c], *map(int, counts[m, c])))
    return out


def insert(path: Path, data: list[tuple]) -> None:
    db = sqlite3.connect(path)
    marks = ", ".join("?" * (4 + len(MINUTE_FIELDS)))
    db.executemany(f"INSERT OR REPLACE INTO minute_agg VALUES ({marks})", data)  # noqa: S608
    db.commit()
    db.close()


def make_history(path: Path, spec: Spec, days: float, seed: int = 1, **options) -> Path:
    """A telemetry.db of `days` days from START, with the real schema."""
    db = sqlite3.connect(path)
    db.executescript(METRICS_SCHEMA)
    db.commit()
    db.close()
    insert(path, rows(spec, START, int(days * 1440), seed, **options))
    return path


def replace_from(path: Path, spec: Spec, first: datetime, minutes: int, seed: int, **options) -> None:
    """Throw away everything from `first` on and write `minutes` new minutes (to put a fault in a copy of a clean history)."""
    db = sqlite3.connect(path)
    db.execute("DELETE FROM minute_agg WHERE minute >= ?", (first.strftime("%Y-%m-%dT%H:%M"),))
    db.commit()
    db.close()
    insert(path, rows(spec, first, minutes, seed, **options))


def copy_of(template: Path, destination: Path) -> Path:
    shutil.copy(template, destination)
    return destination
