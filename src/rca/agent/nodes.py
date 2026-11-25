"""The model nodes (planner, labeler, critic, reporter) and the code that checks what they return.

Each node is stateless: it gets a brief written by code (`rca.agent.brief`), asks for one JSON object through the gateway's guided
JSON (`Gateway.chat_guided`), validates it with `rca.safety.jsonfix` against a pydantic model, and on failure spends exactly one
repair (a re-ask that names the error). A second failure returns None and the caller uses its code fallback. A step is one model
call: the shared `CallBudget` counts every call, repairs included; `BudgetExhausted` is never caught here, so the loop ends
`incomplete`.

What a node may change: the planner picks menu ids; the labeler proposes text labels that code accepts only through `text_gate`;
the critic may ask for one more check of one cause; the reporter writes sentences with `{placeholders}`. None of them sets a
level, a share or the outcome: `rca.agent.verdict.decide` and `rca.agent.attribution.attribute` do."""

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from rca.agent import brief
from rca.agent.digest import format_number, short_id
from rca.agent.prompts import PURPOSE, AgentConfig
from rca.agent.validator import Claim, Report, validate_report
from rca.agent.verdict import SUPPORTS, Verdict
from rca.core.spec import Spec
from rca.llm.gateway import BudgetExhausted, CallBudget, Gateway, ModelUnavailable
from rca.llm.prompt import Part
from rca.safety import jsonfix, pii
from rca.safety.untrusted import quarantine, wrap
from rca.tools import Evidence, Status

STAGE_KEY = {  # a cause's home stage -> the funnel number that says whether it fell (positive = fell, percent)
    "click": "click_share_change_pct",
    "add_to_cart": "cart_per_click_change_pct",
    "checkout_start": "checkout_start_change_pct",
    "checkout_completion": "checkout_completion_change_pct",
}


# --------------------------------------------------------------------------------------------------------- output schemas
class _Out(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)


class PlanOut(_Out):
    next: list[str] = Field(default_factory=list, max_length=6)
    query: str | None = Field(default="", max_length=200)
    stop: bool = False
    reason: str | None = Field(default="", max_length=400)


class LabelItem(_Out):
    snippet: str = Field(max_length=12)
    label: Literal["supports", "contradicts", "neutral"]
    quote: str | None = Field(default="", max_length=400)


class LabelOut(_Out):
    labels: list[LabelItem] = Field(default_factory=list, max_length=10)


class CriticOut(_Out):
    decision: Literal["confirm", "suspect"]
    cause: str | None = Field(default=None, max_length=40)
    reason: str | None = Field(default="", max_length=400)


class ClaimOut(_Out):
    text: str = Field(min_length=1, max_length=400)
    evidence_ids: list[str] = Field(default_factory=list, max_length=6)
    signal: str | None = Field(default=None, max_length=60)
    quote: str | None = Field(default=None, max_length=400)


class ReportOut(_Out):
    claims: list[ClaimOut] = Field(default_factory=list, max_length=10)
    uncertainty: str | None = Field(default="", max_length=600)


# ------------------------------------------------------------------------------------------------------------ one call
@dataclass
class Caller:
    """What every node call needs: the gateway, the shared budget, the investigation id, the config and the trace."""

    gateway: Gateway
    budget: CallBudget
    investigation_id: str
    cfg: AgentConfig
    events: list[dict] = field(default_factory=list)
    prompt_tokens: int = 0
    completion_tokens: int = 0

    def event(self, node: str, kind: str, **more) -> None:
        self.events.append({"node": node, "event": kind, **more})

    @property
    def left(self) -> int:
        return self.budget.limit - self.budget.used


async def ask[T: BaseModel](
    caller: Caller, node: str, parts: list[Part], schema: type[T], system: str | None = None
) -> T | None:
    """One guided-JSON node call with jsonfix validation and at most one repair; None when both attempts fail. `system`
    replaces the node's system text (v2 nodes that reuse a v1 node's budgets and purpose)."""
    cfg = caller.cfg
    system = system or cfg.system(node)
    try:
        parts = brief.fit(parts, cfg, node, system)
    except ValueError:
        caller.event(node, "prompt_over_budget")
        return None
    error = ""
    for attempt in (1, 2):
        if attempt == 2:
            if caller.left < 1:
                caller.event(node, "no_budget_for_repair")
                return None
            parts = [*parts, Part(cfg.prompts["repair"].format(error=error[:200]), mandatory=True)]
        try:
            reply = await caller.gateway.chat_guided(
                system,
                parts,
                PURPOSE[node],
                caller.investigation_id,
                caller.budget,
                attempt=attempt,
                max_tokens=cfg.max_tokens[node],
            )
        except BudgetExhausted:
            raise
        except ModelUnavailable as problem:
            caller.event(node, "model_unavailable", reason=str(problem)[:120])
            return None
        caller.prompt_tokens += reply.prompt_tokens or 0
        caller.completion_tokens += reply.completion_tokens or 0
        if reply.finish_reason == "length":
            error = "the answer was cut off; answer shorter"
        else:
            value, parsed, error = jsonfix.validate(reply.text, schema)
            if value is not None:
                caller.event(node, "ok", attempt=attempt, repaired=parsed.repaired)
                return value
        caller.event(node, "invalid_output", attempt=attempt, error=error[:160])
    return None


# ------------------------------------------------------------------------------------------------------------- planner
async def plan(caller: Caller, head: list[Part], lines: Sequence[brief.Line], hints: str, zoom: str, menu: str) -> PlanOut | None:
    parts = [*head, *brief.evidence_parts(lines)]
    if hints:
        parts.append(Part(hints, priority=brief.HINT_PRIORITY))
    if zoom:
        parts.append(Part(zoom, priority=brief.ZOOM_PRIORITY))
    parts.append(Part(menu, mandatory=True))
    return await ask(caller, "planner", parts, PlanOut)


# ------------------------------------------------------------------------------------------------------- text and gate
@dataclass(frozen=True)
class Snippet:
    key: str  # S1, S2 ... in the tool's order
    artifact: str  # the artifact id the tool returned
    kind: str
    text: str  # quarantined: what the model saw, and what a quote must be found in
    eligible: bool  # the tool's support_eligible: dated within the text window of the onset


@dataclass(frozen=True)
class TextFinding:
    cause: str
    evidence_id: str
    artifact: str
    quote: str


def snippets_of(evidence: Evidence, limit: int) -> list[Snippet]:
    raw = evidence.data.get("snippets") or [] if evidence.status is Status.OK else []
    return [
        Snippet(
            f"S{i}",
            str(s.get("id", "")),
            str(s.get("kind", "text")),
            quarantine(str(s.get("text", ""))).text,
            bool(s.get("support_eligible")),
        )
        for i, s in enumerate(raw[:limit], start=1)
    ]


def _verbatim(quote: str | None, text: str) -> bool:
    wanted = " ".join((quote or "").split())
    return bool(wanted) and len(wanted) >= 8 and wanted in " ".join(text.split())


def gate(spec: Spec, cfg: AgentConfig, cause: str, evidence: Sequence[Evidence], verdict: Verdict) -> tuple[bool, str]:
    """UC2 safeguards 1 and 4: a text finding counts only if code saw the cause's home stage fall (traffic mix: only if the
    mix-versus-rate signal supports it). Pure code over tool numbers."""
    if cause == "traffic_mix":
        ok = any(lab.signal == "mix.mix_effect_share" and lab.label == SUPPORTS for lab in verdict.labels)
        return ok, "mix-versus-rate supports a mix effect" if ok else "no mix-versus-rate support"
    keys = [STAGE_KEY[s] for s in spec.causes.cause[cause].home_stages if s in STAGE_KEY]
    for item in evidence:
        if item.tool != "funnel_compare" or item.status is not Status.OK:
            continue
        for key in keys:
            value = item.numbers.get(key)
            if value is not None and value >= cfg.stage_gate_min_drop_pct:
                return True, f"{key} fell {format_number(value)}%"
    return False, "the cause's home stage did not fall"


async def label(caller: Caller, spec: Spec, cause: str, evidence_id: str, evidence: Evidence) -> list[TextFinding]:
    """Label the snippets of one text search against one cause; with agreement on, twice with the order reversed. Code keeps a
    `supports` only when both calls agree, the quote is verbatim in the (quarantined) snippet and the snippet is dated in
    window."""
    cfg = caller.cfg
    snippets = snippets_of(evidence, cfg.labeler_snippets)
    if not snippets:
        return []
    orders = [snippets, list(reversed(snippets))] if cfg.labeler_agreement and len(snippets) > 1 else [snippets]
    if cfg.labeler_agreement and len(snippets) == 1:
        orders = [snippets, snippets]
    orders = orders[: max(1, cfg.labeler_calls)]
    votes: list[dict[str, LabelItem]] = []
    for order in orders:
        head = f"CAUSE {cause}: {spec.causes.cause[cause].mechanism}\nSNIPPETS:"
        body = "\n".join(f"{s.key} ({s.kind}):\n{wrap(s.text, s.key, quarantine_first=False)}" for s in order)
        out = await ask(caller, "labeler", [Part(head, mandatory=True), Part(body, priority=brief.EVIDENCE_PRIORITY)], LabelOut)
        if out is None:
            return []
        votes.append({item.snippet: item for item in out.labels})
    found = []
    for s in snippets:
        mine = [v.get(s.key) for v in votes]
        if not all(m is not None and m.label == SUPPORTS and _verbatim(m.quote, s.text) for m in mine):
            continue
        if not s.eligible:
            caller.event("labeler", "finding_out_of_window", snippet=s.key)
            continue
        found.append(TextFinding(cause, evidence_id, s.artifact, " ".join((mine[0].quote or "").split())))
    caller.event("labeler", "findings", cause=cause, accepted=len(found), calls=len(votes))
    return found


# -------------------------------------------------------------------------------------------------------------- critic
async def critic(caller: Caller, spec: Spec, head: list[Part], verdict: Verdict) -> str | None:
    """A cause to check once more, or None (confirm, invalid output, or a cause that is unknown or already established)."""
    out = await ask(caller, "critic", head, CriticOut)
    if out is None or out.decision == "confirm":
        return None
    if out.cause not in spec.causes.cause or out.cause in verdict.established:
        caller.event("critic", "suspect_ignored", cause=str(out.cause)[:40])
        return None
    return out.cause


# ------------------------------------------------------------------------------------------------------------ reporter
def reporter_brief(
    facts: str,
    verdict: Verdict,
    shares: dict[str, float | None],
    ids: Sequence[str],
    evidence: dict[str, Evidence],
    cfg: AgentConfig,
) -> list[Part]:
    named = [c for c in verdict.causes if c.cause in verdict.established]
    decided = "; ".join(
        f"{c.cause} ({c.level}"
        + (f", explained share {format_number(round(shares[c.cause] * 100))}%" if shares.get(c.cause) is not None else "")
        + ")"
        for c in named
    )
    signal_rows, used = [], []
    for lab in verdict.labels:
        if lab.evidence_index is None or lab.label not in ("supports", "contradicts"):
            continue
        if named and lab.cause not in verdict.established and lab.label != "contradicts":
            continue
        evidence_id = ids[lab.evidence_index]
        signal_rows.append(f"- {short_id(evidence_id)} {lab.signal} {lab.label}")
        used.append(evidence_id)
    head = [
        Part(facts, mandatory=True),
        Part(
            f"DECIDED BY CODE: outcome {verdict.outcome}" + (f"; causes {decided}" if decided else "; no cause is named"),
            mandatory=True,
        ),
        Part("SIGNALS (evidence id, signal, label):\n" + ("\n".join(signal_rows[:24]) or "- none"), mandatory=True),
    ]
    lines = [brief.evidence_line(evidence[i], i, cfg) for i in dict.fromkeys(used)]
    return [*head, *brief.evidence_parts(lines)]


def to_claims(out: ReportOut, investigation_id: str) -> list[Claim]:
    def full(evidence_id: str) -> str:
        return evidence_id if ":" in evidence_id else f"{investigation_id}:{evidence_id.strip()}"

    return [
        Claim(id=f"C{i}", text=c.text, evidence_ids=[full(e) for e in c.evidence_ids], quote=c.quote or None, signal=c.signal)
        for i, c in enumerate(out.claims, start=1)
    ]


def clean_uncertainty(text: str | None) -> str:
    """The model's uncertainty sentence, or empty when it types a number or anything personal (code text is used then)."""
    text = " ".join((text or "").split())
    if not text or any(ch.isdigit() for ch in text) or pii.find(text):
        return ""
    return text


async def report(
    caller: Caller, spec: Spec, template: Report, parts: list[Part], evidence: dict[str, Evidence]
) -> tuple[Report | None, list[str]]:
    """The model's report (claims and uncertainty only; outcome and causes are the template's, i.e. code's), validated by
    `validate_report`; one repair with the defects; (None, defects) when it still fails, and the caller shows the template."""
    defects: list[str] = []
    for attempt in (1, 2):
        if attempt == 2:
            if caller.left < 1:
                break
            parts = [*parts, Part("The claims failed the citation check: " + "; ".join(defects)[:400], mandatory=True)]
        out = await ask(caller, "reporter", parts, ReportOut)
        if out is None:
            return None, ["reporter output invalid"]
        try:
            claims = to_claims(out, caller.investigation_id)[: caller.cfg.reporter_max_claims]
        except ValidationError:
            claims = []
        uncertainty = clean_uncertainty(out.uncertainty) or template.uncertainty
        checked = Report(
            investigation_id=template.investigation_id,
            outcome=template.outcome,
            causes=template.causes,
            claims=claims,
            uncertainty=uncertainty,
        )
        found = validate_report(checked, evidence, spec)
        defects = [f"{d.code}({d.claim_id}): {d.detail}"[:120] for d in found] or ([] if claims else ["no claim"])
        if not defects:
            caller.event("reporter", "validated", attempt=attempt, claims=len(claims))
            return checked, []
        caller.event("reporter", "defects", attempt=attempt, defects=len(defects))
    return None, defects
