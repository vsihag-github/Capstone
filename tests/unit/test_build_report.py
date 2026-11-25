"""tools/build_report.py: the Markdown converter, the diagram directive, the page check and the report's own structure (T42)."""

import importlib.util
import os
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
_spec = importlib.util.spec_from_file_location("build_report", ROOT / "tools" / "build_report.py")
build_report = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(build_report)


def chromium() -> Path | None:
    """A browser for the tests that print a PDF: the environment override, else the pre-installed one; None skips them."""
    for candidate in (os.environ.get("RCA_CHROMIUM"), "/opt/pw-browsers/chromium"):
        if candidate and Path(candidate).exists():
            return Path(candidate)
    return None


def print_or_skip(page_html: str) -> bytes:
    try:
        return build_report.print_pdf(page_html, chromium())
    except Exception as error:  # noqa: BLE001  (no browser on this machine: the PDF tests cannot run, the others still do)
        pytest.skip(f"no usable Chromium: {str(error)[:80]}")


def test_markdown_basics_and_escaping():
    page = build_report.markdown_to_html(
        "# Title\n\nA **bold** and `co|de` and <script>x</script>.\n\n* one\n  more\n* two\n\n1. a\n2. b"
    )
    assert "<h1>Title</h1>" in page and "<strong>bold</strong>" in page and "<code>co|de</code>" in page
    assert "<script>" not in page and "&lt;script&gt;" in page
    assert "<li>one more</li>" in page and "<ol>" in page


def test_tables_become_tables_and_cells_keep_inline_code():
    page = build_report.markdown_to_html("| a | b |\n|---|---|\n| `x` | **y** |\n\nafter")
    assert "<th>a</th>" in page and "<td><code>x</code></td>" in page and "<td><strong>y</strong></td>" in page
    assert page.rstrip().endswith("<p>after</p>")


def test_code_fences_are_kept_verbatim():
    page = build_report.markdown_to_html("```\n<b> & x\n```")
    assert "<pre><code>&lt;b&gt; &amp; x</code></pre>" in page


def test_a_diagram_that_exists_is_embedded_and_one_that_does_not_is_skipped(tmp_path):
    folder = tmp_path / "docs" / "assets" / "diagrams"
    folder.mkdir(parents=True)
    (folder / "01_system_context.svg").write_text('<?xml version="1.0"?><svg id="s"></svg>')
    (folder / "trust_boundaries.png").write_bytes(b"\x89PNG fake")
    missing: list[str] = []
    text = "\n".join(
        f"<!-- DIAGRAM: {key} | {caption} -->"
        for key, caption in (("system_context", "Context"), ("trust_boundaries", "Trust"), ("investigation_loop", "Loop"))
    )
    page = build_report.to_html(text, tmp_path, missing)
    assert '<svg id="s">' in page and "<?xml" not in page and "Context</figcaption>" in page
    assert "data:image/png;base64," in page and "Trust</figcaption>" in page
    assert missing == ["investigation_loop"] and "Loop" not in page


def test_html_comments_and_auto_markers_do_not_reach_the_page(tmp_path):
    page = build_report.to_html("a\n\n<!-- AUTO:cache -->\nrendered\n<!-- AUTO:end -->\n\nb", tmp_path)
    assert "AUTO" not in page and "rendered" in page


def test_the_page_verdict_is_strict_unless_draft():
    assert build_report.verdict(12, False)[0] == 0
    code, message = build_report.verdict(11, False)
    assert code == 1 and "exactly 12" in message
    code, message = build_report.verdict(5, True)
    assert code == 0 and "5 of 12" in message and "not padded" in message
    assert build_report.verdict(13, True)[0] == 0 and build_report.verdict(13, False)[0] == 1


def test_the_page_count_comes_from_the_pdf_itself():
    one = print_or_skip(build_report.to_html("# Short\n\ntext", ROOT))
    many = print_or_skip(build_report.to_html("\n\n".join(f"paragraph {i} " + "word " * 200 for i in range(40)), ROOT))
    assert build_report.pdf_pages(one) == 1
    assert build_report.pdf_pages(many) > 2
    assert one.startswith(b"%PDF")


def test_main_builds_a_pdf_and_fails_without_draft_when_the_count_is_not_12(tmp_path):
    source = tmp_path / "r.md"
    source.write_text("# T\n\n<!-- AUTO:cache -->\nstale\n<!-- AUTO:end -->\n")
    args = [
        "--root",
        str(tmp_path),
        "--source",
        str(source),
        "--out",
        str(tmp_path / "o.pdf"),
        "--html",
        str(tmp_path / "o.html"),
    ]
    if chromium():
        args += ["--chromium", str(chromium())]
    try:
        strict = build_report.main(args)
    except Exception as error:  # noqa: BLE001
        pytest.skip(f"no usable Chromium: {str(error)[:80]}")
    assert strict == 1 and (tmp_path / "o.pdf").read_bytes().startswith(b"%PDF")
    assert build_report.main([*args, "--draft"]) == 0
    assert "pending:" in (tmp_path / "o.html").read_text(encoding="utf-8")  # the block was re-rendered before printing


def test_the_report_follows_the_outline_and_section_7_is_the_graded_section():
    text = (ROOT / "docs" / "report" / "REPORT.md").read_text(encoding="utf-8")
    headings = re.findall(r"^## (.+)$", text, flags=re.M)
    assert headings[0] == "Summary"
    assert [h.split(".")[0] for h in headings[1:]] == [str(n) for n in range(1, 11)]
    assert headings[7].startswith("7. What did we do to compensate for a small model?")
    assert re.search(r"^Status: ", text, flags=re.M)
    starts = [m for m in re.findall(r"<!-- AUTO:([a-z0-9_]+) -->", text) if m != "end"]
    assert len(starts) == text.count("<!-- AUTO:end -->")  # the final report may have none (numbers are copied from result files)


def test_the_headline_numbers_of_the_report_match_the_committed_result_files():
    """The final report has no AUTO blocks: its result numbers are copied from docs/review/results, and these are spot-checked."""
    import json

    text = (ROOT / "docs" / "report" / "REPORT.md").read_text(encoding="utf-8")
    results = ROOT / "docs" / "review" / "results"
    assert "docs/review/results/" in text.split("## Summary")[0]
    comparisons = json.loads((results / "paired_comparisons.json").read_text())["comparisons"]
    paired = {c["comparison"]: c["difference"] for c in comparisons}
    h3 = paired["H3 abstained correctly, agent vs prompt"]
    assert f"{h3['point']:+.2f} [{h3['low']:+.2f}, {h3['high']:+.2f}]" in text
    rules = json.loads((results / "rules_heldout_rescored.json").read_text())["abstention_recall"]
    assert f"{rules['point']:.2f} [{rules['low']:.2f}, {rules['high']:.2f}]" in text
    judge = json.loads((results / "judge_calibration_dev.json").read_text())["judge_vs_human"]["J1"]["kappa"]["point"]
    assert f"{judge:.2f}" in text
    classifier = json.loads((results / "refusal_classifier_gold.json").read_text())
    assert f"**{classifier['refused']} of {classifier['refuse_items']}**" in text


def test_the_page_budget_matches_the_outline_and_sums_to_12():
    report_check = sys.modules["report_check"]
    assert sum(report_check.BUDGET.values()) == report_check.TARGET_PAGES
    outline = (ROOT / "docs" / "report" / "OUTLINE.md").read_text(encoding="utf-8")
    rows = re.findall(r"^\| (\d+) \| .*? \| ([\d.]+) \|", outline.split("## 4. Report outline")[1].split("## 5.")[0], flags=re.M)
    assert {int(n): float(p) for n, p in rows} == report_check.BUDGET


def test_report_check_advice_names_what_to_expand_or_trim():
    rc = sys.modules["report_check"]
    rows = [
        {"key": 1, "title": "1. Short", "start": 0.0, "pages": 0.2, "budget": 1.0},
        {"key": 2, "title": "2. Long", "start": 0.2, "pages": 2.0, "budget": 1.0},
        {"key": 3, "title": "3. Fine", "start": 2.2, "pages": 1.0, "budget": 1.0},
    ]
    under = rc.advice(rows, 10, 3)
    assert any("expand 1. Short" in line for line in under) and not any("trim" in line for line in under)
    assert any("3 pending messages remain" in line for line in under) and "short by 2" in " ".join(under)
    over = rc.advice(rows, 13, 0)
    assert any("trim 2. Long" in line for line in over) and not any("expand" in line for line in over)
    assert "page count is right" in " ".join(rc.advice(rows, 12, 0))
    assert rc.advice([], 3, 0)[0].startswith("no section layout")
    assert "1. Short" in rc.render(rows) and "-0.80" in rc.render(rows)


def test_report_check_reads_section_pages_from_a_printed_pdf():
    rc = sys.modules["report_check"]
    filler = "\n\n".join(f"Paragraph {i} of ordinary text that takes some room on the page." for i in range(60))
    md = f"# Title\n\n## Summary\n\nshort\n\n## 1. First\n\n{filler}\n\n## 2. Second\n\nshort\n"
    md += f"\n\n###### {rc.SENTINEL}\n"
    pdf = print_or_skip(build_report.to_html(md, ROOT, title_block=False))
    rows = {r["key"]: r for r in rc.layout(pdf)}
    assert rows[1]["pages"] > 1.0 > rows[0]["pages"] and rows[2]["pages"] < 0.5
    assert abs(sum(r["pages"] for r in rows.values()) - build_report.pdf_pages(pdf)) < 1.0
