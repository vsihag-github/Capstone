"""tools/make_ablation_queries.py keeps only dev-anchored queries that have a relevance set (scoring policy rule 9)."""

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("make_ablation_queries", ROOT / "tools" / "make_ablation_queries.py")
tool = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tool)


def query(query_id: str, split: str | None, relevant: list[str], cause_less: bool = False):
    from rca.rag.eval_v2 import RetrievalQuery

    return RetrievalQuery(
        query_id=query_id, text="t", as_of="2026-10-01", relevant_ids=relevant, cause_less=cause_less, anchor_split=split
    )


def test_only_dev_anchored_queries_with_a_relevance_set_are_kept():
    queries = [
        query("a", "dev", ["inc-1"]),
        query("b", "heldout", ["inc-2"]),
        query("c", "dev", [], cause_less=True),
        query("d", "dev", []),
        query("e", None, ["inc-3"]),
    ]
    assert [q.query_id for q in tool.select(queries)] == ["a"]


def test_the_ablation_refuses_what_this_tool_would_never_write():
    import pytest

    from rca.rag import eval_v2

    with pytest.raises(eval_v2.TuningRefused):
        eval_v2.refuse_heldout_for_tuning([query("b", "heldout", ["inc-2"])])
