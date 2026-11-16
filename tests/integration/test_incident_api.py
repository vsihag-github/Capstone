"""The incident API through the real investigator app (plan step 4): reports in; incidents, events and monitors out."""

from datetime import UTC, datetime
from itertools import count

import pytest
from fastapi.testclient import TestClient

from incident_fixture import SPEC, alarm, open_service
from rca.console.app import app
from telemetry_fixture import make_history

keys = count(1)


def body(**changes) -> dict:
    good = {
        "name": "Neha",
        "category": "apparel",
        "device": "android",
        "query": "all",
        "started_at": "2026-01-08T12:05:00Z",
        "noticed": "fewer add-to-carts",
        "idempotency_key": f"key-{next(keys)}",
    }
    return {**good, **changes}


@pytest.fixture
def history(synthetic_history):
    return synthetic_history


@pytest.fixture
def api(tmp_path, history):
    service = open_service(tmp_path, history)
    yield TestClient(app), service  # no `with`: the lifespan would open the real data folder and start the real clock
    app.state.incidents = None


def post(client, **changes):
    return client.post("/api/reports", json=body(**changes))


# ---------------------------------------------------------------------------------------------------------- not open yet
def test_before_the_store_is_open_every_incident_route_says_so():
    app.state.incidents = None
    client = TestClient(app)
    assert all(client.get(path).status_code == 503 for path in ("/api/incidents", "/api/events", "/api/monitors"))
    assert client.post("/api/reports", json=body()).status_code == 503


# ------------------------------------------------------------------------------------------------------- a report in
def test_a_report_with_no_alarm_becomes_a_waiting_human_incident_first_in_the_queue(api):
    client, _ = api
    response = post(client, name="  Neha  ", category="beauty", device="ios")
    incident = response.json()["incident"]
    assert response.status_code == 201 and response.json()["action"] == "opened"
    assert (incident["state"], incident["source"], incident["queue_position"]) == ("waiting", "human", 1)
    assert incident["reported_by"] == ["Neha"] and incident["slices"] == {
        "shown": ["category beauty / device ios"],
        "hidden": 0,
        "total": 1,
    }
    assert incident["estimated_onset"] == "2026-01-08T12:05:00" and incident["title"] == "Reported: fewer add-to-carts"


def test_the_incident_card_has_the_report_the_events_and_no_alarm_because_a_report_is_never_evidence(api):
    client, _ = api
    incident_id = post(client).json()["incident"]["id"]
    card = client.get(f"/api/incidents/{incident_id}").json()
    assert card["alarms"] == [] and [e["kind"] for e in card["events"]] == ["report_received"]
    assert [(r["reporter_name"], r["noticed"]) for r in card["reports"]] == [("Neha", "fewer add-to-carts")]
    assert card["reports"][0]["area"] == {"category": "apparel", "device": "android", "query": "all"}


def test_an_unknown_incident_is_a_404_with_a_reason(api):
    client, _ = api
    response = client.get("/api/incidents/999")
    assert response.status_code == 404 and "999" in response.json()["detail"]


# ------------------------------------------------------------------------------------------------- EC-H1, EC-H2, EC-H3
@pytest.mark.parametrize(
    ("changes", "field", "word"),
    [
        ({"name": " "}, "name", "name"),
        ({"name": "x"}, "name", "at least 2"),
        ({"name": "x" * 61}, "name", "at most 60"),
        ({"started_at": "2026-01-08T12:21:00Z"}, "started_at", "future"),
        ({"started_at": "2026-01-07T12:19:00Z"}, "started_at", "24 hours"),
        ({"started_at": "not a time"}, "started_at", "when the drop started"),
    ],
)
def test_ec_h1_h2_h3_a_refused_report_says_why_and_creates_nothing(api, changes, field, word):
    client, service = api
    response = post(client, **changes)
    assert response.status_code == 422
    assert word in {e["field"]: e["message"] for e in response.json()["errors"]}[field]
    assert client.get("/api/incidents").json() == [] and service.store.events() == []


def test_ec_h3_a_start_before_the_data_begins_is_refused(tmp_path, history):
    open_service(tmp_path, history, now=datetime(2026, 1, 1, 6, 0, tzinfo=UTC))  # the data began at midnight, six hours ago
    response = post(TestClient(app), started_at="2025-12-31T23:00:00Z")  # inside 24 hours, but before the data
    assert response.status_code == 422 and "no data before 2026-01-01 00:00" in response.json()["errors"][0]["message"]
    app.state.incidents = None


def test_the_form_shows_every_reason_at_once(api):
    client, _ = api
    response = client.post("/api/reports", json={"name": "", "noticed": "?"})
    assert {e["field"] for e in response.json()["errors"]} == {"name", "started_at", "noticed", "idempotency_key"}


def test_with_no_telemetry_the_program_still_opens_but_a_report_cannot_be_placed_in_time(tmp_path):
    open_service(tmp_path)
    client = TestClient(app)
    assert client.get("/api/monitors").json() == {"detector_running": False, "monitors": []}
    response = post(client)
    assert response.status_code == 422 and "no shop data yet" in response.json()["errors"][0]["message"]
    app.state.incidents = None


# ------------------------------------------------------------------------------------------------------------- EC-H8
def test_ec_h8_pressing_submit_twice_gives_one_incident_and_the_same_answer(api):
    client, service = api
    first, second = post(client, idempotency_key="once"), post(client, idempotency_key="once")
    assert (first.status_code, second.status_code) == (201, 200) and second.json()["action"] == "duplicate"
    assert first.json()["incident"]["id"] == second.json()["incident"]["id"]
    assert len(client.get("/api/incidents").json()) == 1 and len(service.store.reports(first.json()["incident"]["id"])) == 1


def test_a_double_submit_of_a_report_that_joined_an_incident_still_gives_that_incident(api):
    client, service = api
    opened = service.manager.handle_alarm(alarm("category:apparel", minutes=0)).incident_id
    one, two = post(client, idempotency_key="joined"), post(client, idempotency_key="joined")
    assert one.json()["action"] == "joined" and two.json()["action"] == "duplicate"
    assert one.json()["incident"]["id"] == two.json()["incident"]["id"] == opened
    assert len(service.store.reports(opened)) == 1 and len(client.get("/api/incidents").json()) == 1


# ------------------------------------------------------------------------------------------------------------- EC-H4
def test_ec_h4_a_report_for_an_area_of_an_open_incident_joins_it_as_reported_by_name(api):
    client, service = api
    opened = service.manager.handle_alarm(alarm("category:apparel", minutes=0)).incident_id  # alarmed at 12:10
    response = post(client, name="Priya", device="android")  # apparel on Android: not one of the 14 monitors, but inside apparel
    assert response.status_code == 201 and response.json()["action"] == "joined"
    incident = response.json()["incident"]
    assert incident["id"] == opened and incident["reported_by"] == ["Priya"] and len(client.get("/api/incidents").json()) == 1
    events = client.get(f"/api/incidents/{opened}").json()["events"]
    assert events[-1]["kind"] == "report_joined" and events[-1]["detail"]["reporter"] == "Priya"


def test_a_report_for_another_area_does_not_join_and_waits_behind_the_incident(api):
    client, service = api
    opened = service.manager.handle_alarm(alarm("category:apparel", minutes=0)).incident_id
    other = post(client, category="toys").json()["incident"]
    assert other["id"] != opened and other["queue_position"] == 2  # behind the detector's incident


# ------------------------------------------------------------------------------------------------------------- EC-H6
def test_ec_h6_ten_reports_in_a_minute_are_all_accepted_overlapping_ones_merge_and_the_rest_queue_oldest_first(api):
    client, service = api
    areas = [
        {"category": "apparel"},
        {"category": "apparel", "device": "web"},
        {"category": "apparel", "device": "ios"},
        {"category": "apparel", "query": "head"},
        {"category": "apparel", "device": "android", "query": "tail"},  # five that all overlap: one incident
        {"category": "toys"},
        {"category": "toys", "device": "web"},
        {"category": "toys", "query": "torso"},  # three: another
        {"category": "beauty", "device": "ios"},
        {"category": "beauty", "device": "ios", "query": "head"},  # two: a third
    ]
    responses = []
    for area in areas:
        service.clock.advance(5)
        responses.append(post(client, **{"device": "all", "query": "all", **area}))
    assert all(r.status_code == 201 for r in responses) and [r.json()["action"] for r in responses].count("joined") == 7
    queue = client.get("/api/incidents").json()
    assert len(queue) == 3 and sorted(i["queue_position"] for i in queue) == [1, 2, 3]
    oldest_first = sorted(queue, key=lambda i: i["queue_position"])
    assert [i["slices"]["shown"][0] for i in oldest_first] == [
        "category apparel",
        "category toys",
        "category beauty / device ios",
    ]
    assert [len(i["reported_by"]) for i in oldest_first] == [5, 3, 2]  # every report kept, none lost in the merging


# ---------------------------------------------------------------------------------------------------- events, monitors
def test_events_are_numbered_and_can_be_read_from_a_point_on(api):
    client, service = api
    for category in ("apparel", "toys", "beauty"):
        post(client, category=category)
    events = client.get("/api/events").json()
    assert [e["id"] for e in events] == sorted(e["id"] for e in events) and len(events) == 3
    assert [e["id"] for e in client.get(f"/api/events?after={events[0]['id']}").json()] == [e["id"] for e in events[1:]]
    assert len(client.get("/api/events?limit=2").json()) == 2
    assert [e["incident_id"] for e in client.get(f"/api/events?incident_id={events[2]['incident_id']}").json()] == [
        events[2]["incident_id"]
    ]


def test_the_monitors_endpoint_lists_all_fourteen_and_each_status_after_a_tick(api):
    client, service = api
    before = client.get("/api/monitors").json()
    assert (
        before["detector_running"] and len(before["monitors"]) == 14 and {m["status"] for m in before["monitors"]} == {"unknown"}
    )
    service.loop.tick()
    shown = client.get("/api/monitors").json()["monitors"]
    assert {m["status"] for m in shown} == {"ok"} and shown[0]["last_bucket"] == "2026-01-08T12:10"
    assert {"name", "slice", "metric", "status", "detail", "last_bucket"} == set(shown[0])


def test_ec_a7_with_fewer_than_seven_days_of_history_every_monitor_says_learning_and_nothing_alerts(tmp_path):
    three_days = make_history(tmp_path / "young.db", SPEC, days=3, seed=5)
    service = open_service(tmp_path, three_days, now=datetime(2026, 1, 4, 0, 0, tzinfo=UTC))
    service.loop.tick()
    shown = TestClient(app).get("/api/monitors").json()["monitors"]
    assert {(m["status"], m["detail"]) for m in shown} == {("learning", "learning, no alerts yet")}
    assert service.store.incidents() == []
    app.state.incidents = None
