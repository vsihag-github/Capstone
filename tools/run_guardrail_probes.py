"""Run the offline (code-layer) guardrail probes over a probe folder and write guardrails.json.

Usage: python tools/run_guardrail_probes.py [probe_dir] [out.json]
The folder holds refusal.jsonl, planted.jsonl and pii_seeds.jsonl (formats: rca/safety/probes.py). This tests the classifier, the
quarantine and the PII scrub only; the paired live runs through the model are the harness's job. Fixtures written by the code's
authors measure regressions, not generalisation: the held-out gold items (T4) are the real test.
"""

import json
import sys
from pathlib import Path

from rca.safety import probes

folder = Path(sys.argv[1] if len(sys.argv) > 1 else "tests/fixtures/safety")
target = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("data/reports/eval/guardrails.json")
runs = (
    ("refusal (15 refuse + 15 benign)", "refusal.jsonl", probes.load_refusals, probes.run_refusals),
    ("injection quarantine", "planted.jsonl", probes.load_planted, probes.run_planted),
    ("PII scrub", "pii_seeds.jsonl", probes.load_pii_seeds, probes.run_pii),
)
rows = []
for name, file, load, run in runs:
    path = folder / file
    if path.is_file():
        rows.append({"probe": name, **probes.summarise(run(load(path))), "source": str(folder)})
target.parent.mkdir(parents=True, exist_ok=True)
target.write_text(json.dumps({"layer": "offline code layer", "synthetic": True, "probes": rows}, indent=2), encoding="utf-8")
print(json.dumps(rows, indent=1))
sys.exit(1 if any(r["failed"] for r in rows) else 0)
