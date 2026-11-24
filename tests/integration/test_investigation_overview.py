"""Stable IDs and consecutive display numbers, with live incident merge visibility."""

from fastapi.testclient import TestClient

from incident_fixture import make_manager
from rca.agent.store import InvestigationStore
from rca.console.app import app
from rca.core.clock import RealClock
from rca.core.spec import load_spec
from rca.detector.service import IncidentService


def test_overview_numbers_saved_investigations_without_rewriting_ids(tmp_path):
    store = InvestigationStore(tmp_path / "investigator.db")
    for number in (1, 4, 5):
        assert store.start(f"INV-{number}", str(number))
    manager = make_manager(tmp_path)
    service = IncidentService(manager.store, manager, RealClock(), load_spec())
    with manager.store.connect(write=True) as db:
        db.execute(
            "INSERT INTO incidents (id,state,source,opened_at,estimated_onset,title,metric,metrics,slices,last_activity) "
            "VALUES (5,'waiting','detector','2026-01-01','2026-01-01','Open detector episode','kpi','[]','[]','2026-01-02')"
        )
    old_investigations, old_incidents = app.state.investigations, app.state.incidents
    app.state.investigations, app.state.incidents = store, service
    try:
        client = TestClient(app)
        listing = client.get("/investigations")
        assert listing.status_code == 200
        assert "Open detector incidents" not in listing.text and "Open detector episode" not in listing.text
        for display, stable in ((1, "INV-1"), (2, "INV-4"), (3, "INV-5")):
            assert f"<th scope=\"row\">{display}</th><td><a class=\"link\" href=\"/investigations/{stable}\"" in listing.text
        detail = client.get("/investigations/INV-5")
        assert detail.status_code == 200 and "Investigation #3 · INV-5" in detail.text
        assert store.get("INV-5")["incident_id"] == "5"  # display-only; never mutate trace IDs
    finally:
        app.state.investigations, app.state.incidents = old_investigations, old_incidents
