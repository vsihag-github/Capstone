# Traceability: Track B requirements to the repository

Status: kept current by hand; moved here from `docs/report/OUTLINE.md` section 2 (which stays unchanged as the report outline). State is taken from the repository on this branch and the stream summaries [s1](review/streams/s1.md) to [s5](review/streams/s5.md). "Not run" means the code exists and nothing has been measured. Every file link is checked by `tools/check_docs.py`. All data is synthetic.

Source of the requirements: "Capstone Project Templates.pdf", Track B. The template gives deliverables, requirements I to VI, one graded section and grading weights, but no section list for the report.

## 1. Deliverables

| Deliverable | State | Files |
|---|---|---|
| Git repository with the full agent stack | in progress; the agent loop is missing | [../README.md](../README.md), [ARCHITECTURE.md](ARCHITECTURE.md) |
| Trace dashboard showing real query executions | tracing built; a live smoke trace was verified on the Langfuse cloud (`tools/smoke_langfuse.py`); a trace of a real Rule-based baseline or agent run does not exist yet | [../src/rca/obs/tracing.py](../src/rca/obs/tracing.py) |
| Evaluation report with failure taxonomy | harness built; no results | [../src/rca/harness/taxonomy.py](../src/rca/harness/taxonomy.py) |
| 12-page technical report | draft with results pending (about 3,900 words) | [report/REPORT.md](report/REPORT.md), [report/OUTLINE.md](report/OUTLINE.md) |
| 10-minute live demo | first-draft script, not rehearsed; the live verdict path is in `stream/s7`; replay and recording code exists | [DEMO_SCRIPT.md](DEMO_SCRIPT.md); | [../src/rca/llm/cache.py](../src/rca/llm/cache.py) |

Grading weights: technical depth and rigour 30%, punctuality and consistent progress 25%, working deployed system 20%, report and demo 25%. Graded section: "What did we do to compensate for a small model?"

## 2. Requirement by requirement

| Template requirement | In the repo | State | Still needed |
|---|---|---|---|
| **I** specification: what it does, refuses, a correct answer; 60 to 100 gold items before any code | [review/AGENT_DESIGN.md](review/AGENT_DESIGN.md); refusal policy in [RESPONSIBLE_AI.md](RESPONSIBLE_AI.md) section 2; use case in [PROBLEM_AND_USE_CASE.md](PROBLEM_AND_USE_CASE.md); gold set in [../eval/](../eval/MANIFEST.json); plan in [review/EVAL_PLAN.md](review/EVAL_PLAN.md) | built; the freeze tag `eval-frozen-v1` is pending a human review; the gate was missed (agent foundation code predates it), logged in [deviations.md](deviations.md) | the tag; one honest sentence in the report about the late gate |
| **II** single-prompt baseline (Single-prompt baseline) | table generator [../tools/render_prompting_table.py](../tools/render_prompting_table.py) | not run | Single-prompt baseline numbers on dev and held-out |
| **II** three prompting strategies | none run; EVAL_PLAN says "3 strategies" without names. Proposed names: structured JSON with few-shot, chain-of-thought or self-consistency, decomposition | to be named to match the template | comparison table with intervals |
| **II** document how a small model breaks | generator [../tools/render_failure_log.py](../tools/render_failure_log.py); [MODEL_CARD.md](MODEL_CARD.md) | not run | the break log from real failures |
| **III** corpus of 500 to 2,000 documents, "real" | 1,023 documents ([../corpus/PROVENANCE.md](../corpus/PROVENANCE.md)), audit reports 0 findings ([review/CORPUS_AUDIT.md](review/CORPUS_AUDIT.md)) | built, but **synthetic** (risk R1) | mentor's view on whether synthetic is acceptable |
| **III** chunking experiments | chunking A and B in [../src/rca/rag/index.py](../src/rca/rag/index.py); [../src/rca/rag/ablation.py](../src/rca/rag/ablation.py) | built; not run live | ablation table |
| **III** hybrid keyword plus dense retrieval | [../src/rca/rag/search.py](../src/rca/rag/search.py) (FTS5 and BGE, reciprocal rank fusion); hosted embeddings match local ([review/ENDPOINT_CHECK.md](review/ENDPOINT_CHECK.md)) | built | state that hybrid was not better than a single mode on the old corpus |
| **III** a reranker (required) | [../src/rca/rag/rerank.py](../src/rca/rag/rerank.py) (listwise, one model call per query) | built; live measurement pending | with and without numbers |
| **III** citation-grounded answers | [../src/rca/agent/validator.py](../src/rca/agent/validator.py) | built; tested on 100 seeded defects, not on model output | validity rate on real reports |
| **III** recall@k measured apart from answer quality | [../src/rca/rag/eval_v2.py](../src/rca/rag/eval_v2.py) (precision, recall, MRR, chance baseline) | built; not run on the frozen queries | metrics file with the chance baseline beside every number |
| **IV** at least 3 tools | 13 read-only tools in [../src/rca/tools/](../src/rca/tools/base.py) | done | none |
| **IV** planner, executor, critic loop | design only ([review/AGENT_DESIGN.md](review/AGENT_DESIGN.md)) | **not built** (blocked until the freeze tag) | the loop and its runs |
| **IV** persistent state across turns | [../src/rca/agent/store.py](../src/rca/agent/store.py) | done for investigations; follow-up thread pending | |
| **IV** tool failures, malformed JSON, loops, token caps | [../src/rca/llm/guard.py](../src/rca/llm/guard.py) (at most 8,192 tokens), [../src/rca/safety/jsonfix.py](../src/rca/safety/jsonfix.py), [../src/rca/harness/taxonomy.py](../src/rca/harness/taxonomy.py) | built; unit-tested; not seen under a real model | counts of each failure from real runs |
| **V** accuracy, completion rate, tool calls per task, cost and latency per query | [../src/rca/harness/run.py](../src/rca/harness/run.py), `score.py`, `metrics.py`, `stats.py` | harness built; the glue to the gold set is not done; no results | the four systems on dev, then one held-out run |
| **V** scoring policy: every gold-review decision as a hashed switch | [../spec/scoring_policy.toml](../spec/scoring_policy.toml), [../src/rca/harness/policy.py](../src/rca/harness/policy.py), `score.py`, `metrics.py`, `score_text.py`, `score_guard.py`, `retrieval_policy.py`; [review/streams/scoring-policy.md](review/streams/scoring-policy.md) | built; unit-tested on made-up fixtures; its sha256 is in the frozen configs and checked by the held-out guard | a person confirms the contested rule 3 before the tags |
| **V** failure taxonomy: retrieval miss, reasoning error, tool-call error, hallucination | [../src/rca/harness/taxonomy.py](../src/rca/harness/taxonomy.py) classes F1 to F7 and F2c | built: F7 retrieval miss and `taxonomy.rollup` to the four classes; unit-tested on synthetic traces | fill from held-out failures; a person confirms |
| **V** tracing (LangSmith, Langfuse or OpenTelemetry) | [../src/rca/obs/tracing.py](../src/rca/obs/tracing.py) | built; live smoke trace verified | a trace of a real run, then dashboard screenshots |
| **VI** Streamlit or React front end | [../src/rca/ui/app.py](../src/rca/ui/app.py) | built; tested with Streamlit's test runner | a browser run on real data |
| **VI** containerised | [../Dockerfile](../Dockerfile), [../docker-compose.yml](../docker-compose.yml), [../.github/workflows/ci.yml](../.github/workflows/ci.yml) | written; **never run** | `docker compose up`; [../tools/clean_machine_test.sh](../tools/clean_machine_test.sh) |
| **VI** rate limiting | [../src/rca/safety/ratelimit.py](../src/rca/safety/ratelimit.py) | built | |
| **VI** caching | [../src/rca/llm/cache.py](../src/rca/llm/cache.py) | built | |
| **VI** prompt-injection tests against the document corpus | probe sets in `eval/`, [../src/rca/safety/untrusted.py](../src/rca/safety/untrusted.py), [../tools/run_guardrail_probes.py](../tools/run_guardrail_probes.py) | offline only, on fixtures the authors wrote | paired live runs |
| **VI** PII handling and refusal | [../src/rca/safety/pii.py](../src/rca/safety/pii.py), [../src/rca/safety/refusal.py](../src/rca/safety/refusal.py) | offline only | live results |
| **VI** human-in-the-loop boundary | [../src/rca/remediation/approval.py](../src/rca/remediation/approval.py) | built | a demo of approve and undo |
| **Compensation section (graded)** | digest reducer, verdict engine, attribution, citation validator, token guard, JSON repair, cache, caps ([MODEL_CARD.md](MODEL_CARD.md)) | built except the critic | measured effect of each mechanism: the context ablation and the failure log |

## 3. Risks the template exposes

| # | Gap | Handling |
|---|---|---|
| R1 | The template says "RAG over a real corpus"; ours is synthetic and generated by one script | Say so plainly ([DATA_AND_LICENSES.md](DATA_AND_LICENSES.md)); ask the mentor whether synthetic is acceptable; hand-written records are the mitigation and are not done |
| R2 | The reranker is required | Built; only the live measurement remains |
| R3 | Failure-taxonomy mismatch with the template | Add F7 retrieval miss and a roll-up (touches `harness/taxonomy.py`, owned by another stream) |
| R4 | Three prompting strategies are unnamed | Use the template's three |
| R5 | The week-1 gate (freeze and baselines before agent code) was missed | Report it; keep the order tag, baselines, then language-model nodes |
| R6 | A smoke trace is not "real query executions" | Run Rule-based baseline on the dev incidents with tracing on, then the agent |

The report outline and page budget remain in [report/OUTLINE.md](report/OUTLINE.md).
