"""The scorer and gold data live in rca.harness; the investigator packages and the UI may not import it (EVAL_PLAN section 3)."""

from pathlib import Path

import pytest

from boundary import violations

SRC = Path(__file__).resolve().parents[2] / "src" / "rca"


def tree(root: Path, files: dict[str, str]) -> Path:
    for relative, text in files.items():
        (root / relative).parent.mkdir(parents=True, exist_ok=True)
        (root / relative).write_text(text, encoding="utf-8")
    return root


def test_the_real_tree_has_no_harness_import_in_the_investigator_or_ui():
    assert violations(SRC) == []


@pytest.mark.parametrize(
    "relative", ["agent/loop.py", "tools/x.py", "rag/search.py", "llm/g.py", "ui/views.py", "console/c.py", "detector/d.py"]
)
@pytest.mark.parametrize("line", ["from rca.harness import run", "import rca.harness.score", "from rca import harness"])
def test_a_harness_import_is_found(tmp_path, relative, line):
    assert violations(tree(tmp_path, {relative: line + "\n"})) == [f"{relative}: imports rca.harness"]


def test_the_harness_may_import_the_investigator_packages_and_itself(tmp_path):
    files = {"harness/run.py": "from rca.rag.search import search_docs\nfrom rca.harness import stats\n"}
    assert violations(tree(tmp_path, files)) == []


def test_the_scorer_is_not_a_truth_user(tmp_path):
    assert violations(tree(tmp_path, {"harness/score.py": "from rca.truth.store import TruthStore\n"})) == [
        "harness/score.py: imports rca.truth"
    ]


def test_the_gold_truth_module_is_a_truth_user(tmp_path):
    assert violations(tree(tmp_path, {"harness/truth.py": "from rca.truth.store import TruthStore\n"})) == []
