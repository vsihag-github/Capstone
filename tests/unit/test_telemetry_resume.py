"""After a host pause, the writer reports the data gap without inventing shopper events."""

import asyncio
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import Mock

from rca.core.clock import FakeClock
from rca.shop.app import _flush_forever


def test_writer_warns_after_host_sleep_and_still_flushes(caplog):
    async def scenario():
        clock = FakeClock(datetime(2026, 1, 1, tzinfo=UTC))
        recorder = SimpleNamespace(flush=Mock(return_value=[]))
        front = SimpleNamespace(shopping=SimpleNamespace(forget=Mock()))
        task = asyncio.create_task(_flush_forever(recorder, front, clock, 5))
        try:
            await asyncio.sleep(0)  # let the writer register its first sleep
            await clock.advance_settled(5)
            assert recorder.flush.call_count == 1
            assert "telemetry writer paused" not in caplog.text
            await clock.advance_settled(90, settle_turns=0)
            await asyncio.sleep(0)
            assert recorder.flush.call_count == 2
            assert "telemetry writer paused for 90 seconds" in caplog.text
            assert "missing shopper minutes cannot be reconstructed" in caplog.text
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    asyncio.run(scenario())
