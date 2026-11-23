"""Check the documentation: links, anchors, reachability, headings, status lines, AUTO blocks, stale phrases.

Run `uv run python tools/check_docs.py` (exit 0 = no errors; warnings do not fail unless `--strict`).

Checks (each one has a test that plants the error: tests/unit/test_check_docs.py):
  links      every relative link and image in README.md and docs/**/*.md points to a file that exists, and every #anchor
             points to a heading of the target page. A link from docs/README.md to a *planned* page that does not exist
             yet is a warning (other documentation streams are still writing those pages); any other missing file is an error.
  reach      every markdown file under docs/ is reachable from docs/README.md by following links; README.md links to it.
  headings   named pages contain their required headings.
  status     every page of the documentation set opens with a "Status:" line (older working notes are exempt, see EXEMPT_STATUS).
  auto       AUTO blocks (<!-- AUTO:name --> ... <!-- AUTO:end -->) are paired, not nested, uniquely named and not empty;
             the README headline block exists.
  banned     stale phrases (see BANNED) do not appear in the documentation set.
  paths      backticked repository paths in the pages listed in PATH_CHECKED exist.
  diagrams   ARCHITECTURE.md carries each Mermaid source verbatim and each diagram has its SVG and PNG.
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

DOCS_INDEX = "docs/README.md"

# Pages the other documentation streams are still writing; a missing one linked from the index is a warning.
PLANNED = frozenset(
    f"docs/{name}"
    for name in (
        "INSTALLATION.md",
        "DEPLOYMENT.md",
        "CONFIGURATION.md",
        "API.md",
        "OBSERVABILITY.md",
        "REPRODUCE.md",
        "DESIGN_DECISIONS.md",
        "TRADE_OFFS.md",
        "SECURITY.md",
        "LIMITATIONS.md",
        "ROADMAP.md",
        "EVALUATION_DATASET.md",
        "EVALUATION_RESULTS.md",
        "PERFORMANCE.md",
        "COST_ANALYSIS.md",
        "SMALL_MODEL.md",
        "report/REPORT.md",
    )
)

REQUIRED_HEADINGS: dict[str, tuple[str, ...]] = {
    "README.md": (
        "What it is",
        "The business problem",
        "Headline result",
        "Architecture",
        "Quick start",
        "Where to go next",
    ),
    "docs/PROBLEM_AND_USE_CASE.md": (
        "The business problem",
        "The user",
        "A walk-through",
        "Success criteria",
        "What the system refuses",
        "Why an agent",
    ),
    "docs/ARCHITECTURE.md": (
        "Diagram 1: system context",
        "Diagram 2: the investigation loop",
        "Diagram 3: trust boundaries and deployment",
        "Component table",
    ),
    "docs/DATA_AND_LICENSES.md": ("What is real and what is synthetic", "Data sets used", "Models", "Python dependencies"),
    "docs/TRACEABILITY.md": ("Deliverables", "Requirement by requirement"),
    "docs/GLOSSARY.md": (),
    "docs/README.md": ("By audience", "Conventions for every page"),
}

# Older working notes and stream summaries written before this documentation set; they carry no Status line.
EXEMPT_STATUS = frozenset(
    {
        "docs/HANDOFF.md",
        "docs/PROGRESS.md",
        "docs/deviations.md",
        "docs/calibration.md",
        "docs/detector-tuning.md",
        "docs/OFFICE_NETWORK.md",
        "docs/MODEL_CARD.md",
        "docs/agent/README.md",
        "docs/console/README.md",
        "docs/llm/README.md",
        "docs/remediation/README.md",
        "docs/report/OUTLINE.md",
    }
)
EXEMPT_PREFIXES = ("docs/review/",)  # plans, audits and stream summaries

# (regex, why). Applied to the documentation set (every page that must carry a Status line, plus README.md).
BANNED: tuple[tuple[str, str], ...] = (
    (r"rca-capstone-plan", "stale: the plan repository is not part of this project"),
    (r"450 scripted", "stale: the corpus has 1,000 scripted records"),
    (r"\b450\s+(?:\(soon 1,000\)\s+)?(?:incident )?records", "stale: the corpus has 1,000 scripted records"),
    (
        r"(?:harness|gateway|guardrails?|human[- ]in[- ]the[- ]loop|verdict engine|citation validator|digest)\b[^.\n|]{0,40}"
        r"\bnot built yet\b",
        "false: this part is built (say 'not run' if it was not measured)",
    ),
    (r"\bnot started\b[^.\n|]{0,30}\b(?:evaluation harness|guardrails)\b", "false: built"),
    (r"every `eval-\*` command prints", "stale: the eval commands are wired"),
)

# Pages owned by another stream that still hold a stale phrase: reported as a warning until their owner fixes them.
BANNED_WARN_ONLY = frozenset({"docs/RESPONSIBLE_AI.md"})  # says "450 (soon 1,000) incident records"; the corpus has 1,000

PATH_CHECKED = frozenset({"docs/ARCHITECTURE.md"})
PATH_PREFIXES = ("src/", "tests/", "docs/", "spec/", "tools/", "eval/", "corpus/", "docker/", ".github/")
PATH_FILES = ("Dockerfile", "docker-compose.yml")

DIAGRAMS = (
    ("docs/assets/diagrams/01-system-context", "docs/ARCHITECTURE.md"),
    ("docs/assets/diagrams/02-investigation-loop", "docs/ARCHITECTURE.md"),
    ("docs/assets/diagrams/03-trust-and-deployment", "docs/ARCHITECTURE.md"),
)


@dataclass
class Config:
    docs_index: str = DOCS_INDEX
    planned: frozenset[str] = PLANNED
    required_headings: dict[str, tuple[str, ...]] = field(default_factory=lambda: dict(REQUIRED_HEADINGS))
    exempt_status: frozenset[str] = EXEMPT_STATUS
    exempt_prefixes: tuple[str, ...] = EXEMPT_PREFIXES
    banned: tuple[tuple[str, str], ...] = BANNED
    banned_warn_only: frozenset[str] = BANNED_WARN_ONLY
    path_checked: frozenset[str] = PATH_CHECKED
    diagrams: tuple[tuple[str, str], ...] = DIAGRAMS
    require_readme_headline: bool = True


@dataclass
class Report:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def error(self, where: str, check: str, message: str) -> None:
        self.errors.append(f"{where}: [{check}] {message}")

    def warn(self, where: str, check: str, message: str) -> None:
        self.warnings.append(f"{where}: [{check}] {message}")


FENCE = re.compile(r"^(\s*)(```+|~~~+)")
LINK = re.compile(r"!?\[[^\]\n]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
INLINE_CODE = re.compile(r"`[^`\n]*`")
AUTO_OPEN = re.compile(r"<!--\s*AUTO:([A-Za-z0-9_-]+)\s*-->")
AUTO_END = re.compile(r"<!--\s*AUTO:end\s*-->")
AUTO_ANY = re.compile(r"<!--\s*AUTO:([^>]*?)\s*-->")


def doc_files(root: Path) -> list[Path]:
    files = [root / "README.md"] if (root / "README.md").is_file() else []
    files += sorted((root / "docs").rglob("*.md")) if (root / "docs").is_dir() else []
    return files


def rel(root: Path, path: Path) -> str:
    return path.relative_to(root).as_posix()


def split_fences(text: str) -> list[tuple[str, bool]]:
    """(line, in_code_fence) for every line; fence marker lines count as code."""
    out, marker = [], None
    for line in text.splitlines():
        match = FENCE.match(line)
        if marker is None and match:
            marker = match.group(2)[0]
            out.append((line, True))
        elif marker is not None:
            out.append((line, True))
            if match and match.group(2)[0] == marker:
                marker = None
        else:
            out.append((line, False))
    return out


def prose(text: str) -> str:
    """The text with code fences and inline code blanked out, line count preserved."""
    return "\n".join("" if code else INLINE_CODE.sub("", line) for line, code in split_fences(text))


def slug(heading: str) -> str:
    text = re.sub(r"[`*_~]", "", heading)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text).lower().strip()
    text = re.sub(r"[^\w\- ]", "", text)
    return text.replace(" ", "-")


def anchors(text: str) -> set[str]:
    seen: dict[str, int] = {}
    found: set[str] = set()
    for line, code in split_fences(text):
        match = None if code else HEADING.match(line)
        if match:
            base = slug(match.group(2))
            count = seen.get(base, 0)
            seen[base] = count + 1
            found.add(base if count == 0 else f"{base}-{count}")
    return found


def headings(text: str) -> list[str]:
    return [m.group(2) for line, code in split_fences(text) if not code and (m := HEADING.match(line))]


def normalise_heading(text: str) -> str:
    text = re.sub(r"[`*]", "", text).strip().lower()
    return re.sub(r"^(?:\d+[.)]?\s+)+", "", text)


def links_of(text: str) -> list[str]:
    return [m.group(1) for m in LINK.finditer(prose(text))]


def resolve(root: Path, source: Path, target: str) -> tuple[Path | None, str]:
    """(file the link points to, anchor); None for external links and bare anchors that stay in the page."""
    if re.match(r"^[a-z][a-z0-9+.-]*:", target, re.I):  # http:, https:, mailto:
        return None, ""
    path_part, _, fragment = target.partition("#")
    if not path_part:
        return source, fragment
    return (source.parent / path_part).resolve(), fragment


def check_links(root: Path, files: list[Path], config: Config, report: Report) -> dict[str, set[str]]:
    """Check links and anchors; returns {page: set of pages it links to} (for reachability)."""
    graph: dict[str, set[str]] = {}
    texts = {rel(root, f): f.read_text(encoding="utf-8") for f in files}
    anchor_cache: dict[Path, set[str]] = {}
    for file in files:
        name = rel(root, file)
        graph[name] = set()
        for target in links_of(texts[name]):
            dest, fragment = resolve(root, file, target)
            if dest is None:
                continue
            try:
                dest_rel = dest.relative_to(root.resolve()).as_posix()
            except ValueError:
                report.error(name, "links", f"link leaves the repository: {target}")
                continue
            if not dest.exists():
                message = f"broken link: {target}"
                if name == config.docs_index and dest_rel in config.planned:
                    report.warn(name, "links", f"planned page not written yet: {dest_rel}")
                else:
                    report.error(name, "links", message)
                continue
            if dest.is_dir():
                continue
            if dest.suffix == ".md":
                graph[name].add(dest_rel)
                if fragment:
                    if dest not in anchor_cache:
                        anchor_cache[dest] = anchors(dest.read_text(encoding="utf-8"))
                    if fragment.lower() not in anchor_cache[dest]:
                        report.error(name, "links", f"missing anchor #{fragment} in {dest_rel}")
            elif fragment and dest.suffix != ".md":
                continue
    return graph


def check_reachability(root: Path, files: list[Path], graph: dict[str, set[str]], config: Config, report: Report) -> None:
    if not (root / config.docs_index).is_file():
        report.error(config.docs_index, "reach", "the documentation index is missing")
        return
    if "README.md" in graph and config.docs_index not in graph["README.md"]:
        report.error("README.md", "reach", f"README.md does not link {config.docs_index}")
    seen, todo = {config.docs_index}, [config.docs_index]
    while todo:
        for nxt in graph.get(todo.pop(), ()):
            if nxt not in seen:
                seen.add(nxt)
                todo.append(nxt)
    for file in files:
        name = rel(root, file)
        if name.startswith("docs/") and name not in seen:
            report.error(name, "reach", f"not reachable from {config.docs_index}")


def check_headings(root: Path, config: Config, report: Report) -> None:
    for name, required in config.required_headings.items():
        path = root / name
        if not path.is_file():
            report.error(name, "headings", "required page is missing")
            continue
        have = [normalise_heading(h) for h in headings(path.read_text(encoding="utf-8"))]
        for want in required:
            if not any(h.startswith(want.lower()) for h in have):
                report.error(name, "headings", f"missing required heading: {want!r}")


def needs_status(name: str, config: Config) -> bool:
    if name == "README.md":
        return True
    return name.startswith("docs/") and name not in config.exempt_status and not name.startswith(config.exempt_prefixes)


def check_status(root: Path, files: list[Path], config: Config, report: Report) -> None:
    for file in files:
        name = rel(root, file)
        if not needs_status(name, config):
            continue
        top = [ln for ln in file.read_text(encoding="utf-8").splitlines() if ln.strip()][:4]
        if not any(re.match(r"^Status(?::|\s+on\b)", ln.strip()) for ln in top):
            report.error(name, "status", "the page must open with a 'Status:' line (within the first lines)")


def check_auto(root: Path, files: list[Path], config: Config, report: Report) -> None:
    for file in files:
        name = rel(root, file)
        lines = file.read_text(encoding="utf-8").splitlines()
        open_name, open_line, names, body = None, 0, set(), []
        for number, (line, code) in enumerate(split_fences("\n".join(lines)), start=1):
            if code:
                continue
            for match in AUTO_ANY.finditer(INLINE_CODE.sub("", line)):
                label = match.group(1).strip()
                if label == "end":
                    if open_name is None:
                        report.error(f"{name}:{number}", "auto", "AUTO:end without an opening block")
                    elif not "".join(body).strip():
                        report.error(f"{name}:{open_line}", "auto", f"AUTO block {open_name!r} is empty")
                    open_name, body = None, []
                elif AUTO_OPEN.fullmatch(match.group(0)):
                    if open_name is not None:
                        report.error(f"{name}:{number}", "auto", f"AUTO block {label!r} opens inside {open_name!r}")
                    if label in names:
                        report.error(f"{name}:{number}", "auto", f"duplicate AUTO block name {label!r}")
                    names.add(label)
                    open_name, open_line, body = label, number, []
                else:
                    report.error(f"{name}:{number}", "auto", f"malformed AUTO marker: {match.group(0)}")
            else:
                if open_name is not None:
                    body.append(AUTO_ANY.sub("", line))
        if open_name is not None:
            report.error(f"{name}:{open_line}", "auto", f"AUTO block {open_name!r} is never closed")
        if name == "README.md" and config.require_readme_headline and not ({"headline", "readme_headline"} & set(names)):
            report.error(name, "auto", "the headline AUTO block is missing")


def check_banned(root: Path, files: list[Path], config: Config, report: Report) -> None:
    for file in files:
        name = rel(root, file)
        if not needs_status(name, config):
            continue
        for number, line in enumerate(file.read_text(encoding="utf-8").splitlines(), start=1):
            for pattern, why in config.banned:
                if re.search(pattern, line, re.I):
                    emit = report.warn if name in config.banned_warn_only else report.error
                    emit(f"{name}:{number}", "banned", f"{why} (matches {pattern!r})")


def looks_like_repo_path(token: str) -> bool:
    if any(ch in token for ch in "*<>{}$ ") or "..." in token:
        return False
    return token.startswith(PATH_PREFIXES) or token in PATH_FILES


def check_paths(root: Path, config: Config, report: Report) -> None:
    for name in sorted(config.path_checked):
        path = root / name
        if not path.is_file():
            continue
        for number, (line, code) in enumerate(split_fences(path.read_text(encoding="utf-8")), start=1):
            if code:
                continue
            for token in re.findall(r"`([^`\n]+)`", line):
                if looks_like_repo_path(token) and not (root / token).exists():
                    report.error(f"{name}:{number}", "paths", f"path does not exist: {token}")


def mermaid_blocks(text: str) -> list[str]:
    blocks, current, inside = [], [], False
    for line in text.splitlines():
        if not inside and line.strip() == "```mermaid":
            inside, current = True, []
        elif inside and line.strip().startswith("```"):
            blocks.append("\n".join(current).strip())
            inside = False
        elif inside:
            current.append(line)
    return blocks


def check_diagrams(root: Path, config: Config, report: Report) -> None:
    pages: dict[str, list[str]] = {}
    for base, page in config.diagrams:
        if not (root / page).is_file():
            continue
        if page not in pages:
            pages[page] = mermaid_blocks((root / page).read_text(encoding="utf-8"))
        for ext in ("mmd", "svg", "png"):
            if not (root / f"{base}.{ext}").is_file():
                report.error(page, "diagrams", f"missing {base}.{ext}")
        source = root / f"{base}.mmd"
        if source.is_file() and source.read_text(encoding="utf-8").strip() not in pages[page]:
            report.error(page, "diagrams", f"the Mermaid block in the page differs from {base}.mmd")
        for ext in ("svg", "png"):
            if (root / f"{base}.{ext}").is_file() and (root / f"{base}.{ext}").stat().st_size < 1000:
                report.error(page, "diagrams", f"{base}.{ext} is suspiciously small")


def check(root: Path, config: Config | None = None) -> Report:
    config = config or Config()
    root = root.resolve()
    report = Report()
    files = doc_files(root)
    graph = check_links(root, files, config, report)
    check_reachability(root, files, graph, config, report)
    check_headings(root, config, report)
    check_status(root, files, config, report)
    check_auto(root, files, config, report)
    check_banned(root, files, config, report)
    check_paths(root, config, report)
    check_diagrams(root, config, report)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1], help="repository root")
    parser.add_argument("--strict", action="store_true", help="treat warnings as errors")
    args = parser.parse_args(argv)
    report = check(args.root)
    for line in report.warnings:
        print(f"warning: {line}")
    for line in report.errors:
        print(f"error: {line}")
    failed = bool(report.errors) or (args.strict and bool(report.warnings))
    print(f"check_docs: {len(report.errors)} error(s), {len(report.warnings)} warning(s)")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
