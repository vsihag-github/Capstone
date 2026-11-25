#!/usr/bin/env python3
"""Write, check or hash the agent's configuration file (prompts, node budgets, planner rule, strategies), with no model call.

    uv run python tools/agent_config.py --write data/agent/agent.json            # the defaults, to start tuning from
    uv run python tools/agent_config.py --check data/agent/agent.json            # valid? prints the config_hash
    uv run python tools/agent_config.py --check docs/review/configs/dev-final-v1.json   # the frozen file also works
    uv run python tools/agent_config.py --write-v2 data/agent/agent_v2.json      # v2: dev-final-v1 + the v2 switches on

The agent reads the file named by RCA_AGENT_CONFIG (`rca.agent.prompts.load_config`). A file may hold only the keys it changes.
The hash is the one `rca.harness.guards.config_hash` gives the written file.
"""

import argparse
import json
import sys
from pathlib import Path

from rca.agent.prompts import AgentConfig, config_hash, from_dict, load_config, write_config
from rca.agent.text_v2 import v2_overrides

V1_FROZEN = Path(__file__).resolve().parents[1] / "docs" / "review" / "configs" / "dev-final-v1.json"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--write", type=Path, help="write the default configuration to this path")
    action.add_argument("--check", type=Path, help="validate this file and print its config_hash")
    action.add_argument("--write-v2", type=Path, help="write dev-final-v1 with the v2 switches on (AGENT_V2_PROTOCOL.md)")
    args = parser.parse_args()
    if args.write_v2:
        if args.write_v2.exists():
            print(f"{args.write_v2} exists; not overwritten", file=sys.stderr)
            return 2
        cfg = from_dict(v2_overrides(), base=load_config(V1_FROZEN))
        write_config(cfg, args.write_v2)
        print(f"wrote {args.write_v2}\nconfig_hash: {config_hash(cfg)}")
        return 0
    if args.write:
        if args.write.exists():
            print(f"{args.write} exists; not overwritten", file=sys.stderr)
            return 2
        write_config(AgentConfig(), args.write)
        print(f"wrote {args.write}\nconfig_hash: {config_hash(AgentConfig())}")
        return 0
    try:
        cfg = load_config(args.check)
    except (ValueError, json.JSONDecodeError) as problem:
        print(f"invalid agent config: {problem}", file=sys.stderr)
        return 1
    print(
        f"valid\nconfig_hash: {config_hash(cfg)}\nversion={cfg.version} mode={cfg.mode} first_round={cfg.first_round} "
        f"planner_rule={cfg.planner_rule} text_mode={cfg.text_mode}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
