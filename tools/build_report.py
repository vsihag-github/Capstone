#!/usr/bin/env python3
# ruff: noqa: E501
"""Build docs/report/REPORT.md into a PDF with Playwright's Chromium, and check that it is exactly 12 pages (T42).

    uv run python tools/build_report.py                  # render AUTO blocks, build data/report/REPORT.pdf, require 12 pages
    uv run python tools/build_report.py --draft          # same, but report the page count instead of failing on it
    uv run python tools/build_report.py --html out.html  # also keep the HTML (useful to look at layout)

Steps: (1) the AUTO blocks are re-rendered in memory from the run artifacts (`--no-render` skips this), so the PDF never shows a stale
number; (2) `<!-- DIAGRAM: key | caption -->` is replaced by the first image in docs/assets/diagrams/ whose name contains `key`
(svg preferred, then png) and is silently dropped when no such file exists yet; (3) a small built-in Markdown converter makes
the HTML (no Markdown library is a dependency of this repository); (4) Chromium prints it to A4. Browser: `uv run playwright install chromium`
unless one is already installed; `--chromium PATH` or RCA_CHROMIUM names another binary. The page count is read from the PDF itself. A draft that does not fill 12 pages is **not padded**.
"""

import argparse
import base64
import html
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import render_docs  # noqa: E402
import report_charts  # noqa: E402
import report_check  # noqa: E402
from render_docs_core import ROOT, Context  # noqa: E402

TARGET_PAGES = 12
DIAGRAM = re.compile(r"<!--\s*DIAGRAM:\s*([a-z0-9_\-]+)\s*\|\s*(.*?)\s*-->")
FIGURE = re.compile(r"<!--\s*FIGURE:\s*([a-z0-9_\-]+)\s*\|\s*(.*?)\s*-->")  # a screenshot in docs/assets/screenshots/
CHART = re.compile(r"<!--\s*CHART:\s*([a-z0-9_\-]+)\s*\|\s*(.*?)\s*-->")  # an SVG chart drawn from the run artifacts
COMMENT = re.compile(r"<!--.*?-->", re.S)
CSS = """
@page { size: A4; margin: 24mm 20mm 22mm 20mm; }
:root { --ink: #1b1f24; --muted: #5b6573; --accent: #1f4e79; --rule: #d3d9e1; --tint: #f3f6fa; --warn: #fff7e0; --warn-rule: #d9a62e; }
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
p.status, p.pending { background: var(--warn); border-left: 3pt solid var(--warn-rule); padding: 6pt 10pt; border-radius: 0 3pt 3pt 0;
  font-size: 8.6pt; line-height: 1.45; break-inside: avoid; }
p.pending { margin: 4pt 0 9pt; color: #4a3b10; }
.titleblock { border-bottom: 2pt solid var(--accent); padding-bottom: 12pt; margin-bottom: 12pt; }
.kicker { font-size: 8pt; letter-spacing: 1.4pt; text-transform: uppercase; color: var(--muted); font-weight: 600; margin-bottom: 8pt; }
.subtitle { font-size: 12pt; color: var(--accent); font-weight: 500; margin-bottom: 8pt; }
.badges span { display: inline-block; font-size: 7.6pt; font-weight: 600; letter-spacing: 0.6pt; text-transform: uppercase; color: var(--accent);
  border: 0.8pt solid var(--accent); border-radius: 8pt; padding: 1.5pt 7pt; margin-right: 5pt; }
.badges span.draft { color: #8a5a00; border-color: var(--warn-rule); background: var(--warn); }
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
        elif re.match(r"\s*([*-]|\d+\.) ", line):
            ordered = bool(re.match(r"\s*\d+\. ", line))
            items = []
            while i < len(lines) and re.match(r"\s*([*-]|\d+\.) ", lines[i]):
                item = [re.sub(r"^\s*([*-]|\d+\.) ", "", lines[i])]
                i += 1
                while i < len(lines) and lines[i].startswith("  ") and not re.match(r"\s*([*-]|\d+\.) ", lines[i]):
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
            while i < len(lines) and lines[i].strip() and not re.match(r"(#|\||```|\s*([*-]|\d+\.) |<figure)", lines[i]):
                para.append(lines[i].strip())
                i += 1
            out.append(f"<p>{inline(' '.join(para))}</p>")
    return "\n".join(out)


def find_diagram(root: Path, key: str, folder_name: str = "diagrams") -> Path | None:
    folder = Path(root) / "docs" / "assets" / folder_name
    for suffix in (".svg", ".png", ".jpg", ".jpeg"):
        found = sorted(folder.glob(f"*{key}*{suffix}")) if folder.is_dir() else []
        if found:
            return found[0]
    return None


def figure(path: Path, caption: str) -> str:
    if path.suffix == ".svg":
        body = re.sub(r"<\?xml.*?\?>", "", path.read_text(encoding="utf-8"), flags=re.S)
        body = " ".join(line.strip() for line in body.splitlines())  # one line, so the converter keeps the whole figure
    else:
        mime = "jpeg" if path.suffix in (".jpg", ".jpeg") else "png"
        body = f'<img src="data:image/{mime};base64,{base64.b64encode(path.read_bytes()).decode()}" alt="{html.escape(caption)}">'
    return f"<figure>{body}<figcaption>{html.escape(caption)}</figcaption></figure>"


def with_diagrams(text: str, root: Path, missing: list[str] | None = None) -> str:
    """Replace each DIAGRAM (docs/assets/diagrams) and FIGURE (docs/assets/screenshots) directive by its figure; one with no file
    yet vanishes and is listed in ``missing``."""

    def replacer(folder: str):
        def replace(match: re.Match) -> str:
            path = find_diagram(root, match[1], folder)
            if path is None:
                if missing is not None:
                    missing.append(match[1] if folder == "diagrams" else f"{folder}/{match[1]}")
                return ""
            return "\n" + figure(path, match[2]) + "\n"

        return replace

    return FIGURE.sub(replacer("screenshots"), DIAGRAM.sub(replacer("diagrams"), text))


def with_charts(text: str, ctx: Context, missing: list[str] | None = None) -> str:
    """Replace each CHART directive by an inline SVG figure drawn from the artifacts; with no artifact it vanishes."""

    def replace(match: re.Match) -> str:
        chart = report_charts.CHARTS.get(match[1])
        svg = chart(ctx) if chart else None
        if svg is None:
            if missing is not None:
                missing.append(f"chart:{match[1]}")
            return ""
        return f"\n<figure>{svg}<figcaption>{html.escape(match[2])}</figcaption></figure>\n"

    return CHART.sub(replace, text)


def _plain(fragment: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", fragment))


def _mark_id_columns(body: str) -> str:
    """A table whose first column holds only short ids (M1, T10, 3) keeps that column on one line instead of wrapping M1 0."""

    def mark(match: re.Match) -> str:
        firsts = re.findall(r"<tr>\s*<t[dh]>(.*?)</t[dh]>", match[0], flags=re.S)
        if firsts and all(len(_plain(cell)) <= 6 for cell in firsts):
            return match[0].replace("<table>", '<table class="idcol">', 1)
        return match[0]

    return re.sub(r"<table>.*?</table>", mark, body, flags=re.S)


def decorate(body: str, *, title_block: bool) -> tuple[str, str]:
    """Presentation only: ids on the section headings, callout classes, and (optionally) a title block with a contents list.
    Returns (html, short title for the running header). `markdown_to_html` is left alone so its output stays easy to test."""
    sections = []

    def add_id(match: re.Match) -> str:
        sections.append(match[1])
        return f'<h2 id="sec-{len(sections)}">{match[1]}</h2>'

    body = re.sub(r"<h2>(.*?)</h2>", add_id, body)
    body = _mark_id_columns(body)
    body = re.sub(r"<p>(Status:)", r'<p class="status">\1', body, count=1)
    body = re.sub(r"<p>((?:Results )?[Pp]ending[: ])", r'<p class="pending">\1', body)
    body = re.sub(
        r'(<p class="pending">[^<]*?Produce it with: )([^<]+)(</p>)', lambda m: f"{m[1]}<code>{m[2].strip()}</code>{m[3]}", body
    )
    running = "Technical report"
    if title_block and (head := re.match(r"\s*<h1>(.*?)</h1>", body, flags=re.S)):
        full = _plain(head[1])
        name, _, rest = full.partition(": ")
        running = name
        draft = bool(re.search(r'<p class="status">[^<]*\bdraft\b', body, flags=re.I))
        badges = '<span class="draft">Draft: results pending</span>' if draft else ""
        badges += "<span>Synthetic data</span><span>Track B</span>"
        block = (
            '<header class="titleblock"><div class="kicker">Capstone project, agentic AI</div>'
            f'<h1>{html.escape(name)}</h1><div class="subtitle">{html.escape(rest[:1].upper() + rest[1:] or "Technical report")}</div>'
            f'<div class="badges">{badges}</div></header>'
        )
        toc = (
            '<nav class="toc"><h2>Contents</h2><ol>'
            + "".join(f'<li><a href="#sec-{i}">{t}</a></li>' for i, t in enumerate(sections, 1))
            + "</ol></nav>"
        )
        body = body[head.end() :]
        status = re.search(r'<p class="status">.*?</p>', body, flags=re.S)
        if status:  # the status box goes straight under the title, the contents after it
            body = body[: status.start()] + body[status.end() :]
            block += status[0]
        body = block + toc + body
    return body, running


def to_html(
    markdown: str,
    root: Path,
    missing: list[str] | None = None,
    *,
    title_block: bool = False,
    label: str = "technical report",
    ctx: Context | None = None,
) -> str:
    return to_document(markdown, root, missing, title_block=title_block, label=label, ctx=ctx)[0]


def to_document(
    markdown: str,
    root: Path,
    missing: list[str] | None = None,
    *,
    title_block: bool = False,
    label: str = "technical report",
    ctx: Context | None = None,
    sentinel: bool = False,
) -> tuple[str, str, bool]:
    """(HTML, short title for the running header, whether the report is a draft). ``ctx`` enables the CHART directives;
    ``sentinel`` ends the page with a marker heading that --report-check reads."""
    markdown = with_charts(markdown, ctx, missing) if ctx else markdown
    if sentinel:
        markdown += f"\n\n###### {report_check.SENTINEL}\n"
    body = markdown_to_html(COMMENT.sub("", with_diagrams(markdown, root, missing)))
    body, running = decorate(body, title_block=title_block)
    draft = bool(re.search(r'<p class="status">[^<]*\bdraft\b', body, flags=re.I))
    page = (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        f"<title>{html.escape(running)}: {html.escape(label)}</title><style>{CSS}</style></head><body>{body}</body></html>"
    )
    return page, running, draft


def pdf_pages(pdf: bytes) -> int:
    """Page objects in the PDF (Chromium writes them uncompressed: ``/Type /Page``, never ``/Type /Pages``)."""
    return len(re.findall(rb"/Type\s*/Page(?![s\w])", pdf))


def print_pdf(
    page_html: str,
    chromium: Path | None = None,
    *,
    running: str = "Technical report",
    draft: bool = False,
    label: str = "technical report",
) -> bytes:
    """Chromium prints on A4 with the margins of the stylesheet's @page rule (a `margin: 0` there would also switch the header and
    footer off the page margins and print them over the text), a running header and footer, and a PDF outline (bookmarks)."""
    from playwright.sync_api import sync_playwright

    base = "font-family:Inter,Helvetica,Arial,sans-serif;font-size:7.5px;color:#5b6573;width:100%;padding:0 20mm;box-sizing:border-box;"
    header = (
        f'<div style="{base}display:flex;justify-content:space-between;border-bottom:0.5px solid #d3d9e1;padding-bottom:3px">'
        f"<span>{html.escape(running)}: {html.escape(label)}</span><span>{'Draft, results pending' if draft else ''}</span></div>"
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
            settings = {
                "format": "A4",
                "print_background": True,
                "prefer_css_page_size": True,
                "display_header_footer": True,
                "header_template": header,
                "footer_template": footer,
            }
            try:
                return page.pdf(**settings, outline=True, tagged=True)
            except TypeError:  # an older Playwright: no outline or tagged options
                return page.pdf(**settings)
        finally:
            browser.close()


def verdict(pages: int, draft: bool, target: int = TARGET_PAGES) -> tuple[int, str]:
    """(exit code, message). A non-draft build must be exactly ``target`` pages; a draft only reports how many the content fills."""
    if pages == target:
        return 0, f"OK: the report is {pages} pages."
    if draft:
        return 0, f"DRAFT: the real content fills {pages} of {target} pages; it is not padded."
    return 1, f"FAIL: the report is {pages} pages, the template needs exactly {target}. Use --draft while results are pending."


def run_report_check(pdf: bytes, text: str, draft: bool) -> int:
    """Print the page budget table and the advice; exit 0 only on exactly 12 pages (or with --draft)."""
    rows, pages = report_check.layout(pdf), pdf_pages(pdf)
    print(report_check.render(rows))
    print("\n".join(report_check.advice(rows, pages, len(re.findall(r"^pending: ", text, flags=re.M)))))
    return 0 if pages == TARGET_PAGES or draft else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build the technical report PDF and check its page count")
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--data", type=Path, default=None, help="artifact folder for the AUTO blocks (default <root>/data)")
    parser.add_argument("--source", type=Path, default=None, help="Markdown source (default docs/report/REPORT.md)")
    parser.add_argument("--out", type=Path, default=None, help="PDF to write (default <data>/report/REPORT.pdf)")
    parser.add_argument("--html", type=Path, default=None, help="also write the HTML here")
    parser.add_argument(
        "--label", default="technical report", help="the kind of document, shown in the running header and the title"
    )
    parser.add_argument("--draft", action="store_true", help="do not fail when the page count is not 12")
    parser.add_argument(
        "--chromium",
        type=Path,
        default=None,
        help="a Chromium binary, if Playwright's own download is not installed (or set RCA_CHROMIUM)",
    )
    parser.add_argument(
        "--report-check",
        action="store_true",
        help="print each section's pages against the budget in docs/report/OUTLINE.md and what to expand or trim; writes no PDF",
    )
    parser.add_argument("--no-render", action="store_true", help="do not re-render the AUTO blocks before building")
    args = parser.parse_args(argv)
    data = args.data or args.root / "data"
    source = args.source or args.root / "docs" / "report" / "REPORT.md"
    text = source.read_text(encoding="utf-8")
    ctx = Context(args.root, data)
    if not args.no_render:
        text = render_docs.render_text(text, ctx, warn=lambda m: print(f"warning: {m}", file=sys.stderr))
    missing: list[str] = []
    page_html, running, draft = to_document(
        text, args.root, missing, title_block=True, label=args.label, ctx=ctx, sentinel=args.report_check
    )
    for key in missing:
        print(f"note: no artifact for '{key}' yet (docs/assets/ or a run artifact); directive skipped")
    if args.html:
        args.html.parent.mkdir(parents=True, exist_ok=True)
        args.html.write_text(page_html, encoding="utf-8")
    chromium = args.chromium or (Path(os.environ["RCA_CHROMIUM"]) if os.environ.get("RCA_CHROMIUM") else None)
    pdf = print_pdf(page_html, chromium, running=running, draft=draft, label=args.label)
    if args.report_check:
        return run_report_check(pdf, text, args.draft)
    out = args.out or data / "report" / "REPORT.pdf"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(pdf)
    code, message = verdict(pdf_pages(pdf), args.draft)
    print(f"wrote {out}\n{message}")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
