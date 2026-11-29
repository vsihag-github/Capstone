"""File formats the harness expects from the gold-data stream (S1) and from the systems under test.

S1 writes these; S3 reads them. Every field is documented here so both sides can check against one place. Gold data is synthetic.

Layout under the evaluation folder (default ``data/eval``)::

    gold/incidents.jsonl    one IncidentItem per line (what a system may see)
    truth/incidents.jsonl   one TruthRow per line (sealed; read only by the scorer)
    MANIFEST.json           {"files": {relative path: sha256}, "root_hash": sha256 of the sorted "path:sha" lines}
    gold/retrieval_queries.jsonl   one RetrievalQuery per line (see rca.rag.eval_v2)
"""

import hashlib
import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Split = Literal["dev", "heldout"]
Family = Literal["single_numeric", "single_text", "compound", "outside", "transient", "missing"]
PassRule = Literal["top1_is_cause", "multi_top3", "label"]
Outcome = Literal["cause_list", "inconclusive", "no_confirmed_drop", "not_yet_confirmable"]
Confidence = Literal["High", "Medium", "Low"]

SINGLE_FAMILIES = ("single_numeric", "single_text")
ABSTAIN_FAMILIES = ("outside", "transient", "missing")  # the "no knowable cause" family: abstaining is the right answer
STEP_CAP = 10  # Track B: at most 10 agent steps per query (a step is one LLM call)
GOLD_FILE, TRUTH_FILE, MANIFEST_FILE = "gold/incidents.jsonl", "truth/incidents.jsonl", "MANIFEST.json"


class IncidentItem(BaseModel):
    """What a system is allowed to see about one gold incident. Extra fields (snapshot path, seed) pass through untouched."""

    model_config = ConfigDict(extra="allow")
    item_id: str
    split: Split
    family: Family
    pass_rule: PassRule


class TruthRow(BaseModel):
    """The sealed answer. ``shares`` and ``same_stage`` matter only for compound items; cause-less items have no causes."""

    model_config = ConfigDict(extra="allow")
    item_id: str
    causes: list[str] = Field(default_factory=list)
    expected_outcome: Outcome
    shares: dict[str, float] | None = None
    same_stage: bool = False  # same-stage pairs are "not determined": multi_top3 still applies; the share error is not scored
    share_spread: float | None = None  # compounds: the Shapley share's spread across the three Lab seeds (the noise floor)
    decisive_artifact: str | None = None  # text-decisive items: the artifact the system must cite
    decisive_artifact_groups: list[str] = Field(default_factory=list)  # S1 names groups; the runner resolves them to artifact ids
    decisive_evidence: list[str] = Field(default_factory=list)  # evidence ids the labeler must read as supporting the cause
    critical_tools: list[str] = Field(default_factory=list)  # tools that bear on a critical signal (for the F1 pre-label)


class RankedCause(BaseModel):
    cause: str
    share: float | None = None
    confidence: Confidence | None = None


class SystemOutput(BaseModel):
    """One system's answer for one item, plus what it cost. ``trace`` is optional and feeds the failure taxonomy."""

    model_config = ConfigDict(extra="allow")
    item_id: str
    system: str
    outcome: Outcome
    ranked: list[RankedCause] = Field(default_factory=list)
    confidence: Confidence | None = None
    cited_artifacts: list[str] = Field(default_factory=list)
    steps: int = 0
    tool_calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    wall_seconds: float = 0.0
    completed: bool = True
    cap_hit: bool = False
    report: str | None = None
    trace: dict | None = None
    error: str | None = None


def sha256_file(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def root_hash(files: dict[str, str]) -> str:
    """The manifest root in S1's convention (`freeze.manifest_of`): SHA-256 of sorted ``path digest`` lines."""
    return hashlib.sha256("\n".join(f"{name} {digest}" for name, digest in sorted(files.items())).encode()).hexdigest()


def read_jsonl(path: Path) -> list[dict]:
    path = Path(path)
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(row, sort_keys=True) + "\n" for row in rows), encoding="utf-8")


def append_jsonl(path: Path, row: dict) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(row, sort_keys=True) + "\n")


def load_items(eval_dir: Path, split: Split) -> list[IncidentItem]:
    """The gold incidents of one split; S1's frozen format and the plain format are both read (see `rca.harness.gold`)."""
    from rca.harness import gold

    return gold.load_items(eval_dir, split)


def load_truth(eval_dir: Path) -> dict[str, TruthRow]:
    from rca.harness import gold

    return gold.load_truth(eval_dir)
