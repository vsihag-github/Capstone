"""EC-I3 step-5 portion: future text is never returned; old text stays context only."""

from datetime import timedelta

from rca.tools import call_tool
from tools_case import setup, window
from tools_fixture import AS_OF, FAULT_START


def test_ec_i3(tmp_path):
    rows = [
        ("old", (FAULT_START - timedelta(hours=2)).isoformat(), "support_ticket", "support", "payment gateway timeout old"),
        ("recent", (FAULT_START - timedelta(minutes=4)).isoformat(), "support_ticket", "support", "payment gateway timeout now"),
        ("future", (AS_OF + timedelta(minutes=1)).isoformat(), "support_ticket", "support", "payment gateway timeout future"),
    ]
    ctx = setup(tmp_path, rows)
    args = {**window(9, 16), "query": "payment gateway timeout"}
    result = call_tool("search_evidence_text", args, ctx)
    by_id = {entry["id"]: entry for entry in result.data["snippets"]}
    assert set(by_id) == {"old", "recent"}
    assert not by_id["old"]["support_eligible"] and by_id["recent"]["support_eligible"]
    ctx.telemetry.close()
