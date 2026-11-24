"""The detector engine (plan step 4, sections 1, 2 and 6): every monitor's newly final buckets, in time order, through its CUSUM.

It reads only final buckets (`reader.settling_minutes` is the one definition of final, and every timing here comes from it),
takes the time from the clock it is given,
and holds no incident logic: it says which monitors alarmed or cleared and when. The same final data always gives the same
alarms. After a restart a new engine replays the last 48 hours of buckets and reaches the same state; the incident store
ignores alarms it has already recorded (unique on monitor and bucket), so nothing is repeated.
"""

import sqlite3
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from rca.core.constants import LIMITS
from rca.core.spec.thresholds import Thresholds
from rca.detector.baseline import Baselines, Excluded, Rate
from rca.detector.cusum import Alarm, CusumState, Step, allowance, shortfall_z, solve_h, update
from rca.detector.data import Cell, Table, first_minute, read_table
from rca.detector.monitors import Monitor
from rca.telemetry import reader

REPLAY_HOURS = 48
GAP_RECOVERY_BUCKETS = 2  # two consecutive complete final buckets restore trust after an old gap

# what a monitor tile shows
OK, ALARM, SUPPRESSED, LEARNING, UNKNOWN = "ok", "alarm", "suppressed (data gap)", "learning", "unknown"


@dataclass
class MonitorState:
    cusum: CusumState = field(default_factory=CusumState)
    next_bucket: datetime | None = None  # start of the first bucket not yet processed
    recent_missing: deque[bool] = field(default_factory=lambda: deque(maxlen=12))  # the last hour's buckets
    complete_streak: int = 0  # complete buckets since the most recent missing bucket
    status: str = UNKNOWN
    detail: str = ""  # for example "insufficient data (12 sessions)"
    cleared_at: datetime | None = None  # when it last came out of alarm (the time its bucket became final)
    last_bucket: datetime | None = None  # the last bucket that was used to update the sum


@dataclass(frozen=True)
class Detection:
    """A monitor went into alarm (`alarm` is set) or came out of it (`cleared`), on the bucket starting at `bucket_start`."""

    monitor: str
    bucket_start: datetime
    alert_time: datetime  # when that bucket became final: the earliest the detector could know
    alarm: Alarm | None = None
    cleared: bool = False


class Detector:
    def __init__(
        self,
        telemetry_db: sqlite3.Connection,
        thresholds: Thresholds,
        monitors: list[Monitor],
        cells: list[Cell],
        excluded: Excluded = lambda start, end: False,
    ):
        self.db, self.thresholds, self.monitors, self.cells = telemetry_db, thresholds, monitors, cells
        self.cell_index = {cell: i for i, cell in enumerate(cells)}
        self.baselines = Baselines(telemetry_db, monitors, cells, thresholds.gap_rules.min_minutes_present, excluded)
        self.masks = self.baselines.masks
        self.states = {monitor.name: MonitorState() for monitor in monitors}
        self._first_minute = first_minute(telemetry_db)
        self._episode_boundary: datetime | None = None
        self._episode_applied: dict[str, datetime] = {}

    def begin_episode(self, injected_at: datetime) -> None:
        """Re-arm on the first *full*, final bucket after an operator injection, never on prior telemetry."""
        boundary = reader.floor_to(reader.naive_utc(injected_at), LIMITS.bucket_minutes)
        if reader.naive_utc(injected_at) > boundary:
            boundary += timedelta(minutes=LIMITS.bucket_minutes)
        if self._episode_boundary is None or boundary > self._episode_boundary:
            self._episode_boundary = boundary

    # ------------------------------------------------------------------------------------------------------------- the loop
    def process(self, now: datetime) -> list[Detection]:
        """Take each monitor's newly final buckets in time order; return the alarms and clearings they caused, oldest first."""
        found: list[Detection] = []
        tables: dict[tuple[datetime, datetime], Table] = {}  # monitors that need the same buckets share one read
        for monitor in self.monitors:
            state = self.states[monitor.name]
            last_end = reader.last_final_end(
                now, LIMITS.bucket_minutes, LIMITS.session_window_minutes, monitor.session_attributed
            )
            if state.next_bucket is None:
                state.next_bucket = last_end - timedelta(hours=REPLAY_HOURS)
            if state.next_bucket >= last_end:
                continue
            span = (state.next_bucket, last_end)
            table = tables.get(span) or tables.setdefault(span, read_table(self.db, *span, self.cell_index))
            n, x = table.series(monitor, self.masks[monitor.name])
            missing = table.missing(self.thresholds.gap_rules.min_minutes_present)
            for i in range(table.size):
                found.extend(self._bucket(monitor, state, table.bucket_start(i), int(n[i]), int(x[i]), bool(missing[i])))
            state.next_bucket = last_end
        return sorted(found, key=lambda d: (d.alert_time, d.monitor))

    def _bucket(self, monitor: Monitor, state: MonitorState, start: datetime, n: int, x: int, missing: bool) -> list[Detection]:
        boundary = self._episode_boundary
        if boundary is not None and start >= boundary and self._episode_applied.get(monitor.name) != boundary:
            state.cusum = CusumState()
            state.cleared_at = None
            state.recent_missing.clear()
            state.complete_streak = 0
            self._episode_applied[monitor.name] = boundary
        end = start + timedelta(minutes=LIMITS.bucket_minutes)
        alert_time = reader.final_at(end, LIMITS.session_window_minutes, monitor.session_attributed)
        state.recent_missing.append(missing)
        if missing:
            state.complete_streak = 0
        # The hour-long gap rule protects against intermittent loss; only consecutive usable buckets
        # restore trust sooner after host sleep/restart. Old missing buckets remain missing in storage.
        gap_excess = sum(state.recent_missing) / state.recent_missing.maxlen > self.thresholds.gap_rules.suppress_share
        if self._first_minute is None or start - self._first_minute < timedelta(days=LIMITS.history_days):
            state.status, state.detail = LEARNING, "learning, no alerts yet"
            return []
        # A missing bucket is unknown, never zero: the sum is not touched. Once a fifth of the hour is gone, suppressed.
        if missing:
            self._settle(state, SUPPRESSED if gap_excess else UNKNOWN, "missing data")
            return []
        if n < self.thresholds.stages.min_monitor_count:
            state.complete_streak = 0
            self._settle(state, UNKNOWN, f"insufficient data ({n} {'sessions' if monitor.session_attributed else 'events'})")
            return []
        rate = self.baselines.rates_at(start)[monitor.name]
        if rate is None:
            state.complete_streak = 0
            self._settle(state, UNKNOWN, "no baseline")
            return []
        state.complete_streak = min(state.complete_streak + 1, GAP_RECOVERY_BUCKETS)
        suppressed = gap_excess and state.complete_streak < GAP_RECOVERY_BUCKETS
        k, h, scale = self.parameters(monitor, rate)
        step = update(state.cusum, shortfall_z(n, x, rate.p0, rate.n_base) / scale, k, h, start)
        state.last_bucket, state.detail = start, ""
        if (
            step.alarm and suppressed
        ):  # a gap means the monitor is not trusted: no alarm now; it can still alarm when the gap closes
            state.cusum.in_alarm = False
            step = Step(step.z, step.s, None, False)
        state.status = SUPPRESSED if suppressed else (ALARM if state.cusum.in_alarm else OK)
        if step.cleared:
            state.cleared_at = alert_time
        if step.alarm or step.cleared:
            return [Detection(monitor.name, start, alert_time, step.alarm, step.cleared)]
        return []

    @staticmethod
    def _settle(state: MonitorState, status: str, detail: str) -> None:
        state.status, state.detail = status, detail

    # ------------------------------------------------------------------------------------------------------ k and h
    def parameters(self, monitor: Monitor, rate: Rate) -> tuple[float, float, float]:
        """(k, h, scale) of a monitor: as `rca tune-detector` wrote them, or, before it has run, from the design formulas.

        The score is divided by `scale`, its measured spread with no fault: 1 for a plain binomial rate, more for a stage rate
        whose events are counted where they happen and so wobble from bucket to bucket."""
        chosen = self.thresholds.detector.monitors.get(monitor.name)
        if chosen:
            return chosen["k"], chosen["h"], chosen.get("scale", 1.0)
        typical = rate.n_base / (LIMITS.history_days * 60 / LIMITS.bucket_minutes)  # an hour of the baseline is 7 x 12 buckets
        k = allowance(monitor.target_drop, typical, rate.p0)
        weeks = self.thresholds.detector.weeks_between_false_alarms
        return k, solve_h(k, weeks * 7 * 24 * 60 / LIMITS.bucket_minutes), 1.0

    # -------------------------------------------------------------------------------------------------------- the screen
    def view(self) -> dict[str, MonitorState]:
        return self.states
