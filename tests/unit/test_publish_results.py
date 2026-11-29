"""Publishing a run's results removes item-level rows and refuses to leave a held-out item id behind (offline)."""

import json

from tools import publish_results as pr


def test_strip_removes_per_item_rows_at_any_depth():
    data = {"policy": {"shares": {"n": 2, "per_item": [{"item_id": "GB-29"}]}}, "items_by_primary": {"F3": ["GB-01"]}, "k": [1]}
    assert pr.strip(data) == {"policy": {"shares": {"n": 2}}, "k": [1]}


def test_main_writes_clean_files_and_fails_on_a_leak(tmp_path):
    run, results = tmp_path / "run", tmp_path / "results"
    run.mkdir()
    (run / "metrics.json").write_text(json.dumps({"pass_rate": 0.4, "policy": {"shares": {"per_item": [{"item_id": "GB-29"}]}}}))
    results.mkdir()
    (results / "submitted_taxonomy_eval_b.json").write_text(json.dumps({"items_by_primary": {"F3": ["GB-01"]}, "n": 1}))
    assert pr.main(["--run", str(run), "--results", str(results)]) == 0
    assert "GB-" not in (results / "submitted_eval_b_metrics.json").read_text()
    assert "GB-" not in (results / "submitted_taxonomy_eval_b.json").read_text()
    (results / "submitted_reasoning_eval_b.json").write_text(json.dumps({"note": "see GH-12"}))
    assert pr.main(["--run", str(run), "--results", str(results)]) == 1
