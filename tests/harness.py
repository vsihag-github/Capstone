"""Shared setup for tests that run the shoppers in-process: the shop's shopper routes behind an ASGI transport, a recorder, and
a live simulator, all on whatever clock the world has (a fake one, so an hour takes a second or two)."""

import asyncio
from types import SimpleNamespace

import httpx
import numpy as np
from fastapi import FastAPI

from rca.core.spec import load_spec
from rca.shop import shopper_api
from rca.shop.events import EventSink
from rca.shop.recorder import Recorder
from rca.shop.shopping import Shopping
from rca.simulator import behaviour
from rca.simulator.live import LiveSimulator


async def build_crowd(world, clock, scale: float, seed_label: str = "test-crowd"):
    """A running crowd at `scale` of the real one. Stop it with `await stop_crowd(crowd)`."""
    spec = load_spec()
    baseline = behaviour.build_baseline(spec, world.catalog)
    recorder = Recorder(world, behaviour.tracked_items(spec, world.catalog, baseline))
    shopping = Shopping(world, EventSink(clock, 5), recorder)
    app = FastAPI()
    app.include_router(shopper_api.router)
    app.state.storefront = SimpleNamespace(shopping=shopping)
    client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://shop", timeout=3)
    simulator = LiveSimulator(world, baseline, client, clock, world.rng(seed_label), rate_scale=scale)
    runner = asyncio.ensure_future(simulator.run())
    return SimpleNamespace(
        sim=simulator,
        recorder=recorder,
        clock=clock,
        world=world,
        shopping=shopping,
        baseline=baseline,
        client=client,
        runner=runner,
    )


async def run_for(crowd, minutes: int) -> None:
    for _ in range(minutes):
        await crowd.clock.advance_settled(60, settle_turns=30)


async def stop_crowd(crowd) -> None:
    crowd.runner.cancel()
    await crowd.sim.stop()
    await crowd.client.aclose()


def pooled_z(hits_a, n_a, hits_b, n_b):
    """How many pooled standard errors apart two proportions (hits out of n) are."""
    pooled = (hits_a + hits_b) / (n_a + n_b)
    spread = np.sqrt(pooled * (1 - pooled) * (1 / n_a + 1 / n_b))
    return abs(hits_a / n_a - hits_b / n_b) / spread
