"""Human-review packet samples reproducibly; preparing it never implies sign-off."""

from pathlib import Path

from rca.core.spec import load_spec
from rca.corpus.review import write_review_pack


def test_review_pack_includes_all_references_and_reproducible_scripted_sample(tmp_path):
    root = Path(__file__).resolve().parents[2] / "corpus"
    first = write_review_pack(root, load_spec(), tmp_path / "pack1.md")
    second = write_review_pack(root, load_spec(), tmp_path / "pack2.md")
    assert first.read_bytes() == second.read_bytes()
    text = first.read_text()
    assert text.count("## Review: reference/") == 23
    assert text.count("## Review: records/scripted/") == 45
    assert "missing team-authored records: 50" in text
    assert "NOT YET REVIEWED" in text
