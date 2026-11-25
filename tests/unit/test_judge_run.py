"""tools/judge_run.py: which outputs the judge sees, and the agreement report from filled sheets (no model call)."""

import csv
import importlib.util
import json
from pathlib import Path

from rca.harness.review import COLUMNS

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("judge_run", ROOT / "tools" / "judge_run.py")
tool = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tool)


def sheet(path: Path, rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows({**dict.fromkeys(COLUMNS, ""), **row} for row in rows)


def test_document_hides_truth_and_keeps_report_and_evidence():
    output = {"item_id": "GH-01", "system": "agent", "report": "r", "confidence": "High", "truth": "secret",
              "trace": {"evidence": [{"id": "e1", "text": "t"}]}}
    document = tool.document_for(output)
    assert set(document) == {"item_id", "system", "report", "confidence", "evidence", "evidence_missing"}
    assert document["evidence"] == [{"id": "e1", "text": "t"}]


def test_sheet_ids_are_unique_in_sheet_order(tmp_path):
    sheet(tmp_path / "rater_a.csv", [{"review_id": "x"}, {"review_id": "y"}])
    sheet(tmp_path / "rater_b.csv", [{"review_id": "y"}, {"review_id": "z"}])
    assert tool.sheet_ids(tmp_path) == ["x", "y", "z"]


def test_score_reports_agreement_per_item(tmp_path):
    key = {f"r{i}": {"run": "run", "system": "agent", "item_id": f"GH-{i:02d}"} for i in range(8)}
    (tmp_path / "key.json").write_text(json.dumps(key), encoding="utf-8")
    marks = [1, 0, 1, 1, 0, 1, 0, 1]
    rows = [{"review_id": f"r{i}", "J1": str(m)} for i, m in enumerate(marks)]
    sheet(tmp_path / "rater_a.csv", rows)
    sheet(tmp_path / "rater_b.csv", rows)
    judged = [
        {"item_id": f"GH-{i:02d}", "system": "agent", "scores": {"J1": bool(m)}, "sources": {}, "order": ["J1"], "invalid": False}
        for i, m in enumerate(marks)
    ]
    (tmp_path / "judged.jsonl").write_text("".join(json.dumps(j) + "\n" for j in judged), encoding="utf-8")
    report = tool.score(tmp_path, tmp_path / "out.json")
    assert report["judge_vs_human"]["J1"]["raw_agreement"] == 1.0
    assert report["judge_vs_human"]["J1"]["decision"] == "usable"
    assert report["human_vs_human"]["J1"]["n"] == 8
    assert report["n_outputs_judged"] == 8 and (tmp_path / "out.json").is_file()


def test_a_single_rater_sheet_is_enough(tmp_path):
    sheet(tmp_path / "rater_a.csv", [{"review_id": "x"}, {"review_id": "y"}])
    assert tool.sheet_ids(tmp_path) == ["x", "y"]
