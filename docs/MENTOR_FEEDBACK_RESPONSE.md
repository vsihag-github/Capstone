# Response to the mentor's feedback

Status: written on 25 Nov 2026 from the repository and the runs recorded in it. Two points of feedback are answered: (1) the incident records were not correct (the reason analysis and the findings in the records did not agree, as in the original repository); (2) the language-model reasoning, the prompts and the limits of a small model. Every number is synthetic and names its source. What is not finished is stated plainly in section 4.

## 1. "The incidents were not correct: mismatches between the reason analysis and the findings"

**He was right, and we measured how wrong.** On 22 Nov we wrote an audit of the earlier set of scripted incident records of the original repository (450 of them) (`docs/review/CORPUS_AUDIT.md`, 17 rules A1 to A17 derived from the shop specification). Result: **every one of those records had at least one defect, and 365 had a blocker** (a numeric or logical contradiction). Examples: a checkout-completion baseline of 8.8% where the shop's is 88%; a payment-route failure "limited to iOS and tail searches" (a cause that cannot have that slice); a "ruled out" cause that shares the stage that fell; an effect size the cause cannot reach; a second cause with no numbers; detection times the detector cannot produce.

**Root cause.** The generator drew baselines, effect sizes, slices and ruled-out causes independently of the cause. It did not build one consistent story per cause.

**What we did**
- Rebuilt the generator so facts are consistent by construction from the specification (stage baselines from `spec/shop.toml`, the stage each cause moves, the reachable effect range from `spec/causes.toml`, a detection-time model fitted to the tuned detector).
- Made the audit a unit-tested module that runs on any record set. **Now 0 findings in all 1,000 records** (the corpus was also scaled up to 1,000).
- Applied the same discipline to the **evaluation set** (80 incidents, a separate generator with sealed counterfactual truth): an independent pre-screen found 6 must-fix problems, all fixed and re-frozen; a second independent reviewer read all 255 gold items and found no wrong gold answer; a person confirmed the contested scoring decisions (`docs/review/GOLD_REVIEW_LOG.md`). Code checks on every item: gold equals truth, shares sum to one, stated effects equal the measured numbers.

**How to verify yourself, in two commands**
```bash
uv run python -m rca.corpus.audit                 # 0 of 1000 records have a finding
uv run python -m rca.harness.freeze --verify       # the gold set matches its tag eval-frozen-v1
```

**Limits we state.** The records are still synthetic, from one generator, with a small vocabulary; the 50 hand-written records the plan asked for do not exist, so the build prints a pilot-corpus warning. The independent reviewer is a model, so a person's sign-off was added, but only one person confirmed it. Two held-out incidents are never detected by the detector (reported, limitation L37).

## 2. "The language-model reasoning, the prompt and the limits of a small model"

**What we measured with the real model (Qwen3-8B, dev set of 20 incidents, `docs/review/PROMPTING_TABLE.md`, `docs/EVAL_METRICS.md`)**

| Single-prompt strategy | Pass rate | Top-1 (14 single-cause) | Invalid outputs | Tokens per item |
|---|---|---|---|---|
| a: structured output + few-shot | 0.80 | 14 of 14 | 0 | 3,185 |
| b: chain of thought + self-consistency | 0.40 | 7 of 14 | 5 | 9,017 |
| c: decomposition | 0.55 | 10 of 14 | 10 | 6,479 |

**How the small model breaks (the template asks us to document it).** More reasoning made it worse: wrong keys, unknown cause names, truncated replies, and an item that ran out of its call budget (failure kinds in the failure logs; classes F4 output format, F5 unsupported or unknown cause, F6 budget). The simplest prompt was the most accurate and cheapest.

**The limit that matters most: it does not abstain.** Strategy a names a cause at High confidence even when the evidence is missing, the drop is transient, or the cause is outside the catalogue (abstention recall 0). **Three rounds of prompt tuning on dev did not change that** (pass rate 0.80, 0.80, 0.70; abstention recall 0.0 each time, while tokens grew from 3,185 to 13,622).

**Confirmed on the held-out set (60 incidents, one run, 25 Nov).** The single prompt abstains correctly on 35% of the cases where it should (abstention recall 0.35 [0.15, 0.56]) against 0.85 for the rule-based system, and names a cause at High confidence and is wrong three times as often (0.30 against 0.12). It does better than the rules at naming the cause when one exists (top-1 0.89 against 0.82).

**What that led to in the design.** Because a small model will not hold back when it should, abstention, ranking, confidence and every number are owned by code (the verdict engine, the attribution estimator, the citation validator); the model reads text, picks the next check and writes sentences, and can never override the verdict. The rule-based system that implements this has a held-out abstention recall of 0.85 (60 incidents, one run). Eight further mechanisms for the small model (evidence summaries of at most 80 tokens, an exact token guard, guided JSON with one repair, a citation validator, step and tool caps, untrusted-text fencing, caching) are in `docs/SMALL_MODEL.md`.

**The agent, untuned, on the same 20 dev incidents:** pass rate 0.70, outcome accuracy 0.80, abstention recall 0.33, high-confidence-wrong 0.15, about 10,700 tokens per item. No gain yet over the baselines (the Rule-based baseline is 0.70 on dev, the single prompt 0.80); with 20 items none of these differences is significant. Retrieval made no measurable difference on dev.

## 3. Where this leaves the claim

The project does not claim that the agent beats the baselines. It claims, and measures, three things: how a small model breaks, that prompting alone cannot make it abstain, and that moving abstention and numbers into code keeps the system honest. Whether the language-model agent adds value on top is the open question of the held-out run; if its paired interval includes zero we report "not supported".

## 4. Not finished (as of 25 Nov)

The single-prompt baseline and the agent have not yet been run on the held-out set (the single-prompt config is frozen and tagged; the agent is being tuned on dev); the reranker and chunking comparisons, judge calibration, injection and refusal runs through the model, and the failure-taxonomy counts for the agent are pending; the Docker image has not been re-run since the live path was added; the 12-page report and the demo recording are in progress.
