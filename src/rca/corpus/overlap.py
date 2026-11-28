"""The corpus checker's near-duplicate test, shared so the generator can avoid what the checker would reject.

Two records are too similar when more than 60% of the five-word sequences of either one also occur in the other.
"""

import re
from collections import Counter

LIMIT = 0.60
_WORDS = re.compile(r"[a-z]+")


def shingles(body: str) -> set[tuple[str, ...]]:
    words = _WORDS.findall(body.lower())
    return {tuple(words[i : i + 5]) for i in range(len(words) - 4)}


def too_similar(grams: set, other: set) -> bool:
    common = len(grams & other)
    return bool(grams and other) and max(common / len(grams), common / len(other)) > LIMIT


class SimilarityIndex:
    """Remembers accepted records so a new one can be tested against only the records it shares a phrase with."""

    def __init__(self) -> None:
        self._by_gram: dict[tuple[str, ...], list[str]] = {}
        self._shingles: dict[str, set] = {}

    def collides(self, grams: set) -> str | None:
        shared = Counter(other for gram in grams for other in self._by_gram.get(gram, ()))
        for other, count in shared.items():
            if max(count / len(grams), count / len(self._shingles[other])) > LIMIT:
                return other
        return None

    def add(self, name: str, grams: set) -> None:
        self._shingles[name] = grams
        for gram in grams:
            self._by_gram.setdefault(gram, []).append(name)
