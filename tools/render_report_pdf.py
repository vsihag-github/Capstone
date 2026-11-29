#!/usr/bin/env python3
"""Rebuild a report PDF from its Markdown source.

    uv run python tools/render_report_pdf.py technical --builder ../agentic-ai-capstone
    uv run python tools/render_report_pdf.py evaluation --builder ../agentic-ai-capstone

The reports are written in Markdown (docs/TECHNICAL_REPORT.md, docs/EVALUATION_REPORT.md) and printed to PDF with
the report builder of the other implementation of this project (deepak-m1shra/agentic-ai-capstone,
tools/build_submission_pdf.py). It needs Chromium: set RCA_CHROMIUM, or let Playwright's own browser be found. Pass
--builder with a checkout of that repository.
A line like <!-- SVG: architecture | caption --> is replaced by docs/assets/diagrams/architecture.svg.
The technical report must stay at exactly 12 pages; the script prints the page count.
"""

import argparse
import html
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGETS = {
    "technical": ("docs/TECHNICAL_REPORT.md", "Autonomous_RCA_Investigator_Illustrated_Technical_Report.pdf", "technical report"),
    "evaluation": ("docs/EVALUATION_REPORT.md", "Autonomous_RCA_Investigator_Illustrated_Eval_Report.pdf", "evaluation report"),
}


def with_figures(markdown: str) -> str:
    def figure(match: re.Match) -> str:
        svg = " ".join((ROOT / "docs" / "assets" / "diagrams" / f"{match[1].strip()}.svg").read_text(encoding="utf-8").split())
        return f"\n<figure>{svg}<figcaption>{html.escape(match[2].strip())}</figcaption></figure>\n"

    return re.sub(r"<!-- SVG: (.+?) \| (.+?) -->", figure, markdown)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("report", choices=sorted(TARGETS))
    parser.add_argument("--builder", type=Path, required=True, help="a checkout of deepak-m1shra/agentic-ai-capstone")
    args = parser.parse_args(argv)
    sys.path[:0] = [str(args.builder / "tools"), str(args.builder / "src")]
    import build_submission_pdf  # from the builder checkout

    source, target, label = TARGETS[args.report]
    markdown = with_figures((ROOT / source).read_text(encoding="utf-8"))
    pdf = build_submission_pdf.build_pdf(markdown, label)
    (ROOT / target).write_bytes(pdf)
    pages = len(re.findall(rb"/Type\s*/Page(?![s\w])", pdf))
    print(f"wrote {target}: {pages} pages")
    return 0


if __name__ == "__main__":
    sys.exit(main())
