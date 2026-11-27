"""Replace scripted incident records with the staged model-written ones, but only while the merged corpus stays valid.

Staged records live outside corpus/ (the index reads every front-matter file under it). Promotion overlays them on a copy of
the corpus, runs the structural check and the semantic audit over the whole copy, puts the deterministic record back for any
id that fails, and repeats until the copy is clean. Only then are the surviving records copied into the real corpus, so a bad
model-written record can never reach the index and cross-record rules (five-word overlap, mix counts) are judged together.
"""

import re
import shutil
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from rca.core.spec import Spec
from rca.corpus.audit import audit
from rca.corpus.check import check

ID = re.compile(r"inc-\d{4}")
MAX_ROUNDS = 6  # each round puts back at least one record, so this only bounds a pathological cascade


@dataclass
class Promotion:
    promoted: list[str] = field(default_factory=list)
    kept: dict[str, str] = field(default_factory=dict)  # id -> the first problem that kept its deterministic record
    problems: list[str] = field(default_factory=list)  # problems no staged record can be blamed for; nothing was copied


def _problems(root: Path, spec: Spec) -> list[str]:
    found = check(root, spec)
    found += [f"{doc}: {item.rule}: {item.message}" for doc, items in audit(root, spec).items() for item in items]
    return found


def _records(root: Path) -> Path:
    return root / "records" / "scripted"


def promote(spec: Spec, root: Path, staged: Path) -> Promotion:
    candidates = {path.stem: path for path in sorted(_records(staged).glob("inc-*.md"))}
    result = Promotion()
    with tempfile.TemporaryDirectory() as scratch:
        work = Path(scratch) / "corpus"
        shutil.copytree(root, work, ignore=shutil.ignore_patterns("cards*", "audit"))
        for identifier, path in candidates.items():
            shutil.copyfile(path, _records(work) / f"{identifier}.md")
        live = set(candidates)
        for _ in range(MAX_ROUNDS):
            blamed: dict[str, str] = {}
            for problem in _problems(work, spec):
                named = [identifier for identifier in ID.findall(problem) if identifier in live]
                if not named:
                    result.problems.append(problem)
                else:
                    blamed.setdefault(named[0], problem)
            if result.problems or not blamed:
                break
            for identifier, problem in blamed.items():  # the deterministic record stays for this id
                shutil.copyfile(_records(root) / f"{identifier}.md", _records(work) / f"{identifier}.md")
                live.discard(identifier)
                result.kept[identifier] = problem[:240]
        else:
            result.problems.append(f"still invalid after {MAX_ROUNDS} rounds of putting records back")
        if result.problems:
            return result
        for identifier in sorted(live):
            shutil.copyfile(_records(work) / f"{identifier}.md", _records(root) / f"{identifier}.md")
        result.promoted = sorted(live)
    return result
