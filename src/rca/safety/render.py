# ruff: noqa: E501
"""Render report tables from evaluation artifacts, so no number in a report is typed by hand (T21).

Input formats (JSON lines or JSON, written by the harness; every field not listed is ignored):

failures.jsonl   one row per failed held-out or dev item:
    {"item_id": "H-014", "system": "agent", "split": "heldout", "class": "F1".."F7" | "F2c", "summary": "one line, no secrets",
     "evidence_id": "E3" | null, "confirmed": true|false}      # confirmed: a human confirmed the code's pre-label
prompting.json   {"strategies": [{"name": "zero-shot", "n_items": 20, "calls": 160, "tokens": 120000, "synthetic": true,
     "metrics": {"top1": {"value": 0.55, "ci_low": 0.33, "ci_high": 0.75, "n": 20}, ...}}, ...]}
guardrails.json  the output of tools/run_guardrail_probes.py (offline code-layer results) or the live equivalent.
"""

import json
from collections import Counter
from pathlib import Path

from rca.safety import pii, secrets

CLASSES = {
    "F1": "wrong tool or plan",
    "F2": "misread evidence (labeler)",
    "F2c": "context lost (trim or digest dropped it)",
    "F3": "wrong ranking or attribution",
    "F4": "invalid output",
    "F5": "unsupported claim",
    "F6": "budget or loop",
    "F7": "retrieval miss (a cited or needed document was not in the top-k)",
}


def _clean(text: object) -> str:
    return pii.scrub(secrets.redact(str(text)))[0].replace("|", "/").replace("\n", " ")


def _cell(metric: dict | None) -> str:
    if not metric or metric.get("value") is None:
        return "not measured"
    value = f"{metric['value']:.3f}"
    if metric.get("ci_low") is not None and metric.get("ci_high") is not None:
        value += f" ({metric['ci_low']:.3f} to {metric['ci_high']:.3f})"
    return value + (f", n={metric['n']}" if metric.get("n") is not None else "")


def load_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]


def failure_log_markdown(rows: list[dict]) -> str:
    if not rows:
        return "_No failures recorded: there is no failure log yet, so no failure counts are reported._\n"
    unknown = sorted({r.get("class", "") for r in rows} - set(CLASSES))
    if unknown:
        raise ValueError(f"unknown failure classes: {unknown}")
    counts = Counter(r["class"] for r in rows)
    confirmed = sum(1 for r in rows if r.get("confirmed"))
    out = ["| class | meaning | count |", "|---|---|---|"]
    out += [f"| {c} | {CLASSES[c]} | {counts.get(c, 0)} |" for c in CLASSES]
    out += [f"| total |  | {len(rows)} |", "", f"Human-confirmed pre-labels: {confirmed} of {len(rows)}.", ""]
    out += ["| item | system | split | class | summary | evidence | confirmed |", "|---|---|---|---|---|---|---|"]
    for r in sorted(rows, key=lambda r: (r["class"], str(r.get("item_id")))):
        out.append(
            f"| {_clean(r.get('item_id'))} | {_clean(r.get('system', ''))} | {_clean(r.get('split', ''))} | {r['class']} | "
            f"{_clean(r.get('summary', ''))} | {_clean(r.get('evidence_id') or '')} | {'yes' if r.get('confirmed') else 'no'} |"
        )
    return "\n".join(out) + "\n"


def prompting_table_markdown(data: dict) -> str:
    strategies = data.get("strategies", [])
    if not strategies:
        return "_No prompting-strategy runs recorded yet, so no comparison is reported._\n"
    names = sorted({m for s in strategies for m in s.get("metrics", {})})
    head = ["strategy", "items", "calls", "tokens", *names]
    out = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for s in strategies:
        cells = [_clean(s["name"]), str(s.get("n_items", "")), str(s.get("calls", "")), str(s.get("tokens", ""))]
        cells += [_cell(s.get("metrics", {}).get(m)) for m in names]
        out.append("| " + " | ".join(cells) + " |")
    note = (
        "Synthetic shop data; intervals are paired-bootstrap where reported."
        if all(s.get("synthetic", True) for s in strategies)
        else ""
    )
    return "\n".join(out) + "\n" + (f"\n{note}\n" if note else "")


def guardrails_markdown(data: dict) -> str:
    rows = data.get("probes", [])
    if not rows:
        return "_No guardrail probe run recorded._\n"
    out = ["| probe | items | passed | failed ids | source |", "|---|---|---|---|---|"]
    for r in rows:
        out.append(
            f"| {_clean(r['probe'])} | {r['n']} | {r['passed']} | {_clean(', '.join(r['failed']) or 'none')} | {_clean(r.get('source', ''))} |"
        )
    return "\n".join(out) + "\n"
