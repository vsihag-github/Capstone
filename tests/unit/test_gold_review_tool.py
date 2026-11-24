"""tools/render_gold_review.py: the id expansion, the pre-screen parser and both renderers, on a tiny made-up fixture.

Nothing here reads the real gold set: the fixture is built in a temporary folder.
"""

import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("render_gold_review", ROOT / "tools" / "render_gold_review.py")
tool = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tool)

PRESCREEN = """# pre-screen

### 2.2 SHOULD-CHECK (3)

| ID | split | area | severity | issue category | one-line reason |
|---|---|---|---|---|---|
| GH-02 | heldout | incident | SHOULD-CHECK | label depends on rubric | Decide the rule. |
| GD-01 + GH-01 | both | incident | SHOULD-CHECK | near-duplicate | Same knobs. |
| FU-02 | heldout | follow-up | SHOULD-CHECK | two readings | Which claim? |
| RF-01 to RF-15 (set) | n/a | refusal | SHOULD-CHECK | context undefined | Define the context. |
| `gold/incidents.jsonl` (set) | both | process | SHOULD-CHECK | answers not sealed | Not sealed. |
| RQ-01 | heldout | retrieval | SHOULD-CHECK | contradicts | Query contradicts. |

### 2.3 NIT (1)

| ID | split | area | severity | issue category | one-line reason |
|---|---|---|---|---|---|
| GD-02 | dev | incident | NIT | x | not read |
"""


def write(path: Path, items: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(item) for item in items) + "\n", encoding="utf-8")


@pytest.fixture
def eval_dir(tmp_path):
    root = tmp_path / "eval"
    incidents = [{"id": "GD-01", "split": "dev", "family": "single"}, {"id": "GD-02", "split": "dev", "family": "single"}]
    incidents += [{"id": f"GH-{n:02d}", "split": "heldout", "family": "single"} for n in range(1, 25)]
    card = {"root_cause": "rc", "how_it_shows": "shows", "ruled_out": "none", "corrective_action": "fix"}
    truth = [
        {"id": row["id"], "causes": ["ranking"], "outcome": "cause_list", "pass_rule": "top1_is_cause", "scenario_card": card}
        for row in incidents
    ]
    write(root / "gold" / "incidents.jsonl", incidents)
    write(root / "truth" / "incidents.jsonl", truth)
    write(root / "gold" / "followups.jsonl", [{"id": "FU-02", "subtype": "x", "incident": "GH-02", "text": "Why not latency?"}])
    write(root / "truth" / "followup_answers.jsonl", [{"id": "FU-02", "answer": {"cause": "latency"}}])
    write(root / "gold" / "retrieval.jsonl", [{"id": "RQ-01", "kind": "retrieval", "subtype": "structured", "text": "a query"}])
    return root


@pytest.mark.parametrize(
    "cell,expected",
    [
        ("GH-09 + GH-10", ["GH-09", "GH-10"]),
        ("GH-05 to GH-07", ["GH-05", "GH-06", "GH-07"]),
        ("RQ-52, 54-56, 70", ["RQ-52", "RQ-54", "RQ-55", "RQ-56", "RQ-70"]),
        ("PD-02", ["PD-02"]),
        ("`gold/incidents.jsonl` (set)", []),
    ],
)
def test_ids_are_expanded_from_every_cell_shape(cell, expected):
    assert tool.expand_ids(cell) == expected


def test_the_parser_separates_item_flags_from_set_flags_and_ignores_nits():
    individual, sets = tool.parse_flags(PRESCREEN)
    assert sorted(individual) == ["FU-02", "GD-01", "GH-01", "GH-02", "RQ-01"]
    assert individual["GH-02"].startswith("label depends on rubric: Decide the rule")
    assert [label for label, _ in sets] == ["RF-01 to RF-15 (set)", "`gold/incidents.jsonl` (set)"]
    assert "GD-02" not in individual  # a NIT


def test_the_focus_file_has_the_four_tiers_and_the_counts(eval_dir, tmp_path):
    prescreen = tmp_path / "prescreen.md"
    prescreen.write_text(PRESCREEN, encoding="utf-8")
    out = tmp_path / "out" / "focus.md"
    message = tool.render_focus(eval_dir, prescreen, out)
    text = out.read_text(encoding="utf-8")
    assert "A 2 set-level flags, B 5 flagged items, C 2 dev cards, D 10 held-out cards" in message
    for heading in ("## A. Set-level flags", "## B. Flagged items", "## C. Dev incident cards", "## D. A random sample"):
        assert heading in text
    assert "**Pre-screen:** two readings: Which claim?" in text and "Why not latency?" in text and "a query" in text
    assert "Define the context." in text and "Decision: ____" in text


def test_the_sample_in_tier_d_is_fixed_and_excludes_the_flagged_items(eval_dir, tmp_path):
    prescreen = tmp_path / "p.md"
    prescreen.write_text(PRESCREEN, encoding="utf-8")
    first, second = tmp_path / "a.md", tmp_path / "b.md"
    tool.render_focus(eval_dir, prescreen, first)
    tool.render_focus(eval_dir, prescreen, second)
    assert first.read_text(encoding="utf-8") == second.read_text(encoding="utf-8")
    tier_d = first.read_text(encoding="utf-8").split("## D. A random sample")[1]
    assert "### GH-01 " not in tier_d and "### GH-02 " not in tier_d


def test_the_full_file_has_the_dev_cards_half_the_held_out_cards_and_every_follow_up(eval_dir, tmp_path):
    out = tmp_path / "full.md"
    message = tool.render_full(eval_dir, out)
    assert "2 dev cards, 12 held-out cards, 1 follow-ups" in message
    assert "### FU-02" in out.read_text(encoding="utf-8")


def test_main_refuses_a_missing_eval_folder(tmp_path):
    assert tool.main(["--eval-dir", str(tmp_path / "nowhere")]) == 1
