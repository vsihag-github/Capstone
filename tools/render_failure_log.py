"""Render the small-model failure log (Markdown) from failures.jsonl.

Usage: python tools/render_failure_log.py [in.jsonl] [out.md]
"""

import sys
from pathlib import Path

from rca.safety.render import failure_log_markdown, load_jsonl

source = Path(sys.argv[1] if len(sys.argv) > 1 else "data/reports/eval/failures.jsonl")
target = Path(sys.argv[2]) if len(sys.argv) > 2 else None
text = failure_log_markdown(load_jsonl(source) if source.is_file() else [])
if target:
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
else:
    sys.stdout.write(text)
