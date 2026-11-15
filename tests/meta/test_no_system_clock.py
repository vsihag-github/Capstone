"""Code under test must never read the system clock; only core/clock.py may (plan step 0).

Everything that cares about time takes a Clock, so tests can control it. This scans the source for the calls that would
bypass it, and proves the scanner works by planting a violation.
"""

import re
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "src" / "rca"
ALLOWED = {SRC / "core" / "clock.py"}
FORBIDDEN = [
    (re.compile(r"\btime\.(time|monotonic|perf_counter|sleep|time_ns)\s*\("), "time.<clock or sleep>()"),
    (re.compile(r"\bdatetime\.(now|utcnow|today)\s*\("), "datetime.now()/utcnow()/today()"),
    (re.compile(r"\bdate\.today\s*\("), "date.today()"),
    (re.compile(r"\basyncio\.sleep\s*\("), "asyncio.sleep()"),
    (re.compile(r"^\s*from\s+time\s+import\b", re.MULTILINE), "from time import ..."),
]


def clock_reads(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8")
    code = "\n".join(line.split("#", 1)[0] for line in text.splitlines())  # a comment may mention a call
    return [f"{path.name}: {label}" for pattern, label in FORBIDDEN if pattern.search(code)]


def test_nothing_but_the_clock_module_reads_the_system_clock():
    offenders = [hit for path in sorted(SRC.rglob("*.py")) if path not in ALLOWED for hit in clock_reads(path)]
    assert offenders == [], "use an injected Clock instead:\n" + "\n".join(offenders)


def test_the_scanner_really_catches_each_kind_of_clock_read(tmp_path):
    planted = tmp_path / "bad.py"
    snippets = [
        "import time\nx = time.time()",
        "import time\ntime.sleep(1)",
        "from datetime import datetime\nx = datetime.now()",
        "import asyncio\nasyncio.sleep(1)",
        "from time import sleep",
        "from datetime import date\ndate.today()",
    ]
    for snippet in snippets:
        planted.write_text(snippet)
        assert clock_reads(planted), f"scanner missed: {snippet!r}"


def test_the_scanner_ignores_a_comment_that_only_mentions_a_call(tmp_path):
    planted = tmp_path / "ok.py"
    planted.write_text("x = 1  # never call time.time() here\n")
    assert clock_reads(planted) == []
