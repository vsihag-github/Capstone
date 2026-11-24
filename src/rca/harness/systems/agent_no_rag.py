"""Agent without retrieval through the harness (id `agent-no-rag`): the full agent with document search switched off.

The only differences from `agent` (a test checks them): `search_docs` is off the tool whitelist and off the menu, and no document
hints go into the brief (`rca.agent.prompts.without_rag`). Everything else (config, prompts, budgets, verdict) is the same.
"""

from rca.harness.systems.agent import run_with


def run_item(request: dict):
    return run_with(request, rag=False)


run_item.needs_world = True  # type: ignore[attr-defined]
