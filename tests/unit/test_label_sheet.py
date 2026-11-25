"""tools/label_sheet.py: parsing the six marks, resuming, and leaving the sheet's other columns intact."""

import csv
import importlib.util
from pathlib import Path

from rca.harness.review import COLUMNS

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("label_sheet", ROOT / "tools" / "label_sheet.py")
tool = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tool)


def write(path: Path, count: int) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS)
        writer.writeheader()
        for i in range(count):
            row = dict.fromkeys(COLUMNS, "")
            row.update(
                review_id=f"r{i}", outcome="cause_list", report="line one\nline two",
                evidence='[E1] E1 x\n<untrusted source="E1">t</untrusted> | [E2] E2 y',
            )
            writer.writerow(row)


def test_marks_parse_and_a_dash_is_not_applicable():
    assert tool.parse_answer("1 1 - 1 1 1") == ["1", "1", "", "1", "1", "1"]
    assert tool.parse_answer("1,0,1,0,1,0") == ["1", "0", "1", "0", "1", "0"]
    assert tool.parse_answer("1 1 1") is None and tool.parse_answer("1 1 2 1 1 1") is None and tool.parse_answer("") is None


def test_evidence_is_split_per_item_without_quarantine_tags():
    assert tool.clean_evidence('[E1] E1 x <untrusted source="E1">t</untrusted> | [E2] E2 y') == ["[E1] E1 x t", "[E2] E2 y"]


def test_labelling_saves_each_answer_and_resumes(tmp_path, monkeypatch):
    sheet = tmp_path / "rater_a.csv"
    write(sheet, 3)
    answers = iter(["1 0 - 1 1 0", "q"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
    assert tool.label(sheet) == 0
    _, rows = tool.load(sheet)
    assert [r["J1"] for r in rows] == ["1", "", ""] and rows[0]["J3"] == "" and rows[0]["would_act"] == "0"
    assert rows[0]["report"] == "line one\nline two"  # the other columns are untouched
    answers = iter(["bad input", "1 1 1 1 1 1", "0 0 0 0 0 0"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
    assert tool.label(sheet) == 0
    _, rows = tool.load(sheet)
    assert [r["would_act"] for r in rows] == ["0", "1", "0"]


def test_review_keeps_with_enter_and_changes_with_new_marks(tmp_path, monkeypatch):
    sheet = tmp_path / "rater_a.csv"
    write(sheet, 2)
    answers = iter(["1 1 1 1 1 1", "1 1 1 1 1 1"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
    tool.label(sheet)
    answers = iter(["", "0 0 - 1 1 0"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
    assert tool.review(sheet) == 0
    _, rows = tool.load(sheet)
    assert [r["J1"] for r in rows] == ["1", "0"] and rows[1]["J3"] == "" and rows[1]["would_act"] == "0"
