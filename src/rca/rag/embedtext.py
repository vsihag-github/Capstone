"""Slice-free text for embedding incident records.

A past incident's slice (category, device, query type) is stored as structured metadata. If it also sits in the embedded
text, a query naming another slice is pulled toward records on that slice rather than records with the same symptom.
So the text we embed (and index for keyword search) has the slice words removed; the text shown to the agent does not.

Removal is by closed vocabulary: the spec's slice values plus the record's own metadata values. Whole words only,
case-insensitive. A run of slice words joined by light connectors ("apparel on ios for tail") goes together with one
governing preposition, so "investigation in apparel" becomes "investigation" instead of "investigation in".
"""

import re
from collections.abc import Iterable

from rca.core.spec import Spec, get_spec

NEUTRAL_VALUES = {"", "all", "none"}  # metadata placeholders meaning "no restriction"; never strip these English words
GOVERNING = r"(?:in|on|for|within|across|from)"
CONNECTORS = r"(?:,|/|\band\b|\bon\b|\bfor\b|\bin\b)"
SLICE_FIELDS = ("categories", "devices", "query_types")


def slice_vocabulary(spec: Spec | None = None) -> frozenset[str]:
    """Every category, device and query type the shop can have, from the spec."""
    mix = (spec or get_spec()).shop.mix
    return frozenset(value.lower() for values in (mix.category, mix.device, mix.query) for value in values)


def _words(values: Iterable[str]) -> list[str]:
    return sorted({value.lower() for value in values if value and value.lower() not in NEUTRAL_VALUES}, key=len, reverse=True)


def strip_slices(text: str, values: Iterable[str]) -> str:
    """Remove slice words (and the connectors and one preposition around them); collapse the whitespace left behind."""
    words = _words(values)
    if not words:
        return text
    word = rf"\b(?:{'|'.join(re.escape(item) for item in words)})\b"
    run = re.compile(rf"(?:\b{GOVERNING}\s+)?{word}(?:\s*{CONNECTORS}\s*{word})*", re.IGNORECASE)
    cleaned = run.sub(" ", text)
    cleaned = re.sub(r"[ \t]+", " ", cleaned)
    cleaned = re.sub(r" +([.,;:!?])", r"\1", cleaned)
    return "\n".join(line.strip() for line in cleaned.split("\n")).strip()


def incident_embedding_text(metadata: dict, summary: str, vocabulary: frozenset[str] | None = None) -> str:
    """Title and Summary without slice words, then the cause labels; this is what gets embedded and keyword-indexed."""
    own = [value for field in SLICE_FIELDS for value in metadata.get(field, [])]
    scope = [*(vocabulary if vocabulary is not None else slice_vocabulary()), *own]
    causes = " ".join(metadata.get("causes", []))
    return f"{strip_slices(metadata['title'], scope)}\n{strip_slices(summary, scope)}\n{causes}".strip()
