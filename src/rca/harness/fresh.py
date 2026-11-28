"""A second, fresh held-out set (`eval_b/`, tag `eval-b-frozen-v1`) for testing an agent changed after the first held-out run.

Why: the 60 held-out incidents of `eval/` were looked at (per-item failures) after their one run, so any change informed by them
cannot be scored on them again. This builds 60 new incidents with the first held-out set's family mix (28 single-cause of which
8 text-supported, 12 two-cause, 6 outside the catalogue, 6 transient, 8 evidence missing), a new generator seed and a new
change-id range, and computes their sealed truth with the same simulator code. Nothing in `eval/` is read or written; its root
hash `b942c929...` is untouched.

    uv run python -m rca.harness.fresh --base data/base_b --out eval_b          # about 10 minutes, no model
    uv run python -m rca.harness.fresh --verify --out eval_b

Only `gold/incidents.jsonl` and `truth/incidents.jsonl` are written (the text items of `eval/` are not needed for this test). The
freeze rules of `rca.harness.freeze` that apply to incidents are applied: a truth record for every incident, R4 (the measured
effect is inside the cause's reachable range) and R6 (same-stage pairs at most the cap). If a seed fails a rule, the next seed of
the pre-declared list is tried and the manifest records every seed tried and why it was refused: a seed is rejected only for a
construction rule, never for a result. The split stays `heldout`, so the held-out guards, the write-once cache and the run lock
apply unchanged; the guard reads the tag name from this manifest. Like `freeze`, this module is for the harness only
(tests/boundary.py).
"""

import argparse
import json
import sys
from dataclasses import replace
from pathlib import Path

from rca.core.spec import Spec, load_spec
from rca.harness.freeze import FreezeError, dumps, incident_findings, sha256, with_measured_card, write_lines
from rca.harness.generate import GoldSpec, Plan, generate, plan_for
from rca.harness.items import audit_same_stage
from rca.harness.truth import build_truth

TAG = "eval-b-frozen-v1"
VERSION = 1
PREFIX = "GB"
SEEDS = (3303, 3304, 3305, 3306)  # declared before any generation; tried in this order, the first that passes the rules is used
IDS = (9300, 9399)  # between the first held-out range (9200-9299) and the live range (9500-9999); the corpus uses 1000-2099
ROOT_DIR = Path(__file__).resolve().parents[3]
DEFAULT_OUT = ROOT_DIR / "eval_b"
FIRST_SET = ROOT_DIR / "eval"


def plan_b(spec: Spec, seed: int) -> Plan:
    """The first held-out plan with another seed and change-id range: the same sizes and family mix."""
    return replace(plan_for(spec, "heldout"), seed=seed, ids=IDS)


def golds_b(spec: Spec, seed: int) -> list[GoldSpec]:
    return generate(spec, "heldout", plan=plan_b(spec, seed), prefix=PREFIX)


def overlap_with_first(golds: list[GoldSpec], first: Path = FIRST_SET) -> list[str]:
    """Fingerprints (change id; simulation seed) that also occur in the first set. Reads only the public gold incident specs
    (`gold/incidents.jsonl`: change ids and seeds), never truth."""
    path = first / "gold" / "incidents.jsonl"
    if not path.is_file():
        return []
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    changes = {r["incident"]["change_id"] for r in rows}
    seeds = {r["seed"] for r in rows}
    return [g.id for g in golds if g.incident.change_id in changes or g.seed in seeds]


def build(spec: Spec, catalog: Path, seeds=SEEDS, truth_fn=build_truth, progress=print) -> tuple[int, list, list, list[dict]]:
    """(seed used, golds with measured cards, truth rows, refused seeds). Raises FreezeError when every seed fails."""
    refused: list[dict] = []
    for seed in seeds:
        golds = golds_b(spec, seed)
        clash = overlap_with_first(golds)
        if clash:
            refused.append({"seed": seed, "reason": f"overlaps the first set: {', '.join(clash)}"})
            continue
        same = audit_same_stage(golds, spec.generator.common.same_stage_pairs_max)
        if same:
            refused.append({"seed": seed, "reason": "; ".join(f"{p.rule}: {p.detail}" for p in same)})
            continue
        truth = {r["id"]: r for r in truth_fn(golds, spec, catalog, progress=progress)}
        findings = incident_findings(golds, truth)
        if findings:
            refused.append({"seed": seed, "reason": "; ".join(findings)[:400]})
            progress(f"seed {seed} refused by the construction rules ({len(findings)} findings); next seed")
            continue
        return seed, [with_measured_card(g, truth[g.id]) for g in golds], [truth[g.id] for g in golds], refused
    raise FreezeError(f"every declared seed failed a construction rule: {refused}")


def manifest_of(folder: Path, seed: int, refused: list[dict], counts: dict[str, int]) -> dict:
    files = {str(p.relative_to(folder)): sha256(p.read_bytes()) for p in sorted(folder.rglob("*.jsonl"))}
    root = sha256("\n".join(f"{name} {digest}" for name, digest in sorted(files.items())).encode())
    spec_path = ROOT_DIR / "spec" / "incidents" / "generator.toml"
    return {
        "version": VERSION,
        "tag": TAG,
        "files": files,
        "root_hash": root,
        "counts": counts,
        "generator_spec_sha256": sha256(spec_path.read_bytes()),
        "seed": seed,
        "seeds_declared": list(SEEDS),
        "seeds_refused": refused,
        "change_ids": list(IDS),
        "prefix": PREFIX,
        "synthetic": True,
        "note": "Second held-out set (fresh seed), same family mix as eval/; truth from the simulator. Not looked at.",
    }


def write(out: Path, seed: int, golds: list[GoldSpec], truth: list[dict], refused: list[dict]) -> dict:
    if (out / "MANIFEST.json").exists():
        raise FreezeError(f"{out} already holds a frozen set; a change needs a new version, not an overwrite")
    files = {
        "gold/incidents.jsonl": [json.loads(g.model_dump_json()) for g in golds],
        "truth/incidents.jsonl": truth,
    }
    for name, rows in files.items():
        write_lines(out / name, rows)
    manifest = manifest_of(out, seed, refused, {name: len(rows) for name, rows in files.items()})
    (out / "MANIFEST.json").write_bytes((json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode())
    return manifest


def verify(out: Path = DEFAULT_OUT) -> str:
    manifest = json.loads((out / "MANIFEST.json").read_text(encoding="utf-8"))
    files = {str(p.relative_to(out)): sha256(p.read_bytes()) for p in sorted(out.rglob("*.jsonl"))}
    root = sha256("\n".join(f"{name} {digest}" for name, digest in sorted(files.items())).encode())
    if files != manifest["files"] or root != manifest["root_hash"]:
        raise FreezeError("the fresh set differs from its manifest")
    return root


def tag_command(root_hash: str) -> list[str]:
    message = f"Second held-out set frozen (synthetic, fresh seed). Root hash {root_hash}. Not looked at before the v2 runs."
    return ["git", "tag", "-a", TAG, "-m", message]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m rca.harness.fresh", description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--base", type=Path, help="a base history folder with catalog.db (rca.harness.snapshot.build_base)")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.verify:
            root = verify(args.out)
            command = tag_command(root)
            print(f"manifest OK, root hash {root}\ntag command: " + " ".join(command[:5]) + f" '{command[5]}'")
            return 0
        if args.base is None:
            print("give --base (a base history folder)", file=sys.stderr)
            return 2
        spec = load_spec()
        seed, golds, truth, refused = build(spec, args.base / "catalog.db")
        manifest = write(args.out, seed, golds, truth, refused)
    except FreezeError as error:
        print(f"fresh set refused: {error}", file=sys.stderr)
        return 1
    print(f"frozen {sum(manifest['counts'].values())} rows (seed {seed}); root hash {manifest['root_hash']}")
    print(dumps({"families": _families(golds)}))
    return 0


def _families(golds: list[GoldSpec]) -> dict[str, int]:
    out: dict[str, int] = {}
    for g in golds:
        out[g.family] = out.get(g.family, 0) + 1
    return out


if __name__ == "__main__":
    raise SystemExit(main())
