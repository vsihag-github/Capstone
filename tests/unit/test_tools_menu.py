"""Only predeclared extra-checks run; labels are delegated to the checklist evaluator."""

from datetime import timedelta

import pytest

from rca.tools.base import ToolError, call_tool
from rca.tools.menu import extra_menu, run_menu_item
from tools_fixture import FAULT_START, SPEC, build, context


@pytest.fixture(scope="module")
def ctx(tmp_path_factory):
    result = context(build(tmp_path_factory.mktemp("menu")))
    yield result
    result.telemetry.close()


def window():
    return {"start": FAULT_START.isoformat(), "end": (FAULT_START + timedelta(hours=1)).isoformat()}


def test_checked_signals_are_not_on_menu():
    menu = extra_menu(SPEC, checked=["ranking.click_share_drop"])
    assert "signal:ranking.click_share_drop" not in menu
    assert "signal:inventory.unavailable_rise" in menu
    assert "segment:checkout_start:device" in menu and "funnel:all" in menu
    assert menu["signal:ranking.config_diff_material"].schema


def test_menu_refuses_unlisted_and_mismatched_requests(ctx):
    menu = extra_menu(SPEC)
    with pytest.raises(ToolError, match="not on the menu"):
        run_menu_item({"id": "anything", "args": window()}, ctx, menu)
    with pytest.raises(ToolError, match="must match"):
        run_menu_item({"id": "segment:kpi:category", "args": {**window(), "dimension": "device"}}, ctx, menu)
    with pytest.raises(ToolError, match="must match"):
        run_menu_item({"id": "funnel:all", "args": {**window(), "slice": "category:apparel"}}, ctx, menu)


def test_menu_uses_the_same_tool_and_same_label_function_as_checklist(ctx):
    menu = extra_menu(SPEC)
    args = {**window(), "slice": "category:apparel"}
    expected = call_tool("funnel_compare", args, ctx)
    requests = []

    def checklist_label(signal, evidence):
        requests.append((signal, evidence))
        return "support" if evidence.numbers["cart_per_click_change_pct"] > 10 else "no support"

    actual, label = run_menu_item({"id": "signal:inventory.cart_per_click_drop", "args": args}, ctx, menu, checklist_label)
    assert actual == expected and label == checklist_label("inventory.cart_per_click_drop", expected)
    assert requests[0] == ("inventory.cart_per_click_drop", actual)
    with pytest.raises(ToolError, match="step 8"):
        run_menu_item({"id": "signal:inventory.cart_per_click_drop", "args": args}, ctx, menu)
