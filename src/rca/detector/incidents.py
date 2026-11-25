"""Grouping alarms and reports into incidents (plan step 4, section 6).

Rules, applied in this order to each new alarm or report (decisions D7 and D9):

1. An **open** incident that already has an alarm on the **same monitor** takes it, quietly (EC-A2: a flapping monitor is
   one incident).
2. Else an open incident with an alarm or a report in the **last 15 minutes** takes it as a new slice, and says so (EC-A1, EC-A4).
   A report joins only if its area overlaps the incident (EC-H4). A running investigation is never restarted: the numbered events
   say what was added after it began.
   **Amendment (see docs/deviations.md):** also an open incident whose area already contains the new slice, however late it
   alarms. A small slice needs more evidence, so toys alarms 20 to 40 minutes after the rest of a shop-wide fall; it is the same
   fault, and a second incident would investigate it twice.
3. Else a **new incident**, labelled "related to incident N" if the same monitor was in one that closed in the last 2 hours
   (EC-A5).
4. An incident **closes** after the configured quiet period with none of its monitors in alarm (a human incident:
   the same period without activity).
"""

from dataclasses import dataclass
from datetime import datetime, timedelta

from rca.core.constants import LIMITS
from rca.detector.engine import Detection, MonitorState
from rca.detector.monitors import Monitor
from rca.detector.store import OPEN_STATES, Store, moment, text
from rca.telemetry.schema import CELL_KEYS

Cell = tuple[str, str, str]
METRIC_NAMES = {"kpi": "KPI", "checkout_start": "Checkout start rate", "checkout_completion": "Checkout completion rate"}


@dataclass(frozen=True)
class Outcome:
    incident_id: int
    action: str  # "opened", "added", "merged", "joined", "duplicate" (replay), or "stale" (pre-injection bucket)
    related_to: int | None = None


@dataclass(frozen=True)
class Report:
    """What the report form carries, once it has been checked (`rca.detector.reports`)."""

    name: str
    area: dict[str, str]  # {"query": "all" | head ..., "category": ..., "device": ...}
    started_at: datetime
    noticed: str
    key: str
    received_at: datetime


def area_cells(area: dict[str, str], cells: list[Cell]) -> frozenset[Cell]:
    """The cells a report's area covers: "all" in a dimension means every value of it."""
    wanted = {
        CELL_KEYS.index({"query": "qtype"}.get(dimension, dimension)): value
        for dimension, value in area.items()
        if value != "all"
    }
    return frozenset(cell for cell in cells if all(cell[i] == value for i, value in wanted.items()))


class IncidentManager:
    def __init__(self, store: Store, cells: list[Cell], monitors: list[Monitor]):
        self.store, self.cells = store, cells
        self.monitors = {m.name: m for m in monitors}
        self._masks = {m.name: frozenset(c for c, keep in zip(cells, m.mask(cells), strict=True) if keep) for m in monitors}

    # ------------------------------------------------------------------------------------------------------------ cells
    def slice_cells(self, entry: dict) -> frozenset[Cell]:
        if entry["kind"] == "monitor":
            return self._masks[entry["name"]]
        return area_cells({k: entry[k] for k in ("query", "category", "device")}, self.cells)

    def incident_cells(self, incident: dict) -> frozenset[Cell]:
        return frozenset().union(*(self.slice_cells(entry) for entry in incident["slices"]))

    # -------------------------------------------------------------------------------------------------- demo lifecycle
    def close_for_reset(self, episode_id: int, at: datetime) -> list[int]:
        """Apply each public reset exactly once; keep recorded alarms and historical evidence."""
        closed = []
        with self.store.connect(write=True) as db:
            known = db.execute("SELECT 1 FROM events WHERE kind='reset_episode_applied' "
                               "AND json_extract(detail,'$.episode_id')=?", (episode_id,)).fetchone()
            if known:
                return closed
            rows = db.execute("SELECT id FROM incidents WHERE state IN ('waiting','investigating','reported') "
                              "AND opened_at <= ?", (text(at),)).fetchall()
            for row in rows:
                db.execute("UPDATE incidents SET state='closed',closed_at=? WHERE id=?", (text(at), row["id"]))
                self.store.log(db, at, "closed_on_reset", row["id"], episode_id=episode_id)
                closed.append(row["id"])
            self.store.log(db, at, "reset_episode_applied", None, episode_id=episode_id)
        return closed

    def open_injected_episode(self, episode_id: int, at: datetime) -> int:
        """Create one waiting detector episode per public injection marker, without a diagnosis."""
        with self.store.connect(write=True) as db:
            known = db.execute("SELECT incident_id FROM events WHERE kind='injection_episode_started' "
                               "AND json_extract(detail,'$.episode_id')=?", (episode_id,)).fetchone()
            if known:
                return known["incident_id"]
            cursor = db.execute(
                "INSERT INTO incidents (state,source,opened_at,estimated_onset,title,metric,metrics,slices,last_activity) "
                "VALUES ('waiting','detector',?,?,'Injected episode — awaiting detector alarm','kpi','[\"kpi\"]','[]',?)",
                (text(at), text(at), text(at)),
            )
            incident_id = int(cursor.lastrowid)
            self.store.log(db, at, "injection_episode_started", incident_id, episode_id=episode_id)
            return incident_id

    # ----------------------------------------------------------------------------------------------------------- alarms
    def handle_alarm(self, detection: Detection) -> Outcome:
        monitor, alarm, at = self.monitors[detection.monitor], detection.alarm, detection.alert_time
        entry = {"kind": "monitor", "name": monitor.name}
        with self.store.connect(write=True) as db:
            known = db.execute(
                "SELECT incident_id FROM incident_alarms WHERE monitor = ? AND bucket = ?",
                (monitor.name, text(detection.bucket_start)),
            ).fetchone()
            if known:  # a replay after a restart: nothing to do, nothing to say
                return Outcome(known["incident_id"], "duplicate")
            latest_reset = db.execute(
                "SELECT ts FROM events WHERE kind='reset_episode_applied' ORDER BY id DESC LIMIT 1"
            ).fetchone()
            if latest_reset and text(detection.bucket_start) < latest_reset["ts"]:
                # Replay may rediscover an old alarm whose incident was closed on reset.
                # It must not open a new incident or claim the current injection's evidence.
                return Outcome(0, "stale")
            episode = db.execute(
                "SELECT i.id FROM incidents i JOIN events e ON e.incident_id=i.id "
                "WHERE i.state='waiting' AND e.kind='injection_episode_started' AND i.opened_at <= ? "
                "ORDER BY i.id DESC LIMIT 1", (text(at),)
            ).fetchone()
            if episode:
                boundary = db.execute("SELECT opened_at FROM incidents WHERE id=?", (episode["id"],)).fetchone()[0]
                if text(detection.bucket_start) < boundary:
                    # A delayed final pre-injection bucket must not open a second episode either.
                    return Outcome(episode["id"], "stale")
            same = db.execute(
                "SELECT i.id FROM incidents i JOIN incident_alarms a ON a.incident_id = i.id "
                f"WHERE i.state IN ({_marks(OPEN_STATES)}) AND a.monitor = ? ORDER BY i.id DESC LIMIT 1",
                (*OPEN_STATES, monitor.name),
            ).fetchone()
            recent = db.execute(
                f"SELECT id FROM incidents WHERE state IN ({_marks(OPEN_STATES)}) AND last_activity >= ? "
                "ORDER BY last_activity DESC, id LIMIT 1",
                (*OPEN_STATES, text(at - timedelta(minutes=LIMITS.merge_window_minutes))),
            ).fetchone()
            if recent and db.execute(
                "SELECT 1 FROM events WHERE incident_id=? AND kind='injection_episode_started'", (recent["id"],)
            ).fetchone() and text(detection.bucket_start) < db.execute(
                "SELECT opened_at FROM incidents WHERE id=?", (recent["id"],)
            ).fetchone()[0]:
                recent = None
            covering = None if episode or same or recent else self._covering(db, monitor.name)
            if covering and db.execute(
                "SELECT 1 FROM events WHERE incident_id=? AND kind='injection_episode_started'", (covering["id"],)
            ).fetchone() and text(detection.bucket_start) < covering["opened_at"]:
                covering = None
            if episode or same or recent or covering:
                incident_id = (episode or same or recent or covering)["id"]
                action = "added" if same and (not episode or same["id"] == episode["id"]) else "merged"
                reason = "within 15 minutes" if recent and not same else "inside the area already alarming"
                self._attach(db, incident_id, detection, entry, monitor, new_slice=action == "merged", reason=reason)
                return Outcome(incident_id, action)
            related = self._related(db, monitor.name, at)
            title = f"{METRIC_NAMES[monitor.metric]} fell in {monitor.slice_label}"
            cursor = db.execute(
                "INSERT INTO incidents (state, source, opened_at, estimated_onset, trigger_bucket, alert_time, related_to, "
                "title, "
                "metric, metrics, slices, last_activity) VALUES ('waiting', 'detector', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (text(at), text(alarm.onset), text(detection.bucket_start), text(at), related, title, monitor.metric,
                 _json([monitor.metric]), _json([entry]), text(at)),
            )  # fmt: skip
            incident_id = int(cursor.lastrowid)
            self._record_alarm(db, incident_id, detection)
            self.store.log(
                db, at, "incident_opened", incident_id, monitor=monitor.name, onset=text(alarm.onset), related_to=related
            )
            return Outcome(incident_id, "opened", related)

    @staticmethod
    def _record_alarm(db, incident_id: int, detection: Detection) -> None:
        alarm = detection.alarm
        db.execute(
            "INSERT INTO incident_alarms (incident_id, monitor, bucket, alarm_time, s, estimated_onset) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (
                incident_id,
                detection.monitor,
                text(detection.bucket_start),
                text(detection.alert_time),
                alarm.s,
                text(alarm.onset),
            ),
        )

    def _covering(self, db, monitor: str) -> dict | None:
        """The open incident whose slices already contain every cell of `monitor`, most recently active first."""
        rows = db.execute(
            f"SELECT id FROM incidents WHERE state IN ({_marks(OPEN_STATES)}) ORDER BY last_activity DESC, id", OPEN_STATES
        ).fetchall()
        for row in rows:
            incident = self.store.incident(db, row["id"])
            if self._masks[monitor] <= self.incident_cells(incident):
                return incident
        return None

    def _attach(
        self, db, incident_id: int, detection: Detection, entry: dict, monitor: Monitor, new_slice: bool, reason: str
    ) -> None:
        incident = self.store.incident(db, incident_id)
        at, alarm = detection.alert_time, detection.alarm
        self._record_alarm(db, incident_id, detection)
        slices, metrics = incident["slices"], incident["metrics"]
        if entry not in slices:
            slices.append(entry)
        if monitor.metric not in metrics:
            metrics.append(monitor.metric)
        onset = min(moment(incident["estimated_onset"]), alarm.onset)
        db.execute(
            "UPDATE incidents SET slices = ?, metrics = ?, estimated_onset = ?, last_activity = ? WHERE id = ?",
            (_json(slices), _json(metrics), text(onset), text(max(at, moment(incident["last_activity"]))), incident_id),
        )
        if incident["title"] == "Injected episode — awaiting detector alarm":
            db.execute("UPDATE incidents SET title=?,metric=?,trigger_bucket=?,alert_time=? WHERE id=?", (
                f"{METRIC_NAMES[monitor.metric]} fell in {monitor.slice_label}", monitor.metric,
                text(detection.bucket_start), text(at), incident_id,
            ))
        kind = "slice_added" if new_slice else "alarm_added"  # only a new slice is news
        self.store.log(
            db, at, kind, incident_id, monitor=monitor.name, slice=monitor.slice_label, metric=monitor.metric, why=reason
        )

    def _related(self, db, monitor: str, at: datetime) -> int | None:
        row = db.execute(
            "SELECT i.id FROM incidents i JOIN incident_alarms a ON a.incident_id = i.id "
            "WHERE i.state = 'closed' AND a.monitor = ? AND i.closed_at >= ? ORDER BY i.closed_at DESC, i.id DESC LIMIT 1",
            (monitor, text(at - timedelta(hours=LIMITS.related_within_hours))),
        ).fetchone()
        return None if row is None else row["id"]

    # ---------------------------------------------------------------------------------------------------------- reports
    def handle_report(self, report: Report) -> Outcome:
        """A checked human report: it joins an overlapping recent incident, or opens one of its own.

        It bypasses the detector and is context, never evidence: no alarm is recorded for it. The same key always gives the same
        incident (EC-H8)."""
        with self.store.connect(write=True) as db:
            known = db.execute("SELECT incident_id FROM reports WHERE idempotency_key = ?", (report.key,)).fetchone()
            if known:
                return Outcome(known["incident_id"], "duplicate")
            entry = {"kind": "area", **report.area, "reporter": report.name}
            wanted = area_cells(report.area, self.cells)
            recent = db.execute(
                f"SELECT id FROM incidents WHERE state IN ({_marks(OPEN_STATES)}) AND last_activity >= ? "
                "ORDER BY last_activity DESC, id",
                (*OPEN_STATES, text(report.received_at - timedelta(minutes=LIMITS.merge_window_minutes))),
            ).fetchall()
            for row in recent:
                incident = self.store.incident(db, row["id"])
                if wanted & self.incident_cells(incident):  # the same cells: this is the incident the reporter is looking at
                    db.execute(
                        "UPDATE incidents SET slices = ?, last_activity = ? WHERE id = ?",
                        (_json([*incident["slices"], entry]), text(report.received_at), incident["id"]),
                    )
                    self._record_report(db, incident["id"], report)
                    self.store.log(
                        db, report.received_at, "report_joined", incident["id"], reporter=report.name, noticed=report.noticed
                    )
                    return Outcome(incident["id"], "joined")
            cursor = db.execute(
                "INSERT INTO incidents (state, source, opened_at, estimated_onset, title, metric, metrics, slices, "
                "reporter_name, "
                "idempotency_key, last_activity) VALUES ('waiting', 'human', ?, ?, ?, 'kpi', ?, ?, ?, ?, ?)",
                (text(report.received_at), text(report.started_at), f"Reported: {report.noticed}", _json(["kpi"]), _json([entry]),
                 report.name, report.key, text(report.received_at)),
            )  # fmt: skip
            incident_id = int(cursor.lastrowid)
            self._record_report(db, incident_id, report)
            self.store.log(db, report.received_at, "report_received", incident_id, reporter=report.name, noticed=report.noticed)
            return Outcome(incident_id, "opened")

    @staticmethod
    def _record_report(db, incident_id: int, report: Report) -> None:
        db.execute(
            "INSERT INTO reports (incident_id, idempotency_key, reporter_name, area, started_at, noticed, received_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                incident_id,
                report.key,
                report.name,
                _json(report.area),
                text(report.started_at),
                report.noticed,
                text(report.received_at),
            ),
        )

    # ----------------------------------------------------------------------------------------------------------- closing
    def close_selected(
        self, incident_id: int, now: datetime, reason: str, expected_last_activity: str, expected_event_id: int
    ) -> dict | None:
        """Manually end one incident without rewriting alarms, evidence, or another incident."""
        if not reason.strip():
            raise ValueError("a reason is required")
        with self.store.connect(write=True) as db:
            incident = self.store.incident(db, incident_id)
            if incident is None:
                return None
            if incident["state"] != "waiting":
                raise ValueError(f"incident {incident_id} is {incident['state']}; only waiting incidents can be closed manually")
            latest_event_id = db.execute(
                "SELECT COALESCE(MAX(id), 0) FROM events WHERE incident_id=?", (incident_id,)
            ).fetchone()[0]
            if incident["last_activity"] != expected_last_activity or latest_event_id != expected_event_id:
                raise ValueError("incident activity changed; refresh the incident before closing it")
            db.execute("UPDATE incidents SET state='closed', closed_at=? WHERE id=?", (text(now), incident_id))
            self.store.log(db, now, "manually_closed", incident_id, reason=reason.strip())
        return self.store.get(incident_id)

    def close_quiet(self, now: datetime, states: dict[str, MonitorState]) -> list[int]:
        """Close incidents after the configured quiet period without any attached monitor in alarm."""
        closed = []
        quiet = timedelta(minutes=LIMITS.close_after_quiet_minutes)
        for incident in self.store.incidents(("waiting", "reported")):  # a running investigation is left alone
            if not incident["slices"] and incident["source"] == "detector":
                continue  # queued episode cannot quiet-close before its first final detector bucket
            monitors = [entry["name"] for entry in incident["slices"] if entry["kind"] == "monitor"]
            if any(states[name].cusum.in_alarm for name in monitors if name in states):
                continue
            since = max(
                [moment(incident["last_activity"])]
                + [states[n].cleared_at for n in monitors if n in states and states[n].cleared_at]
            )
            if now - since >= quiet:
                with self.store.connect(write=True) as db:
                    db.execute(
                        "UPDATE incidents SET state = 'closed', closed_at = ? WHERE id = ?", (text(since + quiet), incident["id"])
                    )
                    self.store.log(db, since + quiet, "closed", incident["id"], quiet_minutes=LIMITS.close_after_quiet_minutes)
                closed.append(incident["id"])
        return closed

    def windows(self) -> list[tuple[datetime, datetime | None]]:
        """Each incident's window: onset through one quiet period after closure (open: no end)."""
        tail = timedelta(minutes=LIMITS.close_after_quiet_minutes)
        return [
            (moment(i["estimated_onset"]), None if i["closed_at"] is None else moment(i["closed_at"]) + tail)
            for i in self.store.incidents()
        ]

    def excluded(self, start: datetime, end: datetime) -> bool:
        return any(first < end and (last is None or last > start) for first, last in self.windows())

    # ------------------------------------------------------------------------------------------------------------ views
    def queue(self) -> list[dict]:
        """The incidents waiting for an investigation, oldest first, each with its place in the line (P3)."""
        return [{**incident, "position": place} for place, incident in enumerate(self.store.incidents(("waiting",)), start=1)]

    @staticmethod
    def summarise_slices(incident: dict, shown: int = 6) -> dict:
        """The slices an incident lists: the first few, and how many more the screen collapses (EC-A1)."""
        labels = [entry["name"] if entry["kind"] == "monitor" else _area_label(entry) for entry in incident["slices"]]
        return {"shown": labels[:shown], "hidden": max(0, len(labels) - shown), "total": len(labels)}


def _marks(values: tuple) -> str:
    return ", ".join("?" * len(values))


def _json(value) -> str:
    import json

    return json.dumps(value, sort_keys=True)


def _area_label(entry: dict) -> str:
    return (
        " / ".join(
            f"{dimension} {entry[dimension]}" for dimension in ("category", "device", "query") if entry[dimension] != "all"
        )
        or "the whole shop"
    )
