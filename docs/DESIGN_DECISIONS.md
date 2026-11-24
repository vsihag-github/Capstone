# Design decisions

Status: written from the design and the stream summaries on 24 Nov 2026. **No number on this page was measured by this page.** Every
"evidence" cell names the file that holds the measurement, or says **unmeasured**. A target is a goal, not a result, and is marked
**[T]**. All data behind these decisions is synthetic (a simulated shop).

How to read it: one row per decision. *Alternatives* are what we looked at. *Why* is the reason we chose one. *Evidence* says whether
the choice is backed by a measurement. *Revisit when* is the event that should make us look again. Tensions between decisions are
in [TRADE_OFFS.md](TRADE_OFFS.md). The mentor asked for alternatives and reasons, and for every unusual setting to be called out;
settings that are unusual are marked **special setting** in the first column.

Sources used: `docs/review/EVAL_PLAN.md` section 5 (rows A1-A6, B1-B3, C1-C9, D1, F1-F3 start there), `docs/deviations.md`, and the stream
summaries `docs/review/streams/s1.md` to `s5.md`.

## A. Evaluation data and truth

| ID | Decision | Alternatives considered | Why this one | Evidence | Revisit when |
|---|---|---|---|---|---|
| A1 | Truth shares come from simulator **counterfactual re-runs** (control, each cause alone, both) | hand-labelled shares; shares guessed from the stage footprint; cause only, no shares | exact inside the simulated world, cheap, repeatable; a hand-labelled share cannot be checked | EVAL_PLAN s5 and Appendix A: 2.0-2.6 s per run, deterministic; share spread across three seeds up to 0.12 on the frozen set (`streams/s1.md`) | a real system with real incident labels is available |
| A2 | **Special setting:** the measure is **orders per started session** | `kpi` (click x cart) | `kpi` cannot see checkout causes (scripted incident CL-13 has `target_kpi_drop = 0.0`) | EVAL_PLAN s5; `spec/incidents/checklist.toml` CL-13 | a new cause appears that orders per session also cannot see |
| A3 | Shares are **Shapley**; alone-effect shares are stored beside them | alone-effect normalised only; order-dependent sequential credit | Shapley is symmetric and sums to 1 | differ by at most 0.035 on 3 compounds (EVAL_PLAN s5, Appendix A) | a grader prefers one convention; both are in the truth file |
| A4 | **Same-stage cause pairs are "not determined"**; share not scored, `multi_top3` still applies, a reply that says the split cannot be determined is correct (rule R6 caps them at 2) | force a share split; drop the pairs | aggregate telemetry cannot separate two causes that hit the same funnel stage; faking a split would be invented precision | `streams/s1.md` (15 compounds, 2 held-out pairs same-stage) | session-level telemetry exists (ROADMAP item 2) |
| A5 | Gold incidents are produced by a **seeded generator**, not written by a model | a model writes incidents; humans write them | the answer is known by construction; reproducible; no model in the truth | `streams/s1.md`; `tests/unit/test_harness_gold_generate.py` (rebuild is byte-identical) | never for truth; the text wording may change (see A8) |
| A6 | Sample sizes **20 dev + 60 held-out incidents, 30 follow-ups, 80 retrieval queries, 15 + 15 refusals** | smaller or larger sets | Track B floor is 60 items; endpoint time; human review time | half-widths at p = 0.5 of about 0.22 / 0.13 / 0.18 / 0.11 / 0.25, from the binomial formula (EVAL_PLAN s5) | a larger endpoint quota |
| A7 | **Special setting:** text-decisive incidents are **weak-number incidents** (effect near the 10% floor) with three relevant artifacts | a switch that hides the numbers entirely | the simulator has no "numbers cannot name the cause" switch | `docs/deviations.md` 23 Nov, gold data; `streams/s1.md` | the simulator gains such a switch |
| A8 | Wording of follow-ups, refusals, queries and planted items is **drafted by a language model and audited by code**; answers are derived by code from the sealed truth | humans write everything; a model writes answers | speed in one week; answers must never come from a model | `streams/s1.md` provenance string on every item; rules R1-R6 tested in `tests/unit/test_harness_gold_items.py` | a human writes the held-out wording |
| A9 | **Special setting:** frozen files are committed in `eval/`, so the held-out truth is readable in the repository | keep them in git-ignored `data/eval/` | a tag must point at a commit that contains the files | `docs/deviations.md` 23 Nov; `eval/MANIFEST.json` | the grader wants a sealed store (see SECURITY.md, held-out lock) |
| A10 | Held-out runs **once**, enforced by manifest hash, config hash and a lock file | trust the team | the programme rule | `src/rca/harness/guards.py`, `tests/unit/test_harness_core.py` | never |
| A11 | **Special data point:** requested effect windows were narrowed and the latency knob recalibrated after the first truth run found 3 of 60 held-out incidents outside their reachable range (rule R4); truth was recomputed and the first files discarded | keep the incidents and relax R4 | R4 exists to keep incidents inside what the cause can do | `docs/deviations.md` 23 Nov; `streams/s1.md` "State of the freeze" | n/a |
| A12 | Statistics: **paired bootstrap** for intervals and differences, **exact McNemar** for binary pairs | t-tests; no tests | small n, binary outcomes, same items for every system | `src/rca/rag/stats.py`; EVAL_PLAN s5 | n grows past a few hundred |
| A13 | Claims are made only when a difference exceeds the interval **and** is at least 0.10 (retrieval) or 0.15 (systems) | report every gap | with n = 20-80 most gaps are noise | `rca.rag.eval_v2.compare`; EVAL_PLAN 2.2 and 2.4 | more items |

## B. Retrieval, corpus and embeddings

| ID | Decision | Alternatives considered | Why this one | Evidence | Revisit when |
|---|---|---|---|---|---|
| B1 | Corpus of **1,000 scripted incident records + 23 reference documents = 1,023** | the earlier 450-record plan; 500 minimum with hand-written ones | the project owner set 1,000 records; the programme allows 500-2,000 | `docs/review/CORPUS_AUDIT.md` "Scaling to 1,000"; `python -m rca.corpus.audit` reports 0 findings | a real corpus exists |
| B2 | **Special data point:** the corpus is **synthetic, from one generator**, with 665 distinct words in about 179,000 | hand-written records; a public incident dataset | consistency with the specification could be guaranteed; realism could not | `CORPUS_AUDIT.md` measured limits; hand-written records are not done (`docs/deviations.md` 16 Nov) | ROADMAP item 1 |
| B3 | **Hosted embeddings by default, local ONNX as fallback** (`RCA_EMBEDDER=auto`) | local only; hosted only | the programme provides the hosted service; the local model keeps tests offline | cosine 1.0000 (min and mean) between hosted and local, identical hit rates (`ENDPOINT_CHECK.md`) | the hosted quota proves too small |
| B4 | **Special setting:** two certificates, `LLM_CA_CERT` (chat) and `EMBEDDINGS_CA_CERT` (embeddings), TLS verification always on | one bundle; disabling verification | the two services present different certificates; TLS is never switched off | `docs/deviations.md` 22 Nov; `src/rca/llm/client.py` line 50 `verify=...or True` | the endpoints get a public certificate |
| B5 | **Special setting:** embedding chunks cut client-side at 512 tokens (markers included) | refuse long chunks; let the server answer 422 | same vector as the local encoder, no failed index builds | server accepts 512 and refuses 513; cut-text cosine 1.0000; longest corpus chunk 171 tokens (`ENDPOINT_CHECK.md`) | documents longer than 512 tokens are added |
| B6 | **Hybrid retrieval (keyword + vector, RRF) kept, but not claimed better** | keyword only; vector only | the design needs symptom words and ids; the data does not show a gain | 1,000 records, 50 leave-one-out cases: hybrid hit@3/@5 0.56/0.62, keyword 0.48/0.62, vector 0.52/0.66, inside noise, chance not subtracted (`CORPUS_AUDIT.md`); the v2 ablation is **pending** (see EVALUATION_RESULTS.md) | the v2 ablation says otherwise |
| B7 | Retrieval is evaluated by **precision, recall, MRR** with a **chance baseline** beside every number; queries without a cause form a separate cohort | the old "hit@k" alone | random retrieval scores 0.30 / 0.43 at hit@3 / @5 on the old 50 queries, so hit@k flatters | EVAL_PLAN 2.2 [M]; `src/rca/rag/eval_v2.py` (chance verified against brute force in `tests/unit/test_rag_v2.py`) | n/a |
| B8 | **Chunking A** (one summary chunk per incident, one chunk per reference section) is the default; **B** (windows of about 128 tokens, overlap 32) is the experiment | B only | A keeps one incident per hit; B is the required chunking experiment | `src/rca/rag/index.py`; ablation **pending** | the ablation shows B ahead |
| B9 | A **listwise LLM reranker** (one call per query, guided JSON, candidate labels D1..Dn, retrieval order on failure) | a cross-encoder model; no reranker | the template requires a reranker; it adds no second model to the system | `src/rca/rag/rerank.py`, tests with a fake model; live measurement **pending** | the measurement shows no gain, or the call budget is too tight |
| B10 | A past incident document is a **hint, never evidence** about the current alert | treat similar incidents as proof | the corpus comes from the same generator as the gold set, so look-alikes always exist | `docs/RESPONSIBLE_AI.md` s2; EVAL_PLAN 1.5 | n/a |

## C. Model, endpoint and token settings

| ID | Decision | Alternatives considered | Why this one | Evidence | Revisit when |
|---|---|---|---|---|---|
| C1 | **Special setting:** prompt tokens counted with the **exact Qwen3-8B tokenizer plus a fixed 17-token overhead** | the character estimate (3.2 characters per token); a safety factor | the estimate undercounted JSON by 40-47% and overcounted prose by about 40%; a prompt "fitted" to 6,000 could be about 10,000 real tokens | exact equalled the server on 6 prompts and 1 probe (`ENDPOINT_CHECK.md`, `tests/unit/test_llm_tokens.py`) | the model or tokenizer changes |
| C2 | **Special setting:** a **pre-flight guard** keeps prompt + `max_tokens` + 16 margin <= 8,192; ladder: trim parts, shrink `max_tokens` (not below 128), reject | send and let the server refuse | a refused call wastes the single endpoint slot | 1,000-set property test in `tests/unit/test_guard.py` | the window is raised |
| C3 | **Special setting:** thinking **off** (`enable_thinking=false`) | thinking on | thinking text would consume the 8,192-token window | no thinking text in replies (`ENDPOINT_CHECK.md`); **accuracy effect unmeasured** | an ablation can afford the tokens |
| C4 | **Special setting:** temperature 0 and a fixed seed per (investigation, purpose, attempt) | sampling | repeatability | parameters accepted (`ENDPOINT_CHECK.md`); **determinism not yet measured** (planned check: 5 incidents x 2 runs) | the determinism check fails |
| C5 | Guided JSON through `response_format=json_object` | schema-level guided decoding; free text then parse | cheap, accepted by the endpoint | accepted; one `chat_json` call, one attempt (`ENDPOINT_CHECK.md`); `json_schema` untested | invalid-output rate is high in live runs |
| C6 | `max_tokens` set per node (planned: planner, labeler, critic 300; reporter 700) | one global value | the reporter needs room, the others do not | decode about 45 tokens/s measured; 700 tokens is therefore about 15 s, **extrapolated** (EVAL_PLAN s4) | live latency differs |
| C7 | **Step = one LLM call; cap 10** | the repo's earlier 12 LLM + 20 tool calls; step = planner iteration | cannot be accused of exceeding Track B's 10 | `rca.harness.schema.STEP_CAP`; calls per incident (assumed 8) **unmeasured** | the programme redefines a step |
| C8 | **SQLite response cache** keyed by SHA-256 of the canonical request, with record and replay and held-out entries that cannot be deleted | no cache; a file cache | one endpoint slot for the team, 6.8 h of planned key time; replay is the demo safety net | `src/rca/llm/cache.py`; `tests/unit/test_cache.py` (replay costs 0 calls, a changed prompt misses) | n/a |
| C9 | The endpoint's limits are treated as **hard**: 1 active request per key, 60/min, 8,192 tokens, `max_tokens` 1-1,024 | assume more | they come from the learner guide; the smoke test prints but does not verify them | `ENDPOINT_CHECK.md` | the provider changes them |
| C10 | **No frontier model** in the evaluated system; the judge is the same 8B model on binary items, validated against humans | a stronger offline judge; humans only | the programme forbids a frontier model in the system; 180 outputs are too many for humans alone | EVAL_PLAN 2.3; judge agreement **pending** | judge-human kappa < 0.6 (then that item is human-only) |

## D. Decision engine and agent

| ID | Decision | Alternatives considered | Why this one | Evidence | Revisit when |
|---|---|---|---|---|---|
| D1 | **Code computes every number**, the verdict, the confidence level, the ranking and the shares; the model reads text and writes prose | let the model compute or rank | an 8B model misreads and miscalculates | `src/rca/agent/verdict.py`, `attribution.py`, `validator.py`; 101 + 114 + 10 unit tests (`streams/s2.md`) | never |
| D2 | **Rule-based baseline** (rules, 0 model calls) is the **strong baseline**, the same 13 tools and budget | a weak "no retrieval" baseline | an agent must beat a competent checklist to claim anything | 12 of 13 scripted incidents meet their pass rule (`streams/s2.md`; CL-13 is `xfail`) | the agent does not beat it: report "not supported" |
| D3 | **Special setting:** statistics tools start at the **trigger bucket**, not at onset minus 3 hours; change-log look-back onset minus 6 h | the checklist's old window | the old window dilutes the effect about 5x (CL-02 cart-per-click fell 4% in the window against 29% on re-test) | `docs/deviations.md` 23 Nov; `streams/s2.md` | detector onset estimates improve |
| D4 | A change up to the end of the trigger bucket counts as **aligned** | the spec's strict window | the detector's onset runs early, up to 15 minutes; an alarm cannot precede its cause | `streams/s2.md` | n/a |
| D5 | **Special setting:** **Medium confidence** = weighted score above 0, no critical signal contradicted, at least one critical or aligned support. High is the spec's rule verbatim | Medium = any support | one weak non-critical support would name inventory in CL-09 where its data is missing | `streams/s2.md`; `tests/unit/test_verdict_engine.py` | the spec defines Medium |
| D6 | **Unavailable evidence is never zero**: it weighs nothing and blocks High for critical signals | treat missing as "no" | absence of data is not evidence of absence | `streams/s2.md` | n/a |
| D7 | Attribution splits the loss in log space by funnel stage, assigns each stage to the cause whose home stage it is, then Shapley | alone-effect normalisation; sequential decomposition | the measure is a product of stage rates; sequential is order-dependent | share MAE 0.067 and dominant-cause accuracy 15/16 on a 20-pair grid, **one seed, true cause set given, no interval** (`streams/s2.md`) | the T3 truth grid is scored |
| D8 | **Digest reducer**: at most 80 tokens per tool result, **110 for `funnel_compare`**, with `evidence(id)` zoom | raw output; 200-character summaries | 12 raw results were 6,373 tokens; seven quotable numbers of `funnel_compare` need up to 101 with the header | digest tokens min 15, median 56.5, p90 80, max 109 on 48 real `Evidence` records (`streams/s4.md`) | claim templates change |
| D9 | **Citation validator**: claims carry evidence ids and verbatim quotes; numbers are placeholders filled by code | trust model text | an unsupported claim is the F5 failure | 100 of 100 seeded defects detected, 0 false alarms in 100 clean reports (`streams/s2.md`) | n/a |
| D10 | **Stateless nodes** with a code-built brief; no growing chat history | one long chat | the 8,192 window | design only: `docs/review/AGENT_DESIGN.md` s3; **agent not yet built** | the agent is built and the context ladder is run |
| D11 | The agent never overrides the verdict engine; it supplies evidence | agent decides the verdict | keeps the claim testable (H1-H3) | `AGENT_DESIGN.md` s1 | H1-H3 are unsupported |
| D12 | Fallback if the loop is late: **planner-only agent** (the model picks the next tool, the verdict stays code) | no agent | a checkpoint in TASKS.md | TASKS.md checkpoints | n/a |

## E. Safety and delivery

| ID | Decision | Alternatives considered | Why this one | Evidence | Revisit when |
|---|---|---|---|---|---|
| E1 | **Human approval with undo**: typed `APPROVE <hash[:8]>`, plan hash checked at approval and execution, append-only audit log, undo through the shop's reapply routes, demo shop only | automatic fixes; approval by button | the model must never change a system alone; a typed phrase is deliberate | `tests/unit/test_hitl.py`, `test_hitl_api.py` | a real shop is connected (then re-do the threat model) |
| E2 | Tool whitelist and **no raw SQL**: a tool search containing SQL-looking text is refused | allow and escape | a false positive is cheaper than a leak | `src/rca/safety/whitelist.py`; `tests/unit/test_safety.py` | false refusals show up in the live probes |
| E3 | Untrusted text is **wrapped and quarantined** before the model sees it | trust the corpus | the corpus and tickets contain planted instructions by design | `src/rca/safety/untrusted.py`; `test_safety.py`; live paired runs **pending** | live runs find a success |
| E4 | Rule-based **refusal classifier**, fixed refusal message | a model classifier | cheap, testable, no model call | 30 of 30 on author-written fixtures (offline, tuned with the rules; `RESPONSIBLE_AI.md` s7) | held-out items find misses |
| E5 | **Streamlit** front end, not HTMX | keep the HTMX console | Track B requires Streamlit or React; the HTMX pages stay as read-only backend | `docs/deviations.md` 22 Nov; `tests/unit/test_ui_screens.py` | n/a |
| E6 | **Public PyPI index** and a hash-pinned `uv.lock` | the internal registry (with `allow-insecure-host`, which turns TLS checking off) | `uv sync` failed outside that network, and it weakened TLS | `docs/deviations.md` 22 Nov: no pinned version moved, hashes kept | a grader needs an offline install |
| E7 | **Python 3.12 pinned** by `.python-version`; `uv` for installs | any 3.x; pip | a locked, repeatable environment | `.python-version`, `uv.lock`; CI uses the lock (`tests/unit/test_docker_files.py`) | a dependency drops 3.12 |
| E8 | One Docker image, three roles; non-root, read-only filesystem, capabilities dropped, loopback ports | one image per service; root | smaller surface | `tests/unit/test_docker_files.py` (static only); **Docker not yet run** | the image is built and run |
| E9 | Replay mode (recorded investigations) is the **demo safety net** | live only | one endpoint slot, 60 requests a minute | `src/rca/llm/cache.py`; `ui` replay screen | n/a |

## F. Process and tooling

| ID | Decision | Alternatives considered | Why this one | Evidence | Revisit when |
|---|---|---|---|---|---|
| F1 | Statistics windows, digest budgets and confidence rules are recorded in `docs/deviations.md` with dates, not silently changed | edit the plan | the grader should see every departure | `docs/deviations.md` | n/a |
| F2 | **Ruff line length 130**; files under 600 lines; no system clock outside `core/clock.py` | defaults | generated stubs wrap; a meta test enforces the clock rule | `docs/deviations.md` step 0; `tests/meta/test_no_system_clock.py` | n/a |
| F3 | Import boundary: the investigator and the UI cannot import `rca.truth` or `rca.harness`, or call `/operator` | trust | keeps the sealed truth sealed by code | `tests/boundary.py`, `tests/unit/test_truth_boundary.py`, `tests/unit/test_harness_boundary.py` | n/a |
| F4 | The week-1 gate (freeze the evaluation set and record baselines before agent code) was **missed**; we kept the order afterwards: tag, baselines, then LLM nodes | pretend it was met | honesty; the order still protects independence | `docs/deviations.md`; EVAL_PLAN 1.6; the tag `eval-frozen-v1` is **not yet created** | n/a |
| F5 | Unit suite is slow (about 4 minutes; the whole suite about 10) because the digest and gold tests build real simulated histories | mock everything | the tests check real behaviour | `streams/s4.md`, `CLAUDE.md` | CI time hurts |

## What is not decided yet

* Whether the three prompting strategies are exactly structured-JSON + few-shot, chain-of-thought or self-consistency, and decomposition
  (OUTLINE.md R4 recommends it; the runs are **pending**).
* The `dev-final-v1` configuration (prompts, thresholds, judge prompt): frozen only after the dev iterations.
* The root-hash convention: `freeze.py` and `schema.root_hash` compute it differently and the freeze tag text differs from what the guard reads (task G2 in
  TASKS.md; details in `docs/EVALUATION_DATASET.md` section 4). Until the guard calls `freeze.verify()`, a held-out run is refused, which is the safe side.
