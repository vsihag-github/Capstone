# Phase 1: Repo review and gap analysis

Repo: `deepak-m1shra/agentic-ai-capstone` (fork), `main` @ `d2afe08` (one commit, "re-test fresh detector data after checklist collection").
Reviewed 22 Nov 2026. Submission Fri 27 Nov, so 5 days left.

## 1. Executive summary

- **The repo is a strong simulator, detector and evidence-tool platform. It is not yet an agent.** No LLM call is made anywhere in the product path. `Gateway(...)` is never instantiated outside tests. The investigator collects evidence with a code-built checklist and then ends every investigation as `incomplete`, "no diagnosis or report" (`src/rca/agent/runner.py:19,63`, `docs/PROGRESS.md` step 8). There are no labels, no verdict, no ranking of causes, no report and no follow-up.
- **It implements the pre-feedback design, not the design pack.** The pack's "Before" column in `MENTOR_BRIEF.md` is this repo: code builds the checklist and sets confidence; HTMX console; 12 LLM + 20 tool calls (`LIMITS`); ranking as a core cause; 50 held-out incidents. The mentor's Q1 objection ("a rule engine with a narrator") applies to it as it stands.
- **None of the evaluation, baselines, tracing, Docker or guardrail layers exist.** `src/rca/harness/` is a docstring only; every `eval-*` command prints "not built yet". No gold set, no eval-frozen tag, no SYS-P/SYS-A0/SYS-R, no Langfuse/OTel, no Dockerfile, no PII scrubber, no cache, no rate limiter. So the Week-1 gate (eval frozen and baselines recorded before agent code) has not been met.
- **What is excellent and worth keeping:** deterministic seeded simulator with backfill/live parity, calibrated incidents (17/17), CUSUM detector tuned and checked on real history, sealed truth store with an import-boundary scanner, a disciplined tool frame, hybrid retrieval over dated docs, a careful model gateway, and honest status reporting. This is a better substrate than the pack's plan.
- **Verdict:** keep this repo as the platform. Add the missing agent layer, evaluation harness and guardrails on top of it, instead of rebuilding to match the pack. Five days is enough only with a hard cut list (section 6).

## 2. What I ran

| Item | Result |
|---|---|
| Clone | OK (shallow, one commit). Needed the fork attached; the original `vsihag-github/Capstone` was not reachable |
| Install | `uv sync` **cannot work outside the author's network**: `pyproject.toml` pins a company-internal package registry as the default index and `uv.lock` points at it (624 URLs). I installed unpinned latest versions from public PyPI into a scratch venv instead (fastapi 0.165.0 vs locked 0.163.0; others close) |
| `rca setup-model` | OK. Downloaded `bge-small-en-v1.5` from Hugging Face and verified the SHA-256 |
| `ruff check src tests` | clean |
| `rca spec-check` | 18 of 18 |
| `pytest -m "not owed" --ignore=tests/browser` | **1,008 passed, 1 failed**, 70 deselected, 10 min 10 s. The failure is `tests/integration/test_console_foundation.py::test_read_only_investigations_page_and_escaping`. It is a **stale test**: the last commit changed the page text to "Checklist started" (`console/templates/investigations.html:55`), the test still asserts "step started". `PROGRESS.md` says green; it was not at HEAD |
| `rca build-corpus --check --allow-incomplete` / build | OK, 14 s. Without `--allow-incomplete` it fails on purpose: 0 of 50 team-written records |
| `python -m rca.rag.evaluate` | Reproduces the documented numbers: scripted leave-one-out hit@3 / hit@5: keyword 0.68 / 0.74, vector 0.70 / 0.72, hybrid 0.72 / 0.74. Hand-written cohort: unavailable (0 records) |
| `rca preflight`, `build-catalog` (9 s), `backfill --days 8` (22 s), `rca start --demo-mode` | OK. `/healthz` on 8100 and 8200 answer; `/api/monitors` shows 14 monitors, all `ok` |
| `rca inject CL-05` | Injected at 14:16 UTC. See section 3 for what the investigator did with it |
| **Not run** | Browser/axe tests (`tests/browser`, needs `npm install` and Playwright against the internal registry setup); the deliberately failing "owed" edge-case stubs (`PROGRESS.md` says 183; they are the plan's 92 edge cases not yet proven); `rca calibrate` and `rca tune-detector` (slow, and their results are committed); any call to a real model (no endpoint credentials exist) |

## 3. Mentor's four questions

| # | Question | Status | Evidence |
|---|---|---|---|
| Q1 | Why an agent rather than code? | **Missing** | The only executor is a fixed checklist (`agent/checklist.py`, `agent/runner.py`). That is effectively SYS-R. There is no agent loop to compare it against, no planner, no unconfigured-slice proposal, no free-text labelling, no follow-up (`console/templates/investigations.html` disables the follow-up box) |
| Q2 | How are the top 3 causes identified? | **Divergent / Partial** | Repo ranks by per-signal supports/contradicts and a High/Medium/Low rubric (`spec/causes.toml`, `spec/thresholds.toml`, `constants.CONFIDENCE_LEVELS`). It has **no explained-share-of-the-drop attribution**: no matched-baseline excess, no Shapley (grep finds neither). Only `mix_vs_rate` gives a split, and only for traffic mix. The label evaluator and verdict code do not exist yet |
| Q3 | Several causes in one session? | **Partial** | Compound incidents exist in the generator (10 of 50 held-out, `generator.toml`) and each cause has a distinct stage footprint (`causes.toml` `home_stages`). Telemetry is **bucket aggregates only**, with no session-level exposure flags, so a "session saw fee and failed payment" split is not possible |
| Q4 | Scenario cards per synthetic scenario | **Done for 13 scripted incidents** | `spec/incidents/checklist.toml` has root cause, decoy, knobs and card text; 450 corpus records are drafted from cards. Cards for the tuning/held-out sets are generated by `eval-generate`, which is not built |

## 4. Traceability: Track B requirements

Status: **Done / Partial / Missing / Divergent**.

| ID | Requirement | Status | Evidence / note |
|---|---|---|---|
| I-1 | Written spec | Partial | `spec/*.toml` and `docs/*`; the plan (`rca-capstone-plan`) lives outside the repo on the author's laptop |
| I-2 | What it must refuse | Missing | No refusal policy, no refusal prompts |
| I-3 | What a correct answer looks like | Partial | Truth store has the cause and knobs per incident; no gold shares, outcome labels or tolerance |
| I-4 | 60-100 gold items **frozen before code** | **Missing** | No gold set; no tags (`git ls-remote --tags` empty). Spec plans 40 tuning + **50** held-out. 50 is below the 60 minimum; no follow-up questions are planned |
| II-1 | Single-prompt baseline | Missing | |
| II-2 | 3 prompting strategies compared | Missing | |
| II-3 | Small-model break log | Missing | The real model has never been called |
| III-1 | RAG over 500-2,000 docs | **Divergent (below minimum)** | 473 docs (450 scripted + 23 reference); 0 of 50 hand-written. Pack says about 511. Checker refuses to pass |
| III-2 | Chunking experiments | Missing | One chunking scheme (`rag/index.py`) |
| III-3 | Hybrid BM25 + dense | **Done** | FTS5 + local BGE ONNX + RRF (`rag/search.py`), date-safe, filters before ranking |
| III-4 | Reranker | Missing | |
| III-5 | Citation-grounded answers | Partial | Evidence ids exist (`tools/base.py`); claim templates declare quotable fields (`spec-check` enforces). The validator that checks a report's claims does not exist |
| III-6 | Recall@k separate from end-to-end | Partial | hit@3/5 only on 50 scripted leave-one-out cases. No precision, MRR or hand-written split |
| IV-1 | Multi-agent / tool-using system | **Partial** | 13 read-only tools (**Done**); no LLM-driven agent |
| IV-2 | At least 3 tools | **Done** | 13 registered, spec-checked against `tools.toml` |
| IV-3 | Planner, executor, critic loop | Missing | |
| IV-4 | Persistent state | Partial | `agent/store.py`: durable investigations, append-only events, resume from checkpoints. No follow-up thread |
| IV-5 | Tool-failure handling | **Done** | `call_tool`: isolated read-only connection, timeout, one retry, always returns an `Evidence`, never raises; unavailable is never zero |
| IV-6 | Malformed JSON | Partial | `Gateway.chat_json`: up to 3 attempts, fence stripping, safe error. Unit-tested against a stand-in, never against the real model |
| IV-7 | Infinite-loop guard | Partial | `MAX_TOOLS = 20` and identical-call merge in the checklist; no loop exists to guard |
| IV-8 | Token and call caps | Partial | `CallBudget(limit=12)`, `max_tokens` per purpose (code), `fit_prompt(limit=6000)`. No token budget per investigation; `fit_prompt` is not used by any node |
| IV-9 | At most 10 steps per query | **Divergent** | Repo limits are 12 LLM calls and 20 tool calls, with no notion of an iteration. Needs a definition of "step" |
| V-1..V-3 | Accuracy, completion, tool calls | Missing | No harness |
| V-4 | Cost and latency | Partial | `llm_calls` table logs tokens and ms per call; no aggregation |
| V-5 | Failure taxonomy | Missing | |
| V-6 | Tracing (LangSmith/Langfuse/OTel) | **Missing** | Custom `investigation_events` and `llm_calls` tables only. Useful raw material, not a trace tool |
| VI-1 | Streamlit or React front end | **Divergent** | FastAPI + HTMX + Jinja console with read-only pages. Not Streamlit or React |
| VI-2 | Containerised | Missing | No Dockerfile |
| VI-3 | Rate limiting | Partial | FIFO single-model gate, bounded 429 retries (`llm/gateway.py`). No per-session limiter |
| VI-4 | Caching | Missing | |
| VI-5 | Prompt-injection tests | Partial | 4 planted-instruction artifacts exist as data (`spec/artifacts.toml` t119-t122); text results are flagged `untrusted: true`; log lines are sanitised (`tools/logs.py`). No tests running a model against them; 0 planted corpus docs |
| VI-6 | PII handling | Missing | Data is synthetic; no scrubber or output scan |
| VI-7 | Refusal behaviour | Missing | |
| VI-8 | Human-in-the-loop boundary | Partial | `remediation/plan.py`: catalog-only plan, canonical JSON, SHA-256 hash, preconditions; `remediation/audit.py`: append-only log with triggers. **No approval, execution or undo** (`docs/remediation/README.md`). The admin API with idempotency keys and `expected_current` exists on the shop side |

## 5. Correctness and design risks

| Check | Finding |
|---|---|
| Does the agent read the sealed truth? | **No (good).** `tests/boundary.py` scans the real tree and finds 0 breaches and all 7 deliberate ones; only `truth/store.py`, `shop/operator.py`, `shop/app.py` (and later scoring) import it. Published tables hold no cause ids. Test passes |
| Arithmetic done by the LLM? | **No, by construction.** Tools return `summary` and `numbers` computed in code; claim templates are filled by code. (Currently trivially true because no LLM is used) |
| Budgets enforced in code? | Partly. Call budget, per-call `max_tokens`, 90 s timeout, tool cap and 10-minute investigation deadline are code-enforced. No iteration cap, no token cap per investigation |
| Claims citation-validated? | Not yet. Contract exists (claim fields declared per tool); the validator is unbuilt |
| Secrets in the repo? | No keys or tokens found. Key read from env only; `Settings.llm_api_key` has `repr=False`; the logger redacts the key and bearer tokens (`core/logging.py`, tested). **But** `pyproject.toml` and `uv.lock` expose the author's employer's internal registry host with `allow-insecure-host` (TLS verification off for it). Also `corpus/PROVENANCE.md` names an internal AI tool. See G-3 |
| Fits the small-model context limit? | Unknown. Gateway caps `max_tokens` at 1,024 and `fit_prompt` trims to 6,000 estimated tokens, but there are no prompts yet and the real context window has never been confirmed |
| Eval set frozen before agent code? | **No.** There is no eval set, and agent foundation code already exists |
| Real model ever called? | **No.** README/PROGRESS: "No live endpoint credentials were configured or used". Streaming delivers only the final text |
| Corpus integrity | Pilot only: 450 records are deterministic synthetic drafts from the same generator, so retrieval scores on them mostly measure the generator. `REVIEW.md`: no human review. The hybrid 0.74 equals keyword 0.74 at hit@5, so it shows no hybrid gain yet (the repo says so itself) |
| Test health | 1,008 pass; 1 stale-test failure at HEAD; full run takes 10 min, so CI needs a fast subset |

## 6. Gap table

Effort in person-days, owner from the team list. Severity: blocker (cannot submit without), high, medium, low.

| # | Gap | Sev | Effort | Owner |
|---|---|---|---|---|
| G-1 | No LLM investigator loop (planner, labeler for free text, critic, verdict, report, follow-up) | blocker | 3 | Deepak (+ Eesha prompts) |
| G-2 | No evaluation set and harness: gold items, frozen tag, scorer, SYS-R / SYS-P / SYS-A0 / SYS-A | blocker | 3 | Maria (+ Deepak for runner) |
| G-3 | Not installable by anyone else: internal registry in `pyproject.toml`/`uv.lock` | blocker for graders and teammates | 0.25 | Deepak (**fixed 22 Nov**: pyproject and uv.lock now use public PyPI; see `docs/deviations.md`) |
| G-4 | Real model never exercised: endpoint, context window, quota and JSON behaviour unknown | blocker | 0.5 once creds exist | Neha (credentials), Eesha |
| G-5 | No explained-share attribution (Q2/Q3 answer) | high | 1.5 | Deepak + Maria |
| G-6 | Corpus 473 < 500 minimum; 0 of 50 hand-written; no human review | high | 1.5 | Neharika (+ all, 50 records) |
| G-7 | Held-out set planned at 50 (< 60) and no follow-up set | high | with G-2 | Maria |
| G-8 | No tracing (Langfuse/OTel) | high | 1 | Virendar |
| G-9 | UI is HTMX, requirement says Streamlit/React; follow-up and verdict screens unbuilt | high | 2 (Streamlit thin client) or 0 if accepted | Shivam / Neha to ask mentor |
| G-10 | No Dockerfile or clean-machine test | high | 1 | Shivam |
| G-11 | Guardrails missing: injection tests, PII, refusals, approval/undo, cache, per-session rate limit | high | 2.5 | Virendar |
| G-12 | "10 steps per query" not defined or enforced | medium | 0.25 | Deepak |
| G-13 | Retrieval: no reranker, no chunking comparison, no precision/MRR, hand-written split unavailable | medium | 1 | Neharika |
| G-14 | One failing test at HEAD (stale assertion) | low | 0.1 | Deepak (**fixed 22 Nov**, commit 081b271) |
| G-15 | Docs claim "green" while HEAD fails; plan lives outside repo | low | 0.25 | Neha |

## 7. Where Neha's design is better than the pack (keep it)

- **Detector** (CUSUM with measured per-monitor scale, tuned on real simulated history, restart-replay, data-gap suppression): more rigorous than the pack's plan. Keep.
- **Sealed truth with a scanner-enforced import boundary.** Stricter than the pack. Keep.
- **Calibration against injected incidents using seeded controls** (17 of 17, reproducible). This is also the machinery for counterfactual ground-truth shares (G-5, Phase 2).
- **Tool frame:** as-of rule (never returns data after the incident time), read-only isolated connections, timeouts, unavailable never conflated with zero. Better than the pack's contract.
- **Spec-as-single-source:** `spec-check` compares tools, signals and claim templates. Keep, and reuse for the citation validator.
- **Local ONNX embeddings:** no quota, no custom CA, deterministic. Better than calling the shared endpoint for 511 documents. Keep, and note the choice with alternatives.
- **Gateway discipline:** deterministic seeds, thinking off, metadata-only logging, bounded retries, one FIFO door. Keep.
- **Honesty conventions:** pilot labelling, "unavailable, not zero", no scored claim without data. Keep; these will make the report credible.

## 8. Prioritised fix list that fits by Fri 27 Nov

1. **Today (Sun):** G-3 (portable install), G-14, confirm endpoint (G-4), decide scope questions below, name branch.
2. **Mon-Tue:** G-2 freeze first (60 held-out + 30 follow-up + 20 dev, tag `eval-frozen-v1`), G-1 agent loop on the existing tools, SYS-R = the existing checklist plus a rule verdict.
3. **Tue-Wed:** G-5 shares, G-11 guardrails and their tests, G-8 tracing, G-6 corpus to 500+.
4. **Wed-Thu:** eval runs on dev then once on held-out, G-9/G-10, report and demo.
5. **Fri:** freeze, tag `v1.0-submission`.

**Cut list (in this order if time runs out):** hand-written 50 records (label the corpus honestly as synthetic plus however many exist, but reach 500 by adding generated reference/ticket documents); reranker; chunking comparison; Shapley (keep a simpler additive/footprint attribution and say so); Streamlit rewrite (put a thin Streamlit page or ask the mentor to accept the HTMX console); undo for remediation; transient-dip and compound families beyond the minimum.

## 9. Questions that change scope

1. Keep the repo's architecture and bolt the pack's agent contract on top (recommended), or realign the repo to the pack (6 causes, Streamlit, Shapley)?
2. UI: is the HTMX console acceptable for "Streamlit/React", or do we build a Streamlit front end?
3. Is there a chat endpoint yet (base URL, model, context window, token quota)? Nothing can be validated without it.
4. Gold set size: 60 held-out + 30 follow-ups (pack) vs 50 held-out (repo spec). Track B needs 60-100.
5. Which branch name should I create?
