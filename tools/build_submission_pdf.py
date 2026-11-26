#!/usr/bin/env python3
"""Build the two PDFs of the upGrad submission: the list of deliverable links, and the evaluation-report PDF.

    uv run python tools/build_submission_pdf.py links [--draft]
        -> docs/submission/CAPSTONE_SUBMISSION.pdf from docs/submission/links.json
    uv run python tools/build_submission_pdf.py eval
        -> docs/submission/EVALUATION_REPORT.pdf from docs/EVAL_METRICS.md

The submission PDF is what is uploaded to the LMS: it only compiles public links to the deliverables. Without --draft the
build refuses an empty or non-https link, so a placeholder can never be submitted. Chromium: RCA_CHROMIUM or Playwright's own.
"""

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "src"))

LINKS = ROOT / "docs" / "submission" / "links.json"
PLACEHOLDER = "link pending"
RESULT = (
    "On 60 held-out incidents (one run each) the agent is **level with a code-only baseline** on accuracy "
    "(pass rate 0.78 against 0.77). A small model alone **cannot abstain**: 30% against 80% for the code "
    "(paired difference +0.50, exact McNemar p = 0.002), which is why code owns every verdict. Retrieval changed no "
    "verdict in this design. The model judge failed its calibration, and the report states every defect we found "
    "and every evaluation we did not run."
)
RUN_IT = (
    "```bash\n"
    "git clone <repository link> && cd agentic-ai-capstone\n"
    "uv sync --group ui\n"
    "docker compose up --build   # shop 8100, investigator 8200, UI 8501, all on 127.0.0.1\n"
    "```\n\n"
    "Or without Docker: `uv run rca start`, then `uv run python -m rca.ui`. "
    "The README opens with the result and the full setup.\n"
)


CHECKLIST = """## To do before submission (this page is in the draft only)

| # | Link | How to make it public | Owner |
|---|---|---|---|
| 1 | Capstone folder | Google Drive: new folder, upload everything from `bash tools/make_submission_folder.sh` plus the demo video, \
Share, General access "Anyone with the link", role Viewer (downloads must stay allowed) | |
| 2 | Technical report | the file `01_technical_report_12_pages.pdf` in that folder: Share, copy link | |
| 3 | Demo video | the mp4 (under 10 minutes, with subtitles) in the same folder: Share, copy link | |
| 4 | Git repository | GitHub: Settings, General, Change visibility, Public (after tag `v1.0-submission`); copy the repository URL | |
| 5 | Langfuse traces | open an agent trace, Share, publicly share this trace, copy the URL (two traces); screenshots: the folder \
`05_langfuse_screenshots` | |
| 6 | Evaluation report | the file `02_evaluation_report.pdf` in the folder: Share, copy link | |

Then: put the links in `docs/submission/links.json`, run `uv run python tools/build_submission_pdf.py links` (it refuses any empty or \
non-https link), **open every link in a private browser window**, and upload `docs/submission/CAPSTONE_SUBMISSION.pdf` to the \
LMS (module Production Deployment and Industry Capstone, asset Capstone Submission). Deadline 27 Nov 2026, 11:59 PM IST.
"""  # noqa: E501


def check(links: dict, draft: bool) -> list[str]:
    """The problems with the links (an empty list when the file can be submitted)."""
    problems = []
    for key, value in links.items():
        if key.startswith("_") or key == "repository_tag":
            continue
        for item in value if isinstance(value, list) else [value]:
            if not isinstance(item, str) or not item.startswith("https://"):
                problems.append(f"{key}: needs a public https link")
    return [] if draft else problems


def cell(url: str | None, text: str = "open") -> str:
    return f"[{text}]({url})" if url else PLACEHOLDER


def render(links: dict) -> str:
    """The Markdown of the submission page (links only; a missing link prints 'link pending')."""
    traces = links.get("langfuse_traces") or [""]
    trace_cells = "; ".join(
        cell(u, f"trace {i + 1}") if u else f"trace {i + 1}: {PLACEHOLDER}" for i, u in enumerate(traces)
    )
    tag = links.get("repository_tag", "v1.0-submission")
    rows = [
        ("1", "Capstone folder", "every file below in one folder", cell(links.get("folder"))),
        ("2", "Technical report", "12 pages: design, evaluation, compensating for a small model", cell(links.get("report"))),
        ("3", "Demo video", "about 9 minutes: detection, investigation, approval, results", cell(links.get("demo_video"))),
        ("4", "Git repository", f"the full agent stack, tag `{tag}`", cell(links.get("repository"))),
        ("5", "Trace dashboard", "Langfuse traces of real agent investigations", trace_cells),
        ("5", "Trace screenshots", "trace list, span tree, one model call", cell(links.get("langfuse_screenshots"))),
        ("6", "Evaluation report", "three layers, held-out results, taxonomy", cell(links.get("evaluation_report"))),
    ]
    table = "\n".join(f"| {a} | {b} | {c} | {d} |" for a, b, c, d in rows)
    return (
        "# Autonomous RCA Investigator: capstone deliverables\n\n"
        "Status: Track B capstone, submitted 27 Nov 2026. Every link below is public (anyone with the link can view "
        "and download). All data is synthetic.\n\n"
        f"## Deliverables\n\n| # | Deliverable | What it is | Link |\n|---|---|---|---|\n{table}\n\n"
        f"## The result in four lines\n\n{RESULT}\n\n"
        f"## Run it\n\n{RUN_IT}"
    )


def build_pdf(markdown: str, label: str, title_block: bool = True) -> bytes:
    import build_report

    page, running, draft = build_report.to_document(markdown, ROOT, [], title_block=title_block, label=label)
    chromium = Path(os.environ["RCA_CHROMIUM"]) if os.environ.get("RCA_CHROMIUM") else None
    return build_report.print_pdf(page, chromium, running=running, draft=draft, label=label)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("what", choices=("links", "eval"))
    parser.add_argument("--draft", action="store_true", help="links: build with placeholders, for a preview")
    args = parser.parse_args(argv)
    if args.what == "links":
        links = json.loads(LINKS.read_text(encoding="utf-8"))
        problems = check(links, args.draft)
        if problems:
            print("\n".join(problems))
            return 1
        name = "CAPSTONE_SUBMISSION_DRAFT.pdf" if args.draft else "CAPSTONE_SUBMISSION.pdf"
        out = LINKS.with_name(name)
        markdown = render(links) + ("\n" + CHECKLIST if args.draft else "")
        out.write_bytes(build_pdf(markdown, "capstone deliverables", title_block=False))
    else:
        out = LINKS.with_name("EVALUATION_REPORT.pdf")
        out.write_bytes(build_pdf((ROOT / "docs" / "EVAL_METRICS.md").read_text(encoding="utf-8"), "evaluation report"))
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
