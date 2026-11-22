"""`rca spec-check`: validates the specification as a whole (plan step 1). Loading checks structure; this checks meaning.

Each check returns a list of problems in plain words (empty means it passed). One check that crashes is reported as failed and
the rest still run, so a single run lists everything that is wrong. A `warn` problem is shown but does not fail the run.
"""

import re
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field

from rca.core.constants import (
    ACTION_FOR_CAUSE,
    ACTIONS,
    CATEGORIES,
    CAUSES,
    DEVICES,
    LIMITS,
    OUTCOME_LABELS,
    QUERY_TYPES,
    STAGES,
    TOOLS,
)
from rca.core.spec import Spec

PLACEHOLDER = re.compile(r"\{(\w+)\}")
TEMPLATE_PLACEHOLDERS = {"category", "device", "pct", "minutes", "version", "code", "amount", "n", "item"}
CLOSE_DECOY_MINUTES = 90
EXPECTED_INCIDENTS = [f"CL-{n:02d}" for n in range(1, 14)]


@dataclass
class CheckResult:
    name: str
    what: str
    problems: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.problems


Check = Callable[[Spec], list[str]]
CHECKS: dict[str, tuple[str, Check]] = {}


def check(name: str, what: str):
    def register(function: Check) -> Check:
        CHECKS[name] = (what, function)
        return function

    return register


def _same(found, expected, what: str) -> list[str]:
    missing, extra = sorted(set(expected) - set(found)), sorted(set(found) - set(expected))
    out = []
    if missing:
        out.append(f"{what}: missing {missing}")
    if extra:
        out.append(f"{what}: not expected {extra}")
    return out


# ============================================================================ the shop
@check("mix", "traffic mix shares sum to 1 and name the right segments")
def mix(spec: Spec) -> list[str]:
    out = []
    expected = {"query": QUERY_TYPES, "device": DEVICES, "category": CATEGORIES}
    for dimension, shares in spec.shop.mix.dimensions().items():
        if abs(sum(shares.values()) - 1) > 1e-6:
            out.append(f"mix.{dimension} sums to {sum(shares.values()):.4f}, not 1")
        out += _same(shares, expected[dimension], f"mix.{dimension} segments")
        out += _same(spec.shop.segments.targets()[dimension], expected[dimension], f"segments.{dimension} targets")
    return out


@check("funnel", "funnel shares are consistent")
def funnel(spec: Spec) -> list[str]:
    s, out = spec.shop.scale, []
    if abs(s.checkout_completion_share + s.payment_failure_share + s.abandonment_share - 1) > 1e-9:
        out.append("checkout completion + payment failures + abandonment do not add up to 1")
    if abs(s.click_share * s.cart_per_click - s.kpi_baseline) > 0.0005:
        out.append(
            f"click share x cart per click = {s.click_share * s.cart_per_click:.4f}, not the KPI baseline {s.kpi_baseline}"
        )
    return out


@check("kpi", "the traffic-weighted KPI from the segment factors is the baseline within 0.1 points")
def kpi(spec: Spec) -> list[str]:
    overall = spec.shop.overall_kpi()
    problems = (
        []
        if abs(overall - spec.shop.scale.kpi_baseline) <= 0.001
        else [f"the overall KPI is {overall:.3%}, more than 0.1 points from {spec.shop.scale.kpi_baseline:.1%}"]
    )
    peak = max(max(click for click, _ in spec.shop.cell_rates().values()), 0)
    return problems + ([f"a cell has a click share of {peak:.0%}, above 100%"] if peak > 1 else [])


@check("campaign", "a traffic-mix campaign can lower the KPI by about 27% (24 to 30%)")
def campaign(spec: Spec) -> list[str]:
    fault = next((f for i in spec.checklist.incident for f in i.faults if f.cause == "traffic_mix"), None)
    if fault is None:
        return ["no scripted incident has a traffic_mix fault"]
    mix = spec.shop.campaign_mix(fault.knobs["tail_share"], fault.knobs["android_share"])
    drop = 1 - spec.shop.overall_kpi(mix) / spec.shop.overall_kpi()
    return [] if 0.24 <= drop <= 0.30 else [f"the campaign lowers the KPI by {drop:.1%}, not about 27%"]


@check("latency", "the latency sampler meets the quantile targets within 10%")
def latency(spec: Spec) -> list[str]:
    lat, out = spec.shop.latency, []
    got = lat.quantiles()
    for key, target in (("p50", lat.target_p50_ms), ("p95", lat.target_p95_ms), ("p99", lat.target_p99_ms)):
        if abs(got[key] - target) / target > lat.quantile_tolerance:
            out.append(f"{key} is {got[key]:.0f} ms, more than {lat.quantile_tolerance:.0%} from {target:.0f} ms")
    if got["timeout_share"] > 0.001:
        out.append(f"timeouts at baseline are {got['timeout_share']:.3%}, expected about 0.01%")
    return out


@check("catalog_spec", "catalog sizes add up and the vocabularies are big enough")
def catalog_spec(spec: Spec) -> list[str]:
    c, out = spec.shop.catalog, []
    if c.products != c.products_per_category * len(CATEGORIES):
        out.append(f"products ({c.products}) is not {len(CATEGORIES)} x {c.products_per_category}")
    if c.queries_head + c.queries_torso + c.queries_tail != c.distinct_queries:
        out.append("queries head + torso + tail do not add up to distinct_queries")
    out += _same(spec.shop.vocab, CATEGORIES, "vocab categories") + _same(c.price_median, CATEGORIES, "price medians")
    heads = torsos = tails = 0
    for name, vocab in spec.shop.vocab.items():
        kinds = {"brand": len(vocab.brands), **{k: len(v) for k, v in vocab.attributes.items()}}
        types, values = len(vocab.types), list(kinds.values())
        if types * values[0] * values[1] * values[2] < c.products_per_category:
            out.append(f"vocab {name} cannot make {c.products_per_category} distinct products")
        heads += types * (1 + values[0])
        torsos += types * sum(values)
        tails += types * sum(values[i] * values[j] for i in range(3) for j in range(i + 1, 3))
    for kind, capacity, needed in (
        ("head", heads, c.queries_head),
        ("torso", torsos, c.queries_torso),
        ("tail", tails, c.queries_tail),
    ):
        if capacity < needed:
            out.append(f"the vocabularies give only {capacity} distinct {kind} queries, {needed} are needed")
    return out


@check("limits_agree", "values also held in rca.core.constants.LIMITS are equal there and here")
def limits_agree(spec: Spec) -> list[str]:
    pairs = [
        ("time.session_window_minutes", spec.shop.time.session_window_minutes, LIMITS.session_window_minutes),
        ("time.history_days", spec.shop.time.history_days, LIMITS.history_days),
        ("time.bucket_minutes", spec.shop.time.bucket_minutes, LIMITS.bucket_minutes),
        ("gap_rules.suppress_share", spec.thresholds.gap_rules.suppress_share, LIMITS.data_gap_suppress_share),
        ("text.window_minutes", spec.thresholds.text.window_minutes, LIMITS.text_window_minutes),
        ("text.aligned_minutes", spec.thresholds.text.aligned_minutes, LIMITS.text_aligned_minutes),
        ("text.text_only_cap", spec.thresholds.text.text_only_cap, LIMITS.text_only_cap),
    ]
    return [f"{name} is {here!r} in the spec but {there!r} in LIMITS" for name, here, there in pairs if here != there]


# ============================================================================ the ranker
@check("ranker", "the ranker history replays to the normal values, inside the allowed ranges")
def ranker(spec: Spec) -> list[str]:
    r, out = spec.ranker, []
    if [v.id for v in r.versions] != [f"v{n}" for n in range(1, len(r.versions) + 1)] or len(r.versions) != 41:
        out.append("the versions are not v1 to v41 in order")
    hours = [v.at_hours for v in r.versions]
    if hours != sorted(hours):
        out.append("version times are not increasing")
    if set(r.versions[0].changes) != set(r.settings):
        out.append("v1 must set every setting")
    for version, settings in zip(r.versions, r.replay(), strict=True):
        for name, value in settings.items():
            if name not in r.settings:
                out.append(f"{version.id} sets an unknown setting {name}")
            elif not r.settings[name].min <= value <= r.settings[name].max:
                out.append(f"{version.id}: {name} = {value} is outside its range")
    if r.current() != r.normal():
        out.append("replaying v1 to v41 does not end at the normal values")
    if sum(1 for v in r.versions if 0 <= v.at_hours < spec.shop.time.history_days * 24) != 10:
        out.append("about 10 versions (exactly v32 to v41) should fall inside the 7-day history")
    return out


# ============================================================================ causes, tools, actions, thresholds
@check("vocabulary", "causes, tools and actions agree with rca.core.constants")
def vocabulary(spec: Spec) -> list[str]:
    out = _same(spec.causes.cause, CAUSES, "causes") + _same(spec.tools.tool, TOOLS, "tools")
    out += _same(spec.actions.action, [a.id for a in ACTIONS], "actions")
    # Argument models are defined once, in the tool registry; the spec must not advertise an uncallable tool.
    from rca.tools import REGISTRY  # imported here so loading the spec itself stays independent of the tool layer

    out += _same(REGISTRY, TOOLS, "tool argument models")
    for name, registered in REGISTRY.items():
        if name in spec.tools.tool and set(registered.provides) != set(spec.tools.tool[name].fields):
            out.append(f"tool {name}: argument model's provided fields disagree with spec/tools.toml")
    for action in ACTIONS:
        row = spec.actions.action.get(action.id)
        if row and (row.cause, row.what, row.undo, row.risk) != (action.cause, action.what, action.undo, action.risk):
            out.append(f"action {action.id} differs from rca.core.constants.ACTIONS")
    return out


@check("cause_complete", "every cause has signals, a runbook and an action (or a stated reason for none)")
def cause_complete(spec: Spec) -> list[str]:
    runbooks = {d.id for d in spec.documents.document if d.kind == "runbook"}
    out = []
    for name, cause in spec.causes.cause.items():
        if not cause.signals:
            out.append(f"cause {name} has no signals")
        if cause.runbook not in runbooks:
            out.append(f"cause {name}: runbook {cause.runbook!r} is not a runbook in documents.toml")
        if cause.action != ACTION_FOR_CAUSE.get(name):
            out.append(f"cause {name}: action is {cause.action!r}, expected {ACTION_FOR_CAUSE.get(name)!r}")
        if cause.action is None and not cause.no_action_reason:
            out.append(f"cause {name} has no action and gives no reason")
        out += [f"cause {name}: unknown home stage {s!r}" for s in cause.home_stages if s not in STAGES]
        if not cause.knobs:
            out.append(f"cause {name} has no knobs")
    return out


@check("signals", "signals are unique, use real tools, quote only fields their tool provides, and have thresholds")
def signals(spec: Spec) -> list[str]:
    out, found = [], spec.causes.all_signals()
    ids = [s.id for _, s in found]
    out += [f"signal {i} is defined {n} times" for i, n in Counter(ids).items() if n > 1]
    fed: dict[str, set[str]] = {tool: set() for tool in spec.tools.tool}
    for cause, signal in found:
        tool = spec.tools.tool.get(signal.tool)
        if tool is None:
            out.append(f"signal {signal.id}: tool {signal.tool!r} is not defined")
            continue
        fed[signal.tool].add(signal.id)
        claims = [signal.supports_claim] + ([signal.contradicts_claim] if signal.contradicts_claim else [])
        for placeholder in {p for claim in claims for p in PLACEHOLDER.findall(claim)} - set(tool.fields):
            out.append(f"signal {signal.id}: claim quotes {{{placeholder}}}, which tool {signal.tool} does not provide")
        if (signal.contradicts is None) != (signal.contradicts_claim is None):
            out.append(f"signal {signal.id}: `contradicts` and `contradicts_claim` must both be present or both absent")
        if signal.id.startswith("text.") != (signal.tool == "search_evidence_text"):
            out.append(f"signal {signal.id}: only text.* signals come from search_evidence_text")
        elif signal.id.startswith("text.") and signal.id != f"text.{cause}":
            out.append(f"signal {signal.id} sits under cause {cause}")
        if not signal.id.startswith("text.") and signal.id not in spec.thresholds.signals:
            out.append(f"signal {signal.id} has no thresholds in thresholds.toml")
    out += [
        f"thresholds.toml has [signals.{name}] but no such signal exists" for name in spec.thresholds.signals if name not in ids
    ]
    out += [
        f"tool {name}: feeds {sorted(tool.feeds)} but causes.toml has {sorted(fed[name])}"
        for name, tool in spec.tools.tool.items()
        if set(tool.feeds) != fed[name] or len(tool.feeds) != len(set(tool.feeds))
    ]
    out += [f"cause {c} has no text.{c} signal" for c in CAUSES if f"text.{c}" not in ids]
    return out


@check("thresholds", "thresholds are well-formed")
def thresholds(spec: Spec) -> list[str]:
    t, out = spec.thresholds, []
    out += _same(t.tie_break.order, CAUSES, "tie_break order")
    if len(t.tie_break.order) != len(set(t.tie_break.order)):
        out.append("tie_break order repeats a cause")
    if t.retest.recovered_z >= t.retest.confirm_z:
        out.append("retest: recovered_z must be below confirm_z")
    if not 0 < t.levels.weight_other <= t.levels.weight_aligned:
        out.append("levels: a time-aligned signal must weigh at least as much as another")
    known = set(spec.changes.types.all)
    for name, values in t.signals.items():
        out += [
            f"signal {name}: change type {c!r} is not in changes.toml" for c in values.get("change_types", []) if c not in known
        ]
    return out


# ============================================================================ background changes
@check("changes", "background changes fit the 7-day history and cannot look like causes")
def changes(spec: Spec) -> list[str]:
    c, out = spec.changes, []
    window = spec.shop.time.history_days * 24
    promos = [e for e in c.changes if e.type == "promotion"]
    deploys = [e for e in c.changes if e.type == "deploy"]
    if not 16 <= len(promos) <= 24:
        out.append(f"{len(promos)} promotion entries; about 20 are expected")
    if not 4 <= len(deploys) <= 8 or not any(e.service == "search" for e in deploys):
        out.append(f"{len(deploys)} deploy entries; about 6 are expected, some of them search deploys")
    for entry in c.changes:
        if entry.type not in c.types.all:
            out.append(f"change {entry.text!r}: unknown type {entry.type!r}")
        if not 0 <= entry.at_hours < window:
            out.append(f"change {entry.text!r} is outside the {window}-hour history")
        if len(entry.text) > 160:
            out.append(f"change {entry.text!r} is longer than 160 characters")
        if entry.type == "promotion" and (
            entry.items_share is None or entry.items_share > 0.03 or entry.category not in CATEGORIES
        ):
            out.append(f"promotion {entry.text!r} must name a category and touch at most 3% of items")
    return out


# ============================================================================ scripted incidents
def _range_for(spec: Spec, cause: str | None, outside: str | None, knob: str) -> tuple[float, float] | None:
    if outside:
        found = spec.causes.outside.get(outside)
        knobs = found.knobs if found else {}
    else:
        knobs = spec.causes.cause[cause].knobs if cause in spec.causes.cause else {}
    if cause == "ranking" and knob in spec.ranker.settings:
        return spec.ranker.settings[knob].min, spec.ranker.settings[knob].max
    item = knobs.get(knob)
    if item is None or item.min is None or item.max is None:
        return None
    return item.min, item.max


@check("incidents", "the thirteen scripted incidents are valid: causes, slices, knobs inside their ranges, decoys, cards")
def incidents(spec: Spec) -> list[str]:
    incs, out = spec.checklist.incident, []
    out += _same([i.id for i in incs], EXPECTED_INCIDENTS, "incident ids")
    if [i.id for i in incs if i.size == "small"] != ["CL-11"]:
        out.append("exactly CL-11 must be the small incident")
    if sorted(i.demo_role for i in incs if i.demo_role) != ["A", "B"]:
        out.append("the demo roles A and B must each belong to one incident")
    for inc in incs:
        where = inc.id
        for fault in inc.faults:
            if fault.cause and fault.cause not in CAUSES or fault.outside and fault.outside not in spec.causes.outside:
                out.append(f"{where}: unknown fault {fault.kind!r}")
                continue
            out += [f"{where}: slice names an unknown category {v!r}" for v in fault.slice.categories if v not in CATEGORIES]
            out += [f"{where}: slice names an unknown device {v!r}" for v in fault.slice.devices if v not in DEVICES]
            for knob, value in fault.knobs.items():
                limits = _range_for(spec, fault.cause, fault.outside, knob)
                if limits is None:
                    out.append(f"{where}: {fault.kind} has no knob {knob!r}")
                elif not limits[0] <= value <= limits[1]:
                    out.append(f"{where}: {fault.kind} knob {knob} = {value} is outside {limits[0]} to {limits[1]}")
        for decoy in inc.decoys:
            if decoy.type not in spec.changes.types.all:
                out.append(f"{where}: decoy type {decoy.type!r} is not a change type")
            if decoy.close and decoy.minutes_before_onset < CLOSE_DECOY_MINUTES:
                out.append(
                    f"{where}: a close decoy sits {decoy.minutes_before_onset:g} minutes before the fault; at least 90 are needed"
                )
            for knob, value in (decoy.changes or {}).items():
                setting = spec.ranker.settings.get(knob)
                if setting is None or not setting.min <= value <= setting.max:
                    out.append(f"{where}: decoy sets {knob} = {value}, which is not an allowed ranker value")
        out += [
            f"{where}: scenario card field {name!r} is empty"
            for name, value in inc.card.model_dump().items()
            if not str(value).strip()
        ]
        fault_causes = {f.cause for f in inc.faults if f.cause}
        if inc.kind in ("single", "multi") and set(inc.truth.causes) != fault_causes:
            out.append(f"{where}: truth causes {inc.truth.causes} differ from the injected causes {sorted(fault_causes)}")
        if (
            inc.truth.pass_rule == "top1_is_cause"
            and len(inc.truth.causes) != 1
            or inc.truth.pass_rule == "multi_top3"
            and len(inc.truth.causes) < 2
        ):
            out.append(f"{where}: pass rule {inc.truth.pass_rule} does not fit truth causes {inc.truth.causes}")
        if inc.truth.pass_rule == "label" and inc.truth.outcome not in OUTCOME_LABELS:
            out.append(f"{where}: outcome {inc.truth.outcome!r} is not an outcome label")
        known_groups = spec.artifacts.group
        out += [f"{where}: artifact group {a.group!r} is not defined" for a in inc.artifacts if a.group not in known_groups]
        if (inc.text_trail == "explicit") != bool(inc.artifacts):
            out.append(f"{where}: text_trail 'explicit' goes with a list of artifacts, and only then")
    return out


@check("fingerprints", "every incident fingerprint is unique and stays out of the corpus id range")
def fingerprints(spec: Spec) -> list[str]:
    out = []
    prints = [i.fingerprint() for i in spec.checklist.incident]
    out += [f"incident fingerprint {p} appears {n} times" for p, n in Counter(prints).items() if n > 1]
    corpus = spec.documents.corpus.change_ids
    lo, hi = spec.generator.ids["checklist"]
    for inc in spec.checklist.incident:
        match = re.fullmatch(r"RC-(\d{4})", inc.change_id)
        if not match:
            out.append(f"{inc.id}: change id {inc.change_id!r} is not of the form RC-dddd")
            continue
        number = int(match.group(1))
        if any(a <= number <= b for a, b in (corpus["scripted"], corpus["hand_written"])):
            out.append(f"{inc.id}: change id {inc.change_id} is in the corpus range")
        if not lo <= number <= hi:
            out.append(f"{inc.id}: change id {inc.change_id} is outside the checklist range RC-{lo} to RC-{hi}")
    return out


@check("generator", "the tuning and held-out sets add up, use different seeds, and their id ranges do not overlap")
def generator(spec: Spec) -> list[str]:
    g, out = spec.generator, []
    for name, part in (("tuning", g.tuning), ("heldout", g.heldout)):
        total = part.single_per_cause * len(CAUSES) + part.multi + part.no_knowable_cause.total()
        if total != part.size:
            out.append(
                f"{name}: {part.single_per_cause} x {len(CAUSES)} + {part.multi} + "
                f"{part.no_knowable_cause.total()} = {total}, not {part.size}"
            )
    if g.tuning.seed == g.heldout.seed:
        out.append("the tuning and held-out sets use the same seed")
    if g.heldout.text_decisive_min > g.heldout.single_per_cause * len(CAUSES):
        out.append("more text-decisive incidents are required than there are single-cause incidents")
    ranges = {
        **g.ids,
        "corpus scripted": spec.documents.corpus.change_ids["scripted"],
        "corpus hand-written": spec.documents.corpus.change_ids["hand_written"],
    }
    names = list(ranges)
    for i, a in enumerate(names):
        for b in names[i + 1 :]:
            if ranges[a][0] <= ranges[b][1] and ranges[b][0] <= ranges[a][1]:
                out.append(f"change-id ranges overlap: {a} {ranges[a]} and {b} {ranges[b]}")
    pairs = {frozenset(p.split("+")) for p in g.common.must_include_pairs}
    out += [f"must_include_pairs names an unknown cause: {sorted(p)}" for p in pairs if not p <= set(CAUSES)]
    return out


# ============================================================================ documents and artifacts
@check("documents", "document ids are unique and the counts are 9 runbooks, 7 architecture notes, 7 references")
def documents(spec: Spec) -> list[str]:
    d, out = spec.documents, []
    ids = [x.id for x in d.document]
    out += [f"document id {i} appears {n} times" for i, n in Counter(ids).items() if n > 1]
    kinds = Counter(x.kind for x in d.document)
    for kind, expected in (
        ("runbook", d.counts.runbooks),
        ("architecture", d.counts.architecture),
        ("configuration", d.counts.configuration),
    ):
        if kinds[kind] != expected:
            out.append(f"{kinds[kind]} {kind} documents, expected {expected}")
    if len(ids) != 23:
        out.append(f"{len(ids)} reference documents; the approved plan has 23")
    mix, c = d.corpus.mix, d.corpus
    if (
        mix.single_cause_per_cause * len(CAUSES) + mix.multi_cause + mix.inconclusive + mix.transient_dip + mix.false_lead
        != c.scripted_records
    ):
        out.append("the mix of scripted records does not add up to scripted_records")
    if c.scripted_records + c.hand_written_records + len(ids) != 1073:
        out.append("records plus documents do not make the planned 1,073 (1,000 scripted + 50 hand-written + 23 reference)")
    return out


@check("artifacts", "text templates obey the leakage rules and each cause has relevant text")
def artifacts(spec: Spec) -> list[str]:
    a, out = spec.artifacts, []
    words = [(w, re.compile(rf"\b{re.escape(w)}\b", re.IGNORECASE)) for w in a.leakage.forbidden_words]
    patterns = [re.compile(p) for p in a.leakage.forbidden_patterns]
    ids = [t.id for t in a.templates.items]
    out += [f"template id {i} appears {n} times" for i, n in Counter(ids).items() if n > 1]
    if not 100 <= len(ids) <= 140:
        out.append(f"{len(ids)} templates; about 120 are expected")
    for t in a.templates.items:
        role = a.group[t.group].role if t.group in a.group else None
        if role is None:
            out.append(f"template {t.id}: group {t.group!r} is not defined")
        if t.kind not in a.kinds.all:
            out.append(f"template {t.id}: unknown kind {t.kind!r}")
        out += [f"template {t.id}: unknown placeholder {{{p}}}" for p in set(PLACEHOLDER.findall(t.text)) - TEMPLATE_PLACEHOLDERS]
        if role not in a.leakage.exempt_roles:
            out += [f"template {t.id} leaks: uses the word {word!r}" for word, regex in words if regex.search(t.text)]
            out += [f"template {t.id} leaks: matches {p.pattern!r}" for p in patterns if p.search(t.text)]
    for cause in CAUSES:
        rule = a.cause_rules.get(cause)
        if rule is None:
            out.append(f"cause {cause} has no rule in artifacts.toml")
            continue
        for group in rule.relevant:
            if a.group.get(group) is None or a.group[group].cause != cause or len(a.templates_in(group)) < 5:
                out.append(f"cause {cause}: group {group!r} must be defined for this cause with at least 5 templates")
        out += [f"cause {cause}: misleading group {g!r} is not defined" for g in rule.misleading if g not in a.group]
    out += [f"decoy group {g!r} is not defined" for g in a.decoy_rules.groups if g not in a.group]
    if (
        a.rates.relevant_per_fault_min > a.rates.relevant_per_fault_max
        or a.rates.decoys_per_fault_min > a.rates.decoys_per_fault_max
    ):
        out.append("a minimum count is above its maximum")
    return out


# ============================================================================ the runner
def run_checks(spec: Spec) -> list[CheckResult]:
    results = []
    for name, (what, function) in CHECKS.items():
        result = CheckResult(name, what)
        try:
            result.problems = function(spec)
        except Exception as err:  # noqa: BLE001  a crashing check is a failed check, and the others still run
            result.problems = [f"the check itself failed: {type(err).__name__}: {err}"]
        results.append(result)
    return results
