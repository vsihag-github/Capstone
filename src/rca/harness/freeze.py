"""`eval-freeze`: write the frozen gold set, the sealed truth and the manifest (EVAL_PLAN 1.6, task T5).

    eval/gold/incidents.jsonl        the 80 incident specs (generator output; the card is the measured one)
    eval/gold/{followups,refusals,retrieval,guardrail}.jsonl      the text items (questions, prompts, queries, plants, PII seeds)
    eval/truth/incidents.jsonl       sealed: cause set, outcome, measured effects, counterfactual shares, scenario cards
    eval/truth/{followup_answers,retrieval_relevance}.jsonl       sealed: the code-derived answers and the relevance rules
    eval/MANIFEST.json               SHA-256 of every file above and a root hash over them

The files are plain text and committed (not under `data/`, which is git-ignored: a tag must point at a commit that contains
them). There is no clock in the manifest, so the same inputs give the same root hash. `verify` recomputes it; the harness refuses
to run on a mismatch. The annotated tag `eval-frozen-v1` carries the root hash. This module never creates the tag unless a human
passes `--create-tag --confirm-freeze`; `--tag-dry-run` prints the command.

Nothing in the investigator, the tools, retrieval, the detector, the gateway, remediation, the console or the UI may import this
module or `rca.truth` (tests/boundary.py).
"""

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

from rca.core.spec import Spec, load_spec
from rca.core.spec.incidents import Card
from rca.harness.generate import GoldSpec, generate
from rca.harness.items import (
    Item,
    audit_items,
    audit_same_stage,
    build_followups,
    build_guardrail,
    build_refusals,
    build_retrieval,
)
from rca.harness.truth import build_truth, reachable

TAG = "eval-frozen-v1"
VERSION = 1
ROOT_DIR = Path(__file__).resolve().parents[3]
DEFAULT_OUT = ROOT_DIR / "eval"
SEALED = ("followup_answers", "retrieval_relevance")  # the parts of an item that are answers, kept in truth/ and not in gold/


class FreezeError(RuntimeError):
    """The gold set does not pass its own critique rules, so it must not be frozen."""


def dumps(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def write_lines(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes("".join(dumps(r) + "\n" for r in rows).encode("utf-8"))


def with_measured_card(gold: GoldSpec, record: dict) -> GoldSpec:
    """The gold spec carries the card whose numbers were measured (R1), not the generator's target card."""
    return gold.model_copy(update={"incident": gold.incident.model_copy(update={"card": Card(**record["scenario_card"])})})


def incident_findings(golds: list[GoldSpec], truth: dict[str, dict]) -> list[str]:
    """R4 for every incident (not only those a follow-up is about) and a truth record for every incident."""
    out = [f"{g.id}: no truth record" for g in golds if g.id not in truth]
    for g in golds:
        rec = truth.get(g.id)
        if rec and g.family != "transient" and not reachable(rec.get("effect", {})):
            out.append(f"{g.id}: R4 the measured effect {rec['effect'].get('own_drop')} is outside the reachable range")
        cf = rec.get("counterfactual") if rec else None
        if cf and cf["status"] == "no_measurable_drop":
            out.append(f"{g.id}: the compound has no measurable drop, so no shares")
    return out


def public(item: Item) -> dict:
    """An item as stored in gold/: the answer-bearing fields of follow-ups and retrieval queries are left to truth/."""
    row = item.model_dump()
    if item.kind == "followup":
        row["data"] = {}
    elif item.kind == "retrieval":
        row["data"] = {k: v for k, v in item.data.items() if k == "structured"}
    return row


def build_files(spec: Spec, truth_by_split: dict[str, list[dict]], corpus: Path) -> dict[str, list[dict]]:
    """Every frozen file as rows, after checking the rules. Raises `FreezeError` with every finding if any rule fails."""
    golds = [g for split in ("dev", "heldout") for g in generate(spec, split)]
    truth = {r["id"]: r for rows in truth_by_split.values() for r in rows}
    findings = incident_findings(golds, truth)
    if findings:
        raise FreezeError("; ".join(findings))
    golds = [with_measured_card(g, truth[g.id]) for g in golds]
    followups, refusals = build_followups(golds, truth, spec), build_refusals()
    retrieval, guardrail = build_retrieval(golds, truth, spec), build_guardrail(golds, spec)
    items = [*followups, *refusals, *retrieval, *guardrail]
    problems = [*audit_items(items, truth, spec, corpus), *audit_same_stage(golds, spec.generator.common.same_stage_pairs_max)]
    if problems:
        raise FreezeError("; ".join(f"{p.item} {p.rule}: {p.detail}" for p in problems))
    return {
        "gold/incidents.jsonl": [json.loads(g.model_dump_json()) for g in golds],
        "gold/followups.jsonl": [public(i) for i in followups],
        "gold/refusals.jsonl": [i.model_dump() for i in refusals],
        "gold/retrieval.jsonl": [public(i) for i in retrieval],
        "gold/guardrail.jsonl": [i.model_dump() for i in guardrail],
        "truth/incidents.jsonl": [truth[g.id] for g in golds],
        "truth/followup_answers.jsonl": [{"id": i.id, "incident": i.incident, "answer": i.data} for i in followups],
        "truth/retrieval_relevance.jsonl": [
            {"id": i.id, "incident": i.incident, "relevance": {k: v for k, v in i.data.items() if k != "structured"}}
            for i in retrieval
        ],
    }


def manifest_of(folder: Path, spec_hash: str, counts: dict[str, int]) -> dict:
    files = {str(p.relative_to(folder)): sha256(p.read_bytes()) for p in sorted(folder.rglob("*.jsonl"))}
    root = sha256("\n".join(f"{name} {digest}" for name, digest in sorted(files.items())).encode())
    note = "Synthetic incidents from the simulator; items LLM-drafted and code-audited; truth from the simulator."
    return {
        "version": VERSION,
        "tag": TAG,
        "files": files,
        "root_hash": root,
        "counts": counts,
        "generator_spec_sha256": spec_hash,
        "synthetic": True,
        "note": note,
    }


def freeze(out: Path, spec: Spec, truth_by_split: dict[str, list[dict]], corpus: Path) -> dict:
    """Write the gold set, the sealed truth and MANIFEST.json under `out` (which must not hold a frozen set already)."""
    if (out / "MANIFEST.json").exists():
        raise FreezeError(f"{out} already holds a frozen set; a change needs a new gold version, not an overwrite")
    files = build_files(spec, truth_by_split, corpus)
    for name, rows in files.items():
        write_lines(out / name, rows)
    spec_path = Path(__file__).resolve().parents[3] / "spec" / "incidents" / "generator.toml"
    counts = {name: len(rows) for name, rows in files.items()}
    manifest = manifest_of(out, sha256(spec_path.read_bytes()), counts)
    (out / "MANIFEST.json").write_bytes((json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode())
    return manifest


def verify(out: Path = DEFAULT_OUT) -> str:
    """Recompute every file hash and the root hash; return the root hash, or raise `FreezeError` naming what differs."""
    manifest = json.loads((out / "MANIFEST.json").read_text(encoding="utf-8"))
    actual = manifest_of(out, manifest["generator_spec_sha256"], manifest["counts"])
    changed = sorted(n for n in {*manifest["files"], *actual["files"]} if manifest["files"].get(n) != actual["files"].get(n))
    if changed or actual["root_hash"] != manifest["root_hash"]:
        raise FreezeError(f"the frozen set differs from its manifest: {changed or 'root hash'}")
    return manifest["root_hash"]


def tag_command(root_hash: str) -> list[str]:
    message = f"Gold set frozen (synthetic). Root hash {root_hash}. Changes after this need a new gold version."
    return ["git", "tag", "-a", TAG, "-m", message]


def create_tag(root_hash: str, dry_run: bool = True, confirmed: bool = False, out=print) -> int:
    """Print the tag command; run it only when not a dry run AND a human passed `--confirm-freeze`. Never pushes the tag."""
    command = tag_command(root_hash)
    out("DRY RUN: " + " ".join(command[:5]) + f" '{command[5]}'" if dry_run else "Creating the annotated tag " + TAG)
    if dry_run or not confirmed:
        if not dry_run:
            out("Refused: pass --confirm-freeze to create the tag (a person confirms the freeze).")
            return 2
        return 0
    return subprocess.run(command, check=False).returncode


def load_truth(folder: Path) -> dict[str, list[dict]]:
    return {
        s: [json.loads(line) for line in (folder / f"truth_{s}.jsonl").read_text(encoding="utf-8").splitlines()]
        for s in ("dev", "heldout")
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="rca eval-freeze", description="Freeze the gold set (see the module docstring)")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument(
        "--truth-dir", type=Path, help="a folder with truth_dev.jsonl and truth_heldout.jsonl (else truth is computed)"
    )
    parser.add_argument("--base", type=Path, help="a base history folder (for computing truth); needs catalog.db")
    parser.add_argument("--corpus", type=Path, default=ROOT_DIR / "corpus")
    parser.add_argument("--verify", action="store_true", help="recompute the hashes of an existing frozen set")
    parser.add_argument("--tag-dry-run", action="store_true", help="print the tag command for the existing manifest")
    parser.add_argument("--create-tag", action="store_true")
    parser.add_argument("--confirm-freeze", action="store_true", help="a human confirms the freeze; required with --create-tag")
    args = parser.parse_args(argv)
    try:
        if args.verify or args.tag_dry_run or args.create_tag:
            root = verify(args.out)
            print(f"manifest OK, root hash {root}")
            if args.tag_dry_run or args.create_tag:
                return create_tag(root, dry_run=not args.create_tag, confirmed=args.confirm_freeze)
            return 0
        spec = load_spec()
        if args.truth_dir:
            truth = load_truth(args.truth_dir)
        elif args.base:
            truth = {s: build_truth(generate(spec, s), spec, args.base / "catalog.db") for s in ("dev", "heldout")}
        else:
            print("give --truth-dir (computed truth) or --base (a base history to compute it from)", file=sys.stderr)
            return 2
        manifest = freeze(args.out, spec, truth, args.corpus)
    except FreezeError as error:
        print(f"freeze refused: {error}", file=sys.stderr)
        return 1
    print(f"frozen {sum(manifest['counts'].values())} rows in {len(manifest['files'])} files; root hash {manifest['root_hash']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
