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
from render_docs_core import ROOT, Context  # noqa: E402

TARGET_PAGES = 12
DIAGRAM = re.compile(r"<!--\s*DIAGRAM:\s*([a-z0-9_\-]+)\s*\|\s*(.*?)\s*-->")
COMMENT = re.compile(r"<!--.*?-->", re.S)
CSS = """
@page { size: A4; margin: 0; }
body { font-family: "DejaVu Sans", Helvetica, Arial, sans-serif; font-size: 9.2pt; line-height: 1.38; color: #111; margin: 0; }
h1 { font-size: 17pt; margin: 0 0 6pt; } h2 { font-size: 12pt; margin: 13pt 0 4pt; border-bottom: 1px solid #999; padding-bottom: 2pt; }
h3 { font-size: 10pt; margin: 9pt 0 3pt; } h4, h5, h6 { font-size: 9.4pt; margin: 7pt 0 2pt; }
p { margin: 0 0 5pt; } ul, ol { margin: 0 0 5pt; padding-left: 15pt; } li { margin: 0 0 1.5pt; }
code { font-family: "DejaVu Sans Mono", monospace; font-size: 7.9pt; background: #f1f1f1; padding: 0 1.5pt; word-break: break-word; }
pre { font-size: 7.6pt; background: #f1f1f1; padding: 4pt; white-space: pre-wrap; } pre code { background: none; }
table { border-collapse: collapse; width: 100%; margin: 3pt 0 6pt; font-size: 7.7pt; page-break-inside: auto; }
tr { page-break-inside: avoid; } th, td { border: 1px solid #aaa; padding: 2pt 3.5pt; vertical-align: top; } th { background: #e8e8e8; text-align: left; }
figure { margin: 5pt 0; text-align: center; page-break-inside: avoid; } figure img, figure svg { max-width: 100%; max-height: 190pt; }
figcaption { font-size: 7.8pt; color: #444; }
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


def find_diagram(root: Path, key: str) -> Path | None:
    folder = Path(root) / "docs" / "assets" / "diagrams"
    for suffix in (".svg", ".png"):
        found = sorted(folder.glob(f"*{key}*{suffix}")) if folder.is_dir() else []
        if found:
            return found[0]
    return None


def figure(path: Path, caption: str) -> str:
    if path.suffix == ".svg":
        body = re.sub(r"<\?xml.*?\?>", "", path.read_text(encoding="utf-8"), flags=re.S)
    else:
        body = f'<img src="data:image/png;base64,{base64.b64encode(path.read_bytes()).decode()}" alt="{html.escape(caption)}">'
    return f"<figure>{body}<figcaption>{html.escape(caption)}</figcaption></figure>"


def with_diagrams(text: str, root: Path, missing: list[str] | None = None) -> str:
    """Replace each DIAGRAM directive by its figure; a directive with no file yet vanishes and is listed in ``missing``."""

    def replace(match: re.Match) -> str:
        path = find_diagram(root, match[1])
        if path is None:
            if missing is not None:
                missing.append(match[1])
            return ""
        return "\n" + figure(path, match[2]) + "\n"

    return DIAGRAM.sub(replace, text)


def to_html(markdown: str, root: Path, missing: list[str] | None = None) -> str:
    body = markdown_to_html(COMMENT.sub("", with_diagrams(markdown, root, missing)))
    return f'<!doctype html><html><head><meta charset="utf-8"><title>Technical report</title><style>{CSS}</style></head><body>{body}</body></html>'


def pdf_pages(pdf: bytes) -> int:
    """Page objects in the PDF (Chromium writes them uncompressed: ``/Type /Page``, never ``/Type /Pages``)."""
    return len(re.findall(rb"/Type\s*/Page(?![s\w])", pdf))


def print_pdf(page_html: str, chromium: Path | None = None) -> bytes:
    from playwright.sync_api import sync_playwright

    footer = (
        '<div style="font-size:7px;width:100%;text-align:center;color:#555">Autonomous RCA Investigator, synthetic data. '
        'Page <span class="pageNumber"></span> of <span class="totalPages"></span></div>'
    )
    with sync_playwright() as playwright:
        options = {"executable_path": str(chromium), "args": ["--no-sandbox"]} if chromium else {}
        browser = playwright.chromium.launch(**options)
        try:
            page = browser.new_page()
            page.set_content(page_html, wait_until="load")
            return page.pdf(
                format="A4",
                print_background=True,
                display_header_footer=True,
                footer_template=footer,
                header_template="<span></span>",
                margin={"top": "15mm", "bottom": "16mm", "left": "15mm", "right": "15mm"},
            )
        finally:
            browser.close()


def verdict(pages: int, draft: bool, target: int = TARGET_PAGES) -> tuple[int, str]:
    """(exit code, message). A non-draft build must be exactly ``target`` pages; a draft only reports how many the content fills."""
    if pages == target:
        return 0, f"OK: the report is {pages} pages."
    if draft:
        return 0, f"DRAFT: the real content fills {pages} of {target} pages; it is not padded."
    return 1, f"FAIL: the report is {pages} pages, the template needs exactly {target}. Use --draft while results are pending."


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build the technical report PDF and check its page count")
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--data", type=Path, default=None, help="artifact folder for the AUTO blocks (default <root>/data)")
    parser.add_argument("--source", type=Path, default=None, help="Markdown source (default docs/report/REPORT.md)")
    parser.add_argument("--out", type=Path, default=None, help="PDF to write (default <data>/report/REPORT.pdf)")
    parser.add_argument("--html", type=Path, default=None, help="also write the HTML here")
    parser.add_argument("--draft", action="store_true", help="do not fail when the page count is not 12")
    parser.add_argument(
        "--chromium",
        type=Path,
        default=None,
        help="a Chromium binary, if Playwright's own download is not installed (or set RCA_CHROMIUM)",
    )
    parser.add_argument("--no-render", action="store_true", help="do not re-render the AUTO blocks before building")
    args = parser.parse_args(argv)
    data = args.data or args.root / "data"
    source = args.source or args.root / "docs" / "report" / "REPORT.md"
    text = source.read_text(encoding="utf-8")
    if not args.no_render:
        text = render_docs.render_text(text, Context(args.root, data), warn=lambda m: print(f"warning: {m}", file=sys.stderr))
    missing: list[str] = []
    page_html = to_html(text, args.root, missing)
    for key in missing:
        print(f"note: no diagram named '*{key}*' in docs/assets/diagrams/ yet; skipped")
    if args.html:
        args.html.parent.mkdir(parents=True, exist_ok=True)
        args.html.write_text(page_html, encoding="utf-8")
    chromium = args.chromium or (Path(os.environ["RCA_CHROMIUM"]) if os.environ.get("RCA_CHROMIUM") else None)
    pdf = print_pdf(page_html, chromium)
    out = args.out or data / "report" / "REPORT.pdf"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(pdf)
    code, message = verdict(pdf_pages(pdf), args.draft)
    print(f"wrote {out}\n{message}")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
