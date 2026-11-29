#!/usr/bin/env python3
# ruff: noqa: E501
"""Rebuild a report PDF from its Markdown source, with nothing but this repository and a browser.

    uv run python tools/render_report_pdf.py technical
    uv run python tools/render_report_pdf.py evaluation

The two reports are written in Markdown (docs/TECHNICAL_REPORT.md, docs/EVALUATION_REPORT.md) and printed to A4 by Chromium through
Playwright, which is a dev dependency (`uv sync`). If Playwright has no browser yet, run `uv run playwright install chromium`, or point
RCA_CHROMIUM (or --chromium) at an installed Chrome or Chromium binary. A line such as
<!-- SVG: architecture | Figure 1. caption --> is replaced by the figure docs/assets/diagrams/architecture.svg.
The technical report must be exactly 12 pages; the script prints the page count and exits with an error if it is not.

The Markdown converter, the stylesheet and the printing step are adapted from the report builder of the other implementation of this
project (deepak-m1shra/agentic-ai-capstone, tools/build_report.py); the converter is small on purpose, so a Markdown library is not needed.
It supports headings, paragraphs, tables, bullet and numbered lists, code blocks, links, bold and italic, and inline figures.
"""

import argparse
import html
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGETS = {
    "technical": ("docs/TECHNICAL_REPORT.md", "Autonomous_RCA_Investigator_Illustrated_Technical_Report.pdf", "technical report", 12),
    "evaluation": ("docs/EVALUATION_REPORT.md", "Autonomous_RCA_Investigator_Illustrated_Eval_Report.pdf", "evaluation report", None),
}
SVG_MARKER = re.compile(r"<!-- SVG: (.+?) \| (.+?) -->")
COMMENT = re.compile(r"<!--.*?-->", re.S)
CSS = """
@page { size: A4; margin: 24mm 20mm 22mm 20mm; }
:root { --ink: #1b1f24; --muted: #5b6573; --accent: #1f4e79; --rule: #d3d9e1; --tint: #f3f6fa; }
html { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
body { font-family: "Inter", "Segoe UI", "Helvetica Neue", Arial, "DejaVu Sans", sans-serif; font-size: 9.4pt; line-height: 1.52;
  color: var(--ink); margin: 0; hyphens: manual; font-feature-settings: "kern", "liga"; }
h1, h2, h3, h4 { font-weight: 650; break-after: avoid; page-break-after: avoid; }
h1 { font-size: 22pt; line-height: 1.15; margin: 0 0 6pt; letter-spacing: -0.3pt; }
h2 { font-size: 13.5pt; color: var(--accent); margin: 22pt 0 7pt; padding: 1pt 0 1pt 9pt; border-left: 3.5pt solid var(--accent); line-height: 1.25; }
h3 { font-size: 10.6pt; margin: 14pt 0 4pt; }
h4, h5, h6 { font-size: 9.6pt; margin: 10pt 0 3pt; color: var(--muted); }
p { margin: 0 0 7pt; orphans: 3; widows: 3; }
a { color: var(--accent); text-decoration: none; }
ul, ol { margin: 0 0 8pt; padding-left: 17pt; } li { margin: 0 0 3pt; }
code { font-family: "JetBrains Mono", "SF Mono", Menlo, Consolas, "DejaVu Sans Mono", monospace; font-size: 0.86em;
  background: #eef1f5; border-radius: 2pt; padding: 0.5pt 3pt; overflow-wrap: anywhere; }
pre { font-size: 7.8pt; line-height: 1.45; background: var(--tint); border-left: 3pt solid var(--rule); padding: 6pt 9pt;
  white-space: pre-wrap; overflow-wrap: anywhere; margin: 0 0 9pt; break-inside: avoid; } pre code { background: none; padding: 0; font-size: 1em; }
table { border-collapse: separate; border-spacing: 0; width: 100%; margin: 7pt 0 13pt; font-size: 8pt; line-height: 1.4; }
thead { display: table-header-group; } tr { break-inside: avoid; page-break-inside: avoid; }
th { background: var(--accent); color: #fff; text-align: left; font-weight: 600; padding: 5pt 7pt; vertical-align: bottom; }
th:first-child { border-top-left-radius: 3pt; } th:last-child { border-top-right-radius: 3pt; }
td { padding: 4.5pt 7pt; vertical-align: top; border-bottom: 0.6pt solid var(--rule); overflow-wrap: break-word; }
table.idcol td:first-child, table.idcol th:first-child { white-space: nowrap; width: 1%; }
tbody tr:nth-child(even) td { background: var(--tint); } td code, th code { font-size: 0.9em; }
figure { margin: 12pt 0 14pt; text-align: center; break-inside: avoid; page-break-inside: avoid; }
figure img, figure svg { width: 100%; height: auto; max-height: 390pt; }
figcaption { font-size: 8pt; font-style: italic; color: var(--muted); margin-top: 4pt; }
.titleblock { border-bottom: 2pt solid var(--accent); padding-bottom: 12pt; margin-bottom: 12pt; }
.kicker { font-size: 8pt; letter-spacing: 1.4pt; text-transform: uppercase; color: var(--muted); font-weight: 600; margin-bottom: 8pt; }
.subtitle { font-size: 12pt; color: var(--accent); font-weight: 500; margin-bottom: 8pt; }
.badges span { display: inline-block; font-size: 7.6pt; font-weight: 600; letter-spacing: 0.6pt; text-transform: uppercase; color: var(--accent);
  border: 0.8pt solid var(--accent); border-radius: 8pt; padding: 1.5pt 7pt; margin-right: 5pt; }
nav.toc { margin: 4pt 0 6pt; break-inside: avoid; }
nav.toc h2 { font-size: 10pt; margin: 8pt 0 5pt; padding: 0; border: none; color: var(--muted); text-transform: uppercase; letter-spacing: 1.2pt; }
nav.toc ol { columns: 2; column-gap: 26pt; list-style: none; padding: 0; margin: 0; font-size: 8.8pt; }
nav.toc li { margin: 0 0 3pt; break-inside: avoid; }
"""


def inline(text: str) -> str:
    """Code spans, bold, italic and links; everything else is escaped."""
    out = []
    for i, piece in enumerate(text.split("`")):
        if i % 2:
            out.append(f"<code>{html.escape(piece)}</code>")
            continue
        piece = html.escape(piece, quote=False)
        piece = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", piece)
        piece = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<em>\1</em>", piece)
        piece = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2">\1</a>', piece)
        out.append(piece)
    return "".join(out)


def cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def markdown_to_html(text: str) -> str:
    lines, out, i = text.split("\n"), [], 0
    item_start = r"\s*([*-]|\d+\.) "
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
        elif line.startswith("```"):
            body, i = [], i + 1
            while i < len(lines) and not lines[i].startswith("```"):
                body.append(lines[i])
                i += 1
            out.append(f"<pre><code>{html.escape(chr(10).join(body))}</code></pre>")
            i += 1
        elif m := re.match(r"(#{1,6}) (.*)", line):
            out.append(f"<h{len(m[1])}>{inline(m[2])}</h{len(m[1])}>")
            i += 1
        elif line.startswith("|") and i + 1 < len(lines) and re.match(r"\|[\s:|-]+\|?\s*$", lines[i + 1]):
            head, i, rows = cells(line), i + 2, []
            while i < len(lines) and lines[i].startswith("|"):
                rows.append(cells(lines[i]))
                i += 1
            th = "".join(f"<th>{inline(c)}</th>" for c in head)
            body = "".join("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in row) + "</tr>" for row in rows)
            out.append(f"<table><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table>")
        elif re.match(item_start, line):
            ordered = bool(re.match(r"\s*\d+\. ", line))
            items = []
            while i < len(lines) and re.match(item_start, lines[i]):
                item = [re.sub(r"^\s*([*-]|\d+\.) ", "", lines[i])]
                i += 1
                while i < len(lines) and lines[i].startswith("  ") and not re.match(item_start, lines[i]):
                    item.append(lines[i].strip())
                    i += 1
                items.append(inline(" ".join(item)))
            tag = "ol" if ordered else "ul"
            out.append(f"<{tag}>" + "".join(f"<li>{x}</li>" for x in items) + f"</{tag}>")
        elif line.startswith("<figure"):
            out.append(line)
            i += 1
        else:
            para = [line.strip()]
            i += 1
            while i < len(lines) and lines[i].strip() and not re.match(rf"(#|\||```|{item_start}|<figure)", lines[i]):
                para.append(lines[i].strip())
                i += 1
            out.append(f"<p>{inline(' '.join(para))}</p>")
    return "\n".join(out)


def with_figures(markdown: str) -> str:
    """Replace each <!-- SVG: name | caption --> line by the figure docs/assets/diagrams/name.svg, kept on one line."""

    def figure(match: re.Match) -> str:
        svg = " ".join((ROOT / "docs" / "assets" / "diagrams" / f"{match[1].strip()}.svg").read_text(encoding="utf-8").split())
        return f"\n<figure>{svg}<figcaption>{html.escape(match[2].strip())}</figcaption></figure>\n"

    return SVG_MARKER.sub(figure, markdown)


def plain(fragment: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", fragment))


def decorate(body: str) -> tuple[str, str]:
    """Ids on the section headings, a title block with a contents list, and the short title for the running header."""
    sections = []

    def add_id(match: re.Match) -> str:
        sections.append(match[1])
        return f'<h2 id="sec-{len(sections)}">{match[1]}</h2>'

    body = re.sub(r"<h2>(.*?)</h2>", add_id, body)
    running = "Technical report"
    if head := re.match(r"\s*<h1>(.*?)</h1>", body, flags=re.S):
        name, _, rest = plain(head[1]).partition(": ")
        running = name
        block = (
            '<header class="titleblock"><div class="kicker">Capstone project, agentic AI</div>'
            f'<h1>{html.escape(name)}</h1><div class="subtitle">{html.escape(rest[:1].upper() + rest[1:] or "Technical report")}</div>'
            '<div class="badges"><span>Synthetic data</span><span>Track B</span></div></header>'
        )
        toc = (
            '<nav class="toc"><h2>Contents</h2><ol>'
            + "".join(f'<li><a href="#sec-{i}">{t}</a></li>' for i, t in enumerate(sections, 1))
            + "</ol></nav>"
        )
        body = block + toc + body[head.end() :]
    return body, running


def print_pdf(page_html: str, running: str, label: str, chromium: Path | None) -> bytes:
    """Chromium prints on A4 with the margins of the stylesheet, a running header and footer, and a PDF outline."""
    from playwright.sync_api import sync_playwright

    base = "font-family:Inter,Helvetica,Arial,sans-serif;font-size:7.5px;color:#5b6573;width:100%;padding:0 20mm;box-sizing:border-box;"
    header = (
        f'<div style="{base}display:flex;justify-content:space-between;border-bottom:0.5px solid #d3d9e1;padding-bottom:3px">'
        f"<span>{html.escape(running)}: {html.escape(label)}</span><span></span></div>"
    )
    footer = (
        f'<div style="{base}display:flex;justify-content:space-between;border-top:0.5px solid #d3d9e1;padding-top:3px">'
        '<span>Synthetic data, demo shop</span><span>Page <span class="pageNumber"></span> of <span class="totalPages"></span></span></div>'
    )
    with sync_playwright() as playwright:
        options = {"executable_path": str(chromium), "args": ["--no-sandbox"]} if chromium else {}
        browser = playwright.chromium.launch(**options)
        try:
            page = browser.new_page()
            page.set_content(page_html, wait_until="load")
            page.evaluate("document.fonts.ready")
            settings = {"format": "A4", "print_background": True, "prefer_css_page_size": True, "display_header_footer": True,
                        "header_template": header, "footer_template": footer}
            try:
                return page.pdf(**settings, outline=True, tagged=True)
            except TypeError:  # an older Playwright without the outline and tagged options
                return page.pdf(**settings)
        finally:
            browser.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("report", choices=sorted(TARGETS))
    parser.add_argument("--chromium", type=Path, default=Path(os.environ["RCA_CHROMIUM"]) if os.environ.get("RCA_CHROMIUM") else None)
    args = parser.parse_args(argv)
    source, target, label, required_pages = TARGETS[args.report]
    body, running = decorate(markdown_to_html(COMMENT.sub("", with_figures((ROOT / source).read_text(encoding="utf-8")))))
    page = (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        f"<title>{html.escape(running)}: {html.escape(label)}</title><style>{CSS}</style></head><body>{body}</body></html>"
    )
    pdf = print_pdf(page, running, label, args.chromium)
    (ROOT / target).write_bytes(pdf)
    pages = len(re.findall(rb"/Type\s*/Page(?![s\w])", pdf))
    print(f"wrote {target}: {pages} pages")
    if required_pages and pages != required_pages:
        print(f"the {label} must be exactly {required_pages} pages", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
