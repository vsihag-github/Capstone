"""What an LLM may write on a fact card. Everything else (ids, dates, slice, causes, headline figures, outcome) is code-owned.

The card is the single source of facts for later narration; ``cardcheck`` rejects any card the spec contradicts.
"""

from pydantic import BaseModel, ConfigDict, Field


class Reading(BaseModel):
    """One checklist signal as the investigation found it, measured in the units of spec/thresholds.toml.

    ``measures`` are keyed by the threshold name without its prefix, e.g. ``supports_min_drop`` -> ``drop``,
    ``p_value_max`` -> ``p_value``, ``cart_within`` -> ``cart_within``. Relative changes are fractions (0.14 = 14%).
    """

    model_config = ConfigDict(extra="forbid")
    id: str
    status: str = Field(pattern="^(supports|contradicts|missing)$")
    measures: dict[str, float] = Field(default_factory=dict)
    logged_change: str | None = None  # log-based signals only: the change type seen in the window, if any


class RuledOut(BaseModel):
    """A catalog cause that was checked and excluded, with the one signal of *that* cause that contradicted it."""

    model_config = ConfigDict(extra="forbid")
    cause: str
    signal_id: str
    measures: dict[str, float] = Field(default_factory=dict)
    logged_change: str | None = None


class Decoy(BaseModel):
    """A harmless change suspected first (false_lead records only)."""

    model_config = ConfigDict(extra="forbid")
    change_type: str
    minutes_before_onset: int  # the spec puts a decoy outside the alignment window, so well before the fault
    text: str = Field(min_length=8, max_length=160)  # the change-log entry itself: neutral, no verdict, no timing words


class LlmFacts(BaseModel):
    model_config = ConfigDict(extra="forbid")
    signals: list[Reading] = Field(default_factory=list)
    ruled_out: list[RuledOut] = Field(default_factory=list)
    decoy: Decoy | None = None
