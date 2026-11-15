"""The search service: ranked results, availability, a measured response time, timeouts noted on cancellation (step 2)."""

import asyncio
import statistics

import pytest

from rca.core.constants import CATEGORIES
from rca.shop.search import OUT_OF_STOCK, SearchService, add_to_cart


@pytest.fixture
def service(world):
    return SearchService(world)


async def run_search(service, clock, query_id, device="web"):
    """Start a search and move the fake clock until it finishes."""
    task = asyncio.create_task(service.search(query_id, device, None, "s1"))
    await asyncio.sleep(0)
    await clock.advance_settled(10)
    return await task


async def test_a_search_returns_ten_ranked_hits_with_what_the_storefront_shows(service, fake_clock, world):
    response = await run_search(service, fake_clock, world.catalog.query_ids[10])
    assert len(response.hits) == 10 and [h.position for h in response.hits] == list(range(1, 11))
    hit = response.hits[0]
    assert hit.title and hit.price > 0 and isinstance(hit.on_promotion, bool) and hit.available in (True, False)
    assert response.category == world.catalog.query_category[10]


async def test_the_same_query_gives_the_same_hits(service, fake_clock, world):
    q = world.catalog.query_ids[20]
    first, second = await run_search(service, fake_clock, q), await run_search(service, fake_clock, q)
    assert [h.product_id for h in first.hits] == [h.product_id for h in second.hits]


async def test_the_response_time_is_measured_on_the_clock(service, fake_clock, world):
    response = await run_search(service, fake_clock, world.catalog.query_ids[0])
    assert 20 < response.elapsed_ms < 2000  # a draw from the latency model, a median near 150 ms


async def test_a_slower_service_gives_proportionally_slower_responses(service, fake_clock, world):
    async def median_ms(n=60):
        times = [(await run_search(service, fake_clock, world.catalog.query_ids[i])).elapsed_ms for i in range(n)]
        return statistics.median(times)

    normal = await median_ms()
    world.deploy("search", "1.8.3", 5.0, "operator", "deploy", True)
    slow = await median_ms()
    assert 3.5 < slow / normal < 7


async def test_results_use_the_current_prices(service, fake_clock, world):
    q = world.catalog.query_ids[30]
    category = world.catalog.query_category[30]
    before = (await run_search(service, fake_clock, q)).hits[0]
    world.price_push({category: 2.0}, "operator", "push")
    after = next(h for h in (await run_search(service, fake_clock, q)).hits if h.product_id == before.product_id)
    assert after.price == pytest.approx(before.price * 2, abs=0.02)


async def test_results_use_the_current_ranker(service, fake_clock, world):
    q = world.catalog.query_ids[40]
    normal = [h.product_id for h in (await run_search(service, fake_clock, q)).hits]
    world.ranker_new_version(
        {"popularity_weight": 3.0, "title_match_weight": 0.0, "attribute_match_weight": 0.0}, None, "operator", "x", True
    )
    broken = [h.product_id for h in (await run_search(service, fake_clock, q)).hits]
    assert broken != normal


async def test_an_unavailable_item_is_shown_as_unavailable_and_cannot_be_added(service, fake_clock, world):
    q = world.catalog.query_ids[50]
    category = world.catalog.query_category[50]
    world.feed_fail([category], 1.0, "t1", "operator", "fail")
    hits = (await run_search(service, fake_clock, q)).hits
    in_category = [h for h in hits if world.catalog.product_category[world.catalog.product_row[h.product_id]] == category]
    assert in_category and all(not h.available for h in in_category)  # other categories' items stay available
    assert add_to_cart(world, in_category[0].product_id) == (False, OUT_OF_STOCK)


def test_an_available_item_can_be_added_and_an_unknown_one_cannot(world):
    available = int(world.catalog.product_ids[(~world.unavailable).nonzero()[0][0]])
    assert add_to_cart(world, available) == (True, "Added to cart")
    assert add_to_cart(world, 10**9) == (False, "Unknown product")


async def test_an_unavailable_top_item_never_moves_up_and_sometimes_moves_down(service, fake_clock, world):
    moved_down = 0
    for q in world.catalog.query_ids[:30]:
        base = [h.product_id for h in (await run_search(service, fake_clock, q)).hits]
        top_row = world.catalog.product_row[base[0]]
        world.unavailable[top_row] = True  # an in-memory flag is enough to test the ranking here
        after = [h.product_id for h in (await run_search(service, fake_clock, q)).hits]
        world.unavailable[top_row] = False
        position = after.index(base[0]) if base[0] in after else 10
        assert position >= 0
        moved_down += position > 0
    assert moved_down > 0


async def test_a_search_the_caller_gives_up_on_counts_as_a_timeout(service, world, caplog):
    task = asyncio.create_task(service.search(world.catalog.query_ids[0], "ios", None, "sess-9"))
    await asyncio.sleep(0)
    with caplog.at_level("WARNING", logger="rca.shop.search"):
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    assert service.counters["timeouts"] == 1 and service.counters["requests"] == 1
    assert "search timed out" in caplog.text and "sess-9" in caplog.text


async def test_every_category_can_be_searched(service, fake_clock, world):
    seen = set()
    for index, category in enumerate(world.catalog.query_category):
        if category not in seen:
            seen.add(category)
            assert (await run_search(service, fake_clock, world.catalog.query_ids[index])).category == category
    assert seen == set(CATEGORIES)
