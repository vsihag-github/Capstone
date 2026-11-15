"""The counts waiting to be written (plan step 3): kept in memory for the minutes that can still change, then upserted.

The live recorder adds one event at a time, the backfill adds a whole batch; both use this class, so both write the same rows.
Each row held here carries its COMPLETE count (a restart reloads what the file already has), so a flush replaces rather than adds.
"""

import sqlite3
from collections import Counter, defaultdict
from collections.abc import Iterable

from rca.telemetry.schema import CELL_KEYS, ITEM_FIELDS, MINUTE_FIELDS

Cell = tuple[str, str, str]


class Aggregates:
    def __init__(self) -> None:
        self.minutes: dict[tuple[str, Cell], Counter] = defaultdict(Counter)
        self.latency: dict[tuple[str, str, int], int] = defaultdict(int)
        self.items: dict[tuple[str, int], Counter] = defaultdict(Counter)

    # ---- adding ------------------------------------------------------------------------------------------------------------
    def add(self, minute: str, cell: Cell, field: str, n: int = 1) -> None:
        assert field in MINUTE_FIELDS, field
        self.minutes[minute, cell][field] += n

    def add_many(self, field: str, keys: Iterable[tuple[str, Cell]], counts: Iterable[int]) -> None:
        for (minute, cell), n in zip(keys, counts, strict=True):
            if n:
                self.add(minute, cell, field, int(n))

    def add_latency(self, minute: str, category: str, bin_: int, n: int = 1) -> None:
        self.latency[minute, category, int(bin_)] += n

    def add_item(self, hour: str, item: int, field: str, n: int = 1) -> None:
        assert field in ITEM_FIELDS, field
        self.items[hour, int(item)][field] += n

    # ---- writing and forgetting --------------------------------------------------------------------------------------------
    def flush(self, db: sqlite3.Connection) -> int:
        """Upsert every row held and return how many. The caller commits."""
        fields = ", ".join(MINUTE_FIELDS)
        marks = ", ".join("?" * (1 + len(CELL_KEYS) + len(MINUTE_FIELDS)))
        updates = ", ".join(f"{f} = excluded.{f}" for f in MINUTE_FIELDS)
        db.executemany(
            f"INSERT INTO minute_agg (minute, {', '.join(CELL_KEYS)}, {fields}) VALUES ({marks}) "  # noqa: S608  fixed names
            f"ON CONFLICT (minute, {', '.join(CELL_KEYS)}) DO UPDATE SET {updates}",
            [(minute, *cell, *(counts[f] for f in MINUTE_FIELDS)) for (minute, cell), counts in self.minutes.items()],
        )
        db.executemany(
            "INSERT INTO lat_hist VALUES (?,?,?,?) ON CONFLICT (minute, category, bin) DO UPDATE SET n = excluded.n",
            [(minute, category, bin_, n) for (minute, category, bin_), n in self.latency.items()],
        )
        item_updates = ", ".join(f"{f} = excluded.{f}" for f in ITEM_FIELDS)
        db.executemany(
            f"INSERT INTO item_hour VALUES (?,?,{', '.join('?' * len(ITEM_FIELDS))}) "  # noqa: S608  fixed names
            f"ON CONFLICT (hour, item) DO UPDATE SET {item_updates}",
            [(hour, item, *(counts[f] for f in ITEM_FIELDS)) for (hour, item), counts in self.items.items()],
        )
        return len(self.minutes) + len(self.latency) + len(self.items)

    def evict_before(self, minute: str) -> None:
        """Forget minutes (and the hours that ended) before this one: they are written and never touched again."""
        hour = minute[:13] + ":00"
        self.minutes = defaultdict(Counter, {k: v for k, v in self.minutes.items() if k[0] >= minute})
        self.latency = defaultdict(int, {k: v for k, v in self.latency.items() if k[0] >= minute})
        self.items = defaultdict(Counter, {k: v for k, v in self.items.items() if k[0] >= hour})

    def load(self, db: sqlite3.Connection, since_minute: str) -> None:
        """Take back what the file already holds for minutes from `since_minute` on, so a restart carries on counting."""
        columns = ", ".join(MINUTE_FIELDS)
        for row in db.execute(
            f"SELECT minute, {', '.join(CELL_KEYS)}, {columns} FROM minute_agg WHERE minute >= ?", (since_minute,)
        ):  # noqa: S608
            counts = Counter({f: v for f, v in zip(MINUTE_FIELDS, row[1 + len(CELL_KEYS) :], strict=True) if v})
            self.minutes[row[0], tuple(row[1 : 1 + len(CELL_KEYS)])] = counts
        for minute, category, bin_, n in db.execute(
            "SELECT minute, category, bin, n FROM lat_hist WHERE minute >= ?", (since_minute,)
        ):
            self.latency[minute, category, bin_] = n
        hour = since_minute[:13] + ":00"
        for row in db.execute(f"SELECT hour, item, {', '.join(ITEM_FIELDS)} FROM item_hour WHERE hour >= ?", (hour,)):  # noqa: S608
            self.items[row[0], row[1]] = Counter({f: v for f, v in zip(ITEM_FIELDS, row[2:], strict=True) if v})
