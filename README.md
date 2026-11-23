# Autonomous RCA Investigator

Status: as of 23 Nov 2026 the simulated shop, detector, 13 evidence tools, verdict engine (SYS-R baseline), 1,000-record retrieval corpus, guardrails, approval flow, tracing, evaluation harness and Streamlit screens are **built and unit-tested**. The 80-incident gold set is generated but **not yet frozen** (a pre-screen found 6 fixes; no `eval-frozen-v1` tag). **The live path runs end to end without a language model**: the detector raises an incident, the rule-based SYS-R investigator re-tests it and writes a validated, cited report (0 model calls) that the Verdict, Evidence and Approval pages show. **The language-model agent loop is not built, no live evaluation has been run, and Docker has not been run yet.** All data is synthetic. Numbers appear only where a run artifact exists; "pending" means not measured.

## What it is

A simulated online shop (the *world*) and an *investigator* that watches it, notices when the share of shopping sessions that end in an order drops, and explains why with cited evidence. Code computes every number, ranks the causes and sets the confidence; a small hosted language model (Qwen3-8B) is meant only to pick the next check, read free text and write the report wording. Every fix is a plan that a person must approve by typing a phrase, and it runs on the demo shop only. It is a capstone for an executive programme in generative AI (Track B: an agent with retrieval over a corpus, evaluated against a frozen gold set).

## The business problem

- When a retailer's conversion rate drops, every hour costs sales.
- Finding the cause means checking funnel counts, change logs, inventory, latency, prices, tickets and old incident notes.
- Several causes can overlap and an unrelated change nearby in time looks guilty.
- Analysts do this by hand, often at night, and get it wrong or slow.
- The project measures whether an agent can do it better than fixed code, on incidents whose true cause is known because the shop is simulated. See [docs/PROBLEM_AND_USE_CASE.md](docs/PROBLEM_AND_USE_CASE.md).

## Headline result

<!-- AUTO:headline -->
**Pending: no evaluation has been run.** The 80-incident gold set is generated and frozen into `eval/` but has not been reviewed by a person and the tag `eval-frozen-v1` does not exist. Not yet recorded: the SYS-R and SYS-P baselines on held-out incidents, any run of the language-model agent, the retrieval and judge evaluations on the live endpoints. This block will be filled from run artifacts (`tools/render_docs.py`); until then no accuracy number is claimed. What is measured today is described in [docs/review/streams/s1.md](docs/review/streams/s1.md) to [s5.md](docs/review/streams/s5.md) and is not a result about the agent.
<!-- AUTO:end -->

## What is what (the repository in one table)

| Folder | What it holds |
|---|---|
| `spec/` | The written specification of the shop: 7 fault causes, 13 scripted incidents, thresholds, tools, actions |
| `src/rca/simulator`, `shop`, `telemetry` | The **world**: shoppers, the shop's HTTP service, minute-level telemetry and the change log |
| `src/rca/truth` | The sealed record of which fault was injected. Only the scorer reads it; the investigator must not import it (a test enforces this) |
| `src/rca/detector` | CUSUM change detection on 14 monitors; opens an incident when the conversion rate drops |
| `src/rca/tools` | The 13 read-only evidence tools (KPI, funnel, segments, changes, price, inventory, latency, replay, checkout, logs, text) |
| `src/rca/agent` | Verdict engine, attribution estimator, digest reducer, citation validator, SYS-R baseline. The language-model nodes are designed in `docs/review/AGENT_DESIGN.md` but not written |
| `src/rca/rag`, `corpus/` | Hybrid retrieval (keyword + vector) over 1,000 synthetic past-incident records plus 23 reference documents; audited by `rca.corpus.audit` |
| `src/rca/llm` | The only client of the chat model: queue, retries, call budget, exact token counting, 8,192-token guard, cache and replay |
| `src/rca/safety`, `remediation` | Guardrails (untrusted text, PII, refusals, JSON repair) and the plan, typed approval, audit and undo flow |
| `src/rca/obs` | Langfuse tracing (a no-op without keys) |
| `src/rca/harness`, `eval/` | The evaluation harness, and the generated gold set with its truth and hashes |
| `src/rca/console`, `ui` | The investigator's HTTP API (port 8200) and the Streamlit front end (port 8501) |
| `docs/` | Everything written down; start at [docs/README.md](docs/README.md) |

## How it works

1. **The world runs.** Simulated shoppers search, click, add to cart and check out. The shop records minute-level counts, latency, prices, stock and every change made to it.
2. **A fault is injected** (for a demo or an evaluation item): for example a bad search ranking, wrongly empty stock, a slow service or a wrong price. The truth store records what was injected; the investigator cannot see it.
3. **The detector notices** that the share of sessions that end in an order has dropped and opens an incident. It marks gaps in telemetry as unknown instead of inventing healthy traffic.
4. **Evidence is collected** with the 13 read-only tools. A reducer shrinks each result to a line of at most 80 tokens that keeps every number verbatim; the full result stays available by id.
5. **Code decides.** The verdict engine labels each signal, ranks the causes, sets the confidence and chooses the outcome (including "inconclusive" and "no confirmed drop"). The attribution estimator splits the lost conversion among causes, and says "not determined" when it cannot.
6. **Past incidents are retrieved** from the corpus (keyword + vector, optionally re-ordered by the model) to suggest the fix that worked before.
7. **A cited report is written.** Each claim carries evidence ids and a word-for-word quote; the validator rejects anything unsupported, and numbers are filled in by code.
8. **A person approves.** The fix is a plan from a catalogue of 6 actions; the user types an approval phrase, the plan hash is checked twice, it runs on the demo shop only, and it can be undone. Every step is audited.

## The four systems compared

| System | What it is | Model calls |
|---|---|---|
| SYS-R | Fixed checklist of the 13 tools plus the verdict engine. **The strong baseline.** Built; dev run: outcome accuracy 0.80 on 20 synthetic dev incidents (95% interval 0.60 to 0.95) | 0 |
| SYS-P | One prompt that sees a digest of the evidence, three prompting strategies | at most 1, plus 2 retries |
| SYS-A0 | The agent without retrieval (ablation) | at most 10 |
| SYS-A | The full agent: planner, labeler, critic, reporter around the code nodes | at most 10 |

SYS-P, SYS-A0 and SYS-A are **not run yet**. The claim to test is whether the agent beats SYS-R on held-out incidents; if it does not, that is reported as it is.

## Design choices (each with its alternatives in [docs/DESIGN_DECISIONS.md](docs/DESIGN_DECISIONS.md))

| Choice | Alternative not taken | Why |
|---|---|---|
| Code computes every number, rank and confidence; the model reads text and writes sentences | Let the model do the reasoning end to end | An 8B model does arithmetic and comparison badly, and a testable verdict needs a rule |
| A strong rule-based baseline (SYS-R) | A weak "no retrieval" baseline | An agent must beat competent code to count as a gain |
| Simulated shop with sealed counterfactual truth | Real incident logs | The true cause is known, so scoring is objective |
| Statistics windows start at the trigger bucket | The checklist's onset minus 3 hours | The older window dilutes the signal (cart-per-click fell 4% in the old window against 29%) |
| Unavailable evidence is never treated as zero | Treat missing as "no" | Absence of data is not evidence of absence; it blocks High confidence |
| Digest reducer, 80 tokens per result with an `evidence(id)` zoom | Raw tool output | The window is 8,192 tokens and numbers cost about a token per digit |
| Stateless model nodes with a code-written brief | One long chat history | History fills the window and the model loses the thread |
| Hybrid retrieval (RRF) plus an optional listwise reranker | Vector only | Keyword wins on exact ids and codes; vectors on paraphrase; measured on dev, hybrid did not beat keyword on MRR (0.20 against 0.29) |
| Typed human approval, demo shop only, undo | Autonomous fixes | Safety: the investigator never changes the shop itself |
| Gold set frozen before agent code | Tune on the test set | Prevents leakage; the freeze tag is a human step |

Every departure from the original plan is dated in [docs/deviations.md](docs/deviations.md).

## How we handle the limits of an 8B model

The only generative model is Qwen3-8B on a shared endpoint: 8,192 tokens for prompt and answer, at most 1,024 answer tokens, one active request per key, 60 requests a minute. The full section, with tests and measured effects, is [docs/SMALL_MODEL.md](docs/SMALL_MODEL.md).

| Weakness | What we do | State |
|---|---|---|
| Bad arithmetic and ranking | Code computes all numbers; the model writes `{placeholders}` that code fills from cited evidence; verdict and attribution are rules | built |
| Loses the thread in a long prompt | Digest reducer; stateless nodes with a code-written brief; exact tokenizer and a pre-flight guard that trims, shrinks or rejects before sending | reducer, guard built; nodes designed |
| Misreads evidence | Verdict engine labels signals by rule; abstention ("inconclusive") instead of a guess; a critic node | engine built; critic designed |
| Breaks the output format | Guided JSON, validation, one mechanical repair, one re-ask, then a code-written fallback | built |
| Invents support | Citation validator: evidence ids must exist and quotes must occur word for word (100 of 100 seeded defects caught, 0 false alarms in 100 clean reports) | built |
| Loops or wanders | At most 10 model calls and 20 tool calls; a repeated tool call is blocked by code | built |
| Steered by text it reads | Untrusted text is fenced and instruction-like sentences are removed | built; live paired runs pending |
| Slow and shared | Response cache and replay, so a repeat costs no call; thinking off, temperature 0, fixed seed | built |

If the agent loop is late, the fallback is a planner-only agent: the model picks the next tool and the verdict stays with code.

## What has been measured so far

Only offline and dev numbers on synthetic data: SYS-R dev accuracy (above), the citation-validator seeded-defect test, digest sizes (median 56.5 tokens, maximum 109 over 48 samples) and a first retrieval comparison. Nothing about the agent, and nothing on the held-out set. The evaluation has three layers (retrieval: recall, precision, MRR; reasoning: judged by a model against a rubric; final result: pass rate with intervals) and is planned in [docs/review/EVAL_PLAN.md](docs/review/EVAL_PLAN.md). Limitations are in [docs/LIMITATIONS.md](docs/LIMITATIONS.md).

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

The index by audience (grader, mentor, new engineer, operator) is [docs/README.md](docs/README.md). Good first stops: the [problem and use case](docs/PROBLEM_AND_USE_CASE.md), the [architecture](docs/ARCHITECTURE.md), the [glossary](docs/GLOSSARY.md), the [requirement-by-requirement traceability table](docs/TRACEABILITY.md), and [data sources and licences](docs/DATA_AND_LICENSES.md).
