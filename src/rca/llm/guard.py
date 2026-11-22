"""Pre-flight guard: a request is never sent when its prompt plus `max_tokens` would exceed the endpoint's 8,192-token window.

The count is exact (`rca.llm.tokens.request_tokens` equals the server's `prompt_tokens`; fallback over-counts). Before a request
the guard checks `prompt + max_tokens + MARGIN <= CONTEXT_TOKENS` and, if it does not hold, walks a ladder, logging every rung:

    1. `trim_parts`: shorten the non-mandatory parts, lowest priority first, each to the longest prefix that fits
       (`rca.llm.prompt.fit_prompt`), keeping the requested `max_tokens`;
    2. `shrink_max_tokens`: when the system text and the mandatory parts alone leave less than `max_tokens` room, ask for fewer
       output tokens (never fewer than `MIN_OUTPUT_TOKENS`, never more than requested), and trim again to what is left;
    3. `reject`: raise `PromptTooLarge`; nothing is sent.

The user text is either a string (one mandatory block: it can be neither trimmed nor reordered) or a list of `Part`s, joined by a
blank line, of which the mandatory ones and the system text are never changed. A trimmed part is a prefix of the original.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from rca.core.constants import MODEL
from rca.llm.prompt import Part, fit_prompt
from rca.llm.tokens import CHAT_OVERHEAD, count_tokens, request_tokens

CONTEXT_TOKENS = MODEL.context_tokens  # 8,192: prompt plus output
MARGIN_TOKENS = (
    16  # headroom for what the count cannot see (a special token in the text); the exact count matched the server on 8 prompts
)
MIN_OUTPUT_TOKENS = 128  # below this a JSON answer is not worth asking for
JOIN = "\n\n"


class PromptTooLarge(Exception):
    """The request cannot fit the window even with every optional part dropped and the shortest allowed answer. Nothing was sent.
    The text states sizes only (never prompt content); `rung` is the logged reject step."""

    def __init__(self, message: str, rung: "Rung"):
        super().__init__(message)
        self.rung = rung


@dataclass(frozen=True)
class Rung:
    step: str  # "trim_parts" | "shrink_max_tokens" | "reject"
    before: int  # request tokens (prompt only) before the step
    after: int  # request tokens after the step
    detail: str = ""

    def as_dict(self) -> dict:
        return {"step": self.step, "before": self.before, "after": self.after, "detail": self.detail}


@dataclass(frozen=True)
class Prepared:
    system: str
    user: str
    max_tokens: int
    prompt_tokens: int
    rungs: tuple[Rung, ...] = ()


def user_text(user: "str | Sequence[Part]") -> str:
    return user if isinstance(user, str) else JOIN.join(part.text for part in user)


def _parts(user: "str | Sequence[Part]") -> list[Part]:
    return [Part(user, mandatory=True)] if isinstance(user, str) else list(user)


def prepare(system: str, user: "str | Sequence[Part]", max_tokens: int, *, context: int = CONTEXT_TOKENS) -> Prepared:
    """The request to send: unchanged if it fits, else trimmed down the ladder, else `PromptTooLarge`."""
    parts = _parts(user)
    first = request_tokens(system, user_text(parts))
    room = context - MARGIN_TOKENS
    if first + max_tokens <= room:
        return Prepared(system, user_text(parts), max_tokens, first)
    system_tokens = count_tokens(system)
    floor = _mandatory_only(system, parts)  # request tokens with every optional part emptied
    wanted = min(MIN_OUTPUT_TOKENS, max_tokens)
    if floor + wanted > room:  # rung 3: not even the shortest answer fits
        rung = Rung("reject", first, floor, f"mandatory parts need {floor} tokens; room is {room - wanted}")
        raise PromptTooLarge(
            f"prompt too large for the {context}-token window: the mandatory part is {floor} tokens, the answer needs {wanted}",
            rung,
        )
    shrunk = min(max_tokens, room - floor)  # rung 2 applies only if the mandatory part leaves less than the answer asked for
    text, _ = fit_prompt(parts, limit=room - shrunk - system_tokens)
    after = request_tokens(system, text)
    rungs = [Rung("trim_parts", first, after, _trim_detail(parts, text))]
    if shrunk < max_tokens:
        rungs.append(Rung("shrink_max_tokens", after, after, f"max_tokens {max_tokens} -> {shrunk}"))
    return Prepared(system, text, shrunk, after, tuple(rungs))


def _mandatory_only(system: str, parts: list[Part]) -> int:
    emptied = [part.text if part.mandatory else "" for part in parts]
    return count_tokens(system) + count_tokens(JOIN.join(emptied)) + CHAT_OVERHEAD


def _trim_detail(parts: list[Part], text: str) -> str:
    return f"optional parts trimmed, user text {count_tokens(user_text(parts))} -> {count_tokens(text)} tokens"
