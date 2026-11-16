"""Fit evidence into a conservative prompt budget, without truncating mandatory instructions."""

from dataclasses import dataclass

from rca.rag.index import estimate_tokens


@dataclass(frozen=True)
class Part:
    text: str
    priority: int = 0  # larger means more important
    mandatory: bool = False


def fit_prompt(parts: list[Part], limit: int = 6000) -> tuple[str, bool]:
    if limit < 1:
        raise ValueError("prompt limit must be positive")
    texts = [part.text for part in parts]

    def size() -> int:
        return estimate_tokens("\n\n".join(texts))

    if size() <= limit:
        return "\n\n".join(texts), False
    for index in sorted(range(len(parts)), key=lambda i: parts[i].priority):
        if parts[index].mandatory:
            continue
        # Binary search the longest prefix that fits, including separators between parts.
        original = texts[index]
        low, high = 0, len(original)
        while low < high:
            middle = (low + high + 1) // 2
            texts[index] = original[:middle]
            if size() <= limit:
                low = middle
            else:
                high = middle - 1
        texts[index] = original[:low]
        if size() <= limit:
            break
    if size() > limit:
        raise ValueError("mandatory prompt parts exceed budget")
    return "\n\n".join(texts), True
