"""Inline SVG bar charts with 95% interval whiskers for the report, drawn from the same artifacts as the AUTO blocks.

No chart library: each chart is a few lines of SVG in the report's palette (see CSS in tools/build_report.py).
A chart whose artifact
is missing returns None, and the report drops its directive.
Values are never typed here; they come from `Context`.
"""

import html
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from render_docs_core import Context  # noqa: E402
from render_docs_report import SYSTEMS, retrieval_sources  # noqa: E402

PALETTE = ("#1f4e79", "#6aa3d5", "#d9a62e")  # the report's accent, a lighter tint of it, and its warning amber
INK, MUTED, RULE = "#1b1f24", "#5b6573", "#d3d9e1"
FONT = 'font-family="Inter, Helvetica, Arial, sans-serif"'


def _number(value: float) -> str:
    return f"{value:.2f}"


def _line(x1: float, x2: float, y1: float, y2: float, stroke: str, width: float = 1, dash: str = "") -> str:
    extra = f' stroke-dasharray="{dash}"' if dash else ""
    coords = " ".join(f'{k}="{_number(v)}"' for k, v in (("x1", x1), ("x2", x2), ("y1", y1), ("y2", y2)))
    return f'<line {coords} stroke="{stroke}" stroke-width="{width}"{extra}/>'


def bar_chart(categories: list[str], series: list[dict], *, label: str, width: int = 640, height: int = 250) -> str:
    """Grouped bars on a 0 to 1 axis. ``series`` is [{name, points}]; ``points`` has one
    {point, low, high, chance?} or None per category.

    A whisker spans the interval; a short dashed tick marks a chance baseline where one is given."""
    left, right, top, bottom = 44, 12, 14, 62
    inner_w, inner_h = width - left - right, height - top - bottom

    def y(value: float) -> float:
        return top + inner_h * (1 - min(max(value, 0.0), 1.0))

    box = f'xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" role="img" aria-label="{html.escape(label)}"'
    svg = f"<svg {box} {FONT}>"
    out = [svg]
    for tick in (0, 0.25, 0.5, 0.75, 1):
        out.append(_line(left, width - right, y(tick), y(tick), RULE, 0.6))
        at = f'x="{left - 6}" y="{_number(y(tick) + 3)}"'
        out.append(f'<text {at} font-size="9" fill="{MUTED}" text-anchor="end">{tick:g}</text>')
    group_w = inner_w / max(len(categories), 1)
    bar_w = min(30.0, group_w * 0.8 / max(len(series), 1))
    for c, category in enumerate(categories):
        start = left + group_w * c + (group_w - bar_w * len(series)) / 2
        for s, line in enumerate(series):
            point = line["points"][c]
            if not point or point.get("point") is None:
                continue
            x, mid = start + bar_w * s, start + bar_w * s + bar_w / 2
            bar = (_number(x + 1), _number(y(point["point"])), _number(bar_w - 2), _number(y(0) - y(point["point"])))
            out.append(f'<rect x="{bar[0]}" y="{bar[1]}" width="{bar[2]}" height="{bar[3]}" fill="{PALETTE[s % len(PALETTE)]}"/>')
            if point.get("low") is not None and point.get("high") is not None:
                out.append(_line(mid, mid, y(point["low"]), y(point["high"]), INK))
                out += [_line(mid - 3, mid + 3, y(edge), y(edge), INK) for edge in (point["low"], point["high"])]
            if point.get("chance") is not None:
                out.append(_line(x, x + bar_w, y(point["chance"]), y(point["chance"]), MUTED, 1, "2 1.5"))
        centre = _number(left + group_w * (c + 0.5))
        at = f'x="{centre}" y="{height - bottom + 14}"'
        out.append(f'<text {at} font-size="9" fill="{INK}" text-anchor="middle">{html.escape(category)}</text>')
    for s, line in enumerate(series):  # legend, one row under the axis
        x = left + 150 * s
        out.append(f'<rect x="{x}" y="{height - 22}" width="9" height="9" fill="{PALETTE[s % len(PALETTE)]}"/>')
        out.append(f'<text x="{x + 13}" y="{height - 14}" font-size="9" fill="{INK}">{html.escape(line["name"])}</text>')
    out.append("</svg>")
    return "".join(out)


def systems_chart(ctx: Context) -> str | None:
    """Pass rate, outcome accuracy and top-1 recall per system, from the run used for claims (held-out if it exists, else dev)."""
    found = [(name, ctx.metrics(run)) for system, name in SYSTEMS if (run := ctx.best(system))]
    if not found:
        return None
    keys = (("pass rate", "pass_rate"), ("outcome accuracy", "outcome_accuracy"), ("top-1 recall (single)", "top1_recall_single"))
    series = [{"name": title, "points": [metrics[key] for _, metrics in found]} for title, key in keys]
    return bar_chart([name for name, _ in found], series, label="Systems compared, 95% intervals")


def retrieval_chart(ctx: Context) -> str | None:
    """MRR, success@5 and recall@5 per retrieval mode with the chance level of each; the first artifact that exists is drawn."""
    sources = retrieval_sources(ctx)
    if not sources:
        return None
    cells = sources[0][3][:8]
    keys = (("MRR", "mrr"), ("success@5", "success@5"), ("recall@5", "recall@5"))
    series = [{"name": title, "points": [pooled["metrics"][key] for _, pooled in cells]} for title, key in keys]
    return bar_chart([name for name, _ in cells], series, label="Retrieval by mode, 95% intervals, dashes mark chance")


CHARTS = {"systems": systems_chart, "retrieval": retrieval_chart}
