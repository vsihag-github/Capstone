# EC-G1 (group G, built in step 2 and 8): Ground truth exposure
# Required behaviour: No tool, prompt or log path can reach it; a test scans outputs and tool code paths for
#   truth ids
#
# Step 2 part (this file): no code the investigator runs can import the truth, name its database or call /operator, and nothing
# the shop publishes carries a truth id. The scanner itself is proved in tests/unit/test_truth_boundary.py (it finds deliberate
# breaches). Step 8 adds the scan of tool outputs and prompts, when those exist.
from pathlib import Path

from boundary import violations

SRC = Path(__file__).resolve().parents[2] / "src" / "rca"


def test_ec_g1(world, operator, truth):
    assert violations(SRC) == [], "the investigator's code reaches the sealed truth"
    ids = []
    for incident in operator.incidents():
        ids.append(operator.inject(incident["id"])["truth_id"])
        world.clock.advance(3 * 3600)
        operator.tick()
        operator.reset()
    assert len(ids) == 13 and all(i.startswith("TRUTH-") for i in ids)
    published = Path(world.telemetry.path).read_bytes()  # everything the investigator's tools will ever read from the shop
    for truth_id in ids:
        assert truth_id.encode() not in published
    assert b"truth.db" not in published and b"artifact_truth" not in published
