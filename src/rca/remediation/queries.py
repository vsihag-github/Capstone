"""Search queries for the post-report remediation lookup.

Baseline queries are built by code from the validated cause, its catalog action and its mechanism: a stable, slice-free
starting point that does not depend on a model. A model may add up to two more per cause to improve recall; code keeps only
those that describe the mechanism and the fix in plain words (no figures, no slice, no other cause or action). A failed or
empty model step leaves the baseline untouched, so it can only add queries, never replace them.
"""

import json
import re

from pydantic import BaseModel, ConfigDict, Field

from rca.core.spec import Spec
from rca.corpus.rules import cause_label
from rca.llm.gateway import CallBudget, Gateway, ModelOutputInvalid, ModelUnavailable
from rca.rag.embedtext import slice_vocabulary
from rca.tools.text import MAX_QUERY_CHARS

MIN_QUERY_CHARS = 12
MAX_EXTRA_PER_CAUSE = 2
SYSTEM = (
    "For each confirmed incident cause, write one or two short search queries that would find runbooks and past incidents "
    "describing how to fix it. Describe the mechanism and the fix in plain words, for example: 'ranker configuration change "
    "followed by lower click share; roll back and verify recovery'. Never include numbers, percentages, times, devices, "
    'product categories, query types, other causes or other actions. Return JSON only: {"queries": {"<cause id>": ["..."]}}.'
)


class ExtraQueries(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    queries: dict[str, tuple[str, ...]] = Field(default_factory=dict)  # cause id -> queries


def _fit(text: str) -> str:
    """At most MAX_QUERY_CHARS, cut at a word boundary."""
    text = " ".join(text.split())
    return text if len(text) <= MAX_QUERY_CHARS else text[:MAX_QUERY_CHARS].rsplit(" ", 1)[0]


def baseline_queries(spec: Spec, cause: str) -> list[str]:
    """Two deterministic queries: the cause with its action, and the mechanism with the action."""
    entry = spec.causes.cause[cause]
    what = spec.actions.action[entry.action].what
    return [_fit(f"{cause} {what} remediation recovery"), _fit(f"{entry.mechanism.split(';')[0]}; {what}")]


def _forbidden(spec: Spec, cause: str) -> re.Pattern:
    """Slice words, and the names and actions of every cause but this one: a query naming them is a different diagnosis."""
    others = [other for other in spec.causes.cause if other != cause]
    terms = set(slice_vocabulary(spec))
    for other in others:
        terms |= {other, other.replace("_", " "), cause_label(spec, other).lower()}
        if action := spec.causes.cause[other].action:
            terms |= {action, action.replace("_", " ")}
    own = {cause, cause.replace("_", " "), spec.causes.cause[cause].action, spec.causes.cause[cause].action.replace("_", " ")}
    terms -= own  # this cause's own words stay allowed
    return re.compile(
        r"\b(?:" + "|".join(re.escape(term) for term in sorted(terms, key=len, reverse=True)) + r")\b", re.IGNORECASE
    )


def valid_queries(spec: Spec, cause: str, candidates: tuple[str, ...], taken: set[str]) -> list[str]:
    """Bounded, figure-free, slice-free queries that name no other cause or action and repeat nothing already searched."""
    forbidden, kept = _forbidden(spec, cause), []
    for raw in candidates:
        query = " ".join(str(raw).split())
        seen = taken | {item.lower() for item in kept}
        ok = MIN_QUERY_CHARS <= len(query) <= MAX_QUERY_CHARS and not re.search(r"\d", query) and not forbidden.search(query)
        if ok and query.lower() not in seen:
            kept.append(query)
    return kept[:MAX_EXTRA_PER_CAUSE]


async def extra_queries(
    report: dict, spec: Spec, causes: list[str], gateway: Gateway, investigation_id: str, budget: CallBudget
) -> dict[str, list[str]]:
    """Model-suggested queries per cause that passed validation; empty when the model is unavailable or answers badly."""
    levels = {item.get("cause"): item.get("level") for item in report.get("causes", [])}
    packet = {
        "causes": [
            {
                "cause": cause,
                "name": cause_label(spec, cause),
                "mechanism": spec.causes.cause[cause].mechanism,
                "action": spec.causes.cause[cause].action,
                "action_does": spec.actions.action[spec.causes.cause[cause].action].what,
                "confidence": levels.get(cause),
            }
            for cause in causes
        ]
    }
    try:
        answer = await gateway.chat_json(
            SYSTEM, json.dumps(packet), "remediation_queries", investigation_id, budget, ExtraQueries
        )
    except (ModelUnavailable, ModelOutputInvalid):
        return {}
    if not isinstance(answer, ExtraQueries):
        return {}
    return {
        cause: valid_queries(spec, cause, answer.queries.get(cause, ()), {q.lower() for q in baseline_queries(spec, cause)})
        for cause in causes
    }
