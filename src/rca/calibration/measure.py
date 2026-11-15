"""Measure what an incident does to the funnel (plan step 3, section 6: calibration).

A `Lab` is a scratch shop on a fake clock. `Lab.measure(incident)` simulates three hours twice with the same random seed: once
with nothing wrong (the control) and once with the incident injected at hour 1 through the real operator. Because both runs draw
the same shoppers, nearly all the noise cancels, and what is left is the effect of the fault. The drop of a funnel measure is
`1 - faulty / control`, taken over the sessions that began while the fault was in effect, and (for the session-attributed
measures) ending early enough that every session is complete, which is what the detector's final buckets are.
"""

import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from rca.core.clock import FakeClock
from rca.core.ranking import Catalog
from rca.core.spec import Spec
from rca.core.spec.incidents import Incident
from rca.shop.operator import Operator
from rca.shop.world import World
from rca.simulator import behaviour as bh
from rca.simulator.backfill import Backfill
from rca.simulator.timeline import simulate_range
from rca.telemetry.aggregates import Aggregates
from rca.telemetry.reader import histogram_quantiles
from rca.telemetry.schema import TIMEOUT_BIN, minute_key

# each funnel measure as (what is counted, out of what)
MEASURES = {
    "kpi": ("sess_atc", "sess_started"),
    "click_share": ("sess_click", "sess_started"),
    "cart_per_click": ("sess_atc", "sess_click"),
    "checkout_start": ("ev_checkout_starts", "ev_carts"),
    "checkout_completion": ("ev_orders", "ev_checkout_starts"),
}
COUNTED = sorted({field for pair in MEASURES.values() for field in pair})
Cell = tuple[str, str, str]


def faulty_slice(incident: Incident) -> Callable[[Cell], bool]:
    """Whether a cell (query type, category, device) is where any fault of the incident acts. An empty slice is the whole shop."""

    def inside(cell: Cell) -> bool:
        return any(
            (not f.slice.queries or cell[0] in f.slice.queries)
            and (not f.slice.categories or cell[1] in f.slice.categories)
            and (not f.slice.devices or cell[2] in f.slice.devices)
            for f in incident.faults
        )

    return inside


def sums(sink: Aggregates, first: str, last: str, where: Callable[[Cell], bool] = lambda cell: True) -> dict[str, int]:
    """The counts of the minutes from `first` up to (not including) `last`, over the cells where `where` holds."""
    total = dict.fromkeys(COUNTED, 0)
    for (minute, cell), counts in sink.minutes.items():
        if first <= minute < last and where(cell):
            for field in COUNTED:
                total[field] += counts[field]
    return total


def rates(counts: dict[str, int]) -> dict[str, float]:
    return {name: counts[top] / counts[bottom] if counts[bottom] else float("nan") for name, (top, bottom) in MEASURES.items()}


def p95_ms(sink: Aggregates, first: str, last: str, timeout_ms: float) -> float:
    """The 95th percentile response time (ms) of the searches of the minutes from `first` up to `last`."""
    histogram = [0] * (TIMEOUT_BIN + 1)
    for (minute, _, bin_), searches in sink.latency.items():
        if first <= minute < last:
            histogram[bin_] += searches
    return histogram_quantiles(histogram, [0.95], timeout_ms)[0]


def drops(control: dict[str, int], faulty: dict[str, int]) -> dict[str, float]:
    """For each measure, by how much it fell: 1 - faulty / control (negative if it rose)."""
    before, after = rates(control), rates(faulty)
    return {name: 1 - after[name] / before[name] for name in MEASURES}


@dataclass(frozen=True)
class Measurement:
    label: str
    basis: str  # where the incident's target drop is measured: "slice" or "overall"
    overall: dict[str, float]  # the drop of each measure across the whole shop
    inside: dict[str, float]  # the drop of each measure inside the faulty slice
    sessions: int  # sessions in the window, whole shop
    sessions_inside: int
    p95_ratio: float  # the 95th percentile response time with the fault, as a multiple of the control's

    @property
    def kpi_drop(self) -> float:
        """The drop the incident's `target_kpi_drop` is compared with: in the slice or across the shop, as its basis says."""
        return (self.inside if self.basis == "slice" else self.overall)["kpi"]

    def stage_drop(self, name: str) -> float:
        return self.overall[name]


class Lab:
    def __init__(
        self, spec: Spec, catalog_path: Path, volume_scale: float = 3.0, seed: int = 5, hours: int = 3, fault_hour: int = 1
    ):
        """`volume_scale` is a multiple of the real crowd: a larger crowd costs little and shrinks what is left of the noise."""
        self.spec, self.catalog_path, self.seed = spec, catalog_path, seed
        self.hours, self.fault_hour = hours, fault_hour
        self.catalog = Catalog(catalog_path)
        self.baseline = bh.build_baseline(spec, self.catalog)
        self.engine = Backfill(spec, self.catalog, self.baseline, [], volume_scale)

    def with_spec(self, spec: Spec, volume_scale: float | None = None) -> "Lab":
        """The same lab for a spec that differs (a candidate calibration), rebuilding what depends on it."""
        scale = volume_scale if volume_scale is not None else self.engine.volume_scale
        return Lab(spec, self.catalog_path, scale, self.seed, self.hours, self.fault_hour)

    def simulate(self, incident: Incident | None = None) -> tuple[Aggregates, datetime]:
        """The aggregates of the hours, with `incident` (if any) injected at the fault hour; and when the run started."""
        with tempfile.TemporaryDirectory(prefix="rca-calibrate-") as folder:
            clock = FakeClock()
            world = World(Path(folder), self.spec, clock, self.catalog_path)
            try:
                start = clock.now()
                sink = Aggregates()
                end = start + timedelta(hours=self.hours)
                operator = Operator.scratch(world, Path(folder)) if incident else None
                at = start + timedelta(hours=self.fault_hour)
                simulate_range(self.engine, world, end, self.seed, sink, operator, incident, at)
                return sink, start
            finally:
                world.close()

    def window(self, incident: Incident, start: datetime) -> tuple[str, str]:
        """From the fault's onset to the last minute whose sessions are complete; or, for a fault that recovers by itself, only
        while it lasts."""
        onset = start + timedelta(hours=self.fault_hour)
        last = start + timedelta(hours=self.hours) - timedelta(minutes=self.spec.shop.time.session_window_minutes)
        if all(f.duration_minutes is not None for f in incident.faults):
            last = min(last, onset + timedelta(minutes=max(f.start_offset_minutes + f.duration_minutes for f in incident.faults)))
        return minute_key(onset), minute_key(last)

    def measure(self, incident: Incident, control: tuple[Aggregates, datetime] | None = None) -> Measurement:
        """Run the incident against the control (made once if the caller does not already have one)."""
        sink, start = self.simulate(incident)
        control_sink = (control or self.simulate())[0]
        first, last = self.window(incident, start)
        inside, timeout = faulty_slice(incident), self.spec.shop.latency.timeout_ms
        return Measurement(
            label=incident.id,
            basis=incident.target_basis,
            overall=drops(sums(control_sink, first, last), sums(sink, first, last)),
            inside=drops(sums(control_sink, first, last, inside), sums(sink, first, last, inside)),
            sessions=sums(sink, first, last)["sess_started"],
            sessions_inside=sums(sink, first, last, inside)["sess_started"],
            p95_ratio=p95_ms(sink, first, last, timeout) / p95_ms(control_sink, first, last, timeout),
        )
