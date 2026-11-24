# ruff: noqa: E501
"""Every prompt, example and knob of the single-prompt baseline, in one module with one hashable configuration.

`PromptConfig` is the whole configuration: the strategy and its limits, the instruction texts and the few-shot examples. The local
session tunes it on the dev split by writing a JSON file (`python -m rca.harness.systems.single_prompt_prompts --dump > cfg.json`
writes the defaults; `rca eval-run --system prompt --prompt-config cfg.json` reads it). `tools/make_baseline_config.py --system
prompt --prompts-file cfg.json` freezes the chosen file; its SHA-256 is what the tag `prompt-frozen-v1` records. A file with a key
this module does not know is refused, so a misspelt knob cannot pass silently.

The few-shot examples are written by hand from the scripted incidents of `spec/incidents/checklist.toml` (the card of each: what the
evidence shows, what was ruled out, the outcome). The evidence lines imitate the digest format of `rca.agent.digest` and their
numbers are illustrative values chosen to agree with the card; none is taken from a gold item or a held-out world.

Strategies (`docs/review/AGENT_DESIGN.md` section 2): ``a`` structured output with few-shot, one call; ``b`` chain of thought with
self-consistency, at most 3 samples; ``c`` decomposition, an assessment call then a decision call.
"""

import argparse
import hashlib
import json
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

STRATEGIES = ("a", "b", "c")
HARD_CALL_CAP = 4  # the plan: at most 1 + 2 retries for a, and at most 4 calls in total for b
DEFAULT_CALLS = {"a": 3, "b": 4, "c": 4}
OUTCOMES = ("cause_list", "inconclusive", "no_confirmed_drop", "not_yet_confirmable")
LEVELS = ("High", "Medium", "Low")
VERDICTS = ("supported", "contradicted", "no_data")

PROMPTS: dict[str, str] = {
    "system": (
        "You are an analyst for an online shop's search-to-order funnel. The KPI (orders per search session) has fallen and an alarm "
        "was raised. A checklist of tools has already been run by code; each line below is a digest of one tool result, "
        "starting with its id (E1, E2, ...). Decide what the evidence supports."
    ),
    "catalog": "The only causes you may name (id: mechanism):\n{causes}",
    "rules": (
        "Rules:\n"
        "1. Reply with one JSON object and nothing else: no text before or after it, no code fence.\n"
        "2. Use only the evidence lines. Never invent an evidence id. Never compute or estimate a number; "
        "quote none that is not in a line.\n"
        "3. `outcome` is one of: cause_list (one to three catalog causes explain the drop), inconclusive (no catalog cause fits, or "
        "evidence is missing or conflicting), no_confirmed_drop (the re-test says the drop recovered), not_yet_confirmable "
        "(the re-test cannot decide yet).\n"
        "4. `causes` is best first, each with its `confidence` and the `evidence` ids that support it. It is empty unless "
        "outcome is cause_list. Name a cause only when its own signals appear in the evidence.\n"
        "5. High needs at least two independent signals that agree and nothing that contradicts; Low is one weak signal. "
        "A line with status no_data means unknown, never zero.\n"
        "6. A change in the change log that is not the cause of a signal is not evidence for it."
    ),
    "format_a": (
        'JSON shape: {"outcome": "cause_list", "causes": [{"cause": "<id>", "confidence": "High|Medium|Low", '
        '"evidence": ["E1", "E2"]}], "summary": "<one sentence>"}'
    ),
    "format_b": (
        'JSON shape: {"reasoning": "<at most 6 short sentences>", "outcome": "cause_list", "causes": [{"cause": "<id>", '
        '"confidence": "High|Medium|Low", "evidence": ["E1"]}], "summary": "<one sentence>"}\n'
        "Write `reasoning` first: which lines fit which cause, which signals are missing, what the re-test says. Then the answer."
    ),
    "assess": (
        "Step 1 of 2. For every catalog cause, one by one, say whether the evidence lines support it, contradict it, or hold "
        "no data on it. Do not give the final answer yet.\n"
        'JSON shape: {"assessments": [{"cause": "<id>", "verdict": "supported|contradicted|no_data", "evidence": ["E1"]}]} '
        "with one entry for each of the catalog causes, in catalog order."
    ),
    "decide": (
        "Step 2 of 2. Your step 1 assessments are below. Give the final answer from them and the evidence lines. Rank the "
        "supported causes best first; a cause assessed as contradicted or no_data is not named."
    ),
    "examples_head": "Worked examples (scripted incidents, shortened; they are not the incident to analyse):",
    "case_head": "Incident to analyse:",
}


def _answer(outcome: str, causes: list[tuple[str, str, list[str]]], summary: str) -> dict:
    return {
        "outcome": outcome, "summary": summary,
        "causes": [{"cause": c, "confidence": level, "evidence": ids} for c, level, ids in causes],
    }  # fmt: skip


EXAMPLES: dict[str, dict] = {
    "CL-01": {  # ranker v42 over-weights popularity: a single cause
        "header": "Re-test: confirmed (fresh final data confirms the drop). Alarm slice: all.",
        "evidence": [
            "E1 change_log ok | ranker_config v41 to v42 aligned with the onset; an unrelated promotion 3 hours earlier is outside "
            "the window | change_minutes_before_onset=4",
            "E2 funnel_compare ok n=4200 | click_share_change_pct=-46; cart_per_click_change_pct=-1; checkout_start_change_pct=0; "
            "checkout_completion_change_pct=0; click_share_p_value=1e-12; checkout_start_p_value=0.6; checkout_completion_p_value=0.7",
            "E3 config_diff ok | popularity_weight raised and title_match_weight lowered | max_setting_change_pct=480; n_settings_changed=2",
            "E4 replay_queries ok | replayed result quality fell | n_queries=40; quality_change_pct=-38",
            "E5 inventory_stats ok | unavailable share normal | unavailable_base_pct=5; unavailable_now_pct=5; unavailable_rise_points=0",
            "E6 latency_stats ok | response times normal | p95_ratio=1; timeout_ratio=1",
        ],
        "answer": _answer(
            "cause_list",
            [("ranking", "High", ["E1", "E2", "E3", "E4"])],
            "Click share fell shop-wide right after the ranker change and replay shows worse results; inventory and latency are normal.",
        ),
    },
    "CL-02": {  # feed failure leaves apparel unavailable
        "header": "Re-test: confirmed (fresh final data confirms the drop). Alarm slice: category:apparel.",
        "evidence": [
            "E1 change_log ok | feed_sync failed 12 minutes before onset | change_minutes_before_onset=12",
            "E2 funnel_compare ok n=1800 | click_share_change_pct=0; cart_per_click_change_pct=-34; checkout_start_change_pct=0; "
            "checkout_completion_change_pct=0; click_share_p_value=0.8; checkout_start_p_value=0.5; checkout_completion_p_value=0.6",
            "E3 inventory_stats ok | apparel items unavailable | unavailable_base_pct=5; unavailable_now_pct=84; "
            "unavailable_rise_points=79; top_unavailable_pct=84",
            "E4 config_diff ok | a freshness_weight change of 0.100 to 0.105, too small to matter | max_setting_change_pct=5; n_settings_changed=1",
            "E5 latency_stats ok | response times normal | p95_ratio=1; timeout_ratio=1",
        ],
        "answer": _answer(
            "cause_list",
            [("inventory", "High", ["E1", "E2", "E3"])],
            "Add-to-cart per click fell in apparel after a failed feed sync and the unavailable share jumped.",
        ),
    },
    "CL-06": {  # a mild ranker change and a feed failure together
        "header": "Re-test: confirmed (fresh final data confirms the drop). Alarm slice: all.",
        "evidence": [
            "E1 change_log ok | a ranker_config change and a failed feed_sync, both aligned with the onset | change_minutes_before_onset=3",
            "E2 funnel_compare ok n=5200 | click_share_change_pct=-22; cart_per_click_change_pct=-11; checkout_start_change_pct=0; "
            "checkout_completion_change_pct=0; click_share_p_value=1e-9; checkout_start_p_value=0.5; checkout_completion_p_value=0.6",
            "E3 config_diff ok | popularity_weight raised | max_setting_change_pct=130; n_settings_changed=2",
            "E4 replay_queries ok | replayed result quality fell | n_queries=40; quality_change_pct=-20",
            "E5 inventory_stats ok | home items unavailable | unavailable_base_pct=5; unavailable_now_pct=85; "
            "unavailable_rise_points=80; top_unavailable_pct=85",
            "E6 latency_stats ok | response times normal | p95_ratio=1; timeout_ratio=1",
        ],
        "answer": _answer(
            "cause_list",
            [("ranking", "High", ["E1", "E2", "E3", "E4"]), ("inventory", "High", ["E1", "E2", "E5"])],
            "Two stages fell: click share (ranker change, replay quality) and cart per click (home feed failure).",
        ),
    },
    "CL-08": {  # outside the catalog: an app release breaks add-to-cart on iOS
        "header": "Re-test: confirmed (fresh final data confirms the drop). Alarm slice: device:ios.",
        "evidence": [
            "E1 change_log ok | a mobile app release 30 minutes before onset; no ranker, price or feed change | change_minutes_before_onset=30",
            "E2 funnel_compare ok n=2600 | click_share_change_pct=0; cart_per_click_change_pct=-25; checkout_start_change_pct=0; "
            "checkout_completion_change_pct=0; click_share_p_value=0.9; checkout_start_p_value=0.5; checkout_completion_p_value=0.6",
            "E3 segment_breakdown ok n=2600 | the fall is confined to one device | max_segment_fall_pct=75; max_segment_share_pct=38; "
            "max_segment_fall_p_value=1e-10",
            "E4 inventory_stats ok | unavailable share normal | unavailable_base_pct=5; unavailable_now_pct=5; unavailable_rise_points=0",
            "E5 latency_stats ok | response times normal | p95_ratio=1; timeout_ratio=1",
            "E6 price_promo_history ok | no price or promotion change | price_index_change_pct=0; promo_coverage_change_pct=0",
        ],
        "answer": _answer(
            "inconclusive",
            [],
            "Only add-to-cart on one device fell and no catalog cause has a matching signal; a mobile release is a hint, not a cause.",
        ),
    },
    "CL-09": {  # evidence missing
        "header": "Re-test: confirmed (fresh final data confirms the drop). Alarm slice: all.",
        "evidence": [
            "E1 change_log ok | no changes recorded in the window; the log has a gap before onset | n_aligned=0; n_changes=0",
            "E2 funnel_compare ok n=4800 | click_share_change_pct=0; cart_per_click_change_pct=-30; checkout_start_change_pct=0; "
            "checkout_completion_change_pct=0; click_share_p_value=0.7; checkout_start_p_value=0.5; checkout_completion_p_value=0.6",
            "E3 inventory_stats no_data | there is no availability snapshot in the window (a gap in the inventory data)",
            "E4 latency_stats ok | response times normal | p95_ratio=1; timeout_ratio=1",
        ],
        "answer": _answer(
            "inconclusive",
            [],
            "Cart per click fell, but the inventory data and the change log have gaps, so the cause cannot be confirmed.",
        ),
    },
    "CL-10": {  # a five-minute spike that recovered
        "header": "Re-test: recovered (fresh final data does not confirm the drop). Alarm slice: all.",
        "evidence": [
            "E1 kpi_timeseries ok | the KPI fell for one bucket and is normal in the buckets after it",
            "E2 change_log ok | no changes recorded in the window | n_aligned=0; n_changes=0",
            "E3 latency_stats ok | response times normal now | p95_ratio=1; timeout_ratio=1",
        ],
        "answer": _answer("no_confirmed_drop", [], "The drop lasted one bucket and the re-test shows recovery."),
    },
}
DEFAULT_FEW_SHOT = ("CL-01", "CL-06", "CL-08", "CL-10")


@dataclass(frozen=True)
class PromptConfig:
    """The knobs the local session may tune on dev. Frozen: a run holds one value of it, whose `sha256()` goes in its trace."""

    strategy: str = "a"
    samples: int = 3  # strategy b: at most 3 samples (the third is skipped when the first two agree and `early_stop` is set)
    early_stop: bool = True
    max_calls: int = 0  # model calls per item; 0 means the strategy's own (a 3, b 4, c 4); never more than HARD_CALL_CAP
    max_tokens: int = 600  # the answer room of each call (the endpoint caps it at 1,024)
    max_prompt_tokens: int = 6400  # prompt tokens above this drop few-shot examples (counted as a context failure)
    few_shot: tuple[str, ...] = DEFAULT_FEW_SHOT
    prompts: dict[str, str] = field(default_factory=lambda: dict(PROMPTS))
    examples: dict[str, dict] = field(default_factory=lambda: json.loads(json.dumps(EXAMPLES)))

    def __post_init__(self) -> None:
        if self.strategy not in STRATEGIES:
            raise ValueError(f"strategy must be one of {', '.join(STRATEGIES)}, not {self.strategy!r}")
        if not 1 <= self.samples <= 3:
            raise ValueError("samples must be 1 to 3")
        if not 0 <= self.max_calls <= HARD_CALL_CAP:
            raise ValueError(f"max_calls must be 0 to {HARD_CALL_CAP}")
        if not 1 <= self.max_tokens <= 1024:
            raise ValueError("max_tokens must be 1 to 1024")
        if self.max_prompt_tokens < 1000:
            raise ValueError("max_prompt_tokens must be at least 1000")
        if missing := [name for name in self.few_shot if name not in self.examples]:
            raise ValueError(f"few_shot names no example: {', '.join(missing)}")
        if missing := [name for name in PROMPTS if name not in self.prompts]:
            raise ValueError(f"prompts lacks: {', '.join(missing)}")

    @property
    def call_limit(self) -> int:
        return min(self.max_calls or DEFAULT_CALLS[self.strategy], HARD_CALL_CAP)

    def to_dict(self) -> dict:
        data = asdict(self)
        data["few_shot"] = list(self.few_shot)
        return data

    def sha256(self) -> str:
        """The same canonical-JSON hash `rca.harness.guards.config_hash` computes over a file that holds `to_dict()`."""
        return hashlib.sha256(json.dumps(self.to_dict(), sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def from_dict(data: dict) -> PromptConfig:
    """A config from a JSON object. Accepts the file `tools/make_baseline_config.py` writes (the knobs sit under "prompts")."""
    if data.get("system") == "prompt" and isinstance(data.get("prompts"), dict) and "strategy" in data["prompts"]:
        data = data["prompts"]
    known = {f.name for f in fields(PromptConfig)}
    if unknown := sorted(set(data) - known):
        raise ValueError(f"unknown config keys: {', '.join(unknown)}")
    values = dict(data)
    if "few_shot" in values:
        values["few_shot"] = tuple(values["few_shot"])
    if "prompts" in values:  # a partial prompts object overrides only the texts it names
        values["prompts"] = {**PROMPTS, **values["prompts"]}
    if "examples" in values:
        values["examples"] = {**json.loads(json.dumps(EXAMPLES)), **values["examples"]}
    return PromptConfig(**values)


def load_config(path: Path | None, strategy: str | None = None) -> PromptConfig:
    """The config of a file (or the defaults), with the strategy of the command line applied over it."""
    config = from_dict(json.loads(Path(path).read_text(encoding="utf-8"))) if path else PromptConfig()
    if strategy and strategy != config.strategy:
        config = from_dict({**config.to_dict(), "strategy": strategy})
    return config


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Write the default single-prompt configuration as JSON (to edit and tune on dev)."
    )
    parser.add_argument("--dump", action="store_true", required=True, help="print the default configuration")
    parser.add_argument("--strategy", choices=STRATEGIES, default="a")
    args = parser.parse_args(argv)
    print(json.dumps(PromptConfig(strategy=args.strategy).to_dict(), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
