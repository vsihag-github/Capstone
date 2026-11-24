"""Follow-up questions about a finished investigation (AGENT_DESIGN.md section 6). The verdict never changes here.

    question -> refusal rules (code, before any model call) -> followup_plan (model: answerable, or ONE lookup)
             -> the lookup (code: a zoom or one menu check, through the same executor and whitelist)
             -> followup_answer (model: claims with {placeholders} and evidence ids) -> validate_claim (code)

At most `LIMITS.followup_llm_calls` (3) model calls per question, repairs included, and one lookup (`followup_tool_calls` caps it
at 4; one is used). A question the evidence cannot answer gets an abstention with what would settle it. An answer whose claims do
not validate is never shown: the code abstains instead. State is kept across turns in `FollowupState` (and, with a store, in the
investigation's event log): the evidence, the report and the prior questions."""

from dataclasses import dataclass, field

from pydantic import Field

from rca.agent import brief, nodes
from rca.agent.digest import short_id
from rca.agent.graph import AgentResult, Executor
from rca.agent.plan_menu import Item, Menu
from rca.agent.prompts import AgentConfig
from rca.agent.store import InvestigationStore
from rca.agent.validator import Claim, render_claim, validate_claim
from rca.core.constants import LIMITS
from rca.core.spec import Spec
from rca.llm.gateway import BudgetExhausted, CallBudget, Gateway
from rca.llm.prompt import Part
from rca.safety import refusal
from rca.tools import Evidence

NO_ANSWER = "The recorded evidence does not answer this question."
LIMIT_REACHED = "This investigation has reached its limit of follow-up questions."
TOO_LONG = f"Please ask in at most {LIMITS.followup_max_chars} characters."
SETTLE = "A check that measures this directly would settle it."


class FollowPlanOut(nodes._Out):
    lookup: str | None = Field(default="", max_length=40)
    reason: str | None = Field(default="", max_length=400)


class FollowClaim(nodes._Out):
    text: str = Field(min_length=1, max_length=400)
    evidence_ids: list[str] = Field(default_factory=list, max_length=6)
    quote: str | None = Field(default=None, max_length=400)


class FollowAnswerOut(nodes._Out):
    abstain: bool = False
    claims: list[FollowClaim] = Field(default_factory=list, max_length=4)
    settle: str | None = Field(default="", max_length=400)


@dataclass
class FollowupState:
    """What a follow-up may read: the investigation's evidence, its report sentences and outcome, and the prior questions."""

    investigation_id: str
    outcome: str
    sentences: tuple[str, ...]
    ids: list[str]
    records: dict[str, Evidence]
    questions: list[str] = field(default_factory=list)

    @classmethod
    def of(cls, result: AgentResult) -> "FollowupState":
        investigation = result.evidence_ids[0].rsplit(":", 1)[0] if result.evidence_ids else "investigation"
        return cls(
            investigation,
            result.outcome,
            result.sentences,
            list(result.evidence_ids),
            dict(zip(result.evidence_ids, result.evidence, strict=True)),
        )


@dataclass(frozen=True)
class Answer:
    text: tuple[str, ...]
    refused: bool = False
    abstained: bool = False
    category: str = "allow"
    evidence_ids: tuple[str, ...] = ()
    llm_calls: int = 0
    tool_calls: int = 0
    events: tuple[dict, ...] = ()


def _head(state: FollowupState, question: str, cfg: AgentConfig) -> list[Part]:
    prior = "; ".join(state.questions[-3:])
    lines = [brief.evidence_line(state.records[i], i, cfg) for i in state.ids]
    return [
        Part(f"OUTCOME (code, final): {state.outcome}", mandatory=True),
        Part("REPORT:\n" + ("\n".join(f"- {s}" for s in state.sentences) or "- none"), priority=4),
        *brief.evidence_parts(lines),
        *([Part(f"EARLIER QUESTIONS: {prior}", priority=1)] if prior else []),
        Part("QUESTION (from the analyst):\n" + question, mandatory=True),
    ]


def _lookups(state: FollowupState, menu: Menu | None, done: set[str], limit: int = 8) -> list[Item]:
    items = [Item(f"zoom:{short_id(i)}", "zoom") for i in state.ids]
    if menu is not None:
        items += [i for i in menu.available(done, (), "all", limit) if i.tool != "search_docs"]
    return items


async def answer(
    question: str,
    state: FollowupState,
    gateway: Gateway,
    spec: Spec,
    cfg: AgentConfig,
    *,
    executor: Executor | None = None,
    menu: Menu | None = None,
    store: InvestigationStore | None = None,
) -> Answer:
    """One follow-up turn. `executor` and `menu` (from the investigation) allow one lookup check; without them only zooms."""
    if len(question) > LIMITS.followup_max_chars:
        return Answer((TOO_LONG,), abstained=True)
    decision = refusal.classify(question)
    if decision.refuse:
        return _keep(state, question, store, Answer((decision.message,), refused=True, category=decision.category.value))
    if len(state.questions) >= LIMITS.followup_per_incident:
        return Answer((LIMIT_REACHED,), abstained=True)
    caller = nodes.Caller(gateway, CallBudget(limit=LIMITS.followup_llm_calls), state.investigation_id, cfg)
    tools = 0
    try:
        done = set(executor.done) if executor else set()
        options = _lookups(state, menu, done)
        plan = await nodes.ask(
            caller,
            "followup_plan",
            [*_head(state, question, cfg), Part(brief.menu_lines(options), mandatory=True)],
            FollowPlanOut,
        )

        zoom = ""
        wanted = (plan.lookup or "").strip() if plan else ""
        chosen = next((o for o in options if o.id == wanted), None)
        if chosen is None and menu is not None and wanted not in done:  # any menu check, not only the ones shown
            chosen = menu.get(wanted)
        if chosen is not None and chosen.tool == "zoom":
            evidence_id = f"{state.investigation_id}:{wanted.split(':', 1)[1]}"
            zoom = f"ZOOM {wanted}:\n" + brief.wrap(state.records[evidence_id].model_dump_json()[:1500], wanted)
            tools = 1
        elif chosen is not None and executor is not None:
            new = executor.run(chosen)
            if new:
                state.ids.append(new)
                state.records[new] = executor.evidence[executor.ids.index(new)]
                tools = 1
        elif wanted:
            caller.event("followup_plan", "unknown_lookup", id=wanted[:40])
        parts = _head(state, question, cfg) + ([Part(zoom, priority=2)] if zoom else [])
        out = await nodes.ask(caller, "followup_answer", parts, FollowAnswerOut)
    except BudgetExhausted:
        out = None
    reply = _checked(out, state, spec)
    reply = Answer(
        reply.text, False, reply.abstained, "allow", reply.evidence_ids, caller.budget.used, tools, tuple(caller.events)
    )
    return _keep(state, question, store, reply)


def _checked(out: FollowAnswerOut | None, state: FollowupState, spec: Spec) -> Answer:
    if out is None:
        return Answer((NO_ANSWER, SETTLE), abstained=True)
    if out.abstain or not out.claims:
        settle = nodes.clean_uncertainty(out.settle) or SETTLE
        return Answer((NO_ANSWER, settle), abstained=True)
    claims = [
        Claim(
            id=f"F{i}",
            text=c.text,
            evidence_ids=[e if ":" in e else f"{state.investigation_id}:{e.strip()}" for e in c.evidence_ids],
            quote=c.quote or None,
        )
        for i, c in enumerate(out.claims, start=1)
    ]
    if any(validate_claim(c, state.records, spec) for c in claims):
        return Answer((NO_ANSWER, SETTLE), abstained=True)
    cited = tuple(dict.fromkeys(e for c in claims for e in c.evidence_ids))
    return Answer(tuple(render_claim(c, state.records) for c in claims), evidence_ids=cited)


def _keep(state: FollowupState, question: str, store: InvestigationStore | None, reply: Answer) -> Answer:
    state.questions.append(question)
    if store is not None:
        store.event(
            state.investigation_id,
            "followup",
            {
                "question": question,
                "refused": reply.refused,
                "abstained": reply.abstained,
                "evidence_ids": list(reply.evidence_ids),
            },
        )
    return reply
