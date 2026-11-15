"""`rca gen-edge-stubs` writes failing stubs, and never overwrites a test that has been implemented."""

import pytest

from rca import edge_stubs

INVENTORY = """
expected_items = 2

[[item]]
id = "EC-A1"
group = "A"
situation = "A monitor has a gap\\nin the data"
behaviour = "It is unknown, never zero"
step = "4"

[[item]]
id = "EC-H8"
group = "H"
situation = "The submit button pressed twice"
behaviour = "One incident"
step = "4 and 10"
"""


@pytest.fixture
def tests_dir(tmp_path):
    (tmp_path / "edge").mkdir()
    (tmp_path / "edge" / "inventory.toml").write_text(INVENTORY)
    return tmp_path


def test_every_item_gets_an_automated_and_a_browser_stub(tests_dir):
    assert edge_stubs.generate(tests_dir) == {"items": 2, "written": 4, "kept": 0}
    for folder in ("edge", "browser"):
        assert (tests_dir / folder / "test_ec_a1.py").exists() and (tests_dir / folder / "test_ec_h8.py").exists()


def test_a_stub_fails_on_purpose_and_is_marked_owed(tests_dir):
    edge_stubs.generate(tests_dir)
    text = (tests_dir / "edge" / "test_ec_a1.py").read_text()
    assert text.startswith(edge_stubs.STUB_MARKER)
    assert "def test_ec_a1():" in text and "pytest.fail(" in text and "pytest.mark.owed" in text
    assert "def test_ec_a1_browser():" in (tests_dir / "browser" / "test_ec_a1.py").read_text()
    compile(text, "stub", "exec")  # the generated file is valid Python, even with a newline in the situation text


def test_an_implemented_test_is_never_overwritten(tests_dir):
    edge_stubs.generate(tests_dir)
    real = tests_dir / "edge" / "test_ec_a1.py"
    real.write_text("def test_ec_a1():\n    assert True  # the real test\n")
    assert edge_stubs.generate(tests_dir) == {"items": 2, "written": 3, "kept": 1}
    assert "the real test" in real.read_text()


def test_running_twice_gives_the_same_files(tests_dir):
    edge_stubs.generate(tests_dir)
    first = {p.name: p.read_text() for p in tests_dir.rglob("test_ec_*.py")}
    edge_stubs.generate(tests_dir)
    assert {p.name: p.read_text() for p in tests_dir.rglob("test_ec_*.py")} == first


def test_an_inventory_with_the_wrong_count_is_refused(tests_dir):
    (tests_dir / "edge" / "inventory.toml").write_text(INVENTORY.replace("expected_items = 2", "expected_items = 3"))
    with pytest.raises(ValueError, match="expects 3"):
        edge_stubs.generate(tests_dir)
