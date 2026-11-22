# Corpus provenance (draft)

- `records/scripted/inc-0001.md` … `inc-0450.md`: programmatically drafted by Shelly/code-puppy (AI-assisted) from `rca.corpus.facts.cards`, fixed seed 61026; one deterministic authoring batch, 2026-11-16. Synthetic scenario cards, **not** observed production incidents, **not** hand-written, **not** team-reviewed.
- `reference/*.md`: programmatically generated from `spec/*.toml` by the same agent on 2026-11-16. The facts tables are spec-derived; prose and runbook interpretation still require human review.
- `handwritten/hw-001.md` … `hw-050.md`: **not supplied**. The guide is a template only. Do not populate these files using an LLM or count them as authored until supplied independently by people.
- Specification SHA-256 at draft generation: `fd9deb14aedd9bbb65f4471a9e75eb3f361bbd4a1e90a7c055ace1160dfdf323` (calculated with `rca.corpus.facts.spec_hash(Path('spec'))`). The specification is still being edited in parallel; recalculate and record the git revision when freezing this corpus for evaluation. A spec change requires revalidation and potentially regenerating affected drafts.
- Review: no human review claimed; see `REVIEW.md`.
- Live evidence (text artifacts, metrics, tickets) is outside this offline corpus.
- **Regenerated 22 Nov 2026** (corpus version `8382acd3...`): the 450 scripted records were rewritten by the corrected generator
  (`rca.corpus.facts`, `stories`, `author`, seed 61026 unchanged, specification unchanged) after a mentor call found that the reasons and
  the findings disagreed. Before: all 450 records had at least one inconsistency, 365 a blocker. After: 0 findings under
  `python -m rca.corpus.audit` (17 spec-derived rules) and the structural checker passes. Details: `docs/review/CORPUS_AUDIT.md`.
  Still synthetic, template-based and **not human-reviewed**.
- **Scaled to 1,000 records on 23 Nov 2026** (corpus version `72e4a826...`, 1,000 scripted + 23 reference = 1,023 documents; the Track B range is
  500-2,000). Same generator, seed and rules; `spec/documents.toml` mix 630 single / 150 multi / 120 inconclusive / 50 transient / 50 false-lead;
  change ids RC-1000..1999. 0 audit findings, structural checker passes. Measured limitation: the 1,000 records use only 665 distinct words and a
  third of their sentences are shared boilerplate, so retrieval on this corpus stays optimistic. The 50 hand-written records are out of scope.
