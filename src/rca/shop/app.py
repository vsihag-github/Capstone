"""The world program: the shop, its admin and operator APIs, and (from step 3) the shoppers and the telemetry writer.

It starts even with no catalog: the home page then says what to run, and the admin and operator routes answer 503.
"""

import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from rca.backfill import history_days
from rca.core.clock import RealClock
from rca.core.config import get_settings
from rca.core.spec import load_spec
from rca.core.web import create_program_app
from rca.shop import admin, metrics, operator_api, shopper_api, storefront
from rca.shop.events import EventSink
from rca.shop.operator import Operator
from rca.shop.recorder import Recorder
from rca.shop.world import World
from rca.simulator import behaviour
from rca.simulator.live import LiveSimulator
from rca.truth.store import TruthStore

log = logging.getLogger("rca.shop.app")
TICK_SECONDS = 1.0  # how often delayed faults, recoveries and artifacts are checked
GAP_WARNING_SECONDS = 60.0  # a delayed flush after sleep/stall is not continuous telemetry
SIMULATOR_START_DELAY = 1.0  # the shoppers call this very program, so let it start listening first


async def _tick_forever(operator: Operator, clock) -> None:
    while True:
        await clock.sleep(TICK_SECONDS)
        try:
            operator.tick()
        except Exception:  # a failed tick must not stop the next one
            log.exception("operator tick failed")


async def _flush_forever(recorder: Recorder, front: storefront.Storefront, clock, seconds: float) -> None:
    previous = clock.now()
    while True:
        await clock.sleep(seconds)
        now = clock.now()
        elapsed = (now - previous).total_seconds()
        if elapsed > max(GAP_WARNING_SECONDS, seconds * 3):
            log.warning(
                "telemetry writer paused for %.0f seconds (host sleep or process stall); "
                "missing shopper minutes cannot be reconstructed; detector suppresses data gaps",
                elapsed,
            )
        previous = now
        try:
            front.shopping.forget(recorder.flush())
        except Exception:  # a failed write must not stop the next one
            log.exception("telemetry flush failed")


async def _start_shoppers(simulator: LiveSimulator, clock) -> None:
    await clock.sleep(SIMULATOR_START_DELAY)
    await simulator.run()


@asynccontextmanager
async def run(app: FastAPI):
    settings, clock = get_settings(), RealClock()
    app.state.world = app.state.operator = app.state.storefront = app.state.simulator = None
    catalog = settings.data_dir / "catalog.db"
    if not catalog.exists():
        log.warning("no catalog at %s: run `rca build-catalog`", catalog)
        yield
        return
    world = World(settings.data_dir, load_spec(), clock, catalog)
    held, needed = history_days(settings.data_dir), world.spec.shop.time.history_days
    if held < needed - 1 / 24:  # the detector needs a week of normal days to learn from
        log.warning(
            "telemetry.db holds %.1f of %d days of history: run `rca backfill` (or `rca start --backfill-if-needed`)",
            held,
            needed,
        )
    truth = TruthStore(settings.data_dir / "truth.db")
    app.state.world, app.state.operator = world, Operator(world, truth)
    baseline = behaviour.build_baseline(world.spec, world.catalog)
    recorder = Recorder(world, behaviour.tracked_items(world.spec, world.catalog, baseline), clock)
    front = app.state.storefront = storefront.Storefront(world, EventSink(clock, world.spec.shop.time.bucket_minutes), recorder)
    tasks = [
        asyncio.create_task(_tick_forever(app.state.operator, clock)),
        asyncio.create_task(_flush_forever(recorder, front, clock, world.spec.shop.telemetry.flush_seconds)),
    ]
    client = None
    if settings.simulator:
        timeout = world.spec.shop.latency.timeout_ms / 1000 + 1  # the shop gives up on a search first and says so
        client = httpx.AsyncClient(base_url=f"http://127.0.0.1:{settings.world_port}", timeout=timeout, trust_env=False)
        simulator = app.state.simulator = LiveSimulator(world, baseline, client, clock)
        tasks.append(asyncio.create_task(_start_shoppers(simulator, clock)))
    try:
        yield
    finally:
        for task in tasks:
            task.cancel()
        if app.state.simulator:
            await app.state.simulator.stop()
        if client:
            await client.aclose()
        recorder.flush()  # whatever the last seconds counted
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
app.include_router(metrics.router)
app.include_router(shopper_api.router)
app.mount("/store-static", StaticFiles(directory=Path(__file__).parent / "static"), name="store-static")
