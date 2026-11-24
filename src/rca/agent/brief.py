"""The code-written brief: what a stateless node sees, rebuilt from the investigation state for every call (no chat history).

A brief is a list of `Part`s for the gateway's pre-flight guard: the incident facts, the hypothesis table (code's levels and
scores), the remaining budget, the menu and the output format are mandatory; the evidence lines, the document hints and a zoom are
optional and are trimmed lowest priority first. `fit` cuts the parts to the node's own prompt budget, which is never more than the
guard allows (8,192 tokens minus the node's answer and the guard's margin), so a node prompt always fits the window.

Every piece of tool text (summaries, snippets, document titles, zooms) goes through `rca.safety.untrusted.wrap`, so it is
quarantined
and fenced; ids, statuses and numbers are written by code outside the fence.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from rca.agent.digest import digest, format_number, short_id
from rca.agent.plan_menu import Item
from rca.agent.prompts import AgentConfig
from rca.agent.verdict import Verdict
from rca.llm.guard import CONTEXT_TOKENS, MARGIN_TOKENS
from rca.llm.prompt import Part, fit_prompt
from rca.llm.tokens import count_tokens
from rca.safety.untrusted import quarantine, wrap
from rca.tools import Evidence, ToolContext

EVIDENCE_PRIORITY, HINT_PRIORITY, ZOOM_PRIORITY = 3, 2, 1


@dataclass(frozen=True)
class Line:
    """One evidence line for a prompt and what quarantine found in its text."""

    text: str
    flags: tuple[str, ...]


def tool_text(evidence: Evidence) -> str:
    """The free text a tool returned: its summary (or reason) and, for text search, its snippets."""
    said = evidence.summary or evidence.reason
    snippets = evidence.data.get("snippets") or []
    if snippets:
        said = " ".join(f"{s.get('kind', 'text')}: {s.get('text', '')}" for s in snippets[:2])
    return said


def evidence_line(evidence: Evidence, evidence_id: str, cfg: AgentConfig) -> Line:
    """`E3 tool status | name=value; ...` (code) then the tool's text, quarantined and wrapped as untrusted data."""
    bare = evidence.model_copy(update={"summary": "", "reason": "", "data": {}})
    head = digest(bare, evidence_id).text
    said = tool_text(evidence)
    if not said:
        return Line(head, ())
    checked = quarantine(said)
    cut = checked.text if len(checked.text) <= cfg.evidence_text_chars else checked.text[: cfg.evidence_text_chars - 1] + "…"
    return Line(f"{head}\n{wrap(cut, short_id(evidence_id), quarantine_first=False)}", checked.flags)


def facts(ctx: ToolContext, retest) -> str:
    inc = ctx.incident
    drop = "" if retest.relative_drop is None else f", re-test drop {format_number(round(retest.relative_drop * 100, 1))}%"
    when = (
        f" estimated onset {inc.onset:%H:%M}; trigger bucket {inc.trigger_bucket:%H:%M};"
        if inc.onset and inc.trigger_bucket
        else ""
    )
    slices = ", ".join(inc.slices) or "all"
    return f"INCIDENT as of {ctx.as_of:%Y-%m-%d %H:%M} UTC: slices {slices};{when} re-test {retest.status}{drop}."


def table(verdict: Verdict, limit: int = 7) -> str:
    """The hypothesis table: cause, level, score and the signals that decided it (code's, never the model's)."""
    rows = [f"CAUSES (code verdict: {verdict.outcome})"]
    for c in verdict.causes[:limit]:
        bits = [f"{c.cause} {c.level} score={c.score}"]
        if c.supporting:
            bits.append("supports " + ",".join(s.split(".", 1)[1] for s in c.supporting))
        if c.contradicting:
            bits.append("contradicts " + ",".join(s.split(".", 1)[1] for s in c.contradicting))
        if c.critical_unavailable:
            bits.append("missing critical " + ",".join(s.split(".", 1)[1] for s in c.critical_unavailable))
        rows.append("- " + "; ".join(bits))
    return "\n".join(rows)


def budget_line(model_left: int, tools_left: int) -> str:
    return f"BUDGET: {model_left} model calls and {tools_left} tool calls left."


def menu_lines(items: Sequence[Item]) -> str:
    if not items:
        return "MENU: nothing left to check; answer with stop true."
    rows = ["MENU (id: tool, causes it bears on)"]
    for item in items:
        mark = " critical" if item.critical else ""
        rows.append(f"- {item.id}: {item.tool}{mark} ({', '.join(item.causes) or 'any'})")
    rows.append("- zoom:E<n>: the full record behind an evidence line")
    return "\n".join(rows)


def hints_block(documents: Sequence[dict], limit: int) -> str:
    """Past documents as hints (dated titles only), never as evidence for this incident."""
    rows = [
        f"{doc.get('date', '')} {doc.get('type', '')}: {doc.get('title') or doc.get('id') or 'document'}"
        for doc in documents[:limit]
    ]
    if not rows:
        return ""
    return "HINTS from past documents (not evidence for this incident):\n" + wrap("\n".join(rows), "documents")


def evidence_parts(lines: Sequence[Line]) -> list[Part]:
    if not lines:
        return [Part("EVIDENCE: none yet.", mandatory=True)]
    return [Part("EVIDENCE (code ran each tool; E ids are code's):", mandatory=True)] + [
        Part(line.text, priority=EVIDENCE_PRIORITY + (len(lines) - i) / 1000) for i, line in enumerate(lines)
    ]  # later lines are trimmed first


def prompt_room(cfg: AgentConfig, node: str, system: str) -> int:
    """The exact user-text budget of a node: its configured prompt budget, never more than the guard's window allows."""
    window = CONTEXT_TOKENS - MARGIN_TOKENS - cfg.max_tokens[node]
    return min(cfg.prompt_tokens[node], window) - count_tokens(system)


def fit(parts: list[Part], cfg: AgentConfig, node: str, system: str) -> list[Part]:
    """Parts cut to the node budget (optional parts first, lowest priority first); mandatory parts are never touched.
    Raises ValueError when the mandatory parts alone are over the budget (the caller treats the node as failed)."""
    room = prompt_room(cfg, node, system)
    text, trimmed = fit_prompt(parts, limit=room)
    if not trimmed:
        return parts
    return [Part(text, mandatory=True)]
