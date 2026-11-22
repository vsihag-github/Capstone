"""Reduce a tool `Evidence` to a short digest for the model, and give the full object back on request (`evidence(id)`).

The model has an 8,192-token window shared by prompt and answer, and a raw `Evidence` is 150-850 tokens (a constructed
set of 12 was 6,373). A digest is one line of at most `DIGEST_TOKENS` tokens (80 by default, counted with
`rca.llm.tokens.count_tokens`):

    E<n> tool status [provisional] [n=sessions] | name=value; name=value | what the tool said

`E<n>` is the evidence id without the investigation prefix (`<investigation>:E<n>` in the store): the prefix costs about 8
tokens a digest and the book that made the digest knows it; `EvidenceBook.evidence` takes either form.

Rules, in the order they are applied when the line does not fit:

1. the header and every number a claim template may quote (`REGISTRY[tool].provides`, which `rca spec-check` ties to
   `spec/tools.toml` `fields`) are never cut: they are the facts a report may cite, so they are kept verbatim, in the shape
   `format_number` gives, which is the one canonical spelling of a number (an integer-valued number has no `.0`);
2. a tool with a quotable text field (`artifact_kind`, `quote`: `search_evidence_text`) gets its top snippet, cut at a
   word, to the room
   that is left (a cut quote ends in `…`; it is still a verbatim prefix, and `evidence(id)` returns the whole snippet);
3. the tool's own one-line summary (or its reason when it gave no answer) is cut at a word to the room that is left;
4. other numbers are added only while they fit.

If rule 1 alone is over the limit, the digest is returned over the limit with `over_budget=True`, never with a number
dropped: the caller (and the fidelity test) sees it. Nothing here does arithmetic on a number; code computed them all in the tool.
"""

import json
from dataclasses import dataclass, field
from typing import Any

from rca.agent.store import InvestigationStore
from rca.llm.tokens import count_tokens
from rca.tools import REGISTRY, Evidence, Status

DIGEST_TOKENS = 80  # a target; tests/unit/test_digest.py measures it on every tool and reports the distribution
# Tools whose quotable numbers alone cost more than 80 tokens with the exact tokenizer (measured: see docs/review/streams/s4.md).
TOOL_BUDGET: dict[str, int] = {"funnel_compare": 110}  # 7 quotable numbers, 3 of them p-values: 101 tokens at most in the pool


def budget_for(tool: str) -> int:
    return TOOL_BUDGET.get(tool, DIGEST_TOKENS)


ELLIPSIS = "…"
TEXT_TOOLS = {"search_evidence_text"}  # tools whose claim quotes text from `data.snippets[0]`


def format_number(value: float) -> str:
    """The one spelling of a number in a digest (and the one a claim should be filled with): 100.0 is `100`, 12.5 is `12.5`."""
    value = float(value)
    return str(int(value)) if value == int(value) and abs(value) < 1e15 else repr(value)


@dataclass(frozen=True)
class Digest:
    evidence_id: str
    text: str
    tokens: int
    required: tuple[str, ...]  # the claim-quotable numbers this digest carries, by name
    over_budget: bool = False
    cut: tuple[str, ...] = ()  # what was shortened: "summary", "quote", "numbers"

    def __str__(self) -> str:
        return self.text


def required_numbers(evidence: Evidence) -> dict[str, float]:
    """The numbers of this evidence that a claim template of its tool may quote."""
    spec = REGISTRY.get(evidence.tool)
    names = spec.provides if spec else ()
    return {name: evidence.numbers[name] for name in names if name in evidence.numbers}


def _snippet(evidence: Evidence) -> dict[str, Any] | None:
    snippets = evidence.data.get("snippets") if evidence.tool in TEXT_TOOLS else None
    return snippets[0] if snippets else None


def _fit_words(text: str, room: int, prefix: str = "", suffix: str = "") -> tuple[str, bool]:
    """The longest word-prefix of `text` that, between prefix and suffix, costs at most `room` tokens (a cut ends in ELLIPSIS)."""
    words = text.split()
    if not words:
        return "", False
    if count_tokens(prefix + text + suffix) <= room:
        return text, False
    low, high = 0, len(words)
    while low < high:
        middle = (low + high + 1) // 2
        if count_tokens(prefix + " ".join(words[:middle]) + ELLIPSIS + suffix) <= room:
            low = middle
        else:
            high = middle - 1
    return (" ".join(words[:low]) + ELLIPSIS, True) if low else ("", True)


def short_id(evidence_id: str) -> str:
    return evidence_id.rsplit(":", 1)[-1]


def digest(evidence: Evidence, evidence_id: str, limit: int | None = None) -> Digest:
    limit = limit if limit is not None else budget_for(evidence.tool)
    head = f"{short_id(evidence_id)} {evidence.tool} {evidence.status.value}"
    if evidence.provisional:
        head += " provisional"
    if evidence.n_sessions is not None:
        head += f" n={evidence.n_sessions}"
    required = required_numbers(evidence)
    pairs = [f"{name}={format_number(value)}" for name, value in required.items()]
    base = head + (" | " + "; ".join(pairs) if pairs else "")
    cut: list[str] = []
    parts = [base]
    snippet = _snippet(evidence)
    if snippet is not None and evidence.status is Status.OK:
        room = limit - count_tokens(" | ".join(parts) + " | " + f'{snippet["kind"]} "" ')
        quote, was_cut = _fit_words(str(snippet["text"]), room)
        if quote:
            parts.append(f'{snippet["kind"]} "{quote}"')
        if was_cut:
            cut.append("quote")
    said = evidence.summary if evidence.status is Status.OK else (evidence.reason or evidence.summary)
    if snippet is None and said:
        room = limit - count_tokens(" | ".join(parts) + " | ")
        words, was_cut = _fit_words(said, room)
        if words:
            parts.append(words)
        if was_cut:
            cut.append("summary")
    text = " | ".join(parts)
    extra = ""
    for name, value in evidence.numbers.items():  # the rest, in the tool's order, while they fit
        if name in required:
            continue
        trial = f"{'; ' if extra else ' | '}{name}={format_number(value)}"
        if count_tokens(text + extra + trial) > limit:
            cut.append("numbers")
            break
        extra += trial
    text += extra
    tokens = count_tokens(text)
    return Digest(evidence_id, text, tokens, tuple(required), tokens > limit, tuple(dict.fromkeys(cut)))


# ---- the zoom
def evidence_id(investigation_id: str, number: int) -> str:
    return f"{investigation_id}:E{number}"


@dataclass
class EvidenceBook:
    """Evidence of one investigation: `add` stores a result and returns its digest; `evidence(id)` returns the full object.

    With a `store` the evidence is persisted (and survives a restart: ids are the store's `<investigation>:E<n>`); without one it
    is kept in memory, with the same ids, for the harness and tests."""

    investigation_id: str
    store: InvestigationStore | None = None
    limit: int | None = None  # None: the per-tool budget
    _memory: dict[str, Evidence] = field(default_factory=dict)

    def add(self, evidence: Evidence, label: str | None = None) -> Digest:
        if self.store is not None:
            new_id = self.store.add_evidence(self.investigation_id, evidence, label)
        else:
            new_id = evidence_id(self.investigation_id, len(self._memory) + 1)
        self._memory[new_id] = evidence
        return digest(evidence, new_id, self.limit)

    def evidence(self, new_id: str) -> Evidence:
        """The zoom: the whole `Evidence` behind a digest. Unknown id (or one of another investigation) is a KeyError."""
        if ":" not in new_id:
            new_id = f"{self.investigation_id}:{new_id}"
        if new_id in self._memory:
            return self._memory[new_id]
        if self.store is not None:
            for row in self.store.evidence_for(self.investigation_id):
                if row["id"] == new_id:
                    return Evidence.model_validate_json(row["record"])
        raise KeyError(f"no evidence {new_id!r} in investigation {self.investigation_id!r}")

    def zoom(self, new_id: str) -> str:
        """`evidence(id)` as JSON text for a prompt or a screen."""
        return json.dumps(self.evidence(new_id).model_dump(mode="json"), sort_keys=True)
