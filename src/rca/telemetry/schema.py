"""The metric tables of telemetry.db (plan step 3), and the few constants every writer and reader of them shares.

No session is ever stored: only counts, by the minute and the cell of the first search (session-attributed) or by the minute of
the event (event-attributed), plus a few sampled log lines. Everything is UTC.
"""

import numpy as np

CELL_KEYS = ("qtype", "category", "device")

# Session-attributed: counted under the minute and cell of the session's FIRST search, final W minutes after the bucket closes.
SESSION_FIELDS = ("sess_started", "sess_click", "sess_atc")
# Event-attributed: counted under the minute of the event itself, final when the bucket closes.
EVENT_FIELDS = (
    "ev_searches",
    "ev_clicks",
    "ev_carts",
    "ev_timeouts",
    "ev_errors",
    "ev_checkout_starts",
    "ev_orders",
    "ev_payment_failures",
    "ev_promo_code_errors",
)
MINUTE_FIELDS = SESSION_FIELDS + EVENT_FIELDS
ITEM_FIELDS = ("impressions", "clicks", "carts", "unavailable_impressions")
OTHER_ITEMS = -1  # the one row that holds every item outside the tracked ones

# Response times: 24 log-spaced bins from 20 ms to 4 s, then a bin of its own for a timeout.
LATENCY_EDGES = np.geomspace(20.0, 4000.0, 25)
TIMEOUT_BIN = 24


def latency_bin(ms, timeout_ms: float):
    """The histogram bin of a response time (a number or an array): a timeout has its own bin."""
    found = np.clip(np.searchsorted(LATENCY_EDGES, np.asarray(ms, dtype=float), side="right") - 1, 0, TIMEOUT_BIN - 1)
    return np.where(np.asarray(ms) >= timeout_ms, TIMEOUT_BIN, found)


def minute_key(moment) -> str:
    return moment.strftime("%Y-%m-%dT%H:%M")


def hour_key(moment) -> str:
    return moment.strftime("%Y-%m-%dT%H:00")


_COLUMNS = ", ".join(f"{field} INTEGER NOT NULL DEFAULT 0" for field in MINUTE_FIELDS)
_ITEM_COLUMNS = ", ".join(f"{field} INTEGER NOT NULL DEFAULT 0" for field in ITEM_FIELDS)

METRICS_SCHEMA = f"""
CREATE TABLE IF NOT EXISTS minute_agg (
  minute TEXT NOT NULL, qtype TEXT NOT NULL, category TEXT NOT NULL, device TEXT NOT NULL, {_COLUMNS},
  PRIMARY KEY (minute, qtype, category, device)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS lat_hist (
  minute TEXT NOT NULL, category TEXT NOT NULL, bin INTEGER NOT NULL, n INTEGER NOT NULL, PRIMARY KEY (minute, category, bin)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS item_hour (
  hour TEXT NOT NULL, item INTEGER NOT NULL, {_ITEM_COLUMNS}, PRIMARY KEY (hour, item)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS availability_hourly (
  hour TEXT NOT NULL, category TEXT NOT NULL, unavailable_share REAL NOT NULL, items_total INTEGER NOT NULL,
  PRIMARY KEY (hour, category)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS price_history (
  hour TEXT NOT NULL, category TEXT NOT NULL, price_index REAL NOT NULL, promo_share REAL NOT NULL, PRIMARY KEY (hour, category)
) WITHOUT ROWID;
-- Count-only checkout observations. Backfilled history has no such dimensions; readers must check coverage.
CREATE TABLE IF NOT EXISTS checkout_observations (
  minute TEXT NOT NULL, metric TEXT NOT NULL, dimension TEXT NOT NULL, n INTEGER NOT NULL,
  PRIMARY KEY (minute, metric, dimension)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS logs_sample (ts TEXT NOT NULL, level TEXT NOT NULL, service TEXT NOT NULL, message TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS logs_sample_ts ON logs_sample (ts);
CREATE TABLE IF NOT EXISTS ingest_status (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""
