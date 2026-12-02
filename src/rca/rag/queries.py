"""Build the similar-incident query from ranked causes, their stages and mechanisms – not a hardcoded string.

Baseline queries are deterministic: they combine each ranked cause's mechanism and home stages from the spec. An LLM may
add up to two extra queries per cause, validated the same way as in the remediation path (no figures, no slice vocabulary,
no other-cause names). A failed or empty model step leaves the baseline untouched.

    incident_baseline_queries(spec, ["ranking_regression"])
    ->  ['ranking regression; stage: click_share; ranking configuration change',
         'incident symptoms; stage: click_share']
"""

import json
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from enum import StrEnum

from rca.tools.text import MAX_QUERY_CHARS

MIN_QUERY_CHARS = 12
MAX_EXTRA_PER_CAUSE = 2


class QuerySource(StrEnum):
    """Who wrote a search query. Recorded with every query, so the console and the audit trail never have to guess."""

    ORIGINAL = "original"  # built by code from the spec: stable, needs no model
    LLM = "llm"  # suggested by the model; kept only after code validated it


@dataclass(frozen=True)
class SearchQuery:
    text: str
    source: QuerySource

    def as_dict(self) -> dict[str, str]:
        return {"text": self.text, "source": self.source.value}


def label_queries(original: Iterable[str], llm: Iterable[str]) -> list[SearchQuery]:
    """Original queries first, then the model's. A text that appears twice keeps its first (original) label."""
    labelled: dict[str, SearchQuery] = {}
    for source, texts in ((QuerySource.ORIGINAL, original), (QuerySource.LLM, llm)):
        for text in texts:
            labelled.setdefault(text.lower(), SearchQuery(text, source))
    return list(labelled.values())

SYSTEM = (
    "For each confirmed incident cause, write one or two short search queries that would find past incidents with similar "
    "symptoms. Describe the mechanism and the affected funnel stage in plain words, for example: 'ranker configuration "
    "change causing lower click share'. Never include numbers, percentages, times, devices, product categories, query "
    'types, other causes or other actions. Return JSON only: {"queries": {"<cause id>": ["..."]}}.'
)


def _fit(text: str) -> str:
    """At most MAX_QUERY_CHARS, cut at a word boundary."""
    text = " ".join(text.split())
    return text if len(text) <= MAX_QUERY_CHARS else text[:MAX_QUERY_CHARS].rsplit(" ", 1)[0]


# ---------------------------------------------------------------------------
# Legacy function kept for backward compatibility (evaluate.py, tests)
# ---------------------------------------------------------------------------

def similar_incident_query(stages: Sequence[str]) -> str:
    """Stable, bounded symptom query; the stage names are the only observed fact it carries."""
    parts = ["incident symptoms"]
    if stages:
        parts.append(f"stage: {', '.join(sorted(stages))}")
    return "; ".join(parts)[:1000]


# ---------------------------------------------------------------------------
# Hybrid query generation: baseline (from metrics/spec) + LLM extra queries
# ---------------------------------------------------------------------------

def incident_baseline_queries(spec, causes: Sequence[str]) -> list[str]:
    """Deterministic queries built from each ranked cause's mechanism and home stages in the spec.

    Always produces at least one query. When *causes* is empty, falls back to the legacy
    ``similar_incident_query`` with no stages so the caller always has something to search.
    """
    if not causes:
        return [similar_incident_query([])]

    queries: list[str] = []
    all_stages: set[str] = set()

    for cause_id in causes:
        entry = spec.causes.cause.get(cause_id)
        if entry is None:
            continue
        mechanism_short = entry.mechanism.split(";")[0].strip()
        stages = entry.home_stages or []
        all_stages.update(stages)

        # Query 1: mechanism + stages
        stage_part = f"stage: {', '.join(sorted(stages))}" if stages else ""
        name = cause_id.replace("_", " ")
        q = f"{name}; {stage_part}; {mechanism_short}" if stage_part else f"{name}; {mechanism_short}"
        queries.append(_fit(q))

    # One broad query with all affected stages (like the old similar_incident_query but with actual stages)
    queries.append(similar_incident_query(sorted(all_stages)))

    # Deduplicate while preserving order
    seen: set[str] = set()
    unique: list[str] = []
    for q in queries:
        lower = q.lower()
        if lower not in seen:
            seen.add(lower)
            unique.append(q)

    return unique or [similar_incident_query([])]


def _forbidden_terms(spec, cause: str) -> re.Pattern:
    """Slice words, and the names/actions of every cause except this one."""
    from rca.corpus.rules import cause_label
    from rca.rag.embedtext import slice_vocabulary

    others = [other for other in spec.causes.cause if other != cause]
    terms = set(slice_vocabulary(spec))
    for other in others:
        terms |= {other, other.replace("_", " "), cause_label(spec, other).lower()}
        if action := spec.causes.cause[other].action:
            terms |= {action, action.replace("_", " ")}
    own = {cause, cause.replace("_", " ")}
    if spec.causes.cause[cause].action:
        own |= {spec.causes.cause[cause].action, spec.causes.cause[cause].action.replace("_", " ")}
    terms -= own
    return re.compile(
        r"\b(?:" + "|".join(re.escape(term) for term in sorted(terms, key=len, reverse=True)) + r")\b", re.IGNORECASE
    )


def _valid_incident_queries(spec, cause: str, candidates: tuple[str, ...], taken: set[str]) -> list[str]:
    """Bounded, figure-free, slice-free queries that name no other cause and repeat nothing already searched."""
    forbidden, kept = _forbidden_terms(spec, cause), []
    for raw in candidates:
        query = " ".join(str(raw).split())
        seen = taken | {item.lower() for item in kept}
        ok = MIN_QUERY_CHARS <= len(query) <= MAX_QUERY_CHARS and not re.search(r"\d", query) and not forbidden.search(query)
        if ok and query.lower() not in seen:
            kept.append(query)
    return kept[:MAX_EXTRA_PER_CAUSE]


async def incident_extra_queries(
    spec, causes: list[str], gateway, investigation_id: str, budget,
) -> dict[str, list[str]]:
    """Model-suggested queries per cause that passed validation; empty when the model is unavailable or answers badly."""
    from pydantic import BaseModel, ConfigDict, Field

    from rca.corpus.rules import cause_label
    from rca.llm.gateway import ModelOutputInvalid, ModelUnavailable

    class ExtraQueries(BaseModel):
        model_config = ConfigDict(extra="forbid", frozen=True)
        queries: dict[str, tuple[str, ...]] = Field(default_factory=dict)

    packet = {
        "causes": [
            {
                "cause": cause,
                "name": cause_label(spec, cause),
                "mechanism": spec.causes.cause[cause].mechanism,
                "home_stages": spec.causes.cause[cause].home_stages,
            }
            for cause in causes
            if cause in spec.causes.cause
        ]
    }
    if not packet["causes"]:
        return {}
    try:
        answer = await gateway.chat_json(
            SYSTEM, json.dumps(packet), "incident_queries", investigation_id, budget, ExtraQueries
        )
    except (ModelUnavailable, ModelOutputInvalid):
        return {}
    if not isinstance(answer, ExtraQueries):
        return {}
    return {
        cause: _valid_incident_queries(
            spec, cause, answer.queries.get(cause, ()), {q.lower() for q in incident_baseline_queries(spec, [cause])}
        )
        for cause in causes
    }
