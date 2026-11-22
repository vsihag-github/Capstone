#!/usr/bin/env python3
"""Render the frozen gold cards into one readable checklist for the human review that must happen before the freeze tag.

    uv run python tools/render_gold_review.py            # writes data/review/gold_review.md (git-ignored)

What is rendered (EVAL_PLAN 1.4): every dev incident card, a fixed random 50% of the held-out cards (seed 2026), and every
follow-up question with its derived answer. The file goes under `data/`, which git ignores, so held-out cards are not copied into
any new tracked file. Do not paste it into a chat with a model that writes prompts or agent code (held-out truth stays unseen).
For each item mark OK or write what is wrong; an unreadable, ambiguous or unanswerable item is replaced (rerun `freeze` into an
empty `eval/`).
"""

import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVAL = ROOT / "eval"
OUT = ROOT / "data" / "review" / "gold_review.md"


def rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _effect(effect: dict) -> str:
    if not effect:
        return "(none recorded: no fault, or measured in the counterfactual runs below)"
    return f"KPI drop {effect.get('kpi_drop')} (reachable {effect.get('reachable')}, {effect.get('sessions')} sessions)"


def card_block(item: dict, truth: dict) -> str:
    card = truth["scenario_card"]
    effect = truth.get("effect") or {}
    lines = [
        f"### {item['id']}  ·  {item['split']}  ·  family `{item['family']}`  ·  pass rule `{truth['pass_rule']}`",
        "",
        f"- **Causes (truth):** {', '.join(truth['causes']) or 'none'}  ·  **expected outcome:** {truth['outcome']}",
        f"- **Root cause:** {card['root_cause']}",
        f"- **How it shows:** {card['how_it_shows']}",
        f"- **Measured effect:** {_effect(effect)}",
        f"- **Ruled out:** {card['ruled_out']}",
        f"- **Corrective action:** {card['corrective_action']}",
    ]
    counterfactual = truth.get("counterfactual")
    if counterfactual:
        lines.append(
            f"- **Counterfactual shares:** Shapley {counterfactual.get('shapley')} · status {counterfactual.get('status')}"
        )
    lines += ["", "Review: [ ] OK   [ ] Fix: ______________________________________________", ""]
    return "\n".join(lines)


def main() -> int:
    if not EVAL.is_dir():
        print("no eval/ folder: run from a checkout that contains the frozen set", file=sys.stderr)
        return 1
    gold = {row["id"]: row for row in rows(EVAL / "gold" / "incidents.jsonl")}
    truth = {row["id"]: row for row in rows(EVAL / "truth" / "incidents.jsonl")}
    dev = sorted(i for i in gold if gold[i]["split"] == "dev")
    held = sorted(i for i in gold if gold[i]["split"] == "heldout")
    sample = sorted(random.Random(2026).sample(held, len(held) // 2))
    followups = rows(EVAL / "gold" / "followups.jsonl")
    answers = {row["id"]: row["answer"] for row in rows(EVAL / "truth" / "followup_answers.jsonl")}

    parts = [
        "# Gold review checklist (synthetic data)",
        "",
        f"Dev incidents: all {len(dev)}. Held-out: a fixed 50% sample ({len(sample)} of {len(held)}). "
        f"Follow-ups: all {len(followups)}.",
        "Mark each item OK, or write what is wrong. "
        "Do not paste this file into a model session that writes prompts or agent code.",
        "",
        "## 1. Dev incident cards",
        "",
    ]
    parts += [card_block(gold[i], truth[i]) for i in dev]
    parts += ["## 2. Held-out incident cards (50% sample)", ""]
    parts += [card_block(gold[i], truth[i]) for i in sample]
    parts += ["## 3. Follow-up questions with the derived answer", ""]
    for item in followups:
        answer = answers[item["id"]]
        parts += [
            f"### {item['id']}  ·  {item['subtype']}  ·  about incident {item['incident']}",
            "",
            f"- **Question:** {item['text']}",
            f"- **Derived answer (from truth):** {json.dumps(answer, sort_keys=True)}",
            "",
            "Review: [ ] OK (clear, answerable or rightly unanswerable)   [ ] Fix: ______________________________",
            "",
        ]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(parts), encoding="utf-8")
    print(f"wrote {OUT}  ({len(dev)} dev cards, {len(sample)} held-out cards, {len(followups)} follow-ups)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
