# Audit of the 450 scripted incident records (`corpus/records/scripted/inc-*.md`)

Date: 22 Nov 2026. Trigger: in a call the mentor found that the reason analysis and the findings in the records did not agree.
Scope: the 450 synthetic records. These are the corpus of past incidents the retrieval tool searches; they are **not** the frozen
evaluation set (see "What this is and is not" below).

## Result in one line

All 450 records had at least one defect; 365 had a blocker (a numeric or logical contradiction). After the fix, **0 of 450 have a
finding**, the structural checker passes, and the audit is now a unit-tested module that runs on any future set (including 1,000 records).

## What was wrong (first run, against the committed records)

| Rule | Severity | Records | What it caught | Example (before) |
|---|---|---:|---|---|
| A1 | blocker | 365 | Baseline is not the baseline of the stage named | `inc-0001`: checkout completion "baseline 8.8%"; the shop's is 88% (the generator drew 7.5-11.5% for every stage) |
| A6 | blocker | 48 | Corrective action missing or wrong for a cause | `inc-0019`: ranking + price/promo, only `price_promo_restore` listed |
| A12 | blocker | 45 | A cause "ruled out because its stage was absent" shares the stage that fell | `inc-0004`: price/promo ruled out although checkout completion (its stage too) fell |
| A9 | high | 360 | The root cause is never stated; the summary only says the cause "was considered" | `inc-0001`: "payment failure was considered" |
| A13 | high | 360 | Slice impossible for the cause: every record was one category, one device and one query type | `inc-0001`: a payment-route failure "limited to iOS and tail searches" |
| A10 | high | 126 | Text claims a change/update/rollout for causes that leave none (payment route failure, no-cause cases) | `inc-0001`: "around an update" |
| A11 | high | 90 | Garbled reason text for inconclusive and transient cases | "the scenario started when the available evidence did not identify a supported catalog mechanism" |
| A7 | high | 44 | Setting is the placeholder knob name, not a real setting | every ranking record: `ranker_setting` |
| A3 | high | 36 | Effect size the cause cannot reach (spec reachable range) | `inc-0002`: price/promo 41% (max 40%) |
| A5 | high | 60 | Second cause of a multi-cause record has no stage, setting or numbers | all 60 multi records |
| A14 | medium | 159 | Time to detect inconsistent with the tuned detector | `inc-0007`: 117 minutes for a 38% fall (detector: about 15-40) |
| A16 | medium | 13 | Duplicate facts tables | |
| A2, A4, A8, A15 | | 0 | Arithmetic, stage-vs-cause, outcome-vs-kind, severity were already consistent | |

Root causes in the generator (`facts.py`, `author.py` before this change): one baseline range for all stages; effect size, slice and
setting drawn independently of the cause; the second cause of a pair stored only as a sentence; the "ruled out" cause drawn at random;
wording built from random synonym swaps rather than from one story per cause.

## What changed

- `rca/corpus/rules.py`: spec-derived facts shared by generator and audit (stage baselines from `spec/shop.toml`, the stage each cause
  moves, reachable effect size from `spec/causes.toml`, a detection-time model fitted to `docs/detector-tuning.md`).
- `rca/corpus/facts.py`: cards built so facts are consistent by construction (stage-correct baselines; effect inside the cause's range;
  slice the cause can have; real ranker setting; a second cause with its own stage, numbers, setting and action; a decoy that really
  does not move the stage that fell; uniqueness of the facts table).
- `rca/corpus/stories.py` and `author.py`: **one story per cause** (what happened, why it moved the stage, what the evidence showed)
  with several paraphrases of each, so the reason and the finding of a record come from the same entry and cannot disagree. The
  summary now states the root cause outright; a cause that leaves no change in the log says so.
- `rca/corpus/overlap.py` and `render_all`: the checker's five-word-overlap rule is applied while rendering, so the set passes by
  construction and stays deterministic.
- `rca/corpus/audit.py` (`python -m rca.corpus.audit`): 17 rules (A1-A17), each with a mutation test in
  `tests/unit/test_corpus_audit.py` proving it can fail. A17 was added during the fix: the KPI is click share x add-to-cart per click,
  so a click- or cart-stage fall cannot sit beside a smaller KPI fall. That rules out pairing a traffic-mix cause (a KPI fall) with a
  click- or cart-stage cause in this corpus (such pairs belong in the evaluation set, where simulator truth settles the shares).

## Retrieval numbers changed (and why they must not be read as a regression)

Leave-one-out evaluation on 50 scripted records (`python -m rca.rag.evaluate`, seed 42), hit = a different, older incident sharing at
least one cause is in the top k:

| | hit@3 before | hit@3 after | hit@5 before | hit@5 after |
|---|---:|---:|---:|---:|
| keyword | 0.68 | 0.58 | 0.74 | 0.68 |
| vector | 0.70 | 0.66 | 0.72 | 0.68 |
| hybrid | 0.72 | 0.56 | 0.74 | 0.66 |

With n = 50 a single difference of 0.10 is about five records and within noise, so no ranking of the three modes is supported before or
after. The earlier numbers were measured on records whose facts contradicted their stage and whose slices were arbitrary, so they are
retired. What can be said: the evaluation query is only structured fields (categories, devices, query types, stage, change percent,
date), and now that shop-wide causes list every category and device, those fields no longer separate records of different causes;
the stage is the only strong cue, and several causes share a stage. The next evaluation should add precision@k and MRR, a larger
sample, and queries that carry symptoms the way the investigator will phrase them.

## What this is and is not

- These are the **retrieval corpus** (past incidents the agent may consult as hints). They are consistent with the specification and
  with each other, but they are generated from templates: they carry no information a human has not put in the specification, and
  `corpus/REVIEW.md` is still unsigned. They are not independent evidence of retrieval quality, and they are not the 60-100 item
  frozen gold set the programme requires.
- The audit checks consistency with the specification. It cannot judge realism; a human reviewer still has to (the 45-record review
  pack: `python -m rca.corpus --review-pack`).

## Scaling to 1,000

Programme limit: 500-2,000 documents, so 1,000 incidents plus 23 reference documents fits. Blockers and plan:

1. `spec/documents.toml`: `change_ids.scripted = [1000, 1499]` holds 500 ids and the generator refuses more. Widen it (for example
   `[1000, 1999]` and move `hand_written` to `[2000, 2099]`); the shop-fault range 9000-9999 is unaffected. Update the count, the mix
   (single / multi / inconclusive / transient / false lead) and the tests that pin 450.
2. Whole-shop causes have no slice variation, so with about 90 records per cause the variety must come from effect size, date,
   setting, baseline and wording. The facts-uniqueness guarantee holds (41 sizes x about 20 baselines); the paraphrase pools in
   `stories.py` are too small for 1,000 records under the five-word-overlap rule and need to grow.
3. Do not just multiply templates. Recommended: generate the narrative with the hosted Qwen3-8B under **guided generation plus a
   critique round**: the model rewrites a record from its card; `rca.corpus.audit`, the numbers check (every number in the text is a
   fact) and the overlap rule act as the critic; a failing rewrite is retried once, then falls back to the template. That adds real
   linguistic variety, keeps every fact fixed, and gives the mentor's "guided, then critique" process a concrete, measured form
   (acceptance rate per rule). It needs the endpoint check to pass first.
4. Keep the evaluation set separate: ids, causes and slices never overlap with these records (`spec/incidents/generator.toml`).
