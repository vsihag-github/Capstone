"""LLM card generation: validator, repair loop, selection, client safety. Offline: the model is a deterministic stub."""

import json

import pytest

from rca.core.spec import get_spec
from rca.corpus import cardcheck
from rca.corpus.cardschema import LlmFacts
from rca.corpus.facts import cards
from rca.corpus.generate import build_prompt, generate_card, generate_cards, select
from rca.corpus.llm import ChatClient, NotConfigured, parse_json

SPEC = get_spec()


def _measures(tests: dict[str, str], headline: float | None) -> dict[str, float]:
    out = {}
    for name, expression in tests.items():
        operator, limit = expression.split()
        limit = float(limit)
        out[name] = max(limit * 1.5, limit + 0.01) if operator == ">=" and limit > 0 else limit if operator == ">=" else limit * 0.5
    if headline is not None and "drop" in out and "drop" in tests and tests["drop"].startswith(">="):
        out["drop"] = headline
    return out


def stub_facts(task: dict) -> dict:
    """What a well-behaved model would return for a task: every number chosen to satisfy the spec's own tests."""
    kind = task["kind"]
    if kind == "transient":
        return {"signals": [], "ruled_out": [], "decoy": None}
    percent_at = {h["stage"]: int(h["relative_drop_percent"]) / 100 for h in task["headlines"]}
    confirmed, rule_out_signals = task["confirmed_signals"], task["rule_out_signals"]
    signals = []
    if kind != "inconclusive":
        for cause in task["confirmed_causes"]:
            for brief in confirmed[cause]:
                stage = {"click_share_drop": "click_share", "cart_per_click_drop": "cart_per_click"}.get(brief["id"].split(".")[1])
                if stage is None and brief["id"].endswith("stage_signature"):
                    stage = {"delivery_fee": "checkout_start", "payment_failure": "checkout_completion"}[cause]
                if stage is not None and stage not in percent_at:
                    signals.append({"id": brief["id"], "status": "missing"})
                elif brief["log_change_types"]:
                    signals.append({"id": brief["id"], "status": "supports", "logged_change": brief["log_change_types"][0]})
                else:
                    signals.append({"id": brief["id"], "status": "supports", "measures": _measures(brief["supports_tests"], percent_at.get(stage))})
    other = task["rule_out"]
    brief = next(b for b in rule_out_signals if b["contradicts_when"])
    entry = {"cause": other, "signal_id": brief["id"]}
    if brief["log_change_types"]:
        entry["logged_change"] = None
    else:
        entry["measures"] = _measures(brief["contradicts_tests"], None)
    decoy = None
    if kind == "false_lead":
        types = sorted({t for b in rule_out_signals for t in (b["log_change_types"] or [])}) or ["deploy"]
        decoy = {"change_type": types[0], "text": f"{types[0]} logged near onset"}
    return {"signals": signals, "ruled_out": [entry], "decoy": decoy}


class StubChat:
    model = "stub-model"

    def __init__(self, *, fail_first: int = 0, replies: list[str] | None = None):
        self.calls, self.fail_first, self.replies = [], fail_first, replies

    def complete(self, system: str, user: str, *, temperature: float, max_tokens: int) -> str:
        self.calls.append(user)
        if self.replies is not None:
            return self.replies[min(len(self.calls) - 1, len(self.replies) - 1)]
        if len(self.calls) <= self.fail_first:
            return "{not json"
        return json.dumps(stub_facts(json.loads(user.split("\n\nYour previous reply")[0])))


def _card(kind: str, cause: str | None = None):
    return next(c for c in cards(SPEC) if c.kind == kind and (cause is None or c.causes[:1] == (cause,)))


def _facts(card, chat):
    facts, outcome, _ = generate_card(card, SPEC, chat)
    return facts, outcome


def _stub_for(card) -> StubChat:
    return StubChat()


@pytest.mark.parametrize("card", select(cards(SPEC), 450), ids=lambda c: c.id)
def test_a_spec_faithful_model_passes_the_validator_for_every_target(card):
    facts, outcome = _facts(card, _stub_for(card))
    assert outcome.status == "written", outcome.errors
    assert cardcheck.validate(card, facts, SPEC) == []


def test_every_pilot_selection_covers_each_kind_and_cause():
    pilot = select(cards(SPEC), 30)
    assert {c.kind for c in pilot} == {"single", "multi", "false_lead", "transient", "inconclusive"}
    assert {c.causes[0] for c in pilot if c.kind == "single"} == set(SPEC.causes.cause)


def _good(card):
    chat = _stub_for(card)
    facts, _ = _facts(card, chat)
    return facts


@pytest.mark.parametrize(
    ("mutate", "expected"),
    [
        (lambda d: next(r for r in d["signals"] if r["id"] == "ranking.click_share_drop")["measures"].update(drop=0.01), "required for supports"),
        (lambda d: d["signals"][0].update(id="latency.deploy_in_log"), "belongs to"),
        (lambda d: d.update(signals=d["signals"][:1]), "supporting readings"),
        (lambda d: d["ruled_out"][0].update(cause="ranking"), "must be a catalog cause"),
        (lambda d: d.update(ruled_out=[]), "must rule out"),
        (lambda d: d["signals"][0].update(status="contradicts"), "cannot be contradicted"),
    ],
)
def test_validator_catches_spec_violations(mutate, expected):
    card = _card("single", "ranking")
    data = _good(card).model_dump()
    mutate(data)
    errors = cardcheck.validate(card, LlmFacts.model_validate(data), SPEC)
    assert any(expected in error for error in errors), errors


def test_false_lead_needs_a_decoy_of_the_kind_the_other_cause_would_be_blamed_for():
    # pick a card whose ruled-out cause is blamed through a logged change (payment_failure has no such signal)
    card = next(c for c in cards(SPEC) if c.kind == "false_lead" and c.other not in ("payment_failure",))
    data = _good(card).model_dump()
    assert cardcheck.validate(card, LlmFacts.model_validate(data), SPEC) == []
    data["decoy"]["change_type"] = "admin_action"
    assert any("decoy must be" in e for e in cardcheck.validate(card, LlmFacts.model_validate(data), SPEC))
    data["decoy"] = None
    assert any("need a decoy" in e for e in cardcheck.validate(card, LlmFacts.model_validate(data), SPEC))


def test_transient_and_inconclusive_rules():
    transient = _card("transient")
    bad = LlmFacts.model_validate({"signals": [{"id": "ranking.change_in_log", "status": "missing"}]})
    assert cardcheck.validate(transient, bad, SPEC)
    inconclusive = _card("inconclusive")
    data = _good(inconclusive).model_dump()
    data["signals"] = [{"id": "ranking.change_in_log", "status": "supports", "logged_change": "ranker_config"}]
    assert any("cannot have a supporting" in e for e in cardcheck.validate(inconclusive, LlmFacts.model_validate(data), SPEC))


def test_a_stage_drop_must_match_the_cards_headline():
    card = _card("single", "ranking")
    data = _good(card).model_dump()
    reading = next(s for s in data["signals"] if s["id"] == "ranking.click_share_drop")
    reading["measures"]["drop"] = round(int(card.facts["change_percent"]) / 100 + 0.2, 2)
    assert any("disagrees" in e for e in cardcheck.validate(card, LlmFacts.model_validate(data), SPEC))


def test_repair_loop_sends_the_errors_back_and_gives_up_after_the_retries():
    card = _card("single", "ranking")
    chat = StubChat(replies=['{"signals": []}'])
    facts, outcome, _ = generate_card(card, SPEC, chat, repairs=2)
    assert facts is None and outcome.status == "rejected" and outcome.attempts == 3
    assert "failed these checks" in chat.calls[1] and "supporting readings" in chat.calls[1]


def test_malformed_json_is_repaired_when_the_model_recovers():
    card = _card("transient")
    chat = StubChat(fail_first=1)
    facts, outcome, _ = generate_card(card, SPEC, chat)
    assert outcome.status == "written" and outcome.attempts == 2 and facts is not None


def test_prompt_pins_code_owned_fields_and_lists_the_spec_tests():
    system, user = build_prompt(_card("single", "payment_failure"), SPEC)
    task = json.loads(user)
    assert task["confirmed_causes"] == ["payment_failure"] and task["headlines"][0]["stage"] == "checkout_completion"
    ids = {b["id"] for b in task["confirmed_signals"]["payment_failure"]}
    assert ids == {"payment_failure.stage_signature", "payment_failure.route_failure_rate"}
    assert "fractions" in system and "api" not in user.lower().replace("capital", "")


def test_generate_cards_writes_drafts_and_resumes(tmp_path):
    chat = StubChat()
    first = generate_cards(SPEC, chat, tmp_path, limit=4, progress=lambda _: None)
    assert [r.status for r in first] == ["written"] * 4
    record = json.loads((tmp_path / f"{first[0].card_id}.json").read_text())
    assert record["review"] == {"status": "draft"} and record["provenance"]["generator"] == "llm"
    assert record["provenance"]["model"] == "stub-model" and "key" not in json.dumps(record).lower()
    again = generate_cards(SPEC, chat, tmp_path, limit=4, progress=lambda _: None)
    assert [r.status for r in again] == ["skipped"] * 4


def test_parse_json_accepts_fences_and_chatter_but_not_garbage():
    assert parse_json('```json\n{"a": 1}\n```') == {"a": 1}
    assert parse_json('Sure! {"a": {"b": 2}} Hope that helps.') == {"a": {"b": 2}}
    for bad in ("no json here", "[1, 2]", "{broken"):
        with pytest.raises(ValueError):
            parse_json(bad)


def test_client_config_comes_from_env_and_never_leaks_the_key():
    with pytest.raises(NotConfigured) as error:
        ChatClient.from_env({"CORPUS_LLM_URL": "http://x/v1/chat/completions"})
    assert "CORPUS_LLM_MODEL" in str(error.value) and "CORPUS_LLM_KEY" in str(error.value)
    env = {"CORPUS_LLM_URL": "http://x/v1/chat/completions", "CORPUS_LLM_MODEL": "m", "CORPUS_LLM_KEY": "sk-secret", "CORPUS_LLM_HOST": "h.internal"}
    client = ChatClient.from_env(env)
    assert client._headers["Host"] == "h.internal" and "sk-secret" not in repr(client.__dict__.get("url"))


def test_prompt_keeps_the_ruled_out_causes_signals_out_of_the_readings_list():
    """Regression: a merged list made the model file the ruled-out cause's signals as readings of the confirmed cause."""
    card = _card("single", "price_promo")
    task = json.loads(build_prompt(card, SPEC)[1])
    confirmed = {b["id"] for briefs in task["confirmed_signals"].values() for b in briefs}
    ruled = {b["id"] for b in task["rule_out_signals"]}
    assert confirmed and ruled and not confirmed & ruled
    assert all(i.startswith(("price.", "price_promo.")) for i in confirmed)
    assert "Never put a rule_out_signals id" in task["where_things_go"]


def test_prompt_hands_over_the_exact_fraction_so_units_cannot_slip():
    card = _card("single", "payment_failure")
    row = json.loads(build_prompt(card, SPEC)[1])["headlines"][0]
    assert row["required_drop_measure"] == int(card.facts["change_percent"]) / 100


def test_a_signal_filed_under_the_wrong_cause_gets_actionable_feedback():
    card = _card("single", "price_promo")
    data = _good(card).model_dump()
    data["signals"].append({"id": "payment_failure.route_failure_rate", "status": "supports", "measures": {"ratio": 3.0}})
    errors = cardcheck.validate(card, LlmFacts.model_validate(data), SPEC)
    assert any("goes in 'ruled_out'" in e for e in errors), errors


# ---- rate limits and endpoint failures ---------------------------------------------------------------------------------

def test_retry_delay_honours_retry_after_and_is_capped():
    from rca.corpus.llm import retry_delay

    assert retry_delay(0, "7") == 7 and retry_delay(0, "0") == 1 and retry_delay(0, "9999") == 120
    assert [retry_delay(n, None) for n in range(5)] == [5, 10, 20, 40, 60]
    assert retry_delay(1, "soon") == 10


class _Response:
    def __init__(self, status, body=None, headers=None):
        self.status_code, self._body, self.headers = status, body or {}, headers or {}

    def json(self):
        return self._body

    def raise_for_status(self):
        import httpx

        if self.status_code >= 400:
            raise httpx.HTTPStatusError("boom", request=None, response=self)


def _client(monkeypatch, responses):
    sleeps = []
    monkeypatch.setattr("rca.corpus.llm.time.sleep", sleeps.append)
    queue = iter(responses)
    monkeypatch.setattr("rca.corpus.llm.httpx.post", lambda *a, **k: next(queue))
    return ChatClient("http://x/v1/chat/completions", "m", "sk-secret", min_interval=0, retries=3), sleeps


def test_a_429_is_retried_with_the_servers_wait_then_succeeds(monkeypatch):
    ok = _Response(200, {"choices": [{"message": {"content": "{}"}}]})
    client, sleeps = _client(monkeypatch, [_Response(429, headers={"Retry-After": "9"}), _Response(429), ok])
    assert client.complete("s", "u") == "{}"
    assert sleeps == [9.0, 10.0]


def test_persistent_429_raises_a_clear_error_without_the_key(monkeypatch):
    client, sleeps = _client(monkeypatch, [_Response(429)] * 4)
    with pytest.raises(RuntimeError) as error:
        client.complete("s", "u")
    assert "429" in str(error.value) and "rate limited" in str(error.value) and "sk-secret" not in str(error.value)
    assert len(sleeps) == 3


def test_the_run_survives_an_endpoint_error_and_stops_after_three_in_a_row(tmp_path):
    class Flaky(StubChat):
        def __init__(self, failing):
            super().__init__()
            self.failing = failing

        def complete(self, system, user, **kw):
            if len(self.calls) in self.failing:
                self.calls.append(user)
                raise RuntimeError("model endpoint returned HTTP 429 (rate limited)")
            return super().complete(system, user, **kw)

    log = []
    one_bad = generate_cards(SPEC, Flaky({1}), tmp_path / "a", limit=4, progress=log.append)
    assert [r.status for r in one_bad] == ["written", "error", "written", "written"]
    always = generate_cards(SPEC, Flaky(set(range(100))), tmp_path / "b", limit=10, progress=log.append)
    assert [r.status for r in always] == ["error"] * 3 and any("stopping" in line for line in log)
    assert not list((tmp_path / "b").glob("*.json"))
