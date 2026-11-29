"""The operator: list, preview and inject incidents, run what is scheduled, reset (plan step 2).

Only a presenter or a test harness uses it. It is the one place besides scoring that writes to the sealed truth. The investigator-
facing APIs do not reach it. `inject` makes the same state changes a real fault would (through the knobs in
rca.simulator.faults), writes the truth, registers the data quirks, publishes the decoys and schedules the text artifacts.
"""

import json
import logging
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

from rca.core.constants import INJECTION_SETTLE_MINUTES, artifact_id
from rca.core.spec.incidents import Decoy, Fault, Incident
from rca.shop.artifacts import plan_artifacts
from rca.shop.world import World
from rca.simulator import faults
from rca.simulator.faults import AUTHORS, Applied, Step, plan_fault
from rca.telemetry.changelog import QUIRK_CHANGE_LOG_EMPTY, QUIRK_INVENTORY_GAP
from rca.truth.store import TruthStore

log = logging.getLogger("rca.shop.operator")
QUIRK_KNOBS = {QUIRK_INVENTORY_GAP: faults.data_gap, QUIRK_CHANGE_LOG_EMPTY: faults.change_log_gap}
DEFAULT_AUTHOR = "ops-team"


class UnknownIncident(KeyError):
    """The label is not in the checklist."""


class IncidentActive(RuntimeError):
    """An incident is still in progress: reset (or wait for it to end) before injecting another."""


class Operator:
    def __init__(self, world: World, truth: TruthStore):
        self.world, self.truth = world, truth
        self.clock = world.clock
        self._checklist = {incident.id: incident for incident in world.spec.checklist.incident}

    @classmethod
    def scratch(cls, world: World, folder: Path) -> "Operator":
        """An operator with a sealed truth of its own in `folder`, for a throwaway world (calibration, the generators). Only this
        module reaches the truth store, so tools that need an operator ask for one here."""
        return cls(world, TruthStore(folder / "truth.db"))

    # ------------------------------------------------------------------------------------------------------------------ listing
    def incident(self, label: str) -> Incident:
        try:
            return self._checklist[label]
        except KeyError:
            raise UnknownIncident(label) from None

    def incidents(self) -> list[dict]:
        return [
            {"id": i.id, "title": i.title, "kind": i.kind, "size": i.size, "demo_role": i.demo_role}
            for i in self._checklist.values()
        ]

    # ----------------------------------------------------------------------------------------------------------------- previewing
    def _artifact_rng(self, label: str) -> np.random.Generator:
        return self.world.rng(f"artifacts:{label}")

    def preview(self, label: str) -> dict:
        """Exactly what injecting this incident would change, without changing anything."""
        incident, now = self.incident(label), self.clock.now()
        changes = [
            {"when_minutes": step.when_minutes - fault.start_offset_minutes + self._starts_in(fault, now), "what": step.describe}
            for fault in incident.faults
            for step in self._steps(fault, label)
        ]
        for fault in incident.faults:
            if fault.duration_minutes:
                changes.append(
                    {
                        "when_minutes": self._starts_in(fault, now) + fault.duration_minutes,
                        "what": f"{fault.kind} recovers by itself",
                    }
                )
        return {
            "id": label,
            "title": incident.title,
            "changes": sorted(changes, key=lambda c: c["when_minutes"]),
            "decoys": [
                {"when_minutes": -d.minutes_before_onset, "what": f"change log: {d.type}: {d.text}"} for d in incident.decoys
            ],
            "quirks": [
                {"kind": q.kind, "from_minutes": q.start_offset_minutes, "for_minutes": q.duration_minutes}
                for q in incident.quirks
            ],
            "artifacts": [
                {"when_minutes": round((a.ts - now).total_seconds() / 60, 1), "kind": a.kind, "source": a.source}
                for a in plan_artifacts(self.world, incident, now, self._artifact_rng(label))
            ],
        }

    def _starts_in(self, fault: Fault, now: datetime) -> float:
        """Minutes from `now` until a fault begins: its offset, plus the wait for the next bucket boundary if it starts on one.

        A dip that begins on the boundary fills the first bucket and ends with it, so the alert (a bucket is final five
        minutes after it closes) comes after the dip is over and the next bucket is clean. Begun mid-bucket, it would spoil
        two."""
        if not fault.align_to_bucket:
            return fault.start_offset_minutes
        size = self.world.spec.shop.time.bucket_minutes
        into = (now.minute % size) * 60 + now.second + now.microsecond / 1e6
        return fault.start_offset_minutes + (0.0 if into == 0 else (size * 60 - into) / 60)

    def _steps(self, fault: Fault, label: str) -> list[Step]:
        return plan_fault(self.world, fault, label)

    # ------------------------------------------------------------------------------------------------------------------ injecting
    def inject(self, label: str, set_name: str = "live", incident: Incident | None = None) -> dict:
        """Make this incident happen now. `incident` is for generated sets (steps 3 and 8): the checklist's are found by label."""
        incident = incident or self.incident(label)
        with self.world.lock:
            if self.active():
                raise IncidentActive(f"an incident is in progress ({len(self.truth.injections(open_only=True))} injections open)")
            now = self.clock.now()
            previous = self.world.telemetry.last_episode()
            if previous and previous[2] == "reset":
                elapsed = (now - datetime.fromisoformat(previous[1]).replace(tzinfo=now.tzinfo)).total_seconds()
                settle_seconds = INJECTION_SETTLE_MINUTES * 60
                if elapsed < settle_seconds:
                    raise IncidentActive(
                        f"previous alert is settling; wait {max(1, int((settle_seconds - elapsed + 59) // 60))} more minute(s) "
                        "after reset before injecting another fault"
                    )
            truth_id = self.truth.add_incident(
                label,
                incident.kind,
                incident.truth.causes,
                [f.slice.label() for f in incident.faults],
                incident.target_kpi_drop,
                json.dumps(incident.fingerprint()),
                set_name,
                now,
            )
            for quirk in incident.quirks:  # before any logged change: a change-log gap must be able to hide the fault's entry
                start = now + timedelta(minutes=quirk.start_offset_minutes)
                QUIRK_KNOBS[quirk.kind](self.world, start, start + timedelta(minutes=quirk.duration_minutes))
            for decoy in incident.decoys:
                self._decoy(decoy)
            for fault in incident.faults:
                wait = self._starts_in(fault, now)
                if wait <= 0:
                    self._run_fault(truth_id, fault, label)
                else:
                    self.truth.schedule(
                        truth_id, now + timedelta(minutes=wait), "fault", {"fault": fault.model_dump(), "label": label}
                    )
            planned = self._publish_artifacts(truth_id, label, incident, now)
            episode_id = self.world.telemetry.record_episode("inject")
        return {"truth_id": truth_id, "label": label, "artifacts": planned,
                "scheduled": len(self.truth.pending(truth_id)), "episode_id": episode_id}

    def _in_progress(self, incident_id: str | None = None, ignoring: int | None = None) -> bool:
        """True while a fault is in effect, still to start, or still to recover (a pending artifact does not count)."""
        work = [p for p in self.truth.pending(incident_id) if p["action"] in ("fault", "recover") and p["id"] != ignoring]
        return bool(work or self.truth.injections(incident_id, open_only=True))

    def active(self) -> bool:
        return self._in_progress()

    def _decoy(self, decoy: Decoy) -> None:
        """A harmless earlier change-log entry. A ranker setting change is real (and harmless); the others are only logged."""
        when, author = self.clock.now() - timedelta(minutes=decoy.minutes_before_onset), AUTHORS.get(decoy.type, DEFAULT_AUTHOR)
        if decoy.changes:
            self.world.ranker_new_version(decoy.changes, None, author, decoy.text, ts=when)
        else:
            self.world.telemetry.publish_change(decoy.type, decoy.service or decoy.type, None, None, author, decoy.text, ts=when)

    def _run_fault(self, truth_id: str, fault: Fault, label: str) -> None:
        now, injections = self.clock.now(), []
        for step in self._steps(fault, label):
            applied = step.run(self.world)
            injections.append(
                self.truth.add_injection(truth_id, applied.knob, fault.kind, applied.knobs, applied.undo, applied.change_id, now)
            )
        if fault.duration_minutes:
            self.truth.schedule(truth_id, now + timedelta(minutes=fault.duration_minutes), "recover", {"injections": injections})

    def _publish_artifacts(self, truth_id: str, label: str, incident: Incident, now) -> int:
        planned = plan_artifacts(self.world, incident, now, self._artifact_rng(label))
        for artifact in planned:
            artifact_key = artifact_id(self.truth.next_artifact_number())
            self.truth.add_artifact_truth(artifact_key, truth_id, artifact.group, artifact.role, artifact.cause)
            fields = {"id": artifact_key, "kind": artifact.kind, "source": artifact.source, "text": artifact.text}
            if artifact.ts <= now:
                self.world.telemetry.publish_artifact(artifact_key, artifact.ts, artifact.kind, artifact.source, artifact.text)
            else:  # not published before it exists: readers never see a row from the future
                self.truth.schedule(truth_id, artifact.ts, "artifact", {**fields, "ts": artifact.ts.isoformat()})
        return len(planned)

    # --------------------------------------------------------------------------------------------------------------- scheduling
    def tick(self) -> int:
        """Do everything that is due (delayed faults, recoveries, artifacts) and return how many. Called about once a second."""
        done = 0
        for item in self.truth.due(self.clock.now()):
            try:
                self._do(item)
                self.truth.finish(item["id"])
                done += 1
            except Exception:
                log.exception("scheduled %s failed", item["action"])
                self.truth.finish(item["id"], "failed")
        return done

    def _do(self, item: dict) -> None:
        payload, world = item["payload"], self.world
        with world.lock:
            if item["action"] == "fault":
                self._run_fault(item["incident_id"], Fault.model_validate(payload["fault"]), payload["label"])
            elif item["action"] == "recover":
                for injection_id in payload["injections"]:
                    row = self.truth.injection(injection_id)
                    faults.recover(world, Applied(row["knob"], row["undo"], row["change_id"], row["knobs"]))
                    self.truth.end_injection(injection_id, self.clock.now())
                if not self._in_progress(item["incident_id"], ignoring=item["id"]):
                    self.truth.end_incident(item["incident_id"], self.clock.now())
            elif item["action"] == "artifact":
                world.telemetry.publish_artifact(
                    payload["id"], datetime.fromisoformat(payload["ts"]), payload["kind"], payload["source"], payload["text"]
                )

    # ------------------------------------------------------------------------------------------------------------------ resetting
    def reset(self) -> dict:
        """Back to the baseline shop. Open injections and incidents are marked ended now; what was scheduled is cancelled."""
        with self.world.lock:
            now = self.clock.now()
            self.world.reset()
            ended = self.truth.injections(open_only=True)
            for injection in ended:
                self.truth.end_injection(injection["id"], now)
            for marker in self.truth.markers():
                if marker["end"] is None:
                    self.truth.end_incident(marker["id"], now)
            cancelled = self.truth.cancel_pending()
            self.world.telemetry.record_episode("reset")
            return {"reset": True, "ended_injections": len(ended), "cancelled": cancelled,
                    "settling_minutes": INJECTION_SETTLE_MINUTES}

    def markers(self) -> list[dict]:
        return self.truth.markers()
