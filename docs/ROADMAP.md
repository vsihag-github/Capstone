# Roadmap

Status: written from the design on 24 Nov 2026. This is a list of next steps in priority order, with the reason for each. None of it is
done and none of it is promised; costs are rough and **unmeasured** unless a file is cited. The order follows one rule: first fix what
limits how far the results can be trusted, then what widens them, then what makes the system usable outside a demo.

| Priority | Next step | Why it comes here | Limits it removes | Rough effort |
|---|---|---|---|---|
| 0 (this week) | Finish the capstone path: human review of the gold cards, the tag `eval-frozen-v1`, Rule-based baseline and Single-prompt baseline baselines, the agent loop, `dev-final-v1`, the single held-out run, a real Langfuse trace, a Docker run | the submission needs them (`docs/review/TASKS.md`) | L13, L17-L21 | the schedule in TASKS.md |
| 1 | **A real corpus and hand-written records.** Replace or complement the generated records with text written by people who know the shop, and add a public incident dataset if licences allow | the biggest rigour risk: the template says "real" corpus; our retrieval numbers describe the generator | L1-L4 | days for 50 records and a review; weeks for a real source |
| 2 | **Session-level telemetry** (or a second, finer signal) so that two causes at the same funnel stage can be separated | today these pairs end as "not determined" | L8, T10 | a simulator and tool change, then a re-run of the truth |
| 3 | **A stronger, independent judge** (a larger model outside the evaluated system, with human spot checks) | the 8B judge is validated on about 30 items with an interval of +/-0.25 | L10, T13 | a judge pack and an annotation round |
| 4 | **More incidents and more seeds**: a larger held-out set (for example 200) and 5 or more counterfactual seeds | intervals of +/-0.13 hide differences under about 0.15 | L5-L7 | endpoint hours scale with items (EVAL_PLAN s4 plans 0.53 h for Full agent on 60 held-out incidents, an estimate) |
| 5 | **Reranker comparison**: the listwise LLM reranker against a small cross-encoder and against none, on chunking A and B, with the v2 metrics | the reranker is required; the plan measures one variant | design choice B9 | one ablation run |
| 6 | **A second model** (another small model, and the same model at a different size) | one model says nothing about robustness | L9 | an endpoint or a local runtime |
| 7 | **Richer corpus text**: model-written narrative variants of the generated records, with the audit as critic | lexical diversity is 665 words | L2 | days; the audit is the safety net |
| 8 | **Measure the unmeasured settings**: thinking on versus off, determinism at temperature 0 with a seed, `json_schema` guided decoding, calls and tokens per investigation | several settings are accepted but their effect is not known | C3, C4, C5, L20 | endpoint hours (EVAL_PLAN s4 has a determinism check of about 0.09 h) |
| 9 | **Deployment hardening**: build and run the image, a CI run on GitHub, image scanning, a software bill of materials, a secrets manager instead of `.env`, non-loopback access behind a reverse proxy with authentication | Docker has never run; the threat model assumes loopback | L19, S15 | days |
| 10 | **Move held-out truth out of the repository** and unseal it only at run time | independence now rests on process | L12 | a day, plus a change to the freeze procedure |
| 11 | **A cost model with real prices**: record tokens and key-hours per investigation (COST_ANALYSIS.md already does), then apply a provider's published price or the cost of self-hosting | the endpoint publishes no price | cost claims | hours once a price is chosen |
| 12 | **Multi-tenant and multi-shop**: per-tenant data directories, authentication, per-tenant rate limits, per-tenant approval roles | the demo has one shop and one user | L23 | weeks |
| 13 | **Real shop integration**: a read-only telemetry adapter first; actions only after a separate review of the approval and undo design against a real system | the approval flow was tested only on the demo shop | L23, L24 | weeks; a new threat model |
| 14 | **More causes and more tools**: the 13 tools and 7 causes cover one funnel | breadth | L1 | open ended |
| 16 | **Faster detection**: add event-count monitors for checkout errors, latency and payment failure (no settling, alert in 1 to 3 minutes), and re-tune the conversion monitors on 1-minute buckets when traffic allows; keep the conversion alert as the confirming signal | an incident opens 10 to 15 minutes after a fault today | L33 | days; the detector must be re-tuned and the gold set regenerated |
| 15 | **A reproducibility pass for graders**: one command from a clean clone to the tables (`docs/REPRODUCE.md` covers the recorded runs) | confidence in the numbers | none | hours |

## What we would not do next

* Add more guardrail rules tuned to the same fixtures. The fixtures were written with the rules; new probes should be written by someone else.
* Tune on the held-out set after seeing it. A new gold version is the honest route (EVAL_PLAN 1.6).
* Report cost in money before a price is chosen and stated as an assumption.
