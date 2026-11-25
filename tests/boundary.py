"""The import-boundary scanner (decision D9, EC-G1): nothing the investigator runs may reach the sealed truth.

It walks the source tree and reports every breach. The tests run it on the real tree (it must find none) and on small trees made
to break the rule (it must find them), so a scanner that stopped looking would be noticed.
"""

import re
from pathlib import Path

INVESTIGATOR_PACKAGES = ("agent", "tools", "rag", "detector", "llm", "remediation", "console")
# the store, its writer, its builder, the scorer, and the gold-data builder (the harness's one truth-writing module)
TRUTH_USERS = ("truth", "shop/operator.py", "shop/app.py", "harness/scoring.py", "harness/truth.py")
HARNESS_FREE = (*INVESTIGATOR_PACKAGES, "ui")  # the scorer and gold data live in rca.harness; the investigator may not import it
OPERATOR_CLIENT = "console/operator_client.py"  # the console's one client of /operator, in a module nothing else imports
# the UI's one client of /operator: the Demo controls page starts or resets a fault on the demo shop (docs/ARCHITECTURE.md)
UI_OPERATOR_CLIENT = "ui/client.py"
IMPORTS_HARNESS = re.compile(r"^\s*(from rca\.harness|import rca\.harness|from rca import .*\bharness\b)", re.MULTILINE)
IMPORTS_TRUTH = re.compile(r"^\s*(from rca\.truth|import rca\.truth|from rca import .*\btruth\b)", re.MULTILINE)


def _under(relative: str, prefixes: tuple[str, ...]) -> bool:
    return any(relative == p or relative.startswith(p.removesuffix("/") + "/") for p in prefixes)


def violations(src: Path) -> list[str]:
    """Every breach of the boundary under `src` (the folder that holds the `rca` modules), as readable lines."""
    found = []
    for path in sorted(src.rglob("*.py")):
        relative, text = path.relative_to(src).as_posix(), path.read_text(encoding="utf-8")
        if not _under(relative, TRUTH_USERS) and IMPORTS_TRUTH.search(text):
            found.append(f"{relative}: imports rca.truth")
        if _under(relative, tuple(f"{p}/" for p in HARNESS_FREE)) and IMPORTS_HARNESS.search(text):
            found.append(f"{relative}: imports rca.harness")
        if _under(relative, tuple(f"{p}/" for p in INVESTIGATOR_PACKAGES)) and relative != OPERATOR_CLIENT:
            for needle in ("truth.db", "/operator"):
                if needle in text:
                    found.append(f"{relative}: mentions {needle!r}")
        if _under(relative, ("ui/",)) and relative != UI_OPERATOR_CLIENT and "/operator" in text:
            found.append(f"{relative}: mentions '/operator'")
    return found
