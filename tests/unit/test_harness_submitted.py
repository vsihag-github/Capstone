"""The `submitted` system wrapper (this line's investigator through the harness), offline with the scripted fake model."""

import asyncio
import json
import sys
from datetime import UTC, timedelta
from pathlib import Path

import pytest

from doubles.fake_llm import FakeLLM
from rca.core.clock import FakeClock
from rca.core.config import Settings
from rca.detector.service import IncidentService
from rca.harness.run import load_system
from rca.harness.schema import SystemOutput
from rca.harness.systems import submitted
from rca.harness.worlds import REQUEST_KEYS, WorldHandle, incident_context
from rca.llm.client import ModelClient
from rca.llm.gateway import CallLog, Gateway
from rca.obs import Tracer, set_tracer

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from fast_alarm import FAULT_AT, SPEC  # noqa: E402
from fast_alarm import run as alarm_run  # noqa: E402

ABSTAIN = {"abstain": True, "candidates": [], "uncertainty": "No cause-backed signals in this synthetic KPI-only fixture"}
PRICE = {"abstain": False, "candidates": [{"cause": "price_promo", "confidence": "low",
         "supports": ["price.change_in_log", "price.cart_per_click_drop"], "contradicts": ["price_promo.promo_code_errors"],
         "rationale": "A published price change overlaps the simulated cart shortfall; causation unverified"}],
         "uncertainty": "A temporal match is not a confirmed cause"}


def request(folder: Path, *, cause_backed: bool) -> dict:
    alarm = alarm_run(folder, cause_backed=cause_backed)
    clock = FakeClock(FAULT_AT.replace(tzinfo=UTC) + timedelta(minutes=21))
    service = IncidentService.open(folder, clock, SPEC)
    service.loop.tick()
    incident = service.store.get(int(alarm["incident_id"]))
    context = incident_context(incident, service.store.alarms(incident["id"]))
    world = WorldHandle(folder, SPEC, clock.now(), excluded=service.manager.excluded)
    service.telemetry.close()
    out = {"item_id": "GD-01", "split": "dev", "world": world, "context": context}
    assert tuple(out) == REQUEST_KEYS
    return out


def factory(fake: FakeLLM):
    settings = Settings(llm_api_key="offline-placeholder", llm_base_url="https://example.invalid/v1")
    return lambda path: Gateway(settings, client=ModelClient(settings, transport=fake.transport()), log=CallLog(path),
                                sleep=lambda _: asyncio.sleep(0))


def test_the_system_is_registered_and_takes_a_world():
    assert load_system("submitted") is submitted.run_item and submitted.run_item.needs_world


def test_an_abstention_is_inconclusive_with_its_costs_and_one_ended_trace(tmp_path):
    class Root:
        def __init__(self, **fields):
            self.fields, self.children, self.ended = fields, [], False

        def start_observation(self, **fields):
            self.children.append(Root(**fields))
            return self.children[-1]

        def create_event(self, **fields):
            self.children.append(Root(**fields))

        def update(self, **_):
            return None

        def end(self):
            self.ended = True

    fake, client, ask = FakeLLM(json.dumps(ABSTAIN)), Root(), request(tmp_path, cause_backed=False)
    set_tracer(Tracer(client))
    try:
        row = asyncio.run(submitted.run_with(ask, make=factory(fake)))
    finally:
        set_tracer(None)
    out = SystemOutput.model_validate({**row, "item_id": "GD-01", "system": "submitted"})
    assert out.outcome == "inconclusive" and out.ranked == [] and out.tool_calls == 10 and out.steps == 1
    assert (out.prompt_tokens, out.completion_tokens) == (10, 5) and out.trace["state"] == "awaiting_human_review"
    assert all(request["max_tokens"] <= 1024 for request in fake.requests) and out.steps <= 10
    roots = [root for root in client.children if root.fields["name"] == "investigation"]
    assert len(roots) == 1 and roots[0].ended


@pytest.mark.parametrize(("mapping", "outcome"), [("hypothesis", "cause_list"), ("strict", "inconclusive")])
def test_a_validated_ranking_is_mapped_as_pre_registered(tmp_path, mapping, outcome):
    row = asyncio.run(submitted.run_with(request(tmp_path, cause_backed=True), make=factory(FakeLLM(json.dumps(PRICE))),
                                         mapping=mapping))
    out = SystemOutput.model_validate({**row, "item_id": "GD-01", "system": "submitted"})
    assert out.trace["state"] == "report_ready" and out.outcome == outcome
    if outcome == "cause_list":
        assert [(c.cause, c.confidence) for c in out.ranked] == [("price_promo", "Low")] and out.confidence == "Low"


def test_no_incident_means_no_investigation():
    row = asyncio.run(submitted.run_with({"item_id": "GD-02", "split": "dev", "world": None, "context": None}))
    assert row["outcome"] == "inconclusive" and row["completed"] is False


def test_an_unknown_mapping_is_refused(tmp_path, monkeypatch):
    monkeypatch.setenv(submitted.MAPPING_ENV, "lenient")
    with pytest.raises(ValueError):
        asyncio.run(submitted.run_with({"item_id": "x", "split": "dev", "world": object(), "context": object()}))
