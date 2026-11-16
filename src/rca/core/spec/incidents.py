"""spec/changes.toml and incidents/*.toml: background changes, the thirteen scripted incidents, the bulk generator (step 1)."""

from typing import Literal

from pydantic import Field, model_validator

from rca.core.spec.base import Frozen


# ---- background changes -------------------------------------------------------------------------------------------------------
class ChangeTypes(Frozen):
    all: list[str]


class FeedRuns(Frozen):
    every_minutes: int
    offset_minutes: int
    text: str


class Ongoing(Frozen):
    promotions_per_day: float
    harmless_deploys_per_day: float
    no_change_margin_minutes: int


class ChangeEntry(Frozen):
    at_hours: float
    type: str
    text: str
    service: str | None = None
    category: str | None = None
    items_share: float | None = None


class ChangesSpec(Frozen):
    types: ChangeTypes
    feed_runs: FeedRuns
    ongoing: Ongoing
    changes: list[ChangeEntry]


# ---- the scripted incidents ---------------------------------------------------------------------------------------------------
class Slice(Frozen):
    categories: list[str] = []
    devices: list[str] = []
    queries: list[str] = []

    def label(self) -> str:
        parts = [
            f"{kind}={'+'.join(sorted(values))}"
            for kind, values in (("category", self.categories), ("device", self.devices), ("query", self.queries))
            if values
        ]
        return ",".join(parts) or "all"


class Fault(Frozen):
    cause: str | None = None  # one of the seven causes ...
    outside: str | None = None  # ... or a fault with no catalog cause (spec/causes.toml [outside])
    knobs: dict[str, float]
    slice: Slice
    start_offset_minutes: float
    until_fixed: bool = False
    duration_minutes: float | None = None
    deployment: str | None = None
    align_to_bucket: bool = (
        False  # begin at the next bucket boundary of the shop clock (now, if it is on one), then wait the offset
    )

    @model_validator(mode="after")
    def _exactly_one_of_each(self):
        if (self.cause is None) == (self.outside is None):
            raise ValueError("a fault needs exactly one of `cause` and `outside`")
        if self.until_fixed == (self.duration_minutes is not None):
            raise ValueError("a fault needs exactly one of `until_fixed` and `duration_minutes`")
        return self

    @property
    def kind(self) -> str:
        return self.cause or self.outside or ""


class Decoy(Frozen):
    type: str
    text: str
    minutes_before_onset: float
    close: bool  # a close decoy must sit at least 90 minutes before the onset (outside the alignment window)
    service: str | None = None
    changes: dict[str, float] | None = Field(default=None, alias="set")  # a harmless ranker setting change


class Quirk(Frozen):
    kind: str
    start_offset_minutes: float
    duration_minutes: float


class ArtifactRef(Frozen):
    group: str
    count: int


class Truth(Frozen):
    causes: list[str]
    outcome: str
    pass_rule: Literal["top1_is_cause", "multi_top3", "label"]


class Card(Frozen):
    root_cause: str
    why_it_happened: str
    how_it_shows: str
    evidence_available: str
    ruled_out: str
    corrective_action: str
    outcome: str
    scoring_label: str


class Incident(Frozen):
    id: str
    kind: Literal["single", "multi", "no_knowable_cause", "transient"]
    title: str
    size: Literal["large", "small"]
    change_id: str
    target_kpi_drop: float
    target_basis: Literal["slice", "overall"] = "overall"  # measured in the faulty slice ("about 35% there") or across the shop
    target_stage_drop: dict[str, float] = {}
    demo_role: str | None = None
    text_trail: Literal["default", "none", "explicit"]
    artifacts: list[ArtifactRef] = []
    faults: list[Fault]
    decoys: list[Decoy]
    quirks: list[Quirk]
    truth: Truth
    card: Card

    def fingerprint(self) -> tuple[tuple[str, ...], str, str]:
        """Its cause set, slice and change id: unique for every incident."""
        slices = sorted({fault.slice.label() for fault in self.faults})
        return tuple(sorted(fault.kind for fault in self.faults)), "|".join(slices), self.change_id


class ChecklistSpec(Frozen):
    incident: list[Incident]


# ---- the bulk generator -------------------------------------------------------------------------------------------------------
class NoKnowableCause(Frozen):
    outside_catalog: int
    transient_dip: int
    evidence_missing_or_conflicting: int

    def total(self) -> int:
        return self.outside_catalog + self.transient_dip + self.evidence_missing_or_conflicting


class GeneratorCommon(Frozen):
    effect_size_min: float
    effect_size_max: float
    traffic_mix_max: float
    vary: list[str]
    decoy_probability: float
    decoy_min_minutes_before: int
    no_change_margin_minutes: int
    same_stage_pairs_max: int
    must_include_pairs: list[str]


class TuningSet(Frozen):
    seed: int
    size: int
    single_per_cause: int
    multi: int
    text_decisive_in_single: int
    no_knowable_cause: NoKnowableCause


class HeldoutSet(Frozen):
    seed: int
    size: int
    single_per_cause: int
    multi: int
    text_decisive_min: int
    no_knowable_cause: NoKnowableCause


class GeneratorSpec(Frozen):
    ids: dict[str, list[int]]
    common: GeneratorCommon
    families: dict[str, str]
    tuning: TuningSet
    heldout: HeldoutSet
