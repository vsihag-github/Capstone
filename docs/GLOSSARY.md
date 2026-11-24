# Glossary

Status: written 22 Nov 2026 from the repository's specification and code; definitions describe how this project uses each term. All data is synthetic.

| Term | Meaning here |
|---|---|
| **Conversion funnel** | The steps a shopper passes through: search, click on a result, add to cart, start checkout, complete checkout. The shop records four stage rates: click, add to cart, checkout start, checkout completion (`rca.core.constants.STAGES`). |
| **KPI (conversion)** | The number the detector watches. In this project it is orders per started session (click share times add-to-cart per click, and onward to completion). |
| **Monitor** | One watched series. There are 14: the whole shop, 3 devices, 5 categories, 3 query types and 2 checkout stages. |
| **CUSUM** | A change-detection method that adds up small deviations from the normal level and raises an alarm when the running total passes a threshold. The thresholds were tuned so a fault-free shop gives few false alarms ([detector-tuning.md](detector-tuning.md)). |
| **Incident** | An alert opened by the detector: which monitors alarmed, the estimated onset time and the trigger bucket. |
| **Re-test** | A fresh check, on newer data, that the drop is real before investigating. Outcomes include confirmed, no confirmed drop and not yet confirmable. |
| **Cause** | One of seven reasons conversion can fall in this world: ranking, inventory, traffic mix, price or promotion, latency, delivery fee, payment failure. |
| **Signal** | One checkable symptom of a cause, for example "unavailable share rose". Each cause has several in `spec/causes.toml`. |
| **Evidence label** | `supports`, `contradicts`, `neutral` or `unavailable` for a signal. Unavailable is never treated as zero. |
| **Confidence level** | High, Medium or Low, from a fixed rule in code (`rca.agent.verdict`), not from the model. |
| **Outcome** | A single cause, *Multi-cause*, or an honest non-answer: *No confirmed drop*, *Inconclusive: cause unknown*, *Inconclusive: evidence missing or conflicting*, *Inconclusive: not yet confirmable*. |
| **Tool** | One of 13 read-only functions that return numbered evidence from the shop's published data. They cannot change anything. |
| **Evidence (E1, E2, ...)** | A tool result stored with an id. Report claims cite these ids. |
| **Digest** | A short line (at most 80 tokens, 110 for one tool) summarising an evidence record while keeping every number a claim may quote. The full record stays available by id ("zoom"). |
| **Counterfactual** | "What would conversion have been without this fault?" The simulator can rerun the same random world with and without a fault to measure it. |
| **Shapley share** | A fair way to split a joint loss between causes: each cause gets its average extra effect over all orders of adding the causes. Used as the true share in compound incidents. |
| **Same-stage causes** | Two causes that hurt the same funnel stage. Their shares cannot be separated from stage rates alone, so the system reports "not determined" for each. |
| **Scripted incident** | One of 13 hand-designed incidents (CL-01 to CL-13) with a known cause, in `spec/incidents/checklist.toml`. |
| **Gold set** | The evaluation items with known answers: 80 generated incidents, 30 follow-up questions, 30 refusal prompts, 80 retrieval queries and probes, in `eval/`. |
| **Dev / held-out** | The gold incidents split 20 / 60. Prompts and settings may be tuned on dev only. Held-out is run once at the end so the result is not tuned to it. |
| **Freeze** | Fixing the gold set with a hash manifest (`eval/MANIFEST.json`) and a tag, before any agent code, so it cannot drift towards the system under test. |
| **Sealed truth** | The record of which fault was injected. It lives apart from everything the investigator reads. |
| **Rule-based baseline** | The checklist plus the verdict engine, no language model. A strong non-AI baseline. Code id `rules`; formerly called SYS-R. |
| **Single-prompt baseline** | One prompt over the digests of all checklist results, one model call (three prompting strategies are compared). Code id `prompt`; formerly SYS-P. |
| **Agent without retrieval / Full agent** | The agent without retrieval hints (an ablation, code id `agent-no-rag`, formerly SYS-A0) and the full agent (code id `agent`, formerly SYS-A). **Not built yet.** |
| **Agent step** | One language-model call. The programme allows at most 10 per query. |
| **Planner / executor / labeler / critic / reporter** | The designed roles of the agent. The planner picks the next tool, the executor (code) calls it, the labeler marks free text as supporting or contradicting, the critic looks for a missed suspect, the reporter writes the report. |
| **Validator (citation)** | Code that rejects a report claim whose evidence id is wrong, whose number is not in the cited evidence, or whose quote is not verbatim. |
| **RAG** | Retrieval-augmented generation: look up relevant documents (here, past incident records and reference pages) and give them to the model as hints. |
| **Corpus** | The searchable documents: 1,000 synthetic incident records plus 23 reference pages (1,023 documents). |
| **Hybrid retrieval** | Combining keyword search (SQLite FTS5, a BM25-style method) with vector search, merged by reciprocal rank fusion. |
| **Embedding** | A list of numbers representing a text's meaning; similar texts get nearby vectors. The model is bge-small-en-v1.5. |
| **Reranker** | A second pass that reorders the retrieved documents. Here one model call ranks the list. |
| **recall@k / precision@k / MRR** | Retrieval scores: the share of relevant documents found in the top k, the share of the top k that is relevant, and the average of one over the rank of the first relevant document. |
| **Chance baseline** | What random retrieval would score; reported beside every retrieval number. |
| **LLM-as-judge** | Asking a model to grade report quality against a rubric. Its grades are only used if they agree well enough with human grades (kappa at least 0.6). |
| **Cohen's kappa** | An agreement score between two graders that corrects for chance. |
| **Failure taxonomy** | The classes of mistake the evaluation counts (F1 to F6 and F2c: wrong tool, misread evidence, context lost, wrong ranking, invalid output, unsupported claim, budget or loop). |
| **Guided JSON** | Asking the server to force the model's reply into a given JSON shape. |
| **Token / token window** | A token is a piece of text (about three quarters of a word). The model reads and writes at most 8,192 tokens per request in total. The pre-flight guard trims or rejects a request that would exceed it. |
| **Prompt injection** | Text planted in data (a ticket, a document) that tries to give the model orders. Defended by wrapping, quarantine, code-owned verdicts and the citation validator. |
| **PII** | Personal data such as emails, phone numbers and card numbers. Synthetic ones are planted to test the scrubbers. |
| **Human-in-the-loop** | A person must approve every change. Approval is typed and tied to a hash of the plan. |
| **Plan hash** | A fingerprint of the fix plan. It is checked at approval and again at execution, so a changed plan is refused. |
| **Langfuse trace** | A record of one investigation on a dashboard: each model call and tool call as a timed span. |
| **Replay** | Playing back a recorded investigation with no model calls, as a demo safety net. |
| **Backfill** | Generating the shop's seven days of history in one vectorised pass instead of live. |
| **AUTO block** | A region in a doc between `<!-- AUTO:name -->` and `<!-- AUTO:end -->` that a script fills from run artifacts, so numbers are never typed by hand. |
