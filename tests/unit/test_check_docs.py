"""tools/check_docs.py: a clean tree passes, and each planted error is reported by the check that owns it."""

import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("check_docs", ROOT / "tools" / "check_docs.py")
check_docs = importlib.util.module_from_spec(spec)
sys.modules["check_docs"] = check_docs
spec.loader.exec_module(check_docs)

GOOD = {
    "README.md": "# Title\n\nStatus: ok.\n\n## Headline result\n\n<!-- AUTO:headline -->\npending\n<!-- AUTO:end -->\n\n"
    "See [the index](docs/README.md).\n",
    "docs/README.md": "# Index\n\nStatus: ok.\n\n[A](A.md) [B](B.md#second-part) [planned](LATER.md)\n",
    "docs/A.md": "# A\n\nStatus: ok.\n\nPath `src/x.py` and [back](README.md).\n",
    "docs/B.md": "# B\n\nStatus: ok.\n\n## Second part\n\ntext\n",
    "src/x.py": "",
}


def config(**changes):
    base = dict(
        planned=frozenset({"docs/LATER.md"}),
        required_headings={"docs/B.md": ("Second part",)},
        exempt_status=frozenset(),
        exempt_prefixes=(),
        banned=check_docs.BANNED,
        banned_warn_only=frozenset(),
        path_checked=frozenset({"docs/A.md"}),
        diagrams=(),
        require_readme_headline=True,
    )
    base.update(changes)
    return check_docs.Config(**base)


def tree(tmp_path, **overrides):
    files = {**GOOD, **overrides}
    for name, text in files.items():
        if text is None:
            continue
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return tmp_path


def run(tmp_path, cfg=None, **overrides):
    return check_docs.check(tree(tmp_path, **overrides), cfg or config())


def checks(report):
    return {line.split("[")[1].split("]")[0] for line in report.errors}


def test_a_clean_tree_passes_and_a_planned_page_is_a_warning(tmp_path):
    report = run(tmp_path)
    assert report.errors == []
    assert any("LATER.md" in w for w in report.warnings)


def test_a_planned_page_is_only_forgiven_from_the_index(tmp_path):
    report = run(tmp_path, **{"docs/A.md": GOOD["docs/A.md"] + "[x](LATER.md)\n"})
    assert "links" in checks(report)


def test_broken_link_fails(tmp_path):
    assert "links" in checks(run(tmp_path, **{"docs/A.md": GOOD["docs/A.md"] + "[x](nope.md)\n"}))


def test_broken_image_fails(tmp_path):
    assert "links" in checks(run(tmp_path, **{"docs/A.md": GOOD["docs/A.md"] + "![x](nope.png)\n"}))


def test_missing_anchor_fails_and_good_anchor_passes(tmp_path):
    report = run(tmp_path, **{"docs/A.md": GOOD["docs/A.md"] + "[x](B.md#no-such)\n"})
    assert any("missing anchor #no-such" in e for e in report.errors)


def test_anchor_in_the_same_page(tmp_path):
    ok = run(tmp_path, **{"docs/B.md": GOOD["docs/B.md"] + "[x](#second-part)\n"})
    assert ok.errors == []
    bad = run(tmp_path, **{"docs/B.md": GOOD["docs/B.md"] + "[x](#nope)\n"})
    assert "links" in checks(bad)


def test_links_inside_code_are_ignored(tmp_path):
    text = GOOD["docs/A.md"] + "`[x](nope.md)`\n\n```\n[y](nope2.md)\n```\n"
    assert run(tmp_path, **{"docs/A.md": text}).errors == []


def test_external_links_are_not_checked(tmp_path):
    assert run(tmp_path, **{"docs/A.md": GOOD["docs/A.md"] + "[x](https://example.com/a#b)\n"}).errors == []


def test_unreachable_page_fails(tmp_path):
    report = run(tmp_path, **{"docs/orphan.md": "# O\n\nStatus: ok.\n"})
    assert any("orphan.md" in e and "reach" in e for e in report.errors)


def test_page_reachable_through_another_page_passes(tmp_path):
    files = {"docs/A.md": GOOD["docs/A.md"] + "[c](C.md)\n", "docs/C.md": "# C\n\nStatus: ok.\n"}
    assert run(tmp_path, **files).errors == []


def test_readme_must_link_the_index(tmp_path):
    report = run(tmp_path, **{"README.md": GOOD["README.md"].replace("[the index](docs/README.md)", "nothing")})
    assert any("does not link" in e for e in report.errors)


def test_missing_required_heading_fails(tmp_path):
    report = run(tmp_path, **{"docs/B.md": "# B\n\nStatus: ok.\n\n## Other\n"})
    assert any("Second part" in e for e in report.errors)


def test_required_heading_matches_with_numbering(tmp_path):
    files = {
        "docs/B.md": "# B\n\nStatus: ok.\n\n## 4. Second part of it\n",
        "docs/README.md": GOOD["docs/README.md"].replace("#second-part", ""),
    }
    assert run(tmp_path, **files).errors == []


def test_missing_required_page_fails(tmp_path):
    report = run(tmp_path, cfg=config(required_headings={"docs/Z.md": ("x",)}))
    assert any("Z.md" in e and "missing" in e for e in report.errors)


def test_missing_status_line_fails(tmp_path):
    report = run(tmp_path, **{"docs/B.md": "# B\n\n## Second part\n\ntext\n"})
    assert any("B.md" in e and "status" in e for e in report.errors)


def test_exempt_page_needs_no_status_line(tmp_path):
    cfg = config(exempt_status=frozenset({"docs/B.md"}))
    assert run(tmp_path, cfg, **{"docs/B.md": "# B\n\n## Second part\n"}).errors == []


def test_status_on_a_date_is_accepted(tmp_path):
    assert run(tmp_path, **{"docs/B.md": "# B\n\nStatus on 22 Nov 2026. x\n\n## Second part\n"}).errors == []


@pytest.mark.parametrize(
    "text, fragment",
    [
        ("<!-- AUTO:headline -->\nx\n", "never closed"),
        ("<!-- AUTO:headline -->\n<!-- AUTO:end -->\n", "empty"),
        ("<!-- AUTO:end -->\n", "without an opening"),
        ("<!-- AUTO:a -->\nx\n<!-- AUTO:b -->\ny\n<!-- AUTO:end -->\n", "opens inside"),
        ("<!-- AUTO:a -->\nx\n<!-- AUTO:end -->\n<!-- AUTO:a -->\ny\n<!-- AUTO:end -->\n", "duplicate"),
        ("<!-- AUTO: -->\n", "malformed"),
    ],
)
def test_malformed_auto_blocks_fail(tmp_path, text, fragment):
    report = run(tmp_path, **{"docs/A.md": GOOD["docs/A.md"] + "\n" + text})
    assert any("auto" in e and fragment in e for e in report.errors), report.errors


def test_auto_marker_inside_code_is_ignored(tmp_path):
    text = GOOD["docs/A.md"] + "\nWrite `<!-- AUTO:name -->` like this.\n\n```\n<!-- AUTO:x -->\n```\n"
    assert run(tmp_path, **{"docs/A.md": text}).errors == []


def test_readme_needs_the_headline_block(tmp_path):
    readme = "# T\n\nStatus: ok.\n\n## Headline result\n\n[i](docs/README.md)\n"
    assert any("headline" in e for e in run(tmp_path, **{"README.md": readme}).errors)


@pytest.mark.parametrize(
    "phrase", ["built to the plan rca-capstone-plan", "450 scripted records", "The harness is not built yet."]
)
def test_banned_phrases_fail(tmp_path, phrase):
    report = run(tmp_path, **{"docs/A.md": GOOD["docs/A.md"] + phrase + "\n"})
    assert "banned" in checks(report)


def test_not_built_yet_is_allowed_for_the_agent_loop(tmp_path):
    report = run(tmp_path, **{"docs/A.md": GOOD["docs/A.md"] + "The agent loop is not built yet.\n"})
    assert report.errors == []


def test_banned_phrase_on_a_warn_only_page_is_a_warning(tmp_path):
    cfg = config(banned_warn_only=frozenset({"docs/A.md"}))
    report = run(tmp_path, cfg, **{"docs/A.md": GOOD["docs/A.md"] + "450 scripted\n"})
    assert report.errors == [] and any("banned" in w for w in report.warnings)


def test_banned_phrase_in_an_exempt_page_is_ignored(tmp_path):
    cfg = config(exempt_status=frozenset({"docs/A.md"}))
    assert run(tmp_path, cfg, **{"docs/A.md": "# A\n\n450 scripted [b](README.md)\n"}).errors == []


def test_nonexistent_backticked_path_fails(tmp_path):
    report = run(tmp_path, **{"docs/A.md": GOOD["docs/A.md"] + "also `src/missing.py`\n"})
    assert "paths" in checks(report)


def test_wildcard_and_placeholder_paths_are_skipped(tmp_path):
    text = GOOD["docs/A.md"] + "`src/rca/*.py` `tests/<name>.py` `src/...`\n"
    assert run(tmp_path, **{"docs/A.md": text}).errors == []


def diagram_tree(page_block, mmd="flowchart TB\n  A-->B", svg=True, png=True):
    files = {"docs/A.md": GOOD["docs/A.md"] + f"\n```mermaid\n{page_block}\n```\n", "docs/assets/d/one.mmd": mmd}
    if svg:
        files["docs/assets/d/one.svg"] = "<svg>" + "x" * 1200 + "</svg>"
    if png:
        files["docs/assets/d/one.png"] = "x" * 1200
    return files


def diagram_config():
    return config(diagrams=(("docs/assets/d/one", "docs/A.md"),))


def test_diagram_matching_its_source_with_exports_passes(tmp_path):
    report = run(tmp_path, diagram_config(), **diagram_tree("flowchart TB\n  A-->B"))
    assert report.errors == []


def test_diagram_block_that_differs_from_its_source_fails(tmp_path):
    report = run(tmp_path, diagram_config(), **diagram_tree("flowchart TB\n  A-->C"))
    assert any("differs" in e for e in report.errors)


@pytest.mark.parametrize("missing", ["svg", "png"])
def test_missing_export_fails(tmp_path, missing):
    files = diagram_tree("flowchart TB\n  A-->B", **{missing: False})
    assert any(f"one.{missing}" in e for e in run(tmp_path, diagram_config(), **files).errors)


def test_the_real_repository_passes():
    report = check_docs.check(ROOT)
    assert report.errors == [], "\n".join(report.errors)


def test_main_exit_codes(tmp_path, capsys, monkeypatch):
    tree(tmp_path)
    assert check_docs.main(["--root", str(tmp_path)]) == 1  # the tiny tree misses the real required pages
    assert "error" in capsys.readouterr().out
    warned = check_docs.Report(warnings=["x: [links] w"])
    monkeypatch.setattr(check_docs, "check", lambda root: warned)
    assert check_docs.main(["--root", str(tmp_path)]) == 0
    assert check_docs.main(["--root", str(tmp_path), "--strict"]) == 1
