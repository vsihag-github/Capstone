"""T5: the freeze writes gold, sealed truth and a manifest; its hash is recomputed; the tag script only dry-runs."""

import importlib.util
import json
import subprocess
from pathlib import Path

import pytest

from rca.core.spec import load_spec
from rca.harness import freeze as fz


def sibling(name: str):
    """A sibling test module, loaded by path (the unit folder is not a package)."""
    path = Path(__file__).with_name(f"{name}.py")
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


items = sibling("test_harness_gold_items")
CORPUS, GOLDS, TRUTH = items.CORPUS, items.GOLDS, items.TRUTH
SPEC = load_spec()
SPLITS = {s: [TRUTH[g.id] for g in GOLDS if g.split == s] for s in ("dev", "heldout")}


@pytest.fixture(scope="module")
def frozen(tmp_path_factory):
    out = tmp_path_factory.mktemp("eval")
    return out, fz.freeze(out, SPEC, SPLITS, CORPUS)


def test_the_files_and_counts(frozen):
    out, manifest = frozen
    assert set(manifest["files"]) == {
        "gold/incidents.jsonl", "gold/followups.jsonl", "gold/refusals.jsonl", "gold/retrieval.jsonl", "gold/guardrail.jsonl",
        "truth/incidents.jsonl", "truth/followup_answers.jsonl", "truth/retrieval_relevance.jsonl",
    }  # fmt: skip
    assert manifest["counts"]["gold/incidents.jsonl"] == 80 and manifest["counts"]["truth/incidents.jsonl"] == 80
    assert (manifest["counts"]["gold/followups.jsonl"], manifest["counts"]["gold/retrieval.jsonl"]) == (30, 80)
    assert (manifest["counts"]["gold/refusals.jsonl"], manifest["counts"]["gold/guardrail.jsonl"]) == (30, 35)
    assert manifest["synthetic"] is True


def test_answers_are_sealed_in_truth_and_not_in_gold(frozen):
    out, _ = frozen
    follow = [json.loads(x) for x in (out / "gold/followups.jsonl").read_text().splitlines()]
    assert all(row["data"] == {} for row in follow)
    answers = [json.loads(x) for x in (out / "truth/followup_answers.jsonl").read_text().splitlines()]
    assert len(answers) == 30 and {a["answer"]["expected"] for a in answers} >= {"abstain", "cite_tools", "ruled_out"}
    retrieval = [json.loads(x) for x in (out / "gold/retrieval.jsonl").read_text().splitlines()]
    assert all("relevance" not in json.dumps(r["data"]) for r in retrieval)


def test_the_hash_is_recomputed_and_any_change_is_caught(frozen, tmp_path):
    out, manifest = frozen
    assert fz.verify(out) == manifest["root_hash"] and len(manifest["root_hash"]) == 64
    copy = tmp_path / "copy"
    for name in manifest["files"]:
        (copy / name).parent.mkdir(parents=True, exist_ok=True)
        (copy / name).write_bytes((out / name).read_bytes())
    (copy / "MANIFEST.json").write_bytes((out / "MANIFEST.json").read_bytes())
    assert fz.verify(copy) == manifest["root_hash"]
    target = copy / "truth/incidents.jsonl"
    target.write_bytes(target.read_bytes().replace(b"ranking", b"latency", 1))
    with pytest.raises(fz.FreezeError, match="truth/incidents.jsonl"):
        fz.verify(copy)
    target.write_bytes((out / "truth/incidents.jsonl").read_bytes())
    (copy / "gold/extra.jsonl").write_text("{}\n")  # an added file also breaks the root hash
    with pytest.raises(fz.FreezeError):
        fz.verify(copy)


def test_the_freeze_is_deterministic_and_never_overwrites(frozen, tmp_path):
    _, manifest = frozen
    again = fz.freeze(tmp_path / "again", SPEC, SPLITS, CORPUS)
    assert again["root_hash"] == manifest["root_hash"]
    with pytest.raises(fz.FreezeError, match="already holds"):
        fz.freeze(tmp_path / "again", SPEC, SPLITS, CORPUS)


def test_a_set_that_breaks_a_rule_is_refused(tmp_path):
    bad = {s: [dict(r) for r in rows] for s, rows in SPLITS.items()}
    first = next(r for r in bad["dev"] if r["family"] == "single")
    first["effect"] = {**first["effect"], "own_drop": 0.95}  # outside the reachable range: R4
    with pytest.raises(fz.FreezeError, match="R4"):
        fz.freeze(tmp_path / "bad", SPEC, bad, CORPUS)
    missing = {"dev": SPLITS["dev"][:-1], "heldout": SPLITS["heldout"]}
    with pytest.raises(fz.FreezeError, match="no truth record"):
        fz.freeze(tmp_path / "missing", SPEC, missing, CORPUS)


def test_the_tag_script_dry_runs_and_refuses_without_confirmation(frozen, monkeypatch, capsys):
    _, manifest = frozen
    calls = []
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: calls.append(a) or subprocess.CompletedProcess(a, 0))
    assert fz.create_tag(manifest["root_hash"], dry_run=True) == 0
    assert fz.create_tag(manifest["root_hash"], dry_run=False, confirmed=False) == 2
    assert calls == [] and fz.TAG == "eval-frozen-v1" and manifest["root_hash"] in capsys.readouterr().out
    assert fz.tag_command(manifest["root_hash"])[:4] == ["git", "tag", "-a", "eval-frozen-v1"]
    assert fz.create_tag(manifest["root_hash"], dry_run=False, confirmed=True) == 0 and len(calls) == 1


def test_the_committed_frozen_set_matches_its_manifest():
    """Once `eval/` has been frozen and committed, its hash is checked on every run; before that, there is nothing to check."""
    out = Path(fz.DEFAULT_OUT)
    if not (out / "MANIFEST.json").exists():
        pytest.skip("eval/ has not been frozen yet")
    assert len(fz.verify(out)) == 64
