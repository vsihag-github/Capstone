"""Names and limits that code must share (plan chapter 2, decision A1). Import from here; never retype them."""

from dataclasses import dataclass
from typing import Final

# --------------------------------------------------------------------------- causes (7)
CAUSES: Final = ("ranking", "inventory", "traffic_mix", "price_promo", "latency", "delivery_fee", "payment_failure")

# --------------------------------------------------------------------------- slices, cells, monitors (14)
QUERY_TYPES: Final = ("head", "torso", "tail")
CATEGORIES: Final = ("home", "beauty", "apparel", "toys", "electronics")
DEVICES: Final = ("web", "ios", "android")
SLICE_DIMENSIONS: Final = {"query": QUERY_TYPES, "category": CATEGORIES, "device": DEVICES}
# a cell is one query type, one category and one device
N_CELLS: Final = len(QUERY_TYPES) * len(CATEGORIES) * len(DEVICES)

STAGE_MONITORS: Final = ("stage:checkout_start", "stage:checkout_completion")  # whole shop only
MONITORS: Final = (
    ("all",)
    + tuple(f"device:{v}" for v in DEVICES)
    + tuple(f"category:{v}" for v in CATEGORIES)
    + tuple(f"query:{v}" for v in QUERY_TYPES)
    + STAGE_MONITORS
)

# --------------------------------------------------------------------------- funnel stages (A1: four, in funnel order)
STAGES: Final = ("click", "add_to_cart", "checkout_start", "checkout_completion")

# --------------------------------------------------------------------------- evidence, confidence, outcomes
EVIDENCE_LABELS: Final = ("supports", "contradicts", "neutral", "unavailable")
UNAVAILABLE_REASONS: Final = (
    "no_data_in_window",
    "insufficient_data",
    "data_inconsistency",
    "tool_error",
    "not_run",
    "skipped_by_routing",  # A1: unnecessary, not missing; outcome rule C does not count it
)
CONFIDENCE_LEVELS: Final = ("High", "Medium", "Low")

OUTCOME_NO_CONFIRMED_DROP: Final = "No confirmed drop"
OUTCOME_CAUSE_UNKNOWN: Final = "Inconclusive: cause unknown"
OUTCOME_EVIDENCE_MISSING: Final = "Inconclusive: evidence missing or conflicting"
OUTCOME_NOT_YET_CONFIRMABLE: Final = "Inconclusive: not yet confirmable"
OUTCOME_MULTI_CAUSE: Final = "Multi-cause"
OUTCOME_LABELS: Final = (
    OUTCOME_NO_CONFIRMED_DROP,
    OUTCOME_CAUSE_UNKNOWN,
    OUTCOME_EVIDENCE_MISSING,
    OUTCOME_NOT_YET_CONFIRMABLE,
    OUTCOME_MULTI_CAUSE,
)  # a single-cause outcome is the cause id itself
INCOMPLETE_FLAG: Final = "incomplete"  # a separate flag that can sit on any outcome

# --------------------------------------------------------------------------- tools (13, all read-only)
TOOLS: Final = (
    "kpi_timeseries",
    "funnel_compare",
    "segment_breakdown",
    "mix_vs_rate",
    "change_log",
    "config_diff",
    "price_promo_history",
    "inventory_stats",
    "latency_stats",
    "replay_queries",
    "search_docs",
    "checkout_diagnostics",
    "search_evidence_text",
)


# --------------------------------------------------------------------------- remediation actions (6, demo shop only)
@dataclass(frozen=True)
class ActionSpec:
    id: str
    what: str
    cause: str
    undo: str
    risk: str


ACTIONS: Final = (
    ActionSpec(
        "ranker_config_rollback",
        "Roll the ranker config back to the previous version",
        "ranking",
        "Re-apply the current version",
        "Medium",
    ),
    ActionSpec(
        "service_deploy_rollback", "Roll back the most recent search-service deployment", "latency", "Re-deploy it", "Medium"
    ),
    ActionSpec(
        "price_promo_restore",
        "Restore the previous price list or promotion schedule, including the end date of an expired promo code",
        "price_promo",
        "Re-apply the change",
        "Medium to high",
    ),
    ActionSpec(
        "inventory_feed_resync", "Re-run the inventory feed sync for the affected categories", "inventory", "Not needed", "Low"
    ),
    ActionSpec(
        "delivery_threshold_restore",
        "Set the free-delivery threshold and fee back to the previous policy",
        "delivery_fee",
        "Re-apply the current policy",
        "Medium",
    ),
    ActionSpec(
        "payment_route_switch",
        "Send payment traffic to the backup route",
        "payment_failure",
        "Switch back to the primary route",
        "Medium to high",
    ),
)
ACTION_IDS: Final = tuple(a.id for a in ACTIONS)
ACTION_FOR_CAUSE: Final = {a.cause: a.id for a in ACTIONS}  # traffic_mix has none: it produces no plan

# --------------------------------------------------------------------------- the two processes
WORLD_PORT_DEFAULT: Final = 8100
INVESTIGATOR_PORT_DEFAULT: Final = 8200
LLM_ENV_VARS: Final = ("LLM_API_KEY", "LLM_BASE_URL")  # required for explanations; LLM_MODEL has a default
DEFAULT_LLM_MODEL: Final = "Qwen/Qwen3-8B"
FOOTER_TEXT: Final = "Synthetic data, demo shop"  # on every page (decision D12)
INJECTION_SETTLE_MINUTES: Final = 5  # after a reset the detector needs this long before the next fault may be injected


# --------------------------------------------------------------------------- limits (plan chapter 2)
@dataclass(frozen=True)
class Limits:
    # time
    bucket_minutes: int = 5
    session_window_minutes: int = 5
    history_days: int = 7
    data_gap_suppress_share: float = 0.20  # a monitor missing more of the last hour than this is suppressed
    report_form_hours: int = 24
    # incidents
    merge_window_minutes: int = 15
    close_after_quiet_minutes: int = 5
    related_within_hours: int = 2
    # one investigation
    llm_calls: int = 12  # retries count
    tool_calls: int = 20
    work_budget_seconds: int = 300  # the "waiting for data to settle" step is not counted
    hard_stop_seconds: int = 600
    # one model call
    model_timeout_seconds: int = 90
    model_retries: int = 1
    model_429_wait_seconds: int = 60
    bad_output_retries: int = 2
    # one tool call (step 5)
    tool_timeout_seconds: int = 10  # SQLite is fast, so a timeout means something is wrong
    tool_retries: int = 1
    # retrieval
    retrieval_max_tokens: int = 2000
    retrieval_expanded: int = 3
    # plan revisions
    plan_revision_rounds: int = 3
    feedback_max_chars: int = 1000
    approver_name_min: int = 2
    approver_name_max: int = 60
    # follow-up questions (A1): not counted in llm_calls or tool_calls
    followup_max_chars: int = 300
    followup_per_incident: int = 10
    followup_llm_calls: int = 3
    followup_tool_calls: int = 4
    followup_output_tokens: int = 700
    # text evidence (A1)
    text_window_minutes: int = 60  # the artifact is dated within this long before onset
    text_aligned_minutes: int = 30
    text_only_cap: str = "Medium"


LIMITS: Final = Limits()


@dataclass(frozen=True)
class ToolLimits:
    """What plan chapter 15 fixes about the size of a tool's answer."""

    summary_chars: int = 200
    significant_digits: int = 4
    change_note_chars: int = 160
    text_snippets: int = 5
    text_snippet_chars: int = 300
    text_query_chars: int = 120
    error_lines: int = 5
    log_line_chars: int = 200
    replay_side_by_side: int = 3
    replay_good_label: int = 2  # a result with this relevance label or more is "good"
    docs_expanded: int = 3


TOOL_LIMITS: Final = ToolLimits()


@dataclass(frozen=True)
class ModelFacts:
    """Measured facts about the provided endpoint (decision D4, Appendix B)."""

    context_tokens: int = 8192  # prompt plus output together
    max_output_tokens: int = 1024  # the endpoint rejects more
    planned_output_tokens: int = 700
    max_prompt_tokens: int = 6000
    requests_per_minute: int = 60
    temperature: float = 0.0


MODEL: Final = ModelFacts()


# --------------------------------------------------------------------------- identifiers
def incident_id(n: int) -> str:
    return f"INC-{n:04d}"


def investigation_id(n: int) -> str:
    return f"INV-{n:04d}"


def evidence_id(investigation: int, k: int) -> str:
    return f"ev-{investigation_id(investigation)}-{k}"


def plan_id(incident: int, version: int) -> str:
    return f"PLAN-{incident_id(incident)}-v{version}"


def artifact_id(n: int) -> str:
    return f"art-{n:05d}"


def followup_id(incident: int, k: int) -> str:
    return f"FQ-{incident_id(incident)}-{k}"
