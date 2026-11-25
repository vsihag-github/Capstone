# Autonomous RCA Investigator

Status: **final, 26 Nov 2026.** All four systems (rule-based baseline, single-prompt baseline, agent without retrieval, full agent) are built and were each run once on 60 held-out incidents after the gold set was frozen (tag `eval-frozen-v1`). The live demo path, approval with undo, tracing and Docker run. All data is **synthetic** (a simulated shop). Read the result first, then the 12-page report: [docs/report/REPORT.pdf](docs/report/REPORT.pdf) ([Markdown](docs/report/REPORT.md)).

## Headline result

On 60 held-out synthetic incidents the language-model agent (Qwen3-8B) is **as accurate and as cautious as a code-only checklist, not better**: pass rate 0.78 [0.67, 0.88] against 0.77 [0.65, 0.87], one incident apart. Both are far more cautious than the same model asked to decide alone: correct "cannot tell" answers 0.80 against 0.30 (paired difference +0.50 [+0.30, +0.70], p = 0.002), and high-confidence wrong answers 0.10 against 0.30. Retrieval changed no verdict. The lesson the project measured: **an 8B model became usable when code took over every number and the verdict, not when it was prompted harder.** Sources: `docs/review/results/` (paired comparisons and the re-scored held-out metrics); limits and what was not run: [docs/LIMITATIONS.md](docs/LIMITATIONS.md) and section 10 of the report.

| Held-out, 60 incidents [95% interval] | Rule-based | Single prompt | Agent without retrieval | Full agent |
|---|---|---|---|---|
| Pass rate | 0.77 [0.65, 0.87] | 0.63 [0.52, 0.75] | 0.78 [0.67, 0.88] | 0.78 [0.67, 0.88] |
| Abstention recall (20 items) | 0.80 [0.60, 0.95] | 0.30 [0.11, 0.50] | 0.80 [0.60, 0.95] | 0.80 [0.60, 0.95] |
| High-confidence wrong | 0.12 | 0.30 [0.18, 0.42] | 0.10 | 0.10 [0.03, 0.18] |
| Tool calls / tokens per incident | 13.1 / 0 | 13.1 / 2,671 | 9.4 / 6,975 | 10.8 / 7,312 |

**Run it in three commands** (Python 3.12 and [uv](https://docs.astral.sh/uv/); details in [Quick start](#quick-start)): `uv sync --group ui`, `uv run rca start`, then `uv run python -m rca.ui` and open http://127.0.0.1:8501. Or `docker compose up --build`. Without model keys the live path still runs end to end (rule-based verdict, cited report, approval and undo).

## What it is

A simulated online shop (the *world*) and an *investigator* that watches it, notices when the share of shopping sessions that end in an order drops, and explains why with cited evidence. Code computes every number, ranks the causes and sets the confidence; a small hosted language model (Qwen3-8B) is meant only to pick the next check, read free text and write the report wording. Every fix is a plan that a person must approve by typing a phrase, and it runs on the demo shop only. It is a capstone for an executive programme in generative AI (Track B: an agent with retrieval over a corpus, evaluated against a frozen gold set).

## The business problem

- When a retailer's conversion rate drops, every hour costs sales.
- Finding the cause means checking funnel counts, change logs, inventory, latency, prices, tickets and old incident notes.
- Several causes can overlap and an unrelated change nearby in time looks guilty.
- Analysts do this by hand, often at night, and get it wrong or slow.
- The project measures whether an agent can do it better than fixed code, on incidents whose true cause is known because the shop is simulated. See [docs/PROBLEM_AND_USE_CASE.md](docs/PROBLEM_AND_USE_CASE.md).

## How the system works, end to end

The system has **two paths that share the same investigator code**: a *live path* (a shop that runs in real time, for the demo) and an *evaluation path* (pre-generated worlds, scored against sealed truth, no waiting). Read the live path first.

### The live path, step by step

| # | Stage | What happens | Who does it | Where it lives |
|---|---|---|---|---|
| 0 | Specification and seed | The shop, 7 causes (ranking, inventory, traffic mix, price/promo, latency, delivery fee, payment failure), 6 fix actions, 13 evidence tools, thresholds and 13 scripted incidents (CL-01 to CL-13) are written as data. Public seed data sets the share of real product and query names | people wrote it; code validates it (`rca spec-check`, 18 checks) | `spec/`, `spec/seed/` |
| 1 | Catalog and history | `rca build-catalog` makes 10,000 products and 5,000 queries with relevance labels; `rca backfill` simulates seven days of shoppers and routine changes (a vectorised engine, about 17 s) | code | `data/catalog.db`, `data/telemetry.db` (git-ignored) |
| 2 | The world runs | Simulated shoppers search, click, add to cart and check out against the shop service on port 8100. Search ranking, stock, prices and latency are knobs; every change goes through one method that writes a change-log row. Telemetry is stored as one-minute buckets (counts, latency histograms, hourly availability and prices) | code | `src/rca/simulator`, `shop`, `telemetry` |
| 3 | A fault is injected | The demo "Inject incident" button (or a gold item) turns a knob, for example the ranker weights. The **sealed truth** store records what was injected in a separate database that only the scorer reads | code | `src/rca/shop/operator_api.py`, `src/rca/truth` (`data/truth.db`) |
| 4 | Detection | 14 monitors (the whole shop, 3 devices, 5 categories, 3 query bands, 2 stage rates) run a CUSUM test on 5-minute buckets of the share of sessions that end in an order. A bucket is only trusted once the sessions in it have finished, so an alert comes about 10 to 15 minutes after a fault (see the next section). Gaps in telemetry mark a monitor unknown or suppressed, never "healthy". Alarms merge into one incident | code | `src/rca/detector`, `src/rca/console` (investigator, port 8200) |
| 5 | Investigation queue | Every 30 seconds the investigator turns each waiting incident into an investigation | code | `src/rca/agent/queue.py` |
| 6 | Evidence | A fixed checklist calls the read-only tools: KPI series, funnel compare, segment breakdown, mix versus rate, change log, config diff, price and promo history, inventory stats, latency stats, replay of top queries, checkout diagnostics, search of documents and of evidence text. At most 20 tool calls. Every result is stored with an id | code today; the agent would choose the next tool | `src/rca/tools`, `src/rca/agent/runner.py` |
| 7 | Re-test | The investigator waits (up to 10 minutes) for final post-trigger data and re-tests whether the drop is real: confirmed, recovered or still waiting | code | `src/rca/agent/retest.py` |
| 8 | Verdict | Each signal is labelled supports, contradicts, neutral or unavailable by numeric rules. Causes get a confidence level (High, Medium, Low) from a rubric, are ranked with a fixed tie order, and the outcome is one of: a cause list, multi-cause, **no confirmed drop**, **inconclusive** (not yet confirmable, cause unknown, or evidence missing or conflicting). Unavailable evidence is never counted as zero | code | `src/rca/agent/verdict.py`, `verdict_signals.py` |
| 9 | Attribution | The lost conversion is split among the established causes by funnel stage (Shapley); two causes in the same stage are reported "not determined" | code | `src/rca/agent/attribution.py` |
| 10 | Retrieval | Past incidents and reference documents are searched (keyword + vector, merged, optionally re-ordered by the model) for a similar case and the fix that worked. They are hints, never evidence about the current alert | code + embeddings endpoint | `src/rca/rag`, `corpus/`, `data/corpus.db` |
| 11 | Report | Each claim carries evidence ids and a word-for-word quote; numbers are placeholders that code fills. The citation validator rejects any claim whose id, quote or number does not match the evidence | model writes words (agent design); code validates | `src/rca/agent/validator.py`, `src/rca/ui/report_adapter.py` |
| 12 | Plan and approval | A confirmed cause with a catalogue action becomes a fix plan. A person types an approval phrase; the plan hash is checked twice; it runs on the demo shop only; every step is audited and can be undone | human + code | `src/rca/remediation`, Approval page |
| 13 | Follow-up and tracing | The user can ask follow-up questions answered from the stored evidence, or refused. Every investigation, model call and tool call is a Langfuse span | model + code | `src/rca/ui`, `src/rca/obs` |

Steps 0 to 9 and 12 run in code, tested. The live demo path writes the report with code templates (0 model calls); the language-model agent (model-chosen checks in step 6, model-written wording in step 11; design: [docs/review/AGENT_DESIGN.md](docs/review/AGENT_DESIGN.md)) runs in the evaluation path and was evaluated on the held-out set.

### Why an incident appears 10 to 15 minutes after a fault, and is that realistic?

In a measured demo run the fault was injected at 17:17:19, the detector's trigger bucket was 17:20 to 17:25, and the incident opened at 17:30:00, which is 12 minutes 41 seconds later. The pieces:

1. **Waiting for the next bucket (0 to 5 minutes).** The bucket 17:15 to 17:20 held only 2 minutes 40 seconds of fault, so its dip was diluted and did not alarm. The first full faulty bucket is 17:20 to 17:25.
2. **The bucket itself (5 minutes).** The test needs enough sessions per bucket to tell a real drop from noise (a stage monitor needs at least 30 events per bucket).
3. **Settling (5 minutes).** The conversion KPI counts a session's order, and a session that started in the bucket can still be open for up to 5 minutes. Reading the bucket earlier would show a fake drop from unfinished sessions. Event-count monitors (the two stage-rate monitors) need no settling.
4. **The poll (up to 30 seconds).** The detector loop checks every 30 seconds.

So the delay is **a deliberate trade of speed for trust**, tuned so that each monitor has about 12 weeks between false alarms. It is not a slow computer. Is it realistic? For a *conversion* alert, 5 to 15 minutes is in the normal range, and a production shop would also watch faster signals (checkout errors, latency, payment failures, add-to-cart rate, which need no settling) that alert in 1 to 3 minutes, and treat conversion as the confirming signal. With much more traffic the buckets could shrink to one minute. That is a roadmap item ([docs/ROADMAP.md](docs/ROADMAP.md)); we did not change the detector constants because they are tuned and the gold set depends on them.

**It does not affect the evaluation**, which runs on pre-generated worlds with no waiting. **For the demo**, run the pre-warm script about 25 minutes before the meeting: it waits for the detector to leave "learning", injects an incident and waits until it is raised, so the incident is already on screen.

```bash
uv run python tools/demo_prewarm.py            # CL-01 into the running demo shop; prints a timeline
```

### The evaluation path

Gold incidents are not run in real time. `src/rca/harness` rebuilds the world of each gold item from its seed (`rca eval-generate`), runs a system on it (`rca eval-run`: rules, prompt, agent-no-rag or agent, the same tools and the same 10-step budget), and a scorer compares the answer with the sealed truth. Held-out items run once, behind guards that stop anyone from reading held-out truth while writing prompts. Three layers are measured: **retrieval** (recall, precision, MRR), **reasoning** (a model judges the explanation against a rubric, calibrated against human grades) and **final result** (outcome pass rate, top-1 cause, attribution error, abstention, false-claim rate, with confidence intervals). See [docs/review/EVAL_PLAN.md](docs/review/EVAL_PLAN.md).

## Where is what: data, gold set, evaluation

Everything is **synthetic**. The only real data are public seed lists used to make product and query names look natural ([docs/DATA_AND_LICENSES.md](docs/DATA_AND_LICENSES.md)).

| Thing | What it is | Where | In git? |
|---|---|---|---|
| Specification | The shop, causes, tools, actions, thresholds, 13 scripted incidents | `spec/` | yes |
| Runtime data | Catalog, 7 days of telemetry, world state, sealed truth, investigations, retrieval index, logs. Rebuilt by `rca build-catalog` and `rca backfill` (or by Docker's `init` service) | `data/` (`catalog.db`, `telemetry.db`, `world.db`, `truth.db`, `investigator.db`, `corpus.db`) | no (git-ignored) |
| Retrieval corpus | 1,000 synthetic past-incident records plus 23 reference documents (runbooks, architecture, config), audited by 17 rules (`python -m rca.corpus.audit`, must report 0 findings) | `corpus/`, audit in `src/rca/corpus/` | yes |
| **Gold set** | The frozen test: 80 incidents (20 dev for tuning, 60 held-out for one final run), 30 follow-up questions, 30 refusal prompts (15 to refuse, 15 benign controls), 80 retrieval queries, 35 guardrail items | `eval/gold/*.jsonl` | yes |
| **Gold truth** | The answers: true cause(s), pass rule, counterfactual shares, follow-up answers, relevant documents. Held-out truth is committed here, so **a session that writes prompts or agent code must not read it** | `eval/truth/*.jsonl` | yes |
| Freeze manifest | Row counts, hashes and a root hash of `eval/`; the tag `eval-frozen-v1` marks the freeze | `eval/MANIFEST.json` | yes |
| Gold review | A readable checklist of cards for the human review; the pre-screen verdict | `data/review/gold_review.md` (git-ignored), `docs/review/GOLD_PRESCREEN.md` | partly |
| Eval harness | Builds worlds, runs systems, scores, computes metrics and intervals, judge, failure taxonomy | `src/rca/harness/` | yes |
| Eval results | Run outputs and reports; the Results page and the docs render only from these | `reports/eval/`, `data/reports/` | not yet produced |
| Caches and tapes | Model response cache and replay, so a repeat costs no call | `src/rca/llm/cache.py` | no |
| Tests | Unit and integration tests, including the boundary tests (investigator must not import the truth) | `tests/` | yes |

The three kinds of data must not be confused: **runtime synthetic data** (the shop you see in the app, regenerated at will), the **retrieval corpus** (what the agent may read), and the **gold set** (what a system is graded on; the agent never sees its truth). Gold-set status: generated, pre-screened, fixed (the 6 must-fix findings, 23 Nov), reviewed, and frozen with the tag `eval-frozen-v1` ([docs/EVALUATION_DATASET.md](docs/EVALUATION_DATASET.md), [docs/review/streams/goldfix.md](docs/review/streams/goldfix.md)).

## Re-rendered from local run folders

The block below is re-rendered by `tools/render_docs.py` from the run folders under `data/eval/runs/`, which are not in git; on a fresh clone it says "pending". The committed result is the table at the top of this page.

<!-- AUTO:readme_headline -->
Results pending: no evaluation run exists yet. pending: `data/eval/runs/*/*/scored.jsonl` is missing. Produce it with: uv run rca eval-run --split dev --system rules   (then prompt, agent-no-rag, agent when they exist)
<!-- AUTO:end -->

## What is what (the repository in one table)

| Folder | What it holds |
|---|---|
| `spec/` | The written specification of the shop: 7 fault causes, 13 scripted incidents, thresholds, tools, actions |
| `src/rca/simulator`, `shop`, `telemetry` | The **world**: shoppers, the shop's HTTP service, minute-level telemetry and the change log |
| `src/rca/truth` | The sealed record of which fault was injected. Only the scorer reads it; the investigator must not import it (a test enforces this) |
| `src/rca/detector` | CUSUM change detection on 14 monitors; opens an incident when the conversion rate drops |
| `src/rca/tools` | The 13 read-only evidence tools (KPI, funnel, segments, changes, price, inventory, latency, replay, checkout, logs, text) |
| `src/rca/agent` | Verdict engine, attribution estimator, digest reducer, citation validator, the rule-based baseline, and the language-model agent loop (planner, labeler, critic, reporter; `graph.py`, `nodes.py`) |
| `src/rca/rag`, `corpus/` | Hybrid retrieval (keyword + vector) over 1,000 synthetic past-incident records plus 23 reference documents; audited by `rca.corpus.audit` |
| `src/rca/llm` | The only client of the chat model: queue, retries, call budget, exact token counting, 8,192-token guard, cache and replay |
| `src/rca/safety`, `remediation` | Guardrails (untrusted text, PII, refusals, JSON repair) and the plan, typed approval, audit and undo flow |
| `src/rca/obs` | Langfuse tracing (a no-op without keys) |
| `src/rca/harness`, `eval/` | The evaluation harness, and the generated gold set with its truth and hashes |
| `src/rca/console`, `ui` | The investigator's HTTP API (port 8200) and the Streamlit front end (port 8501) |
| `docs/` | Everything written down; start at [docs/README.md](docs/README.md) |

## The four systems compared

| System | What it is | Model calls |
|---|---|---|
| Rule-based baseline | Fixed checklist of the 13 tools plus the verdict engine. **The strong baseline.** | 0 |
| Single-prompt baseline | One prompt that sees a digest of the evidence, three prompting strategies | at most 1, plus 2 retries |
| Agent without retrieval | The agent without retrieval (ablation) | at most 10 |
| Full agent | The full agent: planner, labeler, critic, reporter around the code nodes | at most 10 |

All four ran once on the 60 held-out incidents (table at the top). The claim tested was whether the agent beats the rule-based baseline; it does not, and that is reported as it is.

## Design choices (each with its alternatives in [docs/DESIGN_DECISIONS.md](docs/DESIGN_DECISIONS.md))

| Choice | Alternative not taken | Why |
|---|---|---|
| Code computes every number, rank and confidence; the model reads text and writes sentences | Let the model do the reasoning end to end | An 8B model does arithmetic and comparison badly, and a testable verdict needs a rule |
| A strong rule-based baseline (rule-based baseline) | A weak "no retrieval" baseline | An agent must beat competent code to count as a gain |
| Simulated shop with sealed counterfactual truth | Real incident logs | The true cause is known, so scoring is objective |
| Statistics windows start at the trigger bucket | The checklist's onset minus 3 hours | The older window dilutes the signal (cart-per-click fell 4% in the old window against 29%) |
| Unavailable evidence is never treated as zero | Treat missing as "no" | Absence of data is not evidence of absence; it blocks High confidence |
| Digest reducer, 80 tokens per result with an `evidence(id)` zoom | Raw tool output | The window is 8,192 tokens and numbers cost about a token per digit |
| Stateless model nodes with a code-written brief | One long chat history | History fills the window and the model loses the thread |
| Hybrid retrieval (RRF) plus an optional listwise reranker | Vector only | Keyword wins on exact ids and codes; vectors on paraphrase; measured on 36 dev queries, hybrid equals keyword (MRR difference -0.01 [-0.10, +0.08]), so no gain is claimed |
| Typed human approval, demo shop only, undo | Autonomous fixes | Safety: the investigator never changes the shop itself |
| Gold set frozen before agent code | Tune on the test set | Prevents leakage; the freeze tag is a human step |

Every departure from the original plan is dated in [docs/deviations.md](docs/deviations.md).

## How we handle the limits of an 8B model

The only generative model is Qwen3-8B on a shared endpoint: 8,192 tokens for prompt and answer, at most 1,024 answer tokens, one active request per key, 60 requests a minute. The full section, with tests and measured effects, is [docs/SMALL_MODEL.md](docs/SMALL_MODEL.md).

| Weakness | What we do | State |
|---|---|---|
| Bad arithmetic and ranking | Code computes all numbers; the model writes `{placeholders}` that code fills from cited evidence; verdict and attribution are rules | built |
| Loses the thread in a long prompt | Digest reducer; stateless nodes with a code-written brief; exact tokenizer and a pre-flight guard that trims, shrinks or rejects before sending | built |
| Misreads evidence | Verdict engine labels signals by rule; abstention ("inconclusive") instead of a guess; a critic node | built |
| Breaks the output format | Guided JSON, validation, one mechanical repair, one re-ask, then a code-written fallback | built |
| Invents support | Citation validator: evidence ids must exist and quotes must occur word for word (100 of 100 seeded defects caught, 0 false alarms in 100 clean reports) | built |
| Loops or wanders | At most 10 model calls and 20 tool calls; a repeated tool call is blocked by code | built |
| Steered by text it reads | Untrusted text is fenced and instruction-like sentences are removed | built; live paired runs pending |
| Slow and shared | Response cache and replay, so a repeat costs no call; thinking off, temperature 0, fixed seed | built |

Measured effects of each mechanism are in section 7 of the report.

## What has been measured, and what has not

Measured (synthetic): retrieval on 36 dev-anchored queries (hybrid success@5 0.42 against about 0.04 by chance), the three prompting strategies on dev, the agent's dev tuning, all four systems on the 60 held-out incidents with paired tests, a model-judge calibration (it failed its gate, so no judge number is used), and the refusal rules on the 30 frozen refusal items (6 of 15 refused, 0 false refusals). Not run: the planner and labeler evaluations, a determinism study, follow-up and refusal items through the model, the paired injection and personal-data runs, confirmed failure-taxonomy counts, a clean-machine test that includes the Docker image build (the clean-machine test passed without Docker on 26 Nov; CI runs on every push). Details: [docs/EVAL_METRICS.md](docs/EVAL_METRICS.md), [docs/LIMITATIONS.md](docs/LIMITATIONS.md).

## Architecture

![System context](docs/assets/diagrams/01-system-context.png)

Two more diagrams (the investigation loop, trust boundaries and deployment) and a component-to-code table are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Quick start

Needs Python 3.12 and [uv](https://docs.astral.sh/uv/). On a company network see [docs/OFFICE_NETWORK.md](docs/OFFICE_NETWORK.md).

```bash
uv sync --group ui              # install everything, including Streamlit
uv run rca setup-model          # fetch the embedding model and tokenizer once; hashes are checked
uv run rca build-catalog        # 10,000 products and 5,000 queries (about 8 s)
uv run rca backfill             # seven days of shop history (about 17 s)
uv run rca start                # shop on 8100, investigator on 8200; Ctrl-C stops both
uv run python -m rca.ui         # Streamlit front end on http://127.0.0.1:8501 (second terminal)
```

Check it: `curl localhost:8100/healthz` and `curl localhost:8200/healthz` both answer `{"status":"ok",...}`. Without the model variables the app runs and shows "no AI explanation available". The two upGrad endpoints (chat and embeddings) need keys in `.env`; `uv run python tools/smoke_endpoints.py` checks them without printing a key.

Tests and checks:

```bash
uv run pytest tests/unit -m "not owed" -q     # about 1 to 4 minutes
uv run ruff check src tests tools
uv run rca spec-check
uv run python -m rca.corpus.audit             # must report 0 findings
uv run python tools/check_docs.py             # these docs: links, headings, status lines
```

A sleeping laptop pauses the live shoppers and leaves gaps in the telemetry; the detector marks those buckets unknown rather than inventing healthy traffic. For a live demo keep the machine awake (macOS: `caffeinate -dims uv run rca start`).

## Where to go next

New to the project? Start with [docs/PROJECT_GUIDE.md](docs/PROJECT_GUIDE.md) (also as [PDF](docs/PROJECT_GUIDE.pdf)): the whole story in plain words, with a glossary.

The index by audience (grader, mentor, new engineer, operator) is [docs/README.md](docs/README.md). Good first stops: the [problem and use case](docs/PROBLEM_AND_USE_CASE.md), the [architecture](docs/ARCHITECTURE.md), the [glossary](docs/GLOSSARY.md), the [requirement-by-requirement traceability table](docs/TRACEABILITY.md), and [data sources and licences](docs/DATA_AND_LICENSES.md).
