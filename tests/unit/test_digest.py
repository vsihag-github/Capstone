"""T13 digest reducer: fidelity on every `Evidence` the 13 tools produce on dev-like data, plus the zoom.

The pool is made of (a) the hand-made fixture of `tools_fixture` with every published table filled, so all 13 tools
answer with status ok, and (b) the real simulator (`live_fault.Continuation`, as the live detector tests use it) with
three scripted faults, running the checklist's own calls. Fidelity means, for each evidence: (1) the digest is within
its token budget by `count_tokens`; (2) every number a claim template of its tool may quote appears verbatim, under its
own name; (3) `evidence(id)` returns the full object, equal to what the tool returned.
`build_pool` is importable so the token distribution can be re-measured.
"""

import sqlite3
import statistics
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from live_fault import Continuation
from rca.agent.checklist import plan
from rca.agent.digest import DIGEST_TOKENS, TOOL_BUDGET, EvidenceBook, budget_for, digest, format_number, required_numbers
from rca.agent.store import InvestigationStore
from rca.core.clock import FakeClock
from rca.core.spec import load_spec
from rca.llm.tokens import count_tokens, exact_available
from rca.telemetry.changelog import TelemetryDb
from rca.telemetry.reader import open_read_only
from rca.tools import REGISTRY, Evidence, Status, ToolContext, call_tool
from rca.tools.base import IncidentContext
from tools_fixture import AS_OF, FAULT_START, TODAY, build, context

T0 = datetime(2026, 1, 1)
CORPUS = Path(__file__).resolve().parents[2] / "corpus"

needs_exact_tokenizer = pytest.mark.skipif(
    not exact_available(),
    reason="needs the pinned Qwen tokenizer (run `rca setup-model`); the fallback count is deliberately pessimistic",
)


def _minutes(start: datetime, n: int):
    return [(start + timedelta(minutes=i)).strftime("%Y-%m-%dT%H:%M") for i in range(n)]


def _hand_made(folder: Path, catalog: Path, corpus_db: Path | None) -> list[Evidence]:
    """All 13 tools on the exact fixture, every published table filled."""
    build(folder)
    spec = load_spec()
    normal = spec.ranker.normal()
    cl01 = next(i for i in spec.checklist.incident if i.id == "CL-01")
    telemetry = TelemetryDb(folder / "telemetry.db", FakeClock(AS_OF.replace(tzinfo=UTC)))
    for version, settings, moment in (
        ("v41", normal, TODAY + timedelta(hours=10)),
        ("v42", {**normal, **cl01.faults[0].knobs}, FAULT_START - timedelta(minutes=10)),
    ):
        telemetry.publish_config_version(version, "ranker", settings, "operator", version, ts=moment.replace(tzinfo=UTC))
    telemetry.close()
    (folder / "catalog.db").symlink_to(catalog)
    if corpus_db:
        (folder / "corpus.db").symlink_to(corpus_db)
    with sqlite3.connect(folder / "telemetry.db") as db:
        for day in range(8):
            hour = TODAY - timedelta(days=7 - day) + timedelta(hours=12)
            current = day == 7
            stamp = hour.strftime("%Y-%m-%dT%H:00")
            for category in ("apparel", "toys"):
                db.execute(
                    "INSERT INTO price_history VALUES (?,?,?,?)",
                    (stamp, category, 1.2 if current else 1.0, 0.1 if current else 0.2),
                )
                db.execute("INSERT INTO availability_hourly VALUES (?,?,?,?)", (stamp, category, 0.2 if current else 0.1, 100))
                for minute in _minutes(hour, 5):
                    db.execute("INSERT INTO lat_hist VALUES (?,?,?,?)", (minute, category, 10 if current else 3, 150))
            for minute in _minutes(hour, 30):
                rows = [
                    ("cart_fee", "charged", 60 if current else 30),
                    ("cart_fee", "free", 40 if current else 70),
                    ("payment_attempt", "primary", 100),
                    ("payment_attempt", "backup", 20),
                    ("payment_failure", "primary", 29 if current else 4),
                    ("payment_failure", "backup", 1),
                    ("promo_error", "SPRING10", 8 if current else 1),
                    ("promo_expired", "SPRING10", 8 if current else 0),
                ]
                db.executemany("INSERT INTO checkout_observations VALUES (?,?,?,?)", [(minute, *r) for r in rows])
        db.execute(
            "INSERT INTO change_log VALUES (?,?,?,?,?,?,?,?)",
            (
                "CHG-1",
                (FAULT_START - timedelta(minutes=10)).isoformat(),
                "ranker_config",
                "ranker",
                "v41",
                "v42",
                "operator",
                "new ranker",
            ),
        )
        db.execute(
            "INSERT INTO change_log VALUES (?,?,?,?,?,?,?,?)",
            (
                "CHG-2",
                (FAULT_START - timedelta(hours=1)).isoformat(),
                "shipping_policy",
                "delivery",
                "free over 50, fee 4",
                "free over 80, fee 6",
                "ops",
                "delivery policy",
            ),
        )
        db.execute(
            "INSERT INTO change_log VALUES (?,?,?,?,?,?,?,?)",
            (
                "CHG-3",
                (FAULT_START - timedelta(hours=1)).isoformat(),
                "promotion",
                "promo-code:SPRING10",
                "x",
                (FAULT_START - timedelta(minutes=45)).isoformat(),
                "ops",
                "code ended",
            ),
        )
        db.executemany(
            "INSERT INTO text_artifacts VALUES (?,?,?,?,?)",
            [
                (
                    "art-1",
                    (FAULT_START + timedelta(minutes=5)).isoformat(),
                    "support_ticket",
                    "support",
                    "Customers report search results look random and the popular items are missing from the top of the page, "
                    "ranking seems broken since the afternoon release, several apparel searches return unrelated products first",
                ),
                (
                    "art-2",
                    (FAULT_START + timedelta(minutes=9)).isoformat(),
                    "gateway_log",
                    "gateway",
                    "search ranking latency normal",
                ),
            ],
        )
    ctx = context(folder)
    out = []
    w = {"start": (FAULT_START - timedelta(minutes=30)).isoformat(), "end": (FAULT_START + timedelta(hours=1)).isoformat()}
    calls = [
        ("kpi_timeseries", {**w, "slice": "all"}),
        ("funnel_compare", {**w, "slice": "category:apparel"}),
        ("segment_breakdown", {**w, "dimension": "device"}),
        ("mix_vs_rate", {**w, "dimension": "category"}),
        ("change_log", w),
        ("config_diff", {}),
        ("price_promo_history", {**w, "category": "apparel"}),
        ("inventory_stats", {**w, "category": "apparel"}),
        ("latency_stats", {**w, "category": "apparel"}),
        ("replay_queries", {"top_n": 20}),
        ("search_docs", {"query": "ranking change popularity"}),
        ("checkout_diagnostics", {**w, "kind": "delivery_fee"}),
        ("checkout_diagnostics", {**w, "kind": "promo_codes"}),
        ("checkout_diagnostics", {**w, "kind": "payment"}),
        ("search_evidence_text", {**w, "query": "search ranking results popular items"}),
    ]
    try:
        out = [call_tool(name, args, ctx) for name, args in calls]
    finally:
        ctx.telemetry.close()
    return out


def _simulated(folder: Path, history: Path, label: str, seed: int) -> list[Evidence]:
    """The checklist's own calls (and a text search) on the real simulator with one scripted fault."""
    path = Continuation(history).run(folder, T0, label, 60, 3, seed)
    TelemetryDb(path, FakeClock(T0.replace(tzinfo=UTC))).close()  # creates the published tables, empty
    with sqlite3.connect(path) as db:
        db.execute(
            "INSERT INTO text_artifacts VALUES (?,?,?,?,?)",
            (
                "a1",
                (T0 + timedelta(hours=1, minutes=12)).isoformat(),
                "support_ticket",
                "support",
                "Checkout fails at the payment step, card authorization error, customers cannot pay",
            ),
        )
    onset = T0 + timedelta(hours=1, minutes=10)
    ctx = ToolContext(
        open_read_only(path, any_thread=True),
        load_spec(),
        T0 + timedelta(hours=3),
        IncidentContext(onset=onset, slices=("all",), started=onset + timedelta(minutes=5)),
        catalog_path=history / "catalog.db",
    )
    try:
        out = [call_tool(c.tool, c.args, ctx) for c in plan(ctx, CORPUS) if c.tool != "search_docs"]
        window = {"start": (onset - timedelta(minutes=50)).isoformat(), "end": (T0 + timedelta(hours=3)).isoformat()}
        out.append(call_tool("search_evidence_text", {**window, "query": "payment checkout authorization error"}, ctx))
    finally:
        ctx.telemetry.close()
    return out


def corpus_index(folder: Path) -> Path | None:
    """A small local index (a dozen records plus the reference documents) so search_docs answers; None if no local model."""
    from rca.rag.index import build_index

    small = folder / "corpus"
    for source in sorted((CORPUS / "records").glob("*.md"))[:12] + sorted((CORPUS / "reference").glob("*.md")):
        target = small / source.relative_to(CORPUS)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(source.read_text(encoding="utf-8"), encoding="utf-8")
    try:
        build_index(small, folder / "corpus.db")
    except (OSError, ValueError, RuntimeError):
        return None
    return folder / "corpus.db"


def build_pool(folder: Path, history: Path) -> list[Evidence]:
    folder.mkdir(parents=True, exist_ok=True)
    pool = _hand_made(folder / "hand", history / "catalog.db", corpus_index(folder))
    for seed, label in enumerate(("CL-01", "CL-12", "CL-05"), 1):
        pool += _simulated(folder, history, label, seed)
    return pool


@pytest.fixture(scope="module")
def pool(tmp_path_factory, real_history_folder):
    return build_pool(tmp_path_factory.mktemp("digest-pool"), real_history_folder)


def test_the_pool_covers_all_13_tools_and_every_status_it_meets(pool):
    assert {e.tool for e in pool} == set(REGISTRY) and len(REGISTRY) == 13
    assert sum(e.status is Status.OK for e in pool) >= 20  # not a pool of refusals
    assert len(pool) >= 40


@needs_exact_tokenizer
def test_every_digest_is_within_its_budget(pool):
    """80 tokens for every tool but funnel_compare (110): its 7 quotable numbers with the header cost 101 tokens in the pool."""
    over = [(e.tool, d.tokens) for e in pool if (d := digest(e, "I:E1")).tokens > budget_for(e.tool)]
    assert over == [] and DIGEST_TOKENS == 80 and TOOL_BUDGET == {"funnel_compare": 110}
    assert not any(digest(e, "I:E1").over_budget for e in pool)


@needs_exact_tokenizer
def test_the_budget_holds_in_the_worst_case_not_only_in_the_pool():
    """Every quotable number at its longest spelling (p-value 1.234e-300, change -123.4): the required part still fits."""
    one_call = {  # checkout_diagnostics gives the numbers of one kind per call
        "checkout_diagnostics": [
            ("threshold_now", "threshold_base", "fee_now", "fee_base"),
            ("route_failure_pct", "route_failure_ratio"),
            ("promo_error_ratio", "code_end_minutes_before_onset"),
        ]
    }
    cases = [(name, spec.provides) for name, spec in REGISTRY.items() if name not in one_call]
    cases += [(name, fields) for name, groups in one_call.items() for fields in groups]
    for name, fields in cases:
        numbers = {f: (1.234e-300 if f.endswith("p_value") else -123.4) for f in fields if f not in ("artifact_kind", "quote")}
        evidence = Evidence(
            tool=name, args={}, as_of="2026-01-01T00:00:00", status=Status.OK, numbers=numbers, summary="s", n_sessions=123456
        )
        made = digest(evidence, "investigation-with-a-long-name:E12")
        assert made.tokens <= budget_for(name) and not made.over_budget, (name, made.tokens)


def test_every_claim_number_survives_verbatim_under_its_name(pool):
    checked = 0
    for evidence in pool:
        made = digest(evidence, "I:E1")
        for name, value in required_numbers(evidence).items():
            assert f"{name}={format_number(value)}" in made.text, (evidence.tool, name, made.text)
            assert float(format_number(value)) == value  # the spelling loses nothing
            checked += 1
        assert set(made.required) == set(required_numbers(evidence))
    assert checked >= 40


def test_text_evidence_carries_its_kind_and_a_verbatim_quote(pool):
    seen = 0
    for evidence in (e for e in pool if e.tool == "search_evidence_text" and e.status is Status.OK):
        top, made = evidence.data["snippets"][0], digest(evidence, "I:E1")
        assert top["kind"] in made.text
        quote = made.text.split(f'{top["kind"]} "', 1)[1].rsplit('"', 1)[0].removesuffix("…")
        assert quote and quote in top["text"]  # verbatim (a prefix when it was cut)
        seen += 1
    assert seen >= 2


def test_zoom_returns_the_full_object_in_memory_and_from_the_store(pool, tmp_path):
    book = EvidenceBook("inv-1")
    store = InvestigationStore(tmp_path / "s.db")
    store.start("inv-2", "incident-1")
    stored = EvidenceBook("inv-2", store)
    for evidence in pool:
        first, second = book.add(evidence), stored.add(evidence)
        assert book.evidence(first.evidence_id) == evidence and stored.evidence(second.evidence_id) == evidence
        assert Evidence.model_validate_json(book.zoom(first.evidence_id)) == evidence
    assert Evidence.model_validate_json(EvidenceBook("inv-2", store).zoom("inv-2:E3")) == pool[2]  # a fresh book, a restart
    with pytest.raises(KeyError):
        book.evidence("inv-1:E999")
    with pytest.raises(KeyError):
        stored.evidence("inv-1:E1")  # another investigation's id


def test_a_number_the_digest_cannot_fit_is_flagged_never_dropped(pool):
    wide = next(e for e in pool if e.tool == "funnel_compare" and e.status is Status.OK)
    tight = digest(wide, "I:E1", limit=20)
    assert tight.over_budget and all(f"{n}={format_number(v)}" in tight.text for n, v in required_numbers(wide).items())


def test_format_number_is_canonical():
    assert [format_number(v) for v in (100.0, 12.5, -0.0, 1.234e-05, 0.0, 16.94)] == [
        "100",
        "12.5",
        "0",
        "1.234e-05",
        "0",
        "16.94",
    ]


@needs_exact_tokenizer
def test_distribution_is_reported(pool, capsys):
    sizes = sorted(digest(e, "I:E1").tokens for e in pool)
    raw = [count_tokens(e.model_dump_json()) for e in pool]
    with capsys.disabled():
        print(
            f"\nDIGEST TOKENS (n={len(sizes)}, exact tokenizer={exact_available()}): "
            f"min {sizes[0]}, median {statistics.median(sizes)}, "
            f"p90 {sizes[int(0.9 * len(sizes))]}, max {sizes[-1]}; raw evidence median {statistics.median(raw)}, max {max(raw)}"
        )
    assert sizes[-1] <= max(TOOL_BUDGET.values())
