"""tools/paired_compare.py: the paired comparison runs on matching rows and reports how many items differ."""

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("paired_compare", ROOT / "tools" / "paired_compare.py")
tool = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tool)


def rows(values):
    return [
        {"item_id": f"i{n}", "passed": v, "top1": v, "abstained_correctly": v, "high_conf_wrong": not v}
        for n, v in enumerate(values)
    ]


def test_identical_systems_have_no_differing_items_and_a_zero_difference():
    same = rows([True, False, True, True, False, True])
    results = tool.compare_all({name: same for name in tool.RUNS})
    assert len(results) == len(tool.COMPARISONS)
    assert all(entry["items_that_differ"] == 0 and entry["n_pairs"] == 6 for entry in results)
    assert all(entry["difference"]["point"] == 0 for entry in results)


def test_a_better_system_has_a_positive_difference():
    good, bad = rows([True] * 8 + [False] * 2), rows([True] * 3 + [False] * 7)
    results = tool.compare_all({"rules": bad, "prompt": bad, "agent_run1": good, "agent": good, "agent_no_rag": bad})
    h2 = next(entry for entry in results if entry["comparison"].startswith("H2 pass rate"))
    assert h2["difference"]["point"] > 0 and h2["items_that_differ"] == 5
