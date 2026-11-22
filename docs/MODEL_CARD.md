# Model card: the language model inside the investigator

| | |
|---|---|
| Model | Qwen3-8B (as served on the upGrad chat endpoint); the only generative model in the evaluated system |
| Embeddings | bge-small-en-v1.5 (hosted upGrad service; the same model locally as ONNX for offline runs) |
| Used for | choosing the next tool, labelling evidence as supports / contradicts / neutral with a verbatim quote, a critic pass, and writing report text with number placeholders and follow-up answers |
| Not used for | any arithmetic, the verdict, the confidence level, the ranking, shares, or the choice of a remediation action: all code |
| Limits | 8,192 tokens in plus out; `max_tokens` at most 1,024; one active request per key; 60 requests a minute; at most 10 agent steps per query |
| Settings | temperature 0, a fixed seed per (investigation, purpose, attempt), thinking off, guided JSON where the server accepts it (to be confirmed by the live smoke test) |
| Data | synthetic e-commerce shop; no real personal data; evaluation on 20 dev and 60 held-out synthetic incidents (planned, not yet run) |
| Intended use | a capstone demonstration of an evidence-bound root-cause assistant on a demo shop |
| Out of scope | production use, real customer data, any change to a system other than the demo shop, forecasting, legal or medical advice |
| Human oversight | typed approval of every change, plan hash checked twice, append-only audit, undo (docs/RESPONSIBLE_AI.md section 3) |

## Known failure modes of a small model, and what the code does about each
| Failure | Code response | Where it is counted |
|---|---|---|
| F1 picks a wrong tool or plan | the checklist fallback and a step cap; tools are whitelisted | failure log |
| F2 misreads evidence | claims need a verbatim quote that the validator checks | failure log |
| F2c context lost to trimming | digests keep every number a claim may quote; `evidence(id)` zoom; trim ladder is logged | failure log |
| F3 wrong ranking | ranking is computed by code from labelled evidence | failure log |
| F4 invalid output | JSON validation, one mechanical repair, one re-ask | failure log |
| F5 unsupported claim | citation validator rejects it | failure log |
| F6 budget or loop | hard caps in code | failure log |

## Measured results
**None yet.** This card will link to the failure log and the prompting-strategy comparison, both rendered from harness artifacts by
`tools/render_failure_log.py` and `tools/render_prompting_table.py`. Targets in EVAL_PLAN.md are goals, not results.
