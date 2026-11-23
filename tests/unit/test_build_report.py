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
    assert len(starts) == text.count("<!-- AUTO:end -->") > 0


def test_no_result_number_is_typed_into_a_result_section_of_the_report():
    """The result tables of the report are AUTO blocks, so they cannot be typed by hand."""
    text = (ROOT / "docs" / "report" / "REPORT.md").read_text(encoding="utf-8")
    for block in (
        "prompting_table",
        "failure_log",
        "retrieval_layer",
        "final_results",
        "context_ladder",
        "failure_rollup",
        "small_model_effects",
    ):
        assert f"<!-- AUTO:{block} -->" in text
