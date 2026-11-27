"""Offline detector smoke test: real scoring, synthetic data, fake clock, isolated DBs.

Run from the repository root: uv run python tools/fast_alarm.py
This is NOT a live incident, confirmed cause, or remediation test.
"""

import json
import sys
from datetime import UTC, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

# This developer-only command intentionally reuses the deterministic synthetic telemetry fixtures.
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))

from incident_fixture import SPEC, make_loop  # noqa: E402
from rca.agent.queue import enqueue_waiting  # noqa: E402
from rca.agent.store import InvestigationStore  # noqa: E402
from rca.core.clock import FakeClock  # noqa: E402
from rca.detector.service import IncidentService  # noqa: E402
from rca.telemetry.changelog import TelemetryDb  # noqa: E402
from telemetry_fixture import START, Fault, insert, make_history, rows  # noqa: E402

FAULT_AT = START + timedelta(days=7, hours=12)
DEFAULT_FAULT = Fault(start=FAULT_AT, cart=0.5)


def run(folder: Path, fault: Fault | None = DEFAULT_FAULT, *, cause_backed: bool = False) -> dict:
    """Return the first real alarm and its queued investigation; write only inside `folder`."""
    folder.mkdir(parents=True, exist_ok=True)
    telemetry = make_history(folder / "telemetry.db", SPEC, days=7, seed=11)
    insert(telemetry, rows(SPEC, FAULT_AT - timedelta(hours=1), 90, 12, fault=fault))
    if cause_backed:
        if fault != DEFAULT_FAULT:
            raise ValueError("synthetic price change only matches the default all-cell cart fault")
        published = TelemetryDb(telemetry, FakeClock(FAULT_AT.replace(tzinfo=UTC)))
        try:
            published.record_episode("inject")  # public boundary lets the detector re-arm on replay
            published.publish_change("price_list", "all", "baseline", "higher", "offline fixture",
                                     "Synthetic shop-wide price rise; not an operator injection", ts=FAULT_AT.replace(tzinfo=UTC))
        finally:
            published.close()
    start = FAULT_AT.replace(tzinfo=UTC)
    loop = make_loop(telemetry, folder, start + timedelta(minutes=9))
    loop.detector.begin_episode(start)
    for minutes in range(9, 31):
        loop.clock.advance((start + timedelta(minutes=minutes) - loop.clock.now()).total_seconds())
        loop.tick()
        alarms = [incident for incident in loop.manager.store.incidents() if incident["trigger_bucket"] is not None]
        if alarms:
            first = alarms[0]
            service = IncidentService(loop.manager.store, loop.manager, loop.clock, SPEC, loop.detector.db, loop.detector, loop)
            queue = InvestigationStore(folder / "investigator.db", loop.clock)
            queued = enqueue_waiting(service, queue)
            return {"synthetic_only": True, "incident_id": first["id"], "alarm_time": first["alert_time"],
                    "trigger_bucket": first["trigger_bucket"], "monitors": [a["monitor"] for a in
                    loop.manager.store.alarms(first["id"])], "investigations_queued": queued,
                    "elapsed_fake_minutes": minutes, "report": "not run; no cause inferred"}
    raise RuntimeError("No alarm from the synthetic fault within 30 simulated minutes; detector settings need inspection")


def main() -> None:
    with TemporaryDirectory(prefix="rca-fast-alarm-") as temp:
        print(json.dumps(run(Path(temp)), indent=2))


if __name__ == "__main__":
    main()
