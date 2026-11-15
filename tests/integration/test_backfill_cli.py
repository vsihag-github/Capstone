"""`rca backfill` and the change log of the history (plan step 3)."""

import shutil
import sqlite3
from datetime import timedelta
from pathlib import Path

import pytest

from rca import backfill, cli
from rca.core.clock import FakeClock
from rca.core.constants import CATEGORIES
from rca.core.spec import load_spec
from rca.shop.recorder import Recorder
from rca.shop.world import World
from rca.simulator import behaviour as bh
from rca.simulator.history import AUTHORS, background_changes, write_background_changes
from rca.telemetry.changelog import stamp
from rca.telemetry.reader import histogram_quantiles
from rca.telemetry.schema import TIMEOUT_BIN, hour_key

TABLES = ["minute_agg", "lat_hist", "item_hour", "availability_hourly", "price_history", "change_log", "meta"]
TINY = {"days": 1, "volume_scale": 0.05}


@pytest.fixture
def shop_dir(tmp_path, small_catalog_path):
    """A data folder holding a catalog and nothing else, as `rca build-catalog` leaves it."""
    folder = tmp_path / "shop"
    folder.mkdir()
    shutil.copy(small_catalog_path, folder / "catalog.db")
    return folder


def dump(folder: Path) -> dict[str, list]:
    db = sqlite3.connect(folder / "telemetry.db")
    try:
        return {table: sorted(db.execute(f"SELECT * FROM {table}").fetchall(), key=repr) for table in TABLES}
    finally:
        db.close()


def make_history(folder, clock=None, **options):
    messages: list[str] = []
    code = backfill.run(folder, clock=clock or FakeClock(), out=messages.append, **{**TINY, **options})
    return code, messages


# ------------------------------------------------------------------------------------------------------------- the command
def test_it_makes_the_days_of_history_and_says_what_it_did(shop_dir):
    code, messages = make_history(shop_dir)
    assert code == 0
    assert "History 2025-12-31 00:00 to 2026-01-01 00:00 UTC" in messages[0] and "Done: 1.0 days" in messages[-1]
    assert backfill.history_days(shop_dir) == pytest.approx(1.0, abs=0.02)  # a few minutes spill past the end, by design
    tables = dump(shop_dir)
    assert len(tables["minute_agg"]) > 5000 and len(tables["lat_hist"]) > 5000 and len(tables["item_hour"]) > 500
    hours = 24  # the hour starts before the history's end, each with its five categories
    assert len(tables["availability_hourly"]) == len(tables["price_history"]) == hours * len(CATEGORIES)
    meta = dict(tables["meta"])
    assert meta["seed"] == str(load_spec().shop.telemetry.history_seed) and meta["volume_scale"] == "0.05"


def test_the_same_seed_gives_identical_tables_and_another_seed_does_not(tmp_path, small_catalog_path):
    folders = []
    for name in ("one", "two", "three"):
        folder = tmp_path / name
        folder.mkdir()
        shutil.copy(small_catalog_path, folder / "catalog.db")
        folders.append(folder)
    make_history(folders[0], seed=11)
    make_history(folders[1], seed=11)
    make_history(folders[2], seed=12)
    first, second, third = (dump(f) for f in folders)
    assert first == second
    assert first["minute_agg"] != third["minute_agg"]


def test_the_history_ends_at_the_start_of_the_current_minute(shop_dir):
    clock = FakeClock()
    clock.advance(37.5)  # half way through a minute
    make_history(shop_dir, clock)
    meta = dict(dump(shop_dir)["meta"])
    assert meta["history_end"].startswith("2026-01-01T00:00:00")


def test_a_second_backfill_into_the_same_folder_is_refused_and_changes_nothing(shop_dir, capsys):
    make_history(shop_dir)
    before = dump(shop_dir)
    code, _ = make_history(shop_dir)
    assert code == 1 and "already has history" in capsys.readouterr().err
    assert dump(shop_dir) == before


def test_it_refuses_while_the_shop_is_off_its_baseline(shop_dir, capsys):
    world = World(shop_dir, load_spec(), FakeClock(), shop_dir / "catalog.db")
    world.payment_set_failure(next(iter(world.payment_failure)), 0.5)  # any one of the routes
    world.close()
    code, _ = make_history(shop_dir)
    assert code == 1 and "not at its baseline" in capsys.readouterr().err
    assert backfill.history_days(shop_dir) == 0


def test_it_says_so_when_there_is_no_catalog(tmp_path, capsys):
    code, _ = make_history(tmp_path)
    assert code == 1 and "rca build-catalog" in capsys.readouterr().err


def test_history_days_is_zero_without_a_file_or_without_rows(tmp_path, shop_dir):
    assert backfill.history_days(tmp_path / "nowhere") == 0.0
    World(shop_dir, load_spec(), FakeClock(), shop_dir / "catalog.db").close()  # makes telemetry.db, with no rows
    assert backfill.history_days(shop_dir) == 0.0


def test_the_live_recorder_picks_up_where_the_history_ends(shop_dir):
    clock = FakeClock()
    clock.advance(37 * 60)  # the history ends part way through an hour, as it does in real life
    make_history(shop_dir, clock)
    spec = load_spec()
    world = World(shop_dir, spec, clock, shop_dir / "catalog.db")
    try:
        baseline = bh.build_baseline(spec, world.catalog)
        recorder = Recorder(world, bh.tracked_items(spec, world.catalog, baseline), clock)
        # the minutes that can still change were reloaded, so the live run adds to them instead of overwriting them
        assert sum(c["sess_started"] for c in recorder.aggregates.minutes.values()) > 0
        # the current hour is already snapshotted, so the recorder will not write a second one
        assert world.telemetry.ingest_value("last_snapshot_hour") == hour_key(clock.now())
    finally:
        world.close()


def test_the_command_line_runs_it_into_the_folder_asked_for(shop_dir, capsys):
    assert cli.main(["backfill", "--days", "0.1", "--scale", "0.05", "--seed", "3", "--data-dir", str(shop_dir)]) == 0
    assert backfill.history_days(shop_dir) > 0.05 and "Done:" in capsys.readouterr().out


# ----------------------------------------------------------------------------------------------- `rca start --backfill-if-needed`
@pytest.fixture
def calls(monkeypatch):
    seen = []
    monkeypatch.setattr(backfill, "run", lambda data_dir, **kw: seen.append(data_dir) or 0)
    return seen


def test_start_backfills_when_there_is_no_history(shop_dir, calls):
    assert backfill.run_if_needed(shop_dir, out=lambda _: None) == 0
    assert calls == [shop_dir]


def test_start_does_nothing_when_the_history_is_whole(shop_dir, calls, monkeypatch):
    monkeypatch.setattr(backfill, "history_days", lambda data_dir: load_spec().shop.time.history_days)
    assert backfill.run_if_needed(shop_dir) == 0 and calls == []


def test_start_leaves_a_partial_history_alone_and_says_how_to_rebuild_it(shop_dir, calls, monkeypatch):
    monkeypatch.setattr(backfill, "history_days", lambda data_dir: 2.0)
    said: list[str] = []
    assert backfill.run_if_needed(shop_dir, out=said.append) == 0
    assert calls == [] and "delete the data folder" in said[0]


# ------------------------------------------------------------------------------------------------------ the change log
@pytest.fixture
def week(world):
    end = world.clock.now()
    return world, end - timedelta(days=7), end


def test_the_routine_changes_of_the_week_are_in_the_log_in_time_order(week):
    world, start, end = week
    written = write_background_changes(world, start, end)
    changes = world.telemetry.changes()
    assert written == len(changes) > 300
    assert [c.ts for c in changes] == sorted(c.ts for c in changes)
    assert {c.type for c in changes} <= set(AUTHORS)
    assert sum(c.type == "feed_sync" for c in changes) == 7 * 48  # a run every half hour
    assert all(stamp(start) <= c.ts < stamp(end) for c in changes)  # the log keeps times as ISO text, which sorts as time
    ids = [c.id for c in changes]
    assert ids == sorted(ids) and len(set(ids)) == len(ids)


def test_the_ranker_versions_inside_the_history_are_logged_as_a_chain(week):
    world, start, end = week
    write_background_changes(world, start, end)
    ranker = [c for c in world.telemetry.changes(["ranker_config"])]
    versions = [v.id for v in world.spec.ranker.versions]
    assert ranker and all(c.target == "ranker" and c.author == AUTHORS["ranker_config"] for c in ranker)
    for change in ranker:  # each goes from the version just before it to itself
        assert versions.index(change.to_value) == versions.index(change.from_value) + 1
    assert [c.to_value for c in ranker] == versions[-len(ranker) :]  # the last ones, up to the current version


def test_promotions_name_their_category_and_deploys_their_service(week):
    world, start, end = week
    write_background_changes(world, start, end)
    assert {c.target for c in world.telemetry.changes(["promotion"])} <= set(CATEGORIES)
    assert {c.target for c in world.telemetry.changes(["deploy"])} <= {
        "search",
        "recommendations",
        "checkout",
        "catalog",
        "payments",
        "cart",
    } | {e.service for e in world.spec.changes.changes if e.type == "deploy"}


def test_writing_the_log_twice_does_not_double_it(week):
    world, start, end = week
    first = write_background_changes(world, start, end)
    assert first > 0 and write_background_changes(world, start, end) == 0
    assert len(world.telemetry.changes()) == first


def test_a_shorter_window_gives_only_the_changes_inside_it(week):
    world, start, end = week
    first_day = background_changes(world, start, start + timedelta(days=1))
    assert 0 < len(first_day) < len(background_changes(world, start, end)) / 3
    assert all(start <= moment < start + timedelta(days=1) for moment, *_ in first_day)


# ---------------------------------------------------------------------------------------------------- histogram quantiles
def test_quantiles_interpolate_inside_the_bin_and_cap_at_the_timeout():
    counts = [0] * (TIMEOUT_BIN + 1)
    counts[10] = 100
    low, middle, high = histogram_quantiles(counts, [0.01, 0.5, 0.99], 2000)
    assert low < middle < high  # spread across the one bin, not all at its edge
    counts[TIMEOUT_BIN] = 100  # half the searches timed out
    assert histogram_quantiles(counts, [0.99], 2000) == [2000]
    assert histogram_quantiles([0] * (TIMEOUT_BIN + 1), [0.5], 2000) == [None]
