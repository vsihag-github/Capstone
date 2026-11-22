"""T15 response cache: key, hits flagged, resumable runs, record and replay with no endpoint, held-out entries never deleted."""

import asyncio
import sqlite3
from datetime import timedelta

import pytest
from pydantic import BaseModel
from tests.doubles.fake_llm import FakeLLM

from rca.core.config import Settings
from rca.llm.cache import ReplayMiss, ResponseCache, ToolTape, request_key
from rca.llm.client import ModelClient, Reply
from rca.llm.gateway import CallBudget, CallLog, Gateway, ModelUnavailable
from tools_fixture import FAULT_START, build, context

PAYLOAD = {
    "model": "Qwen/Qwen3-8B",
    "messages": [{"role": "system", "content": "s"}, {"role": "user", "content": "u"}],
    "temperature": 0,
    "max_tokens": 300,
    "seed": 7,
    "stream": False,
    "chat_template_kwargs": {"enable_thinking": False},
}


def make_gateway(fake, tmp_path, cache, *, key="do-not-print", name="investigator.db"):
    settings = Settings(llm_api_key=key, llm_base_url="https://example.invalid/v1")
    return Gateway(
        settings,
        client=ModelClient(settings, transport=fake.transport()),
        log=CallLog(tmp_path / name),
        cache=cache,
        sleep=lambda _: asyncio.sleep(0),
    )


def rows(tmp_path, columns="outcome, cache_hit, queue_ms", name="investigator.db"):
    with sqlite3.connect(tmp_path / name) as db:
        return db.execute(f"SELECT {columns} FROM llm_calls ORDER BY id").fetchall()


# ---- the key
def test_the_key_covers_model_messages_parameters_and_seed_but_not_stream_or_dict_order():
    base = request_key(PAYLOAD)
    assert request_key(dict(reversed(list(PAYLOAD.items())))) == base and request_key({**PAYLOAD, "stream": True}) == base
    for change in (
        {"model": "other"}, {"seed": 8}, {"max_tokens": 301}, {"temperature": 0.5},
        {"messages": [{"role": "system", "content": "s"}, {"role": "user", "content": "u "}]},
        {"response_format": {"type": "json_object"}}, {"chat_template_kwargs": {"enable_thinking": True}},
    ):  # fmt: skip
        assert request_key({**PAYLOAD, **change}) != base, change
    assert len(base) == 64


# ---- hits, misses, flags
async def test_a_hit_costs_no_call_and_is_flagged_so_latency_is_never_taken_from_it(tmp_path):
    cache = ResponseCache(tmp_path / "cache.db")
    fake = FakeLLM("first")
    budget = CallBudget()
    assert await make_gateway(fake, tmp_path, cache).chat_text("s", "u", "extract", "inv", budget) == "first"
    again = make_gateway(FakeLLM(), tmp_path, cache)  # an endpoint that would fail on any request
    assert await again.chat_text("s", "u", "extract", "inv", budget) == "first"
    assert budget.used == 1 and len(fake.requests) == 1
    assert [(o, hit) for o, hit, _ in rows(tmp_path)] == [("ok", 0), ("ok", 1)]
    assert rows(tmp_path)[1][2] == 0  # no queue time on a hit
    log = CallLog(tmp_path / "investigator.db")
    assert len(log.latencies()) == 1  # the hit is not in the latency sample
    assert cache.stats.hits == 1 and cache.stats.misses == 1 and cache.stats.stored == 1


async def test_a_changed_prompt_misses(tmp_path):
    cache = ResponseCache(tmp_path / "cache.db")
    fake = FakeLLM("one", "two")
    gateway = make_gateway(fake, tmp_path, cache)
    budget = CallBudget()
    assert await gateway.chat_text("s", "question A", "extract", "inv", budget) == "one"
    assert await gateway.chat_text("s", "question B", "extract", "inv", budget) == "two"  # not the stale reply
    assert await gateway.chat_text("s", "question A", "extract", "inv", budget) == "one"
    assert len(fake.requests) == 2


async def test_a_resumed_run_pays_only_for_the_calls_it_had_not_made(tmp_path):
    cache = ResponseCache(tmp_path / "cache.db")
    first = FakeLLM("a", "b")
    run = make_gateway(first, tmp_path, cache)
    for step in ("one", "two"):  # the run is cut off after two calls
        await run.chat_text("s", step, "extract", "inv", CallBudget())
    second = FakeLLM("c")
    resumed = make_gateway(second, tmp_path, ResponseCache(tmp_path / "cache.db"))
    answers = [await resumed.chat_text("s", step, "extract", "inv", CallBudget()) for step in ("one", "two", "three")]
    assert answers == ["a", "b", "c"] and len(second.requests) == 1


async def test_a_streamed_reply_is_replayed_once_through_the_callback(tmp_path):
    cache = ResponseCache(tmp_path / "cache.db")
    await make_gateway(FakeLLM("streamed"), tmp_path, cache).chat_stream("s", "u", "inv", CallBudget(), on_chunk=lambda _: None)
    chunks = []
    text = await make_gateway(FakeLLM(), tmp_path, cache).chat_stream("s", "u", "inv", CallBudget(), on_chunk=chunks.append)
    assert text == "streamed" and chunks == ["streamed"]


async def test_mode_off_neither_reads_nor_writes(tmp_path):
    cache = ResponseCache(tmp_path / "cache.db", mode="off")
    fake = FakeLLM("x", "y")
    gateway = make_gateway(fake, tmp_path, cache)
    await gateway.chat_text("s", "u", "extract", "inv", CallBudget())
    await gateway.chat_text("s", "u", "extract", "inv", CallBudget())
    assert len(fake.requests) == 2 and ResponseCache(tmp_path / "cache.db").count() == 0


class Answer(BaseModel):
    verdict: str


async def test_an_invalid_reply_is_replayed_identically_so_the_retry_path_is_the_same(tmp_path):
    cache = ResponseCache(tmp_path / "cache.db")
    live = make_gateway(FakeLLM("not json", '{"verdict": "ok"}'), tmp_path, cache)
    assert (await live.chat_json("s", "u", "extra_checks", "inv", CallBudget(), Answer)).verdict == "ok"
    replay = make_gateway(FakeLLM(), tmp_path, ResponseCache(tmp_path / "cache.db", mode="replay"))
    assert (await replay.chat_json("s", "u", "extra_checks", "inv", CallBudget(), Answer)).verdict == "ok"


# ---- record and replay
async def test_replay_runs_an_investigation_with_no_endpoint_and_no_key(tmp_path):
    cache = ResponseCache(tmp_path / "cache.db")
    tape_path = tmp_path / "cache.db"
    ctx = context(build(tmp_path / "data"))
    window = {"start": (FAULT_START - timedelta(minutes=30)).isoformat(), "end": (FAULT_START + timedelta(hours=1)).isoformat()}
    live_fake = FakeLLM("plan", "label", "report")
    live = make_gateway(live_fake, tmp_path, cache)
    tape = ToolTape(tape_path, mode="record")
    recorded = [
        tape.call("inv", "funnel_compare", {**window, "slice": "all"}, ctx),
        tape.call("inv", "mix_vs_rate", {**window}, ctx),
    ]
    ctx.telemetry.close()
    texts = [await live.chat_text("s", f"step {i}", "extract", "inv", CallBudget()) for i in range(3)]
    assert texts == ["plan", "label", "report"] and len(live_fake.requests) == 3

    # the demo: no key, no database, an endpoint that fails on any request
    offline = FakeLLM()
    replay = make_gateway(offline, tmp_path, ResponseCache(tmp_path / "cache.db", mode="replay"), key="", name="replay.db")
    budget = CallBudget()
    replayed_tape = ToolTape(tape_path, mode="replay")
    assert [await replay.chat_text("s", f"step {i}", "extract", "inv", budget) for i in range(3)] == texts
    assert [
        replayed_tape.call("inv", "funnel_compare", {**window, "slice": "all"}),
        replayed_tape.call("inv", "mix_vs_rate", window),
    ] == recorded
    assert offline.requests == [] and budget.used == 0  # replay costs 0 calls
    assert [hit for (hit,) in rows(tmp_path, "cache_hit", "replay.db")] == [1, 1, 1]

    with pytest.raises(ModelUnavailable, match="no recorded reply"):  # a changed prompt cannot be replayed
        await replay.chat_text("s", "step 0, reworded", "extract", "inv", CallBudget())
    with pytest.raises(ReplayMiss, match="no recorded result"):
        replayed_tape.call("inv", "funnel_compare", {**window, "slice": "device:web"})
    assert offline.requests == []


def test_the_same_tool_call_twice_replays_in_order(tmp_path):
    ctx = context(build(tmp_path / "data"))
    window = {"start": (FAULT_START - timedelta(minutes=30)).isoformat(), "end": (FAULT_START + timedelta(hours=1)).isoformat()}
    tape = ToolTape(tmp_path / "tape.db", mode="record")
    first = tape.call("inv", "mix_vs_rate", window, ctx)
    second = tape.call("inv", "mix_vs_rate", window, ctx)
    ctx.telemetry.close()
    replay = ToolTape(tmp_path / "tape.db", mode="replay")
    assert (replay.call("inv", "mix_vs_rate", window), replay.call("inv", "mix_vs_rate", window)) == (first, second)
    with pytest.raises(ReplayMiss):
        replay.call("inv", "mix_vs_rate", window)  # a third call was never recorded
    replay.rewind()
    assert replay.call("inv", "mix_vs_rate", window) == first
    with pytest.raises(ValueError, match="tool context"):
        ToolTape(tmp_path / "tape.db", mode="record").call("inv", "mix_vs_rate", window)


# ---- held-out entries
def test_held_out_entries_are_never_deleted_changed_or_overwritten(tmp_path):
    path = tmp_path / "cache.db"
    held = ResponseCache(path, held_out=True)
    ordinary = ResponseCache(path)
    other = {**PAYLOAD, "seed": 9}
    held.put(PAYLOAD, Reply("held reply", "stop", 10, 5), "ho-001", "extract")
    ordinary.put(other, Reply("dev reply", "stop", 10, 5), "dev-001", "extract")
    assert ordinary.count() == 2 and ordinary.count(held_out=True) == 1
    assert ordinary.clear() == 1 and ordinary.count() == 1  # the dev entry went, the held-out one stayed
    ordinary.put(PAYLOAD, Reply("overwrite", "stop", 1, 1), "dev-001", "extract")  # the same key never replaces it
    assert ordinary.get(PAYLOAD).text == "held reply"
    with sqlite3.connect(path) as db:
        for statement in (
            "DELETE FROM responses",
            "UPDATE responses SET held_out = 0",
            "UPDATE responses SET text = 'edited'",
            "UPDATE responses SET key = 'x'",
        ):
            with pytest.raises(sqlite3.IntegrityError, match="held-out"):
                db.execute(statement)
        db.execute("UPDATE responses SET hits = hits + 1")  # counting hits is allowed
    assert ordinary.get(PAYLOAD).text == "held reply"


def test_marking_held_out_later_covers_replies_and_tool_results_and_cannot_be_undone(tmp_path):
    path = tmp_path / "cache.db"
    cache = ResponseCache(path)
    cache.put(PAYLOAD, Reply("a", "stop", 1, 1), "ho-007", "extract")
    cache.put({**PAYLOAD, "seed": 1}, Reply("b", "stop", 1, 1), "dev-001", "extract")
    ctx = context(build(tmp_path / "data"))
    window = {"start": (FAULT_START - timedelta(minutes=30)).isoformat(), "end": (FAULT_START + timedelta(hours=1)).isoformat()}
    ToolTape(path).call("ho-007", "mix_vs_rate", window, ctx)
    ctx.telemetry.close()
    assert cache.mark_held_out("ho-") == 2 and cache.mark_held_out("ho-") == 0
    assert cache.mark_held_out("%") == 0  # a wildcard is not a wildcard
    assert cache.clear() == 1  # only the dev reply
    with sqlite3.connect(path) as db:
        with pytest.raises(sqlite3.IntegrityError, match="held-out"):
            db.execute("DELETE FROM tape")
        assert db.execute("SELECT count(*) FROM tape").fetchone()[0] == 1


def test_no_secret_is_stored(tmp_path):
    cache = ResponseCache(tmp_path / "cache.db")
    cache.put(PAYLOAD, Reply("a", "stop", 1, 1), "inv", "extract")
    with sqlite3.connect(tmp_path / "cache.db") as db:
        dump = str(db.execute("SELECT * FROM responses").fetchall())
    assert "Authorization" not in dump and "api_key" not in dump
