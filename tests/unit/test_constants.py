"""The shared names must match plan chapter 2 exactly (decision A1: 7 causes, 14 monitors, 13 tools, 6 actions)."""

from rca.core import constants as c


def test_seven_causes():
    assert len(c.CAUSES) == 7 and len(set(c.CAUSES)) == 7
    assert {"delivery_fee", "payment_failure"} <= set(c.CAUSES)


def test_forty_five_cells():
    assert c.N_CELLS == 45


def test_fourteen_unique_monitors_derived_from_the_slices():
    assert len(c.MONITORS) == 14 and len(set(c.MONITORS)) == 14
    assert c.MONITORS[0] == "all"
    assert set(c.STAGE_MONITORS) <= set(c.MONITORS)
    for dimension, values in c.SLICE_DIMENSIONS.items():
        for value in values:
            assert f"{dimension}:{value}" in c.MONITORS


def test_thirteen_unique_read_only_tools():
    assert len(c.TOOLS) == 13 and len(set(c.TOOLS)) == 13
    assert {"checkout_diagnostics", "search_evidence_text"} <= set(c.TOOLS)


def test_six_actions_each_for_one_known_cause():
    assert len(c.ACTIONS) == 6 and len(set(c.ACTION_IDS)) == 6
    assert all(action.cause in c.CAUSES for action in c.ACTIONS)
    assert len(c.ACTION_FOR_CAUSE) == 6
    assert "traffic_mix" not in c.ACTION_FOR_CAUSE  # traffic mix produces no plan


def test_labels_levels_and_outcomes():
    assert c.EVIDENCE_LABELS == ("supports", "contradicts", "neutral", "unavailable")
    assert "skipped_by_routing" in c.UNAVAILABLE_REASONS
    assert c.CONFIDENCE_LEVELS == ("High", "Medium", "Low")
    assert len(c.OUTCOME_LABELS) == 5 and c.INCOMPLETE_FLAG == "incomplete"


def test_limits_match_the_plan():
    assert (c.LIMITS.llm_calls, c.LIMITS.tool_calls) == (10, 20)
    assert (c.LIMITS.work_budget_seconds, c.LIMITS.hard_stop_seconds) == (300, 600)
    assert (c.LIMITS.bucket_minutes, c.LIMITS.session_window_minutes) == (5, 5)
    assert (c.LIMITS.followup_max_chars, c.LIMITS.followup_per_incident) == (300, 10)
    assert (c.LIMITS.followup_llm_calls, c.LIMITS.followup_tool_calls) == (3, 4)
    assert (c.LIMITS.text_window_minutes, c.LIMITS.text_only_cap) == (60, "Medium")
    assert c.MODEL.context_tokens == 8192 and c.MODEL.max_output_tokens == 1024


def test_identifier_formats_from_chapter_two():
    assert c.incident_id(1) == "INC-0001"
    assert c.investigation_id(12) == "INV-0012"
    assert c.evidence_id(1, 3) == "ev-INV-0001-3"
    assert c.plan_id(1, 2) == "PLAN-INC-0001-v2"
    assert c.artifact_id(123) == "art-00123"
    assert c.followup_id(1, 1) == "FQ-INC-0001-1"
