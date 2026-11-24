"""Shared fixtures for the harness tests: a tiny synthetic gold set written by the test itself (not by the gold-data stream)."""

import json
from pathlib import Path

from rca.harness import policy
from rca.harness.guards import config_hash
from rca.harness.schema import MANIFEST_FILE, root_hash, sha256_file, write_jsonl

FAMILIES = [
    ("d1", "dev", "single_numeric", "top1_is_cause", ["inventory"], "cause_list"),
    ("d2", "dev", "compound", "multi_top3", ["ranking", "inventory"], "cause_list"),
    ("d3", "dev", "outside", "label", [], "inconclusive"),
    ("h1", "heldout", "single_numeric", "top1_is_cause", ["latency"], "cause_list"),
    ("h2", "heldout", "single_text", "top1_is_cause", ["price_promo"], "cause_list"),
    ("h3", "heldout", "transient", "label", [], "no_confirmed_drop"),
]


def make_eval_dir(root: Path) -> tuple[Path, str]:
    """Write gold, truth and a manifest; return the folder and its root hash."""
    gold = [{"item_id": i, "split": s, "family": f, "pass_rule": r} for i, s, f, r, _, _ in FAMILIES]
    truth = []
    for i, _, family, _, causes, outcome in FAMILIES:
        row = {"item_id": i, "causes": causes, "expected_outcome": outcome}
        if family == "compound":
            row["shares"] = {"ranking": 0.6, "inventory": 0.4}
        if family == "single_text":
            row["decisive_artifact"] = "t119"
        truth.append(row)
    write_jsonl(root / "gold/incidents.jsonl", gold)
    write_jsonl(root / "truth/incidents.jsonl", truth)
    files = {name: sha256_file(root / name) for name in ("gold/incidents.jsonl", "truth/incidents.jsonl")}
    digest = root_hash(files)
    manifest = {"files": files, "root_hash": digest, "generator_spec_sha256": "0" * 64, "counts": {}}
    (root / MANIFEST_FILE).write_text(json.dumps(manifest), encoding="utf-8")
    return root, digest


def make_config(path: Path, value: int = 1) -> str:
    """A frozen config as `tools/make_baseline_config.py` writes it: it records the scoring policy's sha256."""
    config = {"prompt": "frozen", "n": value, policy.CONFIG_KEY: policy.file_sha256()}
    path.write_text(json.dumps(config), encoding="utf-8")
    return config_hash(path)


def tags(root: str, config: str):
    messages = {
        "eval-frozen-v1": f"freeze\nroot_hash: {root}",
        "dev-final-v1": f"final\nconfig_hash: {config}",
        "rules-frozen-v1": f"baseline\nconfig_hash: {config}",
        "prompt-frozen-v1": f"baseline\nconfig_hash: {config}",
    }
    return messages.get


def perfect(item: dict) -> dict:
    """A system that knows the answers of the tiny gold set (a test double, not a real system)."""
    answers = {
        "d1": ("cause_list", [("inventory", None)]), "d2": ("cause_list", [("ranking", 0.55), ("inventory", 0.45)]),
        "d3": ("inconclusive", []), "h1": ("cause_list", [("latency", None)]), "h2": ("cause_list", [("price_promo", None)]),
        "h3": ("no_confirmed_drop", []),
    }
    outcome, ranked = answers[item["item_id"]]
    return {"outcome": outcome, "ranked": [{"cause": c, "share": s} for c, s in ranked], "confidence": "High",
            "cited_artifacts": ["t119"], "steps": 6, "tool_calls": 9, "prompt_tokens": 1000, "completion_tokens": 200}
