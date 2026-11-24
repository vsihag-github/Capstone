"""Durably expose waiting incidents to the investigation queue and run them one at a time.

Each queued investigation is run by `rca.agent.runner.collect`: the SYS-R checks, the re-test and, once the re-test has settled,
a validated rule-based report (0 model calls). Demo mode (`RCA_DEMO_MODE`) does not stop this: it only opens the presenter's
inject and reset routes. Set `RCA_COLLECT_INVESTIGATIONS=0` to leave investigations queued.
"""

import asyncio
import logging
from datetime import datetime
from pathlib import Path

from rca.agent import live_report
from rca.agent.runner import collect
from rca.agent.store import InvestigationStore
from rca.core.clock import Clock
from rca.detector.service import IncidentService
from rca.tools import IncidentContext, ToolContext
from rca.ui.report import Report as ScreenReport

LOGGER = logging.getLogger(__name__)
INTERVAL_SECONDS = 30
CORPUS = Path(__file__).resolve().parents[3] / "corpus"


def enqueue_waiting(service: IncidentService, investigations: InvestigationStore) -> list[str]:
    """Mirror detector waiting incidents oldest-first, without overwriting existing work."""
    created = []
    for incident in service.manager.queue():
        investigation_id = f"INV-{incident['id']}"
        if investigations.start(investigation_id, str(incident["id"])):
            created.append(investigation_id)
    return created


def collect_pending(service: IncidentService, investigations: InvestigationStore, data_dir: Path, clock: Clock) -> str | None:
    """Run one oldest queued investigation; a finished one also gets a replay recording for the Replay page."""
    pending = investigations.next_pending()
    if pending is None:
        return None
    incident = service.store.get(int(pending["incident_id"]))
    if incident is None or (incident["state"] == "closed" and pending["state"] != "awaiting_retest"):
        return None  # a queued closed incident was never investigated; do not invent a diagnosis
    alarms = service.store.alarms(incident["id"])
    primary = min(alarms, key=lambda alarm: (alarm["alarm_time"], -alarm["s"], alarm["monitor"]))["monitor"] if alarms else None
    slices = tuple(entry["name"] for entry in incident["slices"] if entry["kind"] == "monitor")
    context = IncidentContext(
        onset=datetime.fromisoformat(incident["estimated_onset"]),
        trigger_bucket=datetime.fromisoformat(incident["trigger_bucket"]) if incident["trigger_bucket"] else None,
        slices=((primary,) + tuple(name for name in slices if name != primary)) if primary else slices,
        started=datetime.fromisoformat(incident["opened_at"]),
    )
    tool_context = ToolContext.open(data_dir, service.spec, clock.now(), context, excluded=service.manager.excluded)
    try:
        collect(pending["id"], str(incident["id"]), tool_context, investigations, CORPUS)
    finally:
        tool_context.telemetry.close()
    report = investigations.report_for(pending["id"])
    if report is not None:
        live_report.write_replay(data_dir / "replays", pending["id"], ScreenReport.model_validate(report))
    return pending["id"]


async def watch_queue(
    service: IncidentService, investigations: InvestigationStore, clock: Clock, data_dir: Path, *, collect_enabled: bool = True
) -> None:
    """Pick up existing incidents; run the read-only investigation sequentially outside the event loop."""
    investigations.interrupt_running()
    while True:
        try:
            enqueue_waiting(service, investigations)
            if collect_enabled:
                await asyncio.to_thread(collect_pending, service, investigations, data_dir, clock)
        except Exception:
            LOGGER.exception("investigation collection failed; checkpoint retained for restart")
        await clock.sleep(INTERVAL_SECONDS)
