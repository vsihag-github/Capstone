"""Build similar-incident queries from observed structured facts, not a model's prose.

similar_incident_query(categories=['clothing'], devices=['mobile'],
    footprint={'click share': 'down 31%', 'add-to-cart per click': 'flat'},
    time='2026-10-01T12:00:00')
"""

from collections.abc import Mapping, Sequence
from datetime import datetime


def similar_incident_query(
    *,
    categories: Sequence[str] = (),
    devices: Sequence[str] = (),
    query_types: Sequence[str] = (),
    footprint: Mapping[str, str | int | float] | None = None,
    time: str | datetime | None = None,
) -> str:
    """Stable, bounded symptom query; do not include a suspected cause or answer."""
    parts = ["incident symptoms"]
    for label, values in (("categories", categories), ("devices", devices), ("query types", query_types)):
        if values:
            parts.append(f"{label}: {', '.join(sorted(str(item) for item in values))}")
    if footprint:
        parts.extend(f"{key}: {footprint[key]}" for key in sorted(footprint))
    if time is not None:
        parts.append(f"time: {time.isoformat() if isinstance(time, datetime) else time}")
    return "; ".join(parts)[:1000]
