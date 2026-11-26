"""tools/confirm_taxonomy.py: Enter accepts, a class overrides, a rerun skips what is done, the roll-up counts."""

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("confirm_taxonomy", ROOT / "tools" / "confirm_taxonomy.py")
tool = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tool)


def entry(item_id: str, prelabel: str | None) -> dict:
    return {"item_id": item_id, "prelabel": prelabel, "labels": [prelabel] if prelabel else []}


def test_enter_accepts_a_class_overrides_and_unclassified_becomes_x():
    entries = [entry("a", "F3"), entry("b", "F1"), entry("c", None), entry("d", "F6")]
    answers = iter(["", "f2c", "", "bogus", "D"])
    confirmed = tool.review_items(entries, {}, lambda e, n, t: next(answers))
    assert confirmed == {"a": "F3", "b": "F2c", "c": "X", "d": "D"}


def test_quit_keeps_progress_and_a_rerun_skips_what_is_confirmed():
    entries = [entry("a", "F3"), entry("b", "F1"), entry("c", "F6")]
    answers = iter(["", "q"])
    first = tool.review_items(entries, {}, lambda e, n, t: next(answers))
    assert first == {"a": "F3"}
    asked = []
    second = tool.review_items(entries, first, lambda e, n, t: asked.append(e["item_id"]) or "")
    assert asked == ["b", "c"] and second == {"a": "F3", "b": "F1", "c": "F6"}


def test_summary_rolls_up_to_the_four_classes_and_names_the_changed_items():
    confirmed = {"a": "F3", "b": "F2c", "c": "F6", "d": "D", "e": "X"}
    pre = {"a": "F3", "b": "F1", "c": "F6", "d": None, "e": None}
    summary = tool.summarise(confirmed, pre)
    assert summary["rollup"]["reasoning error"] == 1 and summary["rollup"]["retrieval miss"] == 1
    assert summary["rollup"]["tool-call error"] == 1
    assert summary["rollup"]["no incident detected (not a system error)"] == 1
    assert summary["items_changed_by_the_person"] == ["b", "d"]
