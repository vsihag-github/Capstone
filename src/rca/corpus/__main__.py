"""Standalone offline corpus author/check/review entry point; does not modify the shop CLI."""

import argparse
from pathlib import Path

from rca.core.spec import REPO_ROOT, get_spec
from rca.corpus.audit import audit, summarize, write_log
from rca.corpus.author import write_drafts
from rca.corpus.check import check
from rca.corpus.review import write_review_pack


def main() -> int:
    parser = argparse.ArgumentParser(description="Draft/check the corpus; NOT the retrieval index")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--author", action="store_true", help="write deterministic synthetic drafts without overwriting edits")
    group.add_argument("--check", action="store_true", help="check draft corpus")
    group.add_argument("--audit", action="store_true", help="semantic audit of scripted records (corpus/AUDIT_GUIDELINES.md)")
    group.add_argument("--review-pack", type=Path, metavar="OUTPUT", help="write an unsigned human review pack")
    parser.add_argument("--root", type=Path, default=REPO_ROOT / "corpus")
    parser.add_argument("--audit-log", type=Path, help="with --audit: write per-record findings as JSON")
    parser.add_argument("--require-handwritten", action="store_true", help="require all 50 team-written records")
    args = parser.parse_args()
    spec = get_spec()
    if args.author:
        write_drafts(args.root, spec)
        return 0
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
