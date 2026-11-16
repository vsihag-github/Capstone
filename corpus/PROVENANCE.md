# Corpus provenance (draft)

- `records/scripted/inc-0001.md` … `inc-0450.md`: programmatically drafted by Shelly/code-puppy (AI-assisted) from `rca.corpus.facts.cards`, fixed seed 61026; one deterministic authoring batch, 2026-11-16. Synthetic scenario cards, **not** observed production incidents, **not** hand-written, **not** team-reviewed.
- `reference/*.md`: programmatically generated from `spec/*.toml` by the same agent on 2026-11-16. The facts tables are spec-derived; prose and runbook interpretation still require human review.
- `handwritten/hw-001.md` … `hw-050.md`: **not supplied**. The guide is a template only. Do not populate these files using an LLM or count them as authored until supplied independently by people.
- Specification SHA-256 at draft generation: `fd9deb14aedd9bbb65f4471a9e75eb3f361bbd4a1e90a7c055ace1160dfdf323` (calculated with `rca.corpus.facts.spec_hash(Path('spec'))`). The specification is still being edited in parallel; recalculate and record the git revision when freezing this corpus for evaluation. A spec change requires revalidation and potentially regenerating affected drafts.
- Review: no human review claimed; see `REVIEW.md`.
- Live evidence (text artifacts, metrics, tickets) is outside this offline corpus.
