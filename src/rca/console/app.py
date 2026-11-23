"""The investigator program: detector, agent, tools, retrieval, model gateway and the web console.

Step 0 gave it a home page, /healthz, and the "no AI explanation available" banner (decision D9 P1). Step 4 adds the detector
loop, the incident store and its API. Later steps add the rest.
"""

import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI

from rca.agent.queue import watch_queue
from rca.agent.store import InvestigationStore
from rca.console import incident_api, investigations, plans
from rca.core.clock import RealClock
from rca.core.config import get_settings
from rca.core.spec import load_spec
from rca.core.web import create_program_app
from rca.detector.service import IncidentService


def _no_model_banner() -> str | None:
    settings = get_settings()
    if settings.llm_configured:
        return None
    missing = " and ".join(settings.missing_llm_variables())
    return f"No AI explanation available: {missing} not set. Evidence labels are still shown."


@asynccontextmanager
async def run(app: FastAPI):
    settings = get_settings()
    clock = RealClock()
    investigations_store = app.state.investigations = InvestigationStore(get_settings().data_dir / "investigator.db", clock)
    service = app.state.incidents = IncidentService.open(get_settings().data_dir, clock, load_spec())
    task = asyncio.create_task(service.loop.run()) if service.loop else None
    queue_task = asyncio.create_task(
        watch_queue(service, investigations_store, clock, settings.data_dir, collect_enabled=settings.collect_investigations)
    )
    try:
        yield
    finally:
        queue_task.cancel()
        if task:
            task.cancel()
        await asyncio.gather(*(t for t in (task, queue_task) if t), return_exceptions=True)


app = create_program_app(
    "investigator",
    "The investigator",
    "Watches the shop, finds drops in search-to-order conversion, and explains them with cited evidence.",
    banner=_no_model_banner,
    run=run,
)
app.state.incidents = None  # until the program has started
app.state.investigations = None
app.include_router(incident_api.router)
app.include_router(investigations.router)
app.include_router(plans.router)
