"""The bounded menu of optional investigations. Step 8 supplies the checklist's *same* signal evaluator.

The model may choose an id and supply its tool's Pydantic arguments. It cannot choose arbitrary tools, signal ids or new
labelling rules. The menu omits signals already checked in this investigation. A drill-down reports evidence, not a new cause.
"""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, ConfigDict, ValidationError

from rca.core.constants import MONITORS
from rca.core.spec import Spec
from rca.tools.base import REGISTRY, Evidence, ToolContext, ToolError, call_tool


class MenuRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    args: dict[str, Any]


@dataclass(frozen=True)
class MenuItem:
    id: str
    tool: str
    signal: str | None = None

    @property
    def schema(self) -> dict:
        return REGISTRY[self.tool].args.model_json_schema()


def extra_menu(spec: Spec, checked: Iterable[str] = ()) -> dict[str, MenuItem]:
    """An id for each unchecked signal, plus the allowed three-dimension stage drill-downs and monitor funnel checks."""
    checked_ids = set(checked)
    entries = [
        MenuItem(f"signal:{signal.id}", signal.tool, signal.id)
        for _, signal in spec.causes.all_signals()
        if signal.id not in checked_ids
    ]
    entries.extend(
        MenuItem(f"segment:{stage}:{dimension}", "segment_breakdown")
        for stage in ("kpi", "checkout_start", "checkout_completion")
        for dimension in ("query", "category", "device")
    )
    entries.extend(MenuItem(f"funnel:{slice_id}", "funnel_compare") for slice_id in sorted(MONITORS))
    return {entry.id: entry for entry in entries}


def run_menu_item(
    request: dict[str, Any],
    ctx: ToolContext,
    menu: dict[str, MenuItem],
    label_signal: Callable[[str, Evidence], Any] | None = None,
) -> tuple[Evidence, Any | None]:
    """Use call_tool for *all* execution; use exactly the checklist's evaluator when a signal is selected.

    Step 8 passes its evaluator. Until then, signal entries cannot be assigned a label: the caller must provide it.
    """
    try:
        asked = MenuRequest.model_validate(request)
    except ValidationError as err:
        raise ToolError(f"invalid extra-check request: {err.errors()[0]['msg']}") from err
    item = menu.get(asked.id)
    if item is None:
        raise ToolError(f"extra check {asked.id!r} is not on the menu")
    if item.signal and label_signal is None:
        raise ToolError("signal labelling is not built yet; step 8 must supply the checklist evaluator")
    args = dict(asked.args)
    if asked.id.startswith("segment:"):
        _, stage, dimension = asked.id.split(":", 2)
        if args.get("stage", stage) != stage or args.get("dimension") != dimension:
            raise ToolError("extra-check arguments must match the chosen segment menu id")
        args["stage"], args["dimension"] = stage, dimension
    if asked.id.startswith("funnel:"):
        expected = asked.id.removeprefix("funnel:")
        if args.get("slice", expected) != expected:
            raise ToolError("extra-check slice must match the chosen funnel menu id")
        args["slice"] = expected
    evidence = call_tool(item.tool, args, ctx)
    return evidence, label_signal(item.signal, evidence) if item.signal else None
