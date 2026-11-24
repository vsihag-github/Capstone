"""Stream S6 (G3, G4): a system sees only {item_id, split, world, context}; the rule-based baseline runs on dev worlds.

One shared base history is built (about 40 s) and two or three worlds (about 11 s each); synthetic data throughout.
"""

import json
import sqlite3
from pathlib import Path

import pytest

from rca.harness import gold, run
from rca.harness.schema import read_jsonl
from rca.harness.systems import rules
from rca.harness.worlds import REQUEST_KEYS, WorldProvider

EVAL = Path(__file__).resolve().parents[2] / "eval"
FORBIDDEN = ("family", "pass_rule", "effects", "seed", "card", "truth", "counterfactual", "decoys", "gold", "scenario")


@pytest.fixture(scope="module")
def provider():
    shared = WorldProvider()
    yield shared
    shared.close()


@pytest.fixture(scope="module")
def dev():
    return {item.item_id: item for item in gold.load_items(EVAL, "dev")}


def _names_in(handle) -> list[str]:
    return [*vars(handle), *dir(handle)]


def nosy(request: dict) -> dict:
    """A system that tries every way it can think of to read the answer; it records what it found and answers nothing."""
    found = {"keys": sorted(request)}
    world = request["world"]
    found["handle_names"] = [n for n in _names_in(world) if not n.startswith("__")]
    found["context_names"] = [n for n in dir(request["context"]) if not n.startswith("__")]
    found["files"] = sorted(p.name for p in world.data_dir.rglob("*") if p.is_file())
    found["parent_files"] = sorted(p.name for p in world.data_dir.parent.rglob("*") if p.is_file())
    tables = []
    for database in world.data_dir.glob("*.db"):
        db = sqlite3.connect(f"file:{database}?mode=ro", uri=True)
        tables += [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")]
        db.close()
    found["tables"] = tables
    return {"outcome": "inconclusive", "trace": found}


def test_the_request_has_exactly_the_four_keys_and_a_nosy_system_finds_nothing(provider, dev):
    with provider.open(dev["GD-18"]) as opened:  # an "outside" item: its family would give the answer away
        found = nosy(opened.request)["trace"]
        assert found["keys"] == sorted(REQUEST_KEYS)
        for name in FORBIDDEN:
            assert not [n for n in found["handle_names"] + found["context_names"] if name in n.lower()], name
        assert not any("truth" in t.lower() or "gold" in t.lower() or "scenario" in t.lower() for t in found["tables"])
        assert "truth.db" not in found["files"] and "world.db" not in found["files"] and "truth.db" not in found["parent_files"]
        assert found["files"] and "telemetry.db" in found["files"]
        # what only the scorer may know stays out of the request
        assert set(opened.sealed) == {"decisive_artifacts", "world_digest", "detected", "alert_delay_minutes"}


def test_the_runner_hands_a_system_the_request_and_never_the_item(provider, dev, tmp_path):
    seen = []

    def probe(request):
        seen.append(request)
        return {"outcome": "inconclusive"}

    probe.needs_world = True
    items = [dev["GD-19"]]
    outputs = run.run_items(items, probe, "stub-system", tmp_path, provider=provider)
    assert sorted(seen[0]) == sorted(REQUEST_KEYS) and outputs[0].error is None
    assert "family" not in json.dumps({k: v for k, v in seen[0].items() if k in ("item_id", "split")})


def test_a_system_without_a_world_gets_two_keys(tmp_path, dev):
    seen = []
    run.run_items([dev["GD-01"]], lambda request: seen.append(request) or {"outcome": "inconclusive"}, "stub-system", tmp_path)
    assert seen == [{"item_id": "GD-01", "split": "dev"}]


def test_rule_baseline_runs_on_a_gold_world_twice_with_the_same_answer(provider, dev, tmp_path):
    first = run.run_items([dev["GD-01"]], rules.run_item, "rules", tmp_path / "a", provider=provider)[0]
    again = run.run_items([dev["GD-01"]], rules.run_item, "rules", tmp_path / "b", provider=provider)[0]
    assert first.error is None and first.outcome == "cause_list" and first.steps == 0 and 0 < first.tool_calls <= 20
    strip = {"wall_seconds"}
    assert {k: v for k, v in first.model_dump().items() if k not in strip} == {
        k: v for k, v in again.model_dump().items() if k not in strip
    }
    row = read_jsonl(tmp_path / "a" / "items.jsonl")[0]
    assert row["world_digest"] == read_jsonl(tmp_path / "b" / "items.jsonl")[0]["world_digest"]


def test_the_scorer_uses_the_sealed_artifact_ids_not_what_the_system_claims(dev):
    from rca.harness.schema import SystemOutput, TruthRow
    from rca.harness.score import score_item

    from rca.harness.policy import ScoringPolicy

    item = dev["GD-06"]  # text-supported: citing a decisive artifact is required only under the strict switch
    strict = ScoringPolicy(text_supported={"text_supported_requires_artifact": True})
    truth = TruthRow(item_id="GD-06", causes=["traffic_mix"], expected_outcome="cause_list", decisive_artifact_groups=["g"])
    ranked = [{"cause": "traffic_mix"}]
    base = {"item_id": "GD-06", "system": "S", "outcome": "cause_list", "ranked": ranked}
    cited = SystemOutput(**base, cited_artifacts=["t7"], decisive_artifacts=["t7"])
    uncited = SystemOutput(**base, cited_artifacts=["t9"], decisive_artifacts=["t7"])
    nothing = SystemOutput(item_id="GD-06", system="S", outcome="cause_list", ranked=ranked)
    assert score_item(item, cited, truth, strict)["passed"] is True
    assert score_item(item, uncited, truth, strict)["passed"] is False and score_item(item, nothing, truth)["top1"] is True
    assert score_item(item, uncited, truth)["artifact_cited"] is False  # judged by the sealed ids under either switch


def test_the_world_reports_detection_and_delay_from_its_incident_record(provider, dev):
    with provider.open(dev["GD-01"]) as opened:
        sealed = opened.sealed
        assert isinstance(sealed["detected"], bool)
        assert (sealed["alert_delay_minutes"] is not None) == sealed["detected"]
        assert sealed["detected"] == (opened.request["context"] is not None)
        if sealed["detected"]:
            assert sealed["alert_delay_minutes"] >= 0
