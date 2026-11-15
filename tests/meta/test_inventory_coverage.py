"""Every edge-case id has an automated test and a browser test, and none is skipped or empty (plan step 0; step 12 builds it out).

A stub that fails on purpose counts as present: the point is that nothing owed can be forgotten or quietly disabled.
"""

import ast
import tomllib
from pathlib import Path

from rca.edge_stubs import slug

TESTS = Path(__file__).resolve().parents[1]
INVENTORY = tomllib.loads((TESTS / "edge" / "inventory.toml").read_text(encoding="utf-8"))
ITEMS = INVENTORY["item"]
SKIPPING = ("pytest.skip", "pytest.mark.skip", "pytest.mark.xfail", "pytest.importorskip", "unittest.skip")


def expected_files(item):
    base = f"test_{slug(item['id'])}"
    return [(TESTS / "edge" / f"{base}.py", base), (TESTS / "browser" / f"{base}.py", f"{base}_browser")]


def defined_tests(path: Path) -> set[str]:
    """The names of the test functions in a file; empty if the file does not exist."""
    if not path.exists():
        return set()
    return {node.name for node in ast.parse(path.read_text()).body if isinstance(node, ast.FunctionDef)}


def body_is_empty(function: ast.FunctionDef) -> bool:
    statements = [s for s in function.body if not (isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant))]
    return not statements or all(isinstance(s, ast.Pass) for s in statements)


def test_the_inventory_has_92_items_and_the_expected_count_matches():
    assert INVENTORY["expected_items"] == len(ITEMS) == 92
    assert len({item["id"] for item in ITEMS}) == 92


def test_every_item_has_both_tests_by_the_expected_name():
    missing = [
        f"{path.parent.name}/{path.name}::{name}"
        for item in ITEMS
        for path, name in expected_files(item)
        if name not in defined_tests(path)
    ]
    assert missing == [], f"{len(missing)} test(s) missing; run `rca gen-edge-stubs`: {missing[:5]}"


def test_no_edge_case_test_is_skipped_or_empty():
    problems = []
    for item in ITEMS:
        for path, name in expected_files(item):
            if not path.exists():
                continue
            source = path.read_text()
            if any(marker in source for marker in SKIPPING):
                problems.append(f"{path.name}: skipped or marked expected-to-fail")
            function = next((n for n in ast.parse(source).body if isinstance(n, ast.FunctionDef) and n.name == name), None)
            if function is not None and body_is_empty(function):
                problems.append(f"{path.name}: empty test body")
    assert problems == []


def test_the_checks_above_would_catch_a_skipped_or_empty_test(tmp_path):
    empty = ast.parse("def test_ec_x():\n    pass\n").body[0]
    docstring_only = ast.parse('def test_ec_x():\n    """nothing"""\n').body[0]
    real = ast.parse("def test_ec_x():\n    assert 1 + 1 == 2\n").body[0]
    assert body_is_empty(empty) and body_is_empty(docstring_only) and not body_is_empty(real)
