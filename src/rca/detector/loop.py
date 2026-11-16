"""The detector loop (plan step 4, section 6): every 30 seconds, new final buckets in and alarms turned into incidents.

`tick` is plain and synchronous, so a test drives it with a fake clock and no waiting; `run` is the loop the investigator starts.
After a restart the first tick replays the last 48 hours (the engine's job); alarms the store already holds are recognised and
ignored, so nothing is repeated, and the incidents, the queue and the events are exactly as they were.
"""

import logging
from datetime import datetime

from rca.core.clock import Clock
from rca.detector.engine import SUPPRESSED, Detector
from rca.detector.incidents import IncidentManager, Outcome
from rca.telemetry import reader

INTERVAL_SECONDS = 30.0
log = logging.getLogger("rca.detector.loop")


class DetectorLoop:
    def __init__(self, clock: Clock, detector: Detector, manager: IncidentManager, interval: float = INTERVAL_SECONDS):
        self.clock, self.detector, self.manager, self.interval = clock, detector, manager, interval
        self._seen_status: dict[str, str] | None = None  # the status of each monitor at the previous tick

    def tick(self) -> list[Outcome]:
        """One pass: new buckets in, alarms to incidents, quiet ones closed, gaps noted. Returns each alarm's outcome."""
        now = self.clock.now()
        outcomes = [self.manager.handle_alarm(d) for d in self.detector.process(now) if d.alarm]
        self._note_data_gaps(reader.naive_utc(now))
        self.manager.close_quiet(reader.naive_utc(now), self.detector.view())
        return outcomes

    def _note_data_gaps(self, now: datetime) -> None:
        """P9: say when a monitor is suppressed for a data gap and when it is trusted again (not for the replay at start-up)."""
        current = {name: state.status for name, state in self.detector.view().items()}
        if self._seen_status is not None:
            for name, status in current.items():
                before = self._seen_status.get(name)
                if status == SUPPRESSED and before != SUPPRESSED:
                    self._event(now, "monitor_suppressed", name)
                elif before == SUPPRESSED and status != SUPPRESSED:
                    self._event(now, "monitor_resumed", name)
        self._seen_status = current

    def _event(self, now: datetime, kind: str, monitor: str) -> None:
        with self.manager.store.connect(write=True) as db:
            self.manager.store.log(db, now, kind, None, monitor=monitor, reason="data gap")

    async def run(self) -> None:
        """Tick forever. A tick that fails is logged and the next one still comes: one bad pass must not stop the watch."""
        while True:
            try:
                self.tick()
            except Exception:
                log.exception("detector tick failed")
            await self.clock.sleep(self.interval)
