"""tools/report_charts.py and the CHART and FIGURE directives of tools/build_report.py: charts come from artifacts or vanish."""

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))


def load(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "tools" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


build_report, report_charts = load("build_report"), load("report_charts")
Context = build_report.Context


def row(item: str, passed: bool) -> dict:
    return {
        "item_id": item, "system": "x", "family": "single_numeric", "pass_rule": "top1_is_cause", "outcome": "cause_list",
        "expected_outcome": "cause_list", "outcome_correct": passed, "passed": passed, "top1": passed, "top3_both": None,
        "artifact_cited": None, "share_abs_error": None, "share_missing": False, "same_stage": False, "abstained": False,
        "should_abstain": False, "confidence": "High", "high_conf_wrong": not passed, "within_budget": True, "steps": 4,
        "tool_calls": 7, "prompt_tokens": 1000, "completion_tokens": 200, "wall_seconds": 20.0, "errored": False,
    }  # fmt: skip


def plant_run(data: Path, system: str, pattern: str) -> None:
    run = data / "eval" / "runs" / "dev" / system
    run.mkdir(parents=True)
    (run / "scored.jsonl").write_text("".join(json.dumps(row(f"d{i}", c == "1")) + "\n" for i, c in enumerate(pattern)))


def plant_retrieval(data: Path) -> None:
    metric = {"point": 0.5, "low": 0.4, "high": 0.6, "chance": 0.1}
    cohorts = {"all_with_cause": {"n": 70, "metrics": {k: metric for k in ("precision@5", "recall@5", "success@5", "mrr")}}}
    (data / "eval").mkdir(parents=True, exist_ok=True)
    (data / "eval" / "retrieval_v2.json").write_text(
        json.dumps({"modes": {m: {"all_generated": {"cohorts": cohorts}} for m in ("keyword", "vector", "hybrid")}})
    )


def test_a_chart_without_its_artifact_is_none_and_its_directive_vanishes(tmp_path):
    ctx = Context(tmp_path, tmp_path / "data")
    assert report_charts.systems_chart(ctx) is None and report_charts.retrieval_chart(ctx) is None
    missing: list[str] = []
    text = build_report.with_charts("a\n<!-- CHART: systems | cap -->\nb <!-- CHART: nope | x -->", ctx, missing)
    assert "<svg" not in text and "CHART" not in text and missing == ["chart:systems", "chart:nope"]


def test_the_systems_chart_draws_a_bar_and_a_whisker_for_each_metric(tmp_path):
    plant_run(tmp_path / "data", "rules", "1100" * 5)
    plant_run(tmp_path / "data", "agent", "1110" * 5)
    ctx = Context(tmp_path, tmp_path / "data")
    svg = report_charts.systems_chart(ctx)
    assert svg.startswith("<svg") and svg.endswith("</svg>") and "\n" not in svg
    assert svg.count("<rect") == 2 * 3 + 3  # six bars (two systems, three metrics) and three legend swatches
    assert svg.count("<line") == 5 + 6 * 3  # five grid lines, and a stem with two caps for each bar
    assert "Rule-based baseline" in svg and "Full agent" in svg and "Single-prompt" not in svg
    figure = build_report.with_charts("<!-- CHART: systems | The systems -->", ctx)
    assert "<figure><svg" in figure and "<figcaption>The systems</figcaption>" in figure
    assert svg == report_charts.systems_chart(ctx)  # deterministic


def test_the_retrieval_chart_marks_chance_and_comes_from_the_artifact(tmp_path):
    plant_retrieval(tmp_path / "data")
    svg = report_charts.retrieval_chart(Context(tmp_path, tmp_path / "data"))
    assert svg and "keyword" in svg and "hybrid" in svg and 'stroke-dasharray="2 1.5"' in svg


def test_bar_chart_clips_to_the_axis_and_escapes_labels():
    svg = report_charts.bar_chart(
        ["<b>"],
        [{"name": "a&b", "points": [{"point": 1.4, "low": 1.2, "high": 1.6}]}, {"name": "none", "points": [None]}],
        label="t",
    )
    assert "&lt;b&gt;" in svg and "a&amp;b" in svg and "<b>" not in svg
    assert (
        'height="0.00"' not in svg and svg.count("<rect") == 3
    )  # one bar and two legend swatches; the missing point draws nothing


def test_figure_directive_embeds_a_screenshot_and_vanishes_without_one(tmp_path):
    shots = tmp_path / "docs" / "assets" / "screenshots"
    shots.mkdir(parents=True)
    (shots / "langfuse-trace-list.png").write_bytes(b"\x89PNG fake")
    (shots / "langfuse-llm-span.jpg").write_bytes(b"fake")
    missing: list[str] = []
    slots = (("trace-list", "Traces"), ("llm-span", "Span"), ("span-tree", "Tree"))
    text = "\n".join(f"<!-- FIGURE: langfuse-{key} | {cap} -->" for key, cap in slots)
    out = build_report.with_diagrams(text, tmp_path, missing)
    assert "data:image/png;base64" in out and "data:image/jpeg;base64" in out and "<figcaption>Traces</figcaption>" in out
    assert missing == ["screenshots/langfuse-span-tree"] and "Tree" not in out


def test_the_report_has_slots_for_every_figure_and_chart():
    text = (ROOT / "docs" / "report" / "REPORT.md").read_text(encoding="utf-8")
    for key in ("langfuse-span-tree", "langfuse-llm-span"):  # the span tree also shows the trace list (real executions)
        assert f"<!-- FIGURE: {key} |" in text
    # the final report has one overview diagram (who decides what, including the loop) and no charts
    assert "<!-- DIAGRAM: report-overview |" in text
    assert build_report.find_diagram(ROOT, "report-overview") is not None
