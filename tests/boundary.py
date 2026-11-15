"""The import-boundary scanner (decision D9, EC-G1): nothing the investigator runs may reach the sealed truth.

It walks the source tree and reports every breach. The tests run it on the real tree (it must find none) and on small trees made
to break the rule (it must find them), so a scanner that stopped looking would be noticed.
"""

import re
from pathlib import Path

INVESTIGATOR_PACKAGES = ("agent", "tools", "rag", "detector", "llm", "remediation", "console")
TRUTH_USERS = ("truth", "shop/operator.py", "shop/app.py", "harness/scoring.py")  # the store, its writer, its builder, the scorer
OPERATOR_CLIENT = "console/operator_client.py"  # the console's one client of /operator, in a module nothing else imports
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
        if _under(relative, tuple(f"{p}/" for p in INVESTIGATOR_PACKAGES)) and relative != OPERATOR_CLIENT:
            for needle in ("truth.db", "/operator"):
                if needle in text:
                    found.append(f"{relative}: mentions {needle!r}")
    return found
