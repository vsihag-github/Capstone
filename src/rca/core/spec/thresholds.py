"""spec/thresholds.toml: every starting value the evidence rules use (plan step 1; tuned and frozen in step 11)."""

from typing import Any

from pydantic import field_validator

from rca.core.constants import MONITORS
from rca.core.spec.base import Frozen


class Alignment(Frozen):
    before_minutes: int
    after_minutes: int
    contradict_lookback_hours: int


class Levels(Frozen):
    weight_aligned: int
    weight_other: int
    high_min_supports: int
    high_min_aligned_supports: int


class TieBreak(Frozen):
    order: list[str]


class InsufficientData(Frozen):
    min_sessions: int


class GapRules(Frozen):
    min_minutes_present: int
    suppress_share: float


class Retest(Frozen):
    confirm_z: float
    min_drop: float
    recovered_z: float
    second_bucket_min_z: float
    second_bucket_min_drop_fraction: float


class ExtraChecks(Frozen):
    max_rounds: int
    items_per_round: int


class Stages(Frozen):
    unexplained_min_share: float
    min_monitor_count: int


class Detector(Frozen):
    target_detect_relative_drop: float
    weeks_between_false_alarms: int
    fault_free_weeks: int
    false_alarm_budget_min: int
    false_alarm_budget_max: int
    stage_monitor_relative_threshold: float
    monitors: dict[str, dict[str, float]] = {}  # `rca tune-detector` writes the k and h of each monitor here

    @field_validator("monitors")
    @classmethod
    def _each_monitor_has_a_positive_k_and_h(cls, monitors: dict[str, dict[str, float]]) -> dict[str, dict[str, float]]:
        for name, chosen in monitors.items():
            if name not in MONITORS:
                raise ValueError(f"{name!r} is not one of the {len(MONITORS)} monitors")
            if not {"k", "h"} <= set(chosen) <= {"k", "h", "scale"} or min(chosen.values()) <= 0:
                raise ValueError(f"monitor {name!r} needs a positive k and h, and may have a positive scale, and nothing else")
        return monitors


class ToolRules(Frozen):
    window_max_hours: int
    mix_near_zero_change: float
    top_item_unavailable_share: float
    text_min_term_share: float
    replay_queries: int


class TextRules(Frozen):
    window_minutes: int
    aligned_minutes: int
    text_only_cap: str


class Thresholds(Frozen):
    alignment: Alignment
    levels: Levels
    tie_break: TieBreak
    insufficient_data: InsufficientData
    gap_rules: GapRules
    retest: Retest
    extra_checks: ExtraChecks
    stages: Stages
    detector: Detector
    tools: ToolRules
    text: TextRules
    signals: dict[str, dict[str, Any]]  # each signal has its own numbers (see the file); the signal's code reads them by name
