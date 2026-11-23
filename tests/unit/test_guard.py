"""T14 pre-flight guard: a request over the 8,192-token window is trimmed down a logged ladder or rejected, never sent."""

import asyncio
import json
import random
import sqlite3

import pytest
from pydantic import BaseModel
from tests.doubles.fake_llm import FakeLLM

from rca.core.config import Settings
from rca.llm.client import ModelClient
from rca.llm.gateway import CallBudget, CallLog, Gateway, PromptRejected
from rca.llm.guard import CONTEXT_TOKENS, JOIN, MARGIN_TOKENS, MIN_OUTPUT_TOKENS, PromptTooLarge, prepare
from rca.llm.prompt import Part
from rca.llm.tokens import CHAT_OVERHEAD, count_tokens, exact_available, request_tokens

ROOM = CONTEXT_TOKENS - MARGIN_TOKENS
WORDS = [
    "stock",
    "click",
    "cart",
    "price",
    "ranker",
    "latency",
    "checkout",
    "payment",
    "device",
    "query",
    "category",
    "fall",
    "rise",
    "change",
    "basket",
]

needs_exact_tokenizer = pytest.mark.skipif(
    not exact_available(),
    reason="needs the pinned Qwen tokenizer (run `rca setup-model`); the fallback count is deliberately pessimistic",
)


def text_of(rng: random.Random, tokens: int) -> str:
    """Text of roughly `tokens` tokens, a mix of words, numbers and JSON, with no blank lines (so parts can be told apart)."""
    pieces, made = [], 0
    while made < tokens:
        kind = rng.random()
        piece = (
            " ".join(rng.choice(WORDS) for _ in range(8))
            if kind < 0.5
            else f'{{"rate": {rng.random() * 100:.4f}, "n": {rng.randrange(10**6)}, "p": {rng.random():.3e}}}'
        )
        pieces.append(piece)
        made += 9 if kind < 0.5 else 22
    return " ".join(pieces)


def random_parts(rng: random.Random) -> list[Part]:
    """A prompt set from one of four regimes (sizes in generator units; one unit is about 1.4 tokens): it fits, needs optional
    parts trimmed, needs the answer shortened as well, or has too much that is mandatory."""
    regime = rng.choices(["fit", "trim", "shrink", "reject"], weights=[55, 20, 12, 13])[0]
    make = lambda units, **kw: Part(text_of(rng, units), priority=rng.randrange(5), **kw)  # noqa: E731
    if regime == "fit":
        parts = [make(rng.choice([0, 20, 150, 600]), mandatory=rng.random() < 0.4) for _ in range(rng.randrange(1, 6))]
    elif regime == "trim":
        parts = [make(rng.randrange(1500, 3200), mandatory=True)] + [
            make(rng.randrange(500, 1100)) for _ in range(rng.randrange(1, 4))
        ]
    elif regime == "shrink":
        parts = [make(rng.randrange(5000, 5500), mandatory=True), make(rng.randrange(0, 700))]
    else:
        parts = [make(rng.randrange(6000, 6500), mandatory=True), make(rng.randrange(0, 300))]
    rng.shuffle(parts)
    return parts


def make_gateway(fake, tmp_path, **kwargs):
    settings = Settings(llm_api_key="do-not-print", llm_base_url="https://example.invalid/v1")
    return Gateway(
        settings,
        client=ModelClient(settings, transport=fake.transport()),
        log=CallLog(tmp_path / "investigator.db"),
        sleep=lambda _: asyncio.sleep(0),
        **kwargs,
    )


def floor_tokens(system: str, parts: list[Part]) -> int:
    """The request tokens with every optional part emptied (computed here, independently of the guard)."""
    return request_tokens(system, JOIN.join(p.text if p.mandatory else "" for p in parts))


async def test_a_request_that_fits_is_sent_unchanged_without_a_ladder(tmp_path):
    fake = FakeLLM("ok")
    gateway = make_gateway(fake, tmp_path)
    parts = [Part("instructions", mandatory=True), Part("evidence", priority=1)]
    assert await gateway.chat_text("system", parts, "extract", "c", CallBudget()) == "ok"
    assert fake.requests[0]["messages"][1]["content"] == "instructions\n\nevidence"
    with sqlite3.connect(tmp_path / "investigator.db") as db:
        assert db.execute("SELECT ladder, max_tokens FROM llm_calls").fetchall() == [(None, 700)]


@needs_exact_tokenizer
async def test_1000_random_prompt_sets_never_exceed_the_window_and_keep_mandatory_parts(tmp_path):
    rng = random.Random(14)
    fake = FakeLLM(*["ok"] * 1000)
    gateway = make_gateway(fake, tmp_path)
    budget = CallBudget(limit=10**6)
    seen = {"fit": 0, "trimmed": 0, "shrunk": 0, "rejected": 0}
    for index in range(1000):
        system = text_of(rng, rng.choice([10, 80, 400]))
        parts = random_parts(rng)
        wanted = rng.choice([1, 100, 300, 700, 1024])
        sent_before = len(fake.requests)
        try:
            await gateway.chat_text(system, parts, "extract", f"c{index}", budget, max_tokens=wanted)
        except PromptRejected:
            assert len(fake.requests) == sent_before, "a rejected request was sent"
            assert floor_tokens(system, parts) + min(MIN_OUTPUT_TOKENS, wanted) > ROOM, (
                "rejected although it could have been trimmed"
            )
            seen["rejected"] += 1
            continue
        assert len(fake.requests) == sent_before + 1
        sent = fake.requests[-1]
        user = sent["messages"][1]["content"]
        assert sent["messages"][0]["content"] == system
        assert request_tokens(system, user) + sent["max_tokens"] <= ROOM <= CONTEXT_TOKENS - MARGIN_TOKENS
        assert min(wanted, MIN_OUTPUT_TOKENS) <= sent["max_tokens"] <= wanted
        kept = user.split(JOIN)
        assert len(kept) == len(parts)
        for part, now in zip(parts, kept, strict=True):
            assert now == part.text if part.mandatory else part.text.startswith(now)  # mandatory intact, others only shortened
        original = request_tokens(system, JOIN.join(p.text for p in parts))
        if original + wanted <= ROOM:
            assert user == JOIN.join(p.text for p in parts) and sent["max_tokens"] == wanted
            seen["fit"] += 1
        elif sent["max_tokens"] < wanted:
            seen["shrunk"] += 1
        else:
            seen["trimmed"] += 1
    assert all(count >= 20 for count in seen.values()), seen  # every rung of the ladder was exercised
    assert sum(seen.values()) == 1000


@needs_exact_tokenizer
def test_trimming_cuts_the_lowest_priority_first_and_logs_the_rung():
    system = "SYSTEM"
    parts = [
        Part("MUST " + text_of(random.Random(1), 300), mandatory=True),
        Part("HIGH " + text_of(random.Random(2), 4000), priority=9),
        Part("LOW " + text_of(random.Random(3), 4000), priority=1),
    ]
    prepared = prepare(system, parts, 700)
    low, mid, high = prepared.user.split(JOIN)
    assert [r.step for r in prepared.rungs] == ["trim_parts"] and prepared.rungs[0].before > prepared.rungs[0].after
    assert low == parts[0].text and mid == parts[1].text and high != parts[2].text  # the low-priority part took the cut first
    assert parts[2].text.startswith(high) and prepared.prompt_tokens + prepared.max_tokens <= ROOM


@needs_exact_tokenizer
def test_a_plain_string_is_one_mandatory_block_and_is_never_cut():
    system, big = "S", text_of(random.Random(4), 5300)
    tokens = request_tokens(system, big)
    assert ROOM - 1024 < tokens <= ROOM - MIN_OUTPUT_TOKENS, tokens  # too big for a full answer, small enough for a short one
    prepared = prepare(system, big, 1024)
    assert prepared.user == big  # kept whole ...
    assert [r.step for r in prepared.rungs] == ["trim_parts", "shrink_max_tokens"] and prepared.max_tokens == ROOM - tokens
    with pytest.raises(PromptTooLarge) as caught:  # ... and refused when even the shortest answer does not fit
        prepare(system, big + " " + text_of(random.Random(5), 600), 1024)
    assert caught.value.rung.step == "reject" and "mandatory" in str(caught.value) and big[:40] not in str(caught.value)


async def test_a_rejected_request_is_logged_not_sent_and_costs_no_call(tmp_path):
    fake = FakeLLM()
    gateway = make_gateway(fake, tmp_path)
    budget = CallBudget(limit=5)
    with pytest.raises(PromptRejected, match="prompt too large"):
        await gateway.chat_text("s", text_of(random.Random(6), 9000), "extract", "c", budget)
    assert fake.requests == [] and budget.used == 0
    with sqlite3.connect(tmp_path / "investigator.db") as db:
        outcome, ladder = db.execute("SELECT outcome, ladder FROM llm_calls").fetchone()
    assert outcome == "prompt_too_large" and json.loads(ladder)[0]["step"] == "reject"


async def test_ladder_rows_reach_the_llm_calls_table(tmp_path):
    fake = FakeLLM("ok")
    gateway = make_gateway(fake, tmp_path)
    parts = [Part("must", mandatory=True), Part(text_of(random.Random(7), 9000), priority=1)]
    await gateway.chat_text("s", parts, "extract", "c", CallBudget())
    with sqlite3.connect(tmp_path / "investigator.db") as db:
        estimated, max_tokens, ladder = db.execute("SELECT estimated_prompt_tokens, max_tokens, ladder FROM llm_calls").fetchone()
    rungs = json.loads(ladder)
    assert rungs[0]["step"] == "trim_parts" and rungs[0]["after"] == estimated and max_tokens == 700
    assert estimated == request_tokens("s", fake.requests[0]["messages"][1]["content"])


def test_the_migration_keeps_existing_rows(tmp_path):
    path = tmp_path / "old.db"
    with sqlite3.connect(path) as db:
        db.execute("""CREATE TABLE llm_calls (
            id INTEGER PRIMARY KEY, investigation_id TEXT NOT NULL, purpose TEXT NOT NULL,
            attempt INTEGER NOT NULL, estimated_prompt_tokens INTEGER NOT NULL,
            prompt_tokens INTEGER, completion_tokens INTEGER, queue_ms REAL NOT NULL,
            wire_ms REAL NOT NULL, outcome TEXT NOT NULL)""")
        db.execute("INSERT INTO llm_calls VALUES (1,'inv','extract',1,50,48,5,1.0,2.0,'ok')")
    CallLog(path)
    CallLog(path)  # idempotent
    with sqlite3.connect(path) as db:
        columns = [row[1] for row in db.execute("PRAGMA table_info(llm_calls)")]
        row = db.execute(
            "SELECT investigation_id, estimated_prompt_tokens, outcome, max_tokens, ladder FROM llm_calls"
        ).fetchone()
    assert columns.count("ladder") == 1 and row == ("inv", 50, "ok", None, None)


class Answer(BaseModel):
    verdict: str


async def test_json_retry_appends_its_note_to_a_parts_prompt(tmp_path):
    fake = FakeLLM("not json", '{"verdict": "ok"}')
    gateway = make_gateway(fake, tmp_path)
    parts = [Part("must", mandatory=True), Part("optional", priority=1)]
    assert (await gateway.chat_json("s", parts, "extra_checks", "c", CallBudget(), Answer)).verdict == "ok"
    assert "Previous reply (not json)" in fake.requests[1]["messages"][1]["content"]


@pytest.mark.parametrize("tokens", [0, 1025])
async def test_a_bad_max_tokens_is_still_refused(tmp_path, tokens):
    gateway = make_gateway(FakeLLM("ok"), tmp_path)
    with pytest.raises(ValueError, match="max_tokens"):
        await gateway.chat_text("s", "u", "extract", "c", CallBudget(), max_tokens=tokens)


def test_the_guard_agrees_with_the_documented_overhead():
    assert request_tokens("a", "b") == count_tokens("a") + count_tokens("b") + CHAT_OVERHEAD
