"""Semantic audit of scripted incident records against corpus/AUDIT_GUIDELINES.md.

``check.py`` lints structure; this module lints meaning. Every expectation is derived from the spec through ``rules``.
"""

import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path

from rca.core.spec import Spec
from rca.corpus import remediation, rules
from rca.corpus.check import parse

BLOCKER, MINOR = "B", "m"
ACTION_RE = re.compile(r"\b[a-z]+(?:_[a-z]+)+\b")
SIGNAL_RE = re.compile(r"\b[a-z_]+\.[a-z_]+\b")
# Independent keyword proxy for "the trigger describes the cause's mechanism" (G7); judged in the Timeline only.
MECHANISM_WORDS = {
    "ranking": ("ranker", "relevance"),
    "inventory": ("feed", "availability"),
    "traffic_mix": ("campaign",),
    "price_promo": ("price", "promotion", "promo code"),
    "latency": ("deployment", "deploy"),
    "delivery_fee": ("shipping", "delivery"),
    "payment_failure": ("payment route", "primary route"),
}
DEBRIS = (
    "unknown was not established",
    "was considered",
    "unattributed",
    "observed rate",
    "observed_rate",
    "mix_share",
    "mix share ",
    "{",
    "}",
    "...",
)
HEDGES = ("remains unresolved", "remains uncertain", "evidence gaps", "unresolved", "inconclusive label", "inconclusive outcome")
STAGE_BASED_EXCLUSION = ("expected stage", "aligned change was absent", "stage or aligned")
DISCLAIMER = re.compile(r"hint|context|cannot establish|does not establish|never as proof|independently measured|must support", re.I)
BASELINE_TOLERANCE = 0.15
KPI_SCALE_TOLERANCE = 0.25


@dataclass(frozen=True)
class Finding:
    rule: str
    severity: str
    message: str


def _sections(body: str) -> dict[str, str]:
    parts = re.split(r"^## (\w+)\n", body, flags=re.M)
    return {parts[i]: parts[i + 1] for i in range(1, len(parts), 2)}


def _legs(meta: dict) -> list[tuple[str, str, str, float, float, int]]:
    """(cause, stage, setting, baseline, observed, percent) for each figure set the record claims."""
    facts, causes = meta["facts"], [c for c in meta["causes"] if c != "none"]
    legs = [(causes[0] if causes else "", facts["stage"], facts["setting"], facts["baseline_rate"], facts["observed_rate"], facts["change_percent"])]
    if "second_stage" in facts:
        legs.append((causes[1], facts["second_stage"], facts["second_setting"], facts["second_baseline_rate"],
                     facts["second_observed_rate"], facts["second_change_percent"]))
    return [(c, st, se, float(b), float(o), int(p)) for c, st, se, b, o, p in legs]


def _fact_findings(meta: dict, spec: Spec) -> list[Finding]:
    out = []
    causes = [c for c in meta["causes"] if c != "none"]
    for index, (cause, stage, setting, baseline, observed, percent) in enumerate(_legs(meta)):
        who = cause or "no cause"
        if cause:
            if setting not in spec.causes.cause[cause].knobs:
                out.append(Finding("G2", BLOCKER, f"setting {setting!r} is not a knob of {cause}"))
            elif stage != rules.cause_stage(spec, cause, setting):
                out.append(Finding("G2", BLOCKER, f"stage {stage!r} does not fit {cause} with setting {setting!r}"))
            if setting in rules.KNOB_SLICE:
                field, value = rules.KNOB_SLICE[setting]
                if meta[field] != [value]:
                    out.append(Finding("G2", BLOCKER, f"{setting} is a {value} shift but the slice is {field}={meta[field]}"))
            if stage not in rules.valid_stages(spec, cause):
                out.append(Finding("G1", BLOCKER, f"stage {stage!r} is not a home stage of {cause}"))
        else:
            if stage != rules.NO_STAGE:
                out.append(Finding("G1", BLOCKER, f"cause-less record must use stage {rules.NO_STAGE}, found {stage!r}"))
            if setting != "none":
                out.append(Finding("G2", BLOCKER, f"cause-less record must use setting 'none', found {setting!r}"))
        if stage not in rules.stages():
            out.append(Finding("G1", BLOCKER, f"{stage!r} is not a funnel stage"))
            continue
        expected = rules.stage_baseline_percent(spec, stage)
        if abs(baseline - expected) > expected * BASELINE_TOLERANCE:
            out.append(Finding("G3", BLOCKER, f"{who}: baseline {baseline} is off the {stage} scale (~{expected:.1f})"))
        if not observed < baseline or abs(round((baseline - observed) / baseline * 100) - percent) > 1:
            out.append(Finding("G3", BLOCKER, f"{who}: change_percent {percent} does not follow from {baseline}->{observed}"))
        if cause and rules.kpi_stays_flat(spec, cause):
            kpi = rules.stage_baseline_percent(spec, rules.NO_STAGE)
            if stage == rules.NO_STAGE or abs(baseline - kpi) <= kpi * KPI_SCALE_TOLERANCE:
                out.append(Finding("G4", BLOCKER, f"{cause} leaves the KPI flat but the drop is quoted on the KPI scale"))
        cap = rules.cause_cap(spec, cause) if cause else round(spec.documents.corpus.magnitude_max * 100)
        if len(causes) == 2 and "second_stage" not in meta["facts"]:
            cap = max(rules.cause_cap(spec, c) for c in causes)
        if meta["kind"] == "transient":
            cap = rules.TRANSIENT_MAX_PERCENT
        if not 10 <= percent <= cap:
            out.append(Finding("G5", BLOCKER, f"{who}: drop {percent}% outside the reachable 10..{cap}%"))
    return out


def _severity_findings(meta: dict, spec: Spec) -> list[Finding]:
    percent = max(p for *_, p in _legs(meta))
    expected = rules.severity_for(percent)
    if meta["kind"] == "transient":
        expected = "minor"
    return [] if meta["severity"] == expected else [
        Finding("G6", BLOCKER, f"severity {meta['severity']!r} should be {expected!r} for a {percent}% {meta['kind']} drop")
    ]


def _story_findings(meta: dict, sections: dict[str, str], spec: Spec) -> list[Finding]:
    out, causes, kind = [], [c for c in meta["causes"] if c != "none"], meta["kind"]
    timeline, evidence = sections.get("Timeline", ""), sections.get("Evidence", "")
    for cause in causes:
        if not any(word in timeline.lower() for word in MECHANISM_WORDS[cause]):
            out.append(Finding("G7" if len(causes) == 1 else "G9", BLOCKER, f"Timeline never describes the mechanism of {cause}"))
    own = {s.id: cause for cause in causes for s in spec.causes.cause[cause].signals}
    every = {s.id for c in spec.causes.cause.values() for s in c.signals}
    cited = [s for s in SIGNAL_RE.findall(evidence) if s in every]
    if kind in ("transient", "inconclusive"):
        if cited:
            out.append(Finding("G8", BLOCKER, f"{kind} record cites cause signals: {sorted(set(cited))}"))
    else:
        for signal in sorted(set(cited) - own.keys()):
            out.append(Finding("G8", BLOCKER, f"cites {signal}, which belongs to a cause the record does not name"))
        needed = 2 if len(causes) == 1 else 1
        for cause in causes:
            if sum(1 for s in set(cited) if own.get(s) == cause) < needed:
                out.append(Finding("G8", BLOCKER, f"Evidence cites fewer than {needed} checklist signal(s) for {cause}"))
    if len(causes) == 2:
        same_stage = "second_stage" not in meta["facts"]
        if same_stage != ("not determined" in body_text(sections)):
            out.append(Finding("G9", BLOCKER, "shared-stage pairs must say the split is 'not determined' (and only they)"))
    if any(phrase in body_text(sections) for phrase in STAGE_BASED_EXCLUSION):
        out.append(Finding("G10", MINOR, "ruled-out hypothesis is dismissed by stage alone, which cannot exclude it"))
    return out


def body_text(sections: dict[str, str]) -> str:
    return "\n".join(sections.values())


def _outcome_findings(meta: dict, sections: dict[str, str], spec: Spec) -> list[Finding]:
    out, causes, kind = [], [c for c in meta["causes"] if c != "none"], meta["kind"]
    resolution, text = sections.get("Resolution", ""), body_text(sections)
    all_actions = {c.action for c in spec.causes.cause.values() if c.action}
    wanted = [spec.causes.cause[c].action for c in causes]
    positions = []
    for cause, action in zip(causes, wanted, strict=True):
        if action:
            if action not in resolution:
                out.append(Finding("G11", BLOCKER, f"Resolution lacks {action} for {cause}"))
            else:
                positions.append(resolution.index(action))
        elif rules.TRAFFIC_MIX_NOTE not in resolution:
            out.append(Finding("G11", BLOCKER, f"{cause} has no action; Resolution must carry the audience note"))
    if positions != sorted(positions):
        out.append(Finding("G11", BLOCKER, "actions are not in the same order as causes"))
    for stray in sorted(a for a in all_actions - set(wanted) if a in text):
        out.append(Finding("G11", BLOCKER, f"mentions {stray}, which is not an action of {causes}"))
    if kind == "transient" and "monitor recovery; do not intervene" not in resolution:
        out.append(Finding("G11", BLOCKER, "transient records must say monitor, do not intervene"))
    if kind == "inconclusive" and "request additional evidence" not in resolution:
        out.append(Finding("G11", BLOCKER, "inconclusive records must request evidence"))
    lowered = text.lower()
    checks = {
        "false_lead": ("false lead" in lowered and "confirmed" in lowered and "was considered" not in lowered),
        "transient": ("recovered" in lowered and "inconclusive" not in lowered),
        "inconclusive": ("outside the catalog" in lowered or "missing" in lowered or "conflicting" in lowered),
        "single": "false lead" not in lowered,
        "multi": "false lead" not in lowered,
    }
    if not checks[kind]:
        out.append(Finding("G12", BLOCKER, f"narrative does not match kind={kind}"))
    if meta["outcome"] == "resolved":
        for hedge in HEDGES:
            if hedge in lowered:
                out.append(Finding("G13", BLOCKER, f"resolved record hedges: {hedge!r}"))
    if kind == "transient" and "inconclusive" in lowered:
        out.append(Finding("G13", BLOCKER, "transient record talks about an inconclusive label"))
    return out


def _remediation_findings(meta: dict, sections: dict[str, str], spec: Spec) -> list[Finding]:
    """G17: every record says how to verify and what recovery means; a recovery time appears only where the catalog gives one."""
    resolution = sections.get("Resolution", "").lower()
    plans = [plan for cause in meta["causes"] if cause != "none" and (plan := remediation.for_cause(spec, cause))]
    out = []
    if "recovery:" not in resolution:
        out.append(Finding("G17", BLOCKER, "Resolution has no recovery statement"))
    if plans or meta["kind"] in ("transient", "inconclusive"):
        if "re-test" not in resolution:
            out.append(Finding("G17", BLOCKER, "Resolution does not say to re-test"))
    elif "campaign data" not in resolution:
        out.append(Finding("G17", BLOCKER, "an action-less record must point at the campaign data"))
    timed = [plan for plan in plans if plan.recovery_minutes is not None]
    claims_time = remediation.RECOVERY_CLAIM in resolution
    if claims_time and not timed:
        out.append(Finding("G17", BLOCKER, "states a recovery time, but the catalog gives none for these actions"))
    for plan in timed:
        expected = f"{remediation.RECOVERY_CLAIM} {remediation.MINUTE_WORDS[plan.recovery_minutes]} minutes"
        if expected not in resolution:
            out.append(Finding("G17", BLOCKER, f"{plan.action} has a cataloged recovery time ({expected!r}) that Resolution omits"))
    if len(meta["causes"]) == 1 and len(plans) == 1:
        plan = plans[0]
        for label, value in (("Undo", plan.undo), ("Risk", plan.risk)):
            if f"{label.lower()}: {value.lower()}" not in resolution:
                out.append(Finding("G17", BLOCKER, f"{plan.action}: {label} {value!r} is missing from Resolution"))
    return out


def _hygiene_findings(meta: dict, sections: dict[str, str]) -> list[Finding]:
    out, text = [], body_text(sections)
    lowered = text.lower()
    out += [Finding("G14", BLOCKER, f"template debris: {item!r}") for item in DEBRIS if item in lowered]
    summary = sections.get("Summary", "").lower()
    for key in ("categories", "devices", "query_types"):
        if meta[key][0] not in summary:
            out.append(Finding("G15", MINOR, f"Summary does not mention {key}={meta[key][0]}"))
    if meta["facts"]["stage"].replace("_", " ") not in meta["title"].lower():
        out.append(Finding("G15", MINOR, "title does not name the stage"))
    if not DISCLAIMER.search(summary):
        out.append(Finding("G16", BLOCKER, "Summary lacks the 'hint, not evidence' disclaimer"))
    return out


def audit_record(meta: dict, body: str, spec: Spec) -> list[Finding]:
    sections = _sections(body)
    findings = _fact_findings(meta, spec) + _severity_findings(meta, spec)
    findings += _story_findings(meta, sections, spec) + _outcome_findings(meta, sections, spec)
    findings += _remediation_findings(meta, sections, spec) + _hygiene_findings(meta, sections)
    return findings


def audit(root: Path, spec: Spec) -> dict[str, list[Finding]]:
    return {path.stem: audit_record(*parse(path), spec) for path in sorted((root / "records" / "scripted").glob("inc-*.md"))}


def summarize(results: dict[str, list[Finding]]) -> str:
    by_rule: dict[str, int] = {}
    for findings in results.values():
        for rule in {f.rule for f in findings}:
            by_rule[rule] = by_rule.get(rule, 0) + 1
    clean = sum(1 for findings in results.values() if not findings)
    lines = [f"{clean}/{len(results)} records pass every rule"]
    lines += [f"  {rule}: {count} records" for rule, count in sorted(by_rule.items(), key=lambda kv: int(kv[0][1:]))]
    return "\n".join(lines)


def write_log(results: dict[str, list[Finding]], output: Path) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    payload = {doc: [asdict(f) for f in findings] for doc, findings in results.items()}
    output.write_text(json.dumps(payload, indent=1, sort_keys=True) + "\n", encoding="utf-8")
