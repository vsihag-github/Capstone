# ruff: noqa: E501
"""The citation validator and report schema (T9): clean reports pass, 100 seeded-defect reports are all caught."""

import random
import re
from itertools import cycle

import pytest

from rca.agent.validator import (
    ALTERED_NUMBER,
    BAD_LEVEL,
    BAD_OUTCOME,
    QUOTE,
    UNCITED,
    UNKNOWN_CAUSE,
    UNKNOWN_ID,
    UNKNOWN_PLACEHOLDER,
    UNKNOWN_SIGNAL,
    WRONG_TOOL,
    Claim,
    RankedCause,
    Report,
    fmt,
    render_claim,
    render_report,
    validate_claim,
    validate_report,
)
from rca.core.spec import load_spec
from rca.tools import Evidence
from rca.tools.base import Status

SPEC = load_spec()
SIGNAL = {s.id: s for c in SPEC.causes.cause.values() for s in c.signals}


def ev(tool: str, numbers: dict, summary: str = "x", data: dict | None = None, **args) -> Evidence:
    return Evidence(
        tool=tool, args=args, as_of="2026-01-08T13:00:00", status=Status.OK, summary=summary, numbers=numbers, data=data or {}
    )


NOTES = [
    "Ranker v42: popularity_weight 1.1 to 2.9 and title_match_weight 0.8 to 0.3; no canary",
    "Inventory feed sync failed: supplier file rejected, stale stock flags left in place",
    "Promotion started: 10% off selected toys",
]
TICKETS = [
    "Customer on iOS says the add to cart button does nothing after the update",
    "Payment page shows an error for every card since this afternoon",
    "Search results are slow and sometimes empty when I type a long query",
]


def evidence_set() -> dict[str, Evidence]:
    items = [
        ev("funnel_compare", {"click_share_change_pct": 41.27, "click_share_p_value": 1.2e-9, "cart_per_click_change_pct": 1.8,
                              "checkout_start_change_pct": 0.4, "checkout_start_p_value": 0.62,
                              "checkout_completion_change_pct": 0.2, "checkout_completion_p_value": 0.7}, "whole shop: click share down 41.3%", slice="all"),
        ev("change_log", {"change_minutes_before_onset": 7.0, "n_changes": 2, "n_aligned": 1}, "2 changes",
           data={"source_status": "available", "changes": [{"type": "ranker_config", "note": NOTES[0]}, {"type": "feed_sync", "note": NOTES[1]}, {"type": "promotion", "note": NOTES[2]}]}),
        ev("inventory_stats", {"unavailable_base_pct": 5.1, "unavailable_now_pct": 62.5, "unavailable_rise_points": 57.4, "top_unavailable_pct": 33.0}, "x"),
        ev("latency_stats", {"p95_ratio": 2.4, "timeout_ratio": 73.5}, "p95 2.4 times baseline"),
        ev("search_evidence_text", {"minutes_before_onset": 12.0}, "Found 3 text snippets",
           data={"snippets": [{"id": f"T{i}", "kind": "support_ticket", "text": t} for i, t in enumerate(TICKETS)]}),
        ev("config_diff", {"max_setting_change_pct": 163.6, "n_settings_changed": 2}, "ranker v42 against v41"),
    ]  # fmt: skip
    return {f"INV-1:E{i + 1}": item for i, item in enumerate(items)}


EVIDENCE = evidence_set()
IDS = list(EVIDENCE)
BY_TOOL = {e.tool: i for i, e in EVIDENCE.items()}
SIGNAL_CLAIMS = [  # (signal, tool) pairs whose templates can be filled from the evidence above
    s.id for c in SPEC.causes.cause.values() for s in c.signals
    if not s.id.startswith("text.") and s.tool in BY_TOOL
    and set(re.findall(r"\{(\w+)\}", s.supports_claim)) <= set(EVIDENCE[BY_TOOL[s.tool]].numbers)
]  # fmt: skip


def clean_report(seed: int) -> Report:
    rng = random.Random(seed)
    claims = []
    for n in range(rng.randint(2, 5)):
        if rng.random() < 0.5 and SIGNAL_CLAIMS:
            sid = rng.choice(SIGNAL_CLAIMS)
            claims.append(
                Claim(id=f"c{n}", text=SIGNAL[sid].supports_claim, evidence_ids=[BY_TOOL[SIGNAL[sid].tool]], signal=sid)
            )
        else:
            source, texts = rng.choice([(BY_TOOL["change_log"], NOTES), (BY_TOOL["search_evidence_text"], TICKETS)])
            words = rng.choice(texts).split()
            a = rng.randrange(0, len(words) - 3)
            quote = " ".join(words[a : a + rng.randint(3, min(8, len(words) - a))])
            claims.append(
                Claim(id=f"c{n}", text="The record says what happened around the onset.", evidence_ids=[source], quote=quote)
            )
    return Report(investigation_id="INV-1", outcome="ranking", causes=[RankedCause(cause="ranking", level="High")], claims=claims)


def usable_quote_claims(report: Report) -> list[int]:
    return [i for i, c in enumerate(report.claims) if c.quote]


def test_a_clean_claim_is_filled_by_code_from_the_evidence():
    claim = Claim(
        id="a",
        text="Click share fell {click_share_change_pct}% (p {click_share_p_value}).",
        evidence_ids=[BY_TOOL["funnel_compare"]],
    )
    assert validate_claim(claim, EVIDENCE, SPEC) == []
    assert render_claim(claim, EVIDENCE) == "Click share fell 41.27% (p 1.2e-09)."


def test_fmt_prints_one_way():
    assert [fmt(v) for v in (3.0, 41.27, 0.000123456, 226700.0, 12345.6, 1.2e-9, 73.5)] == [
        "3",
        "41.27",
        "0.0001235",
        "226700",
        "12350",
        "1.2e-09",
        "73.5",
    ]


def test_signal_templates_from_the_specification_validate_and_render():
    assert SIGNAL_CLAIMS, "no template could be filled from the test evidence"
    for sid in SIGNAL_CLAIMS:
        claim = Claim(id=sid, text=SIGNAL[sid].supports_claim, evidence_ids=[BY_TOOL[SIGNAL[sid].tool]], signal=sid)
        assert validate_claim(claim, EVIDENCE, SPEC) == [], sid
        assert "{" not in render_claim(claim, EVIDENCE)


@pytest.mark.parametrize("seed", range(100))
def test_a_clean_report_has_no_defect_and_renders_with_no_placeholder_left(seed):
    report = clean_report(seed)
    assert validate_report(report, EVIDENCE, SPEC) == []
    sentences = render_report(report, EVIDENCE, SPEC)
    assert len(sentences) == len(report.claims) and not any("{" in s for s in sentences)


# --------------------------------------------------------------------------------------------------------- seeded defects
def with_claim(report: Report, index: int, claim: Claim) -> Report:
    claims = list(report.claims)
    claims[index] = claim
    return report.model_copy(update={"claims": claims})


def wrong_id(report: Report, rng: random.Random) -> Report:
    index = rng.randrange(len(report.claims))
    claim = report.claims[index]
    bad = rng.choice(["INV-1:E99", "INV-2:E1", "E1", "INV-1:E0", f"{IDS[0]}x", ""])
    return with_claim(report, index, claim.model_copy(update={"evidence_ids": [bad, *claim.evidence_ids[1:]]}))


def uncited(report: Report, rng: random.Random) -> Report:
    index = rng.randrange(len(report.claims))
    return with_claim(report, index, report.claims[index].model_copy(update={"evidence_ids": []}))


def altered_number(report: Report, rng: random.Random) -> Report:
    """A claim written with a typed number that the evidence does not hold (the model "rounded" or invented it)."""
    index = rng.randrange(len(report.claims))
    claim = report.claims[index]
    evidence = EVIDENCE[claim.evidence_ids[0]]
    allowed = {fmt(v) for v in evidence.numbers.values()}
    value = rng.choice([13, 27.5, 64, 88.8, 5.5, 1234, 0.37, 91])
    while fmt(value) in allowed:
        value += 1.7
    text = f"The measured change is {fmt(value)}% and nothing else moved."
    return with_claim(report, index, claim.model_copy(update={"text": text, "quote": None, "signal": None}))


def altered_filled_number(report: Report, rng: random.Random) -> Report:
    """A filled sentence with one number changed: the same defect, from a sentence that began as a good template."""
    index = rng.randrange(len(report.claims))
    claim = report.claims[index]
    evidence = EVIDENCE[claim.evidence_ids[0]]
    name = rng.choice(sorted(evidence.numbers))
    value = evidence.numbers[name]
    changed = fmt(value * 1.37 + 0.31)
    while changed in {fmt(v) for v in evidence.numbers.values()}:
        changed = fmt(float(changed) + 1.9)
    return with_claim(
        report,
        index,
        claim.model_copy(
            update={"text": f"The figure for {name.replace('_', ' ')} was {changed}.", "quote": None, "signal": None}
        ),
    )


def bad_quote(report: Report, rng: random.Random) -> Report:
    indexes = usable_quote_claims(report)
    if not indexes:
        claim = Claim(id="q", text="A record says so.", evidence_ids=[BY_TOOL["change_log"]], quote=NOTES[0])
        report = report.model_copy(update={"claims": [*report.claims, claim]})
        indexes = [len(report.claims) - 1]
    index = rng.choice(indexes)
    claim = report.claims[index]
    words = claim.quote.split()
    kind = rng.choice(["swap", "insert", "case", "drop", "other"])
    if kind == "swap" and len(words) > 1:
        j = rng.randrange(len(words) - 1)
        words[j], words[j + 1] = words[j + 1], words[j]
        if words == claim.quote.split():
            words.append("extra")
    elif kind == "insert":
        words.insert(rng.randrange(len(words)), "really")
    elif kind == "case":
        words = [w.upper() if i == 0 else w for i, w in enumerate(words)]
        if words == claim.quote.split():
            words.append("extra")
    elif kind == "drop":
        words = [*words[:-1], words[-1] + "s"]
    else:
        words = ["The", "customer", "said", *words]
    return with_claim(report, index, claim.model_copy(update={"quote": " ".join(words)}))


DEFECTS = {
    "wrong_id": (wrong_id, {UNKNOWN_ID, UNCITED}),
    "uncited": (uncited, {UNCITED}),
    "altered_number": (altered_number, {ALTERED_NUMBER}),
    "altered_filled": (altered_filled_number, {ALTERED_NUMBER}),
    "bad_quote": (bad_quote, {QUOTE}),
}


def seeded_reports() -> list[tuple[str, Report, set[str]]]:
    kinds = cycle(DEFECTS)
    out = []
    for seed in range(1000, 1100):
        kind = next(kinds)
        make, codes = DEFECTS[kind]
        out.append((kind, make(clean_report(seed), random.Random(seed)), codes))
    return out


def test_all_100_seeded_defect_reports_are_detected_with_the_right_code_and_no_clean_report_is_flagged():
    seeded = seeded_reports()
    assert len(seeded) == 100
    missed = [
        (kind, i)
        for i, (kind, report, codes) in enumerate(seeded)
        if not {d.code for d in validate_report(report, EVIDENCE, SPEC)} & codes
    ]
    assert missed == []
    flagged = [seed for seed in range(100) if validate_report(clean_report(seed), EVIDENCE, SPEC)]
    assert flagged == []  # 0 false alarms on 100 clean reports
    assert {kind for kind, _, _ in seeded} == set(
        DEFECTS
    )  # all four defect families, 20 of each (the number defect has two forms)


def test_a_defective_report_is_never_rendered():
    kind, report, _ = seeded_reports()[0]
    with pytest.raises(ValueError, match="defects"):
        render_report(report, EVIDENCE, SPEC)


# --------------------------------------------------------------------------------------------------------------- edge cases
def one(text="Click share fell.", ids=None, **kw) -> Claim:
    return Claim(id="a", text=text, evidence_ids=ids if ids is not None else [BY_TOOL["funnel_compare"]], **kw)


def codes(claim: Claim) -> set[str]:
    return {d.code for d in validate_claim(claim, EVIDENCE, SPEC)}


def test_a_placeholder_must_be_a_number_of_the_cited_evidence_not_of_another_record():
    assert codes(one("{p95_ratio} times slower")) == {UNKNOWN_PLACEHOLDER}
    assert codes(one("{p95_ratio} times slower", ids=[BY_TOOL["funnel_compare"], BY_TOOL["latency_stats"]])) == set()


def test_format_specs_and_broken_templates_are_refused():
    assert codes(one("{click_share_change_pct:.0f}")) == {UNKNOWN_PLACEHOLDER}
    assert UNKNOWN_PLACEHOLDER in codes(one("a {broken"))
    assert UNKNOWN_PLACEHOLDER in codes(one("{} and {0}"))


def test_numbers_the_tool_wrote_in_its_summary_are_allowed_and_others_are_not():
    assert codes(one("Click share was down 41.3% in the whole shop")) == set()  # the summary says 41.3%
    assert codes(one("Click share was down 41.4%")) == {ALTERED_NUMBER}
    assert codes(one("About 41 percent")) == {ALTERED_NUMBER}  # rounded by hand is a typed number
    assert codes(one("The p value is 1.2e-9")) == set()  # the same number in another spelling is the same number


def test_the_thresholds_a_signal_template_names_are_allowed_but_only_for_that_signal():
    template = SIGNAL["delivery_fee.stage_signature"].supports_claim  # names "within 8%"
    claim = one(template, signal="delivery_fee.stage_signature")
    assert validate_claim(claim, EVIDENCE, SPEC) == []
    assert codes(one("Each stayed within 8%")) == {ALTERED_NUMBER}  # no signal named: 8 is a typed number


def test_a_signal_claim_must_cite_the_tool_that_feeds_it_and_the_signal_must_exist():
    assert codes(
        one("Click share fell {click_share_change_pct}%", ids=[BY_TOOL["funnel_compare"]], signal="latency.percentiles_rise")
    ) == {WRONG_TOOL}
    assert codes(one("x", signal="made.up_signal")) == {UNKNOWN_SIGNAL}


def test_quotes_must_be_word_for_word_but_may_differ_in_whitespace():
    cited = [BY_TOOL["change_log"]]
    good = "popularity_weight 1.1 to 2.9"
    assert codes(one("Note.", ids=cited, quote=good)) == set()
    assert codes(one("Note.", ids=cited, quote="popularity_weight   1.1\nto 2.9")) == set()
    for bad in ("Popularity_weight 1.1 to 2.9", "popularity_weight 1.1 to 2.8", "popularity weight 1.1 to 2.9", "", "   "):
        assert codes(one("Note.", ids=cited, quote=bad)) == {QUOTE}, bad
    assert codes(one("Note.", ids=[BY_TOOL["latency_stats"]], quote=good)) == {QUOTE}  # quoted from evidence it does not cite


def test_a_quote_from_a_text_snippet_is_accepted():
    assert codes(one("A ticket.", ids=[BY_TOOL["search_evidence_text"]], quote="add to cart button does nothing")) == set()


def test_report_headline_must_be_a_cause_or_an_outcome_label_with_a_known_level():
    report = clean_report(1)
    assert validate_report(report.model_copy(update={"outcome": "Inconclusive: cause unknown"}), EVIDENCE, SPEC) == []
    assert {d.code for d in validate_report(report.model_copy(update={"outcome": "the weather"}), EVIDENCE, SPEC)} == {
        BAD_OUTCOME
    }
    levels = [RankedCause(cause="ranking", level="Certain")]
    assert {d.code for d in validate_report(report.model_copy(update={"causes": levels}), EVIDENCE, SPEC)} == {BAD_LEVEL}
    causes = [RankedCause(cause="gremlins", level="Low")]
    assert {d.code for d in validate_report(report.model_copy(update={"causes": causes}), EVIDENCE, SPEC)} == {UNKNOWN_CAUSE}


def test_duplicate_claim_ids_are_refused_and_extra_fields_do_not_validate():
    report = clean_report(2)
    doubled = report.model_copy(update={"claims": [report.claims[0], report.claims[0]]})
    assert UNCITED in {d.code for d in validate_report(doubled, EVIDENCE, SPEC)}
    with pytest.raises(ValueError):
        Claim(id="a", text="x", evidence_ids=[], invented="y")
