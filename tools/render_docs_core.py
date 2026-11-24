"""Shared parts of tools/render_docs.py: the artifact reader (Context), the table helpers, and the pending-message wording."""

import json
import re
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from rca.harness import report as hreport  # noqa: E402
from rca.harness.metrics import compute_metrics  # noqa: E402

COMMANDS = {
    "dev": "uv run rca eval-run --split dev --system rules   (then prompt, agent-no-rag, agent when they exist)",
    "heldout": "the guarded held-out run (task T26): uv run rca eval-run --split heldout --system <SYS> --confirmed-by <name>",
    "retrieval": "uv run python -m rca.rag.ablation --queries <retrieval queries> --out data/eval/retrieval_ablation.json",
    "judge": "the judge calibration (rca.harness.judge.calibration_report, T12 and T26) writes data/eval/judge_agreement.json",
    "ui": "the harness step that writes this metrics file (docs/review/streams/d3.md, 'Artifacts the harness must write')",
    "failures": "the harness failure log (tools/render_failure_log.py reads it)",
    "db": "an investigation or eval run that uses the gateway (the table is written by rca.llm.gateway.CallLog)",
    "prompting": "the prompting-strategy runs on dev (task T24)",
    "ladder": "the context-ablation runs on dev (task T25)",
    "guardrails": "uv run python tools/run_guardrail_probes.py",
}
LIMITS = (  # published endpoint limits (learner guide, repeated in docs/review/ENDPOINT_CHECK.md); not verified by this tool
    ("active requests per key (whole team)", "1"),
    ("requests per minute", "60"),
    ("tokens, prompt plus answer", "8,192"),
    ("`max_tokens`", "1 to 1,024"),
)
EFFECT_KEYS = ("pass_rate", "top1")


def pending(what: str, command: str) -> str:
    return f"pending: `{what}` is missing. Produce it with: {command}"


def demote(text: str) -> str:
    return re.sub(r"^(#+) ", r"##\1 ", text, flags=re.M)


def num(value, digits: int = 3) -> str:
    return "n/a" if value is None else f"{value:.{digits}f}"


def ui_cell(entry: dict | None) -> str:
    if not entry or entry.get("value") is None:
        return "not measured"
    text = num(entry["value"])
    if entry.get("ci_low") is not None and entry.get("ci_high") is not None:
        text += f" [{num(entry['ci_low'])}, {num(entry['ci_high'])}]"
    return text + (f", n={entry['n']}" if entry.get("n") is not None else "")


class Context:
    """The artifacts of one render. Every reader returns None when the artifact is absent."""

    def __init__(self, root: Path, data: Path):
        self.root, self.data = Path(root), Path(data)
        self.cache: dict = {}

    def memo(self, key, make):
        if key not in self.cache:
            self.cache[key] = make()
        return self.cache[key]

    def json(self, path: Path):
        return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None

    def artifact(self, *candidates: str):
        """The first JSON file that exists among ``candidates`` (paths under the data folder, or ``repo:<path>`` under the root)."""
        for candidate in candidates:
            base, rel = (self.root, candidate[5:]) if candidate.startswith("repo:") else (self.data, candidate)
            found = self.memo(("artifact", str(base / rel)), lambda b=base, r=rel: self.json(b / r))
            if found is not None:
                return found
        return None

    def ui(self, name: str):
        return self.memo(("ui", name), lambda: self.json(self.data / "reports" / "eval" / f"{name}.json"))

    def ui_metric(self, name: str, metric: str):
        data = self.ui(name)
        return ((data or {}).get("metrics") or {}).get(metric)

    def ladder(self):
        return self.memo("ladder", lambda: self.json(self.data / "reports" / "eval" / "context_ladder.json"))

    def runs(self):
        return self.memo("runs", lambda: hreport.find_runs(self.data / "eval" / "runs"))

    def metrics(self, run: dict) -> dict:
        return self.memo(("m", str(run["path"])), lambda: compute_metrics(run["rows"]))

    def best(self, system: str):
        """The run used for claims: the first held-out run if there is one, else the dev run."""
        candidates = [r for r in self.runs() if r["system"] == system]
        for pick in (lambda r: r["split"] == "heldout" and r["name"] == "heldout-run-1", lambda r: r["split"] == "dev"):
            found = [r for r in candidates if pick(r)]
            if found:
                return found[0]
        return None

    def llm_rows(self):
        return self.memo("llm", self._read_llm)

    def _read_llm(self):
        path = self.data / "investigator.db"
        if not path.is_file():
            return None
        try:
            with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as db:
                db.row_factory = sqlite3.Row
                cols = {r[1] for r in db.execute("PRAGMA table_info(llm_calls)")}
                if not cols:
                    return None
                want = [
                    c
                    for c in (
                        "investigation_id",
                        "purpose",
                        "prompt_tokens",
                        "completion_tokens",
                        "queue_ms",
                        "wire_ms",
                        "outcome",
                        "max_tokens",
                        "ladder",
                        "cache_hit",
                    )
                    if c in cols
                ]
                rows = [dict(r) for r in db.execute(f"SELECT {', '.join(want)} FROM llm_calls ORDER BY id")]
        except sqlite3.Error:
            return None
        for row in rows:
            row.setdefault("cache_hit", 0)
            row.setdefault("max_tokens", None)
            row.setdefault("ladder", None)
        return rows


def table(header: list[str], rows: list[list[str]]) -> str:
    return hreport.table(header, rows)
