"""The shop's own database (world.db): written only by the world (plan step 2)."""

SCHEMA = """
CREATE TABLE IF NOT EXISTS world_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS ranker_versions (
  id TEXT PRIMARY KEY, ts TEXT NOT NULL, settings TEXT NOT NULL, categories TEXT, author TEXT NOT NULL, note TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS ranker_current (category TEXT PRIMARY KEY, version_id TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS price_lists (
  id TEXT PRIMARY KEY, ts TEXT NOT NULL, description TEXT NOT NULL, categories TEXT, multipliers TEXT NOT NULL,
  promotion_schedule_id TEXT NOT NULL, author TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS price_current (id INTEGER PRIMARY KEY CHECK (id = 1), price_list_id TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS promotion_schedules (id TEXT PRIMARY KEY, ts TEXT NOT NULL, description TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS promotion_items (schedule_id TEXT NOT NULL, product_id INTEGER NOT NULL, discount REAL NOT NULL,
  PRIMARY KEY (schedule_id, product_id));
CREATE TABLE IF NOT EXISTS availability (product_id INTEGER PRIMARY KEY, available INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS warehouse_truth (product_id INTEGER PRIMARY KEY, available INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS service_versions (
  service TEXT NOT NULL, version TEXT NOT NULL, deployed_at TEXT NOT NULL, latency_factor REAL NOT NULL,
  PRIMARY KEY (service, version)
);
CREATE TABLE IF NOT EXISTS service_current (service TEXT PRIMARY KEY, version TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS delivery_policy_versions (
  id TEXT PRIMARY KEY, ts TEXT NOT NULL, threshold REAL NOT NULL, fee REAL NOT NULL, author TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS delivery_current (id INTEGER PRIMARY KEY CHECK (id = 1), version_id TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS payment_routes (route TEXT PRIMARY KEY, failure_probability REAL NOT NULL);
CREATE TABLE IF NOT EXISTS payment_current (id INTEGER PRIMARY KEY CHECK (id = 1), active_route TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS promo_codes (
  code TEXT PRIMARY KEY, discount REAL NOT NULL, start TEXT NOT NULL, "end" TEXT, order_share REAL NOT NULL,
  leave_share REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS device_factors (device TEXT PRIMARY KEY, click_factor REAL NOT NULL, cart_factor REAL NOT NULL);
CREATE TABLE IF NOT EXISTS traffic_state (id INTEGER PRIMARY KEY CHECK (id = 1), mix TEXT);
CREATE TABLE IF NOT EXISTS idempotency (
  key TEXT PRIMARY KEY, request_hash TEXT NOT NULL, response TEXT NOT NULL, ts TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS resync_log (change_id TEXT PRIMARY KEY, product_ids TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS locks (target TEXT PRIMARY KEY, plan_id TEXT NOT NULL, ts TEXT NOT NULL);
"""
