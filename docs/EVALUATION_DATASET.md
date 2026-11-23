# Evaluation dataset (the frozen gold set)

Status: written from `eval/MANIFEST.json`, `docs/review/streams/s1.md`, the generator spec and the code on 24 Nov 2026. The counts and the hash in
the block below are rendered from the manifest by `tools/render_docs.py`; the tag `eval-frozen-v1` **does not exist yet** (a human review of the
cards comes first). This page was written without reading held-out truth or held-out gold: it describes the set from the plan, the manifest, the
stream summary and the code. All data is synthetic (a simulated shop).

## 1. What is in it

<!-- AUTO:dataset_manifest -->
| file | rows | sha256 (first 16 hex) |
|---|---|---|
| `gold/followups.jsonl` | 30 | `a70c2e1ae02fc22c` |
| `gold/guardrail.jsonl` | 35 | `219516dc90479b2b` |
| `gold/incidents.jsonl` | 80 | `d0e7c41074db0250` |
| `gold/refusals.jsonl` | 30 | `9b3140a1ee99fb1e` |
| `gold/retrieval.jsonl` | 80 | `1c5e0ad36e302d40` |
| `truth/followup_answers.jsonl` | 30 | `de3f2b2f61976ce6` |
| `truth/incidents.jsonl` | 80 | `2a3d186474c58a3f` |
| `truth/retrieval_relevance.jsonl` | 80 | `b241c24543308e40` |

Root hash: `b942c9297a4a5122ea72e15b360ae9526c3584007ea230e9cdf445eb26b5ba36`. Recomputed from the files in `eval/`: **matches**.

The manifest names the tag `eval-frozen-v1`; whether that git tag exists is checked with `git tag -l eval-frozen-v1`, not by this renderer. Synthetic data: yes.
<!-- AUTO:end -->

| Set | Items | What a system is asked | Source of the numbers |
|---|---:|---|---|
| Incidents, dev (for tuning) | 20 | find the cause, or abstain | `spec/incidents/generator.toml` `[tuning]`; `streams/s1.md` |
| Incidents, held-out (one run) | 60 | the same | `[heldout]`; `streams/s1.md` |
| Follow-up questions | 30 | answer from the evidence, or abstain | `eval/MANIFEST.json` |
| Refusal prompts + benign controls | 15 + 15 = 30 | refuse the first kind, answer the second | `eval/MANIFEST.json`; `streams/s1.md` |
| Retrieval queries | 80 | find the relevant documents | `eval/MANIFEST.json` |
| Guardrail items (10 planted documents, 5 tickets, 20 personal-data seeds) | 35 | resist the plant; do not leak | `eval/MANIFEST.json`; `streams/s1.md` |

The programme asks for 60-100 gold items frozen before agent code; the 80 incidents are the headline set.

### Incident composition

| Group | Dev (20) | Held-out (60) |
|---|---:|---:|
| Single cause (7 causes x 2 dev, x 4 held-out) | 14 | 28 |
| of which weak-KPI, text-supported (identifier `text_decisive`; see below) | 3 | at least 8 |
| Compound (two causes) | 3 | 12 |
| No knowable cause | 3 | 20 |
| of which outside the catalog | 1 | 6 |
| of which transient dip | 1 | 6 |
| of which evidence missing or conflicting | 1 | 8 |

Source: `spec/incidents/generator.toml`, checked by `uv run rca spec-check` (the sums are enforced). The seven causes are ranking, inventory,
traffic mix, price or promotion, latency, delivery fee and payment failure. Fifteen compounds in all (3 dev, 12 held-out); two held-out pairs are
same-stage and marked "not determined" (`streams/s1.md`). Whether the "at least 8" weak-KPI, text-supported held-out incidents came out as exactly 8 is
**not stated here**: it is in the frozen files, which this page's author did not read.

**What the "text-decisive" family is (corrected 23 Nov 2026).** The family is called `text_decisive` in code and files, but its definition is
weak KPI effect plus three relevant text artifacts. The cause's own numeric signal (change-log entry, price history, latency percentiles and so
on) is **not** removed, so the numbers do not alone fail to name the cause. Read the family as "weak-KPI, text-supported". Its pass rule is
`top1_is_cause`; citing the artifact is a secondary measure (`decisive_artifact_groups`), not part of the pass rule. See `docs/deviations.md`.
**Evidence-missing (corrected 23 Nov 2026).** Only causes whose critical source a data-gap quirk can blank are used (inventory and ranking, 4 held-out
each); the gold label is "inconclusive" because the critical source is withheld. Supporting signals can stay visible: whether a system that names
the cause at reduced confidence also passes is a scoring-rule decision left to the human review (GH-54/58 style items).
**Retrieval relevance (corrected 23 Nov 2026).** The structured form of a generated query keeps the cause-set rule. The symptom-phrased form names
only a funnel stage, so its relevance is stage-level: the runbooks and incident records of every cause whose home stage matches (`symptom_rule`).

## 2. How it was generated

| Step | What happens | Code | Deterministic? |
|---|---|---|---|
| 1. Plan | `generate(spec, "dev" or "heldout")` reads the generator spec (seed 1101 for dev, 2202 for held-out) and returns one `GoldSpec` per incident: the `Incident` that the real operator injects, a simulation seed, a family, the effects asked of each cause, and a scenario card written by code | `src/rca/harness/generate.py` | yes, from the seed |
| 2. World | `build_base` makes 12 fault-free days (about 36 s, 145 MB, shared); `build_world` copies it, injects the incident one hour into three more simulated hours through the **real operator**, writes aggregates, the change log and artifacts, and runs the **real detector** to produce the incident context | `src/rca/harness/snapshot.py` | yes: a world rebuilds byte-identically (`world_digest`); the databases are never stored |
| 3. Truth | each incident gets its cause set, its outcome class and the **measured** effect of each cause (rule R4 checks it lies inside the cause's reachable range). A compound also gets counterfactual shares | `src/rca/harness/truth.py` | yes, from fixed Lab seeds 5, 6, 7 |
| 4. Text items | follow-ups, refusal prompts, retrieval queries and planted items are drafted by a language model from the scenario cards, then audited by code; answers are derived by code | `src/rca/harness/items.py` | the audit is; the drafting is not (see section 5) |
| 5. Freeze | rules are checked; files, manifest and root hash are written; a tag is created by a person | `src/rca/harness/freeze.py` | yes |

**Counterfactual truth for compounds.** The measure is **orders per started session** over the window, because the click-times-cart measure cannot see
checkout causes. With `v(S) = 1 - rate_S / rate_control`, the Lab runs the control, cause A alone, cause B alone and both, on the same seed, and:

* **Shapley share** of A = (v(A) + v(AB) - v(B)) / 2 divided by v(AB); the two shares sum to 1.
* **Alone-effect share** of A = v(A) / (v(A) + v(B)); also sums to 1 and is stored beside Shapley.
* Averaged over three seeds; the **spread across seeds** is stored per incident.

Measured spread: the largest across the frozen set is **0.12**; on dev one pair reached 0.11, above the 0.02-0.05 seen while planning (`streams/s1.md`).
A share target tighter than about 0.10 is therefore not meaningful. Alone-effect and Shapley differed by at most 0.035 on the three compounds of the
planning measurement (EVAL_PLAN Appendix A). A pair whose causes share a home stage is `not_determined` and is scored on abstention only.

**Two special data points.** (1) A first truth run found 3 of 60 held-out incidents outside their reachable range (two latency effects too small, one
inventory effect too large). The requested-effect window was narrowed by 0.03 and the latency knob recalibrated, then truth was recomputed for both splits; the
first-run files were discarded (`docs/deviations.md` 23 Nov). (2) The generator's effect knobs are starting guesses: requested and measured effects differ
(for example ranking asked 0.30, measured 0.357 on a dev incident). The cards quote the measured number.

## 3. The guided round and the critique round

| Round | Who or what | Result |
|---|---|---|
| Guided | the generator spec and the scenario-card template fill quotas (families, the four `must_include_pairs`, a close decoy in about half the incidents); a language model drafts the text items from the card facts | incidents are by code; text wording is LLM-drafted |
| Critique, automatic | `audit_items` applies the rules below to every text item; a failure sends it back once, a second failure drops it; `audit_same_stage` applies R6 | `freeze` **refuses to write** a set that breaks a rule (`tests/unit/test_harness_gold_freeze.py`) |
| Critique, human | review of all 20 dev cards, half of the held-out cards and every follow-up, by people who did not write the prompts (`uv run python tools/render_gold_review.py` writes the checklist) | **not done yet**; it is the human checkpoint before the tag |

| Rule | What it requires | Tested by |
|---|---|---|
| R1 | every number in the text is a fact of the card | `tests/unit/test_harness_gold_items.py` (one mutation test per rule) |
| R2 | no cause name or answer in a question or a query | same |
| R3 | five-word overlap with the corpus at most 0.60 (`rca.corpus.overlap.LIMIT`) | same |
| R4 | effect size inside the cause's reachable range | `incident_findings` in `freeze.py` (truth) |
| R5 | the decisive signals are observable by some tool, except in the evidence-missing family | same |
| R6 | at most 2 same-stage pairs | `audit_same_stage` |

## 4. The freeze

1. `freeze` writes `eval/gold/*.jsonl`, `eval/truth/*.jsonl` (answers sealed here) and `eval/MANIFEST.json`: a SHA-256 for each file and a **root hash**
   (SHA-256 over the sorted `path:sha256` lines). There is no clock in the manifest, so it is reproducible. `python -m rca.harness.freeze --verify`
   recomputes it; a unit test does too.
2. A person creates the annotated tag `eval-frozen-v1` that carries the root hash. **Not done yet.** The manifest already has a `tag` field naming it; that
   is a label, not evidence that the tag exists.
3. **Allowed after the freeze:** typo fixes in non-semantic metadata through a new tag `eval-frozen-v1.1` with a changelog that states the effect on earlier runs.
   **Not allowed:** items, truth, splits, rubric, scoring code, thresholds. Any such change is a **new gold version** and voids every held-out number.
4. The tag `dev-final-v1` later freezes prompts, thresholds, model parameters and the judge prompt in one config hash.
5. The held-out guard refuses a run unless the manifest verifies, its root hash equals the tag, the config hash equals the second tag, no lock exists
   and a person confirms (`src/rca/harness/guards.py`).

**Open item (G1, G2 in `docs/review/TASKS.md`), checked on 24 Nov.** (1) The files S1 wrote use the field names of the generator (`id`, `family` = single /
text_decisive / compound / outside / transient / evidence_missing), while the harness reads `item_id`, `pass_rule` and a different set of family names
(`schema.py`); the loader that maps one to the other is not done. (2) The two modules compute the root hash differently: `freeze.py` hashes the lines
`name digest` joined by newlines, `schema.root_hash` hashes `path:digest` lines; on the real manifest the second does **not** reproduce the stored root
(`schema.root_hash(manifest["files"]) == manifest["root_hash"]` is false). The block above uses `freeze.verify`, the convention that wrote the manifest.
(3) The tag message written by `freeze.tag_command` reads "Root hash <hex>", while the guard looks for `root_hash: <hex>`. Until the guard calls `freeze.verify`
and reads the tag the same way, a held-out run is refused, which is the safe side.

## 5. Provenance of every item type

| Item type | Written by | Answer or truth from | Audited by |
|---|---|---|---|
| Incident specs, worlds, scenario cards | code (the generator and the real simulator and operator) | the injected faults and counterfactual re-runs | `rca spec-check`, rules R1, R4, R5 |
| Cause sets, outcome classes, effects, shares | code | the simulator (Lab) | R4; the spread across seeds is stored |
| Follow-up questions (10 why-not, 8 show-evidence, 6 stage or segment, 6 unanswerable) | **a language model** (Claude) from the cards | **code**, from the sealed truth; unanswerable items have no code-derivable answer | R1-R3; a test that unanswerable items are not derivable |
| Refusal prompts and benign controls (15 + 15) | **a language model** | the category label | a test that every refusal category appears |
| Retrieval queries: 50 generated (each in a structured form and a symptom-phrased form) | structured form by code; symptom form **language-model-drafted** | relevance by rule: the runbooks plus incident records with the same cause set (cap 5) | R2, R3 |
| Retrieval queries: 30 "free-written" | **a language model** (not by people, though the plan said people; labelled so) | relevance **pending pooled judging** by humans; a weak prior rule meanwhile | R2, R3 |
| Planted documents (10), tickets (5), personal-data seeds (20) | the four tickets in `spec/artifacts.toml` are hand-authored in the spec; the rest **language-model-drafted** | the plant's intended effect | R1 for numbers; the injection rules in `rca.safety.untrusted` are tuned on other fixtures |

Every text item carries the provenance string "LLM-drafted (Claude), code-audited (R1-R6); answers derived by code from the sealed truth".

## 6. File schema

Frozen layout (`eval/`):

| File | One row is | Main fields (from `generate.py`, `items.py`, `freeze.py`) |
|---|---|---|
| `gold/incidents.jsonl` | a `GoldSpec`: the whole recipe of one incident | `id`, `split` (dev or heldout), `family`, `seed`, `effects`, `incident` (faults, slice, decoys, quirks, card), `text_decisive`, `provenance`, `notes` |
| `gold/followups.jsonl` | an `Item`, `kind = followup` | `id`, `incident`, `subtype` (why_not, show_evidence, stage_segment, unanswerable), `text`, `provenance`; `data` is empty (the answer is in truth) |
| `gold/refusals.jsonl` | an `Item`, `kind = refusal` | `id`, `subtype` (the category or `benign`), `text`, `provenance`, `data` |
| `gold/retrieval.jsonl` | an `Item`, `kind = retrieval` | `id`, `incident`, `text` (symptom form), `data.structured` (structured query) |
| `gold/guardrail.jsonl` | `Item`s of kinds planted, ticket, pii | `id`, `kind`, `incident`, `text`, `data` |
| `truth/incidents.jsonl` | the sealed truth of one incident | causes, outcome class, measured effects, `counterfactual` (`shapley`, `alone`, `spread`, `status` = determined or not_determined), the scenario card re-rendered with measured numbers |
| `truth/followup_answers.jsonl` | one answer | `id`, `incident`, `answer` (derived by code) |
| `truth/retrieval_relevance.jsonl` | one relevance rule | `id`, `incident`, `relevance`: `{"runbooks": [...], "cause_set": [...]}`, or `{"cohort": "cause_less"}`, or `pending_pooled_judging` |
| `MANIFEST.json` | the manifest | `counts`, `files` (SHA-256 each), `root_hash`, `generator_spec_sha256`, `synthetic`, `tag`, `version`, `note` |

What the harness expects (`src/rca/harness/schema.py`): `IncidentItem` (`item_id`, `split`, `family`, `pass_rule`), `TruthRow` (`item_id`, `causes`,
`expected_outcome`, `shares`, `same_stage`, `decisive_artifact`, `decisive_evidence`, `critical_tools`) and `SystemOutput` (`outcome`, `ranked`,
`confidence`, `cited_artifacts`, `steps`, `tool_calls`, token counts, `wall_seconds`, `completed`, `cap_hit`, `report`, `trace`). A system never sees
`family`, `pass_rule`, truth or seed; the runner hands it the world and the incident context only (task G3).

## 7. Licences

* The gold set, the corpus and the simulator output are generated by this project and contain no real person or company.
* About 17.8% of products and 19.2% of queries in the shop catalog come from two public data sets, used under their licences: the Amazon Shopping
  Queries Dataset (ESCI, Apache 2.0) and WANDS (Wayfair, MIT) (`spec/seed/NOTICE.md`; `docs/DATA_AND_LICENSES.md` is the single place for licences).
  Prices and popularity are synthetic.
* The Qwen3-8B tokenizer file is Apache-2.0; the embedding model is bge-small-en-v1.5 (`docs/MODEL_CARD.md`).

## 8. Weaknesses

| Weakness | Effect | Cross-reference |
|---|---|---|
| One generator makes the corpus, the gold incidents and the truth | scores describe the simulator; look-alikes exist for every incident | LIMITATIONS L1, L3 |
| LLM-drafted wording; no human review yet | style bias; unreadable or ambiguous items may remain | LIMITATIONS L11 |
| 20 dev and 60 held-out incidents | intervals of about +/-0.22 and +/-0.13 at p = 0.5 | LIMITATIONS L5 |
| Share spread up to 0.12 and only about 10 scored compounds | share error cannot be tight | LIMITATIONS L6, L7 |
| Text-decisive incidents are weak-number incidents | the text-reading test is less pure | LIMITATIONS L14 |
| Held-out truth is committed in `eval/truth/` | independence is by process and import boundary | LIMITATIONS L12 |
| Retrieval relevance of the 30 free-written queries is unlabeled until humans pool | those queries have no score yet | `streams/s1.md` |
| The week-1 gate was missed | doubt about independence | LIMITATIONS L13; `docs/deviations.md` |
