"""Durably expose waiting incidents to the investigation queue.

No executor is wired yet. A queued record means *waiting for implementation*, not
that evidence has been collected or that a cause was established.
"""

import logging

from rca.agent.store import InvestigationStore
from rca.core.clock import Clock
from rca.detector.service import IncidentService

LOGGER = logging.getLogger(__name__)
INTERVAL_SECONDS = 30


def enqueue_waiting(service: IncidentService, investigations: InvestigationStore) -> list[str]:
    """Mirror detector waiting incidents oldest-first, without overwriting existing work."""
    created = []
    for incident in service.manager.queue():
        investigation_id = f"INV-{incident['id']}"
        if investigations.start(investigation_id, str(incident["id"])):
            created.append(investigation_id)
    return created


async def watch_queue(service: IncidentService, investigations: InvestigationStore, clock: Clock) -> None:
    """Pick up existing incidents on startup and newly detected ones while running."""
    while True:
        try:
            enqueue_waiting(service, investigations)
        except Exception:
            LOGGER.exception("investigation queue handoff failed")
        await clock.sleep(INTERVAL_SECONDS)
