"""The v2 text step (`text_mode = "candidates"`, AGENT_V2_PROTOCOL.md): read text for the challengers, not only the leader.

Why (AGENT_DIAGNOSIS.md): in v1 the labeler reads text for the FIRST cause of the top 3 whose home stage fell, then stops. When
the leader is wrong, the true cause's text is never read, so a text finding can only confirm the leader, never promote a
challenger; and the planner's own words (`text:custom`) never reach a label. v2:

1. Candidates: up to `text_candidates` causes, in the verdict's rank order, that pass the same code gate (`nodes.gate`: the
   cause's home stage fell, or mix-versus-rate supports a traffic-mix effect), plus the critic's suspect when it passes the gate.
2. One search per candidate (`text:<cause>`, code-written words from `cfg.text_queries`), plus the planner's `text:custom` if it
   ran. Snippets are pooled round-robin across the searches, deduplicated by artifact id, at most `labeler_snippets`.
3. One labeler pair (two calls, the snippet order reversed): for each snippet the model names the ONE candidate cause whose
   mechanism it reports, or "none", with a verbatim quote.
4. Code keeps a finding only when both calls name the same cause, the cause is a gated candidate, the quote is verbatim in the
   (quarantined) snippet in both calls, and the snippet is dated within the text window of the onset. A finding is the text
   signal `text.<cause>` = supports, exactly as in v1; the verdict engine still decides every level (text alone is capped at
   Medium, a text signal never contradicts).

The model still sets no level, share or outcome. Every model call goes through the shared `CallBudget` (at most 10)."""

from collections.abc import Sequence
from typing import TYPE_CHECKING

from pydantic import Field

from rca.agent import brief, nodes
from rca.agent.nodes import Snippet, TextFinding, _Out, _verbatim, ask, gate, snippets_of
from rca.llm.prompt import Part
from rca.safety.untrusted import UNTRUSTED_PREAMBLE, wrap

if TYPE_CHECKING:
    from rca.agent.graph import State

NONE = "none"

LABELER_MULTI = (
    "You read short published texts (tickets, logs, release notes, ops notes) about an online shop and decide, for each "
    "snippet, which ONE cause from CAUSES it reports as actually happening, by that cause's mechanism. Answer 'none' for "
    "vague complaints, routine notes, a customer guessing at a cause, a change that was planned or rolled back, another part "
    "of the shop, or anything that fits no listed cause. For a cause, copy the exact words that show it into 'quote' (at "
    "most 25 words, copied character for character); for none leave it empty. " + UNTRUSTED_PREAMBLE + " Answer with one "
    "JSON object and nothing else.\n"
    '{"labels": [{"snippet": "S1", "cause": "none", "quote": ""}]}'
)
PLANNER_V2 = (
    "You choose the next checks of an investigation into a drop in an online shop's conversion. Code ran every "
    "tool, computed every number and decides causes and confidence levels; you never do. Pick at most {per_step} ids from "
    "MENU that could confirm or rule out the top causes in CAUSES, or stop when no menu item can change the table. Never pick "
    "a check that already ran. To search tickets, logs and notes in your own words, pick text:custom and put two to four "
    "plain words in 'query' (letters only), for example the symptom a customer or an engineer would write. "
    + UNTRUSTED_PREAMBLE
    + " Answer with one JSON object and nothing else.\n"
    '{{"next": ["menu id"], "query": "", "stop": false, "reason": "one short sentence"}}'
)
QUERIES_V2 = {  # two words each: the tool keeps a snippet holding at least half the query's words, unstemmed (diagnosis 1.3)
    "ranking": "search results",
    "inventory": "stock unavailable",
    "traffic_mix": "campaign traffic",
    "price_promo": "price promo",
    "latency": "search slow",
    "delivery_fee": "delivery shipping",
    "payment_failure": "payment declined",
}
CUSTOM_LINE = "- text:custom: search_evidence_text in your own words (put them in 'query')"


class MultiItem(_Out):
    snippet: str = Field(max_length=12)
    cause: str = Field(max_length=40)
    quote: str | None = Field(default="", max_length=400)


class MultiOut(_Out):
    labels: list[MultiItem] = Field(default_factory=list, max_length=12)


def v2_overrides() -> dict:
    """The v2 keys of an agent config file (the dev-tuned values are written over these by the tuning session)."""
    return {
        "version": "agent-v2",
        "text_mode": "candidates",
        "text_candidates": 3,
        "critic_first": True,
        "custom_query": True,
        "lenient_ids": True,
        "labeler_snippets": 6,
        "reserve_calls": 4,
        "text_queries": dict(QUERIES_V2),
        "prompts": {"planner": PLANNER_V2},
        "prompts_v2": {"labeler_multi": LABELER_MULTI},
    }


def candidates(state: "State", suspect: str | None) -> list[str]:
    """Gated causes in rank order (at most `text_candidates`), then the critic's suspect if it is gated and not already in."""
    cfg, verdict = state.cfg, state.score()
    out: list[str] = []
    for cause in [c.cause for c in verdict.causes]:
        if len(out) >= cfg.text_candidates:
            break
        ok, why = gate(state.ctx.spec, cfg, cause, state.run.evidence, verdict)
        if ok:
            out.append(cause)
        else:
            state.caller.event("labeler", "gate_closed", cause=cause, reason=why)
    if suspect and suspect not in out and gate(state.ctx.spec, cfg, suspect, state.run.evidence, verdict)[0]:
        out.append(suspect)
    return out


def pool(state: "State", keys: Sequence[str]) -> list[tuple[Snippet, str]]:
    """Snippets of the searches `keys` (that ran), round-robin, deduplicated by artifact id, renumbered S1.., capped."""
    run, limit = state.run, state.cfg.labeler_snippets
    lists = [(run.by_item[k], snippets_of(run.evidence[run.ids.index(run.by_item[k])], limit)) for k in keys if k in run.by_item]
    seen: set[str] = set()
    out: list[tuple[Snippet, str]] = []
    for rank in range(limit):
        for evidence_id, found in lists:
            if rank < len(found) and found[rank].artifact not in seen and len(out) < limit:
                seen.add(found[rank].artifact)
                s = found[rank]
                out.append((Snippet(f"S{len(out) + 1}", s.artifact, s.kind, s.text, s.eligible), evidence_id))
    return out


async def label_multi(caller: nodes.Caller, spec, causes: Sequence[str], pooled: list[tuple[Snippet, str]]) -> list[TextFinding]:
    """Two agreeing calls (order reversed) name one candidate cause per snippet; code keeps what passes every check."""
    if not pooled or not causes:
        return []
    system = caller.cfg.prompts_v2["labeler_multi"]
    head = "CAUSES:\n" + "\n".join(f"- {c}: {spec.causes.cause[c].mechanism}" for c in causes) + f"\n- {NONE}\nSNIPPETS:"
    snippets = [s for s, _ in pooled]
    votes: list[dict[str, MultiItem]] = []
    for order in (snippets, list(reversed(snippets))):
        body = "\n".join(f"{s.key} ({s.kind}):\n{wrap(s.text, s.key, quarantine_first=False)}" for s in order)
        parts = [Part(head, mandatory=True), Part(body, priority=brief.EVIDENCE_PRIORITY)]
        out = await ask(caller, "labeler", parts, MultiOut, system=system)
        if out is None:
            return []
        votes.append({item.snippet: item for item in out.labels})
    found: list[TextFinding] = []
    for s, evidence_id in pooled:
        mine = [v.get(s.key) for v in votes]
        if not all(m is not None for m in mine):
            continue
        named = {m.cause for m in mine}  # type: ignore[union-attr]
        if len(named) != 1 or (cause := named.pop()) not in causes:
            continue
        if not all(_verbatim(m.quote, s.text) for m in mine):  # type: ignore[union-attr]
            continue
        if not s.eligible:
            caller.event("labeler", "finding_out_of_window", snippet=s.key)
            continue
        found.append(TextFinding(cause, evidence_id, s.artifact, " ".join((mine[0].quote or "").split())))  # type: ignore[union-attr]
    caller.event("labeler", "findings_multi", causes=list(causes), accepted=len(found), snippets=len(pooled))
    return found


async def text_step(state: "State", suspect: str | None) -> None:
    """Searches for the candidates, then one labeler pair; needs three model calls left (two labels and the reporter)."""
    if state.caller.left < 3 or state.cfg.labeler_calls < 2:
        state.caller.event("labeler", "skipped", left=state.caller.left)
        return
    chosen = candidates(state, suspect)
    if not chosen:
        return
    keys = []
    for cause in chosen:
        key = f"text:{cause}"
        if key not in state.run.done:
            state.run.run(state.menu.items[key])
        keys.append(key)
    if "text:custom" in state.run.by_item:
        keys.append("text:custom")
    state.findings += await label_multi(state.caller, state.ctx.spec, chosen, pool(state, keys))
