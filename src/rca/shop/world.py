"""The world: the shop's state and every way it can change (plan step 2).

All state lives in world.db and is mirrored in memory for fast searches. Every change goes through a method of `World`, so the
admin API (remediation), the fault knobs (injection) and the tests all move the shop in exactly the same way, and every
change writes a row to the published change log. The shop keeps no truth about faults: a fault is only a state change
plus a change-log entry, as in a real shop. The sealed truth lives in rca.truth.
"""

import json
import re
import sqlite3
import threading
import zlib
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

from rca.core.clock import Clock
from rca.core.constants import CATEGORIES, DEVICES
from rca.core.ranking import Catalog
from rca.core.spec import Spec
from rca.shop.schema import SCHEMA
from rca.telemetry.changelog import TelemetryDb, stamp

SYSTEM = "system"
PRIMARY, BACKUP = "primary", "backup"
PROMO_CODE = "SAVE20"
VERSION = re.compile(r"\d+\.\d+\.\d+")


class WorldError(ValueError):
    """A request the shop cannot carry out (an unknown version, an unknown route, and so on)."""


def previous_version(version: str) -> str:
    """The version before this one (2.3.0 -> 2.2.9): used for a service's version before the history began."""
    major, minor, patch = (int(part) for part in version.split("."))
    if patch:
        return f"{major}.{minor}.{patch - 1}"
    return f"{major}.{minor - 1}.9" if minor else f"{major - 1}.9.9"


def floor_to(moment: datetime, minutes: int) -> datetime:
    return moment.replace(minute=moment.minute - moment.minute % minutes, second=0, microsecond=0)


class World:
    def __init__(self, data_dir: Path, spec: Spec, clock: Clock, catalog_path: Path | None = None):
        self.spec, self.clock = spec, clock
        self.catalog = Catalog(catalog_path or data_dir / "catalog.db")
        data_dir.mkdir(parents=True, exist_ok=True)
        self.telemetry = TelemetryDb(data_dir / "telemetry.db", clock)
        self._lock = threading.RLock()
        self.db = sqlite3.connect(data_dir / "world.db", check_same_thread=False)
        self.db.executescript(SCHEMA)
        if self._meta("created") is None:
            self._create()
        self._load()

    def close(self) -> None:
        self.db.close()
        self.telemetry.close()

    @property
    def lock(self) -> threading.RLock:
        """Hold this to check a state and change it as one step (the admin API does, for idempotency and `expected_current`)."""
        return self._lock

    # ------------------------------------------------------------------------------------------------------ idempotency
    def idempotency_get(self, key: str) -> tuple[str, int, dict] | None:
        """(request hash, status code, response) stored for this key, if any."""
        row = self.db.execute("SELECT request_hash, response FROM idempotency WHERE key = ?", (key,)).fetchone()
        if row is None:
            return None
        stored = json.loads(row[1])
        return row[0], stored["status_code"], stored["body"]

    def idempotency_put(self, key: str, request_hash: str, status_code: int, body: dict) -> None:
        self.db.execute(
            "INSERT INTO idempotency VALUES (?,?,?,?)",
            (key, request_hash, json.dumps({"status_code": status_code, "body": body}), stamp(self.clock.now())),
        )
        self.db.commit()

    # ---------------------------------------------------------------------------------------------------- creating the baseline
    def _meta(self, key: str) -> str | None:
        row = self.db.execute("SELECT value FROM world_meta WHERE key = ?", (key,)).fetchone()
        return row[0] if row else None

    def _set_meta(self, key: str, value: str) -> None:
        self.db.execute("INSERT OR REPLACE INTO world_meta VALUES (?, ?)", (key, value))

    @property
    def history_start(self) -> datetime:
        return datetime.fromisoformat(self._meta("history_start"))

    def _create(self) -> None:
        spec, now = self.spec, self.clock.now()
        start = floor_to(now, spec.shop.time.bucket_minutes) - timedelta(days=spec.shop.time.history_days)
        self._set_meta("created", stamp(now))
        self._set_meta("history_start", stamp(start))
        # ranker versions v1 to v41 and the first price list, delivery policy, payment routes and promo code
        for version, settings in zip(spec.ranker.versions, spec.ranker.replay(), strict=True):
            when = start + timedelta(hours=version.at_hours)
            self.db.execute(
                "INSERT INTO ranker_versions VALUES (?,?,?,?,?,?)",
                (version.id, stamp(when), json.dumps(settings), None, SYSTEM, version.note),
            )
            self.telemetry.publish_config_version(version.id, "ranker", settings, SYSTEM, version.note, ts=when)
        self.db.executemany("INSERT INTO ranker_current VALUES (?,?)", [(c, spec.ranker.versions[-1].id) for c in CATEGORIES])
        self.db.execute("INSERT INTO promotion_schedules VALUES ('PS-0001', ?, 'Baseline promotions')", (stamp(start),))
        promoted = [(int(self.catalog.product_ids[i]), float(d)) for i, d in enumerate(self.catalog.discount) if d > 0]
        self.db.executemany("INSERT INTO promotion_items VALUES ('PS-0001', ?, ?)", promoted)
        self.db.execute(
            "INSERT INTO price_lists VALUES ('PL-0001', ?, 'Baseline prices', NULL, ?, 'PS-0001', ?)",
            (stamp(start), json.dumps(dict.fromkeys(CATEGORIES, 1.0)), SYSTEM),
        )
        self.db.execute("INSERT INTO price_current VALUES (1, 'PL-0001')")
        rows = [(int(p), int(s)) for p, s in zip(self.catalog.product_ids, self.catalog.in_stock, strict=True)]
        self.db.executemany("INSERT INTO availability VALUES (?,?)", rows)
        self.db.executemany("INSERT INTO warehouse_truth VALUES (?,?)", rows)
        self._create_services(start)
        scale = spec.shop.scale
        self.db.execute(
            "INSERT INTO delivery_policy_versions VALUES ('DP-0001', ?, ?, ?, ?)",
            (stamp(start), scale.free_delivery_threshold, scale.delivery_fee, SYSTEM),
        )
        self.db.execute("INSERT INTO delivery_current VALUES (1, 'DP-0001')")
        self.db.executemany(
            "INSERT INTO payment_routes VALUES (?,?)",
            [(PRIMARY, scale.payment_failure_share), (BACKUP, scale.payment_failure_share)],
        )
        self.db.execute("INSERT INTO payment_current VALUES (1, ?)", (PRIMARY,))
        self.db.execute(
            "INSERT INTO promo_codes VALUES (?, 0.10, ?, NULL, ?, ?)",
            (PROMO_CODE, stamp(start - timedelta(days=90)), scale.promo_code_order_share, scale.promo_code_leave_share),
        )
        self.db.executemany("INSERT INTO device_factors VALUES (?, 1.0, 1.0)", [(d,) for d in DEVICES])
        self.db.execute("INSERT INTO traffic_state VALUES (1, NULL)")
        self.db.commit()
        self._load()
        self._set_meta("baseline", json.dumps(self.snapshot(), sort_keys=True))
        self.db.commit()

    def _create_services(self, start: datetime) -> None:
        """Each service's versions from the background deploys in spec/changes.toml, plus the one before the first of them."""
        found: dict[str, list[tuple[float, str]]] = {}
        for entry in self.spec.changes.changes:
            version = VERSION.search(entry.text)
            if entry.type == "deploy" and entry.service and version:
                found.setdefault(entry.service, []).append((entry.at_hours, version.group()))
        for service, versions in found.items():
            versions.sort()
            rows = [(service, previous_version(versions[0][1]), stamp(start - timedelta(days=30)), 1.0)]
            rows += [(service, v, stamp(start + timedelta(hours=h)), 1.0) for h, v in versions]
            self.db.executemany("INSERT INTO service_versions VALUES (?,?,?,?)", rows)
            self.db.execute("INSERT INTO service_current VALUES (?,?)", (service, rows[-1][1]))

    # ---------------------------------------------------------------------------------------------------------- reading state
    def _load(self) -> None:
        q = self.db.execute
        self.ranker_current = dict(q("SELECT category, version_id FROM ranker_current"))
        self.ranker_settings = {v: json.loads(s) for v, s in q("SELECT id, settings FROM ranker_versions")}
        rows = {pid: bool(a) for pid, a in q("SELECT product_id, available FROM availability")}
        self.unavailable = np.array([not rows[int(p)] for p in self.catalog.product_ids])
        price_list_id = q("SELECT price_list_id FROM price_current").fetchone()[0]
        _, multipliers, schedule = q(
            "SELECT id, multipliers, promotion_schedule_id FROM price_lists WHERE id = ?", (price_list_id,)
        ).fetchone()
        self.price_list_id, self.schedule_id, self.price_multiplier = price_list_id, schedule, json.loads(multipliers)
        discounts = dict(q("SELECT product_id, discount FROM promotion_items WHERE schedule_id = ?", (schedule,)))
        self.promo_discount = np.array([discounts.get(int(p), 0.0) for p in self.catalog.product_ids])
        self.services = {
            s: (v, f)
            for s, v, f in q(
                "SELECT c.service, c.version, v.latency_factor "
                "FROM service_current c JOIN service_versions v USING (service, version)"
            )
        }
        self.delivery_id = q("SELECT version_id FROM delivery_current").fetchone()[0]
        _, _, self.delivery_threshold, self.delivery_fee_amount, _ = q(
            "SELECT * FROM delivery_policy_versions WHERE id = ?", (self.delivery_id,)
        ).fetchone()
        self.payment_failure = dict(q("SELECT route, failure_probability FROM payment_routes"))
        self.active_route = q("SELECT active_route FROM payment_current").fetchone()[0]
        self.device_factors = {d: (c, k) for d, c, k in q("SELECT device, click_factor, cart_factor FROM device_factors")}
        mix = q("SELECT mix FROM traffic_state").fetchone()[0]
        self.traffic_mix = json.loads(mix) if mix else None

    def settings_for(self, category: str) -> dict[str, float]:
        return self.ranker_settings[self.ranker_current[category]]

    def latency_factor(self, service: str) -> float:
        return self.services[service][1]

    def service_version(self, service: str) -> str:
        return self.services[service][0]

    def price(self, product_row: int) -> float:
        """Base price x the category's multiplier x (1 - the promotion discount, if the item is on promotion)."""
        category = self.catalog.product_category[product_row]
        return round(
            float(self.catalog.base_price[product_row])
            * self.price_multiplier[category]
            * (1 - self.promo_discount[product_row]),
            2,
        )

    def delivery_fee(self, cart_value: float) -> float:
        """Zero at or above the free-delivery threshold."""
        return 0.0 if cart_value >= self.delivery_threshold else self.delivery_fee_amount

    def payment_failure_probability(self) -> float:
        return self.payment_failure[self.active_route]

    def promo_code(self, code: str = PROMO_CODE) -> dict:
        row = self.db.execute(
            'SELECT code, discount, start, "end", order_share, leave_share FROM promo_codes WHERE code = ?', (code,)
        ).fetchone()
        if row is None:
            raise WorldError(f"unknown promo code {code!r}")
        return dict(zip(("code", "discount", "start", "end", "order_share", "leave_share"), row, strict=True))

    def promo_code_expired(self, code: str = PROMO_CODE) -> bool:
        end = self.promo_code(code)["end"]
        return end is not None and end <= stamp(self.clock.now())

    def unavailable_share(self, category: str) -> float:
        members = np.array(self.catalog.product_category) == category
        return float(self.unavailable[members].mean())

    def category_stats(self) -> dict[str, dict[str, float]]:
        """Per category: the share of items unavailable, how many items, the average price against base prices (the price index)
        and the share of items on promotion. The telemetry writer takes these once an hour."""
        categories = np.array(self.catalog.product_category)
        ratio = np.array([self.price_multiplier[c] for c in self.catalog.product_category]) * (1 - self.promo_discount)
        out = {}
        for category in self.price_multiplier:
            members = categories == category
            out[category] = {
                "unavailable_share": float(self.unavailable[members].mean()),
                "items_total": int(members.sum()),
                "price_index": float(ratio[members].mean()),
                "promo_share": float((self.promo_discount[members] > 0).mean()),
            }
        return out

    def snapshot(self) -> dict:
        """The whole current state, comparable: after a reset it must equal the baseline."""
        return {
            "ranker": dict(sorted(self.ranker_current.items())),
            "price_list": self.price_list_id,
            "schedule": self.schedule_id,
            "unavailable": [int(p) for p in self.catalog.product_ids[self.unavailable]],
            "services": {s: v for s, (v, _) in sorted(self.services.items())},
            "delivery": self.delivery_id,
            "payment": {"active": self.active_route, **dict(sorted(self.payment_failure.items()))},
            "promo_code_end": self.promo_code()["end"],
            "promo_shares": [self.promo_code()["order_share"], self.promo_code()["leave_share"]],
            "latency": {s: f for s, (_, f) in sorted(self.services.items())},
            "devices": {d: list(factors) for d, factors in sorted(self.device_factors.items())},
            "traffic_mix": self.traffic_mix,
        }

    def rng(self, label: str) -> np.random.Generator:
        """A repeatable random stream for a named purpose (the same label always gives the same stream)."""
        return np.random.default_rng([self.spec.shop.catalog.seed, zlib.crc32(label.encode())])

    # ------------------------------------------------------------------------------------------------------------- the change log
    def _publish(
        self,
        type_: str,
        target: str,
        before: str,
        after: str,
        author: str,
        note: str,
        from_fault: bool,
        ts: datetime | None = None,
    ) -> str | None:
        return self.telemetry.publish_change(type_, target, before, after, author, note, ts=ts, from_fault=from_fault)

    # ------------------------------------------------------------------------------------------------------------- the ranker
    def ranker_version_of(self, categories: list[str] | None = None) -> str:
        """The current ranker version for these categories (all by default); "mixed" if they differ."""
        found = {self.ranker_current[c] for c in categories or CATEGORIES}
        return found.pop() if len(found) == 1 else "mixed"

    def ranker_new_version(
        self,
        changes: dict[str, float],
        categories: list[str] | None,
        author: str,
        note: str,
        from_fault: bool = False,
        ts: datetime | None = None,
    ):
        """Make a new ranker version: the current settings plus `changes`, current for the categories.

        `ts` backdates it (a harmless earlier change, as a decoy). Returns (version, change id)."""
        with self._lock:
            scope = categories or list(CATEGORIES)
            before = self.ranker_version_of(scope)
            settings = {**self.settings_for(scope[0]), **changes}
            number = 1 + max(int(v[1:]) for v in self.ranker_settings)
            version, when = f"v{number}", ts or self.clock.now()
            self.db.execute(
                "INSERT INTO ranker_versions VALUES (?,?,?,?,?,?)",
                (
                    version,
                    stamp(when),
                    json.dumps(settings),
                    json.dumps(categories) if categories else None,
                    author,
                    note,
                ),
            )
            self.telemetry.publish_config_version(version, "ranker", settings, author, note, ts=when)
            self.db.executemany("UPDATE ranker_current SET version_id = ? WHERE category = ?", [(version, c) for c in scope])
            self.db.commit()
            self._load()
            return version, self._publish("ranker_config", "ranker", before, version, author, note, from_fault, ts=when)

    def ranker_activate(self, version: str, categories: list[str] | None, author: str, note: str):
        """Point the categories at an existing version (a rollback, or its re-apply). Returns the change id."""
        with self._lock:
            if version not in self.ranker_settings:
                raise WorldError(f"unknown ranker version {version!r}")
            scope = categories or list(CATEGORIES)
            before = self.ranker_version_of(scope)
            self.db.executemany("UPDATE ranker_current SET version_id = ? WHERE category = ?", [(version, c) for c in scope])
            self.db.commit()
            self._load()
            return self._publish("ranker_config", "ranker", before, version, author, note, False)

    # --------------------------------------------------------------------------------------------------------------- availability
    def _category_rows(self, categories: list[str]) -> np.ndarray:
        return np.flatnonzero(np.isin(np.array(self.catalog.product_category), categories))

    def _write_availability(self, rows: np.ndarray, available: bool) -> None:
        self.db.executemany(
            "UPDATE availability SET available = ? WHERE product_id = ?",
            [(int(available), int(self.catalog.product_ids[r])) for r in rows],
        )

    def feed_fail(self, categories: list[str], target_share: float, label: str, author: str, note: str, from_fault: bool = True):
        """Mark items unavailable until `target_share` of each category is unavailable (the warehouse still has them).
        Returns the change id, or None if the change log hides it."""
        with self._lock:
            rng = self.rng(f"feed:{label}")
            before = f"{float(np.mean([self.unavailable_share(c) for c in categories])):.2%}"
            for category in categories:
                rows = self._category_rows([category])
                need = round(target_share * len(rows)) - int(self.unavailable[rows].sum())
                candidates = [r for r in rows[rng.permutation(len(rows))] if not self.unavailable[r]]
                self._write_availability(np.array(candidates[: max(need, 0)], dtype=int), False)
                self._load()
            self.db.commit()
            return self._publish("feed_sync", "inventory-feed", before, "failed", author, note, from_fault)

    def feed_resync(self, categories: list[str], author: str, note: str):
        """Copy the warehouse's availability into the shop's for these categories (safe to repeat). Returns the change id."""
        with self._lock:
            before = f"{float(np.mean([self.unavailable_share(c) for c in categories])):.2%}"
            warehouse = dict(self.db.execute("SELECT product_id, available FROM warehouse_truth"))
            rows = self._category_rows(categories)
            flipped = [
                int(self.catalog.product_ids[r])
                for r in rows
                if self.unavailable[r] and warehouse[int(self.catalog.product_ids[r])]
            ]
            self.db.executemany(
                "UPDATE availability SET available = ? WHERE product_id = ?",
                [(warehouse[int(self.catalog.product_ids[r])], int(self.catalog.product_ids[r])) for r in rows],
            )
            self.db.commit()
            self._load()
            after = f"{float(np.mean([self.unavailable_share(c) for c in categories])):.2%}"
            change_id = self._publish("feed_sync", "inventory-feed", before, f"ok ({after} unavailable)", author, note, False)
            self.db.execute("INSERT OR REPLACE INTO resync_log VALUES (?, ?)", (change_id, json.dumps(flipped)))
            self.db.commit()
            return change_id

    def feed_reapply(self, resync_change_id: str, author: str, note: str):
        """Undo a resync: mark unavailable again the items it brought back. Returns the change id."""
        with self._lock:
            row = self.db.execute("SELECT product_ids FROM resync_log WHERE change_id = ?", (resync_change_id,)).fetchone()
            if row is None:
                raise WorldError(f"no inventory resync with change id {resync_change_id!r}")
            rows = np.array([self.catalog.product_row[p] for p in json.loads(row[0])], dtype=int)
            before = f"{float(self.unavailable.mean()):.2%}"
            self._write_availability(rows, False)
            self.db.commit()
            self._load()
            return self._publish(
                "feed_sync", "inventory-feed", before, f"re-applied ({len(rows)} items unavailable again)", author, note, False
            )

    # -------------------------------------------------------------------------------------------------------------- services
    def deploy(self, service: str, version: str, latency_factor: float, author: str, note: str, from_fault: bool = False):
        """Deploy a version of a service (it becomes current). Returns the change id."""
        with self._lock:
            before = self.service_version(service)
            self.db.execute(
                "INSERT OR REPLACE INTO service_versions VALUES (?,?,?,?)",
                (service, version, stamp(self.clock.now()), latency_factor),
            )
            self.db.execute("UPDATE service_current SET version = ? WHERE service = ?", (version, service))
            self.db.commit()
            self._load()
            return self._publish("deploy", service, before, version, author, note, from_fault)

    def service_activate(self, service: str, version: str, author: str, note: str):
        """Set a service back to a version it has had (a rollback, or its re-apply). Returns the change id."""
        with self._lock:
            known = {v for (v,) in self.db.execute("SELECT version FROM service_versions WHERE service = ?", (service,))}
            if version not in known:
                raise WorldError(f"{service} has never had version {version!r}")
            before = self.service_version(service)
            self.db.execute("UPDATE service_current SET version = ? WHERE service = ?", (version, service))
            self.db.commit()
            self._load()
            return self._publish("deploy", service, before, version, author, note, False)

    # ----------------------------------------------------------------------------------------------------- prices and promotions
    def _new_id(self, table: str, prefix: str) -> str:
        return f"{prefix}-{self.db.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0] + 1:04d}"  # noqa: S608  fixed table names

    def _add_price_list(
        self, multipliers: dict, schedule: str, description: str, author: str, categories: list[str] | None
    ) -> str:
        new = self._new_id("price_lists", "PL")
        self.db.execute(
            "INSERT INTO price_lists VALUES (?,?,?,?,?,?,?)",
            (
                new,
                stamp(self.clock.now()),
                description,
                json.dumps(categories) if categories else None,
                json.dumps(multipliers),
                schedule,
                author,
            ),
        )
        self.db.execute("UPDATE price_current SET price_list_id = ?", (new,))
        return new

    def price_push(self, multipliers: dict[str, float], author: str, note: str, from_fault: bool = False):
        """A new price list with these category multipliers (others unchanged), current at once. Returns the change id."""
        with self._lock:
            before = self.price_list_id
            new = self._add_price_list(
                {**self.price_multiplier, **multipliers}, self.schedule_id, note, author, list(multipliers)
            )
            self.db.commit()
            self._load()
            return self._publish("price_list", "prices", before, new, author, note, from_fault)

    def promotions_reduce(
        self, keep_share: float, categories: list[str], label: str, author: str, note: str, from_fault: bool = False
    ):
        """A new promotion schedule that keeps only `keep_share` of the promoted items in these categories (0 ends them all)."""
        with self._lock:
            rng, before = self.rng(f"promo:{label}"), self.schedule_id
            promoted = np.flatnonzero(self.promo_discount > 0)
            in_scope = [r for r in promoted if self.catalog.product_category[r] in categories]
            dropped = set(rng.permutation(in_scope)[: round((1 - keep_share) * len(in_scope))].tolist()) if in_scope else set()
            new = self._new_id("promotion_schedules", "PS")
            self.db.execute("INSERT INTO promotion_schedules VALUES (?,?,?)", (new, stamp(self.clock.now()), note))
            self.db.executemany(
                "INSERT INTO promotion_items VALUES (?,?,?)",
                [
                    (new, int(self.catalog.product_ids[r]), float(self.promo_discount[r]))
                    for r in promoted
                    if int(r) not in dropped
                ],
            )
            self._add_price_list(self.price_multiplier, new, note, author, categories)
            self.db.commit()
            self._load()
            return self._publish("promotion", "promotions", before, new, author, note, from_fault)

    def price_restore(self, price_list_id: str | None, schedule_id: str | None, author: str, note: str):
        """Set the price list, or the promotion schedule, back to an earlier one. Returns the change id."""
        with self._lock:
            if price_list_id:
                row = self.db.execute("SELECT 1 FROM price_lists WHERE id = ?", (price_list_id,)).fetchone()
                if not row:
                    raise WorldError(f"unknown price list {price_list_id!r}")
                before = self.price_list_id
                self.db.execute("UPDATE price_current SET price_list_id = ?", (price_list_id,))
                kind, after = "price_list", price_list_id
            else:
                if not self.db.execute("SELECT 1 FROM promotion_schedules WHERE id = ?", (schedule_id,)).fetchone():
                    raise WorldError(f"unknown promotion schedule {schedule_id!r}")
                before = self.schedule_id
                self._add_price_list(self.price_multiplier, schedule_id, note, author, None)
                kind, after = "promotion", schedule_id
            self.db.commit()
            self._load()
            return self._publish(kind, "prices" if kind == "price_list" else "promotions", before, after, author, note, False)

    def promo_code_set_end(self, code: str, end: datetime | None, author: str | None = None, note: str = "") -> str | None:
        """Set a promo code's end date. A code that simply reaches its end is not a logged change; an operator's extension is."""
        with self._lock:
            before = self.promo_code(code)["end"]
            self.db.execute('UPDATE promo_codes SET "end" = ? WHERE code = ?', (stamp(end) if end else None, code))
            self.db.commit()
            if author is None:
                return None
            return self._publish(
                "promotion", f"promo-code:{code}", str(before), str(stamp(end) if end else None), author, note, False
            )

    # ------------------------------------------------------------------------------------------------- delivery and payment
    def delivery_new(self, threshold: float, fee: float, author: str, note: str, from_fault: bool = False):
        with self._lock:
            before = self.delivery_id
            new = self._new_id("delivery_policy_versions", "DP")
            self.db.execute(
                "INSERT INTO delivery_policy_versions VALUES (?,?,?,?,?)", (new, stamp(self.clock.now()), threshold, fee, author)
            )
            self.db.execute("UPDATE delivery_current SET version_id = ?", (new,))
            self.db.commit()
            self._load()
            return self._publish(
                "shipping_policy",
                "delivery-policy",
                before,
                f"{new} (free over {threshold:g}, fee {fee:g})",
                author,
                note,
                from_fault,
            )

    def delivery_activate(self, version_id: str, author: str, note: str):
        with self._lock:
            row = self.db.execute("SELECT threshold, fee FROM delivery_policy_versions WHERE id = ?", (version_id,)).fetchone()
            if row is None:
                raise WorldError(f"unknown delivery policy {version_id!r}")
            before = self.delivery_id
            self.db.execute("UPDATE delivery_current SET version_id = ?", (version_id,))
            self.db.commit()
            self._load()
            return self._publish(
                "shipping_policy",
                "delivery-policy",
                before,
                f"{version_id} (free over {row[0]:g}, fee {row[1]:g})",
                author,
                note,
                False,
            )

    def payment_set_failure(self, route: str, probability: float) -> None:
        """A route starts failing (or recovers). The shop's own change log does not record a provider problem."""
        with self._lock:
            if route not in self.payment_failure:
                raise WorldError(f"unknown payment route {route!r}")
            self.db.execute("UPDATE payment_routes SET failure_probability = ? WHERE route = ?", (probability, route))
            self.db.commit()
            self._load()

    def payment_switch(self, route: str, author: str, note: str):
        with self._lock:
            if route not in self.payment_failure:
                raise WorldError(f"unknown payment route {route!r}")
            before = self.active_route
            self.db.execute("UPDATE payment_current SET active_route = ?", (route,))
            self.db.commit()
            self._load()
            return self._publish("admin_action", "payment-route", before, route, author, note, False)

    # ------------------------------------------------------------------------------------------ traffic, devices and reset
    def campaign_start(self, mix: dict, author: str, note: str, from_fault: bool = True):
        """Record a campaign and tell the simulator (step 3) to use this traffic mix. Returns the change id."""
        with self._lock:
            self.db.execute("UPDATE traffic_state SET mix = ?", (json.dumps(mix, sort_keys=True),))
            self.db.commit()
            self._load()
            return self._publish("campaign", "marketing", "none", json.dumps(mix, sort_keys=True), author, note, from_fault)

    def latency_degrade(self, service: str, factor: float) -> float:
        """Make a service slower (or normal again) without a deploy, like a noisy neighbour. Returns the old factor."""
        with self._lock:
            old = self.latency_factor(service)
            self.db.execute(
                "UPDATE service_versions SET latency_factor = ? WHERE service = ? AND version = ?",
                (factor, service, self.service_version(service)),
            )
            self.db.commit()
            self._load()
            return old

    def promo_code_set_shares(self, code: str, order_share: float, leave_share: float) -> None:
        with self._lock:
            self.db.execute(
                "UPDATE promo_codes SET order_share = ?, leave_share = ? WHERE code = ?", (order_share, leave_share, code)
            )
            self.db.commit()

    def device_factor_set(self, device: str, click_factor: float | None = None, cart_factor: float | None = None) -> None:
        with self._lock:
            click, cart = self.device_factors[device]
            self.db.execute(
                "UPDATE device_factors SET click_factor = ?, cart_factor = ? WHERE device = ?",
                (click if click_factor is None else click_factor, cart if cart_factor is None else cart_factor, device),
            )
            self.db.commit()
            self._load()

    def reset(self) -> None:
        """Back to the baseline state. The change log, the versions and every other record of history stay."""
        with self._lock:
            base = json.loads(self._meta("baseline"))
            self.db.executemany(
                "UPDATE ranker_current SET version_id = ? WHERE category = ?", [(v, c) for c, v in base["ranker"].items()]
            )
            self.db.execute("UPDATE price_current SET price_list_id = ?", (base["price_list"],))
            self.db.execute(
                "UPDATE availability SET available = "
                "(SELECT available FROM warehouse_truth w WHERE w.product_id = availability.product_id)"
            )
            self.db.executemany(
                "UPDATE service_current SET version = ? WHERE service = ?", [(v, s) for s, v in base["services"].items()]
            )
            self.db.execute("UPDATE delivery_current SET version_id = ?", (base["delivery"],))
            self.db.executemany(
                "UPDATE payment_routes SET failure_probability = ? WHERE route = ?",
                [(base["payment"][r], r) for r in (PRIMARY, BACKUP)],
            )
            self.db.execute("UPDATE payment_current SET active_route = ?", (base["payment"]["active"],))
            self.db.execute(
                'UPDATE promo_codes SET "end" = ?, order_share = ?, leave_share = ? WHERE code = ?',
                (base["promo_code_end"], *base["promo_shares"], PROMO_CODE),
            )
            self.db.executemany(
                "UPDATE service_versions SET latency_factor = ? WHERE service = ? AND version = ?",
                [(f, s, base["services"][s]) for s, f in base["latency"].items()],
            )
            self.db.executemany(
                "UPDATE device_factors SET click_factor = ?, cart_factor = ? WHERE device = ?",
                [(c, k, d) for d, (c, k) in base["devices"].items()],
            )
            self.db.execute("UPDATE traffic_state SET mix = NULL")
            self.db.commit()
            self._load()

    def baseline(self) -> dict:
        return json.loads(self._meta("baseline"))
