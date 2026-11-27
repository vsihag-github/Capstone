"""Standalone offline corpus author/check/review entry point; does not modify the shop CLI."""

import argparse
from pathlib import Path

from rca.core.spec import REPO_ROOT, get_spec
from rca.corpus.audit import audit, summarize, write_log
from rca.corpus.author import write_drafts
from rca.corpus.cardreview import write_sheet
from rca.corpus.check import check
from rca.corpus.generate import generate_cards
from rca.corpus.llm import ChatClient, NotConfigured
from rca.corpus.narrate import narrate_cards
from rca.corpus.promote import promote
from rca.corpus.review import write_review_pack


def main() -> int:
    parser = argparse.ArgumentParser(description="Draft/check the corpus; NOT the retrieval index")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--author", action="store_true", help="write deterministic synthetic drafts without overwriting edits")
    group.add_argument("--check", action="store_true", help="check draft corpus")
    group.add_argument("--audit", action="store_true", help="semantic audit of scripted records (corpus/AUDIT_GUIDELINES.md)")
    group.add_argument("--gen-cards", action="store_true", help="LLM-write draft fact cards (needs CORPUS_LLM_* env vars)")
    group.add_argument("--narrate", action="store_true", help="LLM-write incident records from the cards in --cards-dir into --staging-dir (needs CORPUS_LLM_* env vars)")
    group.add_argument("--promote-narrated", action="store_true", help="replace scripted records with the staged model-written ones that keep the whole corpus valid")
    group.add_argument("--cards-sheet", type=Path, metavar="OUTPUT", help="write a readable review sheet for the cards in --cards-dir")
    group.add_argument("--review-pack", type=Path, metavar="OUTPUT", help="write an unsigned human review pack")
    parser.add_argument("--root", type=Path, default=REPO_ROOT / "corpus")
    parser.add_argument("--audit-log", type=Path, help="with --audit: write per-record findings as JSON")
    parser.add_argument("--limit", type=int, default=30, help="with --gen-cards: how many cards (stratified)")
    parser.add_argument("--ids", help="with --gen-cards: comma-separated card ids to generate instead of a stratified --limit, e.g. inc-0003,inc-0193")
    parser.add_argument("--cards-dir", type=Path, default=REPO_ROOT / "corpus" / "cards")
    parser.add_argument("--staging-dir", type=Path, default=REPO_ROOT / "build" / "narrated", help="with --narrate/--promote-narrated: where model-written records are staged (outside corpus/)")
    parser.add_argument("--force", action="store_true", help="with --gen-cards/--narrate: overwrite existing output")
    parser.add_argument("--replace-scripted", action="store_true", help="with --author: re-render scripted incident records (reference docs stay protected)")
    parser.add_argument("--require-handwritten", action="store_true", help="require all 50 team-written records")
    args = parser.parse_args()
    spec = get_spec()
    if args.author:
        write_drafts(args.root, spec, replace_scripted=args.replace_scripted)
        return 0
    if args.cards_sheet:
        print(f"{write_sheet(spec, args.cards_dir, args.cards_sheet)} cards written to {args.cards_sheet}")
        return 0
    if args.gen_cards:
        try:
            chat = ChatClient.from_env()
        except NotConfigured as error:
            parser.error(str(error))
        try:
            results = generate_cards(spec, chat, args.cards_dir, limit=args.limit, force=args.force, ids=args.ids.split(",") if args.ids else None)
        except ValueError as error:
            parser.error(str(error))
        written = sum(r.status == "written" for r in results)
        counts = {s: sum(r.status == s for r in results) for s in ("rejected", "error", "skipped")}
        print(f"{written} written, {counts['rejected']} rejected, {counts['error']} endpoint errors, {counts['skipped']} skipped")
        return int(bool(counts["rejected"] or counts["error"]))
    if args.narrate:
        try:
            chat = ChatClient.from_env()
        except NotConfigured as error:
            parser.error(str(error))
        try:
            results = narrate_cards(spec, chat, args.cards_dir, args.staging_dir, limit=args.limit, force=args.force, ids=args.ids.split(",") if args.ids else None)
        except ValueError as error:
            parser.error(str(error))
        written = sum(r.status == "written" for r in results)
        counts = {s: sum(r.status == s for r in results) for s in ("rejected", "error", "skipped")}
        print(f"{written} written to {args.staging_dir}, {counts['rejected']} rejected, {counts['error']} endpoint errors, {counts['skipped']} skipped")
        return int(bool(counts["rejected"] or counts["error"]))
    if args.promote_narrated:
        outcome = promote(spec, args.root, args.staging_dir)
        for problem in outcome.problems[:20]:
            print(f"cannot promote: {problem}")
        for identifier, why in outcome.kept.items():
            print(f"kept deterministic {identifier}: {why}")
        print(f"{len(outcome.promoted)} records replaced, {len(outcome.kept)} kept deterministic, {len(outcome.problems)} unattributed problems")
        return int(bool(outcome.problems))
    if args.audit:
        results = audit(args.root, spec)
        print(summarize(results))
        if args.audit_log:
            write_log(results, args.audit_log)
        return int(any(f.severity == "B" for findings in results.values() for f in findings))
    if args.review_pack:
        try:
            write_review_pack(args.root, spec, args.review_pack, spec_dir=REPO_ROOT / "spec")
        except FileExistsError:
            parser.error(f"review pack already exists: {args.review_pack}")
        return 0
    errors = check(args.root, spec, require_handwritten=args.require_handwritten)
    print("\n".join(errors) if errors else "Draft corpus passes structural checks; human review remains pending.")
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
