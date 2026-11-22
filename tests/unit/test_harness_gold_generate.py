"""T1/T2: the generator makes the planned sets deterministically; a gold world rebuilds byte for byte and the detector raises it."""

from collections import Counter
from pathlib import Path

import pytest

from rca.core.spec import load_spec
from rca.harness.generate import CAUSES, REACH, STAGE, generate, plan_for

SPEC = load_spec()
SETS = {split: generate(SPEC, split) for split in ("dev", "heldout")}


@pytest.mark.parametrize("split", ["dev", "heldout"])
def test_the_set_has_the_planned_families(split):
    plan, got = plan_for(SPEC, split), Counter(g.family for g in SETS[split])
    assert len(SETS[split]) == plan.size
    assert got["single"] + got["text_decisive"] == plan.single_per_cause * len(CAUSES)
    assert got["text_decisive"] == plan.text_decisive
    assert (got["compound"], got["outside"], got["transient"], got["evidence_missing"]) == (
        plan.multi, plan.outside, plan.transient, plan.missing,
    )  # fmt: skip
    per_cause = Counter(g.causes[0] for g in SETS[split] if g.family in ("single", "text_decisive"))
    assert set(per_cause.values()) == {plan.single_per_cause}


def test_the_sizes_are_the_eval_plan_sizes():
    assert [len(SETS["dev"]), len(SETS["heldout"])] == [20, 60]
    held = Counter(g.family for g in SETS["heldout"])
    assert (held["outside"], held["transient"], held["evidence_missing"]) == (6, 6, 8)


def test_generation_is_deterministic():
    assert generate(SPEC, "heldout") == SETS["heldout"]


def test_fingerprints_and_ids_are_unique_and_outside_the_other_ranges():
    every = [g for split in SETS.values() for g in split]
    prints = [g.incident.fingerprint() for g in every]
    assert len(set(prints)) == len(prints)
    assert len({g.id for g in every}) == len(every) and len({g.seed for g in every}) == len(every)
    scripted = {i.change_id for i in SPEC.checklist.incident}
    changes = {g.incident.change_id for g in every}
    assert not changes & scripted
    for g in every:
        lo, hi = SPEC.generator.ids["tuning" if g.split == "dev" else "heldout"]
        assert lo <= int(g.incident.change_id[3:]) <= hi


def test_must_include_pairs_and_the_same_stage_cap():
    pairs = {frozenset(g.causes) for g in SETS["heldout"] if g.family == "compound"}
    for pair in SPEC.generator.common.must_include_pairs:
        assert frozenset(pair.split("+")) in pairs
    for split in SETS.values():
        same = [g for g in split if g.family == "compound" and len({STAGE[c] for c in g.causes}) == 1 and STAGE[g.causes[0]]]
        assert len(same) <= SPEC.generator.common.same_stage_pairs_max


def test_the_requested_effects_are_inside_the_reachable_range():
    for g in (x for s in SETS.values() for x in s):
        for cause, effect in g.effects.items():
            if cause in REACH:
                assert REACH[cause][0] <= effect <= REACH[cause][1], (g.id, cause, effect)


def test_decoys_are_close_but_outside_the_alignment_window():
    close = SPEC.generator.common.decoy_min_minutes_before
    for g in (x for s in SETS.values() for x in s):
        assert all(d.minutes_before_onset >= close for d in g.incident.decoys)


# ------------------------------------------------------------------------------- the world (slow: about 1.5 minutes)
@pytest.fixture(scope="module")
def base(tmp_path_factory):
    from rca.harness.snapshot import build_base

    return build_base(tmp_path_factory.mktemp("gold-base") / "base", SPEC)


def test_a_gold_incident_rebuilds_byte_identically_and_the_detector_raises_it(base):
    from rca.harness.snapshot import throwaway

    gold = next(g for g in SETS["dev"] if g.family == "single")
    with throwaway(gold, base, SPEC) as first:
        folder = first.folder
        assert first.incidents, "the detector must raise the injected incident"
        assert (folder / "truth.db").exists()
    assert not folder.exists(), "the world is throwaway"
    with throwaway(gold, base, SPEC) as second:
        assert second.digest == first.digest
        assert [i["opened_at"] for i in second.incidents] == [i["opened_at"] for i in first.incidents]
    other = next(g for g in SETS["dev"] if g.family == "compound")
    with throwaway(other, base, SPEC) as third:
        assert third.digest != first.digest
    assert isinstance(base, Path)
