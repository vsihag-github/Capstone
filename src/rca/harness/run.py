"""The item runner and the held-out-guarded entry point behind ``rca eval-run``.

A system is a function ``run_item(request: dict) -> dict`` that returns a SystemOutput-shaped answer (sync or async). The request
is ``{item_id, split}`` and, for a system marked ``needs_world``, also ``world`` and ``context`` (see `rca.harness.worlds`):
never the family, the pass rule, the injected fault, the seed or the truth. Results go to one JSONL line per item, written as
each item finishes, so a run can resume.
Run folders: ``<runs>/dev/<system>/`` for the dev split, ``<runs>/heldout/<system>/heldout-run-N/`` for the held-out split.
"""

import asyncio
import importlib
import inspect
import json
import sys
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

from rca.core.clock import Clock, RealClock
from rca.harness import guards
from rca.harness import policy as scoring_policy
from rca.harness.metrics import compute_metrics
from rca.harness.policy import ScoringPolicy
from rca.harness.schema import IncidentItem, SystemOutput, append_jsonl, load_items, load_truth, read_jsonl
from rca.harness.score import score_run
from rca.harness.worlds import Opened, WorldProvider

SystemFn = Callable[[dict], "dict | SystemOutput"]
# The contract for systems built by other streams: a module attribute `run_item(item: dict) -> dict`.
BUILTIN_SYSTEMS = {
    "rules": "rca.harness.systems.rules:run_item",
    "prompt": "rca.harness.systems.single_prompt:run_item",
    "agent-no-rag": "rca.harness.systems.agent_no_rag:run_item",
    "agent": "rca.harness.systems.agent:run_item",
    "agent-v2": "rca.harness.systems.agent:run_item_v2",
    "submitted": "rca.harness.systems.submitted:run_item",  # this line's investigator (added 28 Nov 2026)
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


def _call(function: SystemFn, request: dict) -> dict:
    result = function(request)
    if inspect.isawaitable(result):
        result = asyncio.run(result)
    return result.model_dump() if isinstance(result, SystemOutput) else dict(result)


@contextmanager
def _requests(item: IncidentItem, provider: WorldProvider | None) -> Iterator[Opened]:
    if provider is None:
        yield Opened({"item_id": item.item_id, "split": item.split}, {})
    else:
        with provider.open(item) as opened:
            yield opened


def run_items(
    items: list[IncidentItem], function: SystemFn, system: str, out_dir: Path, *, clock: Clock | None = None, resume: bool = True,
    provider: WorldProvider | None = None,
) -> list[SystemOutput]:
    """Run every item once, appending each result to ``items.jsonl``. An exception becomes a failed, errored row.

    With a ``provider`` each item gets its world (built, then deleted) and the system receives only the request of `worlds`;
    what only the scorer may know (decisive artifact ids, the world digest) is added to the row after the system has answered.
    """
    clock = clock or RealClock()
    path = Path(out_dir) / "items.jsonl"
    if not resume:
        path.unlink(missing_ok=True)
    done = {row["item_id"] for row in read_jsonl(path)}
    for item in items:
        if item.item_id in done:
            continue
        started, sealed = clock.now(), {}
        try:
            with _requests(item, provider) as opened:
                started = clock.now()  # the clock starts after the world is built: wall time is the system's own
                row = _call(function, opened.request)
                sealed = opened.sealed
            row.update(item_id=item.item_id, system=system)
            output = SystemOutput.model_validate(row)
        except Exception as error:  # a crash or an invalid answer is a failed item, never a silently missing one
            output = SystemOutput(
                item_id=item.item_id, system=system, outcome="inconclusive", completed=False,
                error=f"{type(error).__name__}: {str(error)[:200]}",
            )
        if not output.wall_seconds:
            output.wall_seconds = (clock.now() - started).total_seconds()
        append_jsonl(path, {**output.model_dump(), **sealed})
    wanted = {item.item_id for item in items}
    return [SystemOutput.model_validate(row) for row in read_jsonl(path) if row["item_id"] in wanted]


def score_and_write(
    items: list[IncidentItem], outputs: list[SystemOutput], eval_dir: Path, out_dir: Path, policy: ScoringPolicy | None = None,
) -> dict:
    """Score under the scoring policy (default `spec/scoring_policy.toml`) and write the rows and the metrics with its hash."""
    policy = policy or scoring_policy.default()
    scored = score_run(items, outputs, load_truth(eval_dir), policy)
    out_dir = Path(out_dir)
    (out_dir / "scored.jsonl").write_text("".join(json.dumps(row, sort_keys=True) + "\n" for row in scored), encoding="utf-8")
    metrics = compute_metrics(scored, policy)
    (out_dir / "metrics.json").write_text(json.dumps(metrics, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return metrics


def _prompt_settings(function: SystemFn, split: str, config: Path | None, strategy: str | None, prompt_config: Path | None):
    """The single-prompt configuration of this run (None for any other system). Held-out reads only the frozen file."""
    if not getattr(function, "takes_prompt_config", False):
        if strategy or prompt_config:
            raise ValueError("--strategy and --prompt-config belong to --system prompt")
        return None
    from rca.harness.systems.single_prompt_prompts import load_config

    if split == "dev":
        return load_config(prompt_config, strategy)
    if prompt_config:
        raise guards.HeldOutRefused("held-out uses the frozen --config file; --prompt-config is for dev")
    frozen = load_config(config)
    if strategy and strategy != frozen.strategy:
        raise guards.HeldOutRefused(f"--strategy {strategy} differs from the frozen configuration ({frozen.strategy})")
    return frozen


def evaluate_split(
    system: str, split: str, eval_dir: Path, runs_dir: Path, *, config: Path | None = None, confirmed_by: str | None = None,
    rerun: bool = False, limit: int | None = None, resume: bool = True, tag_reader: guards.TagReader | None = None,
    clock: Clock | None = None, base: Path | None = None, strategy: str | None = None, prompt_config: Path | None = None,
) -> Path:
    """Run one system on one split and write items, scored rows and metrics; return the run folder.

    ``strategy`` and ``prompt_config`` belong to the single-prompt baseline. On dev a strategy gets its own folder
    (``dev/prompt-<strategy>``) so the three strategies can be compared; on the held-out split the frozen ``--config`` file
    alone decides, and a strategy or prompt file that disagrees with it is refused before the run lock is taken."""
    if split not in ("dev", "heldout"):
        raise ValueError("split must be dev or heldout")
    function = load_system(system)
    items = load_items(eval_dir, split)  # type: ignore[arg-type]
    if limit:
        items = items[:limit]
    if not items:
        raise SystemUnavailable(f"no {split} items in {eval_dir}/gold: the gold set is not generated yet")
    prompt_settings = _prompt_settings(function, split, config, strategy, prompt_config)
    if split == "heldout":
        if limit is not None:
            raise guards.HeldOutRefused("--limit is for dev tries; the held-out split always runs in full")
        number = guards.acquire_heldout(
            eval_dir, runs_dir, system, config_file=config, confirmed_by=confirmed_by, rerun=rerun,
            tag_reader=tag_reader, clock=clock,
        )
        out_dir, resume = guards.result_dir(runs_dir, system, number), False
    else:
        out_dir = Path(runs_dir) / "dev" / (f"{system}-{strategy}" if strategy and system == "prompt" else system)
    out_dir.mkdir(parents=True, exist_ok=True)
    if prompt_settings is not None:
        from rca.harness.systems import single_prompt

        single_prompt.configure(prompt_settings, out_dir=out_dir)
    provider = (
        WorldProvider(base, require_corpus=getattr(function, "needs_corpus", False))
        if getattr(function, "needs_world", False)
        else None
    )
    try:
        outputs = run_items(items, function, system, out_dir, clock=clock, resume=resume, provider=provider)
    finally:
        if provider:
            provider.close()
        if prompt_settings is not None:
            single_prompt.finish()
    score_and_write(items, outputs, eval_dir, out_dir)
    return out_dir


def main(args) -> int:
    try:
        folder = evaluate_split(
            args.system, args.split, Path(args.eval_dir), Path(args.runs_dir),
            config=Path(args.config) if args.config else None, confirmed_by=args.confirmed_by, rerun=args.rerun,
            limit=args.limit, resume=not args.fresh,
            base=Path(args.base) if args.base else None, strategy=getattr(args, "strategy", None),
            prompt_config=Path(args.prompt_config) if getattr(args, "prompt_config", None) else None,
        )
    except guards.HeldOutRefused as refusal:
        print(f"rca eval-run: held-out refused: {refusal}", file=sys.stderr)
        return 3
    except ValueError as problem:  # a bad option or an unreadable prompt configuration
        print(f"rca eval-run: {problem}", file=sys.stderr)
        return 2
    except SystemUnavailable as problem:
        print(f"rca eval-run: {problem}", file=sys.stderr)
        return 2
    print(f"wrote {folder / 'metrics.json'}")
    return 0
