# Autonomous RCA Investigator

Status: the simulated shop, detector, 13 evidence tools, verdict engine, retrieval corpus, guardrails, approval flow and Streamlit screens are built and unit-tested. **The language-model agent loop is not built, no evaluation has been run, and Docker has never been run.** The quick start below was run on 22 Nov 2026. All data is synthetic.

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
