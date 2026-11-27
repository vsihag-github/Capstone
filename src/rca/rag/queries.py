"""Build the similar-incident query from the funnel stages that fell, never from the slice, the time or a suspected cause.

Past incidents are embedded without their slice and the search already filters by date, so naming the slice, the date or the
size of the drop only adds noise: measured on the corpus, each of them lowered how often the top results shared the
incident's cause.

    similar_incident_query(["checkout_completion"])  ->  'incident symptoms; stage: checkout_completion'
"""

from collections.abc import Sequence


def similar_incident_query(stages: Sequence[str]) -> str:
    """Stable, bounded symptom query; the stage names are the only observed fact it carries."""
    parts = ["incident symptoms"]
    if stages:
        parts.append(f"stage: {', '.join(sorted(stages))}")
    return "; ".join(parts)[:1000]
