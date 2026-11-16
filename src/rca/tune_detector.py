"""`rca tune-detector` (plan step 4, section 3): choose k and h for the 14 monitors, write them, and say how well they work."""

from pathlib import Path

from rca.core.config import get_settings
from rca.core.spec import default_spec_dir, load_spec
from rca.detector import report, tune


def run(
    weeks: int,
    replicates: int,
    runs: int,
    seed: int,
    write: bool = True,
    spec_dir: Path | None = None,
    reports_dir: Path | None = None,
    out=print,
) -> int:
    spec_dir = spec_dir or default_spec_dir()
    reports_dir = reports_dir or get_settings().data_dir / "reports"
    result = tune.tune(load_spec(spec_dir), weeks, replicates, runs, seed, out)
    out("")
    out(report.markdown(result))
    if write:
        report.write_thresholds(spec_dir / "thresholds.toml", result)
        report.write_json(result, reports_dir / "detector-tuning.json")
        summary = spec_dir.parent / "docs" / "detector-tuning.md"
        summary.parent.mkdir(exist_ok=True)
        summary.write_text(report.markdown(result), encoding="utf-8")
        out(
            f"Wrote the thresholds to {spec_dir / 'thresholds.toml'}, the results to {reports_dir / 'detector-tuning.json'} "
            f"and {summary}."
        )
    return 0 if result.within_budget else 1
