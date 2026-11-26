"""tools/build_submission_pdf.py: the links page names every deliverable, and an unfinished link file cannot be submitted."""

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("build_submission_pdf", ROOT / "tools" / "build_submission_pdf.py")
tool = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tool)

FULL = {
    "folder": "https://drive.example/f",
    "report": "https://drive.example/r",
    "demo_video": "https://drive.example/v",
    "repository": "https://github.example/repo",
    "repository_tag": "v1.0-submission",
    "evaluation_report": "https://drive.example/e",
    "langfuse_traces": ["https://cloud.example/t1", "https://cloud.example/t2"],
    "langfuse_screenshots": "https://drive.example/s",
}


def test_a_complete_file_passes_and_renders_every_link():
    assert tool.check(FULL, draft=False) == []
    text = tool.render(FULL)
    urls = ("drive.example/f", "drive.example/r", "drive.example/v", "github.example/repo", "cloud.example/t2", "drive.example/e")
    assert all(url in text for url in urls)
    assert "link pending" not in text and "v1.0-submission" in text


def test_a_placeholder_or_non_https_link_is_refused_unless_it_is_a_draft():
    partial = {**FULL, "demo_video": "", "langfuse_traces": ["http://insecure.example", ""]}
    problems = tool.check(partial, draft=False)
    assert any(p.startswith("demo_video") for p in problems) and any(p.startswith("langfuse_traces") for p in problems)
    assert tool.check(partial, draft=True) == []
    assert "link pending" in tool.render(partial)


def test_the_links_file_in_the_repository_has_every_key_the_page_needs():
    import json

    links = json.loads((ROOT / "docs" / "submission" / "links.json").read_text(encoding="utf-8"))
    needed = {"folder", "report", "demo_video", "repository", "evaluation_report", "langfuse_traces", "langfuse_screenshots"}
    assert needed <= set(links)
