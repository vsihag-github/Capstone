"""The semantic audit of the scripted records: the committed set is clean, and every rule can fail (mutation tests)."""

import copy
import re
from pathlib import Path

import pytest

from rca.core.spec import get_spec
from rca.corpus.audit import REPORT_RULES, ROOT_CAUSE_WORDS, RULES, audit, load_records, report_only
from rca.corpus.facts import cards
from rca.corpus.overlap import SimilarityIndex, shingles, too_similar
from rca.corpus.rules import KPI_STAGE, cause_stage, cause_stages, expected_detect_minutes, reachable, stage_baselines

ROOT = Path(__file__).resolve().parents[2]
SPEC = get_spec()
RECORDS = load_records(ROOT / "corpus")


def pick(**wanted):
    for meta, body in RECORDS:
        if all(meta.get(key) == value or meta["facts"].get(key) == value for key, value in wanted.items()):
            return copy.deepcopy(meta), body
    raise LookupError(wanted)


def rules_hit(meta, body):
    return {finding.rule for finding in audit([(meta, body)], SPEC)}


def test_the_committed_records_pass_every_rule():
    assert len(RECORDS) == 1000
    assert audit(RECORDS, SPEC) == []


def test_every_rule_has_a_mutation_test_below():
    assert set(RULES) == {f"A{n}" for n in range(1, 18)}


def test_a1_wrong_baseline_for_the_stage():
    meta, body = pick(kind="single", stage="checkout_completion")
    meta["facts"]["baseline_rate"] = "8.8"  # the old generator's mistake: a KPI-sized baseline for a stage whose baseline is 88%
    assert "A1" in rules_hit(meta, body)


def test_a2_arithmetic():
    meta, body = pick(kind="single", stage="click_share")
    meta["facts"]["observed_rate"] = "1.00"
    assert "A2" in rules_hit(meta, body)


def test_a3_effect_size_the_cause_cannot_reach():
    meta, body = pick(kind="single", stage="cart_per_click")
    meta["facts"]["change_percent"] = "90"
    meta["facts"]["observed_rate"] = f"{float(meta['facts']['baseline_rate']) * 0.1:.2f}"
    assert "A3" in rules_hit(meta, body)


def test_a4_stage_the_cause_does_not_move():
    meta, body = pick(kind="single", stage="checkout_completion")
    meta["facts"]["stage"] = "click_share"
    assert "A4" in rules_hit(meta, body)


def test_a5_second_cause_without_its_own_facts():
    meta, body = pick(kind="multi")
    for key in ("stage_2", "setting_2"):
        meta["facts"].pop(key)
    assert "A5" in rules_hit(meta, body)


def test_a6_action_of_another_cause():
    meta, body = pick(kind="single", stage="checkout_completion")
    assert "A6" in rules_hit(meta, body.replace("payment_route_switch", "ranker_config_rollback"))


def test_a7_setting_that_is_not_a_knob():
    meta, body = pick(kind="single", stage="click_share")
    meta["facts"]["setting"] = "ranker_setting"  # the placeholder knob name the old generator wrote for every ranking record
    assert "A7" in rules_hit(meta, body)


def test_a8_outcome_disagrees_with_kind():
    meta, body = pick(kind="single")
    meta["outcome"] = "inconclusive"
    assert "A8" in rules_hit(meta, body)


def test_a9_root_cause_only_considered():
    meta, body = pick(kind="single", stage="checkout_completion")
    assert "A9" in rules_hit(meta, ROOT_CAUSE_WORDS.sub("considered", body))


def test_a10_change_claimed_for_a_cause_that_leaves_none():
    meta, body = pick(kind="single", stage="checkout_completion")
    assert "A10" in rules_hit(meta, body + " A deployment was rolled out first.")


def test_a11_generic_reason_text():
    meta, body = pick(kind="inconclusive")
    assert "A11" in rules_hit(meta, body + " The available evidence did not identify a cause.")


def test_a12_ruled_out_cause_moves_the_stage_that_fell():
    meta, body = pick(kind="single", stage="checkout_completion")
    body = re.sub(
        r"\w+: its expected stage", "price_promo: its expected stage", body
    )  # price_promo also moves checkout_completion
    assert "A12" in rules_hit(meta, body)


def test_a13_slice_a_cause_cannot_have():
    meta, body = pick(kind="single", stage="checkout_completion")
    meta["devices"], meta["query_types"] = ["ios"], ["tail"]
    assert "A13" in rules_hit(meta, body)


def test_a14_detection_time_the_detector_could_not_deliver():
    meta, body = pick(kind="single", stage="click_share")
    meta["facts"]["detect_minutes"] = "500"
    assert "A14" in rules_hit(meta, body)


def test_a15_severity():
    meta, body = pick(kind="single", severity="critical")
    meta["severity"] = "minor"
    assert "A15" in rules_hit(meta, body)


def test_a16_duplicate():
    meta, body = pick(kind="single")
    other = copy.deepcopy(meta)
    other["id"] = "inc-9999"
    assert [f.rule for f in audit([(meta, body), (other, body)], SPEC)] == ["A16"]


def test_a17_kpi_cannot_fall_less_than_the_click_stage():
    meta, body = pick(kind="single", stage="click_share")
    meta["facts"].update(
        stage_2=KPI_STAGE, baseline_rate_2="9.1", change_percent_2="5", observed_rate_2="8.65", setting_2="android_share"
    )
    assert "A17" in rules_hit(meta, body)


# ---- the shared rules agree with the specification and the tuned detector ---------------------------------------------------


def test_stage_baselines_come_from_the_spec():
    base = stage_baselines()
    assert base["checkout_completion"] == pytest.approx(88.0) and base["click_share"] == pytest.approx(65.0)
    assert base[KPI_STAGE] == pytest.approx(9.1)


@pytest.mark.parametrize(
    ("categories", "change", "table"),
    [  # docs/detector-tuning.md: whole shop 20/30/50 -> 15/12/10 min; apparel 41/24/16; toys 79/45/27
        (("home", "apparel", "electronics", "beauty", "toys"), 20, 15),
        (("home", "apparel", "electronics", "beauty", "toys"), 50, 10),
        (("apparel",), 20, 41),
        (("apparel",), 50, 16),
        (("toys",), 30, 45),
        (("toys",), 50, 27),
    ],
)
def test_detection_time_model_matches_the_tuning_table(categories, change, table):
    assert expected_detect_minutes(SPEC, "click_share", change, categories) == pytest.approx(table, rel=0.45)


def test_stage_monitors_match_the_tuning_table():
    assert expected_detect_minutes(SPEC, "checkout_completion", 20, ()) == pytest.approx(11, rel=0.3)
    assert expected_detect_minutes(SPEC, "checkout_start", 50, ()) == pytest.approx(7, rel=0.3)


def test_reachable_ranges_and_stages_follow_the_spec_text():
    assert reachable(SPEC, "inventory") == (10, 40) and reachable(SPEC, "traffic_mix") == (10, 27)
    assert cause_stage(SPEC, "price_promo", "promo_code_leave_share") == "checkout_completion"
    assert cause_stage(SPEC, "price_promo", "price_multiplier") == "cart_per_click"
    assert cause_stages(SPEC, "latency") == {"click_share"}


# ---- generator invariants ---------------------------------------------------------------------------------------------------


def test_no_card_pairs_a_traffic_mix_with_a_click_or_cart_cause():
    for card in cards(SPEC):
        if card.kind == "multi" and "traffic_mix" in card.causes:
            other = card.facts["stage"] if card.causes[0] != "traffic_mix" else card.facts["stage_2"]
            assert other in {"checkout_start", "checkout_completion"}, card.id


def test_every_multi_card_has_two_distinct_stages_and_both_actions():
    for card in (c for c in cards(SPEC) if c.kind == "multi"):
        assert card.facts["stage"] != card.facts["stage_2"]
        for cause in card.causes:
            action = SPEC.causes.cause[cause].action
            assert action is None or action in card.corrective_action


def test_the_ruled_out_cause_never_shares_the_stage_that_fell():
    for card in cards(SPEC):
        decoy = card.ruled_out.split(":")[0]
        fell = {card.facts["stage"], card.facts.get("stage_2", card.facts["stage"])}
        assert not cause_stages(SPEC, decoy) & fell, card.id


def test_similarity_index_applies_the_checkers_sixty_percent_rule():
    a = shingles("one two three four five six seven eight nine ten eleven twelve")
    index = SimilarityIndex()
    index.add("a", a)
    assert index.collides(shingles("one two three four five six seven eight nine ten eleven thirteen")) == "a"
    assert index.collides(shingles("alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu")) is None
    assert too_similar(a, a) and not too_similar(a, shingles("completely different words in another order entirely"))


# Report-only rules (review M4): they count contradictions in the text and never fail the audit


def report_hit(meta, body):
    return {finding.rule for finding in report_only([(meta, body)], SPEC)}


def test_report_only_counts_on_the_committed_records_and_no_blocker():
    found = report_only(RECORDS, SPEC)
    counts = {rule: sum(f.rule == rule for f in found) for rule in REPORT_RULES}
    assert counts == {"R1": 50, "R2": 128, "R3": 41}
    assert {f.severity for f in found} == {"report"} and audit(RECORDS, SPEC) == []


def test_r1_alert_after_the_dip_recovered():
    meta, body = pick(kind="transient")
    meta["facts"]["detect_minutes"], meta["facts"]["dip_minutes"] = "14", "7"
    assert "R1" in report_hit(meta, body)
    meta["facts"]["detect_minutes"] = "5"
    assert "R1" not in report_hit(meta, body)


def test_r2_baseline_set_against_the_new_figures():
    meta, body = pick(kind="single")
    assert "R2" not in report_hit(meta, body.replace("set against the new figures", "taken from the week before"))
    assert "R2" in report_hit(meta, body + "\n- the baseline for the slice was set against the new figures at click share.\n")


def test_r3_multi_cause_inventory_over_the_whole_shop():
    meta, body = next((copy.deepcopy(m), b) for m, b in RECORDS if m["kind"] == "multi" and "inventory" in m["causes"])
    meta["categories"] = list(SPEC.shop.mix.category)
    assert "R3" in report_hit(meta, body)
    meta["categories"] = meta["categories"][:2]
    assert "R3" not in report_hit(meta, body)
