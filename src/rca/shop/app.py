"""The world program: the shop, its admin and operator APIs, and (from step 3) the shoppers and the telemetry writer.

It starts even with no catalog: the home page then says what to run, and the admin and operator routes answer 503.
"""

import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from rca.core.clock import RealClock
from rca.core.config import get_settings
from rca.core.spec import load_spec
from rca.core.web import create_program_app
from rca.shop import admin, operator_api, storefront
from rca.shop.events import EventSink
from rca.shop.operator import Operator
from rca.shop.world import World
from rca.truth.store import TruthStore

log = logging.getLogger("rca.shop.app")
TICK_SECONDS = 1.0  # how often delayed faults, recoveries and artifacts are checked


async def _tick_forever(operator: Operator, clock) -> None:
    while True:
        await clock.sleep(TICK_SECONDS)
        try:
            operator.tick()
        except Exception:  # a failed tick must not stop the next one
            log.exception("operator tick failed")


@asynccontextmanager
async def run(app: FastAPI):
    settings, clock = get_settings(), RealClock()
    app.state.world = app.state.operator = app.state.storefront = None
    catalog = settings.data_dir / "catalog.db"
    if not catalog.exists():
        log.warning("no catalog at %s: run `rca build-catalog`", catalog)
        yield
        return
    world = World(settings.data_dir, load_spec(), clock, catalog)
    truth = TruthStore(settings.data_dir / "truth.db")
    app.state.world, app.state.operator = world, Operator(world, truth)
    app.state.storefront = storefront.Storefront(world, EventSink(clock, world.spec.shop.time.bucket_minutes))
    ticker = asyncio.create_task(_tick_forever(app.state.operator, clock))
    try:
        yield
    finally:
        ticker.cancel()
        world.close()
        truth.close()


def _banner() -> str | None:
    if (get_settings().data_dir / "catalog.db").exists():
        return None
    return "There is no catalog yet. Run `rca build-catalog`, then start again."


app = create_program_app(
    "world",
    "The world",
    "The synthetic shop and its shoppers. The shop, the shopper simulator, the admin API and the sealed truth live here.",
    banner=_banner,
    run=run,
)
app.include_router(admin.router)
app.include_router(operator_api.router)
app.include_router(storefront.router)
app.mount("/store-static", StaticFiles(directory=Path(__file__).parent / "static"), name="store-static")
