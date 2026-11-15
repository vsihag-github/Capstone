"""spec/causes.toml, tools.toml, actions.toml: the seven causes and their signals, 13 tools, six actions (step 1)."""

from rca.core.spec.base import Frozen


class Knob(Frozen):
    min: float | None = None
    max: float | None = None
    ranges_from: str | None = None  # "ranker": the allowed range is each ranker setting's own range (spec/ranker.toml)
    note: str


class Signal(Frozen):
    id: str
    tool: str
    supports: str
    contradicts: str | None = None  # None: this signal never contradicts (a missing log line proves nothing)
    critical: bool
    aligned: bool  # can this signal be time-aligned (tied to the moment the KPI changed)
    supports_claim: str
    contradicts_claim: str | None = None


class Cause(Frozen):
    mechanism: str
    home_stages: list[str]
    reachable_kpi_drop: str
    runbook: str
    action: str | None = None
    no_action_reason: str | None = None
    still_active: str
    knobs: dict[str, Knob]
    signals: list[Signal]


class OutsideFault(Frozen):
    mechanism: str
    stage: str
    device: str
    knobs: dict[str, Knob]


class CausesSpec(Frozen):
    cause: dict[str, Cause]
    outside: dict[str, OutsideFault]

    def all_signals(self) -> list[tuple[str, Signal]]:
        """(cause id, signal) for every signal of every cause."""
        return [(name, signal) for name, cause in self.cause.items() for signal in cause.signals]


class Tool(Frozen):
    purpose: str
    feeds: list[str]
    fields: list[str]  # what a claim template of a signal produced by this tool may quote


class ToolsSpec(Frozen):
    tool: dict[str, Tool]


class ActionParam(Frozen):
    type: str
    note: str


class ActionRow(Frozen):
    cause: str
    what: str
    undo: str
    risk: str
    expected_effect: str
    params: dict[str, ActionParam]


class ActionsSpec(Frozen):
    action: dict[str, ActionRow]
