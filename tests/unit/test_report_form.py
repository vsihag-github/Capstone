"""The report form's rules, at their edges (plan step 4, section 7; EC-H1, EC-H2, EC-H3, and the key of EC-H8)."""

from datetime import datetime, timedelta

import pytest

from incident_fixture import CELLS
from rca.detector.reports import KEY_MAX, NOTICED, ReportRefused, area_choices, check

NOW = datetime(2026, 1, 8, 14, 0, 0)
BEGIN = datetime(2026, 1, 1, 0, 0)  # the data begins a week ago, so the 24-hour limit is the one that bites


def form(**changes) -> dict:
    good = {
        "name": "Neha",
        "category": "apparel",
        "device": "android",
        "query": "all",
        "started_at": "2026-01-08T13:30:00",
        "noticed": "fewer add-to-carts",
        "idempotency_key": "key-1",
    }
    return {**good, **changes}


def refused(raw: dict, begin: datetime | None = BEGIN) -> dict[str, str]:
    with pytest.raises(ReportRefused) as caught:
        check(raw, NOW, begin, CELLS)
    return {e.field: e.message for e in caught.value.errors}


def test_a_good_form_becomes_a_report_with_the_name_trimmed_and_the_time_it_arrived():
    report = check(form(name="  Neha  "), NOW, BEGIN, CELLS)
    assert (report.name, report.received_at, report.started_at) == ("Neha", NOW, datetime(2026, 1, 8, 13, 30))
    assert report.area == {"category": "apparel", "device": "android", "query": "all"} and report.key == "key-1"


# ----------------------------------------------------------------------------------------------------------------- EC-H1
@pytest.mark.parametrize("name", ["", "   ", "a", "  a  ", "x" * 61, None, 7])
def test_ec_h1_a_name_that_is_empty_short_or_long_after_trimming_is_refused_with_a_reason(name):
    assert "name" in refused(form(name=name))


@pytest.mark.parametrize("name", ["Jo", "  Jo  ", "x" * 60, "  " + "x" * 60 + "  "])
def test_a_name_of_two_to_sixty_characters_after_trimming_is_accepted(name):
    assert check(form(name=name), NOW, BEGIN, CELLS).name == name.strip()


def test_each_name_problem_has_its_own_message():
    messages = {refused(form(name=n))["name"] for n in ("", "a", "x" * 61)}
    assert len(messages) == 3 and any("at least 2" in m for m in messages) and any("at most 60" in m for m in messages)


# ----------------------------------------------------------------------------------------------------------------- EC-H2
def test_ec_h2_a_start_time_in_the_future_is_refused_and_now_is_not():
    assert "future" in refused(form(started_at="2026-01-08T14:00:01"))["started_at"]
    assert check(form(started_at="2026-01-08T14:00:00"), NOW, BEGIN, CELLS).started_at == NOW


# ----------------------------------------------------------------------------------------------------------------- EC-H3
def test_ec_h3_a_start_time_older_than_24_hours_is_refused_and_exactly_24_hours_is_not():
    assert "24 hours" in refused(form(started_at="2026-01-07T13:59:59"))["started_at"]
    assert check(form(started_at="2026-01-07T14:00:00"), NOW, BEGIN, CELLS).started_at == NOW - timedelta(hours=24)


def test_ec_h3_a_start_time_before_the_data_begins_is_refused_when_that_is_the_nearer_limit():
    begin = datetime(2026, 1, 8, 6, 0)  # data began eight hours ago: nearer than 24 hours
    message = refused(form(started_at="2026-01-08T05:59:00"), begin)["started_at"]
    assert "no data before 2026-01-08 06:00" in message
    assert check(form(started_at="2026-01-08T06:00:00"), NOW, begin, CELLS).started_at == begin


def test_with_no_data_at_all_a_report_cannot_be_placed_and_says_so():
    assert "no shop data yet" in refused(form(), begin=None)["started_at"]


def test_a_time_with_an_offset_is_brought_to_utc_and_one_without_is_taken_as_utc():
    assert check(form(started_at="2026-01-08T19:00:00+05:30"), NOW, BEGIN, CELLS).started_at == datetime(2026, 1, 8, 13, 30)
    assert check(form(started_at="2026-01-08T13:30:00Z"), NOW, BEGIN, CELLS).started_at == datetime(2026, 1, 8, 13, 30)


@pytest.mark.parametrize("value", [None, "", "yesterday", "2026-13-45T99:00:00", 12345])
def test_a_start_time_that_is_not_a_time_is_refused(value):
    assert "started_at" in refused(form(started_at=value))


# ------------------------------------------------------------------------------------------------ area, noticed and key
def test_the_area_choices_are_all_or_a_value_the_shop_has():
    choices = area_choices(CELLS)
    assert choices["category"] == ["all", "apparel", "beauty", "electronics", "home", "toys"]
    assert choices["device"] == ["all", "android", "ios", "web"] and choices["query"] == ["all", "head", "tail", "torso"]


def test_an_area_left_out_means_the_whole_shop_and_a_value_the_shop_lacks_is_refused():
    report = check({k: v for k, v in form().items() if k not in ("category", "device", "query")}, NOW, BEGIN, CELLS)
    assert report.area == {"category": "all", "device": "all", "query": "all"}
    assert set(refused(form(category="garden", device="fax", query="rare"))) == {"category", "device", "query"}


@pytest.mark.parametrize("noticed", NOTICED)
def test_each_of_the_five_things_noticed_is_accepted(noticed):
    assert check(form(noticed=noticed), NOW, BEGIN, CELLS).noticed == noticed


@pytest.mark.parametrize("noticed", [None, "", "the sky is falling", "FEWER ADD-TO-CARTS"])
def test_anything_else_noticed_is_refused(noticed):
    assert "noticed" in refused(form(noticed=noticed))


@pytest.mark.parametrize("key", [None, "", "   ", "k" * (KEY_MAX + 1)])
def test_a_missing_or_absurd_key_is_refused(key):
    assert "idempotency_key" in refused(form(idempotency_key=key))


def test_every_problem_is_reported_at_once_so_the_form_can_show_them_all():
    problems = refused({"name": "", "started_at": "2026-01-09T00:00:00", "noticed": "?", "category": "garden"})
    assert set(problems) == {"name", "started_at", "noticed", "category", "idempotency_key"}
