"""What the investigator program owns for step 4: the incident store, the manager and, once there is telemetry, the loop.

With no telemetry yet there is no detector, but the store and the report form still work, so the program starts and says what is
missing instead of failing.
"""

import logging
import sqlite3
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from rca.core.clock import Clock
from rca.core.spec import Spec
from rca.detector import reports
from rca.detector.data import first_minute
from rca.detector.engine import Detector
from rca.detector.incidents import IncidentManager, Outcome
from rca.detector.loop import DetectorLoop
from rca.detector.monitors import build_monitors
from rca.detector.store import Store
from rca.telemetry import reader

log = logging.getLogger("rca.detector.service")


@dataclass
class IncidentService:
    store: Store
    manager: IncidentManager
    clock: Clock
    spec: Spec
    telemetry: sqlite3.Connection | None = None
    detector: Detector | None = None
    loop: DetectorLoop | None = None

    @classmethod
    def open(cls, data_dir: Path, clock: Clock, spec: Spec) -> "IncidentService":
        monitors, cells = build_monitors(spec.thresholds), spec.shop.cells()
        manager = IncidentManager(Store(data_dir / "investigator.db"), cells, monitors)
        service = cls(manager.store, manager, clock, spec)
        telemetry = data_dir / "telemetry.db"
        if not telemetry.exists():
            log.warning("no telemetry at %s: the detector is off until the world program has written some", telemetry)
            return service
        service.telemetry = reader.open_read_only(telemetry, any_thread=True)
        service.detector = Detector(service.telemetry, spec.thresholds, monitors, cells, manager.excluded)
        # Restore the public episode boundary *before* the detector's first 48-hour replay.
        # Otherwise replay can consume a fresh bucket while monitors are still in the prior episode's alarm state.
        if service.telemetry.execute("SELECT 1 FROM sqlite_master WHERE name='operator_episodes'").fetchone():
            latest = service.telemetry.execute(
                "SELECT ts,action FROM operator_episodes ORDER BY id DESC LIMIT 1"
            ).fetchone()
            if latest and latest[1] == "inject":
                service.detector.begin_episode(datetime.fromisoformat(latest[0]))
        service.loop = DetectorLoop(clock, service.detector, manager)
        return service

    def now(self) -> datetime:
        return reader.naive_utc(self.clock.now())

    def data_begin(self) -> datetime | None:
        return None if self.telemetry is None else first_minute(self.telemetry)

    def submit_report(self, raw: dict) -> Outcome:
        """Check the form (a `ReportRefused` says every reason and nothing is created), then group the report."""
        report = reports.check(raw, self.now(), self.data_begin(), self.spec.shop.cells())
        return self.manager.handle_report(report)

    def monitors(self) -> list[dict]:
        """Each monitor with what it can say now: ok, alarm, learning (no alerts yet), suppressed for a data gap, or unknown."""
        if self.detector is None:
            return []
        states = self.detector.view()
        return [
            {
                "name": m.name,
                "slice": m.slice_label,
                "metric": m.metric,
                "status": states[m.name].status,
                "detail": states[m.name].detail,
                "last_bucket": None
                if states[m.name].last_bucket is None
                else states[m.name].last_bucket.isoformat(timespec="minutes"),
            }
            for m in self.manager.monitors.values()
        ]
