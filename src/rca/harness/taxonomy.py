"""Failure taxonomy (EVAL_PLAN 2.5): code pre-labels every failed item F1-F7 (and F2c) from its trace; a human confirms.

Proposed class names, to align with the design pack: F1 wrong tool or plan, F2 misread evidence (labeler), F2c context lost
(trim or digest dropped it), F3 wrong ranking or attribution, F4 invalid output, F5 unsupported claim, F6 budget or loop,
F7 retrieval miss (a document the answer cites or needs is not in the retrieved top-k). `ROLLUP` and `rollup` map the eight
classes to the template's four: retrieval miss, reasoning error, tool-call error, hallucination.

Trace fields the classifier reads (all optional; a missing field means that class cannot be decided from the trace)::

    trace = {"tools_called": [str], "steps": [{"kind": "tool", "tool": str, "args": {...}}],
             "digest_dropped": [evidence id], "labeler": [{"evidence_id": str, "label": "supports|contradicts|neutral"}],
             "claims": [{"id": str, "valid": bool}], "invalid_output": bool,
             "retrieved": [document id, as returned in the top-k], "cited_documents": [document id the answer cites],
             "needed_documents": [document id the item needs, optional]}

F7 needs ``retrieved`` in the trace (without it retrieval cannot be judged). It fires when a cited or needed document, or the
item's decisive artifact when the truth names one, is missing from ``retrieved``. Only the system's own trace and the truth row
the scorer already holds are read; a system never sees the truth.

An item can carry several labels; ``primary`` is the first in PRECEDENCE, which goes from the most mechanical cause (a cap was
hit) to the most interpretive. Items that passed are not classified. Items whose trace shows no cause stay ``unclassified``.
"""

import json
from collections import Counter
from pathlib import Path

from rca.harness.schema import STEP_CAP, TruthRow, read_jsonl

PRECEDENCE = ("F6", "F4", "F5", "F2c", "F7", "F2", "F1", "F3")
NAMES = {
    "F1": "wrong tool or plan", "F2": "misread evidence", "F2c": "context lost", "F3": "wrong ranking or attribution",
    "F4": "invalid output", "F5": "unsupported claim", "F6": "budget or loop", "F7": "retrieval miss",
    "unclassified": "no cause in the trace",
}
ROLLUP = (  # the template's four classes and the F-classes that roll up into each (docs/EVAL_METRICS.md section 6)
    ("retrieval miss", ("F7", "F2c")),
    ("reasoning error", ("F2", "F3")),
    ("tool-call error", ("F1", "F4", "F6")),
    ("hallucination", ("F5",)),
)
SHARE_ERROR_LIMIT = 0.10  # [T] a compound share error above this is an attribution failure
REPEAT_LIMIT = 3  # the same tool with the same arguments this many times is a loop


def rollup_class(label: str) -> str | None:
    """The template class of one F-class, or None for ``unclassified`` and unknown labels."""
    return next((name for name, members in ROLLUP if label in members), None)


def rollup(counts: dict[str, int]) -> dict[str, int]:
    """Counts per F-class (a missing class counts 0) summed into the four template classes; plus ``unclassified``."""
    total = {name: sum(counts.get(label, 0) for label in members) for name, members in ROLLUP}
    total["unclassified"] = counts.get("unclassified", 0)
    return total


def retrieval_missed(trace: dict, truth: TruthRow) -> bool:
    """F7: something the answer cites or needs is not among the retrieved top-k. Undecidable (False) without ``retrieved``."""
    if "retrieved" not in trace:
        return False
    wanted = set(trace.get("cited_documents", [])) | set(trace.get("needed_documents", []))
    if truth.decisive_artifact:
        wanted.add(truth.decisive_artifact)
    return bool(wanted - set(trace["retrieved"]))


def _repeated_calls(trace: dict) -> bool:
    tool_steps = [s for s in trace.get("steps", []) if s.get("kind") == "tool"]
    calls = [(s.get("tool"), json.dumps(s.get("args"), sort_keys=True)) for s in tool_steps]
    return any(count >= REPEAT_LIMIT for count in Counter(calls).values())


def classify_failure(output: dict, truth: TruthRow, scored: dict) -> dict:
    """The pre-label for one item. ``scored`` is the scorer's row; a passed item gets no labels."""
    if scored["passed"]:
        return {"item_id": scored["item_id"], "labels": [], "primary": None, "name": None}
    trace = output.get("trace") or {}
    found: set[str] = set()
    unfinished = not output.get("completed", True) and not output.get("error")
    if output.get("cap_hit") or output.get("steps", 0) > STEP_CAP or unfinished or _repeated_calls(trace):
        found.add("F6")
    if output.get("error") or trace.get("invalid_output"):
        found.add("F4")
    if any(claim.get("valid") is False for claim in trace.get("claims", [])):
        found.add("F5")
    decisive = set(truth.decisive_evidence)
    if decisive & set(trace.get("digest_dropped", [])):
        found.add("F2c")
    if retrieval_missed(trace, truth):
        found.add("F7")
    labels = {entry.get("evidence_id"): entry.get("label") for entry in trace.get("labeler", [])}
    if any(labels.get(evidence) in ("neutral", "contradicts") for evidence in decisive):
        found.add("F2")
    if truth.critical_tools and "tools_called" in trace and not set(truth.critical_tools) <= set(trace["tools_called"]):
        found.add("F1")
    ranked = [entry["cause"] for entry in output.get("ranked", [])]
    answered = output.get("outcome") == "cause_list" and output.get("error") is None
    wrong_order = bool(truth.causes) and answered and bool(set(truth.causes) & set(ranked)) and ranked[0] not in truth.causes
    answered_when_unknowable = scored["should_abstain"] and answered
    share_off = scored["share_abs_error"] is not None and scored["share_abs_error"] > SHARE_ERROR_LIMIT
    cause_missed = answered and (scored["top1"] is False or scored["top3_both"] is False)
    if wrong_order or answered_when_unknowable or share_off or cause_missed:
        found.add("F3")
    labels_found = [name for name in PRECEDENCE if name in found]
    if not labels_found:
        return {"item_id": scored["item_id"], "labels": [], "primary": "unclassified", "name": NAMES["unclassified"]}
    return {"item_id": scored["item_id"], "labels": labels_found, "primary": labels_found[0], "name": NAMES[labels_found[0]]}


def classify_run(run_dir: Path, truth: dict[str, TruthRow]) -> dict:
    """Pre-label every failure of a run; write ``taxonomy.jsonl`` and ``taxonomy.json`` (counts per class) beside the items."""
    run_dir = Path(run_dir)
    outputs = {row["item_id"]: row for row in read_jsonl(run_dir / "items.jsonl")}
    scored = read_jsonl(run_dir / "scored.jsonl")
    rows = [classify_failure(outputs.get(s["item_id"], {}), truth[s["item_id"]], s) for s in scored]
    failures = [row for row in rows if row["primary"] is not None]
    (run_dir / "taxonomy.jsonl").write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in failures), encoding="utf-8")
    counts = Counter(row["primary"] for row in failures)
    summary = {
        "data_label": "synthetic data; code pre-labels, a human confirms",
        "n_items": len(rows),
        "n_failures": len(failures),
        "primary_counts": {key: counts.get(key, 0) for key in (*PRECEDENCE, "unclassified")},
        "rollup_counts": rollup({key: counts.get(key, 0) for key in (*PRECEDENCE, "unclassified")}),
        "any_label_counts": {key: sum(key in row["labels"] for row in failures) for key in PRECEDENCE},
        "names": NAMES,
    }
    (run_dir / "taxonomy.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return summary
