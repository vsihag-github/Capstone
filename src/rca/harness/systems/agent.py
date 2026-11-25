"""Full agent through the harness (id `agent`): `rca.agent.graph.investigate` on a gold world, with document search on.

The request holds only ``item_id, split, world, context`` (see `rca.harness.worlds`). The adapter opens the tool context, builds
the gateway (call log in ``<data>/investigator.db``, response cache in ``<data>/llm_cache.db``; a held-out run writes cache
entries that can never be deleted or changed), runs one investigation and returns the harness `SystemOutput` shape:

* ``outcome`` and ``ranked`` exactly as the rule-based adapter maps them (`rca.harness.systems.rules.to_output`): the verdict
  engine's outcome and established causes with level and attribution share. The model never sets them;
* ``steps`` is the number of model calls (a step is one call, at most 10), ``tool_calls`` at most 20;
* an investigation whose model budget ran out is ``completed: false, cap_hit: true`` with outcome ``inconclusive`` and no ranked
  cause: no guess is scored;
* ``cited_artifacts``: the artifact ids of the text findings code accepted (a text-decisive item needs its artifact here).

`agent_no_rag.py` is the same with document search off. Configuration: `rca.agent.prompts.load_config` (``RCA_AGENT_CONFIG`` names
a JSON file); cache mode: ``RCA_LLM_CACHE_MODE`` (readwrite, replay or off)."""

import os
from pathlib import Path

from rca.agent import brief, graph
from rca.agent.digest import short_id
from rca.agent.prompts import CONFIG_ENV, AgentConfig, load_config
from rca.core.config import Settings
from rca.harness.gold import LABEL_OUTCOMES
from rca.llm.cache import ResponseCache
from rca.llm.gateway import CallLog, Gateway
from rca.safety import secrets

CORPUS = Path(__file__).resolve().parents[4] / "corpus"
CACHE_MODE_ENV = "RCA_LLM_CACHE_MODE"


def make_gateway(split: str, settings: Settings | None = None, environ: dict[str, str] | None = None) -> Gateway:
    settings = settings or Settings.from_env()
    env = os.environ if environ is None else environ
    mode = env.get(CACHE_MODE_ENV, "readwrite")
    if mode not in ("readwrite", "replay", "off"):
        raise ValueError(f"{CACHE_MODE_ENV} must be readwrite, replay or off")
    cache = ResponseCache(settings.data_dir / "llm_cache.db", mode=mode, held_out=split == "heldout") if mode != "off" else None
    return Gateway(settings, log=CallLog(settings.data_dir / "investigator.db"), cache=cache)


SHOWN = AgentConfig(evidence_text_chars=700)  # per evidence line kept in the trace


def investigation_id(system: str, request: dict) -> str:
    return f"{system}:{request.get('split', 'dev')}:{request['item_id']}"


def to_output(result: graph.AgentResult) -> dict:
    cap_hit = result.incomplete or any(e.get("event") == "tool_cap" for e in result.events)
    trace = secrets.redact_mapping(
        {
            "tools_called": [e.tool for e in result.evidence],
            "verdict_outcome": result.outcome,
            "reason": result.reason,
            "report_source": result.report_source,
            "events": list(result.events),
            "notes": list(result.verdict.notes) if result.verdict else [],
            "evidence": [  # what the tools returned, as the model saw it: the human review and the judge read this
                {"id": short_id(evidence_id), "text": brief.evidence_line(item, evidence_id, SHOWN).text}
                for item, evidence_id in zip(result.evidence, result.evidence_ids, strict=False)
            ],
        }
    )
    trace["config_hash"] = result.config_hash  # a hash of public config, not a secret (the scrubber masks long hex strings)
    common = {
        "steps": result.llm_calls,
        "tool_calls": result.tool_calls,
        "prompt_tokens": result.prompt_tokens,
        "completion_tokens": result.completion_tokens,
        "cap_hit": cap_hit,
        "trace": trace,
        "cited_artifacts": list(result.cited_artifacts),
    }
    if result.incomplete or result.verdict is None:
        return {"outcome": "inconclusive", "ranked": [], "confidence": None, "completed": False, **common}
    outcome = LABEL_OUTCOMES.get(result.outcome, "cause_list")
    shares = result.attribution.shares if result.attribution else {}
    levels = {cause: level for cause, level, _ in result.ranked}
    ranked = []
    if outcome == "cause_list":
        ranked = [{"cause": c, "share": shares.get(c), "confidence": levels[c]} for c in result.verdict.established]
    return {
        "outcome": outcome,
        "ranked": ranked,
        "confidence": ranked[0]["confidence"] if ranked else None,
        "report": "\n".join(result.sentences) or None,
        **common,
    }


async def run_with(
    request: dict, *, rag: bool, gateway: Gateway | None = None, config: AgentConfig | None = None, system: str | None = None
) -> dict:
    system = system or (graph.SYSTEM if rag else graph.SYSTEM_NO_RAG)
    context = request.get("context")
    if context is None:  # the detector never raised an incident: no investigation would have been queued
        return {"outcome": "inconclusive", "completed": False, "error": "the detector raised no incident for this world"}
    if request.get("split") == "heldout" and config is None and not os.environ.get(CONFIG_ENV):
        raise ValueError(f"a held-out agent run needs {CONFIG_ENV} naming the frozen dev-final-v1 file (the --config file)")
    gateway = gateway or make_gateway(request.get("split", "dev"))
    cfg = config or load_config()
    if (system == SYSTEM_V2) != (cfg.version == V2_VERSION):
        raise ValueError(f"system {system} needs a config of its own version (got {cfg.version}): agent-v2 runs only a v2 file")
    tool_context = request["world"].tool_context(context)
    try:
        result = await graph.investigate(tool_context, CORPUS, gateway, investigation_id(system, request), cfg=cfg, rag=rag)
    finally:
        tool_context.telemetry.close()
    return to_output(result)


def run_item(request: dict):
    return run_with(request, rag=True)


run_item.needs_world = True  # type: ignore[attr-defined]
run_item.needs_corpus = True  # type: ignore[attr-defined]  # the Full agent must have the document index (else it is not the Full agent)

SYSTEM_V2, V2_VERSION = "agent-v2", "agent-v2"


def run_item_v2(request: dict):
    """The v2 agent (id `agent-v2`, AGENT_V2_PROTOCOL.md): the same graph with a v2 config file (version agent-v2). Its own
    investigation ids (so its cache entries and seeds never mix with v1's) and its own config tag, `dev-final-v2`."""
    return run_with(request, rag=True, system=SYSTEM_V2)


run_item_v2.needs_world = True  # type: ignore[attr-defined]
run_item_v2.needs_corpus = True  # type: ignore[attr-defined]
