"""The failure log of the single-prompt baseline: how a small model breaks, counted for `tools/render_failure_log.py`.

Each failure the baseline sees is one row of ``failures.jsonl`` in the run folder, in the format `rca.safety.render` reads
(``item_id, system, split, class, summary, evidence_id, confirmed``) plus a finer ``kind`` and the strategy.
``failure_counts.json``
holds the counts by kind. A kind that was repaired or retried (the item may still be answered) is logged as well: a model that
needs a retry on 1 reply in 5 is a finding even if every item ends up with an answer. Nothing here holds a prompt or a
model reply:
a summary is a short reason that names no content beyond ids from the evidence.

The failure classes are those of `rca.safety.render.CLASSES`; every kind maps to one.
"""

import json
from collections import Counter
from pathlib import Path

KINDS: dict[str, tuple[str, str]] = {  # kind -> (failure class, meaning)
    "invalid_json": ("F4", "the reply is not JSON (also after one mechanical repair)"),
    "extra_prose": ("F4", "JSON with text, a fence or a trailing comma around it; repaired once and used"),
    "wrong_keys": ("F4", "JSON with a missing, extra or mistyped key, or a value outside the allowed set"),
    "unknown_outcome": ("F4", "an outcome that is not one of the four the harness knows"),
    "truncated_or_unseen": ("F4", "an invalid reply that never reached the validator (cut off at max_tokens)"),
    "unknown_cause": ("F5", "a cause id that is not one of the seven in the catalog"),
    "invented_evidence_id": ("F5", "an evidence id that is not in this incident's evidence"),
    "uncited_cause": ("F5", "a cause named with no evidence id"),
    "context_trimmed": ("F2c", "few-shot examples were dropped to fit the prompt limit"),
    "context_overflow": ("F2c", "the prompt does not fit the window even without examples; no call was made"),
    "budget_exhausted": ("F6", "the call limit ended the item before a valid answer"),
    "no_valid_answer": ("F4", "every attempt failed validation; the item is answered 'inconclusive' and not completed"),
}


class FailureLog:
    """Counts failures in memory and, with a folder, appends each to ``failures.jsonl`` as it happens (a run can resume)."""

    def __init__(self, folder: Path | None = None, system: str = "prompt", strategy: str = ""):
        self.folder = Path(folder) if folder else None
        self.system, self.strategy = system, strategy
        self.counts: Counter[str] = Counter()
        if self.folder:
            self.folder.mkdir(parents=True, exist_ok=True)
            self._load_counts()

    def _load_counts(self) -> None:
        path = self.folder / "failures.jsonl"  # type: ignore[union-attr]
        if path.is_file():
            self.counts.update(json.loads(line)["kind"] for line in path.read_text(encoding="utf-8").splitlines() if line.strip())

    def record(self, kind: str, item_id: str, split: str, summary: str, evidence_id: str | None = None) -> dict:
        if kind not in KINDS:
            raise ValueError(f"unknown failure kind {kind!r}")
        row = {
            "item_id": item_id, "system": self.system, "split": split, "class": KINDS[kind][0], "kind": kind,
            "strategy": self.strategy, "summary": f"{kind}: {summary}"[:240], "evidence_id": evidence_id, "confirmed": False,
        }  # fmt: skip
        self.counts[kind] += 1
        if self.folder:
            with (self.folder / "failures.jsonl").open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(row, sort_keys=True) + "\n")
            self.write_counts()
        return row

    def write_counts(self) -> None:
        if self.folder:
            by_class = Counter()
            for kind, number in self.counts.items():
                by_class[KINDS[kind][0]] += number
            data = {
                "by_kind": dict(sorted(self.counts.items())),
                "by_class": dict(sorted(by_class.items())),
                "strategy": self.strategy,
            }
            (self.folder / "failure_counts.json").write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
