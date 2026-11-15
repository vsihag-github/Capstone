"""FakeClock moves only when a test advances it; RealClock reads the system time."""

import asyncio
from datetime import UTC, datetime, timedelta

import pytest

from rca.core.clock import FakeClock, RealClock


def test_real_clock_is_timezone_aware_and_current():
    now = RealClock().now()
    assert now.tzinfo is not None and abs((datetime.now(UTC) - now).total_seconds()) < 5


def test_fake_clock_stands_still_until_advanced():
    clock = FakeClock(datetime(2026, 3, 10, 14, 0, tzinfo=UTC))
    assert clock.now() == clock.now() == datetime(2026, 3, 10, 14, 0, tzinfo=UTC)
    clock.advance(90)
    assert clock.now() == datetime(2026, 3, 10, 14, 1, 30, tzinfo=UTC)


def test_fake_clock_refuses_naive_start_and_going_backwards():
    with pytest.raises(ValueError):
        FakeClock(datetime(2026, 1, 1))
    with pytest.raises(ValueError):
        FakeClock().advance(-1)


async def test_a_sleeper_wakes_only_when_time_reaches_it():
    clock, woke = FakeClock(), []

    async def sleeper():
        await clock.sleep(60)
        woke.append(clock.now())

    task = asyncio.create_task(sleeper())
    await asyncio.sleep(0)
    clock.advance(59)
    await asyncio.sleep(0)
    assert woke == []
    clock.advance(1)
    await task
    assert woke == [clock.now()]


async def test_advance_settled_runs_a_loop_that_sleeps_again():
    clock, ticks = FakeClock(), []

    async def every_minute():
        for _ in range(5):
            await clock.sleep(60)
            ticks.append(clock.now())

    task = asyncio.create_task(every_minute())
    await asyncio.sleep(0)
    await clock.advance_settled(180)
    assert len(ticks) == 3
    assert ticks[0] == clock.now() - timedelta(seconds=120)  # each tick saw its own wake-up time, not the final one
    await clock.advance_settled(120)
    await task
    assert len(ticks) == 5


async def test_a_zero_length_sleep_returns_without_waiting_for_the_test():
    await asyncio.wait_for(FakeClock().sleep(0), timeout=1)
