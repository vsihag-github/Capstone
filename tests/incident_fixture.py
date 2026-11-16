"""Helpers for the incident tests: alarms made by hand (no telemetry needed) and a manager on a throwaway store."""

import shutil
from datetime import UTC, datetime, timedelta
from pathlib import Path

from fastapi.testclient import TestClient

from rca.console.app import app
from rca.core.clock import FakeClock
from rca.core.spec import load_spec
from rca.detector.cusum import Alarm
from rca.detector.engine import Detection, Detector, MonitorState
from rca.detector.incidents import IncidentManager
from rca.detector.loop import DetectorLoop
from rca.detector.monitors import build_monitors
from rca.detector.service import IncidentService
from rca.detector.store import Store
from rca.telemetry.reader import open_read_only

SPEC = load_spec()
MONITORS = build_monitors(SPEC.thresholds)
CELLS = SPEC.shop.cells()
T0 = datetime(2026, 1, 8, 12, 0)  # the moment the first bucket of every scenario begins


def at(minutes: float) -> datetime:
    return T0 + timedelta(minutes=minutes)


def make_manager(folder: Path) -> IncidentManager:
    return IncidentManager(Store(folder / "investigator.db"), CELLS, MONITORS)


def make_loop(telemetry: Path, folder: Path, start: datetime) -> DetectorLoop:
    """A loop on a fake clock (aware, from `start`) over `telemetry` and the incident store in `folder`.
    A second call on the same folder is a restart: new detector, new manager, the same files."""
    manager = make_manager(folder)
    detector = Detector(open_read_only(telemetry), SPEC.thresholds, MONITORS, CELLS, manager.excluded)
    return DetectorLoop(FakeClock(start), detector, manager)


NOW = datetime(
    2026, 1, 8, 12, 20, tzinfo=UTC
)  # ten minutes after an alarm at 12:00 became final; the synthetic data run on to the 9th


def open_service(folder: Path, telemetry: Path | None = None, now: datetime = NOW) -> IncidentService:
    """The program's incident service over a data folder (with a copy of `telemetry` in it, if given) on a fake clock at `now`,
    installed in the investigator app. The conftest puts the app back after the test."""
    data = folder / "data"
    data.mkdir(parents=True, exist_ok=True)
    if telemetry is not None:
        shutil.copy(telemetry, data / "telemetry.db")
    service = IncidentService.open(data, FakeClock(now), SPEC)
    app.state.incidents = service
    return service


def serve(manager: IncidentManager, now: datetime = NOW) -> tuple[TestClient, IncidentService]:
    """The investigator's API over a manager that a test already has (for example a detector loop's), on a fake clock at `now`."""
    service = IncidentService(manager.store, manager, FakeClock(now), SPEC)
    app.state.incidents = service
    return TestClient(app), service


def alarm(monitor: str, minutes: float = 0, onset: float | None = None, s: float = 6.0) -> Detection:
    """An alarm on `monitor` whose trigger bucket began `minutes` after T0; it is final (and so alerts) ten minutes later."""
    start = at(minutes)
    return Detection(monitor, start, start + timedelta(minutes=10), Alarm(start, s, at(minutes if onset is None else onset)))


def states(in_alarm: tuple[str, ...] = (), cleared: dict[str, float] | None = None) -> dict[str, MonitorState]:
    """The monitors' states as the detector would show them: those named are in alarm, `cleared` came out at those minutes."""
    shown = {monitor.name: MonitorState() for monitor in MONITORS}
    for name in in_alarm:
        shown[name].cusum.in_alarm = True
    for name, minutes in (cleared or {}).items():
        shown[name].cleared_at = at(minutes)
    return shown
