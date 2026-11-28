#!/usr/bin/env python3
"""Write the frozen configuration file of a system and print the tag command that records its hash.

    uv run python tools/make_baseline_config.py --system rules
    uv run python tools/make_baseline_config.py --system prompt --prompts-file path/to/chosen_prompt.json
    uv run python tools/make_baseline_config.py --system agent --prompts-file path/to/agent_config.json   # the dev-final-v1 file

The held-out guard (`rca.harness.guards`) compares the hash of this file with the `config_hash` in the tag
`<system>-frozen-v1`, so a baseline can only be run on the held-out set with exactly the settings that were frozen. The file holds
hashes (and, for the prompt baseline, the chosen prompts, which are written on dev), never anything from the held-out set. One of
them is `scoring_policy_sha256`, the hash of `spec/scoring_policy.toml`: a held-out run refuses a policy with another hash. It is
committed under `docs/review/configs/`. This script does not create the tag: a person does, after reading the file.
"""

import argparse
import hashlib
import json
import sys
from pathlib import Path

from rca.harness.guards import config_hash, config_tag

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "review" / "configs"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(system: str, prompts_file: Path | None) -> dict:
    manifest = json.loads((ROOT / "eval" / "MANIFEST.json").read_text(encoding="utf-8"))
    config = {
        "system": system,
        "gold_root_hash": manifest.get("root_hash") or manifest.get("root"),
        "thresholds_sha256": sha(ROOT / "spec" / "thresholds.toml"),
        "checklist_sha256": sha(ROOT / "spec" / "incidents" / "checklist.toml"),
        "causes_sha256": sha(ROOT / "spec" / "causes.toml"),
        "scoring_policy_sha256": sha(ROOT / "spec" / "scoring_policy.toml"),  # a held-out run refuses any other policy
    }
    if system == "submitted":  # this line's investigator: no prompts are tuned here; the output mapping is frozen
        config["mapping"] = "hypothesis"
        return config
    if system != "rules":
        if prompts_file is None or not prompts_file.is_file():
            raise SystemExit("this system needs --prompts-file: its prompts, settings and thresholds as chosen on dev (JSON)")
        config["prompts_sha256"] = sha(prompts_file)
        config["prompts"] = json.loads(prompts_file.read_text(encoding="utf-8"))
    return config


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--system", required=True, choices=("rules", "prompt", "agent-no-rag", "agent", "agent-v2", "submitted"))
    parser.add_argument("--prompts-file", type=Path, default=None)
    args = parser.parse_args()
    config = build(args.system, args.prompts_file)
    OUT.mkdir(parents=True, exist_ok=True)
    tag = config_tag(args.system)
    path = OUT / f"{tag}.json"
    path.write_text(json.dumps(config, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    digest = config_hash(path)
    print(f"wrote {path.relative_to(ROOT)}\nconfig_hash: {digest}\n")
    print("Review the file, commit it, then create the tag yourself:")
    print(f"  git tag -a {tag} -m 'Config frozen (synthetic). config_hash: {digest}'")
    relative = path.relative_to(ROOT)
    print(f"  uv run python tools/eval_run.py --split heldout --system {args.system} --config {relative} --confirmed-by <your name>")
    return 0


if __name__ == "__main__":
    sys.exit(main())
