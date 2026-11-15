"""`rca calibrate` (plan step 3, section 6): tune the shoppers until faults land at their targets, and show that they do.

1. (`--resolve`) Re-derive the global sensitivities from the incidents that anchor them: patience from CL-05 (50%), the relevance
   exponent from CL-01 (50%), the delivery fee sensitivity from "tripling the fee cuts checkout starts by 25%".
2. Solve the checkout-start scale so a simulated day's start rate is the specification's.
3. Check the baseline (click share, cart per click, KPI), then every scripted incident against its target, and print the table.
4. Write `spec/calibration.toml` and `docs/calibration.md` (not with `--check`).

The knob values of the incidents are not changed here: they are adjusted in `spec/incidents/checklist.toml`, and this tool says
whether they land. A target that cannot be met is reported, never hidden.
"""

import sys
from dataclasses import dataclass
from pathlib import Path

from rca.calibration.measure import Lab, Measurement, rates, sums
from rca.calibration.solve import Unreachable, calibrated, kpi_goal, solve_sensitivity, stage_goal, with_knob
from rca.core.spec import Spec, default_spec_dir, load_spec
from rca.core.spec.calibration import CalibrationSpec
from rca.core.spec.incidents import Incident

TOLERANCE = 0.03  # an incident must land within 3 points of its target
BASELINE_TOLERANCE = {"click_share": 0.005, "cart_per_click": 0.005, "kpi": 0.002}  # the plan's: 0.5, 0.5 and 0.2 points
START_TOLERANCE = 0.002
ANCHORS = ("CL-05", "CL-01")  # the incidents that fix patience and the relevance exponent


@dataclass(frozen=True)
class Row:
    label: str
    title: str
    basis: str
    target: str
    measured: str
    ok: bool
    footprint: str  # the drop of each funnel measure across the shop, for a reader to see where the fault bites
    note: str = ""


def solve_start_scale(spec: Spec, catalog: Path, hours: int = 24) -> tuple[Spec, dict[str, float]]:
    """The spec with `checkout_start_scale` set so a simulated day's checkout starts per cart equal the specification's share."""
    target, scale, measured = spec.shop.scale.checkout_start_share, spec.calibration.checkout_start_scale, {}
    for _ in range(5):
        candidate = calibrated(spec, checkout_start_scale=scale)
        sink, _ = Lab(candidate, catalog, volume_scale=1.0, hours=hours).simulate()
        measured = rates(sums(sink, "0", "9"))
        if abs(measured["checkout_start"] - target) <= START_TOLERANCE:
            return candidate, measured
        scale *= target / measured["checkout_start"]
    return calibrated(spec, checkout_start_scale=scale), measured


def resolve_sensitivities(spec: Spec, catalog: Path, out=print) -> Spec:
    """Re-derive patience, the relevance exponent and the delivery fee sensitivity from their anchors (a slow search)."""
    incidents = {i.id: i for i in spec.checklist.incident}
    lab = Lab(spec, catalog)
    steps = [
        ("patience_scale_ms", incidents["CL-05"], kpi_goal, incidents["CL-05"].target_kpi_drop, 100, 1500),
        ("relevance_exponent", incidents["CL-01"], kpi_goal, incidents["CL-01"].target_kpi_drop, 1, 8),
        ("delivery_fee_sensitivity", tripled_fee(incidents["CL-13"]), stage_goal("checkout_start"), 0.25, 0.3, 5),
    ]
    for name, incident, goal, target, low, high in steps:
        solution = solve_sensitivity(lab, name, incident, goal, target, low, high)
        out(f"  {name} = {solution.value:.4g} (reached {solution.reached:.3f} for a target of {target})")
        spec = calibrated(spec, **{name: round(solution.value, 4)})
        lab = lab.with_spec(spec)
    return spec


def tripled_fee(incident: Incident) -> Incident:
    """CL-13's delivery fault with only the fee tripled (4 to 12) at the normal threshold: the plan's anchor for `k`."""
    only_fee = with_knob(with_knob(incident, 0, "free_delivery_threshold", 50), 0, "delivery_fee", 12)
    return only_fee.model_copy(update={"faults": only_fee.faults[:1], "target_stage_drop": {"checkout_start": 0.25}})


def incident_row(incident: Incident, measurement: Measurement) -> Row:
    stages = incident.target_stage_drop
    if stages:
        target = ", ".join(f"{name.replace('checkout_', '')} {value:.0%}" for name, value in stages.items())
        measured = ", ".join(f"{name.replace('checkout_', '')} {measurement.stage_drop(name):.1%}" for name in stages)
        ok = all(abs(measurement.stage_drop(name) - value) <= TOLERANCE for name, value in stages.items())
    else:
        target, measured = f"{incident.target_kpi_drop:.0%}", f"{measurement.kpi_drop:.1%}"
        ok = abs(measurement.kpi_drop - incident.target_kpi_drop) <= TOLERANCE
    footprint = "  ".join(
        f"{name} {measurement.overall[name]:+.0%}"
        for name in ("click_share", "cart_per_click", "checkout_start", "checkout_completion")
    )
    return Row(incident.id, incident.title, incident.target_basis if not stages else "stage", target, measured, ok, footprint)


def measure_incidents(spec: Spec, catalog: Path) -> list[Row]:
    lab = Lab(spec, catalog)
    control = lab.simulate()
    rows = []
    for incident in spec.checklist.incident:
        try:
            rows.append(incident_row(incident, lab.measure(incident, control)))
        except Unreachable as err:  # pragma: no cover  (measure itself does not solve)
            rows.append(Row(incident.id, incident.title, incident.target_basis, "-", "-", False, "", str(err)))
    return rows


def baseline_rows(spec: Spec, measured: dict[str, float]) -> list[Row]:
    shop = spec.shop.scale
    wanted = {
        "click_share": shop.click_share,
        "cart_per_click": shop.cart_per_click,
        "kpi": shop.click_share * shop.cart_per_click,
    }
    rows = []
    for name, tolerance in BASELINE_TOLERANCE.items():
        ok = abs(measured[name] - wanted[name]) <= tolerance
        rows.append(
            Row(
                f"baseline {name}", "a simulated day, no fault", "overall", f"{wanted[name]:.2%}", f"{measured[name]:.2%}", ok, ""
            )
        )
    start = shop.checkout_start_share
    rows.append(
        Row(
            "baseline checkout_start",
            "a simulated day, no fault",
            "overall",
            f"{start:.2%}",
            f"{measured['checkout_start']:.2%}",
            abs(measured["checkout_start"] - start) <= START_TOLERANCE,
            "",
        )
    )
    return rows


def format_table(rows: list[Row]) -> str:
    width = max(len(r.label) for r in rows)
    lines = [f"{'':{width}}  {'basis':8} {'target':>18} {'measured':>18}  result  where it bites (drop across the shop)"]
    for r in rows:
        verdict, extra = ("ok" if r.ok else "MISS"), (f"  {r.note}" if r.note else "")
        lines.append(f"{r.label:{width}}  {r.basis:8} {r.target:>18} {r.measured:>18}  {verdict:6}  {r.footprint}{extra}")
    return "\n".join(lines)


def render_calibration(calibration: CalibrationSpec, notes: str) -> str:
    """The text of spec/calibration.toml."""
    lines = [
        "# What `rca calibrate` worked out (plan step 3, section 6). Generated: re-run `rca calibrate`, do not edit by hand.",
        "# Only tuned numbers live here; the rest stays in the other spec files. Sensitivities override shop.toml's [behaviour].",
        "",
        f"click_scale = {calibration.click_scale}",
        f"cart_scale = {calibration.cart_scale}",
        f"checkout_start_scale = {calibration.checkout_start_scale:.4f}",
        "",
    ]
    lines += [f"{name} = {value:g}" for name, value in calibration.sensitivities().items()]
    lines += ["", f'notes = "{notes}"', ""]
    return "\n".join(lines)


def render_report(rows: list[Row], calibration: CalibrationSpec) -> str:
    sensitivities = ", ".join(f"{name} = {value:g}" for name, value in calibration.sensitivities().items())
    cells = [
        (r.label, r.basis, r.target, r.measured, "ok" if r.ok else "**miss**", f"{r.footprint} {r.note}".strip()) for r in rows
    ]
    body = "\n".join("| " + " | ".join(cell) + " |" for cell in cells)
    return (
        "# Calibration\n\nGenerated by `rca calibrate`. Each incident is simulated for three hours, "
        "with the fault starting at hour 1,\n"
        "against a control with the same random seed; the measure is the drop over the sessions that began during the fault.\n\n"
        f"Tuned numbers: checkout_start_scale = {calibration.checkout_start_scale:.4f}, {sensitivities}.\n\n"
        "| Incident | Basis | Target | Measured | Result | Where it bites (drop across the shop) |\n|---|---|---|---|---|---|\n"
        + body
        + "\n"
    )


def run(catalog: Path, write: bool = True, resolve: bool = False, spec_dir: Path | None = None, out=print) -> int:
    spec_dir = spec_dir or default_spec_dir()
    spec = load_spec(spec_dir)
    if resolve:
        out("Re-deriving the sensitivities from their anchors (this takes several minutes) ...")
        spec = resolve_sensitivities(spec, catalog, out)
    out("Solving the checkout-start scale over a simulated day ...")
    spec, baseline = solve_start_scale(spec, catalog)
    out(f"  checkout_start_scale = {spec.calibration.checkout_start_scale:.4f}")
    out("Measuring every scripted incident ...")
    rows = baseline_rows(spec, baseline) + measure_incidents(spec, catalog)
    out(format_table(rows))
    missed = [r.label for r in rows if not r.ok]
    out(f"\n{len(rows) - len(missed)} of {len(rows)} on target" + (f"; missed: {', '.join(missed)}" if missed else ""))
    if write:
        notes = "solved by rca calibrate; the incidents' knobs are adjusted in spec/incidents/checklist.toml"
        (spec_dir / "calibration.toml").write_text(render_calibration(spec.calibration, notes), encoding="utf-8")
        report = spec_dir.parent / "docs" / "calibration.md"
        report.parent.mkdir(exist_ok=True)
        report.write_text(render_report(rows, spec.calibration), encoding="utf-8")
        out(f"Wrote {spec_dir / 'calibration.toml'} and {report}")
    return 1 if missed else 0


def main(argv_catalog: str | None, write: bool, resolve: bool) -> int:  # called by the command line
    from rca.core.config import get_settings

    catalog = Path(argv_catalog) if argv_catalog else get_settings().data_dir / "catalog.db"
    if not catalog.exists():
        print(f"rca calibrate: no catalog at {catalog}. Run `rca build-catalog` first.", file=sys.stderr)
        return 1
    return run(catalog, write, resolve)
