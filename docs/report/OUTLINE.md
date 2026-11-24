# Report outline and Track B traceability (draft, 23 Nov 2026)

Source: "Capstone Project Templates.pdf", Track B. **The template gives no section list for the report.** It gives the deliverables, requirements I-VI,
the graded section, and the grading weights, so this outline is derived from them. Numbers in the report are **rendered from artifacts, never typed**
(`src/rca/harness/report.py`, TASKS.md T12 and T27). Status below is from the repo on 23 Nov (CLAUDE.md "State", TASKS.md, the files named); a row
marked "not run" means the code exists and nothing has been measured yet.

## 1. What the template asks for

| Deliverable | State |
|---|---|
| Git repository with the full agent stack | in progress (branch `feature/upgrad-endpoints`); the agent loop is missing |
| Trace dashboard showing **real query executions** | tracing built and **verified live on 23 Nov** (`tools/smoke_langfuse.py`: auth, one Qwen call, one tool span, read back from the dashboard); a smoke trace is not enough, real executions need the Rule-based baseline or agent run |
| Evaluation report including the failure taxonomy | harness built; no results |
| 12-page technical report | not started |
| 10-minute **live** demo | not started (replay and recording code exists: `llm/cache.py`) |

Grading: technical depth and rigour 30%, punctuality and consistent progress 25%, **working deployed system 20%**, report and demo 25%.
Graded section named in the template: **"What did we do to compensate for a small model?"**

## 2. Requirement-by-requirement traceability

| Template requirement | In the repo | State | Still needed (number or artifact) |
|---|---|---|---|
| **I** spec: what it does, refuses, correct answer; 60-100 gold items **before any code** | `docs/review/AGENT_DESIGN.md`; refusal policy `docs/RESPONSIBLE_AI.md` s2; gold `eval/` (80 incidents, 30 follow-ups) and `docs/review/EVAL_PLAN.md` | built; **freeze tag `eval-frozen-v1` pending a human review**; the gate was missed (agent foundation code predates it) and is logged in `docs/deviations.md` | the tag; one honest sentence in the report about the late gate |
| **II** single-prompt baseline (Single-prompt baseline) | table generator `tools/render_prompting_table.py` | **not run** | Single-prompt baseline numbers on dev and held-out (T24, live) |
| **II** at least three prompting strategies: structured output + few-shot, chain-of-thought or self-consistency, decomposition | none run. EVAL_PLAN.md says "3 strategies" without naming them | **name them to match the template** (see section 3) | comparison table with intervals |
| **II** "document how theirs breaks" | generator `tools/render_failure_log.py`, `docs/MODEL_CARD.md` | **not run** | the small-model break log from real failures |
| **III** corpus 500-2,000, "**real**" corpus | 1,023 documents (1,000 scripted incident records + 23 reference), audited, 0 findings (CLAUDE.md) | built, but **synthetic** | see risk R1 below |
| **III** chunking experiments | chunking A and B (`rag/index.py` `fixed_windows`), `rag/ablation.py` | built; not run live | ablation table |
| **III** hybrid BM25 + dense | `rag/search.py` (FTS5 + BGE, RRF); hosted embeddings, parity 1.0000 (ENDPOINT_CHECK.md) | done | none; state that hybrid was **not** better than a single mode on the old corpus |
| **III** a reranker (**required**) | `rag/rerank.py` (LLM listwise, one call per query) | built; live measurement pending | with/without numbers |
| **III** citation-grounded answers | `agent/validator.py` (T9) | built | validity rate on real reports |
| **III** recall@k measured apart from answer quality | `rag/eval_v2.py` (precision, recall, MRR, chance baseline) | built; the S6 task G5 not run | metrics file; chance baseline beside every number |
| **IV** at least 3 tools | 13 read-only tools (`rca/tools/`) | done | none |
| **IV** planner, executor, critic loop | design only | **not built** (T23, blocked by the freeze tag) | the loop and its runs |
| **IV** persistent state across turns | `agent/store.py` (investigations, event log, resume) | done for investigations; follow-up thread pending in T23 | |
| **IV** tool failures, malformed JSON, loops, token caps | `call_tool` never raises; `Gateway.chat_json` and `safety/jsonfix.py`; `llm/guard.py` (<= 8,192); step cap and repeat detection (`harness/taxonomy.py` `STEP_CAP`) | built; unit-tested; not seen under a real model | counts of each failure from real runs |
| **V** accuracy, completion rate, tool calls per task, cost and latency per query | `harness/{run,score,metrics,stats}.py` | harness built; glue G1-G7 **not done**; no results | the four systems on dev, then one held-out run |
| **V** failure taxonomy: retrieval miss, reasoning error, tool-call error, hallucination | `harness/taxonomy.py` F1-F6, F2c | **mismatch** (section 3) | add a retrieval-miss class and a roll-up |
| **V** tracing: LangSmith, Langfuse or OpenTelemetry | `src/rca/obs/tracing.py`, mock-tested | built; **live trace verified 23 Nov** (smoke only) | one real trace, then dashboard screenshots |
| **VI** Streamlit or React front end | `rca/ui` Streamlit screens (CLAUDE.md) | built, AppTest-tested | a browser run on real data |
| **VI** containerised | `Dockerfile`, `docker-compose.yml`, `.github/workflows/ci.yml` | written, **never run** | `docker compose up`, `tools/clean_machine_test.sh` |
| **VI** rate limiting | `safety/ratelimit.py` (`SessionRateLimiter`) | built | |
| **VI** caching | `llm/cache.py` (SQLite, replay) | built | |
| **VI** prompt-injection tests against the **document corpus** | probe sets in `eval/`, `safety/untrusted.py` quarantine, `tools/run_guardrail_probes.py` (offline) | offline only, on fixtures the authors wrote | the paired live runs (T26) |
| **VI** PII handling, refusal | `safety/pii.py`, `safety/refusal.py` | offline only | live results |
| **VI** human-in-the-loop boundary | `remediation/` approval, plan hash, audit log, undo (T18) | built | a demo of approve and undo |
| **Compensation section (graded)** | digest reducer, verdict engine, attribution, citation validator, guard, guided JSON + repair, cache, critic, caps | built except the critic | measured evidence for each: the context ablation ladder and the failure log |

## 3. Gaps the template exposes (fix before the freeze or state in the report)

| # | Gap | Recommendation |
|---|---|---|
| R1 | Template says "RAG over a **real** corpus". Ours is synthetic, generated by one script (CORPUS_AUDIT.md). | Say it plainly. Ask the mentor on Tue 24 whether synthetic is acceptable for a simulated shop; hand-written records (G-6) are the mitigation and are not done. This is the biggest rigour risk. |
| R2 | The reranker is required. My EVAL_PLAN cut list had it first. | Corrected in EVAL_PLAN.md today: do not cut; S3 built an LLM listwise reranker, only the live measurement remains. |
| R3 | Failure taxonomy: the template wants **retrieval miss / reasoning error / tool-call error / hallucination**; `taxonomy.py` has F1-F6 + F2c and no retrieval-miss class. | Add **F7 retrieval miss** (a relevant document existed and was not retrieved or was ignored; the harness already scores retrieval per query) and publish a roll-up: retrieval miss = F7 and F2c; reasoning error = F2, F3; tool-call error = F1, F4, F6; hallucination = F5. This changes S3's file `harness/taxonomy.py`, which I have **not** touched. |
| R4 | Three prompting strategies are unnamed. | Use the template's: S-A structured JSON + few-shot, S-B chain-of-thought or self-consistency (with thinking off, CoT is requested in the answer; it costs completion tokens at about 45 tokens/s, measured), S-C decomposition (which is the agent's node split). |
| R5 | Week-1 gate ("evaluation set frozen and baselines recorded before any agent code") was missed. | Do not hide it: report it, keep the order (tag, baselines, then LLM nodes), cite `docs/deviations.md`. |
| R6 | "Trace dashboard showing real query executions": the smoke trace (done) is not enough. | Run Rule-based baseline on the dev incidents with tracing on (real tool spans), then the agent when it exists. |

## 4. Report outline (12 pages, page budget)

| # | Section | Pages | Filled from | Depends on |
|---|---|---:|---|---|
| 0 | Summary: the problem, the result in numbers, what we did not claim | 0.5 | rendered tables | T26 |
| 1 | Task decomposition: use case, spec, refusals, what a correct answer is; the gold set and its freeze (late gate stated) | 1.0 | AGENT_DESIGN, RESPONSIBLE_AI, `eval/MANIFEST.json`, EVAL_PLAN s1 | freeze tag |
| 2 | System design: shop, detector, 13 tools, verdict engine, agent loop, state | 1.0 | AGENT_DESIGN, PROGRESS | T23 |
| 3 | Prompting baseline and strategies; **how the small model breaks** | 1.5 | strategy table, break log | T24 |
| 4 | RAG: corpus, chunking A/B, hybrid, reranker, citations; recall@k apart from end-to-end | 1.5 | `retrieval-eval` artifacts | G5, live rerank |
| 5 | Agent layer: planner, executor, critic, tools, loop guards, JSON repair | 1.5 | traces, failure counts | T23 |
| 6 | Evaluation: three layers, four systems, intervals, context ladder, **failure taxonomy** | 2.0 | harness report | T25, T26 |
| 7 | **What did we do to compensate for a small model?** (one row per mechanism: what it fixes, measured effect or "unmeasured") | 1.0 | ablation ladder, failure log | T25 |
| 8 | Responsible AI: prompt injection against the corpus, PII, refusals, human boundary | 1.0 | guardrail results, RESPONSIBLE_AI | T26 |
| 9 | Shipping and observability: Streamlit, Docker, rate limit, cache, Langfuse dashboard | 0.5 | screenshots | live trace |
| 10 | Limits: synthetic data, small n, one model, one week; design-choice table with alternatives (EVAL_PLAN s5) | 0.5 | EVAL_PLAN s5, s7 | |
| | **Total** | **12.0** | | |

Mentor notes that shape the text: every design choice lists its alternatives and why one won; every special setting or data point is called out with its reason;
evals are reported in three layers (retrieval by recall and precision, reasoning by judge, final result).

## 5. What can be written before results exist

Sections 1, 2, 8 (design and policy parts), 9 (design part) and 10 need no results and can be drafted now from the existing documents. Sections 3, 4, 5, 6, 7
and the numbers in 0 and 8 need runs, and stay as placeholders bound to artifact names until then.

## 6. Critical path to Fri 27 Nov 12:00 IST (from TASKS.md checkpoints)

1. Human review of the gold cards (`tools/render_gold_review.py`, about 45 minutes) and confirm the tag `eval-frozen-v1` (Tue 12:00).
2. S6 glue G1-G7, then Rule-based baseline on dev, then Single-prompt baseline and the baselines on held-out (`baseline-recorded-v1`, Tue 14:00).
3. Agent loop T23, running on 5 dev incidents by Wed 18:00 (else the planner-only fallback in TASKS.md).
4. Dev iterations and `dev-final-v1` (Thu 12:00); the single held-out run (done by Thu 17:00).
5. Report, demo, Docker run, final checks and the `v1.0-submission` tag (a person confirms).
