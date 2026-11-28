"""Worlds for the evaluation runner: what a system under test is allowed to see (task G3).

A real investigator is handed an alarm and the shop's published data; it is never told the family of the incident, the pass rule,
the injected fault, the effects, the seed, the scenario card or the sealed truth. The runner therefore builds the world with
`rca.harness.snapshot` (the history once, then one throwaway world per item) and hands the system a request of exactly four keys::

    {"item_id": ..., "split": ..., "world": WorldHandle, "context": IncidentContext}

* ``world`` opens the read-only tool context (`rca.tools.ToolContext`) over the world's telemetry, as the live investigator does;
* ``context`` is the incident context as the detector produced it (onset, trigger bucket, slices, started), built the way
  `agent/queue.py` builds it from the detector's incident row and alarms.

The world's sealed truth store (`truth.db`, written by the real operator) is moved out of the world folder before the system runs;
the runner reads from it only the ids of the decisive text artifacts, so the scorer can check a citation (`sealed`).
Items without a world (text-only fakes in tests) get ``{"item_id", "split"}`` only.
"""

import shutil
import sqlite3
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

from rca.core.config import get_settings
from rca.core.spec import Spec, load_spec
from rca.detector.incidents import IncidentManager
from rca.detector.monitors import build_monitors
from rca.detector.store import Store
from rca.harness.generate import GoldSpec
from rca.harness.schema import IncidentItem
from rca.harness.snapshot import FAULT_HOUR, BuiltWorld, build_base, build_world
from rca.tools import IncidentContext, ToolContext

SEALED_FILES = ("truth.db", "truth.db-wal", "truth.db-shm", "world.db", "world.db-wal", "world.db-shm")
REQUEST_KEYS = ("item_id", "split", "world", "context")


@dataclass
class WorldHandle:
    """A read-only view of one world: a data folder and the detector's exclusion rule; nothing about the incident's cause."""

    data_dir: Path
    spec: Spec
    as_of: datetime
    excluded: object = field(repr=False, default=None)
    corpus_path: Path | None = None  # the shared, read-only document index (data/corpus.db); a world folder never holds one

    def tool_context(self, context: IncidentContext) -> ToolContext:
        """A fresh read-only tool context (the caller closes ``.telemetry``)."""
        more = {"excluded": self.excluded} if self.excluded else {}
        tools = ToolContext.open(self.data_dir, self.spec, self.as_of, context, **more)
        if tools.corpus_path is None and self.corpus_path is not None:
            tools.corpus_path = self.corpus_path  # else `search_docs` says "retrieval unavailable" and the agent has no RAG
        return tools


def incident_context(incident: dict, alarms: list[dict]) -> IncidentContext:
    """The incident context exactly as `agent/queue.collect_pending` builds it from the detector's row and its alarms."""
    primary = min(alarms, key=lambda alarm: (alarm["alarm_time"], -alarm["s"], alarm["monitor"]))["monitor"] if alarms else None
    slices = tuple(entry["name"] for entry in incident["slices"] if entry["kind"] == "monitor")
    return IncidentContext(
        onset=datetime.fromisoformat(incident["estimated_onset"]),
        trigger_bucket=datetime.fromisoformat(incident["trigger_bucket"]) if incident["trigger_bucket"] else None,
        slices=((primary,) + tuple(name for name in slices if name != primary)) if primary else slices,
        started=datetime.fromisoformat(incident["opened_at"]),
    )


def decisive_artifact_ids(truth_db: Path, incident_label: str, groups: list[str]) -> list[str]:
    """Ids of the world's text artifacts whose sealed group is a decisive one (read by the runner only, never by a system)."""
    if not groups or not truth_db.is_file():
        return []
    db = sqlite3.connect(f"file:{truth_db}?mode=ro", uri=True)
    try:
        rows = db.execute("SELECT artifact_id, grp FROM artifact_truth ORDER BY artifact_id").fetchall()
    finally:
        db.close()
    return [artifact_id for artifact_id, group in rows if group in groups]


def detection_record(incidents: list[dict], fault_onset: datetime) -> dict:
    """Whether the detector raised an incident in this world, and the minutes from the fault onset to the first one's opening.

    Read from the world's own incident records (the detector's output), never from the sealed truth; only the scorer sees it.
    The onset is the simulator's fixed fault time (`snapshot.FAULT_HOUR` after the history), the same for every gold world.
    """
    if not incidents:
        return {"detected": False, "alert_delay_minutes": None}
    opened = min(datetime.fromisoformat(row["opened_at"]).replace(tzinfo=None) for row in incidents)
    return {"detected": True, "alert_delay_minutes": (opened - fault_onset.replace(tzinfo=None)).total_seconds() / 60.0}


@dataclass
class Opened:
    """What the runner holds for one item: the request for the system, and what only the scorer may know."""

    request: dict
    sealed: dict


class WorldProvider:
    """Builds the shared base once, then one throwaway world per item."""

    def __init__(
        self, base: Path | None = None, spec: Spec | None = None, corpus: Path | None = None, require_corpus: bool = False
    ) -> None:
        self.spec = spec or load_spec()
        index = Path(corpus) if corpus else get_settings().data_dir / "corpus.db"
        self.corpus = index if index.is_file() else None
        if require_corpus and self.corpus is None:
            raise FileNotFoundError(f"the Full agent needs the document index {index}: build it first (rca build-corpus)")
        self._owned = None
        if base is None:
            self._owned = tempfile.TemporaryDirectory(prefix="rca-base-")
            base = build_base(Path(self._owned.name) / "base", self.spec)
        self.base = Path(base)

    def close(self) -> None:
        if self._owned:
            self._owned.cleanup()
            self._owned = None

    @contextmanager
    def open(self, item: IncidentItem) -> Iterator[Opened]:
        gold = GoldSpec.model_validate(item.model_extra["gold"])
        truth_groups = [a.group for a in gold.incident.artifacts if a.group.startswith("rel_")]
        # two unrelated folders: the world a system may walk (its parent holds nothing else), and the sealed files
        with (
            tempfile.TemporaryDirectory(prefix="rca-world-") as parent,
            tempfile.TemporaryDirectory(prefix="rca-sealed-") as sealed,
        ):
            built = build_world(gold, self.base, Path(parent) / "world", self.spec)
            yield self._hand_over(item, built, Path(sealed), truth_groups)

    def _hand_over(self, item: IncidentItem, built: BuiltWorld, sealed_dir: Path, groups: list[str]) -> Opened:
        truth_db = built.folder / "truth.db"
        decisive = decisive_artifact_ids(truth_db, item.item_id, groups)
        for name in SEALED_FILES:  # sealed truth and shop state leave before a system looks
            if (built.folder / name).exists():
                shutil.move(built.folder / name, sealed_dir / name)
        context = None
        if built.incidents:
            first = min(built.incidents, key=lambda row: row["id"])
            context = incident_context(first, built.alarms[first["id"]])
        monitors, cells = build_monitors(self.spec.thresholds), self.spec.shop.cells()
        manager = IncidentManager(Store(built.folder / "investigator.db"), cells, monitors)
        handle = WorldHandle(built.folder, self.spec, built.end, manager.excluded, self.corpus)
        request = {"item_id": item.item_id, "split": item.split, "world": handle, "context": context}
        detection = detection_record(built.incidents, built.start + timedelta(hours=FAULT_HOUR))
        return Opened(request, {"decisive_artifacts": decisive, "world_digest": built.digest, **detection})
