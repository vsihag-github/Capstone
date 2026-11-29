"""The review sheet joins the pre-labels with what the item was, sorted by label (offline, hand-made rows)."""

from types import SimpleNamespace

from tools import taxonomy_review_sheet as sheet


def test_rows_join_labels_outputs_and_truth():
    items = [{"item_id": "a", "outcome": "cause_list", "ranked": [{"cause": "ranking", "confidence": "Medium"}],
              "trace": {"retest": "confirmed"}}, {"item_id": "b", "outcome": "inconclusive", "ranked": []}]
    scored = [{"item_id": "a", "family": "single_numeric", "expected_outcome": "cause_list"},
              {"item_id": "b", "family": "missing", "expected_outcome": "inconclusive"}]
    labels = [{"item_id": "b", "labels": [], "primary": "unclassified"}, {"item_id": "a", "labels": ["F3"], "primary": "F3"}]
    rows = sheet.build_rows(items, scored, labels, {"a": SimpleNamespace(causes=["inventory"])})
    assert [r["item_id"] for r in rows] == ["a", "b"]  # F3 sorts before "unclassified"
    assert rows[0]["our_ranked"] == "ranking:Medium" and rows[0]["true_causes"] == "inventory"
    assert rows[0]["retest"] == "confirmed"
    assert rows[1]["pre_primary"] == "unclassified" and rows[1]["confirmed_label"] == ""
