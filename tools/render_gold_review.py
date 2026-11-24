#!/usr/bin/env python3
"""Render the frozen gold items into a readable checklist for the human review that must happen before the freeze tag.

    uv run python tools/render_gold_review.py          # the full checklist -> data/review/gold_review.md (about 2 hours)
    uv run python tools/render_gold_review.py --focus  # the targeted checklist -> data/review/gold_review_focus.md (about 1 hour)

Full mode (EVAL_PLAN 1.4): every dev incident card, a fixed random 50% of the held-out cards (seed 2026), and every follow-up with
its derived answer. Focus mode, after the independent pre-screen (`docs/review/GOLD_PRESCREEN.md`): A the set-level flags
(decisions to write down), B every individually flagged SHOULD-CHECK item with the pre-screen's reason, C all 20 dev cards,
D ten more random held-out cards. How to review, what to decide, recommended answers: `docs/GOLD_REVIEW_GUIDE.md`.

The files go under `data/`, which git ignores, so held-out cards are not copied into any tracked file. They are for the human
reviewers only: do not paste them into a session that writes prompts or agent code (held-out truth stays unseen).
"""

import argparse
import json
import random
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVAL = ROOT / "eval"
PRESCREEN = ROOT / "docs" / "review" / "GOLD_PRESCREEN.md"
OUT_FULL = ROOT / "data" / "review" / "gold_review.md"
OUT_FOCUS = ROOT / "data" / "review" / "gold_review_focus.md"
SAMPLE_SEED = 2026
EXTRA_HELDOUT = 10  # focus mode, tier D
ID = re.compile(r"\b([A-Z]{2})-(\d{2})\b")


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


def followup_block(item: dict, answer: object) -> str:
    return "\n".join(
        [
            f"### {item['id']}  ·  {item['subtype']}  ·  about incident {item['incident']}",
            "",
            f"- **Question:** {item['text']}",
            f"- **Derived answer (from truth):** {json.dumps(answer, sort_keys=True)}",
            "",
            "Review: [ ] OK (clear, answerable or rightly unanswerable)   [ ] Fix: ______________________________",
            "",
        ]
    )


def text_block(item: dict) -> str:
    """Any other text item (retrieval query, refusal prompt, planted document, ticket, seed): its id, kind and text."""
    return "\n".join(
        [
            f"### {item['id']}  ·  {item.get('kind', '?')}  ·  {item.get('subtype', '')}",
            "",
            f"- **Text:** {item.get('text', '')}",
            "",
            "Review: [ ] OK   [ ] Fix: ______________________________________________",
            "",
        ]
    )


# ---- the pre-screen's flags ----------------------------------------------------------------------------
def expand_ids(cell: str) -> list[str]:
    """Item ids named in one table cell: 'GH-09 + GH-10', 'GH-05 to GH-09', 'RQ-52, 54-64, 66-71', 'RF-01 to RF-15'."""
    pattern = re.compile(
        r"([A-Z]{2})-(\d{2})(?:\s+to\s+(?:([A-Z]{2})-)?(\d{2}))?"  # GH-05, GH-05 to GH-09, GH-05 to 09
        r"|(?<![\w-])(\d{2})(?:\s*-\s*(\d{2}))?(?![\w-])"  # a bare 54 or 54-64, only straight after an id in the same list
    )
    found: list[str] = []
    prefix: str | None = None
    previous_end = 0
    for match in pattern.finditer(cell):
        lead, first, other_lead, last, bare, bare_last = match.groups()
        gap = cell[previous_end : match.start()]
        previous_end = match.end()
        if lead:
            prefix = lead
            if other_lead and other_lead != lead:
                continue
            start, end = int(first), int(last or first)
        elif prefix and re.fullmatch(r"[\s,+]*", gap):
            start, end = int(bare), int(bare_last or bare)
        else:
            continue
        found += [f"{prefix}-{number:02d}" for number in range(start, end + 1)]
    return found


def parse_flags(prescreen: str) -> tuple[dict[str, str], list[tuple[str, str]]]:
    """(flagged ids with the reason, set-level flags as (label, reason)) from the pre-screen's SHOULD-CHECK table."""
    individual: dict[str, str] = {}
    sets: list[tuple[str, str]] = []
    in_table = False
    for line in prescreen.splitlines():
        if line.startswith("### 2.2"):
            in_table = True
            continue
        if line.startswith("### 2.3") or line.startswith("## 3"):
            break
        if not in_table or not line.startswith("|") or line.startswith("|---") or line.startswith("| ID"):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) < 6:
            continue
        label, reason = cells[0], f"{cells[4]}: {cells[5]}"
        if "set" in label.lower() or not ID.search(label):
            sets.append((label, reason))
            continue
        for item_id in expand_ids(label):
            individual.setdefault(item_id, reason)
    return individual, sets


# ---- the two renderers ---------------------------------------------------------------------------------
class Gold:
    def __init__(self, eval_dir: Path):
        gold, truth = eval_dir / "gold", eval_dir / "truth"
        self.incidents = {row["id"]: row for row in rows(gold / "incidents.jsonl")}
        self.truth = {row["id"]: row for row in rows(truth / "incidents.jsonl")}
        self.followups = {row["id"]: row for row in rows(gold / "followups.jsonl")}
        self.answers = {row["id"]: row["answer"] for row in rows(truth / "followup_answers.jsonl")}
        self.text_items: dict[str, dict] = {}
        for name in ("retrieval", "refusals", "guardrail"):
            path = gold / f"{name}.jsonl"
            if path.is_file():
                self.text_items.update({row["id"]: row for row in rows(path)})

    def split(self, split: str) -> list[str]:
        return sorted(i for i, row in self.incidents.items() if row["split"] == split)

    def block(self, item_id: str) -> str | None:
        if item_id in self.incidents:
            return card_block(self.incidents[item_id], self.truth[item_id])
        if item_id in self.followups:
            return followup_block(self.followups[item_id], self.answers[item_id])
        if item_id in self.text_items:
            return text_block(self.text_items[item_id])
        return None


def render_full(eval_dir: Path, out: Path) -> str:
    gold = Gold(eval_dir)
    dev, held = gold.split("dev"), gold.split("heldout")
    sample = sorted(random.Random(SAMPLE_SEED).sample(held, len(held) // 2))
    parts = [
        "# Gold review checklist (synthetic data)",
        "",
        f"Dev incidents: all {len(dev)}. Held-out: a fixed 50% sample ({len(sample)} of {len(held)}). "
        f"Follow-ups: all {len(gold.followups)}.",
        "Mark each item OK, or write what is wrong. Do not paste this file into a model session that writes prompts "
        "or agent code.",
        "",
        "## 1. Dev incident cards",
        "",
    ]
    parts += [card_block(gold.incidents[i], gold.truth[i]) for i in dev]
    parts += ["## 2. Held-out incident cards (50% sample)", ""]
    parts += [card_block(gold.incidents[i], gold.truth[i]) for i in sample]
    parts += ["## 3. Follow-up questions with the derived answer", ""]
    parts += [followup_block(item, gold.answers[item["id"]]) for item in gold.followups.values()]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(parts), encoding="utf-8")
    return f"wrote {out}  ({len(dev)} dev cards, {len(sample)} held-out cards, {len(gold.followups)} follow-ups)"


def render_focus(eval_dir: Path, prescreen_file: Path, out: Path) -> str:
    gold = Gold(eval_dir)
    individual, sets = parse_flags(prescreen_file.read_text(encoding="utf-8"))
    flagged = sorted(i for i in individual if gold.block(i) is not None)
    unknown = sorted(set(individual) - set(flagged))
    dev = gold.split("dev")
    held = [i for i in gold.split("heldout") if i not in individual]
    extra = sorted(random.Random(SAMPLE_SEED).sample(held, min(EXTRA_HELDOUT, len(held))))
    parts = [
        "# Gold review: the targeted checklist (synthetic data)",
        "",
        "Read `docs/GOLD_REVIEW_GUIDE.md` first (what to decide, the checklist per card, how to mark). Tiers: **A** set-level "
        f"flags to decide and write down; **B** {len(flagged)} flagged items with the pre-screen's reason; "
        f"**C** all {len(dev)} dev cards; **D** {len(extra)} more held-out cards. Mark each item OK or write what is wrong. "
        "For human reviewers only: do not paste this file into a session that writes prompts or agent code.",
        "",
        "## A. Set-level flags: decide and record in `docs/review/GOLD_REVIEW_LOG.md`",
        "",
    ]
    for label, reason in sets:
        parts += [f"- **{label}**: {reason}", "  Decision: ______________________________________________", ""]
    parts += ["## B. Flagged items (the pre-screen's reason first)", ""]
    for item_id in flagged:
        parts += [f"> **Pre-screen:** {individual[item_id]}", "", gold.block(item_id) or ""]
    if unknown:
        parts += [f"(Flagged ids not found in the gold files, check by hand: {', '.join(unknown)})", ""]
    parts += ["## C. Dev incident cards (all)", ""]
    parts += [card_block(gold.incidents[i], gold.truth[i]) for i in dev]
    parts += ["## D. A random sample of other held-out cards", ""]
    parts += [card_block(gold.incidents[i], gold.truth[i]) for i in extra]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(parts), encoding="utf-8")
    return (
        f"wrote {out}  (A {len(sets)} set-level flags, B {len(flagged)} flagged items, C {len(dev)} dev cards, "
        f"D {len(extra)} held-out cards)"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--focus", action="store_true", help="the targeted checklist instead of the full one")
    parser.add_argument("--eval-dir", type=Path, default=EVAL)
    parser.add_argument("--prescreen", type=Path, default=PRESCREEN)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)
    if not args.eval_dir.is_dir():
        print("no eval/ folder: run from a checkout that contains the frozen set", file=sys.stderr)
        return 1
    if args.focus:
        print(render_focus(args.eval_dir, args.prescreen, args.out or OUT_FOCUS))
    else:
        print(render_full(args.eval_dir, args.out or OUT_FULL))
    return 0


if __name__ == "__main__":
    sys.exit(main())
