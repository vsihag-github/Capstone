"""`rca gen-edge-stubs`: one failing automated test and one failing browser test for every edge case (plan steps 0 and 12).

They start out failing so the list of what is owed is visible from the first day. A stub carries a marker on its first line;
a file that no longer has it has been implemented and is never overwritten.
"""

import json
import textwrap
import tomllib
from pathlib import Path

STUB_MARKER = "# GENERATED STUB: replace this whole file when the edge case is implemented"
KINDS = {"edge": "", "browser": "_browser"}  # folder under tests/ -> test function suffix


def slug(item_id: str) -> str:
    """EC-A1 -> ec_a1"""
    return item_id.lower().replace("-", "_")


def _comment(text: str) -> str:
    """The text as comment lines wrapped to fit the line-length limit (a newline in the text would break a comment)."""
    return "\n".join(textwrap.wrap(" ".join(str(text).split()), width=112, initial_indent="# ", subsequent_indent="#   "))


def render(item: dict, kind: str) -> str:
    item_id, group, step = item["id"], item.get("group", "?"), item.get("step", "?")
    name = f"test_{slug(item_id)}{KINDS[kind]}"
    message = f"{item_id} is not implemented yet (plan step {step})"
    header = _comment(f"{item_id} (group {group}, built in step {step}): {item['situation']}")
    behaviour = _comment(f"Required behaviour: {item['behaviour']}")
    return (
        f"{STUB_MARKER}\n{header}\n{behaviour}\n"
        "import pytest\n\n"
        "pytestmark = pytest.mark.owed\n\n\n"
        f"def {name}():\n"
        f"    pytest.fail({json.dumps(message)})\n"
    )


def load_inventory(tests_dir: Path) -> dict:
    return tomllib.loads((tests_dir / "edge" / "inventory.toml").read_text(encoding="utf-8"))


def generate(tests_dir: Path) -> dict[str, int]:
    inventory = load_inventory(tests_dir)
    items = inventory["item"]
    if len(items) != inventory["expected_items"]:
        raise ValueError(f"inventory lists {len(items)} items but expects {inventory['expected_items']}")
    written = kept = 0
    for item in items:
        for kind in KINDS:
            path = tests_dir / kind / f"test_{slug(item['id'])}.py"
            if path.exists() and not path.read_text(encoding="utf-8").startswith(STUB_MARKER):
                kept += 1  # already implemented: leave it alone
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(render(item, kind), encoding="utf-8")
            written += 1
    return {"items": len(items), "written": written, "kept": kept}
