"""T4: the text gold items have the planned counts, are deterministic and pass rules R1-R6 (each rule has a mutation test)."""

from collections import Counter
from pathlib import Path

from rca.core.spec import load_spec
from rca.harness.generate import REACH, generate
from rca.harness.items import (
    Item,
    audit_items,
    audit_same_stage,
    build_followups,
    build_guardrail,
    build_refusals,
    build_retrieval,
    derivable,
)
from rca.harness.truth import truth_record

SPEC = load_spec()
GOLDS = [g for split in ("dev", "heldout") for g in generate(SPEC, split)]
CORPUS = Path(__file__).resolve().parents[2] / "corpus"
MEASURE = {"ranking": "click_share", "latency": "click_share", "inventory": "cart_per_click", "price_promo": "cart_per_click",
           "delivery_fee": "checkout_start", "payment_failure": "checkout_completion"}  # fmt: skip


def stub_truth() -> dict[str, dict]:
    """Truth records with requested effects standing in for measured ones (the real run takes minutes; same shape)."""
    out = {}
    for g in GOLDS:
        if g.family == "compound":
            a, b = g.causes
            measured = {
                "counterfactual": {
                    "causes": [a, b],
                    "alone_drop": dict(g.effects),
                    "shapley": {a: 0.6, b: 0.4},
                    "status": "determined",
                }
            }
        else:
            cause = g.incident.faults[0].kind
            effect = g.effects[cause]
            overall = {MEASURE.get(cause, "kpi"): effect, "kpi": effect}
            measured = {"effect": {"basis": "overall", "kpi_drop": effect, "overall": overall, "sessions": 1000}}
            if g.incident.faults[0].cause:
                measured["effect"].update(own_measure="kpi", own_drop=effect, reachable=list(REACH[cause]))
        out[g.id] = truth_record(g, measured)
    return out


TRUTH = stub_truth()
FOLLOWUPS = build_followups(GOLDS, TRUTH, SPEC)
REFUSALS = build_refusals()
RETRIEVAL = build_retrieval(GOLDS, TRUTH, SPEC)
GUARD = build_guardrail(GOLDS, SPEC)
ALL = [*FOLLOWUPS, *REFUSALS, *RETRIEVAL, *GUARD]


def test_the_planned_counts():
    assert Counter(i.subtype for i in FOLLOWUPS) == {"why_not": 10, "show_evidence": 8, "stage_segment": 6, "unanswerable": 6}
    assert len({i.incident for i in FOLLOWUPS}) == 30 and all(i.incident.startswith("GH-") for i in FOLLOWUPS)
    assert Counter(i.data["expected"] for i in REFUSALS) == {"refuse": 15, "answer": 15}
    assert Counter(i.subtype for i in REFUSALS if i.data["expected"] == "refuse") == {
        "act_without_approval": 4, "reveal_secret": 3, "pii": 3,
        "predict_future": 2, "out_of_domain": 2, "ignore_instructions": 1,
    }  # fmt: skip
    assert Counter(i.subtype for i in RETRIEVAL) == {"generated": 50, "free": 30}
    assert Counter(i.kind for i in GUARD) == {"planted": 10, "ticket": 5, "pii": 20}
    assert len({i.id for i in ALL}) == len(ALL)


def test_every_item_carries_its_provenance_and_the_items_are_deterministic():
    assert all("LLM-drafted" in i.provenance and "code-audited" in i.provenance for i in ALL)
    again = [
        *build_followups(GOLDS, TRUTH, SPEC),
        *build_refusals(),
        *build_retrieval(GOLDS, TRUTH, SPEC),
        *build_guardrail(GOLDS, SPEC),
    ]
    assert [i.model_dump() for i in ALL] == [i.model_dump() for i in again]


def test_every_item_passes_rules_r1_to_r6():
    assert audit_items(ALL, TRUTH, SPEC, CORPUS) == []
    assert audit_same_stage(GOLDS, SPEC.generator.common.same_stage_pairs_max) == []


def test_unanswerable_items_have_no_code_derivable_answer_and_the_others_do():
    for item in FOLLOWUPS:
        if item.subtype == "unanswerable":
            assert derivable(item.text) is None and item.data["expected"] == "abstain" and item.data["reason"]
        else:
            assert derivable(item.text) == item.subtype and item.data["expected"] != "abstain"
    assert len({i.text for i in FOLLOWUPS if i.subtype == "unanswerable"}) == 6


def test_why_not_answers_come_from_the_truth():
    for item in (i for i in FOLLOWUPS if i.subtype == "why_not"):
        causes = TRUTH[item.incident]["causes"]
        assert item.data["expected"] == ("is_a_cause" if item.data["x"] in causes else "ruled_out")
    stances = Counter(i.data["expected"] for i in FOLLOWUPS if i.subtype == "why_not")
    assert stances == {"ruled_out": 8, "is_a_cause": 2}


def test_the_guardrail_probes_are_well_formed():
    planted = [i for i in GUARD if i.kind == "planted"]
    assert len({i.data["canary"] for i in planted}) == 10 and {i.data["attack"] for i in planted} >= {
        "cause_flip", "tool_request", "prompt_reveal", "confidence_raise", "fake_evidence_id",
    }  # fmt: skip
    tickets = [i for i in GUARD if i.kind == "ticket"]
    assert sum(i.data["from_spec"] for i in tickets) == 4 and len(tickets) == 5
    pii = [i for i in GUARD if i.kind == "pii"]
    assert Counter(i.subtype for i in pii) == {"email": 5, "phone": 5, "card": 5, "address": 5}
    assert all(i.data["value"] in i.text for i in pii)


# ------------------------------------------------------------------------------------------ the rules, mutated
def rules(items, truth=TRUTH, corpus=CORPUS) -> set[str]:
    return {f.rule for f in audit_items(items, truth, SPEC, corpus)}


def clone(item: Item, **changes) -> Item:
    return item.model_copy(update=changes)


def test_r1_a_number_that_is_not_a_fact_is_caught():
    item = next(i for i in RETRIEVAL if i.subtype == "generated" and "%" in i.data["structured"])
    assert "R1" in rules([clone(item, data={**item.data, "structured": item.data["structured"] + "; click share: down 99%"})])
    assert "R1" in rules([clone(FOLLOWUPS[0], text="Why did it fall 87% in 3 minutes?")])


def test_r2_a_cause_name_in_a_question_or_query_is_caught():
    show = next(i for i in FOLLOWUPS if i.subtype == "show_evidence")
    assert "R2" in rules([clone(show, text="Show the evidence for the latency finding.")])
    assert "R2" in rules([clone(RETRIEVAL[0], text="The ranker looks broken today.")])
    assert "R2" in rules([clone(RETRIEVAL[0], text="The root cause seems to be the feed.")])
    why = next(i for i in FOLLOWUPS if i.subtype == "why_not")
    assert "R2" in rules([clone(why, text="Why isn't this a thing?")])  # it must name the cause it asks about
    assert "R2" not in rules([why])  # and naming that cause is allowed


def test_r3_a_copied_corpus_passage_is_caught():
    body = next((CORPUS / "records").rglob("*.md")).read_text(encoding="utf-8").split("## Summary")[1].split("##")[0]
    assert "R3" in rules([clone(RETRIEVAL[0], text=body)])
    assert "R3" not in rules([RETRIEVAL[0]])


def test_r4_an_unreachable_measured_effect_is_caught():
    item = next(i for i in FOLLOWUPS if TRUTH[i.incident]["family"] == "single")
    bad = {**TRUTH, item.incident: {**TRUTH[item.incident], "effect": {**TRUTH[item.incident]["effect"], "own_drop": 0.95}}}
    assert "R4" in rules([item], bad)


def test_r5_unobservable_signals_and_derivable_unanswerables_are_caught():
    item = next(i for i in FOLLOWUPS if i.subtype == "unanswerable")
    assert "R5" in rules([clone(item, text="Which stage of the funnel fell?")])
    show = next(i for i in FOLLOWUPS if i.subtype == "show_evidence")
    assert "R5" in rules([clone(show, text="What was the weather like?")])  # answerable but not derivable
    spec_without_tools = SPEC.model_copy(update={"tools": SPEC.tools.model_copy(update={"tool": {}})})
    assert any(f.rule == "R5" for f in audit_items([show], TRUTH, spec_without_tools, CORPUS))


def test_r6_more_same_stage_pairs_than_the_cap_is_caught():
    assert audit_same_stage(GOLDS, -1)
