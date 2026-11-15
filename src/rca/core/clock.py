"""The only place that reads the system clock (plan step 0). Everything that cares about time takes a Clock.

`FakeClock` moves only when a test advances it, so tests never wait and never depend on the real time.
A meta test scans the source and fails if anything else calls the system clock.
"""

import asyncio
from abc import ABC, abstractmethod
from collections.abc import Awaitable
from datetime import UTC, datetime, timedelta


class Clock(ABC):
    @abstractmethod
    def now(self) -> datetime:
        """The current time, timezone-aware, in UTC."""

    @abstractmethod
    async def sleep(self, seconds: float) -> None:
        """Wait for this many seconds of this clock's time."""


class RealClock(Clock):
    def now(self) -> datetime:
        return datetime.now(UTC)

    async def sleep(self, seconds: float) -> None:
        await asyncio.sleep(max(seconds, 0))


class FakeClock(Clock):
    def __init__(self, start: datetime | None = None) -> None:
        self._now = start or datetime(2026, 1, 1, tzinfo=UTC)
        if self._now.tzinfo is None:
            raise ValueError("FakeClock needs a timezone-aware start time")
        self._waiters: list[tuple[datetime, asyncio.Future[None]]] = []

    def now(self) -> datetime:
        return self._now

    async def sleep(self, seconds: float) -> None:
        if seconds <= 0:
            await asyncio.sleep(0)  # give other tasks a turn, as a real zero-length sleep would
            return
        waiter: asyncio.Future[None] = asyncio.get_running_loop().create_future()
        self._waiters.append((self._now + timedelta(seconds=seconds), waiter))
        await waiter

    def advance(self, seconds: float) -> None:
        """Move time forward and release every sleeper now due. Woken tasks run when the loop next gets control."""
        if seconds < 0:
            raise ValueError("a clock cannot go backwards")
        self._now += timedelta(seconds=seconds)
        self._release_due()

    async def advance_settled(self, seconds: float, settle_turns: int = 10) -> None:
        """Advance stepwise to each wake-up time, letting woken tasks run (and sleep again) before time moves on."""
        target = self._now + timedelta(seconds=seconds)
        while True:
            due = sorted(wake for wake, fut in self._waiters if not fut.done() and wake <= target)
            step_to = due[0] if due else target
            self._now = max(self._now, step_to)
            self._release_due()
            for _ in range(settle_turns):
                await asyncio.sleep(0)
            if step_to >= target and not due:
                return

    def _release_due(self) -> None:
        still_waiting = []
        for wake, fut in sorted(self._waiters, key=lambda pair: pair[0]):
            if fut.done():
                continue
            if wake <= self._now:
                fut.set_result(None)
            else:
                still_waiting.append((wake, fut))
        self._waiters = still_waiting


async def within[T](clock: Clock, work: Awaitable[T], seconds: float) -> T:
    """Wait for `work`, but at most `seconds` of THIS clock's time; raises TimeoutError and cancels the work if it is slower.

    `asyncio.wait_for` counts real seconds, which would make a test with a FakeClock wait for real."""
    task, timer = asyncio.ensure_future(work), asyncio.ensure_future(clock.sleep(seconds))
    try:
        await asyncio.wait({task, timer}, return_when=asyncio.FIRST_COMPLETED)
    except asyncio.CancelledError:
        task.cancel()
        timer.cancel()
        raise
    if task.done():
        timer.cancel()
        return task.result()
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)  # let the work see its cancellation before we report the timeout
    raise TimeoutError
