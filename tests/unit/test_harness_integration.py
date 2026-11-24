"""Stream S6: S1's frozen gold set read by S3's harness (G1), one root-hash convention (G2). Real `eval/`, nothing rebuilt."""

import json
import shutil
from pathlib import Path

import pytest

from harness_fixtures import make_config, tags
from rca.harness import freeze, gold, guards
from rca.harness.schema import root_hash

EVAL = Path(__file__).resolve().parents[2] / "eval"
FROZEN_ROOT = "b942c9297a4a5122ea72e15b360ae9526c3584007ea230e9cdf445eb26b5ba36"


def test_the_frozen_root_hash_is_untouched_and_verifies():
    assert freeze.verify(EVAL) == FROZEN_ROOT == guards.verify_manifest(EVAL)


def test_all_80_incidents_load_with_the_harness_names():
    dev, held = gold.load_items(EVAL, "dev"), gold.load_items(EVAL, "heldout")
    assert (len(dev), len(held)) == (20, 60)
    assert {i.family for i in dev + held} <= set(gold.FAMILY_MAP.values())
    assert {i.pass_rule for i in dev + held} == {"top1_is_cause", "multi_top3", "label"}
    truth = gold.load_truth(EVAL)
    assert len(truth) == 80 and {i.item_id for i in dev + held} == set(truth)


def test_family_and_pass_rule_agree_between_gold_and_truth_rows():
    truth = {json.loads(line)["id"]: json.loads(line) for line in (EVAL / "truth/incidents.jsonl").read_text().splitlines()}
    for item in gold.load_items(EVAL, "dev") + gold.load_items(EVAL, "heldout"):
        assert truth[item.item_id]["pass_rule"] == item.pass_rule
        assert gold.FAMILY_MAP[truth[item.item_id]["family"]] == item.family


def test_expected_outcomes_follow_the_family():
    items = {i.item_id: i for i in gold.load_items(EVAL, "dev") + gold.load_items(EVAL, "heldout")}
    for item_id, row in gold.load_truth(EVAL).items():
        family = items[item_id].family
        if family in ("single_numeric", "single_text", "compound"):
            assert row.expected_outcome == "cause_list" and row.causes
        if family == "transient":
            assert row.expected_outcome == "no_confirmed_drop"
        if family in ("outside", "missing"):
            assert row.expected_outcome == "inconclusive"


def test_compound_shares_come_from_the_counterfactual_and_sum_to_one():
    compounds = [t for t in gold.load_truth(EVAL).values() if len(t.causes) == 2 and t.shares]
    assert compounds
    for truth in compounds:
        assert sum(truth.shares.values()) == pytest.approx(1.0, abs=0.01) and set(truth.shares) == set(truth.causes)


def test_text_decisive_items_carry_their_artifact_groups():
    groups = {t.item_id: t.decisive_artifact_groups for t in gold.load_truth(EVAL).values()}
    items = {i.item_id: i for i in gold.load_items(EVAL, "dev") + gold.load_items(EVAL, "heldout")}
    assert all(bool(groups[k]) == (v.family == "single_text") for k, v in items.items())


def test_80_retrieval_queries_load_with_their_rules():
    queries = gold.load_queries(EVAL)
    assert len(queries) == 80 and sum(q.subtype == "generated" for q in queries) == 50
    generated = [q for q in queries if q.subtype == "generated"]
    assert all(q.structured and q.text for q in generated)
    assert all(q.cause_set or q.cause_less for q in generated)
    assert all(q.pending_labels for q in queries if q.subtype == "free")


# --- G2 -------------------------------------------------------------------------------------------------------------------


def test_schema_root_hash_is_the_freeze_convention():
    manifest = json.loads((EVAL / "MANIFEST.json").read_text())
    assert root_hash(manifest["files"]) == manifest["root_hash"]


def test_tag_text_written_by_the_freeze_script_is_understood():
    message = freeze.tag_command(FROZEN_ROOT)[5]
    assert guards.tag_value(message, "root_hash") == FROZEN_ROOT
    assert guards.tag_value("x\nroot_hash: " + "a" * 64, "root_hash") == "a" * 64


@pytest.fixture
def copy(tmp_path):
    target = tmp_path / "eval"
    shutil.copytree(EVAL, target)
    return target


def _acquire(eval_dir, tmp_path, tag_root=FROZEN_ROOT):
    config = tmp_path / "config.json"
    cfg = make_config(config)
    reader = {"eval-frozen-v1": freeze.tag_command(tag_root)[5], "rules-frozen-v1": f"config_hash: {cfg}"}.get
    return guards.acquire_heldout(eval_dir, tmp_path / "runs", "rules", config_file=config, confirmed_by="me", tag_reader=reader)


def test_the_guard_accepts_s1s_real_manifest_and_tag_text(copy, tmp_path):
    assert _acquire(copy, tmp_path) == 1


def test_the_guard_refuses_a_tampered_file_a_new_file_and_a_wrong_tag(copy, tmp_path):
    with pytest.raises(guards.HeldOutRefused, match="differs from its manifest"):
        (copy / "gold/incidents.jsonl").write_text((copy / "gold/incidents.jsonl").read_text().replace("GD-01", "GD-99", 1))
        _acquire(copy, tmp_path)


def test_the_guard_refuses_a_hash_that_is_not_the_tags(copy, tmp_path):
    with pytest.raises(guards.HeldOutRefused, match="not the one in the tag"):
        _acquire(copy, tmp_path, tag_root="0" * 64)


def test_the_guard_refuses_an_extra_frozen_file(copy, tmp_path):
    (copy / "gold" / "extra.jsonl").write_text("{}\n")
    with pytest.raises(guards.HeldOutRefused, match="differs from its manifest"):
        _acquire(copy, tmp_path)


def test_tags_helper_still_works_with_the_plain_convention():
    assert guards.tag_value(tags("a" * 64, "b" * 64)("eval-frozen-v1"), "root_hash") == "a" * 64
