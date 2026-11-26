"""Every prompt of the agent and every knob the local session may tune, in one hashable object (`AgentConfig`).

Nothing else in the agent holds prompt text. A node builds its user message from a code-written brief (`rca.agent.brief`) and
takes its system text, its output budget and its prompt budget from the config, so the whole model-facing surface is this one
object:

    cfg = load_config()                      # defaults, or the JSON file named by RCA_AGENT_CONFIG (or passed in)
    cfg = load_config(Path("agent.json"))    # the same file the local session edits while tuning on dev
    config_hash(cfg)                         # SHA-256 of the canonical JSON: equals rca.harness.guards.config_hash(written file)
    write_config(cfg, path)                  # the file to freeze at `dev-final-v1`

A JSON file holds only the keys it changes; dictionaries (budgets, prompts, text queries) are merged key by key, and an unknown
key is an error, so a typo cannot silently tune nothing. Small model, 8,192-token window, thinking off: every prompt is short,
asks for one JSON object, and repeats nothing the brief already says. No number in a prompt is computed by the model: code fills
them."""

import hashlib
import json
import os
from dataclasses import asdict, dataclass, field, fields, replace
from pathlib import Path
from typing import Any

from rca.safety.untrusted import UNTRUSTED_PREAMBLE

CONFIG_ENV = "RCA_AGENT_CONFIG"
VERSION = "agent-v1"
NODES = ("planner", "labeler", "critic", "reporter", "followup_plan", "followup_answer")
PURPOSE = {  # the gateway's purposes (rca.llm.client.PURPOSE_TOKENS); a seed is per (investigation, purpose, attempt)
    "planner": "extra_checks",
    "labeler": "extract",
    "critic": "other_suspicion",
    "reporter": "explain",
    "followup_plan": "followup_plan",
    "followup_answer": "followup_answer",
}
CHOICES = {
    "mode": ("full", "planner_only"),
    "first_round": ("checklist", "core"),
    "planner_rule": ("model_then_runbook", "model", "runbook"),
    "catalog": ("top2", "all"),
    "text_mode": ("leader", "candidates"),
}

_JSON = "Answer with one JSON object and nothing else."

PROMPTS: dict[str, str] = {
    "planner": (
        "You choose the next checks of an investigation into a drop in an online shop's conversion. Code ran every "
        "tool, computed "
        "every number and decides causes and confidence levels; you never do. Pick at most {per_step} ids from MENU that could "
        "confirm or rule out the top causes in CAUSES, or stop when no menu item can change the table. Never pick a check that "
        "already ran. 'query' is optional words for a text search (letters only). " + UNTRUSTED_PREAMBLE + " " + _JSON + "\n"
        '{{"next": ["menu id"], "query": "", "stop": false, "reason": "one short sentence"}}'
    ),
    "labeler": (
        "You read short published texts (tickets, logs, release notes, ops notes) and judge them against ONE suspected "
        "cause of a "
        "conversion drop. For each snippet answer supports (it reports this cause's mechanism happening), contradicts "
        "(it says this "
        "cause did not happen) or neutral (anything else, including vague complaints and other causes). For supports "
        "or contradicts "
        "copy the exact words that show it into 'quote' (at most 25 words, copied character for character); for neutral leave it "
        "empty. " + UNTRUSTED_PREAMBLE + " " + _JSON + "\n"
        '{{"labels": [{{"snippet": "S1", "label": "neutral", "quote": ""}}]}}'
    ),
    "critic": (
        "You review an investigation table. Code computed every level and number; you cannot change them. Answer "
        "'confirm' if the "
        "ranking fits the evidence, or 'suspect' and name ONE cause from CAUSES that the evidence does not rule out and that "
        "deserves one more check. " + UNTRUSTED_PREAMBLE + " " + _JSON + "\n"
        '{{"decision": "confirm", "cause": null, "reason": "one short sentence"}}'
    ),
    "reporter": (
        "You write the explanation of a finished investigation for an analyst. Code decided the outcome, the causes and their "
        "levels: repeat them, never change them. Write at most {max_claims} claims. A claim is one sentence that cites "
        "the evidence "
        "ids it rests on and writes every number as a {{placeholder}} named in a cited evidence line (for example "
        "{{click_share_change_pct}}), never as digits. A quote, if any, is copied word for word from a cited evidence. "
        "Cover what "
        "supports each named cause, one cause that was ruled out and why, and what is uncertain. 'uncertainty' is one or two "
        "sentences with no digits. " + UNTRUSTED_PREAMBLE + " " + _JSON + "\n"
        '{{"claims": [{{"text": "...", "evidence_ids": ["E2"], "signal": null, "quote": null}}], "uncertainty": "..."}}'
    ),
    "followup_plan": (
        "An analyst asks a follow-up question about a finished investigation. You cannot change its verdict. Decide whether the "
        "evidence below already answers it; if not, name ONE id from MENU to look up (an evidence zoom or one check), or none if "
        "nothing could answer it. " + UNTRUSTED_PREAMBLE + " " + _JSON + "\n"
        '{{"lookup": "", "reason": "one short sentence"}}'
    ),
    "followup_answer": (
        "Answer the analyst's follow-up question from the evidence only. Code decided the verdict; never change it. "
        "Each claim cites "
        "evidence ids and writes numbers as {{placeholders}} of a cited evidence line, never as digits. If the evidence cannot "
        "answer, set abstain to true and say in 'settle' what evidence would settle it (no digits). "
        + UNTRUSTED_PREAMBLE
        + " "
        + _JSON
        + "\n"
        '{{"abstain": false, "claims": [{{"text": "...", "evidence_ids": ["E1"], "quote": null}}], "settle": ""}}'
    ),
    "repair": "Your previous answer could not be used ({error}). Reply again with one JSON object only, in the format asked.",
}

TEXT_QUERIES: dict[str, str] = {  # the code-written text search per cause (search_evidence_text, keyword-only)
    "ranking": "search results ranking order relevant wrong",
    "inventory": "out of stock unavailable inventory feed",
    "traffic_mix": "campaign traffic marketing visitors",
    "price_promo": "price promo code discount expired",
    "latency": "slow timeout latency loading",
    "delivery_fee": "delivery fee shipping cost checkout",
    "payment_failure": "payment declined card failed checkout",
}


@dataclass(frozen=True)
class AgentConfig:
    """The frozen surface of the agent. Defaults are design values (AGENT_DESIGN.md section 5), not tuned on any model."""

    version: str = VERSION
    mode: str = "full"  # full: planner, labeler, critic, reporter; planner_only: the model only picks the next check
    first_round: str = "checklist"  # checklist: the rule-based checks first (14 calls); core: funnel, change log, mix only
    planner_rule: str = "model_then_runbook"  # model choice, on failure the next unchecked critical check in runbook order
    catalog: str = "top2"  # menu shown by the unresolved top-2 causes, or all
    model_calls: int = 10  # hard cap: a step is one model call (Track B); never raised by a JSON file above 10
    tool_calls: int = 20
    planner_calls: int = 3
    calls_per_step: int = 2
    max_free_repeats: int = 2  # replies that only repeat checks: blocked, no planner step and no tool call used
    labeler_calls: int = 2  # one agreement pair (snippet order reversed) for one cause
    labeler_snippets: int = 3
    labeler_agreement: bool = True
    critic: bool = True
    critic_checks: int = 3  # tool calls a critic suspicion may add (one revision)
    reporter: bool = True
    reporter_max_claims: int = 6
    reserve_calls: int = 2  # model calls kept back for the critic and the reporter while planning
    complete_critical: bool = True  # code runs unchecked critical checks of the top-2 causes before the verdict
    docs_hint: bool = True  # one search_docs call whose titles go into the brief as hints (off in agent-no-rag)
    docs_hints_max: int = 3
    menu_max: int = 12
    evidence_text_chars: int = 160  # tool text shown per evidence line (the zoom shows all)
    stage_gate_min_drop_pct: float = 5.0  # a text finding counts only if its cause's home stage fell at least this much
    max_tokens: dict[str, int] = field(
        default_factory=lambda: {
            "planner": 300,
            "labeler": 300,
            "critic": 300,
            "reporter": 700,
            "followup_plan": 300,
            "followup_answer": 600,
        }
    )
    prompt_tokens: dict[str, int] = field(
        default_factory=lambda: {
            "planner": 3200,
            "labeler": 2200,
            "critic": 2600,
            "reporter": 4200,
            "followup_plan": 2600,
            "followup_answer": 3600,
        }
    )
    prompts: dict[str, str] = field(default_factory=lambda: dict(PROMPTS))
    text_queries: dict[str, str] = field(default_factory=lambda: dict(TEXT_QUERIES))
    # ---- v2 (AGENT_V2_PROTOCOL.md), every one off by default. A field at its default is left out of `to_dict`, so a v1 config
    # (the defaults, `dev-final-v1`) hashes and writes exactly as before these fields existed.
    text_mode: str = "leader"  # leader: v1 (text for the first gated cause only); candidates: rca.agent.text_v2
    text_candidates: int = 3  # candidates mode: how many gated causes (in rank order) get a text search and a label
    critic_first: bool = False  # the critic runs before the text step and its suspect joins the text candidates
    custom_query: bool = False  # the planner is offered text:custom (its own words); the snippets join the labeling pool
    prompts_v2: dict[str, str] = field(default_factory=dict)  # v2 node prompts (labeler_multi); empty in v1
    lenient_ids: bool = False  # a planner id copied with its menu text ("price:beauty: price_promo_history") is cut at ": "

    def to_dict(self) -> dict[str, Any]:
        out = asdict(self)
        for name, default in V2_DEFAULTS.items():
            if out[name] == default:
                del out[name]
        return out

    def system(self, node: str) -> str:
        return self.prompts[node].format(per_step=self.calls_per_step, max_claims=self.reporter_max_claims)


V2_DEFAULTS: dict[str, Any] = {
    "text_mode": "leader",
    "text_candidates": 3,
    "critic_first": False,
    "custom_query": False,
    "prompts_v2": {},
    "lenient_ids": False,
}
V2_PROMPT_KEYS = ("labeler_multi",)


def _check(cfg: AgentConfig) -> AgentConfig:
    if set(cfg.prompts_v2) - set(V2_PROMPT_KEYS):
        raise ValueError("agent config: prompts_v2 holds only " + ", ".join(V2_PROMPT_KEYS))
    if cfg.text_mode == "candidates" and not cfg.prompts_v2.get("labeler_multi"):
        raise ValueError("agent config: text_mode candidates needs prompts_v2.labeler_multi (the prompt is part of the config)")
    if not 1 <= cfg.text_candidates <= 4:
        raise ValueError("agent config: text_candidates must be between 1 and 4")
    for name, allowed in CHOICES.items():
        if getattr(cfg, name) not in allowed:
            raise ValueError(f"agent config: {name} must be one of {', '.join(allowed)}")
    if not 1 <= cfg.model_calls <= 10:
        raise ValueError("agent config: model_calls must be between 1 and 10 (Track B: at most 10 steps)")
    if not 1 <= cfg.tool_calls <= 20:
        raise ValueError("agent config: tool_calls must be between 1 and 20")
    for name in ("max_tokens", "prompt_tokens"):
        table = getattr(cfg, name)
        if set(table) != set(NODES):
            raise ValueError(f"agent config: {name} needs exactly the nodes {', '.join(NODES)}")
    if not all(128 <= value <= 1024 for value in cfg.max_tokens.values()):
        raise ValueError("agent config: max_tokens must be between 128 and 1024")
    if set(cfg.prompts) != set(PROMPTS):
        raise ValueError("agent config: prompts needs exactly the keys " + ", ".join(PROMPTS))
    for node in NODES:
        cfg.system(node)  # a broken template fails here, not in the middle of an investigation
    return cfg


def from_dict(data: dict[str, Any], base: AgentConfig | None = None) -> AgentConfig:
    base = base or AgentConfig()
    known = {f.name for f in fields(AgentConfig)}
    unknown = sorted(set(data) - known)
    if unknown:
        raise ValueError(f"agent config: unknown key(s) {', '.join(unknown)}")
    changes: dict[str, Any] = {}
    for key, value in data.items():
        current = getattr(base, key)
        if isinstance(current, dict):
            if not isinstance(value, dict):
                raise ValueError(f"agent config: {key} must be an object")
            extra = sorted(set(value) - set(current) - (set(V2_PROMPT_KEYS) if key == "prompts_v2" else set()))
            if extra:
                raise ValueError(f"agent config: unknown {key} key(s) {', '.join(extra)}")
            changes[key] = {**current, **value}
        else:
            if type(value) is not type(current) and not (isinstance(current, float) and isinstance(value, int)):
                raise ValueError(f"agent config: {key} must be {type(current).__name__}")
            changes[key] = type(current)(value)
    return _check(replace(base, **changes))


def load_config(path: Path | None = None, environ: dict[str, str] | None = None) -> AgentConfig:
    """The defaults, overridden by the JSON file given here or named by RCA_AGENT_CONFIG."""
    env = os.environ if environ is None else environ
    chosen = path or (Path(env[CONFIG_ENV]) if env.get(CONFIG_ENV) else None)
    if chosen is None:
        return _check(AgentConfig())
    data = json.loads(Path(chosen).read_text(encoding="utf-8"))
    if "system" in data and isinstance(data.get("prompts"), dict) and "version" not in data:
        data = data["prompts"]  # the frozen file of tools/make_baseline_config.py holds the agent config under "prompts"
    return from_dict(data)


def canonical(cfg: AgentConfig) -> str:
    return json.dumps(cfg.to_dict(), sort_keys=True, separators=(",", ":"))


def config_hash(cfg: AgentConfig) -> str:
    """The convention of `rca.harness.guards.config_hash`, so the frozen file and the running config hash the same."""
    return hashlib.sha256(canonical(cfg).encode()).hexdigest()


def write_config(cfg: AgentConfig, path: Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(cfg.to_dict(), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


def without_rag(cfg: AgentConfig) -> AgentConfig:
    """Agent without retrieval: the same config with document search off (the tool is also off the whitelist)."""
    return replace(cfg, docs_hint=False)
