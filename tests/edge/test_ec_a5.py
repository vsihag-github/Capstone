# EC-A5 (group A, built in step 4): Alert soon after an incident closed
# Required behaviour: A new incident, labelled "related to incident N" if the same monitor within 2 hours
from incident_fixture import alarm, at, make_manager, serve, states


def test_ec_a5(tmp_path):
    """An alert soon after an incident closed is a new incident, and its card says "related to incident N" if it is the same
    monitor within two hours; a different monitor, or the same one much later, is not related."""
    manager = make_manager(tmp_path)
    client, _ = serve(manager)
    first = manager.handle_alarm(alarm("category:apparel", minutes=0))
    assert manager.close_quiet(at(60), states(cleared={"category:apparel": 20})) == [first.incident_id]  # closed at 12:25
    again = manager.handle_alarm(alarm("category:apparel", minutes=100))  # seventy-five minutes after it closed
    different = manager.handle_alarm(alarm("category:toys", minutes=200))
    assert (
        again.action == "opened" and client.get(f"/api/incidents/{again.incident_id}").json()["related_to"] == first.incident_id
    )
    assert client.get(f"/api/incidents/{different.incident_id}").json()["related_to"] is None
    manager.close_quiet(at(400), states(cleared={"category:apparel": 120, "category:toys": 220}))
    much_later = manager.handle_alarm(alarm("category:apparel", minutes=600))  # the first closed nine hours ago
    assert client.get(f"/api/incidents/{much_later.incident_id}").json()["related_to"] is None
