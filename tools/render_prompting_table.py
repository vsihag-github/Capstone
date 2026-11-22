"""Render the prompting-strategy comparison table (Markdown) from prompting.json.

Usage: python tools/render_prompting_table.py [in.json] [out.md]
"""

import json
import sys
from pathlib import Path

from rca.safety.render import prompting_table_markdown

source = Path(sys.argv[1] if len(sys.argv) > 1 else "data/reports/eval/prompting.json")
target = Path(sys.argv[2]) if len(sys.argv) > 2 else None
text = prompting_table_markdown(json.loads(source.read_text(encoding="utf-8")) if source.is_file() else {})
if target:
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
else:
    sys.stdout.write(text)
