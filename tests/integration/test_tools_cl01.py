"""Step-5 tool footprint on the real simulator: CL-01 moves the click stage, not add-to-cart per click.

The same published history and fault injector the live detector uses provide telemetry. A full replay needs published
versions in the telemetry connection (covered separately by test_tools_replay on the real catalog and CL-01 weights).
"""

from datetime import datetime, timedelta

import pytest

from live_fault import Continuation
from rca.core.spec import load_spec
from rca.telemetry.reader import open_read_only
from rca.tools import ToolContext, call_tool

T0 = datetime(2026, 1, 1)


@pytest.fixture(scope="module")
def tool_case(real_history_folder, tmp_path_factory):
    folder = tmp_path_factory.mktemp("cl01-tool-case")
    lab = Continuation(real_history_folder)
    path = lab.run(folder, T0, "CL-01", 60, 3, 1)
    return path, real_history_folder / "catalog.db"


def test_generated_cl01_has_a_click_stage_footprint_but_a_flat_cart_per_click(tool_case):
    path, catalog = tool_case
    spec = load_spec()
    as_of = T0 + timedelta(hours=3)
    ctx = ToolContext(open_read_only(path, any_thread=True), spec, as_of, catalog_path=catalog)
    try:
        args = {
            "slice": "all",
            "start": (T0 + timedelta(hours=1, minutes=10)).isoformat(),
            "end": (T0 + timedelta(hours=2)).isoformat(),
        }
        funnel = call_tool("funnel_compare", args, ctx)
        assert funnel.status == "ok", funnel.reason
        assert funnel.numbers["click_share_change_pct"] > 10
        assert abs(funnel.numbers["cart_per_click_change_pct"]) < 12
    finally:
        ctx.telemetry.close()
