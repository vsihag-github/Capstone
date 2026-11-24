"""Page budget of the report (``tools/build_report.py --report-check``): where each section starts and ends in the printed PDF.

Chromium writes a PDF outline (bookmarks) with one entry per heading and the page object and height of each. We read those
entries, so the page counts come from the same layout that is printed, not from an estimate. A sentinel heading at the end of
the document marks where the text stops on the last page. Nothing here adds text: the advice only says where real content is
short or long against the page budget of docs/report/OUTLINE.md section 4.
"""

import re

TARGET_PAGES = 12
BUDGET = {  # section number (0 = Summary) -> pages, as in docs/report/OUTLINE.md section 4; they sum to 12.0
    0: 0.5, 1: 1.0, 2: 1.0, 3: 1.5, 4: 1.5, 5: 1.5, 6: 2.0, 7: 1.0, 8: 1.0, 9: 0.5, 10: 0.5,
}  # fmt: skip
SENTINEL = "END-OF-REPORT-CHECK"
PAGE_H, TOP, BOTTOM = 841.89, 68.03, 62.36  # A4 height, top and bottom margins of the stylesheet, in points
USABLE = PAGE_H - TOP - BOTTOM
SLACK = 0.25  # a section within a quarter page of its budget is left alone


def page_order(pdf: bytes) -> list[int]:
    """Object numbers of the pages in reading order: the page tree is walked from its root through every /Kids list."""
    nodes = {int(m[1]): m[2] for m in re.finditer(rb"(?<!\d)(\d+)\s+0\s+obj\s*<<(/Type\s*/Pages\b[^<>]*?)>>", pdf, flags=re.S)}
    roots = [n for n, body in nodes.items() if b"/Parent" not in body]

    def walk(number: int) -> list[int]:
        if number not in nodes:
            return [number]
        kids = re.search(rb"/Kids\s*\[([^\]]*)\]", nodes[number])
        return [page for kid in re.findall(rb"(\d+)\s+0\s+R", kids[1]) for page in walk(int(kid))] if kids else []

    return walk(roots[0]) if roots else []


def outline(pdf: bytes) -> list[tuple[str, int, float]]:
    """(heading text, page object, y from the bottom of the page) for every outline entry, in document order."""
    entries = []
    for match in re.finditer(
        rb"/Title\s*\(((?:[^()\\]|\\.)*)\)\s*/Dest\s*\[(\d+)\s+0\s+R\s*/XYZ\s+[-\d.]+\s+([-\d.]+)", pdf, flags=re.S
    ):
        title = match[1].decode("latin-1").replace("\\(", "(").replace("\\)", ")")
        entries.append((title, int(match[2]), float(match[3])))
    return entries


def position(order: list[int], page: int, y: float) -> float:
    """Pages from the top of page 1 to this point (1.0 is the end of the first page's text area)."""
    return order.index(page) + min(max((PAGE_H - TOP - y) / USABLE, 0.0), 1.0)


def section_key(title: str) -> int | None:
    if title == "Summary":
        return 0
    found = re.match(r"(\d+)\. ", title)
    return int(found[1]) if found else None


def layout(pdf: bytes) -> list[dict]:
    """One row per section: start, end, pages used and budget. The text before the Summary is the front matter."""
    order, entries = page_order(pdf), outline(pdf)
    points = sorted(((t, position(order, p, y)) for t, p, y in entries if p in order), key=lambda item: item[1])
    end = next((at for t, at in points if t == SENTINEL), None)
    if end is None or not points:
        return []
    sections = [(section_key(t), t, at) for t, at in points if section_key(t) is not None]
    rows = []
    for i, (key, title, start) in enumerate(sections):
        stop = sections[i + 1][2] if i + 1 < len(sections) else end
        rows.append({"key": key, "title": title, "start": start, "pages": stop - start, "budget": BUDGET.get(key)})
    front = sections[0][2] if sections else 0.0
    return [{"key": None, "title": "front matter (title, status, contents)", "start": 0.0, "pages": front, "budget": None}, *rows]


def advice(rows: list[dict], printed_pages: int, pending_blocks: int, target: int = TARGET_PAGES) -> list[str]:
    """Plain sentences: which sections to expand or trim. Expansion means real content (a result, a figure), never filler."""
    if not rows:
        return ["no section layout could be read from the PDF outline"]
    used = sum(r["pages"] for r in rows)
    lines = [f"text fills {used:.2f} pages; the PDF has {printed_pages}; the template needs exactly {target}."]
    short = sorted((r for r in rows if r["budget"] and r["budget"] - r["pages"] > SLACK), key=lambda r: r["pages"] - r["budget"])
    long = sorted((r for r in rows if r["budget"] and r["pages"] - r["budget"] > SLACK), key=lambda r: r["budget"] - r["pages"])
    if pending_blocks:
        lines.append(
            f"{pending_blocks} pending messages remain in the report; real tables and charts are longer, so expect more pages."
        )
    if printed_pages < target:
        lines.append(f"short by {target - printed_pages} page(s): expand with real content, never padding:")
        lines += [
            f"  expand {r['title']}: {r['pages']:.2f} of {r['budget']:.1f} pages ({r['budget'] - r['pages']:.2f} to fill)"
            for r in short
        ]
    elif printed_pages > target:
        lines.append(f"over by {printed_pages - target} page(s): trim:")
        lines += [
            f"  trim {r['title']}: {r['pages']:.2f} of {r['budget']:.1f} pages ({r['pages'] - r['budget']:.2f} over)"
            for r in long
        ]
    else:
        lines.append("the page count is right; check the last page is not nearly empty before relying on it.")
    return lines


def render(rows: list[dict]) -> str:
    out = [f"{'section':<62}{'start':>7}{'pages':>7}{'budget':>8}{'delta':>7}"]
    for r in rows:
        budget = "" if r["budget"] is None else f"{r['budget']:.1f}"
        delta = "" if r["budget"] is None else f"{r['pages'] - r['budget']:+.2f}"
        out.append(f"{r['title'][:60]:<62}{r['start'] + 1:>7.2f}{r['pages']:>7.2f}{budget:>8}{delta:>7}")
    return "\n".join(out)
