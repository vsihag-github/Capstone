"""Layer 2 aggregates from a finished run, on hand-made rows (offline)."""

from types import SimpleNamespace

from tools import reasoning_metrics as rm


def _item(item_id, outcome, errors=None, events=(), invalid=False, labeler=()):
    trace = {"validation_errors": errors or [], "events": list(events), "invalid_output": invalid, "labeler": list(labeler)}
    return {"item_id": item_id, "outcome": outcome, "trace": trace}


def test_citation_label_and_ranking_aggregates():
    items = [
        _item("a", "cause_list", [[]], labeler=[{"evidence_id": "E1", "label": "supports"}]),
        _item("b", "cause_list", [["unsupported citation"]], ["ranking_repaired"]),
        _item("c", "inconclusive", [["x"], ["y"]], invalid=True),
        _item("d", "inconclusive"),
    ]
    scored = [{"outcome": "cause_list", "top1": True, "top3_both": None, "high_conf_wrong": False},
              {"outcome": "cause_list", "top1": False, "top3_both": None, "high_conf_wrong": True},
              {"outcome": "inconclusive", "top1": None, "top3_both": None}]
    truth = {"a": SimpleNamespace(decisive_evidence=["E1"]), "b": SimpleNamespace(decisive_evidence=[])}
    out = rm.summarise(items, scored, truth)
    assert out["citations"]["rankings_attempted"] == 3
    assert out["citations"]["valid_as_written"]["k"] == 1 and out["citations"]["needed_repair"]["k"] == 1
    assert out["citations"]["rejected_by_the_gate"]["k"] == 1 and out["citations"]["reached_a_report"] == 2
    assert out["label_correctness"]["items_with_decisive_evidence_comparable"] == 1
    assert out["label_correctness"]["decisive_evidence_labelled_supports"]["k"] == 1
    assert out["ranking_quality"]["top1_single_cause_items"]["k"] == 1 and out["ranking_quality"]["confident_wrong"] == 1


def test_no_comparable_evidence_is_reported_not_guessed():
    out = rm.summarise([_item("a", "inconclusive")], [], {})
    labels = out["label_correctness"]
    assert labels["note"] == "not comparable" and labels["decisive_evidence_labelled_supports"]["rate"] is None
