"""telemetry.db's metric tables (plan step 3): the aggregator, finality, the read-only reader, the snapshot and `rca kpi`."""

import sqlite3
import subprocess
import sys
import threading
from datetime import UTC, datetime, timedelta

import numpy as np
import pytest

from rca import cli, kpi
from rca.core.clock import FakeClock
from rca.telemetry import reader
from rca.telemetry.aggregates import Aggregates
from rca.telemetry.changelog import TelemetryDb
from rca.telemetry.schema import LATENCY_EDGES, MINUTE_FIELDS, TIMEOUT_BIN, hour_key, latency_bin, minute_key

CELL = ("head", "home", "web")
OTHER = ("tail", "toys", "android")
START = datetime(2026, 3, 2, 10, 0)  # naive UTC, on a bucket boundary


@pytest.fixture
def telemetry(tmp_path):
    db = TelemetryDb(tmp_path / "telemetry.db", FakeClock())
    yield db
    db.close()


def at(minutes: float) -> str:
    return minute_key(START + timedelta(minutes=minutes))


def rows(path, sql):
    db = sqlite3.connect(path)
    try:
        return db.execute(sql).fetchall()
    finally:
        db.close()


# ----------------------------------------------------------------------------------------------------------- the latency bins
def test_latency_bins_are_log_spaced_and_a_timeout_has_its_own_bin():
    assert len(LATENCY_EDGES) == 25 and LATENCY_EDGES[0] == pytest.approx(20) and LATENCY_EDGES[-1] == pytest.approx(4000)
    assert latency_bin(5, 2000) == 0  # faster than the first edge still counts, in the first bin
    assert latency_bin(150, 2000) == np.searchsorted(LATENCY_EDGES, 150, side="right") - 1
    assert latency_bin(1999, 2000) < TIMEOUT_BIN and latency_bin(2000, 2000) == TIMEOUT_BIN == 24
    assert latency_bin(np.array([100, 3000]), 2000).tolist() == [latency_bin(100, 2000), TIMEOUT_BIN]


def test_the_keys_are_utc_text_that_sorts_in_time_order():
    assert minute_key(START) == "2026-03-02T10:00" and hour_key(START + timedelta(minutes=37)) == "2026-03-02T10:00"
    assert at(59) < at(60)


# ----------------------------------------------------------------------------------------------------------------- aggregates
def test_a_flush_writes_every_table_and_a_second_flush_replaces_rather_than_adds(telemetry):
    counts = Aggregates()
    counts.add(at(0), CELL, "sess_started", 3)
    counts.add(at(0), CELL, "ev_searches")
    counts.add_latency(at(0), "home", 5, 2)
    counts.add_item(hour_key(START), 17, "impressions", 4)
    assert telemetry.flush_aggregates(counts, START.replace(tzinfo=UTC)) == 3
    counts.add(at(0), CELL, "sess_started")  # the same minute grows; the file must say 4, not 3 + 4
    telemetry.flush_aggregates(counts)
    got = rows(telemetry.path, "SELECT sess_started, ev_searches FROM minute_agg")
    assert got == [(4, 1)]
    assert rows(telemetry.path, "SELECT bin, n FROM lat_hist") == [(5, 2)]
    assert rows(telemetry.path, "SELECT item, impressions, clicks FROM item_hour") == [(17, 4, 0)]
    assert rows(telemetry.path, "SELECT key FROM ingest_status") == [("last_flush",)]


def test_a_field_that_is_not_a_column_is_refused():
    with pytest.raises(AssertionError):
        Aggregates().add(at(0), CELL, "sess_bought")


def test_add_many_skips_zero_counts_and_needs_matching_lengths():
    counts = Aggregates()
    counts.add_many("sess_click", [(at(0), CELL), (at(1), CELL)], [2, 0])
    assert list(counts.minutes) == [(at(0), CELL)]
    with pytest.raises(ValueError):
        counts.add_many("sess_click", [(at(0), CELL)], [1, 2])


def test_old_minutes_are_forgotten_but_the_hour_still_being_counted_is_kept():
    counts = Aggregates()
    for minute in (-120, 0, 30, 90):  # 08:00, 10:00, 10:30, 11:30
        counts.add(at(minute), CELL, "sess_started")
        counts.add_latency(at(minute), "home", 1)
        counts.add_item(hour_key(START + timedelta(minutes=minute)), 1, "clicks")
    counts.evict_before(at(45))  # 10:45
    assert [k[0] for k in counts.minutes] == [at(90)] and [k[0] for k in counts.latency] == [at(90)]
    assert sorted(hour for hour, _ in counts.items) == [
        "2026-03-02T10:00",
        "2026-03-02T11:00",
    ]  # 08:00 is over; 10:00 still grows


def test_after_a_restart_the_counts_carry_on_from_what_the_file_holds(telemetry):
    first = Aggregates()
    first.add(at(10), CELL, "sess_started", 5)
    first.add_latency(at(10), "home", 3, 2)
    first.add_item(hour_key(START), 9, "carts", 1)
    telemetry.flush_aggregates(first)
    second = Aggregates()  # the world came back up
    db = reader.open_read_only(telemetry.path)
    second.load(db, at(0))
    db.close()
    second.add(at(10), CELL, "sess_started")
    second.add_latency(at(10), "home", 3)
    second.add_item(hour_key(START), 9, "carts")
    telemetry.flush_aggregates(second)
    assert rows(telemetry.path, "SELECT sess_started FROM minute_agg") == [(6,)]
    assert rows(telemetry.path, "SELECT n FROM lat_hist") == [(3,)]
    assert rows(telemetry.path, "SELECT carts FROM item_hour") == [(2,)]


# ------------------------------------------------------------------------------------------------------------------ finality
W = 5


def test_a_bucket_is_final_for_sessions_exactly_w_minutes_after_it_closes():
    end = START + timedelta(minutes=5)
    assert not reader.is_final(end, end + timedelta(minutes=W) - timedelta(seconds=1), W)
    assert reader.is_final(end, end + timedelta(minutes=W), W)
    assert reader.is_final(end, end + timedelta(minutes=W, seconds=1), W)


def test_an_event_count_is_final_when_its_bucket_closes():
    end = START + timedelta(minutes=5)
    assert not reader.is_final(end, end - timedelta(seconds=1), W, session_attributed=False)
    assert reader.is_final(end, end, W, session_attributed=False)


def test_finality_accepts_the_clocks_aware_time_and_the_tables_naive_one():
    end = START + timedelta(minutes=5)
    now = (end + timedelta(minutes=W)).replace(tzinfo=UTC)
    assert reader.is_final(end, now, W) and reader.is_final(end.replace(tzinfo=UTC), now.replace(tzinfo=None), W)


# ------------------------------------------------------------------------------------------------------------------ reading
@pytest.fixture
def week(telemetry):
    """Two hours of known counts: 100 sessions a minute (30 click, 9 cart); the tail-toys-android cell has 10 a minute."""
    counts = Aggregates()
    for minute in range(120):
        for cell, started, click, atc in ((CELL, 100, 30, 9), (OTHER, 10, 2, 1)):
            counts.add(at(minute), cell, "sess_started", started)
            counts.add(at(minute), cell, "sess_click", click)
            counts.add(at(minute), cell, "sess_atc", atc)
            counts.add(at(minute), cell, "ev_searches", started)
            counts.add(at(minute), cell, "ev_carts", atc)
            counts.add(at(minute), cell, "ev_checkout_starts", atc // 2)
            counts.add(at(minute), cell, "ev_orders", atc // 3)
    telemetry.flush_aggregates(counts)
    db = reader.open_read_only(telemetry.path)
    yield db
    db.close()


def test_buckets_sum_the_minutes_and_the_cells(week):
    found = reader.buckets(week, START, START + timedelta(minutes=15), 5)
    assert [b.start for b in found] == [START + timedelta(minutes=m) for m in (0, 5, 10)]
    assert found[0].counts["sess_started"] == 5 * 110 and found[0].counts["sess_atc"] == 5 * 10
    assert found[0].value("kpi") == pytest.approx(10 / 110) and found[0].value("click_share") == pytest.approx(32 / 110)
    assert found[0].value("cart_per_click") == pytest.approx(10 / 32)


def test_a_cell_filter_narrows_the_buckets_to_one_slice(week):
    tail = reader.buckets(week, START, START + timedelta(minutes=5), 5, cell={"qtype": "tail"})[0]
    assert tail.counts["sess_started"] == 50 and tail.value("kpi") == pytest.approx(0.1)
    nothing = reader.buckets(week, START, START + timedelta(minutes=5), 5, cell={"qtype": "tail", "device": "web"})[0]
    assert nothing.counts["sess_started"] == 0 and nothing.value("kpi") is None  # no division by zero


def test_a_filter_on_an_unknown_column_is_refused(week):
    with pytest.raises(AssertionError):
        reader.buckets(week, START, START + timedelta(minutes=5), 5, cell={"colour": "red"})


def test_a_bucket_with_no_rows_is_zero_not_missing(week):
    after = START + timedelta(hours=5)
    only = reader.buckets(week, after, after + timedelta(minutes=5), 5)[0]
    assert only.counts == dict.fromkeys(MINUTE_FIELDS, 0) and only.value("sessions") == 0.0


def test_the_last_final_buckets_stop_w_minutes_before_now(week):
    now = START + timedelta(minutes=60 + W)  # the bucket ending at 60 is just final
    found = reader.last_final_buckets(week, now, 3, 5, W)
    assert [b.end for b in found] == [START + timedelta(minutes=m) for m in (50, 55, 60)]
    earlier = reader.last_final_buckets(week, now - timedelta(seconds=1), 3, 5, W)
    assert earlier[-1].end == START + timedelta(minutes=55)  # one second sooner and the 60 bucket is not final yet
    assert all(reader.is_final(b.end, now, W) for b in found)


def test_the_stage_rates_are_event_attributed_ratios(week):
    bucket = reader.buckets(week, START, START + timedelta(minutes=5), 5)[0]
    assert bucket.value("checkout_start_rate") == pytest.approx(bucket.counts["ev_checkout_starts"] / bucket.counts["ev_carts"])
    assert bucket.value("checkout_completion_rate") == pytest.approx(
        bucket.counts["ev_orders"] / bucket.counts["ev_checkout_starts"]
    )


def test_the_reader_cannot_write(week):
    with pytest.raises(sqlite3.OperationalError):
        week.execute("DELETE FROM minute_agg")


# -------------------------------------------------------------------------------------------- a second process, while it writes
READER_SCRIPT = """
import sys, time
from rca.telemetry import reader
db = reader.open_read_only(sys.argv[1])
seen, deadline = [], time.monotonic() + 3
while time.monotonic() < deadline:
    seen.append(db.execute("SELECT COUNT(*), COALESCE(SUM(sess_started), 0) FROM minute_agg").fetchone())
    time.sleep(0.01)
print(len(seen), seen[-1][0], all(a[1] <= b[1] for a, b in zip(seen, seen[1:])))
"""


def test_a_second_process_reads_read_only_while_the_world_keeps_writing(telemetry):
    stop, counts = threading.Event(), Aggregates()

    def write():
        minute = 0
        while not stop.is_set():
            counts.add(at(minute % 120), CELL, "sess_started")
            telemetry.flush_aggregates(counts)
            minute += 1

    writer = threading.Thread(target=write)
    writer.start()
    try:
        done = subprocess.run(
            [sys.executable, "-c", READER_SCRIPT, str(telemetry.path)], capture_output=True, text=True, timeout=60
        )
    finally:
        stop.set()
        writer.join()
    assert done.returncode == 0, done.stderr
    reads, rows_seen, never_goes_back = done.stdout.split()
    assert int(reads) > 20 and int(rows_seen) > 0 and never_goes_back == "True"  # it saw the writer's rows, never a half flush


def test_the_database_is_in_wal_mode(telemetry):
    assert rows(telemetry.path, "PRAGMA journal_mode") == [("wal",)]


# --------------------------------------------------------------------------------------------------------------- the snapshot
def test_a_snapshot_is_a_consistent_copy_that_knows_its_time(week, telemetry, tmp_path):
    as_of = datetime(2026, 3, 2, 12, 0, tzinfo=UTC)
    copy = tmp_path / "snap.db"
    reader.snapshot(telemetry.path, copy, as_of)
    assert rows(copy, "SELECT value FROM meta WHERE key = 'as_of'") == [("2026-03-02T12:00:00",)]
    assert rows(copy, "SELECT COUNT(*) FROM minute_agg") == rows(telemetry.path, "SELECT COUNT(*) FROM minute_agg")
    assert telemetry.meta("as_of") is None  # the original is untouched


# ------------------------------------------------------------------------------------------------------------------ rca kpi
def test_rca_kpi_prints_the_last_twelve_final_buckets(week, telemetry, tmp_path, capsys):
    now = (START + timedelta(minutes=120 + W)).isoformat()
    assert cli.main(["kpi", "--data-dir", str(telemetry.path.parent), "--as-of", now]) == 0
    lines = capsys.readouterr().out.strip().splitlines()
    assert len(lines) == 1 + 12 and "kpi" in lines[0] and "click_share" in lines[0]
    assert lines[-1].startswith("2026-03-02 11:55") and "9.09%" in lines[-1]  # 10 carts of 110 sessions


def test_rca_kpi_can_show_one_series(week, telemetry, capsys):
    now = (START + timedelta(minutes=60 + W)).isoformat()
    assert (
        cli.main(["kpi", "--monitor", "sessions", "--last", "2", "--data-dir", str(telemetry.path.parent), "--as-of", now]) == 0
    )
    lines = capsys.readouterr().out.strip().splitlines()
    assert len(lines) == 3 and "550" in lines[1]


def test_rca_kpi_explains_a_missing_file_and_an_unknown_series(tmp_path, telemetry, capsys):
    assert kpi.run("all", 12, tmp_path / "nowhere", None) == 1 and "no " in capsys.readouterr().err
    assert kpi.run("profit", 12, telemetry.path.parent, None) == 1 and "unknown series" in capsys.readouterr().err


def test_final_at_is_the_moment_is_final_turns_true_and_last_final_end_is_the_newest_bucket_that_is():
    end = datetime(2026, 1, 8, 12, 5)
    assert reader.final_at(end, W) == end + timedelta(minutes=W) and reader.final_at(end, W, session_attributed=False) == end
    assert reader.settling_minutes(W) == W and reader.settling_minutes(W, session_attributed=False) == 0
    for seconds in (0, 1, 299, 300, 301, 599, 600, 1234):
        now = datetime(2026, 1, 8, 12, 0) + timedelta(seconds=seconds)
        newest = reader.last_final_end(now, 5, W)
        assert reader.is_final(newest, now, W) and not reader.is_final(newest + timedelta(minutes=5), now, W)
