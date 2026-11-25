"""Semantic audit of the scripted incident records: do the reasons, the numbers and the findings agree with the specification?

`rca.corpus.check` only proves a record is well formed (sections, ids, that each fact number is in the text). This module asks
the questions a reviewer asks: is the baseline the right one for the stage it names, is the effect size one the cause can produce,
does the corrective action belong to the cause, is the slice one this cause can have, is the "ruled out" cause really ruled out by
the stage that fell, does the text name the root cause. Every rule is derived from `spec/` through `rca.corpus.rules`.

Limits (review M4, 25 Nov): rules A1-A17 import the generator's own rules (`expected_detect_minutes`, `reachable`, `cause_stages`,
`stage_baselines`), so "0 findings" shows the records agree with the generator, not that they are independently correct. The
report-only rules R1-R3 check what the generator's rules cannot see (the text against itself); they print counts and never fail.

    python -m rca.corpus.audit                 # print a table of findings, exit 1 if any blocker
    python -m rca.corpus.audit --json out.json # also write every finding
"""

import argparse
import json
import re
import tomllib
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path

from rca.core.spec import REPO_ROOT, Spec, get_spec
from rca.corpus.rules import (
    KPI_STAGE,
    PROMO_CODE_KNOBS,
    cause_stages,
    expected_detect_minutes,
    reachable,
    stage_baselines,
)

BASELINE_TOLERANCE = 0.12  # a record's baseline may differ this much (relative) from the stage's specified baseline
BROAD_CAUSES = {"latency", "delivery_fee", "payment_failure", "traffic_mix"}  # act on the whole shop, never on part of it
CHANGE_CLAIM = re.compile(r"(?<!no )change was logged|was changed|deployment|rollout|update", re.I)
ROOT_CAUSE_WORDS = re.compile(r"root cause|caused by|confirmed|attributed to|was the cause|explained by", re.I)
GARBLED = ("the available evidence did not identify", "unattributed", "its expected stage or aligned change was absent")


@dataclass(frozen=True)
class Finding:
    rule: str
    severity: str  # blocker | high | medium
    record: str
    detail: str


RULES = {
    "A1": ("blocker", "baseline rate is not the baseline of the stage the record names"),
    "A2": ("blocker", "observed rate does not follow from baseline and change percent"),
    "A3": ("high", "effect size outside what the cause can reach (spec reachable range)"),
    "A4": ("blocker", "named stage is not a stage this cause moves"),
    "A5": ("high", "second cause of a multi-cause record has no stage or setting of its own"),
    "A6": ("blocker", "corrective action does not belong to the cause (or is missing for a cause)"),
    "A7": ("high", "setting under inspection is not a knob of the cause"),
    "A8": ("blocker", "outcome, kind and cause list disagree"),
    "A9": ("high", "a resolved record never states the root cause; it only says the cause was 'considered'"),
    "A10": ("high", "text claims a change or deployment for a case that leaves no change"),
    "A11": ("high", "reason text is garbled or generic for a case with no attributed cause"),
    "A12": ("blocker", "'ruled out' cause moves the stage that fell, so the stated reason is false"),
    "A13": (
        "high",
        "slice does not fit the cause (a shop-wide cause confined to a segment, or a segment cause spread over the shop)",
    ),
    "A14": ("medium", "time to detection is implausible for the slice and size (detector tuning)"),
    "A15": ("medium", "severity does not follow from the effect size"),
    "A16": ("medium", "duplicate record (same causes, slice, stage, size, setting and baseline)"),
    "A17": (
        "blocker",
        "the KPI is said to fall less than a click- or cart-stage fall that is part of it (KPI = click share x cart rate)",
    ),
}

# Report-only rules (review M4): counted and printed, never a blocker; the records are not changed (a fix would change the hashes)
REPORT_RULES = {
    "R1": "transient record says the alert fired, but detection came after the dip had already recovered",
    "R2": "wording says the baseline was set against the new figures (a baseline must come from before the fall)",
    "R3": "multi-cause record with inventory lists the whole shop, although inventory hits only some categories",
}
ALERT_CLAIM = re.compile(r"alert|detect|flagged", re.I)
BASELINE_AFTER = "set against the new figures"
AFFECTED_CATEGORIES = "affected categories"


def load_records(root: Path) -> list[tuple[dict, str]]:
    records = []
    for path in sorted((root / "records" / "scripted").glob("inc-*.md")):
        raw = path.read_text(encoding="utf-8")
        _, front, body = raw.split("+++", 2)
        records.append((tomllib.loads(front), body))
    return records


def _leaves_no_change(cause: str, setting: str | None) -> bool:
    """A payment-route failure and an expired promo code write no change-log entry (spec/changes.toml)."""
    return cause == "payment_failure" or (cause == "price_promo" and setting in PROMO_CODE_KNOBS)


def _stated_action(body: str) -> str:
    match = re.search(r"corrective actions? (?:was|were) ([^.]+)\.", body)
    return match.group(1) if match else ""


def audit(records: list[tuple[dict, str]], spec: Spec, spec_dir: Path = REPO_ROOT / "spec") -> list[Finding]:
    baselines = stage_baselines(spec_dir)
    every = {
        "categories": set(spec.shop.mix.category),
        "devices": set(spec.shop.mix.device),
        "query_types": set(spec.shop.mix.query),
    }
    findings: list[Finding] = []
    seen: dict[tuple, str] = {}

    def flag(rule: str, record: str, detail: str) -> None:
        findings.append(Finding(rule, RULES[rule][0], record, detail))

    for meta, body in records:
        rid, facts, kind = meta["id"], meta["facts"], meta["kind"]
        causes = [c for c in meta["causes"] if c != "none"]
        settings = [facts.get("setting"), facts.get("setting_2")]
        stage = facts["stage"]
        baseline, observed, change = float(facts["baseline_rate"]), float(facts["observed_rate"]), float(facts["change_percent"])
        fell = {stage, facts.get("stage_2", stage)}

        # A1 / A2: the numbers, for the lead cause and (multi) the second one
        pairs = [(stage, baseline, observed, change)]
        if "stage_2" in facts:
            pairs.append(
                (
                    facts["stage_2"],
                    float(facts["baseline_rate_2"]),
                    float(facts["observed_rate_2"]),
                    float(facts["change_percent_2"]),
                )
            )
        for name, base, obs, chg in pairs:
            if name in baselines and abs(base - baselines[name]) / baselines[name] > BASELINE_TOLERANCE:
                flag("A1", rid, f"{name} baseline {base:g}% but the shop's {name} baseline is {baselines[name]:.1f}%")
            expected = base * (1 - chg / 100)
            if abs(obs - expected) > max(0.02, base * 0.01):
                flag("A2", rid, f"{base:g} with a {chg:g}% fall should read {expected:.2f}, not {obs:g}")

        # A3: effect size vs what each cause can reach
        for cause, (_, _, _, chg) in zip(causes, pairs, strict=False):
            low, high = reachable(spec, cause)
            if not low <= chg <= high:
                flag("A3", rid, f"{cause}: {chg:g}% is outside its reachable {low:g}-{high:g}%")

        # A4: each cause's stage must be one that cause moves
        for cause, (name, _, _, _) in zip(causes, pairs, strict=False):
            if name not in cause_stages(spec, cause):
                flag("A4", rid, f"{cause} moves {sorted(cause_stages(spec, cause))}, record says {name}")
        if not causes and stage != KPI_STAGE:
            flag("A4", rid, f"no attributed cause, so the stage should be the KPI, not {stage}")

        # A5: every cause of a multi-cause record needs its own stage and setting
        if len(causes) > 1 and not all(key in facts for key in ("stage_2", "setting_2")):
            flag("A5", rid, f"{causes[1]} is only mentioned; it has no stage or setting of its own")

        # A6: corrective action
        stated = _stated_action(body)
        for cause in causes:
            wanted = spec.causes.cause[cause].action
            if kind in ("single", "multi", "false_lead") and wanted and wanted not in stated:
                flag("A6", rid, f"{cause} needs action {wanted}; the record says {stated!r}")
        if kind in ("inconclusive", "transient") and any(
            spec.causes.cause[c].action and spec.causes.cause[c].action in stated for c in spec.causes.cause
        ):
            flag("A6", rid, f"{kind} case recommends a catalog action: {stated!r}")

        # A7: each setting must be a knob of its cause
        for cause, setting in zip(causes, settings, strict=False):
            knobs = set(spec.ranker.settings) if cause == "ranking" else set(spec.causes.cause[cause].knobs)
            if setting not in knobs:
                flag("A7", rid, f"setting {setting!r} is not a knob of {cause}")

        # A8: outcome vs kind vs causes
        expected_outcome = {"transient": "no_confirmed_drop", "inconclusive": "inconclusive"}.get(kind, "resolved")
        if meta["outcome"] != expected_outcome or (kind in ("transient", "inconclusive")) == bool(causes):
            flag("A8", rid, f"kind {kind}, outcome {meta['outcome']}, causes {meta['causes']}")

        # A9: a resolved record must say what the root cause was
        if kind in ("single", "multi", "false_lead"):
            text = body.split("## Timeline")[0] + body.split("## Resolution")[-1]
            for cause in causes:
                label = cause.replace("_", " ")
                sentences = [s for s in re.split(r"(?<=[.!?])\s+", text) if label in s]
                if not any(ROOT_CAUSE_WORDS.search(s) for s in sentences):
                    flag("A9", rid, f"{cause} appears only as 'considered'; no sentence names it as the confirmed cause")

        # A10 / A11: wording that contradicts the kind of case
        claim = CHANGE_CLAIM.search(body)
        if claim and (not causes or all(_leaves_no_change(c, s) for c, s in zip(causes, settings, strict=False))):
            why = "no cause was attributed" if not causes else f"{causes[0]} leaves no change"
            flag("A10", rid, f"says '{claim.group(0)}' but {why}")
        if any(phrase in body.lower() for phrase in GARBLED):
            flag("A11", rid, "contains generic or garbled reason text")

        # A12: the ruled-out cause must not move a stage that fell
        decoy = re.search(r"(\w+): its expected stage", body)
        if decoy and decoy.group(1) in spec.causes.cause:
            shared = cause_stages(spec, decoy.group(1)) & fell
            if shared:
                flag("A12", rid, f"'{decoy.group(1)}' is ruled out as 'stage did not move', yet {sorted(shared)} fell")

        # A13: slice fit. Whole-shop causes list every category, device and query type; a segment cause lists fewer categories
        if causes:
            lead_all = {key: set(meta[key]) == values for key, values in every.items()}
            if not (lead_all["devices"] and lead_all["query_types"]):
                flag(
                    "A13",
                    rid,
                    f"{causes[0]} is limited to {meta['devices']} / {meta['query_types']}; no catalog cause acts there",
                )
            if any(c in BROAD_CAUSES for c in causes) and not lead_all["categories"]:
                flag(
                    "A13",
                    rid,
                    f"{[c for c in causes if c in BROAD_CAUSES][0]} acts on the whole shop, but only {meta['categories']} listed",
                )
            if causes == ["inventory"] and lead_all["categories"]:
                flag("A13", rid, "an inventory feed failure hits some categories, but the record lists the whole shop")

        # A14: detection time against the tuned detector
        detect = float(facts["detect_minutes"])
        expected_minutes = expected_detect_minutes(spec, stage, change, tuple(meta["categories"]))
        if abs(detect - expected_minutes) > max(10.0, 0.5 * expected_minutes):
            flag(
                "A14",
                rid,
                f"{detect:g} min to detect a {change:g}% fall at {stage}; the detector would take about {expected_minutes:.0f}",
            )

        # A15: severity from magnitude
        severity = "critical" if change >= 35 else "major" if change >= 20 else "minor"
        if meta["severity"] != severity:
            flag("A15", rid, f"{change:g}% should be {severity}, record says {meta['severity']}")

        # A17: KPI = click share x add-to-cart per click, so the KPI falls at least as much as either of them
        by_stage = {name: chg for name, _, _, chg in pairs}
        if KPI_STAGE in by_stage:
            for upstream in ("click_share", "cart_per_click"):
                if upstream in by_stage and by_stage[upstream] > by_stage[KPI_STAGE]:
                    flag("A17", rid, f"{upstream} fell {by_stage[upstream]:g}% but the KPI only {by_stage[KPI_STAGE]:g}%")

        # A16: duplicates
        key = (
            kind,
            tuple(meta["causes"]),
            tuple(meta["categories"]),
            tuple(meta["devices"]),
            tuple(meta["query_types"]),
            stage,
            change,
            facts.get("setting"),
            facts["baseline_rate"],
        )
        if key in seen:
            flag("A16", rid, f"same causes, slice, stage and size as {seen[key]}")
        seen.setdefault(key, rid)
    return findings


def report_only(records: list[tuple[dict, str]], spec: Spec) -> list[Finding]:
    """Rules R1-R3: contradictions inside the text that A1-A17 (built on the generator's own rules) do not look for."""
    every_category = set(spec.shop.mix.category)
    found: list[Finding] = []
    for meta, body in records:
        rid, facts = meta["id"], meta["facts"]
        causes = [c for c in meta["causes"] if c != "none"]
        if meta["kind"] == "transient" and ALERT_CLAIM.search(body) and "dip_minutes" in facts:
            detect, dip = float(facts["detect_minutes"]), float(facts["dip_minutes"])
            if detect > dip:
                found.append(Finding("R1", "report", rid, f"alert after {detect:g} min, but the dip lasted {dip:g} min"))
        if BASELINE_AFTER in body:
            found.append(Finding("R2", "report", rid, f"says the baseline was '{BASELINE_AFTER}'"))
        if len(causes) > 1 and "inventory" in causes and set(meta["categories"]) == every_category:
            says = "; text says 'the affected categories'" if AFFECTED_CATEGORIES in body else ""
            found.append(Finding("R3", "report", rid, f"{causes} over every category{says}"))
    return found


def summarise_report(found: list[Finding], n_records: int) -> str:
    by_rule = Counter(f.rule for f in found)
    lines = ["", "Report-only rules (never fail the audit; the records are left as they are):"]
    for rule, what in REPORT_RULES.items():
        lines.append(f"{rule:<5}{'report':<9}{by_rule.get(rule, 0):>8}  {what}")
        example = next((f for f in found if f.rule == rule), None)
        if example:
            lines.append(f"{'':<22}e.g. {example.record}: {example.detail}")
    wording = sum(1 for f in found if f.rule == "R3" and AFFECTED_CATEGORIES in f.detail)
    lines.append(f"{'':<22}R3: {wording} of {by_rule.get('R3', 0)} also say '{AFFECTED_CATEGORIES}' ({n_records} records read)")
    return "\n".join(lines)


def summarise(findings: list[Finding], n_records: int) -> str:
    by_rule: dict[str, list[Finding]] = defaultdict(list)
    for finding in findings:
        by_rule[finding.rule].append(finding)
    lines = [f"{'rule':<5}{'severity':<9}{'records':>8}  what", "-" * 100]
    for rule in sorted(RULES, key=lambda r: int(r[1:])):
        hit = by_rule.get(rule, [])
        lines.append(f"{rule:<5}{RULES[rule][0]:<9}{len({f.record for f in hit}):>8}  {RULES[rule][1]}")
        if hit:
            lines.append(f"{'':<22}e.g. {hit[0].record}: {hit[0].detail}")
    bad = len({f.record for f in findings})
    blockers = len({f.record for f in findings if f.severity == "blocker"})
    lines += ["-" * 100, f"{bad} of {n_records} records have at least one finding; {blockers} have a blocker."]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", type=Path, default=REPO_ROOT / "corpus")
    parser.add_argument("--json", type=Path, help="write every finding to this file")
    args = parser.parse_args()
    records = load_records(args.root)
    findings = audit(records, get_spec())
    print(summarise(findings, len(records)))
    reported = report_only(records, get_spec())
    print(summarise_report(reported, len(records)))
    if args.json:
        args.json.write_text(json.dumps([asdict(f) for f in findings + reported], indent=1), encoding="utf-8")
        print(f"findings written to {args.json}  (most common: {Counter(f.rule for f in findings).most_common(3)})")
    return int(any(f.severity == "blocker" for f in findings))


if __name__ == "__main__":
    raise SystemExit(main())
