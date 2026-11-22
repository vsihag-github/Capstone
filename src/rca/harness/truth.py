"""Counterfactual truth for the gold incidents (EVAL_PLAN 1.3, task T3). Sealed: only the harness imports this.

Every gold incident gets a truth record: its cause set and outcome class (from the injected faults) and the measured effect of
each cause. A compound incident (two causes) also gets cause shares from counterfactual re-runs with the same seed and window: the
control (no fault), each cause alone, and both. With `v(S) = 1 - (orders / started sessions)_S / (...)_control` over the window:

    Shapley   phi_A = (v(A) + v(AB) - v(B)) / 2,  share_A = phi_A / v(AB)     (the two shares sum to 1)
    alone     share_A = v(A) / (v(A) + v(B))                                  (also sums to 1; stored beside Shapley)

The measure is end-to-end orders per started session, not the Lab's `kpi` (click share x cart per click), which does not move for
checkout-stage causes. Shares are averaged over three Lab seeds; the spread across seeds is stored (it is the noise floor: shares
cannot be scored more tightly than it). A pair whose causes share a home stage cannot be split from aggregate telemetry; it is
marked `not_determined` and is scored on abstention, never on share error.

`python -m rca.harness.truth --split dev --base DIR` writes truth for a split (about 11 minutes for both; no model).
"""

import argparse
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from rca.calibration.measure import Lab, sums
from rca.core.spec import Spec, load_spec
from rca.core.spec.incidents import Incident
from rca.harness.generate import REACH, STAGE, GoldSpec, card_for, generate

SEEDS = (5, 6, 7)  # the Lab seeds the shares are averaged over (Appendix A used the same three)
VOLUME_SCALE = 3.0  # a larger crowd than the real one: it shrinks the noise left after the same-seed control cancels most of it
NO_DROP = 0.02  # a total drop below this is "no measurable drop": shares are not defined
TOLERANCE = 0.03  # rule R4 slack: the measured effect may sit this far outside the cause's reachable range (the noise floor)
OWN_MEASURE = {  # the measure each cause moves (the KPI does not move for the two checkout causes)
    "delivery_fee": "checkout_start",
    "payment_failure": "checkout_completion",
}


@dataclass(frozen=True)
class Run:
    orders: int
    sessions: int
    counts: dict[str, int]


def per_session(run: Run) -> float:
    return run.orders / run.sessions if run.sessions else float("nan")


def drop(control: Run, other: Run) -> float:
    """1 - (orders per started session) / (the control's): how far the end-to-end rate fell."""
    return 1 - per_session(other) / per_session(control)


def subset(incident: Incident, keep: list[int]) -> Incident:
    """The incident with only some of its faults (each keeps its own start offset, so timing is unchanged)."""
    return incident.model_copy(update={"faults": [incident.faults[i] for i in keep]})


def run_from(sink, window: tuple[str, str]) -> Run:
    counts = sums(sink, *window)
    return Run(counts["ev_orders"], counts["sess_started"], counts)


def run_of(lab: Lab, incident: Incident | None, window: tuple[str, str]) -> Run:
    return run_from(lab.simulate(incident)[0], window)


def shapley_shares(v: dict[str, float]) -> dict[str, float]:
    """Two-player Shapley shares from `v` with keys A, B, AB. Raises if the total drop is not measurable."""
    if v["AB"] < NO_DROP:
        raise ValueError("no measurable drop")
    return {"A": (v["A"] + v["AB"] - v["B"]) / 2 / v["AB"], "B": (v["B"] + v["AB"] - v["A"]) / 2 / v["AB"]}


def alone_shares(v: dict[str, float]) -> dict[str, float]:
    total = v["A"] + v["B"]
    return {"A": v["A"] / total, "B": v["B"] / total}


def same_stage(causes: list[str]) -> bool:
    stages = [STAGE[c] for c in causes]
    return len(stages) == 2 and stages[0] == stages[1] and bool(stages[0])


def lab_for(spec: Spec, catalog: Path, seed: int) -> Lab:
    return Lab(spec, catalog, VOLUME_SCALE, seed)


def compound_truth(gold: GoldSpec, spec: Spec, catalog: Path, seeds: tuple[int, ...] = SEEDS) -> dict:
    """Shares of a two-cause incident by counterfactual re-runs, averaged over `seeds` (about 10 s per seed)."""
    incident = gold.incident
    a, b = incident.faults[0].kind, incident.faults[1].kind
    per_seed = []
    for seed in seeds:
        lab = lab_for(spec, catalog, seed)
        full, start = lab.simulate(incident)
        window = lab.window(incident, start)
        control = run_of(lab, None, window)
        counts = {"AB": run_from(full, window)}
        counts["A"], counts["B"] = run_of(lab, subset(incident, [0]), window), run_of(lab, subset(incident, [1]), window)
        v = {k: drop(control, run) for k, run in counts.items()}
        record: dict = {
            "seed": seed,
            "window": list(window),
            "v": v,
            "control": control.counts,
            "runs": {k: r.counts for k, r in counts.items()},
        }
        try:
            record["shapley"], record["alone"] = shapley_shares(v), alone_shares(v)
            record["interaction"] = v["AB"] - v["A"] - v["B"]
        except ValueError:
            record["shapley"] = record["alone"] = None
        per_seed.append(record)
    usable = [r for r in per_seed if r["shapley"]]
    out: dict = {"causes": [a, b], "seeds": list(seeds), "per_seed": per_seed, "measure": "orders per started session"}
    undetermined = same_stage([a, b])
    out["same_stage"] = undetermined
    if not usable:
        out["status"] = "no_measurable_drop"
        return out
    mean = lambda key, who: round(float(np.mean([r[key][who] for r in usable])), 4)  # noqa: E731
    spread = lambda key: round(float(np.ptp([r[key]["A"] for r in usable])), 4)  # noqa: E731
    out["shapley"] = {a: mean("shapley", "A"), b: mean("shapley", "B")}
    out["alone"] = {a: mean("alone", "A"), b: mean("alone", "B")}
    out["alone_drop"] = {
        a: round(float(np.mean([r["v"]["A"] for r in usable])), 4),
        b: round(float(np.mean([r["v"]["B"] for r in usable])), 4),
    }
    out["spread"] = {"shapley": spread("shapley"), "alone": spread("alone")}
    out["total_drop"] = round(float(np.mean([r["v"]["AB"] for r in usable])), 4)
    out["status"] = "not_determined" if undetermined else "determined"
    return out


def own_drop(cause: str, measurement) -> float:
    """The drop of the measure a cause moves: its own stage (checkout causes), else the KPI (in the slice when the basis is slice)."""
    if cause in OWN_MEASURE:
        return measurement.stage_drop(OWN_MEASURE[cause])
    return measurement.kpi_drop


def effect_truth(gold: GoldSpec, lab: Lab, control) -> dict:
    """The measured effect of a one-fault incident (for rule R4): one Lab run against the shared control."""
    m = lab.measure(gold.incident, control)
    out = {
        "basis": m.basis,
        "kpi_drop": round(m.kpi_drop, 4),
        "overall": {k: round(v, 4) for k, v in m.overall.items()},
        "sessions": m.sessions,
    }
    cause = gold.incident.faults[0].cause
    if cause:
        out["own_measure"] = OWN_MEASURE.get(cause, "kpi")
        out["own_drop"] = round(own_drop(cause, m), 4)
        out["reachable"] = list(REACH[cause])
    return out


def reachable(entry: dict) -> bool:
    """Rule R4: the measured effect of the injected cause sits inside its reachable range, within the noise floor."""
    if "own_drop" not in entry:
        return True
    low, high = entry["reachable"]
    return low - TOLERANCE <= entry["own_drop"] <= high + TOLERANCE


def truth_record(gold: GoldSpec, measured: dict) -> dict:
    inc = gold.incident
    if "effect" in measured:
        effects = {inc.faults[0].kind: measured["effect"].get("own_drop", measured["effect"]["kpi_drop"])}
    else:
        effects = measured["counterfactual"].get("alone_drop", gold.effects)
    card = card_for(gold.family, inc.faults, effects, measured=True)
    record = {
        "id": gold.id, "split": gold.split, "family": gold.family, "seed": gold.seed, "causes": inc.truth.causes,
        "outcome": inc.truth.outcome, "pass_rule": inc.truth.pass_rule, "change_id": inc.change_id,
        "injected": [f.kind for f in inc.faults], "text_decisive": gold.text_decisive,
        "decisive_artifact_groups": [a.group for a in inc.artifacts if a.group.startswith("rel_")],
        "scenario_card": card.model_dump(), "spec_hash": gold.id, "provenance": gold.provenance,
    }  # fmt: skip
    record.update(measured)
    return record


def build_truth(golds: list[GoldSpec], spec: Spec, catalog: Path, progress=print) -> list[dict]:
    """The truth records of a set: counterfactual shares for the compounds, a measured effect for every other incident."""
    lab = lab_for(spec, catalog, SEEDS[0])
    control = lab.simulate()
    out = []
    for gold in golds:
        if gold.family == "compound":
            measured = {"counterfactual": compound_truth(gold, spec, catalog)}
        else:
            measured = {"effect": effect_truth(gold, lab, control)}
        out.append(truth_record(gold, measured))
        progress(f"truth {gold.id} ({gold.family})")
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Write the counterfactual truth of a gold split (JSON lines)")
    parser.add_argument("--split", choices=["dev", "heldout"], required=True)
    parser.add_argument("--base", type=Path, required=True, help="a base history folder (its catalog.db is used)")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    spec = load_spec()
    records = build_truth(generate(spec, args.split), spec, args.base / "catalog.db")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in records), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
