"""The 14 monitors (plan step 4, amendment A1): twelve on the KPI (the whole shop, eleven slices) and two on the checkout stages.

A monitor is data, not code: which cells it covers and which two counts make its rate. A KPI monitor's rate is carts per session
(session-attributed, final five minutes after its bucket closes); a stage monitor's is events over events (final at the
bucket's end).
"""

from dataclasses import dataclass

import numpy as np

from rca.core.constants import MONITORS, STAGE_MONITORS
from rca.core.spec.thresholds import Thresholds
from rca.telemetry.schema import CELL_KEYS

# the prefix a monitor name uses for a dimension -> the column of minute_agg (the position in a cell tuple follows CELL_KEYS)
COLUMN_OF = {"query": "qtype", "category": "category", "device": "device"}

STAGE_FIELDS = {  # monitor -> (metric, what is counted, out of what)
    "stage:checkout_start": ("checkout_start", "ev_checkout_starts", "ev_carts"),
    "stage:checkout_completion": ("checkout_completion", "ev_orders", "ev_checkout_starts"),
}


@dataclass(frozen=True)
class Monitor:
    name: str
    metric: str  # "kpi", "checkout_start" or "checkout_completion": what an incident records as the metric that fell
    where: tuple[tuple[str, str], ...]  # (minute_agg column, value) pairs a cell must match; empty means every cell
    numerator: str
    denominator: str
    session_attributed: bool
    target_drop: float  # the relative drop its k is tuned to catch

    def mask(self, cells: list[tuple[str, str, str]]) -> np.ndarray:
        """Which of the cells (query type, category, device) this monitor covers."""
        wanted = [(CELL_KEYS.index(column), value) for column, value in self.where]
        return np.array([all(cell[i] == value for i, value in wanted) for cell in cells])

    @property
    def is_stage(self) -> bool:
        return self.name in STAGE_MONITORS

    @property
    def slice_label(self) -> str:
        """What the screen calls the monitor's population: "the whole shop", "category apparel" ..."""
        return "the whole shop" if not self.where else self.name.replace(":", " ")


def build_monitors(thresholds: Thresholds) -> list[Monitor]:
    detector = thresholds.detector
    monitors = []
    for name in MONITORS:
        if name in STAGE_FIELDS:
            metric, numerator, denominator = STAGE_FIELDS[name]
            monitors.append(Monitor(name, metric, (), numerator, denominator, False, detector.stage_monitor_relative_threshold))
            continue
        where = () if name == "all" else ((COLUMN_OF[name.split(":")[0]], name.split(":")[1]),)
        monitors.append(Monitor(name, "kpi", where, "sess_atc", "sess_started", True, detector.target_detect_relative_drop))
    return monitors
