"""The shared frame of the investigation tools (plan step 5, section 1).

Every tool is a function that reads through a `ToolContext` and returns a `Result`; `call_tool` is the one safe way to run one.
It validates the arguments, runs each attempt with an isolated read-only connection and timeout, retries once, and always
hands back an `Evidence` record, never an exception.
The model (step 8) never sees a table and never does arithmetic: it sees `summary` and `numbers`, and code computed both.

The as-of rule: a tool never returns data later than `ctx.as_of`. A request whose window ends after it is refused with a reason,
not quietly shortened. Tools read `telemetry.db` (and the catalog) read-only and import nothing from `rca.truth`.
"""

import math
import re
import sqlite3
import unicodedata
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from enum import StrEnum
from functools import cached_property
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, ValidationError, field_validator

from rca.core.constants import CATEGORIES, LIMITS, MONITORS, TOOL_LIMITS
from rca.core.spec import Spec
from rca.detector.baseline import Excluded
from rca.detector.monitors import Monitor, build_monitors
from rca.obs import tool_span
from rca.telemetry import reader


class Status(StrEnum):
    OK = "ok"
    NO_DATA = "no_data"  # the question was asked and there was nothing to look at: never the same as "no effect"
    INSUFFICIENT_DATA = "insufficient_data"
    INCONSISTENT = "inconsistent"  # the numbers contradict each other
    ERROR = "error"


UNAVAILABLE_REASON = {  # what the labelling step (8) calls an item whose tool did not give an answer
    Status.NO_DATA: "no_data_in_window",
    Status.INSUFFICIENT_DATA: "insufficient_data",
    Status.INCONSISTENT: "data_inconsistency",
    Status.ERROR: "tool_error",
}


class ToolError(Exception):
    """A request a tool refuses (an unknown version, a window after the as-of time). Deterministic, so it is not retried."""


class Evidence(BaseModel):
    """What a tool returns, and nothing else."""

    model_config = ConfigDict(frozen=True)

    tool: str
    args: dict[str, Any]
    as_of: str
    window: tuple[str, str] | None = None
    status: Status
    reason: str = ""
    data: dict[str, Any] = {}  # the detail, for the screen; text in it that came from the shop is marked untrusted
    numbers: dict[str, float] = {}  # every number a claim may quote, to 4 significant digits
    summary: str  # one line, in plain words, for the prompt
    n_sessions: int | None = None
    provisional: bool = False  # the result touches buckets that are not final yet

    @property
    def unavailable_reason(self) -> str | None:
        """The reason an item is unavailable (None when the tool gave an answer)."""
        return UNAVAILABLE_REASON.get(self.status)


@dataclass
class Result:
    """What a tool function returns; `call_tool` adds the tool, the arguments and the as-of time."""

    status: Status = Status.OK
    reason: str = ""
    summary: str = ""
    numbers: dict[str, float] = field(default_factory=dict)
    data: dict[str, Any] = field(default_factory=dict)
    window: tuple[datetime, datetime] | None = None
    n_sessions: int | None = None
    provisional: bool = False

    @classmethod
    def without(cls, status: Status, reason: str, window: tuple[datetime, datetime] | None = None, **more: Any) -> "Result":
        return cls(status, reason, reason, window=window, **more)


@dataclass(frozen=True)
class IncidentContext:
    """What the tools know about the incident being investigated (times are UTC)."""

    onset: datetime | None = None  # the estimated onset
    trigger_bucket: datetime | None = None
    slices: tuple[str, ...] = ()
    started: datetime | None = None  # when it was reported or detected


@dataclass
class ToolContext:
    """Everything a tool may touch. The telemetry connection must be read-only and usable from the caller's worker thread."""

    telemetry: sqlite3.Connection
    spec: Spec
    as_of: datetime
    incident: IncidentContext = field(default_factory=IncidentContext)
    catalog_path: Path | None = None
    corpus_path: Path | None = None
    excluded: Excluded = lambda start, end: False  # known incident windows the baseline leaves out (the detector's rule)
    timeout_seconds: float = LIMITS.tool_timeout_seconds

    def __post_init__(self) -> None:
        self.as_of = reader.naive_utc(self.as_of)
        self.telemetry.execute("PRAGMA query_only = ON")

    @classmethod
    def open(
        cls, data_dir: Path, spec: Spec, as_of: datetime, incident: IncidentContext | None = None, **more: Any
    ) -> "ToolContext":
        db = reader.open_read_only(data_dir / "telemetry.db", any_thread=True)
        db.execute("PRAGMA query_only = ON")
        catalog, corpus = data_dir / "catalog.db", data_dir / "corpus.db"
        return cls(
            db,
            spec,
            as_of,
            incident or IncidentContext(),
            catalog if catalog.exists() else None,
            corpus if corpus.exists() else None,
            **more,
        )

    @cached_property
    def cells(self) -> list[tuple[str, str, str]]:
        return self.spec.shop.cells()

    @cached_property
    def monitors(self) -> dict[str, Monitor]:
        return {monitor.name: monitor for monitor in build_monitors(self.spec.thresholds)}

    def window(self, start: datetime, end: datetime) -> tuple[datetime, datetime]:
        """A window on the bucket grid. Refused, never shortened, if it ends after the as-of time."""
        start, end = reader.naive_utc(start), reader.naive_utc(end)
        if end > self.as_of:
            raise ToolError(
                f"the window ends at {end:%Y-%m-%d %H:%M}, after the as-of time {self.as_of:%Y-%m-%d %H:%M}: "
                "data from after the alert is never returned"
            )
        start, end = reader.floor_to(start, LIMITS.bucket_minutes), reader.floor_to(end, LIMITS.bucket_minutes)
        if end <= start:
            raise ToolError(f"the window is shorter than one {LIMITS.bucket_minutes}-minute bucket")
        longest = self.spec.thresholds.tools.window_max_hours
        if end - start > timedelta(hours=longest):
            raise ToolError(f"the window is longer than {longest} hours")
        return start, end

    def final_end(self, session_attributed: bool) -> datetime:
        """The end of the newest bucket whose numbers are final at the as-of time."""
        return reader.last_final_end(self.as_of, LIMITS.bucket_minutes, LIMITS.session_window_minutes, session_attributed)

    def clip_to_final(self, start: datetime, end: datetime, session_attributed: bool) -> tuple[datetime, datetime, bool]:
        """(start, the end cut back to the last final bucket, whether anything was cut). Statistics use final buckets only."""
        final = self.final_end(session_attributed)
        clipped = min(end, final)
        return start, clipped, clipped < end


# ---- arguments
class ToolArgs(BaseModel):
    """The arguments of a tool. The schema the model is shown is generated from these, so there is one definition."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class WindowArgs(ToolArgs):
    start: datetime
    end: datetime

    @field_validator("start", "end")
    @classmethod
    def _utc(cls, moment: datetime) -> datetime:
        return reader.naive_utc(moment)


def _known_slice(value: str) -> str:
    if value not in MONITORS:
        raise ValueError(f"there is no slice {value!r}; the slices are {', '.join(MONITORS)}")
    return value


Slice = Annotated[str, AfterValidator(_known_slice)]  # a monitor id: the whole shop, a device, a category, a query type
Dimension = Literal["query", "category", "device"]
CategoryOrAll = Literal["all", *CATEGORIES]


# ---- text and numbers
_CONTROL = re.compile(r"\s+")


def clean_text(text: str, limit: int) -> str:
    """Untrusted text made safe to show: control characters gone, whitespace collapsed, cut to `limit` characters."""
    kept = "".join(" " if unicodedata.category(ch) in ("Cc", "Cf", "Zl", "Zp") else ch for ch in str(text))
    kept = _CONTROL.sub(" ", kept).strip()
    return kept if len(kept) <= limit else kept[: limit - 1].rstrip() + "…"


def round_sig(value: float, digits: int = TOOL_LIMITS.significant_digits) -> float:
    return float(f"{float(value):.{digits}g}")


def pct(fraction: float | None) -> float | None:
    return None if fraction is None else fraction * 100.0


# ---- the registry
@dataclass(frozen=True)
class ToolSpec:
    name: str
    args: type[ToolArgs]
    run: Callable[[ToolContext, Any], Result]
    provides: tuple[str, ...]  # the names a claim may quote from this tool: spec-check compares them with spec/tools.toml


REGISTRY: dict[str, ToolSpec] = {}


def tool(name: str, args: type[ToolArgs], provides: tuple[str, ...] = ()) -> Callable:
    def register(function: Callable[[ToolContext, Any], Result]) -> Callable[[ToolContext, Any], Result]:
        REGISTRY[name] = ToolSpec(name, args, function, provides)
        return function

    return register


def tool_schemas(registry: dict[str, ToolSpec] | None = None) -> dict[str, dict]:
    """The JSON schema of every tool's arguments, as the model is shown them."""
    return {name: spec.args.model_json_schema() for name, spec in sorted((registry or REGISTRY).items())}


# ---- the safe caller
def call_tool(name: str, args: dict[str, Any], ctx: ToolContext, registry: dict[str, ToolSpec] | None = None) -> Evidence:
    """Run a tool: validate, run with a timeout, retry once, and always return an evidence record (EC-B1, EC-B2, EC-B6)."""
    with tool_span(name, args) as done:  # tracing hook (rca.obs): a no-op unless Langfuse is configured
        evidence = _call_tool(name, args, ctx, registry)
        done(evidence)
    return evidence


def _call_tool(name: str, args: dict[str, Any], ctx: ToolContext, registry: dict[str, ToolSpec] | None) -> Evidence:
    chosen = registry if registry is not None else REGISTRY
    spec = chosen.get(name)
    if spec is None:
        return _failure(name, args, ctx, f"there is no tool called {name!r}")
    try:
        model = spec.args.model_validate(args)
    except ValidationError as err:
        found = "; ".join(f"{'.'.join(str(p) for p in e['loc']) or 'arguments'}: {e['msg']}" for e in err.errors()[:3])
        return _failure(name, args, ctx, f"the arguments are not valid: {found}")
    normalised = model.model_dump(mode="json")
    last = ""
    for _ in range(1 + LIMITS.tool_retries):
        try:
            return _finish(spec, normalised, ctx, _run(spec, ctx, model))
        except ToolError as err:  # a refusal does not change on a second try
            return _failure(name, normalised, ctx, str(err))
        except Exception as err:  # noqa: BLE001 - whatever a tool does, the checklist must go on
            last = f"{type(err).__name__}: {err}"
    return _failure(name, normalised, ctx, f"the tool failed twice ({last})")


def _run(spec: ToolSpec, ctx: ToolContext, model: ToolArgs) -> Result:
    # Each attempt has its own read-only connection. A timed-out thread may still be running Python; it cannot race a retry
    # on the same SQLite connection. The worker owns and closes its connection, including after a timeout.
    database = ctx.telemetry.execute("PRAGMA database_list").fetchone()[2]
    if not database:
        raise ToolError("tool retries require a file-backed telemetry database")
    isolated = replace(ctx, telemetry=reader.open_read_only(database, any_thread=True))

    def work() -> Result:
        try:
            return spec.run(isolated, model)
        finally:
            isolated.telemetry.close()

    pool = ThreadPoolExecutor(max_workers=1)
    future = pool.submit(work)
    try:
        return future.result(timeout=ctx.timeout_seconds)
    except FutureTimeout:
        isolated.telemetry.interrupt()
        raise TimeoutError(f"no answer within {ctx.timeout_seconds:g} seconds") from None
    finally:
        pool.shutdown(wait=False, cancel_futures=True)


def _failure(name: str, args: dict[str, Any], ctx: ToolContext, reason: str) -> Evidence:
    text = clean_text(reason, TOOL_LIMITS.summary_chars)
    return Evidence(
        tool=name, args=args, as_of=ctx.as_of.isoformat(timespec="seconds"), status=Status.ERROR, reason=text, summary=text
    )


def _finish(spec: ToolSpec, args: dict[str, Any], ctx: ToolContext, result: Result) -> Evidence:
    broken = sorted(key for key, value in result.numbers.items() if value is not None and not math.isfinite(value))
    numbers = {key: round_sig(value) for key, value in sorted(result.numbers.items()) if value is not None and key not in broken}
    status, reason = result.status, result.reason
    if broken:  # a number that is not a number is a contradiction, not a result
        numbers = {key: value for key, value in numbers.items() if key not in broken}
        status, reason = Status.INCONSISTENT, f"not a finite number: {', '.join(broken)}"
    if status is not Status.OK and not reason:
        reason = status.value
    window = (
        None
        if result.window is None
        else (result.window[0].isoformat(timespec="minutes"), result.window[1].isoformat(timespec="minutes"))
    )
    return Evidence(
        tool=spec.name,
        args=args,
        as_of=ctx.as_of.isoformat(timespec="seconds"),
        window=window,
        status=status,
        reason=clean_text(reason, TOOL_LIMITS.summary_chars),
        data=result.data,
        numbers=numbers,
        summary=clean_text(result.summary or reason or f"{spec.name}: {status.value}", TOOL_LIMITS.summary_chars),
        n_sessions=result.n_sessions,
        provisional=result.provisional,
    )
