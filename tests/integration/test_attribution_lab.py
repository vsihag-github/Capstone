# ruff: noqa: E501
"""T8 on the Lab grid: share error and dominant-cause accuracy against counterfactual (Shapley) shares.

Synthetic data from the real simulator (Lab, volume_scale 3.0, one seed). For each pair of faults: a control run, each fault alone
and both together; truth v(S) = 1 - (orders per started session with S) / (the control's), Shapley split; the estimator sees only the
stage rates and the mix share of the pair run against the control. The cause set given to the estimator is the true one, so this
measures the share estimator, not the verdict.
"""

from collections import defaultdict

import pytest

from rca.agent.attribution import NOT_DETERMINED, Footprint, attribute
from rca.calibration.measure import Lab, rates, sums
from rca.core.spec import load_spec

SPEC = load_spec()
INC = {i.id: i for i in SPEC.checklist.incident}
STAGES = {
    "click": "click_share",
    "add_to_cart": "cart_per_click",
    "checkout_start": "checkout_start",
    "checkout_completion": "checkout_completion",
}


def fault(incident: str, index: int, **knobs):
    f = INC[incident].faults[index]
    return f.model_copy(update={"knobs": {**f.knobs, **knobs}}) if knobs else f


FAULTS = {
    "ranking": fault("CL-01", 0), "ranking_mild": fault("CL-06", 0), "inventory": fault("CL-06", 1),
    "inventory_mild": fault("CL-06", 1, unavailable_share=0.6), "latency": fault("CL-07", 0), "latency_strong": fault("CL-05", 0),
    "price": fault("CL-07", 1), "price_code": fault("CL-13", 1), "delivery": fault("CL-13", 0), "payment": fault("CL-12", 0),
    "payment_mild": fault("CL-12", 0, primary_failure_share=0.15), "mix": fault("CL-03", 0),
}  # fmt: skip
PAIRS = [
    ("ranking", "inventory"), ("ranking_mild", "inventory"), ("latency", "price"), ("latency_strong", "price"),
    ("delivery", "price_code"), ("payment", "delivery"), ("payment_mild", "delivery"), ("ranking", "payment"),
    ("inventory", "delivery"), ("latency", "delivery"), ("mix", "payment"), ("mix", "delivery"), ("ranking", "mix"),
    ("inventory", "payment_mild"), ("latency", "payment"), ("price", "delivery"),
]  # fmt: skip
SAME_STAGE = [("ranking", "latency"), ("inventory", "price"), ("ranking_mild", "latency_strong"), ("inventory_mild", "price")]
TARGET_MAE, TARGET_DOMINANT = 0.10, 0.90  # EVAL_PLAN: share MAE <= 0.10, dominant cause correct >= 90%


def cells(sink, first, last):
    out = defaultdict(lambda: [0, 0])
    for (minute, cell), c in sink.minutes.items():
        if first <= minute < last:
            out[cell][0] += c["sess_started"]
            out[cell][1] += c["sess_atc"]
    return out


def mix_share(control, faulty, first, last):
    a, b = cells(control, first, last), cells(faulty, first, last)
    n0, n1 = sum(v[0] for v in a.values()), sum(v[0] for v in b.values())
    keys = [c for c in a if a[c][0] and b[c][0]]
    w0, w1 = {c: a[c][0] / n0 for c in keys}, {c: b[c][0] / n1 for c in keys}
    r0, r1 = {c: a[c][1] / a[c][0] for c in keys}, {c: b[c][1] / b[c][0] for c in keys}
    total = sum(w1[c] * r1[c] - w0[c] * r0[c] for c in keys)
    base = sum(w0[c] * r0[c] for c in keys)
    return None if abs(total) < 0.01 * base else sum((w1[c] - w0[c]) * r0[c] for c in keys) / total


@pytest.fixture(scope="module")
def grid(real_catalog_path):
    lab = Lab(SPEC, real_catalog_path)
    control = lab.simulate()[0]
    template = INC["CL-06"]

    def run(names):
        incident = template.model_copy(update={"faults": [FAULTS[n] for n in names]})
        sink, start = lab.simulate(incident)
        return sink, lab.window(incident, start)

    def conv(c):
        return c["ev_orders"] / c["sess_started"]

    rows = []
    for a, b in PAIRS + SAME_STAGE:
        both, (first, last) = run([a, b])
        v = {n: 1 - conv(sums(run([n])[0], first, last)) / conv(sums(control, first, last)) for n in (a, b)}
        v_ab = 1 - conv(sums(both, first, last)) / conv(sums(control, first, last))
        truth_a = ((v[a] + v_ab - v[b]) / 2) / v_ab
        r0, r1 = rates(sums(control, first, last)), rates(sums(both, first, last))
        fp = Footprint(
            {s: r1[m] for s, m in STAGES.items()},
            {s: r0[m] for s, m in STAGES.items()},
            {},
            mix_share(control, both, first, last),
        )
        causes = [FAULTS[a].cause, FAULTS[b].cause]
        rows.append((a, b, truth_a, attribute(SPEC, causes, fp), causes))
    return rows


def test_share_error_and_dominant_cause_accuracy_on_the_lab_grid(grid, capsys):
    determined = [r for r in grid if (r[0], r[1]) in PAIRS]
    errors, hits = [], 0
    for a, b, truth_a, att, (ca, cb) in determined:
        assert att.shares[ca] is not None and att.shares[cb] is not None, (a, b)
        errors += [abs(att.shares[ca] - truth_a), abs(att.shares[cb] - (1 - truth_a))]
        truth_top = ca if truth_a > 0.5 else cb
        hits += att.dominant == truth_top
    mae, accuracy = sum(errors) / len(errors), hits / len(determined)
    with capsys.disabled():
        print(f"\nT8 Lab grid: {len(determined)} pairs, share MAE {mae:.3f}, dominant-cause accuracy {accuracy:.2f}")
    assert mae <= TARGET_MAE and accuracy >= TARGET_DOMINANT


def test_same_stage_pairs_are_not_determined_and_give_no_share(grid):
    same = [r for r in grid if (r[0], r[1]) in SAME_STAGE]
    assert len(same) == 4
    for _, _, _, att, causes in same:
        assert att.status == NOT_DETERMINED and all(att.shares[c] is None for c in causes) and att.groups
