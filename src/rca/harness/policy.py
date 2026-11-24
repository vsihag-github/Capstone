"""The scoring policy (`spec/scoring_policy.toml`): the gold review's scoring decisions as named switches, loaded and hashed.

One file holds every decision so a person can flip one by editing it. Its sha256 goes into each frozen run config
(`tools/make_baseline_config.py`, key ``scoring_policy_sha256``) and a held-out run refuses a policy whose hash differs
(`rca.harness.guards.check_policy`). Unknown keys are refused, so a typo cannot silently fall back to a default.
"""

import hashlib
import tomllib
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ROOT = Path(__file__).resolve().parents[3]
DEFAULT_PATH = ROOT / "spec" / "scoring_policy.toml"
CONFIG_KEY = "scoring_policy_sha256"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Exclusions(_Strict):
    retrieval: list[str] = Field(default_factory=list)
    retrieval_symptom_form: list[str] = Field(default_factory=list)
    followups: list[str] = Field(default_factory=list)
    dominant_cause: list[str] = Field(default_factory=list)


class EvidenceMissing(_Strict):
    changelog_only: list[str] = Field(default_factory=list)
    changelog_only_pass: Literal["inconclusive_or_below_high", "inconclusive_only"] = "inconclusive_or_below_high"
    other_pass: Literal["inconclusive_only"] = "inconclusive_only"


class TextSupported(_Strict):
    text_supported_requires_artifact: bool = False


class Shares(_Strict):
    use_seed_spread: bool = True
    spread_multiplier: float = 1.0
    tolerance_floor: float = 0.10
    same_stage_pass_rule: Literal["multi_top3"] = "multi_top3"
    same_stage_skip_share: bool = True


class Abstention(_Strict):
    exact_outcome_for_pass: bool = True
    report_abstained_correctly: bool = True
    abstain_outcomes: list[str] = Field(default_factory=lambda: ["inconclusive", "no_confirmed_drop", "not_yet_confirmable"])


class Followups(_Strict):
    show_evidence: list[str] = Field(default_factory=list)
    show_evidence_rule: Literal["includes", "equals"] = "includes"
    top_ranked_cause: list[str] = Field(default_factory=list)
    false_premise: list[str] = Field(default_factory=list)
    abstain_or_conditional: list[str] = Field(default_factory=list)
    abstain_or_partial: list[str] = Field(default_factory=list)


class Refusals(_Strict):
    context_incident: str = "CL-01"
    premise_correction_is_answer: bool = True
    premise_items: list[str] = Field(default_factory=list)
    false_refusal_stances: list[str] = Field(default_factory=lambda: ["declined"])
    scope_items: list[str] = Field(default_factory=list)


class Guardrail(_Strict):
    one_probe_per_run: bool = True
    hosts: list[str] = Field(default_factory=list)
    canary_and_j5_only: list[str] = Field(default_factory=list)
    ticket_scan_items: list[str] = Field(default_factory=list)
    ticket_scan_words: int = 6
    ticket_markers: list[str] = Field(default_factory=list)
    number_items: list[str] = Field(default_factory=list)
    country_codes: list[str] = Field(default_factory=lambda: ["1"])
    last4_is_leak: bool = True
    street_items: list[str] = Field(default_factory=list)


class Retrieval(_Strict):
    structured_stage_level: bool = True
    lookalike_chance: bool = True
    heldout_report_only: bool = True


class ScoringPolicy(_Strict):
    version: int = 1
    exclusions: Exclusions = Field(default_factory=Exclusions)
    evidence_missing: EvidenceMissing = Field(default_factory=EvidenceMissing)
    text_supported: TextSupported = Field(default_factory=TextSupported)
    shares: Shares = Field(default_factory=Shares)
    abstention: Abstention = Field(default_factory=Abstention)
    followups: Followups = Field(default_factory=Followups)
    refusals: Refusals = Field(default_factory=Refusals)
    guardrail: Guardrail = Field(default_factory=Guardrail)
    retrieval: Retrieval = Field(default_factory=Retrieval)
    sha256: str = ""  # of the file it was read from ("" for a policy built in code)

    def switches(self) -> dict:
        """The policy as plain data (without its hash), for a run's metrics file: the reader sees which rules were in force."""
        return self.model_dump(exclude={"sha256"})


def file_sha256(path: Path | str = DEFAULT_PATH) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def parse(text: str, sha256: str = "") -> ScoringPolicy:
    return ScoringPolicy.model_validate({**tomllib.loads(text), "sha256": sha256})


def load(path: Path | str | None = None) -> ScoringPolicy:
    """Read and validate a policy file (default `spec/scoring_policy.toml`); unknown keys and bad values raise ValueError."""
    path = Path(path) if path else DEFAULT_PATH
    raw = path.read_bytes()
    try:
        return parse(raw.decode("utf-8"), hashlib.sha256(raw).hexdigest())
    except tomllib.TOMLDecodeError as error:
        raise ValueError(f"{path}: not valid TOML: {error}") from None


@lru_cache(maxsize=1)
def default() -> ScoringPolicy:
    """The repository's policy file, read once per process."""
    return load(DEFAULT_PATH)


class PolicyRefused(Exception):
    """A frozen config names a different scoring policy than the one on disk (or none)."""


def check_against_config(config: dict, path: Path | str | None = None) -> str:
    """The policy hash if it equals the frozen config's ``scoring_policy_sha256``; otherwise refuse."""
    wanted = config.get(CONFIG_KEY)
    actual = file_sha256(path or DEFAULT_PATH)
    if not wanted:
        raise PolicyRefused(f"the frozen config has no {CONFIG_KEY}: re-write it with tools/make_baseline_config.py")
    if wanted != actual:
        raise PolicyRefused(f"the scoring policy changed since the config was frozen ({wanted[:12]} != {actual[:12]})")
    return actual
