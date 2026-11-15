"""The whole world program with shoppers on (plan step 3): real sockets, real clock, the simulator calling its own server.

A fake clock and an in-process client prove the behaviour; this proves the wiring (the start-up order, the flush loop, the
pause route, a shutdown with shoppers still under way) in the program a person would actually start.
"""

import shutil
import sqlite3
import threading
import time
from types import SimpleNamespace

import httpx
import pytest
import uvicorn

from rca.telemetry import reader


def wait_for(condition, seconds):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.2)
    return False


@pytest.fixture
def live_shop(tmp_path, small_catalog_path, free_ports, monkeypatch):
    from rca.shop.app import app as world_app

    data = tmp_path / "data"
    data.mkdir()
    shutil.copy(small_catalog_path, data / "catalog.db")
    port = free_ports()
    monkeypatch.setenv("RCA_DATA_DIR", str(data))
    monkeypatch.setenv("RCA_WORLD_PORT", str(port))  # the shoppers call this very port
    monkeypatch.setenv("RCA_SIMULATOR", "1")
    monkeypatch.delenv("RCA_DEMO_MODE", raising=False)
    server = uvicorn.Server(uvicorn.Config(world_app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    assert wait_for(lambda: server.started, 20), "the world did not start"
    shop = SimpleNamespace(url=f"http://127.0.0.1:{port}", data=data, state=world_app.state)
    yield shop
    server.should_exit = True
    thread.join(timeout=20)
    assert not thread.is_alive(), "the world did not stop"


def counts(data):
    db = reader.open_read_only(data / "telemetry.db")
    try:
        return db.execute(
            "SELECT COALESCE(SUM(sess_started), 0), COALESCE(SUM(ev_searches), 0), COUNT(*) FROM minute_agg"
        ).fetchone()
    finally:
        db.close()


def test_shoppers_shop_and_the_telemetry_fills_while_a_second_connection_reads(live_shop):
    assert wait_for(lambda: counts(live_shop.data)[0] > 5, 40), "no shoppers showed up in the telemetry"
    sessions, searches, rows = counts(live_shop.data)
    assert searches >= sessions > 5 and rows > 0
    db = reader.open_read_only(live_shop.data / "telemetry.db")
    try:
        assert db.execute("SELECT COUNT(*) FROM lat_hist").fetchone()[0] > 0  # the response times are going in too
        assert db.execute("SELECT COUNT(*) FROM availability_hourly").fetchone()[0] == 5  # and the hourly snapshot was taken
        assert db.execute("SELECT value FROM ingest_status WHERE key = 'last_flush'").fetchone() is not None
    finally:
        db.close()


def test_the_pause_route_stops_new_shoppers_and_says_how_many_are_still_shopping(live_shop):
    assert wait_for(lambda: live_shop.state.simulator is not None and live_shop.state.simulator.started > 3, 30)
    reply = httpx.post(f"{live_shop.url}/operator/simulator/pause", json={"paused": True}, trust_env=False)
    assert reply.status_code == 200 and reply.json()["paused"] is True and reply.json()["active_shoppers"] > 0
    started = live_shop.state.simulator.started
    time.sleep(3)
    assert live_shop.state.simulator.started == started
    httpx.post(f"{live_shop.url}/operator/simulator/pause", json={"paused": False}, trust_env=False)
    assert wait_for(lambda: live_shop.state.simulator.started > started, 20)


def test_a_shutdown_leaves_the_counts_written_and_the_log_free_of_errors(tmp_path, small_catalog_path, free_ports, monkeypatch):
    from rca.shop.app import app as world_app

    data = tmp_path / "data"
    data.mkdir()
    shutil.copy(small_catalog_path, data / "catalog.db")
    port = free_ports()
    for name, value in (("RCA_DATA_DIR", str(data)), ("RCA_WORLD_PORT", str(port)), ("RCA_SIMULATOR", "1")):
        monkeypatch.setenv(name, value)
    server = uvicorn.Server(uvicorn.Config(world_app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    assert wait_for(lambda: server.started, 20)
    assert wait_for(lambda: world_app.state.simulator is not None and world_app.state.simulator.active > 3, 30)
    server.should_exit = True
    thread.join(timeout=20)
    assert not thread.is_alive()
    sessions, searches, _ = counts(data)
    assert sessions > 0 and searches >= sessions  # the final flush wrote the last seconds as well
    logs = "".join(path.read_text() for path in (data / "logs").glob("*.log"))
    assert '"level": "ERROR"' not in logs, [line for line in logs.splitlines() if '"level": "ERROR"' in line][:2]
    assert sqlite3.connect(data / "telemetry.db").execute("PRAGMA integrity_check").fetchone() == ("ok",)
