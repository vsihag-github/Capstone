"""The agent loop (T23, AGENT_DESIGN.md section 3): stateless model nodes around code nodes, with hard budgets.

    re-test + first evidence (code, the rule-based windows) -> [docs hint] -> score
    loop: planner (model, menu ids) -> executor (code: whitelist, repeat block, tool cap) -> score (verdict engine)
    critical completion (code) -> labeler (model, two calls, code gate) -> score -> critic (model, one revision) -> score
    reporter (model, {placeholders}) -> validate_report, one repair, else the code-written template report

Budgets: at most `cfg.model_calls` (10) model calls, a step being one call, repairs included (`CallBudget`), and `cfg.tool_calls`
(20) tool calls (a zoom counts). A repeated call (same id = same tool and arguments) is blocked by code: it runs no tool and uses
no planner step (the model call that proposed it still counts toward the hard cap, so the cap of 10 holds by construction). The
loop keeps `reserve_calls` back for the critic and the reporter; if the budget still runs out (`BudgetExhausted`) the
investigation ends `incomplete` with the reason, and no outcome is claimed. The verdict engine decides every level, share and the
outcome; the model only supplies checks to run and text labels that code gates. `planner_only` mode: the model only picks the next
check."""

import json
from dataclasses import dataclass, field
from pathlib import Path

from rca.agent import brief, live_report, nodes, text_v2
from rca.agent.attribution import Attribution, attribute, footprint_from_evidence
from rca.agent.digest import EvidenceBook, short_id
from rca.agent.plan_menu import Item, Menu, build_menu, clean_query, core_ids, text_item
from rca.agent.prompts import AgentConfig, config_hash, load_config, without_rag
from rca.agent.retest import Retest
from rca.agent.retest import run as retest
from rca.agent.rule_baseline import RuleBaselineResult
from rca.agent.validator import Report, render_report
from rca.agent.verdict import SUPPORTS, Situation, Verdict, decide
from rca.llm.gateway import BudgetExhausted, CallBudget, Gateway
from rca.llm.prompt import Part
from rca.obs import get_tracer, trace_event
from rca.safety import whitelist
from rca.tools import REGISTRY, Evidence, ToolContext, call_tool

SYSTEM, SYSTEM_NO_RAG = "agent", "agent-no-rag"
INCOMPLETE = "incomplete"


@dataclass
class Executor:
    """Runs menu items: whitelist, argument validation, repeat block and the tool cap, then `call_tool` and the evidence book."""

    ctx: ToolContext
    book: EvidenceBook
    allowed: frozenset[str]
    cap: int
    events: list[dict]
    done: set[str] = field(default_factory=set)
    evidence: list[Evidence] = field(default_factory=list)
    ids: list[str] = field(default_factory=list)
    flags: dict[str, tuple[str, ...]] = field(default_factory=dict)
    zooms: list[str] = field(default_factory=list)
    by_item: dict[str, str] = field(default_factory=dict)  # menu id -> evidence id
    used: int = 0

    @property
    def left(self) -> int:
        return self.cap - self.used

    def run(self, item: Item) -> str | None:
        """The new evidence id, or None when the call is blocked (repeat, cap, whitelist, invalid arguments)."""
        if item.id in self.done:
            self.events.append({"node": "executor", "event": "repeat_blocked", "id": item.id})
            return None
        if self.left < 1:
            self.events.append({"node": "executor", "event": "tool_cap", "id": item.id})
            return None
        if item.tool == "zoom":
            return self._zoom(item)
        verdict = whitelist.check_call(item.tool, item.args, self.allowed)
        if not verdict.allowed:
            self.events.append({"node": "executor", "event": "rejected", "id": item.id, "reason": verdict.reason[:120]})
            return None
        try:
            REGISTRY[item.tool].args.model_validate(item.args)
        except ValueError as problem:
            self.events.append({"node": "executor", "event": "invalid_args", "id": item.id, "reason": str(problem)[:120]})
            return None
        self.done.add(item.id)
        self.used += 1
        evidence = call_tool(item.tool, item.args, self.ctx)
        digest = self.book.add(evidence)
        self.evidence.append(evidence)
        self.ids.append(digest.evidence_id)
        self.by_item[item.id] = digest.evidence_id
        flags = brief.evidence_line(evidence, digest.evidence_id, _NO_CUT).flags
        if flags:
            self.flags[digest.evidence_id] = flags
            self.events.append({"node": "executor", "event": "quarantined", "id": short_id(digest.evidence_id), "flags": flags})
        return digest.evidence_id

    def _zoom(self, item: Item) -> str | None:
        wanted = item.id.split(":", 1)[1]
        try:
            text = self.book.zoom(wanted)
        except KeyError:
            self.events.append({"node": "executor", "event": "rejected", "id": item.id, "reason": "unknown evidence id"})
            return None
        self.done.add(item.id)
        self.used += 1
        record = json.loads(text)
        self.zooms.append(f"ZOOM {wanted}:\n" + brief.wrap(json.dumps(record.get("data", {}), sort_keys=True)[:1500], wanted))
        return None


_NO_CUT = AgentConfig(evidence_text_chars=10_000)


@dataclass(frozen=True)
class AgentResult:
    system: str
    outcome: str  # the verdict engine's outcome, or "incomplete"
    incomplete: bool
    reason: str
    verdict: Verdict | None
    attribution: Attribution | None
    retest: Retest
    evidence: tuple[Evidence, ...]
    evidence_ids: tuple[str, ...]
    report: Report | None
    report_source: str  # model, template or none
    sentences: tuple[str, ...]
    cited_artifacts: tuple[str, ...]
    llm_calls: int
    tool_calls: int
    prompt_tokens: int
    completion_tokens: int
    events: tuple[dict, ...]
    config_hash: str

    @property
    def ranked(self) -> tuple[tuple[str, str, int], ...]:
        return tuple((c.cause, c.level, c.score) for c in self.verdict.causes) if self.verdict else ()


@dataclass
class State:
    ctx: ToolContext
    cfg: AgentConfig
    menu: Menu
    run: Executor
    caller: nodes.Caller
    seen: Retest
    rag: bool
    findings: list[nodes.TextFinding] = field(default_factory=list)
    hints: str = ""
    verdict: Verdict | None = None

    def score(self) -> Verdict:
        text = {
            f"text.{f.cause}": (SUPPORTS, f"text finding in {short_id(f.evidence_id)}", self.run.ids.index(f.evidence_id))
            for f in self.findings
        }
        situation = Situation(self.ctx.incident.onset, self.ctx.incident.trigger_bucket, self.seen.status)
        self.verdict = decide(self.ctx.spec, self.run.evidence, situation, text=text)
        return self.verdict

    def top(self) -> tuple[str, ...]:
        unresolved = [c.cause for c in self.verdict.causes if c.level != "High"]
        return tuple(unresolved[:2])

    def head(self) -> list[Part]:
        return [
            Part(brief.facts(self.ctx, self.seen), mandatory=True),
            Part(brief.table(self.verdict), mandatory=True),
            Part(brief.budget_line(self.caller.left, self.run.left), mandatory=True),
        ]

    def lines(self) -> list[brief.Line]:
        return [brief.evidence_line(e, i, self.cfg) for e, i in zip(self.run.evidence, self.run.ids, strict=True)]


def _resolve(state: State, wanted: str, query: str) -> Item | None:
    if state.cfg.lenient_ids and wanted not in state.menu.items and ": " in wanted:  # v2: the dev planner copied menu lines
        wanted = wanted.split(": ", 1)[0].strip()
    if wanted.startswith("zoom:"):
        return Item(wanted, "zoom")
    if wanted == "text:custom":
        words = clean_query(query)
        return text_item(state.ctx, "custom", words) if words else None
    item = state.menu.get(wanted)
    if item is None or (item.tool == "search_docs" and not state.rag):
        return None
    return item


async def _planner_loop(state: State) -> None:
    cfg, caller, run = state.cfg, state.caller, state.run
    steps = repeats = 0
    while steps < cfg.planner_calls and run.left > 0:
        state.score()
        if cfg.planner_rule == "runbook" or caller.left <= cfg.reserve_calls:
            if cfg.planner_rule != "runbook":
                caller.event("planner", "reserve_kept", left=caller.left)
            return
        shown = state.menu.available(run.done, state.top(), cfg.catalog, cfg.menu_max)
        zoom = "\n".join(run.zooms[-1:])
        menu = brief.menu_lines(shown)
        if cfg.custom_query and "text:custom" not in run.done:  # v2: the planner may search in its own words
            menu += "\n" + text_v2.CUSTOM_LINE
        out = await nodes.plan(caller, state.head(), state.lines(), state.hints, zoom, menu)
        if out is None:
            steps += 1
            fallback = state.menu.runbook_next(run.done) if cfg.planner_rule == "model_then_runbook" else None
            caller.event("planner", "fallback", id=fallback.id if fallback else None)
            if fallback is None:
                return
            run.run(fallback)
            continue
        wanted = list(dict.fromkeys(out.next))[: cfg.calls_per_step]
        fresh = [w for w in wanted if w not in run.done]
        if wanted and not fresh:  # only repeats: blocked, no step and no tool call used (the model call still counts)
            repeats += 1
            caller.event("planner", "repeat_only", ids=wanted)
            if repeats > cfg.max_free_repeats:
                return
            continue
        steps += 1
        for key in wanted:
            item = _resolve(state, key, out.query or "")
            if item is None:
                caller.event("planner", "unknown_id", id=key[:40])
                continue
            run.run(item)
        if out.stop or not wanted:
            return


def _runbook(state: State, limit: int) -> None:
    """The code fallback order: the next unchecked critical check in runbook order (then the checklist), up to `limit` calls."""
    for _ in range(limit):
        item = state.menu.runbook_next(state.run.done)
        if item is None or state.run.run(item) is None:
            return


def _complete_critical(state: State) -> None:
    """Code runs the unchecked critical checks of the top-2 causes, so a missing check never blocks High by omission."""
    top = set(state.score().ranked[:2])
    for key in state.menu.order:
        item = state.menu.items[key]
        if item.critical and key not in state.run.done and set(item.causes) & top and state.run.left > 0:
            state.run.run(item)


async def _labeler(state: State) -> None:
    cfg, run = state.cfg, state.run
    verdict = state.score()
    for cause in [c.cause for c in verdict.causes[:3]]:
        if state.caller.left <= 1 or cfg.labeler_calls < 1:  # keep the reporter's call
            return
        ok, why = nodes.gate(state.ctx.spec, cfg, cause, run.evidence, verdict)
        if not ok:
            state.caller.event("labeler", "gate_closed", cause=cause, reason=why)
            continue
        key = f"text:{cause}"
        if key not in run.done:
            run.run(state.menu.items[key])
        if key not in run.by_item:
            return
        index = run.ids.index(run.by_item[key])
        state.findings += await nodes.label(state.caller, state.ctx.spec, cause, run.ids[index], run.evidence[index])
        return  # one cause per investigation: one agreement pair (labeler_calls)


async def _critic(state: State) -> str | None:
    """The critic's suspect (after its extra checks ran), or None."""
    if state.caller.left <= 1:
        return None
    verdict = state.score()
    cause = await nodes.critic(state.caller, state.ctx.spec, state.head(), verdict)
    if cause is None:
        return None
    state.caller.event("critic", "suspect", cause=cause)
    added = 0
    for key in state.menu.order + list(state.menu.items):
        item = state.menu.items[key]
        if added >= state.cfg.critic_checks or state.run.left < 1:
            break
        if cause in item.causes and key not in state.run.done and item.tool != "search_docs":
            added += state.run.run(item) is not None
    return cause


def _judged(state: State) -> tuple[RuleBaselineResult, Attribution | None]:
    verdict = state.score()
    shop = next((e for e in state.run.evidence if e.tool == "funnel_compare" and e.args.get("slice") == "all"), None)
    cells = next((e for e in state.run.evidence if e.tool == "mix_vs_rate" and e.args.get("dimension") == "cells"), None)
    attribution = (
        attribute(state.ctx.spec, verdict.established, footprint_from_evidence(shop, cells)) if verdict.established else None
    )
    ranked = tuple((c.cause, c.level, c.score) for c in verdict.causes)
    judged = RuleBaselineResult(
        verdict.outcome,
        ranked,
        verdict,
        state.seen,
        tuple(state.run.evidence),
        state.run.used,
        attribution,
        state.caller.budget.used,
        SYSTEM,
    )
    return judged, attribution


async def _report(state: State, judged: RuleBaselineResult) -> tuple[Report, str]:
    records = dict(zip(state.run.ids, state.run.evidence, strict=True))
    template, _ = live_report.build_report(state.caller.investigation_id, judged, state.run.ids, records, state.ctx.spec)
    if state.cfg.mode != "full" or not state.cfg.reporter or state.caller.left < 1:
        return template, "template"
    shares = judged.attribution.shares if judged.attribution else {}
    parts = nodes.reporter_brief(brief.facts(state.ctx, state.seen), judged.verdict, shares, state.run.ids, records, state.cfg)
    written, defects = await nodes.report(state.caller, state.ctx.spec, template, parts, records)
    if written is None:
        state.caller.event("reporter", "template_fallback", defects=len(defects))
        return template, "template"
    return written, "model"


async def investigate(
    ctx: ToolContext,
    corpus: Path,
    gateway: Gateway,
    investigation_id: str,
    *,
    cfg: AgentConfig | None = None,
    rag: bool = True,
    budget: CallBudget | None = None,
) -> AgentResult:
    """One investigation. Deterministic for a given telemetry, config and sequence of model replies."""
    cfg = cfg or load_config()
    frozen = config_hash(cfg)  # the hash of the config as loaded (the file frozen at dev-final-v1), for both systems
    system = SYSTEM if rag else SYSTEM_NO_RAG
    if not rag:
        cfg = without_rag(cfg)
    caller = nodes.Caller(gateway, budget or CallBudget(limit=cfg.model_calls), investigation_id, cfg)
    allowed = whitelist.registered_tools() - (set() if rag else {"search_docs"})
    run = Executor(ctx, EvidenceBook(investigation_id), frozenset(allowed), cfg.tool_calls, caller.events)
    with get_tracer().investigation(investigation_id, end=True, system=system, config_hash=frozen, rag=rag):
        seen = retest(ctx)
        menu = build_menu(ctx, corpus, cfg.text_queries, with_docs=rag and ctx.corpus_path is not None)
        state = State(ctx, cfg, menu, run, caller, seen, rag)
        reason, incomplete = "", False
        try:
            first = [i for i in menu.items.values() if i.checklist]
            first = first if cfg.first_round == "checklist" else [menu.items[k] for k in core_ids(first)]
            for item in first:
                run.run(item)
            if rag and cfg.docs_hint and "docs" in menu.items:
                docs = run.run(menu.items["docs"])
                if docs:
                    looked = run.evidence[run.ids.index(docs)]
                    found = looked.data.get("documents") or []
                    state.hints = brief.hints_block(found, cfg.docs_hints_max)
                    run.events.append({"node": "docs", "event": "hints", "status": looked.status.value, "documents": len(found)})
            if cfg.planner_rule == "runbook":
                _runbook(state, run.left)
            else:
                await _planner_loop(state)
            if cfg.complete_critical:
                _complete_critical(state)
            if cfg.mode == "full" and cfg.text_mode == "candidates":  # v2 (rca.agent.text_v2)
                suspect = await _critic(state) if cfg.critic and cfg.critic_first else None
                await text_v2.text_step(state, suspect)
                if cfg.critic and not cfg.critic_first:
                    await _critic(state)
            elif cfg.mode == "full":
                await _labeler(state)
                if cfg.critic:
                    await _critic(state)
            judged, attribution = _judged(state)
            report, source = await _report(state, judged)
        except BudgetExhausted as stop:
            incomplete, reason = True, f"model call budget exhausted ({stop}); no outcome is claimed"
            caller.event("graph", "incomplete", reason=reason)
        if incomplete:
            judged, attribution, report, source = _judged(state)[0], None, None, "none"
        records = dict(zip(run.ids, run.evidence, strict=True))
        sentences = tuple(render_report(report, records, ctx.spec)) if report is not None else ()
        cited = tuple(dict.fromkeys(f.artifact for f in state.findings if f.artifact))
        outcome = INCOMPLETE if incomplete else judged.outcome
        trace_event(
            investigation_id, "agent_result", {"outcome": outcome, "llm_calls": caller.budget.used, "tool_calls": run.used}
        )
        get_tracer().end_investigation(investigation_id, outcome)
        return AgentResult(
            system,
            outcome,
            incomplete,
            reason,
            None if incomplete else judged.verdict,
            attribution,
            seen,
            tuple(run.evidence),
            tuple(run.ids),
            report,
            source,
            sentences,
            cited,
            caller.budget.used,
            run.used,
            caller.prompt_tokens,
            caller.completion_tokens,
            tuple(caller.events),
            frozen,
        )
