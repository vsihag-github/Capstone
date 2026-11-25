"""Single-prompt baseline through the harness (system id ``prompt``, work item W3).

It runs the same fixed checklist as the rule-based baseline (`rca.agent.rule_baseline.checks`, 0 retrieval), reduces
every tool result
to a digest line (`rca.agent.digest`), and gives all of them to the model in one prompt. The model names the outcome
and the ranked
causes and cites evidence ids; code does the rest:

* the model never does arithmetic: the shares of a cause list come from `rca.agent.attribution.attribute` over the
causes the model
  named (the same footprint the rule-based baseline uses), and the numbers it may quote are the digest's;
* the confidence level is **model-stated**, not the verdict engine's: the baseline has no rule verdict. The trace says so
  (``model_stated``), and the scorer reads the level as given.

Three strategies (`PromptConfig.strategy`, `--strategy` of ``rca eval-run``): ``a`` structured output with few-shot (one call);
``b`` chain of thought with self-consistency (up to 3 samples, evidence shown in a different order to each because the endpoint
runs at temperature 0, majority vote); ``c`` decomposition (an assessment of each cause, then the decision). The model calls
of one item never exceed `HARD_CALL_CAP` (4), retries included. A reply is checked by `rca.safety.jsonfix` and by the
semantic checks
of `_Checker`; every failure is counted by `single_prompt_failures.FailureLog`.

The request holds only ``item_id, split, world, context`` (`rca.harness.worlds`). Offline use: `configure(gateway=...)` with a
gateway over `tests/doubles/fake_llm.py`.
"""

import json
import sqlite3
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from rca.agent import rule_baseline
from rca.agent.attribution import attribute, footprint_from_evidence
from rca.agent.digest import EvidenceBook, short_id
from rca.agent.retest import Retest
from rca.agent.retest import run as retest
from rca.core.config import get_settings
from rca.core.spec import Spec
from rca.harness.systems import single_prompt_prompts as sp
from rca.harness.systems.single_prompt_failures import FailureLog
from rca.llm.gateway import BudgetExhausted, CallBudget, CallLog, Gateway, ModelOutputInvalid, PromptRejected
from rca.llm.tokens import request_tokens
from rca.safety import jsonfix
from rca.tools import Evidence, call_tool

CORPUS = Path(__file__).resolve().parents[4] / "corpus"
EVIDENCE_TRACE_CHARS = 700  # per evidence line kept in the trace (the review sheet and the judge read it)
PURPOSE = "explain"  # an existing purpose of `rca.llm.client` (seed and log label); max_tokens is passed per call
SYSTEM = "prompt"
MAX_CAUSES = 3


class Cause(BaseModel):
    model_config = ConfigDict(extra="forbid")
    cause: str
    confidence: str
    evidence: list[str] = Field(default_factory=list)


class Answer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reasoning: str | None = None
    outcome: str
    causes: list[Cause] = Field(default_factory=list)
    summary: str = ""


class Assessment(BaseModel):
    model_config = ConfigDict(extra="forbid")
    cause: str
    verdict: str
    evidence: list[str] = Field(default_factory=list)


class Assessments(BaseModel):
    model_config = ConfigDict(extra="forbid")
    assessments: list[Assessment]


@dataclass
class Runtime:
    """What one evaluation run shares between items: the config, the model gateway, the failure log."""

    config: sp.PromptConfig
    failures: FailureLog
    gateway: Gateway | None = None
    log: CallLog | None = None

    def get_gateway(self) -> Gateway:
        if self.gateway is None:
            self.gateway = Gateway(get_settings(), log=self.log)
        return self.gateway


_RUNTIME: Runtime | None = None


def configure(config: sp.PromptConfig | None = None, *, gateway: Gateway | None = None, out_dir: Path | None = None) -> Runtime:
    """Set the configuration of the next run: ``out_dir`` receives ``failures.jsonl``, ``failure_counts.json`` and
    ``llm_calls.db``."""
    global _RUNTIME
    config = config or sp.PromptConfig()
    log = (
        gateway.log
        if gateway is not None and gateway.log is not None
        else (CallLog(Path(out_dir) / "llm_calls.db") if out_dir else None)
    )
    _RUNTIME = Runtime(config, FailureLog(out_dir, SYSTEM, config.strategy), gateway, log)
    if gateway is not None and gateway.log is None:
        gateway.log = log
    return _RUNTIME


def finish() -> None:
    if _RUNTIME:
        _RUNTIME.failures.write_counts()


# ---------------------------------------------------------------------------------------------------- prompt text
def catalog_text(spec: Spec) -> str:
    return "\n".join(f"- {name}: {cause.mechanism}" for name, cause in spec.causes.cause.items())


def system_text(config: sp.PromptConfig, spec: Spec, step: str) -> str:
    """The instructions of one call. ``step`` is ``a``, ``b``, ``assess`` or ``decide`` (decide answers in the
    strategy-a shape)."""
    p = config.prompts
    shape = {"a": p["format_a"], "b": p["format_b"], "assess": p["assess"], "decide": p["format_a"]}[step]
    parts = [p["system"], p["catalog"].format(causes=catalog_text(spec)), p["rules"], shape]
    return "\n\n".join(parts)


def example_text(config: sp.PromptConfig, name: str) -> str:
    example = config.examples[name]
    return "\n".join([f"Example {name}. {example['header']}", *example["evidence"], "Answer: " + json.dumps(example["answer"])])


def order_lines(lines: list[str], sample: int) -> list[str]:
    """Self-consistency shows each sample the same lines in another order (the endpoint runs at temperature 0)."""
    if sample == 1:
        return lines[::-1]
    if sample == 2:
        return lines[0::2] + lines[1::2]
    return list(lines)


def case_text(header: str, lines: list[str], extra: str = "") -> str:
    return "\n".join([header, *lines, *([extra] if extra else [])])


def user_text(config: sp.PromptConfig, shots: list[str], header: str, lines: list[str], extra: str = "") -> str:
    parts = []
    if shots:
        parts += [config.prompts["examples_head"], *(example_text(config, name) for name in shots), ""]
    parts += [config.prompts["case_head"], case_text(header, lines, extra)]
    return "\n".join(parts)


def incident_header(ctx, seen: Retest) -> str:
    slices = ", ".join(ctx.incident.slices) or "all"
    return f"Re-test: {seen.status} ({seen.reason or 'no reason given'}). Alarm slice: {slices}."


# ---------------------------------------------------------------------------------------------------- the checker
class _Checker:
    """Passed to `Gateway.chat_json` as the schema: it sees every raw reply, counts how it breaks, and rejects what is invalid
    (the gateway then re-asks with the reason, within the call budget). A reply that needed one mechanical repair is
    counted and used."""

    def __init__(self, model, catalog: set[str], known_ids: set[str], note):
        self.model, self.catalog, self.known_ids, self.note = model, catalog, known_ids, note
        self.calls = 0  # replies that reached the checker

    def model_validate_json(self, text: str):
        self.calls += 1
        value, parsed, error = jsonfix.validate(text, self.model)
        if not parsed.ok:
            return self._reject("invalid_json", error)
        if value is None:
            return self._reject("wrong_keys", error)
        if parsed.repaired:
            kind = "extra_prose" if {"fence", "isolate"} & set(parsed.steps) else "invalid_json"
            self.note(kind, "repaired once: " + ", ".join(parsed.steps))
        problem = self._semantic(value)
        if problem:
            return self._reject(*problem)
        return value

    def _reject(self, kind: str, message: str, evidence_id: str | None = None):
        self.note(kind, message, evidence_id)
        raise ValueError(message)

    def _ids(self, ids: list[str], where: str) -> tuple[str, str, str] | None:
        bad = next((i for i in ids if i not in self.known_ids), None)
        if bad is not None:
            return ("invented_evidence_id", f"{where}: {bad!r} is not an evidence id; use only {self.legal_ids()}", bad)
        return None

    def legal_ids(self) -> str:
        ordered = sorted(self.known_ids, key=lambda i: int(i[1:]))
        return f"{ordered[0]} to {ordered[-1]}" if ordered else "none"

    def _semantic(self, value) -> tuple | None:
        if isinstance(value, Answer):
            return self._answer(value)
        return self._assessments(value)

    def _answer(self, answer: Answer) -> tuple | None:
        if answer.outcome not in sp.OUTCOMES:
            return ("unknown_outcome", f"outcome {answer.outcome!r} must be one of {', '.join(sp.OUTCOMES)}")
        if answer.outcome != "cause_list" and answer.causes:
            return ("wrong_keys", "causes must be empty unless outcome is cause_list")
        if answer.outcome == "cause_list" and not 1 <= len(answer.causes) <= MAX_CAUSES:
            return ("wrong_keys", f"cause_list needs 1 to {MAX_CAUSES} causes")
        names = [c.cause for c in answer.causes]
        if len(set(names)) != len(names):
            return ("wrong_keys", "a cause is named twice")
        for item in answer.causes:
            if item.cause not in self.catalog:
                return ("unknown_cause", f"{item.cause!r} is not a catalog cause: {', '.join(sorted(self.catalog))}")
            if item.confidence not in sp.LEVELS:
                return ("wrong_keys", f"confidence {item.confidence!r} must be High, Medium or Low")
            if not item.evidence:
                return ("uncited_cause", f"{item.cause} cites no evidence id")
            if (bad := self._ids(item.evidence, item.cause)) is not None:
                return bad
        return None

    def _assessments(self, value: Assessments) -> tuple | None:
        names = [a.cause for a in value.assessments]
        for name in names:
            if name not in self.catalog:
                return ("unknown_cause", f"{name!r} is not a catalog cause: {', '.join(sorted(self.catalog))}")
        if sorted(names) != sorted(self.catalog):
            return ("wrong_keys", "give exactly one assessment for each of the catalog causes")
        for item in value.assessments:
            if item.verdict not in sp.VERDICTS:
                return ("wrong_keys", f"verdict {item.verdict!r} must be supported, contradicted or no_data")
            if (bad := self._ids(item.evidence, item.cause)) is not None:
                return bad
        return None


# ---------------------------------------------------------------------------------------------------- strategies
class Overflow(Exception):
    """The prompt does not fit even without examples."""


class Attempt:
    """One item's model work: its budget, its notes, and the call helper."""

    def __init__(self, runtime: Runtime, item_id: str, split: str, catalog: set[str], known_ids: set[str]):
        self.runtime, self.item_id, self.split = runtime, item_id, split
        self.catalog, self.known_ids = catalog, known_ids
        self.budget = CallBudget(limit=runtime.config.call_limit)
        self.kinds: Counter[str] = Counter()
        self.ids: list[str] = []
        self.dropped = 0
        self.shown: list[dict] = []  # evidence lines the model saw (human review, judge)

    def note(self, kind: str, summary: str, evidence_id: str | None = None) -> None:
        self.kinds[kind] += 1
        self.runtime.failures.record(kind, self.item_id, self.split, summary, evidence_id)

    def fit(self, system: str, build) -> str:
        """The user text with as many few-shot examples as the prompt limit allows (the last ones are dropped first)."""
        config, shots = self.runtime.config, list(self.runtime.config.few_shot)
        while True:
            text = build(shots)
            size = request_tokens(system, text)
            if size <= config.max_prompt_tokens:
                break
            if not shots:
                self.note("context_overflow", f"{size} prompt tokens, limit {config.max_prompt_tokens}")
                raise Overflow
            shots.pop()
            self.dropped += 1
        if self.dropped:
            self.note("context_trimmed", f"{self.dropped} few-shot example(s) dropped to fit {config.max_prompt_tokens} tokens")
            self.dropped = 0
        return text

    async def ask(self, model, system: str, user: str, tag: str):
        investigation_id = f"{self.item_id}{tag}"
        self.ids.append(investigation_id)
        before = self.budget.used
        checker = _Checker(model, self.catalog, self.known_ids, self.note)
        try:
            result = await self.runtime.get_gateway().chat_json(
                system, user, PURPOSE, investigation_id, self.budget, checker, max_tokens=self.runtime.config.max_tokens
            )
        except ModelOutputInvalid:
            self._unseen(before, checker)
            raise
        self._unseen(before, checker)
        return result

    def _unseen(self, before: int, checker: "_Checker") -> None:
        """Calls whose reply never reached the checker were cut off at max_tokens (the gateway rejects those itself)."""
        if (unseen := self.budget.used - before - checker.calls) > 0:
            self.note("truncated_or_unseen", f"{unseen} reply(ies) invalid before validation (cut off at max_tokens)")


async def strategy_a(att: Attempt, spec: Spec, header: str, lines: list[str]) -> tuple[Answer | None, dict]:
    config = att.runtime.config
    system = system_text(config, spec, "a")
    user = att.fit(system, lambda shots: user_text(config, shots, header, lines))
    return await att.ask(Answer, system, user, ""), {}


async def strategy_b(att: Attempt, spec: Spec, header: str, lines: list[str]) -> tuple[Answer | None, dict]:
    config = att.runtime.config
    system = system_text(config, spec, "b")
    answers: list[Answer] = []
    for sample in range(config.samples):
        user = att.fit(system, lambda shots, s=sample: user_text(config, shots, header, order_lines(lines, s)))
        try:
            answers.append(await att.ask(Answer, system, user, f"#s{sample + 1}"))
        except ModelOutputInvalid:
            continue
        if config.early_stop and len(answers) == 2 and _key(answers[0]) == _key(answers[1]):
            break
    if not answers:
        return None, {"samples": 0}
    votes = Counter(_key(a) for a in answers)
    best = max(votes.values())
    chosen = next(a for a in answers if votes[_key(a)] == best)  # a tie goes to the earliest sample
    return chosen, {"samples": len(answers), "votes": sorted(votes.values(), reverse=True)}


async def strategy_c(att: Attempt, spec: Spec, header: str, lines: list[str]) -> tuple[Answer | None, dict]:
    config = att.runtime.config
    assess_system = system_text(config, spec, "assess")
    assess_user = att.fit(assess_system, lambda _shots: case_text(config.prompts["case_head"] + "\n" + header, lines))
    assessed: Assessments = await att.ask(Assessments, assess_system, assess_user, ":assess")
    table = "\n".join(
        f"- {a.cause}: {a.verdict}" + (f" ({', '.join(a.evidence)})" if a.evidence else "") for a in assessed.assessments
    )
    decide_system = system_text(config, spec, "decide")
    extra = config.prompts["decide"] + "\nYour step 1 assessments:\n" + table
    decide_user = att.fit(decide_system, lambda shots: user_text(config, shots, header, lines, extra))
    answer = await att.ask(Answer, decide_system, decide_user, ":decide")
    return answer, {"assessments": {a.cause: a.verdict for a in assessed.assessments}}


STRATEGY_FUNCTIONS = {"a": strategy_a, "b": strategy_b, "c": strategy_c}


def _key(answer: Answer) -> tuple:
    return (answer.outcome, tuple(sorted(c.cause for c in answer.causes)))


# ---------------------------------------------------------------------------------------------------- the output
def _usage(runtime: Runtime, ids: list[str]) -> tuple[int, int]:
    if runtime.log is None or not ids:
        return 0, 0
    marks = ",".join("?" * len(ids))
    with sqlite3.connect(runtime.log.path) as db:
        row = db.execute(
            f"SELECT COALESCE(SUM(prompt_tokens), 0), COALESCE(SUM(completion_tokens), 0) FROM llm_calls "  # noqa: S608
            f"WHERE investigation_id IN ({marks})", ids,
        ).fetchone()  # fmt: skip
    return int(row[0]), int(row[1])


def _shares(spec: Spec, evidence: tuple[Evidence, ...], causes: list[str]) -> tuple[dict, str]:
    shop = next((e for e in evidence if e.tool == "funnel_compare" and e.args.get("slice") == "all"), None)
    cells = next((e for e in evidence if e.tool == "mix_vs_rate" and e.args.get("dimension") == "cells"), None)
    attribution = attribute(spec, causes, footprint_from_evidence(shop, cells))
    return attribution.shares, attribution.status


def to_output(
    runtime: Runtime, att: Attempt, spec: Spec, evidence: tuple[Evidence, ...], answer: Answer | None, extra: dict
) -> dict:
    prompt_tokens, completion_tokens = _usage(runtime, att.ids)
    base = {
        "steps": att.budget.used, "tool_calls": len(evidence), "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "trace": {
            "tools_called": [e.tool for e in evidence], "strategy": runtime.config.strategy,
            "config_sha256": runtime.config.sha256(),
            "model_stated": ["outcome", "causes", "confidence"], "failures": dict(att.kinds), "evidence": att.shown, **extra,
        },
    }  # fmt: skip
    if answer is None:
        att.note("no_valid_answer", "no reply passed validation within the call limit")
        base["trace"]["failures"] = dict(att.kinds)
        return {**base, "outcome": "inconclusive", "completed": False, "error": "no valid answer within the call limit"}
    ranked, status = [], None
    if answer.outcome == "cause_list":
        shares, status = _shares(spec, evidence, [c.cause for c in answer.causes])
        ranked = [{"cause": c.cause, "share": shares.get(c.cause), "confidence": c.confidence} for c in answer.causes]
    base["trace"].update(
        attribution_status=status,
        summary=answer.summary[:300],
        cited_evidence=sorted({i for c in answer.causes for i in c.evidence}),
    )
    return {
        **base, "outcome": answer.outcome, "ranked": ranked, "confidence": ranked[0]["confidence"] if ranked else None,
        "cited_artifacts": [],
    }  # fmt: skip


def _failed(runtime: Runtime, att: Attempt, evidence: tuple[Evidence, ...], error: str) -> dict:
    prompt_tokens, completion_tokens = _usage(runtime, att.ids)
    return {
        "outcome": "inconclusive", "completed": False, "error": error, "steps": att.budget.used, "tool_calls": len(evidence),
        "prompt_tokens": prompt_tokens, "completion_tokens": completion_tokens,
        "trace": {"strategy": runtime.config.strategy, "config_sha256": runtime.config.sha256(), "failures": dict(att.kinds),
                  "evidence": att.shown},
    }  # fmt: skip


async def run_item(request: dict) -> dict:
    runtime = _RUNTIME or configure()
    context = request.get("context")
    if context is None:  # the detector never raised an incident: no investigation would have been queued
        return {"outcome": "inconclusive", "completed": False, "error": "the detector raised no incident for this world"}
    item_id, split = request["item_id"], request["split"]
    tool_context = request["world"].tool_context(context)
    try:
        seen = retest(tool_context)
        evidence = tuple(call_tool(c.tool, c.args, tool_context) for c in rule_baseline.checks(tool_context, CORPUS))
        spec = tool_context.spec
    finally:
        tool_context.telemetry.close()
    book = EvidenceBook(item_id)
    lines = [digest.text for digest in (book.add(e) for e in evidence)]
    known = {short_id(f"{item_id}:E{n}") for n in range(1, len(evidence) + 1)}
    att = Attempt(runtime, item_id, split, set(spec.causes.cause), known)
    att.shown = [
        {"id": short_id(f"{item_id}:E{n}"), "text": line[:EVIDENCE_TRACE_CHARS]} for n, line in enumerate(lines, start=1)
    ]
    header = incident_header(tool_context, seen)
    try:
        answer, extra = await STRATEGY_FUNCTIONS[runtime.config.strategy](att, spec, header, lines)
    except Overflow:
        return _failed(runtime, att, evidence, "the prompt does not fit the context window")
    except PromptRejected as problem:
        att.note("context_overflow", str(problem)[:160])
        return _failed(runtime, att, evidence, "the gateway rejected the prompt: it does not fit the window")
    except BudgetExhausted:
        att.note("budget_exhausted", f"{att.budget.used} of {att.budget.limit} calls used")
        return _failed(runtime, att, evidence, "the call limit ended the item before a valid answer")
    except ModelOutputInvalid:
        return to_output(runtime, att, spec, evidence, None, {})
    return to_output(runtime, att, spec, evidence, answer, extra)


run_item.needs_world = True  # type: ignore[attr-defined]
run_item.takes_prompt_config = True  # type: ignore[attr-defined]  # `rca.harness.run` hands it --strategy and --prompt-config
