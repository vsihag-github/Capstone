"""Deterministic human-review pack for the 23 references and a 10% scripted sample.

Generating this pack does NOT constitute human review or verify authorship of any record.
"""

import random
from pathlib import Path

from rca.core.spec import Spec
from rca.corpus.check import check
from rca.corpus.facts import spec_hash

SAMPLE_SEED = 61026


def write_review_pack(root: Path, spec: Spec, output: Path, *, spec_dir: Path = Path("spec")) -> Path:
    """Write a reproducible Markdown bundle for people to annotate; include validation and full source text."""
    if output.exists():
        raise FileExistsError(f"review pack already exists: {output}")
    references = sorted((root / "reference").glob("*.md"))
    scripted = sorted((root / "records" / "scripted").glob("*.md"))
    selected = sorted(random.Random(SAMPLE_SEED).sample(scripted, min(45, len(scripted))))
    problems = check(root, spec, require_handwritten=True)
    headings = [
        "# Corpus human review pack (NOT YET REVIEWED)",
        "",
        f"Sampling seed: {SAMPLE_SEED}; scripted sample: {len(selected)} of {len(scripted)}; references: {len(references)}.",
        f"Specification SHA-256: {spec_hash(spec_dir)}.",
        "Reviewer(s), date, findings, corrections and sign-off: to be supplied by the team in corpus/REVIEW.md.",
        "Historical incidents are hints, never evidence for a live alert.",
        "",
        "## Automated checker results",
        "",
        *(f"- {issue}" for issue in problems),
        *(["- No automated issues found (human review still required)."] if not problems else []),
        "",
        "## Selected records",
        "",
        *(f"- {path.relative_to(root)}" for path in selected),
        "",
    ]
    for path in [*references, *selected]:
        headings.extend((f"## Review: {path.relative_to(root)}", "", path.read_text(encoding="utf-8"), ""))
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8") as stream:
        stream.write("\n".join(headings))
    return output
