"""The live simulator (plan step 3): the crowd arrives, shops through the shop's own routes, and the telemetry follows.

Everything runs on a fake clock against the shop in-process, so a simulated hour takes a second or two. The long-run numbers
(a day of KPI, the parity with the backfill) are checked elsewhere; here: the behaviour of the crowd and its switches.
"""

import asyncio
from types import SimpleNamespace

import httpx
import pytest
from fastapi import FastAPI

from rca.core.spec import load_spec
from rca.shop import shopper_api
from rca.shop.events import EventSink
from rca.shop.recorder import Recorder
from rca.shop.shopping import Shopping
from rca.shop.world import PROMO_CODE
from rca.simulator import behaviour
from rca.simulator.live import LiveSimulator, hour_of_day

SCALE = 0.1  # a tenth of the crowd


@pytest.fixture
async def crowd(world, fake_clock):
    spec = load_spec()
    baseline = behaviour.build_baseline(spec, world.catalog)
    recorder = Recorder(world, behaviour.tracked_items(spec, world.catalog, baseline))
    shopping = Shopping(world, EventSink(fake_clock, 5), recorder)
    app = FastAPI()
    app.include_router(shopper_api.router)
    app.state.storefront = SimpleNamespace(shopping=shopping)
    client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://shop", timeout=3)
    simulator = LiveSimulator(world, baseline, client, fake_clock, world.rng("test-crowd"), rate_scale=SCALE)
    runner = asyncio.ensure_future(simulator.run())
    yield SimpleNamespace(sim=simulator, recorder=recorder, clock=fake_clock, world=world, shopping=shopping)
    runner.cancel()
    await simulator.stop()
    await client.aclose()


async def run_for(crowd, minutes):
    for _ in range(minutes):
        await crowd.clock.advance_settled(60, settle_turns=30)


def total(crowd, field):
    return sum(counts[field] for counts in crowd.recorder.aggregates.minutes.values())


def expected_sessions(crowd, minutes):
    """The arrivals the rhythm gives: the base rate x the traffic multiplier of each second (the world starts at midnight UTC)."""
    spec = load_spec()
    base = spec.shop.scale.sessions_per_hour / 3600 * SCALE
    start = crowd.clock.now()
    return sum(base * spec.shop.rhythm.traffic_multiplier(hour_of_day(start) + s / 3600) for s in range(0, minutes * 60, 10)) * 10


def test_the_hour_of_day_is_a_fraction_of_a_day(fake_clock):
    assert hour_of_day(fake_clock.now()) == 0.0
    fake_clock.advance(90 * 60 + 36)
    assert hour_of_day(fake_clock.now()) == pytest.approx(1.51)


async def test_shoppers_arrive_at_the_rate_the_daily_rhythm_gives(crowd):
    await run_for(crowd, 20)
    wanted = expected_sessions(crowd, 20)
    assert crowd.sim.started == pytest.approx(wanted, rel=0.12)  # a Poisson count: about 3% spread, so 12% is four sigmas
    assert total(crowd, "sess_started") == crowd.sim.started


async def test_the_funnel_only_narrows_as_the_shopper_goes_on(crowd):
    await run_for(crowd, 30)
    assert total(crowd, "sess_started") >= total(crowd, "sess_click") >= total(crowd, "sess_atc") > 0
    assert total(crowd, "ev_searches") >= total(crowd, "sess_started")
    assert total(crowd, "ev_carts") >= total(crowd, "ev_checkout_starts") >= total(crowd, "ev_orders") > 0
    assert total(crowd, "ev_clicks") >= total(crowd, "sess_click")


async def test_a_shopper_clicks_roughly_as_often_as_the_specification_says(crowd):
    await run_for(crowd, 60)
    share = total(crowd, "sess_click") / total(crowd, "sess_started")
    assert share == pytest.approx(load_spec().shop.scale.click_share, abs=0.04)  # about 1,900 sessions: a 1 point spread


async def test_pausing_stops_new_shoppers_and_resuming_brings_them_back(crowd):
    await run_for(crowd, 5)
    crowd.sim.paused = True
    await run_for(crowd, 1)  # those under way finish
    paused_at = crowd.sim.started
    await run_for(crowd, 5)
    assert crowd.sim.started == paused_at
    crowd.sim.paused = False
    await run_for(crowd, 5)
    assert crowd.sim.started > paused_at


async def test_stop_cancels_the_shoppers_under_way(crowd):
    await run_for(crowd, 3)
    assert crowd.sim.active > 0
    await crowd.sim.stop()
    assert crowd.sim.active == 0


async def test_one_broken_shopper_does_not_stop_the_crowd(crowd, monkeypatch, caplog):
    real = crowd.sim.shopper
    calls = []

    async def sometimes_broken(session_id):
        calls.append(session_id)
        if len(calls) == 3:
            raise RuntimeError("a bug in one shopper")
        await real(session_id)

    monkeypatch.setattr(crowd.sim, "shopper", sometimes_broken)
    await run_for(crowd, 5)
    assert crowd.sim.started > 10 and total(crowd, "sess_started") >= crowd.sim.started - 3
    assert "a simulated shopper failed" in caplog.text


async def test_a_shopper_that_loses_contact_with_the_shop_is_a_warning_not_an_error(crowd, monkeypatch, caplog):
    """When the shop is stopped, requests in flight are cut off: that must not look like a bug in the log."""

    async def cut_off(session_id):
        raise httpx.RemoteProtocolError("Server disconnected without sending a response.")

    monkeypatch.setattr(crowd.sim, "shopper", cut_off)
    await run_for(crowd, 1)
    assert "lost contact with the shop" in caplog.text
    assert not [r for r in caplog.records if r.levelname == "ERROR"]


async def test_a_failing_payment_route_stops_orders_and_shows_as_payment_failures(crowd):
    crowd.world.payment_set_failure(crowd.world.active_route, 1.0)
    await run_for(crowd, 45)
    assert total(crowd, "ev_checkout_starts") > 5
    assert total(crowd, "ev_orders") == 0 and total(crowd, "ev_payment_failures") > 0


async def test_an_ended_promo_code_that_everyone_uses_shows_as_errors_and_lost_orders(crowd):
    crowd.world.promo_code_set_shares(PROMO_CODE, order_share=1.0, leave_share=1.0)
    crowd.world.promo_code_set_end(PROMO_CODE, crowd.clock.now())
    await run_for(crowd, 45)
    assert total(crowd, "ev_promo_code_errors") > 5
    assert total(crowd, "ev_orders") == 0  # everyone met the error and left


async def test_a_campaign_changes_who_the_shoppers_are(crowd):
    mix = load_spec().shop.campaign_mix(tail_share=0.9, android_share=0.9)
    crowd.world.campaign_start(mix, "marketing", "a big campaign")
    await run_for(crowd, 20)
    by = lambda index: [  # noqa: E731
        sum(c["sess_started"] for (m, cell), c in crowd.recorder.aggregates.minutes.items() if cell[index] == value)
        for value in ("tail", "android")
    ]
    tail, android = by(0)[0], by(2)[1]
    assert tail / total(crowd, "sess_started") == pytest.approx(0.9, abs=0.05)
    assert android / total(crowd, "sess_started") == pytest.approx(0.9, abs=0.05)


async def test_a_broken_app_on_one_device_stops_that_devices_carts_but_not_its_clicks(crowd):
    crowd.world.device_factor_set("android", cart_factor=0.0)
    await run_for(crowd, 40)
    agg = crowd.recorder.aggregates.minutes
    carts = {d: sum(c["sess_atc"] for (m, cell), c in agg.items() if cell[2] == d) for d in ("web", "ios", "android")}
    clicks = {d: sum(c["sess_click"] for (m, cell), c in agg.items() if cell[2] == d) for d in ("web", "ios", "android")}
    assert carts["android"] == 0 and carts["web"] > 0 and carts["ios"] > 0
    assert clicks["android"] > 0
