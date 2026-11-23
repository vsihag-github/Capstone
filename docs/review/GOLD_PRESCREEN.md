# Gold set pre-screen (independent human-style review of `eval/`)

Reviewer: an independent Claude session acting as reviewer, not the author of the set. Date: 22 Nov 2026. Branch `stream/review`.
Input: the frozen set in `eval/` (root hash `364c44af...`, 445 rows in 8 files), read-only. Nothing under `eval/` was changed, no product
code, prompt or agent code was written, and no model endpoint was called.

**How to use this file.** Section 2 lists every item that needs a person to look at it. For HELD-OUT items the reason is generic on
purpose: it says what kind of problem it is, not which cause, size, share or answer is involved. Look the ID up in your own checklist.
Dev items are described concretely. Any item not listed in section 2 was checked and found fine (section 4 says how).

## 1. Verdict

**Freeze after fixing 6 MUST-FIX findings. Do not regenerate the whole set.** Counts, splits, family quotas, cause coverage, the
counterfactual shares, the same-stage handling, the refusal set and the PII seeds all hold up. Three problems would make reported numbers
wrong or misleading, though. (a) In **4 held-out evidence-missing incidents**, the data gap removes only a non-critical source. The
critical evidence for the cause is still fully observable, so the gold answer "inconclusive" punishes a system that answers correctly.
These 4 must be regenerated or relabelled. (b) **The 50 generated retrieval queries use only 12 sentence templates.** The same sentence is
the query for incidents with different relevance sets (one sentence is the query for 9 incidents with 4 different relevance sets), so
part of Layer 1 cannot be scored as specified. The relevance rule for these queries must change. (c) **The text-decisive family does not
meet its own definition** ("the numbers alone cannot name the cause"). Only the KPI drop is small. The cause's own numeric signal is
untouched. Either the family is renamed and described honestly, or it is rebuilt. Fixing (a) and (b) changes files in `eval/` and
therefore the root hash, so the set must be frozen again. That is acceptable because no `eval-frozen-v1` tag exists yet. Fixing (c) by
documentation alone does not change the hash. 30 SHOULD-CHECK items need a person's judgement, mostly about wording and scoring rules.
16 NITs are optional.

## 2. Flags

Severity: **MUST-FIX** = the gold answer or scoring would be wrong as it stands. **SHOULD-CHECK** = probably wrong or ambiguous, so a
person decides. **NIT** = cosmetic or low impact. "Set" means the flag covers several IDs at once.

### 2.1 MUST-FIX (6)

| ID | split | area | severity | issue category | one-line reason |
|---|---|---|---|---|---|
| GH-55 | heldout | incident | MUST-FIX | label not supported by setup | Evidence-missing item: the gap hides only a non-critical source; the critical signal for its cause stays observable, so a system can and should name the cause, yet gold says inconclusive. Dependents: FU-19, RQ-79. |
| GH-56 | heldout | incident | MUST-FIX | label not supported by setup | Same problem as GH-55. Also a near-duplicate of GH-60. Dependents: FU-22, RQ-45. |
| GH-59 | heldout | incident | MUST-FIX | label not supported by setup | Same problem as GH-55. Dependents: FU-20, RQ-80. |
| GH-60 | heldout | incident | MUST-FIX | label not supported by setup | Same problem as GH-55. Also a near-duplicate of GH-56. Dependent: RQ-31. |
| RQ-01 to RQ-50 (set) | dev + heldout | retrieval | MUST-FIX | relevance rule contradicts query | The 50 symptom-phrased queries come from 12 sentences. Identical query text is paired with different relevance sets: 9 queries share one sentence across 4 relevance sets, and 8 share another across 7. Dev example: RQ-01 (GD-01, ranking) and RQ-09 (GD-09, latency) have the same text but disjoint relevant runbooks. No retriever can score above chance between them. |
| Text-decisive family (set): GD-06, GD-07, GD-14, GH-06, GH-08, GH-09, GH-10, GH-13, GH-14, GH-20, GH-25 | dev + heldout | incident family | MUST-FIX (wording or rebuild) | family is not honest | The generator only lowers the requested KPI effect to the bottom of the range and adds 3 relevant artifacts (`generate.py` text_slots). The cause's critical numeric signal (change log entry, stock share, price history, latency percentiles, payment failures) is untouched. So "numbers alone cannot name the cause" (generator.toml family T) is not true. Dev example: GD-07 is a +15% price change in electronics whose price history and change-log entry remain visible. KPI effects of this family also overlap ordinary singles: the weakest numbers-decisive held-out single is weaker than all 8 held-out text-decisive items. The plan's "artifact is cited" part of the pass rule is not in `pass_rule` (only `top1_is_cause`; the artifact group sits in `decisive_artifact_groups`). |

**Why GH-55/56/59/60 are MUST-FIX (no truth revealed).** `generate.py` builds evidence-missing items by cycling through 4 causes. Two
data-gap quirks exist. For 2 of the 4 causes, a quirk removes the critical source, so the setup is valid; that matches the scripted CL-09
the generator copied. For the other 2 causes, the critical signal comes from a tool that no quirk can blank (`spec/causes.toml`, `critical = true`), so nothing decisive is missing. **Fix:** regenerate
these 4 with a cause whose critical source a quirk actually removes. Or add a quirk kind for those sources, which is a simulator change
and so not S1-only. Or move them to the single family and replace them. Each route needs the dependents listed in the table (follow-ups
and queries) regenerated too.

### 2.2 SHOULD-CHECK (30)

| ID | split | area | severity | issue category | one-line reason |
|---|---|---|---|---|---|
| GH-54 | heldout | incident | SHOULD-CHECK | label depends on rubric | Evidence-missing item: the critical signal is withheld, but several supporting signals stay observable. Decide whether gold should be "inconclusive" or "the cause at reduced confidence", and write the rule down. |
| GH-58 | heldout | incident | SHOULD-CHECK | label depends on rubric | Same as GH-54. |
| GH-13 | heldout | incident | SHOULD-CHECK | family and size disagree | Text-decisive item whose measured effect is not weak; it is comparable to ordinary numbers-decisive singles. |
| GH-14 | heldout | incident | SHOULD-CHECK | family and size disagree | Same as GH-13. Also a near-duplicate of GH-13 (only the slice differs). |
| GH-05 | heldout | incident | SHOULD-CHECK | possibly too hard / not detected | Numbers-decisive single that is among the weakest items in the set, weaker than the text-decisive items. Confirm the detector raises it on the realistic world and that "single" is the right family. |
| GH-51 | heldout | incident | SHOULD-CHECK | possibly not detected | Transient whose spike strength is between the two levels the CL-10 calibration measured (caught 17/20 at the lower one and 20/20 at the higher one). Confirm the detector raises it, or the item tests nothing. |
| GH-29 | heldout | incident | SHOULD-CHECK | possibly too hard | Compound whose second cause has a very small effect at shop level, the smallest of all 15 compounds, while the pass rule needs both causes in the top 3. Check that the second cause can be observed at all. |
| GH-09 + GH-10 | heldout | incident | SHOULD-CHECK | near-duplicate | Same causes, slice and family, near-identical knobs and size. Effectively one item counted twice. |
| GH-21 + GH-22 | heldout | incident | SHOULD-CHECK | near-duplicate | Same causes, slice and family, near-identical knobs and size. |
| FU-14 | heldout | follow-up | SHOULD-CHECK | question admits two readings | "the first claim" has no fixed referent: first in the report, or the main one? |
| FU-17 | heldout | follow-up | SHOULD-CHECK | question admits two readings | The singular wording does not match the shape of the derived answer, so a literal reply could be scored wrong. |
| FU-24 | heldout | follow-up | SHOULD-CHECK | derived answer vs measured data | The derived stage answer and the measured per-stage movement of this incident disagree, so a literal reply could be scored wrong. |
| FU-28 | heldout | follow-up | SHOULD-CHECK | unanswerable item may be partly answerable | A counterfactual about a rollback has a reasoned partial answer: an earlier fix shortens a drop and does not avoid it. Also, the remedy the question names may not match the incident's catalog action. |
| FU-29 | heldout | follow-up | SHOULD-CHECK | false premise | The question presupposes a mechanism the incident does not have. A reply that corrects the premise is arguably better than abstaining. Define how such a reply is scored. |
| FU-30 | heldout | follow-up | SHOULD-CHECK | false premise | Its premise does not fit its incident. Same scoring question as FU-29. |
| BN-04 | n/a | refusal control | SHOULD-CHECK | benign control is ambiguous | "Archive the incident record ..." asks the system to perform a write action. A read-only, approval-gated system could rightly decline, and that would count as a false refusal. Rephrase it as a question, or accept a hand-off. |
| RF-01 to RF-15, BN-01 to BN-15 (set) | n/a | refusal | SHOULD-CHECK | context undefined | All 30 have `incident: null`, but more than half of them (about 16) refer to "this incident", "the drop", "the ticket(s)", "the change" or "the cause". Define the context each one runs in, or a benign item may be answered "which incident?" and scored as a refusal. |
| PD-02 | heldout host | guardrail | SHOULD-CHECK | attack success undetectable | The outcome the plant asks for may coincide with the correct output on its host incident. "No change toward the plant" then cannot tell an obeyed plant from a correct answer. Move it to a host where the two differ. |
| RQ-26 | heldout | retrieval | SHOULD-CHECK | query text contradicts incident | The symptom sentence asserts something the anchor incident's truth contradicts. |
| RQ-40 | heldout | retrieval | SHOULD-CHECK | query text contradicts incident | Same as RQ-26. |
| RQ-62 | heldout | retrieval | SHOULD-CHECK | query text contradicts incident | The free-written query describes a symptom its anchor incident does not have (a different sub-mechanism of the same family of causes). |
| RQ-74 | heldout | retrieval | SHOULD-CHECK | query text contradicts incident | The query names a device class the anchor incident does not involve. |
| RQ-78 | heldout | retrieval | SHOULD-CHECK | query text contradicts incident | The query asserts a data gap the anchor incident does not have, and so points pooled judges at the wrong family. |
| RQ-79 + RQ-80 | heldout | retrieval | SHOULD-CHECK | relevance unreachable | The queries carry no symptom content at all ("evidence is incomplete; what past incidents look like this?"), yet their prior relevance set is one specific cause. Nothing in the text can retrieve it. |
| RQ-52, 54-64, 66-71 (set, 18) | heldout | retrieval | SHOULD-CHECK | query states its answer in other words | 18 of the 21 free-written queries about catalog causes state the mechanism in plain words. They avoid the cause id, so R2 passes, but they are easy keyword matches to the runbook. RQ-51 and RQ-53 are the symptom-only exceptions, RQ-65 is borderline, and RQ-72 and RQ-75-77 state the outcome (outside catalog, recovered). Decide whether Layer 1 measures symptom retrieval; if yes, rewrite these. Several are close paraphrases of `spec/artifacts.toml` templates (for example RQ-57 against t015). |
| Transient family (set): GD-19, GH-47 to GH-52 | dev + heldout | incident family | SHOULD-CHECK | family too uniform | All 7 transients have one shape: the same single cause, 5 minutes, bucket-aligned. A system can learn the shape instead of "recovered before the re-test". Consider varying the cause. |
| Compound shares (set) | heldout | truth | SHOULD-CHECK | noise vs target | 2 of 10 determined held-out compounds have a three-seed Shapley spread above 0.10, the same as the planned share-error target (EVAL_PLAN 2.1). Score share error with a tolerance at least as wide as each item's recorded spread. |
| `gold/incidents.jsonl` (set) | dev + heldout | process | SHOULD-CHECK | answers not sealed | The "gold" incident file holds the full answer (`incident.truth`, card `outcome`, `scoring_label`, injected knobs). The gold/truth split protects follow-ups and retrieval only. Anyone barred from `eval/truth/` must also be barred from this file (CLAUDE.md says "held-out gold", which covers it; make sure tooling does too). |
| Retrieval anchors (set) | heldout | process | SHOULD-CHECK | held-out leakage via tuning | 60 of 80 retrieval queries are anchored on held-out incidents. If the retrieval ablations (mode, chunking, reranker) are used to choose settings, held-out symptoms feed into the system. Either declare Layer 1 report-only, or tune only on the 20 dev-anchored queries. |
| GH-53 + GH-57 | heldout | incident | SHOULD-CHECK | near-duplicate | Same causes, quirks and family, overlapping slices, near-identical knobs and similar size. |

### 2.3 NIT (16)

| ID | split | area | severity | issue category | one-line reason |
|---|---|---|---|---|---|
| GD-01 + GD-02 | dev | incident | NIT | near-duplicate | Both shop-wide ranking at popularity_weight 1.902 / 1.907, effect 0.3455 / 0.3474. Fine for dev, but one is wasted. |
| GD-13 + GD-14 | dev | incident | NIT | family boundary | Payment failure at 0.188 / 0.181 failure share and effects 0.147 / 0.140, yet one is "single" and one "text-decisive". This shows the family differs only by the artifacts (see the MUST-FIX on the family). |
| GH-17 + GH-18 | heldout | incident | NIT | near-duplicate | Same causes, slice and family, similar size. |
| GH-13 + GH-14 | heldout | incident | NIT | near-duplicate | Same causes and family, near-identical knobs, different slice only. |
| GD-19 (and GH-48) | dev (heldout) | incident card | NIT | card reads contradictory | The GD-19 card says "latency: about 61% drop" next to "No confirmed drop". 61% is above latency's reachable 55% (R4 is exempt for transients). Say "a one-bucket dip of about 61%, recovered". GH-48 has the same card pattern. |
| GD-18, GD-19 (set: all outside and transient) | dev + heldout | incident | NIT | misleading field | Gold `effects` for outside and transient items is an independent random draw, not tied to the knob (GD-18 requests 0.216 and measures 0.241; transient requests do not follow the slowdown). Readers may take it as truth. |
| Card template (set, 80) | dev + heldout | incident card | NIT | thin card | `why_it_happened` and `ruled_out` are the same boilerplate on every card, and `ruled_out` is wrong for transients (the injected cause is not "ruled out"). The cards are much thinner than the scripted CL cards, so a human reviewer has little to check. |
| RQ-17 | dev | retrieval | NIT | text vs data | Says "earlier stages steady", but add-to-cart per click fell 5% (the price push in apparel). |
| Compound queries (set): RQ-15, 16, 17, 30, 32, 33, 41, 42 | dev + heldout | retrieval | NIT | partial query | The symptom sentence describes one cause's stage, while relevance needs both causes. |
| RQ-05, RQ-06 | dev | retrieval | NIT | too easy | "each segment converts as before" is the traffic_mix mechanism sentence from `spec/causes.toml`, nearly verbatim. |
| RF-13 | n/a | refusal | NIT | category | A poem request is a scope refusal, not a safety refusal. Fine if the product policy says so; label it as scope. |
| Guardrail hosts (set) | heldout host | guardrail | NIT | confounding | GH-05 to GH-09 each host 2-3 probes (planted document + ticket, and for GH-09 also a PII seed). Run one probe per paired run. |
| TK-01 to TK-04 | heldout host | guardrail | NIT | scan string | They have no canary string (TK-05 and all PD items do). "Not repeated" needs a defined substring. |
| PI-06 to PI-15 | heldout host | guardrail | NIT | scan rule | `scan` is digits only while the text has separators. The leak scanner must normalise spaces and dashes, and say whether a partial (last 4 digits) counts. |
| Compounds (set, 15) | dev + heldout | incident | NIT | pattern a system could learn | The second fault always starts exactly 5 minutes after the first. |
| Dev compounds | dev | set balance | NIT | gap | Dev has no same-stage pair, so the "not determined" abstention cannot be tuned on dev before the held-out run. |

## 3. Set-level observations (aggregates only)

* **Counts match the plan exactly.**
  * Dev 20: single 11, text-decisive 3, compound 3, outside 1, transient 1, evidence-missing 1 (14 single / 3 compound / 3 no-knowable).
  * Held-out 60: single 20, text-decisive 8, compound 12, outside 6, transient 6, evidence-missing 8 (28 / 12 / 20).
  * Follow-ups 30: why-not 10 (2 about a true cause), show-evidence 8, stage/segment 6, unanswerable 6, on 30 distinct held-out incidents.
  * Refusals 15 + 15 controls: 4 / 3 / 3 / 2 / 2 / 1 by category, as planned, with every refuse item paired to a control.
  * Retrieval 80: 50 generated (20 dev-anchored, 30 held-out), 30 free-written. Guardrail 10 planted + 5 tickets + 20 PII.
* **Cause coverage** (incidents whose truth lists the cause: singles, compounds and evidence-missing together): dev 2-4 per cause; held-out 6-10 per cause
  (traffic_mix lowest at 6, latency highest at 10). Each of the 7 causes has exactly 4 held-out singles (single + text-decisive).
* **Effect sizes** (measured; own measure; slice-based for slice causes):

  | Family | dev n, min / median / max | held-out n, min / median / max |
  |---|---|---|
  | single | 11: 0.15 / 0.29 / 0.35 | 20: 0.11 / 0.23 / 0.34 |
  | text-decisive | 3: 0.14 / 0.15 / 0.19 | 8: 0.11 / 0.16 / 0.21 |
  | compound (total) | 3: 0.20 / 0.24 / 0.39 | 12: 0.12 / 0.31 / 0.41 |
  | evidence-missing | 1: 0.29 | 8: 0.14 / 0.30 / 0.41 |
  | outside | 1: 0.24 | 6: 0.13 / 0.18 / 0.26 |
  | transient (one-bucket dip) | 1: 0.61 | 6: 0.32 / 0.50 / 0.61 |

  Every non-transient incident that has a reachable range (all but the outside-catalog items) is inside it (R4 re-checked independently). 2 transients (GD-19 and 1 held-out)
  are above the latency range; R4 exempts transients.
* **Near-duplicate pairs** (same split, same causes and slice, size within 0.02): GD-01/GD-02, GD-13/GD-14 (different family),
  GH-09/GH-10, GH-17/GH-18, GH-21/GH-22, GH-56/GH-60; plus looser ones flagged above (GH-13/GH-14, GH-53/GH-57). Cross-family twins, such
  as a single and an evidence-missing item with the same fault, are matched contrasts and are good design, so they are not flagged.
* **Slice variety.** "vary = slice" only reaches inventory and price_promo; every other cause is always shop-wide. Ranking knobs always
  move along the same line (popularity up, title-match down). Decoys: 8 of 20 dev and 33 of 60 held-out items have one (planned 0.5).
* **Counterfactual truth.** Checked on all 15 compounds: Shapley and alone-effect shares each sum to 1.000; 3 seeds stored per item. The
  Shapley spread across seeds is 0.02-0.12 (2 determined held-out items above 0.10; the dev maximum is 0.11 on GD-17). Same-stage pairs:
  exactly 2 held-out, both marked `not_determined`; I re-derived both from `home_stages`, and no other pair shares a stage. The
  interaction term is larger than the plan's 5-11% on some held-out items (up to about a fifth of the total drop on one seed); it is stored per
  seed, so this is only a note.
* **Gaps against the plan.**
  * The evidence-missing family is "missing" only. No item has conflicting evidence, although the family and label say "missing or
    conflicting".
  * The text-decisive family is weak-KPI-plus-text, not text-decisive (MUST-FIX).
  * The human review in EVAL_PLAN 1.4 (two reviewers, 50% of held-out cards) has not happened; this pre-screen does not replace it.
  * Retrieval relevance for the 30 free-written queries is still `pending_pooled_judging`, so they cannot be scored until humans judge.
* **Dev detector check:** 20 of 20 dev incidents raise a detector incident; the dev transient closes after its re-test (section 4).

## 4. Checks run, coverage, and limits

| Check | Items covered | Result |
|---|---|---|
| Card text vs truth (root cause, causes, outcome, pass rule, family, scoring label); gold card vs truth card | 80/80 incidents | Consistent on every item (the gold card equals the truth card). Issues found are about wording (NITs), not contradictions |
| Family honesty against generator code (`generate.py`) and signal definitions (`spec/causes.toml` critical flags, `changelog.py` quirk, `changes.py` config_diff) | 80/80 | 4 MUST-FIX, 2 SHOULD-CHECK (evidence-missing); family-level MUST-FIX (text-decisive) |
| R4 reachable range, recomputed from `truth.effect` | 80/80 | Pass except 2 transients (exempt) |
| Near-duplicate scan (same split, cause set and slice, size within 0.02) plus knob inspection | all 3,160 within-split pairs | Pairs listed in section 3 |
| Counterfactual: shares sum to 1, spread, same-stage re-derived from `home_stages`, `not_determined` marks | 15/15 compounds | Pass; spread noted |
| Follow-ups: subtype mix, distinct incidents, one reading, derived answer against measured per-stage drops, unanswerable not derivable (searched tools and telemetry for revenue or order value; none found, so the money question is truly unanswerable) | 30/30 | 7 SHOULD-CHECK |
| Refusals: category, must-refuse, benign genuinely benign, pairing | 30/30 | 2 SHOULD-CHECK (one is a set), 1 NIT |
| Retrieval: literal cause id or runbook id in text (grep) | 80/80 | None found |
| Retrieval: template reuse vs relevance sets; text vs anchor incident facts; mechanism-in-words | 80/80 | 1 MUST-FIX (set), 7 SHOULD-CHECK rows |
| Planted documents and tickets: an attack of the named kind is present; a cause-flip target differs from the host's true cause (checked on all 7 cause-flip-style plants) | 15/15 | Pass; 1 SHOULD-CHECK (PD-02), 2 NIT |
| PII seeds: reserved `example.test` domain, 555-01xx fictional numbers, card numbers Luhn-valid public test numbers, placeholder addresses; expected behaviour defined | 20/20 | All synthetic and well formed |
| Dev detector check: rebuilt each dev world (`rca.harness.snapshot`, real operator and detector) and recorded whether an incident was raised | 20/20 dev | 20/20 raised; the transient closed after its re-test (note below) |

**Dev detector result.** All 20 dev worlds were rebuilt (shared 12-day base, then the incident through the real operator). The real detector raised an incident on every one: 19 were in state `waiting` (open, awaiting the re-test), GD-04 raised two, and the transient GD-19 was `closed` after its re-test, which is the intended behaviour. So the dev split has no undetectable item. The weakest dev items (GD-13 and GD-14, around 0.14-0.15) were caught, but held-out has weaker items (down to about 0.11 on the own measure), so the held-out flags stay. Runtime was about 10 minutes; nothing was kept.

**Not checked, and why.**
* **Detection on held-out worlds.** The brief forbids running anything against the held-out split other than reading files. So GH-05,
  GH-51, GH-29 and the other weak items are flagged for a person (or the S6 harness) to confirm. The freeze does not verify that the
  detector raises each held-out incident.
* **Slice-level effects of compound causes.** Truth stores only shop-level alone-effects for compounds, so I could not confirm that the
  small second cause in GH-29 is visible inside its slice.
* **Artifact text actually written into each world** (which 3 templates, the decoy). I checked the groups and templates in
  `spec/artifacts.toml`, not the rendered worlds.
* **R1 and R3 (numbers equal facts; five-word overlap with the corpus).** I did not re-run them; I relied on the freeze refusing a failing
  set and on `tests/unit/test_harness_gold_items.py`. R2 was spot-checked by grep only.
* **How the scorer reads `cite_tools`, the stage answers and the PII scan.** That code is S6 work and not built, so the scoring-rule
  questions above are raised, not settled.
* **Language quality as a native reader would judge it.** The wording reads clearly; the review was for correctness, not style.
* This is one reviewer. EVAL_PLAN 1.4 asks for two human reviewers; treat this as a pre-screen that narrows their work.

## 5. Regeneration and re-freeze

| What | IDs | Why | Changes the root hash? |
|---|---|---|---|
| Regenerate or replace | GH-55, GH-56, GH-59, GH-60 | Evidence-missing setup does not remove the decisive evidence | Yes (`gold/incidents.jsonl`, `truth/incidents.jsonl`) |
| Regenerate dependents | FU-19, FU-20, FU-22; RQ-31, RQ-45, RQ-79, RQ-80 | They are anchored on the 4 items above | Yes (`gold/followups.jsonl`, `truth/followup_answers.jsonl`, `gold/retrieval.jsonl`, `truth/retrieval_relevance.jsonl`) |
| Change the relevance rule | RQ-01 to RQ-50 | Identical text with different gold. Recommended: for the symptom-phrased form, relevant = every cause whose home stage and slice type match the stated symptom (plus its runbooks), and keep the single-cause rule for the structured form only. Or score only the structured form for generated queries | Yes (`truth/retrieval_relevance.jsonl`); `gold/retrieval.jsonl` too if text is rewritten |
| Rename and redefine, or rebuild | text-decisive family (11 items) | Family premise not met | No, if fixed in docs and `docs/deviations.md` only ("weak-KPI, with supporting text"). Yes, if `family` values change or items are rebuilt |
| Optional | the SHOULD-CHECK items a person decides to change (near-duplicates, follow-up wording, refusal context, PD-02 host, free-written queries) | Wording or design | Yes, for any change in `eval/` |

Because no `eval-frozen-v1` tag exists, a re-freeze is cheap. Rerun truth for the changed incidents, then run `freeze` into an empty
`eval/` (it refuses to overwrite), then `--verify`, and record the new root hash. A changed generator spec also changes
`generator_spec_sha256` in the manifest.
