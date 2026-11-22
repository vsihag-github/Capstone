"""The item runner and the held-out-guarded entry point behind ``rca eval-run``.

A system is a function ``run_item(item: dict) -> dict`` that returns a SystemOutput-shaped answer (sync or async). It receives the
gold item only, never the truth. Results go to one JSONL line per item, written as each item finishes, so a run can resume.
Run folders: ``<runs>/dev/<system>/`` for the dev split, ``<runs>/heldout/<system>/heldout-run-N/`` for the held-out split.
"""

import asyncio
import importlib
import inspect
import json
import sys
from collections.abc import Callable
from pathlib import Path

from rca.core.clock import Clock, RealClock
from rca.harness import guards
from rca.harness.metrics import compute_metrics
from rca.harness.schema import IncidentItem, SystemOutput, append_jsonl, load_items, load_truth, read_jsonl
from rca.harness.score import score_run

SystemFn = Callable[[dict], "dict | SystemOutput"]
# The contract for systems built by other streams: a module attribute `run_item(item: dict) -> dict`.
BUILTIN_SYSTEMS = {
    "SYS-R": "rca.agent.sys_r:run_item",
    "SYS-P": "rca.harness.systems.sys_p:run_item",
    "SYS-A0": "rca.harness.systems.sys_a0:run_item",
    "SYS-A": "rca.harness.systems.sys_a:run_item",
}
REGISTERED: dict[str, SystemFn] = {}


class SystemUnavailable(Exception):
    pass


def register_system(name: str, function: SystemFn) -> None:
    REGISTERED[name] = function


def load_system(name: str) -> SystemFn:
    if name in REGISTERED:
        return REGISTERED[name]
    target = BUILTIN_SYSTEMS.get(name)
    if target is None:
        raise SystemUnavailable(f"unknown system {name!r}; known: {', '.join(sorted({*REGISTERED, *BUILTIN_SYSTEMS}))}")
    module_name, _, attribute = target.partition(":")
    try:
        return getattr(importlib.import_module(module_name), attribute)
    except (ImportError, AttributeError):
        raise SystemUnavailable(f"system {name} is not built yet ({target} does not exist)") from None


def _call(function: SystemFn, item: IncidentItem) -> dict:
    result = function(item.model_dump())
    if inspect.isawaitable(result):
        result = asyncio.run(result)
    return result.model_dump() if isinstance(result, SystemOutput) else dict(result)


def run_items(
    items: list[IncidentItem], function: SystemFn, system: str, out_dir: Path, *, clock: Clock | None = None, resume: bool = True
) -> list[SystemOutput]:
    """Run every item once, appending each result to ``items.jsonl``. An exception becomes a failed, errored row."""
    clock = clock or RealClock()
    path = Path(out_dir) / "items.jsonl"
    if not resume:
        path.unlink(missing_ok=True)
    done = {row["item_id"] for row in read_jsonl(path)}
    for item in items:
        if item.item_id in done:
            continue
        started = clock.now()
        try:
            row = _call(function, item)
            row.update(item_id=item.item_id, system=system)
            output = SystemOutput.model_validate(row)
        except Exception as error:  # a crash or an invalid answer is a failed item, never a silently missing one
            output = SystemOutput(
                item_id=item.item_id, system=system, outcome="inconclusive", completed=False,
                error=f"{type(error).__name__}: {str(error)[:200]}",
            )
        if not output.wall_seconds:
            output.wall_seconds = (clock.now() - started).total_seconds()
        append_jsonl(path, output.model_dump())
    wanted = {item.item_id for item in items}
    return [SystemOutput.model_validate(row) for row in read_jsonl(path) if row["item_id"] in wanted]


def score_and_write(items: list[IncidentItem], outputs: list[SystemOutput], eval_dir: Path, out_dir: Path) -> dict:
    scored = score_run(items, outputs, load_truth(eval_dir))
    out_dir = Path(out_dir)
    (out_dir / "scored.jsonl").write_text("".join(json.dumps(row, sort_keys=True) + "\n" for row in scored), encoding="utf-8")
    metrics = compute_metrics(scored)
    (out_dir / "metrics.json").write_text(json.dumps(metrics, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return metrics


def evaluate_split(
    system: str, split: str, eval_dir: Path, runs_dir: Path, *, config: Path | None = None, confirmed_by: str | None = None,
    rerun: bool = False, limit: int | None = None, resume: bool = True, tag_reader: guards.TagReader | None = None,
    clock: Clock | None = None,
) -> Path:
    """Run one system on one split and write items, scored rows and metrics; return the run folder."""
    if split not in ("dev", "heldout"):
        raise ValueError("split must be dev or heldout")
    function = load_system(system)
    items = load_items(eval_dir, split)  # type: ignore[arg-type]
    if limit:
        items = items[:limit]
    if not items:
        raise SystemUnavailable(f"no {split} items in {eval_dir}/gold: the gold set is not generated yet")
    if split == "heldout":
        if limit is not None:
            raise guards.HeldOutRefused("--limit is for dev tries; the held-out split always runs in full")
        number = guards.acquire_heldout(
            eval_dir, runs_dir, system, config_file=config, confirmed_by=confirmed_by, rerun=rerun,
            tag_reader=tag_reader, clock=clock,
        )
        out_dir, resume = guards.result_dir(runs_dir, system, number), False
    else:
        out_dir = Path(runs_dir) / "dev" / system
    out_dir.mkdir(parents=True, exist_ok=True)
    outputs = run_items(items, function, system, out_dir, clock=clock, resume=resume)
    score_and_write(items, outputs, eval_dir, out_dir)
    return out_dir


def main(args) -> int:
    try:
        folder = evaluate_split(
            args.system, args.split, Path(args.eval_dir), Path(args.runs_dir),
            config=Path(args.config) if args.config else None, confirmed_by=args.confirmed_by, rerun=args.rerun,
            limit=args.limit, resume=not args.fresh,
        )
    except guards.HeldOutRefused as refusal:
        print(f"rca eval-run: held-out refused: {refusal}", file=sys.stderr)
        return 3
    except SystemUnavailable as problem:
        print(f"rca eval-run: {problem}", file=sys.stderr)
        return 2
    print(f"wrote {folder / 'metrics.json'}")
    return 0
