"""FakeClock moves only when a test advances it; RealClock reads the system time."""

import asyncio
from datetime import UTC, datetime, timedelta

import pytest

from rca.core.clock import FakeClock, RealClock, within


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


# ---- within: a timeout that follows the injected clock -------------------------------------------------------------------
async def settle():
    """Let every task started so far run up to its first wait, so its sleep is registered with the fake clock."""
    for _ in range(5):
        await asyncio.sleep(0)


async def _slow(clock, seconds, seen):
    try:
        await clock.sleep(seconds)
        return "done"
    except asyncio.CancelledError:
        seen.append("cancelled")
        raise


async def test_within_returns_the_result_if_the_work_is_fast_enough():
    clock = FakeClock()
    task = asyncio.ensure_future(within(clock, _slow(clock, 1, []), 2))
    await settle()
    await clock.advance_settled(1)
    assert await task == "done"


async def test_within_times_out_on_the_fake_clock_without_waiting_for_real_and_cancels_the_work():
    clock, seen = FakeClock(), []
    task = asyncio.ensure_future(within(clock, _slow(clock, 5, seen), 2))
    await settle()
    await clock.advance_settled(2)
    with pytest.raises(TimeoutError):
        await task
    assert seen == ["cancelled"]  # the slow work was told, not left running


async def test_within_passes_the_works_own_error_through():
    async def broken():
        raise ValueError("no")

    with pytest.raises(ValueError, match="no"):
        await within(FakeClock(), broken(), 2)


async def test_cancelling_the_waiter_cancels_the_work_too():
    clock, seen = FakeClock(), []
    waiter = asyncio.ensure_future(within(clock, _slow(clock, 5, seen), 9))
    await settle()
    waiter.cancel()
    with pytest.raises(asyncio.CancelledError):
        await waiter
    await asyncio.sleep(0)
    assert seen == ["cancelled"]
