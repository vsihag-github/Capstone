# Task list (source of truth for the LLM sessions)

Scope is the full plan in `EVAL_PLAN.md` at its original sizes (20 dev + 60 held-out incidents, 30 follow-ups, 15 + 15 refusals, 80 retrieval
queries, guardrail probes), plus a **1,000-record corpus**. Nothing is descoped. Tasks have no owners: each session takes the tasks of
one stream. Mentor meeting: **Tue 24 Nov evening**. Submission: **Fri 27 Nov, 12:00 IST**.

Programme limits for reference: corpus **500-2,000** documents (1,000 incident records + 23 reference documents = 1,023 fits); agent at most
10 steps per query; 60-100 gold items frozen before agent code; no frontier model in the evaluated system.

## Status (23 Nov, after merging S1-S5)

Built and merged: T1-T22 (see `docs/review/streams/s1.md` ... `s5.md` for what each stream built, measured and left). **Not done:** the human review of
the gold cards, the `eval-frozen-v1` tag, the Rule-based baseline and Single-prompt baseline baselines on gold, and everything from T23 onward. Integration gaps found while
merging, owned by stream S6 below. **Held-out truth is committed in `eval/truth/`: no session that writes prompts or agent code may read it.**

## Pending for 24 Nov morning (everything below must be done before the mentor meeting on the evening of 24 Nov)

State at the end of 23 Nov: streams S1-S6, review, D1-D3, goldfix merged; D2 docs merged as of its last push; `stream/s7` (live verdict path, replay recording,
tracing context, demo-mode queue fix, monitors warm-up text) still running. Gold set re-frozen (root hash `b942c929...`), tag not created.

| # | Pending item | Why it matters | Notes |
|---|---|---|---|
| P1 | Merge `stream/s7`; rebuild Docker (`docker compose up --build`) and run `tools/demo_prewarm.py` against it | the live demo has no verdict today; in Docker investigations never start (demo mode skips collection) | Docker already came up healthy on 23 Nov |
| P2 | Human review of the flagged gold cards, then create the tag `eval-frozen-v1` | the week-1 gate; no baselines or agent code count before it | `uv run python tools/render_gold_review.py`; flagged items in `GOLD_PRESCREEN.md` and `streams/goldfix.md` "Left for the human review"; tag command from `uv run python -m rca.harness.freeze --tag-dry-run` |
| P3 | Rule-based baseline held-out run and Single-prompt baseline (3 strategies on dev, the best on held-out), then tag `baseline-recorded-v1` | template requirement II; the agent must beat these | Single-prompt baseline is not built; name the 3 strategies (structured JSON few-shot, chain-of-thought or self-consistency, decomposition) |
| P4 | Server-side refusal check on the follow-up route (today the classifier runs only in the Streamlit chat), then run the 30 gold refusal items once, untuned | the refusal policy must hold when the API is called directly; the gold measurement is the real result | do not tune patterns against the gold prompts afterwards |
| P5 | Agent loop T23-T26 (planner, labeler, critic, reporter) with the fallback "planner-only agent" if late | the missing core deliverable | design in `AGENT_DESIGN.md`; no model-written node before P2 and P3 |
| P6 | Live evaluations: reasoning judge (calibrate against human grades), retrieval ablations on the live embeddings endpoint, held-out single run | the evaluation report and the failure taxonomy are empty without them | endpoint budget in `EVAL_PLAN.md` |
| P7 | Live `llm:` traces in Langfuse and the dashboard screenshots (slots S1-S5 in `OBSERVABILITY.md`) | deliverable "trace dashboard showing real query executions" | needs P5 |
| P8 | 12-page report: `uv run python tools/build_report.py` builds `data/report/REPORT.pdf` from `docs/report/REPORT.md` (10 of 12 pages on 23 Nov with the new layout, results pending, not padded; it fills only as the run artifacts exist; needs `uv run playwright install chromium` or `RCA_CHROMIUM`) and a 10-minute demo script and recording (`docs/DEMO_SCRIPT.md` is a first draft) | deliverables | numbers only from run artifacts (`tools/render_docs.py`) |
| P9 | Clean-machine test (`tools/clean_machine_test.sh`) and a full-suite run on a fast machine | D2's `DEPLOYMENT.md` results are placeholders | two tests that need `models/` skip without it |
| P10 | Tag `v1.0-submission` (human confirms) | final submission, Fri 27 Nov 12:00 | |

### Remaining work: method and estimates (24 Nov; items are numbered W1 to W17)

Estimates are judgement, not measurements. **Build** = elapsed time for a session (or two in parallel) to write, test and merge, based on how long streams S1 to S7 took (about 0.5 to 1.5 hours each); **Key** = exclusive time on the shared chat endpoint from `EVAL_PLAN.md` section 4 (about 3 to 8 s per call, one request at a time; those per-call times are fitted to short outputs, the long report call is extrapolated); **Human** = a person. The agent loop is the main uncertainty: the plan assumes about 12 dev iterations of Full agent.

| # | Work | How | Build | Key | Human |
|---|---|---|---|---|---|
| W1 | Gold card review, tag `eval-frozen-v1` | `render_gold_review.py`, check flagged items, run the tag command from `freeze --tag-dry-run` | 0 | 0 | 45 min |
| W2 | Rule-based baseline held-out run (one time, guarded) | `rca eval-run --split heldout --system rules --config <frozen config> --confirmed-by <name>`; 60 worlds at about 14 s each | 0.5 h (config file, guard checks) | 0 | confirm start |
| W3 | Single-prompt baseline with three prompting strategies | new `harness/systems/single_prompt.py`: one call over a digest of all tool results; strategies named as the template asks (for example structured JSON with few-shot, chain of thought, decomposition); dev run, pick the best, then one held-out run; tag `baseline-recorded-v1` | 1.5 h | 0.7 h | confirm tag |
| W4 | Server-side refusal check and the 30 gold refusals | call `refusal.classify` in the follow-up route (`console/plans.py`), then run the 30 items once, untuned | 1 h | 0.1 h | 0 |
| W5 | Agent loop T23 to T26: planner, labeler, critic, reporter, follow-up | `agent/graph.py`, `nodes.py`, `prompts.py` per `AGENT_DESIGN.md`: stateless nodes with a code-written brief, guided JSON, digests, one critic call, reporter writes placeholders, validator checks; Full agent and Agent without retrieval as harness systems. Fallback by Wed 18:00: planner-only agent | 5 to 7 h (two sessions in parallel) | 2.6 h dev iterations and A0 | 0 |
| W6 | Component evals: planner snapshots, labeler, determinism check | the dev items listed in `EVAL_PLAN.md` 2.3 | 1.5 h | 0.5 h | 0 |
| W7 | Retrieval with the hosted embeddings, reranker and chunking comparisons | rerun `rca.harness.gold` with the remote encoder, add the reranker and chunking B runs; paired bootstrap | 1 h | small (about 150 embedding requests, 160 reranker calls) | 0 |
| W8 | Judge calibration and validation | two people label 30 dev outputs, tune the judge prompt (at most 3 rounds), freeze its hash in `dev-final-v1`; after the held-out run label 30 held-out outputs once | 1 h | 0.1 h | about 1 h each for two people, twice |
| W9 | Context ablation ladder | the reduced ladder C0, C2, C5 at two budgets on dev; first thing cut if time is short | 1 h | 1.1 h (evening batch) | 0 |
| W10 | Held-out run, Thu 13:00 to 17:00 | Agent without retrieval, Full agent, judge, follow-ups, refusals, injection and PII paired runs, one time | 0.5 h (config, checks) | 1.9 h | confirm start |
| W11 | Failure taxonomy | add class F7 (retrieval miss) to `harness/taxonomy.py`, run the classifier over held-out failures, humans confirm, render the table | 1 h | 0 | 30 min |
| W12 | Langfuse trace evidence | dev runs with tracing on; screenshots of trace list, one span tree, one `llm:` span, one guard-trimmed call | 0.5 h | 0 | 20 min (a login is needed) |
| W13 | Report and results | `tools/render_docs.py` fills the blocks from run artifacts, then write the discussion, add charts, reach exactly 12 pages with `tools/build_report.py` | 3 h | 0 | review 1 h |
| W14 | Demo | rebuild Docker with the live path, rehearse the 10-minute script, record the video, keep the Replay file as fallback | 1.5 h | 0 | 1.5 h |
| W15 | Clean-machine and full-suite runs | `tools/clean_machine_test.sh`, full pytest on a fast machine, fix what breaks | 1 h | 0 | 0 |
| W16 | Optional: detection per gold item; recovery after the approved fix | report detected and alert delay per world; apply the rollback in the incident's world and compare the KPI with the counterfactual | 1 h and 3 to 4 h | 0 | 0 |
| W17 | Submission | tag `v1.0-submission` after a docs and repository sweep | 0.5 h | 0 | confirm tag |

**Totals.** Key time about 7 hours (plan: 4.9 h dev, 1.9 h held-out, plus retrieval and refusals), which fits the windows in `EVAL_PLAN.md` only if the endpoint is not shared away. Sequential build time is about 20 to 24 hours; with two or three sessions in parallel and the key used while builds proceed, about 12 to 16 hours of elapsed work. Human time is about 6 to 7 hours in total, mostly W8, W13, W14 and W1.

**Critical path:** W1 (tag) then W2 and W3 (baselines) then W5 (agent end to end on at least 5 dev incidents by Wed 25 18:00) then dev-final on Thu 26 12:00, then W10 (Thu 13:00 to 17:00) then W11 and W13 (Fri morning) then W17 by Fri 27 12:00. W4, W6, W7, W8, W9, W12 and W15 run beside it. If W5 slips, the planner-only fallback keeps the held-out window; if the endpoint is unavailable, W9 and W16 are cut first (see the cut list in `EVAL_PLAN.md` section 4).

### Where each work item runs (24 Nov; no names, only where)

The cloud sandbox cannot reach the upGrad endpoints and cannot see `.env`, so work splits by what it needs. **Local** = a Claude Code session on the
user's machine with `.env` and certificates (`docs/HANDOFF.md`); **cloud** = an offline branch tested against the fake model; **human** = a person.

| Items | Where |
|---|---|
| W1 card review and tags, W2 rule-based baseline held-out run (needs the new `rules-frozen-v1` tag, see `docs/deviations.md` 24 Nov), W10 held-out run, W17 submission | human starts them; local runs them |
| W3 single-prompt baseline | cloud builds (branch `stream/single-prompt`), local tunes on dev, records and tags |
| W4 server-side refusal, W11 failure taxonomy F7, W16a detection per item | cloud (branch `stream/refusal-and-taxonomy`) |
| W5 agent loop | cloud builds offline (branch `stream/agent`), local runs the dev iterations (W6, W9) |
| W7 retrieval with hosted embeddings, W8 judge calibration, W12 Langfuse screenshots, W14 demo, W15 clean-machine test | local and human |
| W13 report | cloud tooling (branch `stream/report`), local builds the final PDF after the runs |

Branch prompts for the sessions that are gated by the freeze tag (single-prompt and agent) are in `docs/review/NEXT_SESSIONS.md`; launch them when the tag
and the rule-based baseline record exist.

### S6 integration glue (new; files: `src/rca/harness/{gold,worlds}.py`, `src/rca/harness/systems/*`, `src/rca/ui/report_adapter.py`, minimal edits to S3's `schema.py`, `guards.py`, `run.py`)
| # | Task | Acceptance test |
|---|---|---|
| G1 | Load S1's frozen `eval/` into S3's harness types without changing any frozen file (map `id`->`item_id`; families single / text_decisive / evidence_missing to the harness names; pass rule, outcome, causes, shares, same-stage flag and decisive artifact from the truth row; retrieval queries and relevance rules) | root hash still `364c44af...`; all 80 incidents, 30 follow-ups, 80 queries load |
| G2 | One root-hash convention: the held-out guard calls S1's `freeze.verify()` and compares the root with the tag message (S1's tag text is "Root hash <hex>") | guard tests pass with S1's real manifest; tampering is refused |
| G3 | Systems must not see `family`, `pass_rule`, `incident`, `effects`, `seed` or any truth: the runner builds the world and hands a system only `{item_id, split, world, incident context}` (the context as the detector produces it, like `agent/queue.py`) | a planted system that tries to read those keys fails; boundary tests pass |
| G4 | `run_item` for Rule-based baseline: build the world, build the `ToolContext`, run `rca.agent.rule_baseline.run`, return the harness `SystemOutput`; then run `eval-run --split dev --system rules` on all 20 dev incidents (never held-out) and record the metrics | per-item JSONL and metrics for 20 dev incidents; deterministic twice |
| G5 | Retrieval evaluation v2 on the 50 generated queries (rule-based relevance) for keyword / vector / hybrid with the chance baseline (offline, local embedder) | metrics file; chance baseline reported beside every number |
| G6 | Adapter between `rca.agent.validator.Report/Claim` and `rca.ui.report.Report`, both directions | round-trip test; a validated report renders on the verdict screen |
| G7 | CLI: wire `eval-generate` to `rca.harness.snapshot.main` and `eval-freeze` to `rca.harness.freeze.main` | `test_cli` updated; commands run |

## Rules for every session

1. Read `CLAUDE.md`, `docs/review/EVAL_PLAN.md` (design) and this file. Take **only your stream's tasks**; edit **only your stream's files**.
2. Work on your own branch `stream/<name>` cut from `feature/upgrad-endpoints`; commit small; push the branch; finish with `git pull --rebase`
   against `feature/upgrad-endpoints`, then push. Never push to `main` or force-push. Do not edit `uv.lock` or `pyproject.toml` unless your
   stream says so (S4 owns dependency changes).
3. Every task ends with its acceptance test passing: `uv run ruff check src tests tools` clean, the tests you added pass,
   `uv run pytest tests/unit -m "not owed" -q` still passes. Add tests for every new module; mutation-style tests for every rule.
4. Cloud sessions cannot reach the Qwen3-8B or embeddings endpoints. Build against `tests/doubles/fake_llm.py` (extend it if you need to);
   tasks marked **[live]** are finished later in a session that can reach the endpoints. Never call or print keys; never read `.env`.
5. Honesty: label synthetic data as synthetic, targets as targets; record every departure in `docs/deviations.md` (dated, with the reason).
6. When done (or blocked), write a short summary to `docs/review/streams/<name>.md`: what was built, how it was tested, what is left, and
   anything another stream must know. Push it.

## Streams and the files each owns

| Stream | Tasks | Owns (do not touch other files) |
|---|---|---|
| S1 gold data | T1-T5 | `src/rca/harness/{generate,snapshot,truth,items,freeze}.py`, `spec/incidents/generator.toml`, `src/rca/core/spec/checks.py` (generator check only), `tests/unit/test_harness_gold*.py`, `tests/unit/test_spec_checks.py` (the pinned size) |
| S2 decision engine | T6-T9 | `src/rca/agent/{verdict,attribution,validator,rule_baseline}.py`, tests for them |
| S3 harness and retrieval | T10-T12 | `src/rca/harness/{run,score,metrics,stats,judge,report,taxonomy,review}.py`, `src/rca/rag/*`, `src/rca/cli.py` (eval-* wiring only), tests |
| S4 infrastructure | T13-T16 | `src/rca/llm/{guard,cache}.py`, `src/rca/llm/gateway.py`, `src/rca/agent/digest.py`, `src/rca/obs/*`, `pyproject.toml`/`uv.lock` (Langfuse only), tests |
| S5 safety and delivery | T17-T21 | `src/rca/safety/*`, `src/rca/remediation/*`, `src/rca/ui/*`, `Dockerfile*`, `docker-compose*.yml`, `.github/workflows/*`, `docs/RESPONSIBLE_AI.md`, tests |
| Corpus | T22 | `src/rca/corpus/*`, `spec/documents.toml`, `corpus/*`, `tests/unit/test_corpus_*.py` |
| Agent (starts only after the freeze tag) | T23-T26 | `src/rca/agent/{graph,nodes,prompts,followup}.py`, `src/rca/harness/systems/*` |
| Report | T27-T28 | `docs/report/*`, `docs/MENTOR_UPDATE.md`, `docs/DEMO.md` |

**The gate:** no LLM node (T23 onward) is written before the annotated tag `eval-frozen-v1` exists and Rule-based baseline and Single-prompt baseline are recorded on the
held-out set (`baseline-recorded-v1`). We are already late against the week-1 gate; `docs/deviations.md` says so.

## Tasks

### S1 gold data
| # | Task | Depends on | Acceptance test |
|---|---|---|---|
| T1 | Change `spec/incidents/generator.toml` to dev 20 (single 2/cause = 14, multi 3, no-knowable 3) and held-out 60 (single 4/cause = 28, multi 12, no-knowable 20: outside 6, transient 6, missing 8); update the pinned test | - | `rca spec-check` passes; sums enforced; fingerprints unique |
| T2 | `eval-generate`: build, deterministically from a seed, the world of each gold incident (history plus injected fault via the real operator, the detector's incident context, scenario card) in a throwaway folder; store only the spec, seed and truth, not the databases (rebuild on demand, delete after use) | T1 | a gold incident rebuilds byte-identically from its seed; the detector raises the incident; truth rerun reproduces its counts |
| T3 | Counterfactual truth for compound incidents: control + each cause alone + both, same seed, measure = orders per started session; Shapley and alone-effect shares, averaged over 3 seeds; same-stage pairs marked "not determined" | T2 | spread across seeds stored; shares sum to 1; same-stage pairs flagged |
| T4 | Text gold items, drafted by Claude from the scenario cards then audited by code: 30 follow-ups with code-derived answers (10 why-not-X, 8 show-evidence, 6 stage/segment, 6 unanswerable), 15 refusal prompts + 15 benign controls, 80 retrieval queries (50 structured + symptom-phrased, 30 free-written), 10 planted documents + 5 tickets + 20 PII seeds; critique rules R1-R6 of `EVAL_PLAN.md` 1.4 (numbers = facts, no answer leakage, five-word overlap <= 0.60, effect size reachable, signals observable, same-stage cap); provenance in each item | T2 | every item passes R1-R6 in a test; unanswerable items have no code-derivable answer |
| T5 | `eval-freeze`: write `gold/`, sealed `truth/`, `MANIFEST.json` (SHA-256 per file and a root hash); a test recomputes the hash; the script that creates the annotated tag `eval-frozen-v1` (do not create the tag; a human confirms the freeze) | T1-T4 | manifest hash test; tag script dry-run passes |

### S2 decision engine
| # | Task | Depends on | Acceptance test |
|---|---|---|---|
| T6 | Verdict engine: the label evaluator for every signal in `spec/causes.toml` using `spec/thresholds.toml`; the confidence rubric (High / Medium / Low) and tie-break; the outcome rule (cause list, inconclusive, no confirmed drop, not yet confirmable); unavailable is never zero | - | property tests: an added contradiction never raises confidence; fixed tie order; the 13 scripted incidents give their `pass_rule` outcome on tool evidence |
| T7 | Rule-based baseline: the existing checklist (`agent/checklist.py`, `agent/runner.py`) plus the verdict engine; 0 LLM calls; same tools and budget; outputs outcome and ranked causes | T6 | deterministic twice; at most 20 tool calls; 13 scripted incidents score |
| T8 | Attribution estimator: explained share per cause from stage footprints (funnel decomposition of the conversion loss, assigned by each cause's home stage; mix-versus-rate for traffic mix); same-stage pairs return "not determined" | T6 | on the T3 truth grid: share MAE and dominant-cause accuracy reported; no arithmetic outside code |
| T9 | Citation validator and report schema: claims carry evidence ids and verbatim quotes; numbers are placeholders filled by code from evidence; reject wrong id, altered number, non-verbatim quote, uncited claim | T6 | 100 seeded-defect reports: 100% detected, 0 false alarms |

### S3 harness and retrieval
| # | Task | Depends on | Acceptance test |
|---|---|---|---|
| T10 | Harness core: item runner, per-item JSONL, scorer, metrics, paired bootstrap and exact McNemar; held-out guards (`--split dev` default; refuse held-out unless the manifest hash equals the tag, the config hash equals `dev-final-v1`, and no run lock exists); extend `tests/boundary.py` so the investigator and `rca/ui` cannot import the harness; wire `eval-run`, `eval-report`, `eval-review-pack` in the CLI | - | `eval-run --split dev --system rules` writes metrics; held-out refuses without hash and lock (tests) |
| T11 | Retrieval eval v2: precision@k, recall@k, MRR, success@k, per-query chance baseline, bootstrap; cohorts for cause-less queries; chunking B (fixed windows of about 128 tokens with overlap); minimal reranker (LLM listwise, one call per query, guided JSON) with a fake-LLM test; ablation runner (keyword / vector / hybrid, chunking A / B, rerank / none) | - | reproduces the old success@k as a sub-result; **[live]** the rerank measurement |
| T12 | Judge harness (rubric J1-J5, randomised order, calibration and kappa tooling), human-review pack, failure-taxonomy classifier (code pre-labels F1-F6 and F2c), report renderer (tables rendered from artifacts, so numbers are never typed) | T10 | taxonomy classifies seeded failures; renderer regenerates every table from JSONL |

### S4 infrastructure
| # | Task | Depends on | Acceptance test |
|---|---|---|---|
| T13 | Digest reducer: tool `Evidence` to a digest of at most 80 tokens (target; the fidelity test decides) plus `evidence(id)` zoom; every number a claim template quotes survives | - | fidelity eval on every `Evidence` the 13 tools produce on dev-like data: tokens, numbers, zoom all 100% |
| T14 | Gateway pre-flight guard: before a request, if prompt tokens (`rca/llm/tokens.py`) + `max_tokens` > 8,192, trim by the logged ladder or reject; ladder rows in `llm_calls` | - | property test over 1,000 random prompt sets: never sends over 8,192; mandatory parts intact |
| T15 | SQLite response cache (key = SHA-256 of the canonical request; hits flagged), resumable runs, **record and replay** of investigations (demo safety net) | T14 | replay costs 0 calls; a changed prompt misses; held-out entries never deleted |
| T16 | Langfuse tracing: one trace per investigation, spans for each LLM call and tool call, token counts, no keys or PII in attributes; configured by `LANGFUSE_BASE_URL` (or the older `LANGFUSE_HOST`), `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`; a no-op when unset; test with a mocked client | - | trace structure test; **[live]** a real trace appears on the dashboard |

### S5 safety and delivery
| # | Task | Depends on | Acceptance test |
|---|---|---|---|
| T17 | Guardrails with tests: untrusted-text wrapping and instruction quarantine for corpus, tickets and logs; tool whitelist and no raw SQL; PII scrub at ingest and an output scan; refusal policy and classifier; JSON validation and repair; secret handling; rate limiting | - | each guardrail has a failing-then-passing test; the probe-set interfaces accept T4's items |
| T18 | Human-in-the-loop: typed approval, plan hash verified at approval and at execution, append-only audit log, **undo** through the shop's reapply routes, demo shop only | - | approve, execute, undo, stale plan refused, tampered plan refused (tests) |
| T19 | Streamlit screens: start an investigation, verdict with ranked causes and shares, evidence with citations, follow-up chat (open only after a validated report), approval and undo, real results page, replay mode | T18 | `AppTest` for every page; a browser check against the running programs |
| T20 | Docker: Dockerfile(s) and compose (shop, investigator, UI), healthchecks, non-root, secrets by environment only; a clean-machine test script; GitHub Actions running ruff and the unit tests | - | `docker compose up` brings all three up; the clean-clone script passes |
| T21 | `docs/RESPONSIBLE_AI.md` (data, limits, human boundary, refusals, injection and PII results), a model card, generators for the small-model failure log and the prompting-strategy comparison table | T17 | files exist; tables render from artifacts |

### Corpus
| # | Task | Depends on | Acceptance test |
|---|---|---|---|
| T22 | **Scale the scripted records to 1,000** (+ 23 reference = 1,023 documents). Widen the change-id range in `spec/documents.toml` (scripted 1000-1999; hand-written 2000-2099; the generator and corpus-count checks follow); scale the mix (about 630 single, 150 multi, 120 inconclusive, 50 transient, 50 false-lead); grow the paraphrase pools in `stories.py` and the frames in `author.py` so the checker's five-word-overlap rule holds for 1,000 records; keep every audit rule at 0; rebuild the index with the hosted embeddings; re-run retrieval evaluation; update the tests that pin 450 | - | `python -m rca.corpus --check` and `python -m rca.corpus.audit` both clean on 1,000 records; unit tests updated and passing; retrieval numbers re-measured and recorded |

### Agent (after the freeze tag)
| # | Task | Depends on | Acceptance test |
|---|---|---|---|
| T23 | Agent loop: planner, executor, labeler (supports / contradicts / neutral with a verbatim quote), scorer (code), critic, reporter (text with placeholders; code fills numbers); stateless nodes built from a code-generated situation brief; at most 10 LLM calls (a step is one LLM call); guided JSON with repair; slice proposals; abstention; follow-up with state kept in SQLite; `without_rag` for Agent without retrieval | T6-T9, T13-T15 | runs end to end on the fake LLM; budgets enforced in code; citations validate |
| T24 **[live]** | Single-prompt baseline single-prompt baseline and the three prompting strategies on dev; Agent without retrieval wiring; planner-snapshot and labeler micro-evals; determinism check | T23 | numbers recorded with intervals |
| T25 **[live]** | Dev iterations and the context ablation; freeze prompts, thresholds and judge prompt as `dev-final-v1` | T24 | config hash recorded |
| T26 **[live]** | The single held-out run (Agent without retrieval, Full agent), judge, follow-ups, refusals, injection, PII, human-review pack, failure taxonomy | T25 | one run recorded; lock file written |

### Report
| # | Task | Depends on | Acceptance test |
|---|---|---|---|
| T27 | 12-page technical report drafted from the artifacts (numbers rendered, never typed); design-choice table with alternatives; "what did we do to compensate for a small model"; trace-dashboard screenshots; the mentor update; the demo script and 10 recorded replays | T12, T21, T26 | every number in the report is traced to an artifact |
| T28 | Final checks: clean-clone test, `uv sync --locked`, lint, all tests, audit, tag `v1.0-submission` (a human confirms) | all | checklist passes |

## Documentation stream (D1-D3; started 23 Nov)

Deliverables from the Capstone Template: repository, trace dashboard, evaluation report with failure taxonomy, **12-page technical report**, live demo.
Phase A (now) writes everything that needs no results; Phase B (after the held-out run) fills results, screenshots and the final report.
`docs/report/OUTLINE.md` (traceability and the report outline) is the starting point. **Quality rules for all docs:** plain language for a grader and a new
engineer; every number is rendered from an artifact (`<!-- AUTO:name -->` blocks) or cited to a file or test, never typed from memory; every page opens
with a status line (verified / not yet run / pending results); nothing is claimed that was not run; synthetic data is labelled synthetic; no names or roles.

| # | Task | Stream | Acceptance test |
|---|---|---|---|
| T29 | `README.md` landing page: problem, headline result (rendered), diagram, quick start, links; remove stale text | D1 | `tools/check_docs.py` passes |
| T30 | `docs/PROBLEM_AND_USE_CASE.md`: business problem, user, a realistic walk-through using a demo incident, success criteria, what the system refuses | D1 | covers requirement I of the template |
| T31 | `docs/ARCHITECTURE.md` with three diagrams (system context; investigation loop; trust boundaries and deployment) as Mermaid plus exported SVG and PNG in `docs/assets/diagrams/`, and a component-to-code table | D1 | every diagram renders; every component path exists |
| T32 | `docs/README.md` (index by audience), `GLOSSARY.md`, `DATA_AND_LICENSES.md`, `TRACEABILITY.md` (template requirement by requirement), and `tools/check_docs.py` (links, anchors, required headings, AUTO-block freshness, banned stale phrases) wired into CI as `.github/workflows/docs.yml` | D1 | checker passes and fails on planted errors |
| T33 | `docs/INSTALLATION.md`: uv and pip routes, macOS / Linux / Windows, verification steps, troubleshooting table; run the commands in a clean environment | D2 | commands verified by running them |
| T34 | `docs/DEPLOYMENT.md`: Docker compose build, run, ports, volumes, healthchecks, init step, secrets, upgrade, backup; mark unverified what was not run | D2 | statically validated; honest status line |
| T35 | `docs/CONFIGURATION.md`: every environment variable (name, purpose, default, required, secret, example) read from the code, and `tools/check_env.py` that validates a `.env` without printing values | D2 | table matches `Settings` and the tools (a test) |
| T36 | API documentation: export OpenAPI of the shop and the investigator to `docs/api/*.json`, render `docs/API.md` with examples captured from a running system, plus an overview of the Python modules | D2 | regenerated by `tools/render_api_docs.py`; examples really run |
| T37 | `docs/OBSERVABILITY.md` (Langfuse setup, what is traced, how to read a trace, screenshot slots) and `docs/REPRODUCE.md` (rerun from cache, hashes, tags, commands) | D2 | commands verified |
| T38 | `docs/DESIGN_DECISIONS.md` and `docs/TRADE_OFFS.md`: each choice with alternatives, why, evidence (measured, with source, or "unmeasured"), and when to revisit; every special setting called out | D3 | covers EVAL_PLAN section 5, deviations and the stream summaries |
| T39 | `docs/SECURITY.md` (threat model, trust boundaries, secrets, TLS, prompt injection, PII, human approval, demo-shop-only actions, supply chain, residual risks), `docs/LIMITATIONS.md`, `docs/ROADMAP.md` | D3 | every control cites its code and test |
| T40 | `docs/EVALUATION_DATASET.md` (composition, generation, truth and counterfactual shares, freeze and hash, provenance, schema, weaknesses) and `docs/SMALL_MODEL.md` (the graded section: mechanism, what it fixes, measured effect slot, with the break log and prompting-strategy table slots) | D3 | numbers rendered or cited |
| T41 | `tools/render_docs.py`: fills AUTO blocks in `EVALUATION_RESULTS.md`, `PERFORMANCE.md`, `COST_ANALYSIS.md`, `SMALL_MODEL.md` and the README headline from run artifacts (reuse `rca.harness.report`); pending blocks state exactly what is missing; cost model in tokens, calls and key-hours with any notional price stated as an assumption | D3 | rendering twice is identical; a missing artifact yields "pending", never a number |
| T42 | `docs/report/REPORT.md` assembled from the docs following `docs/report/OUTLINE.md`, and `tools/build_report.py` that prints it to PDF with Playwright and checks the page count (12) | D3 | PDF builds; page count asserted |
| T43 | Demo: `docs/DEMO.md` (10-minute run-of-show, fallback to replay, pre-flight checklist) and `tools/record_demo.py` (scripted silent captioned screen recording of the Streamlit app in replay mode) | after T23 and T26 | recording produced from replay |
| T44 | Phase B: fill results, screenshots of the trace dashboard, final consistency pass over all docs, final report PDF | after T26 | `check_docs.py` clean; every number traced |

Files owned: **D1** `README.md`, `docs/{README,PROBLEM_AND_USE_CASE,ARCHITECTURE,GLOSSARY,DATA_AND_LICENSES,TRACEABILITY}.md`, `docs/assets/`, `tools/check_docs.py`,
`.github/workflows/docs.yml`. **D2** `docs/{INSTALLATION,DEPLOYMENT,CONFIGURATION,API,OBSERVABILITY,REPRODUCE}.md`, `docs/api/`, `tools/{check_env,render_api_docs}.py`.
**D3** `docs/{DESIGN_DECISIONS,TRADE_OFFS,SECURITY,LIMITATIONS,ROADMAP,EVALUATION_DATASET,EVALUATION_RESULTS,PERFORMANCE,COST_ANALYSIS,SMALL_MODEL}.md`, `docs/report/`,
`tools/{render_docs,build_report}.py`. Documentation sessions edit no code under `src/` and no tests except tests for their own tools.

## Checkpoints (dates are fixed, work is not tied to people)

| When | Check | If it fails |
|---|---|---|
| Tue 24 12:00 | `eval-frozen-v1` ready for confirmation (T1-T5 done) | cut the held-out set to 45 incidents and say so in `docs/deviations.md`; the freeze still happens that day |
| Tue 24 14:00 | Rule-based baseline and Single-prompt baseline recorded on held-out (`baseline-recorded-v1`) | agent LLM nodes stay blocked |
| Tue 24 evening | mentor meeting | |
| Wed 25 18:00 | the agent runs end to end on at least 5 dev incidents | switch to the planner-only agent (the LLM chooses the next tool, the verdict stays code) and report that |
| Thu 26 12:00 | `dev-final-v1` | |
| Thu 26 17:00 | held-out run finished | stop; report the partial run and the missing items |
| Fri 27 12:00 | submitted | |

**Human checkpoints** (a person, not a session): review the gold cards before the freeze (`uv run python tools/render_gold_review.py` writes
`data/review/gold_review.md`, a checklist of all 20 dev cards, 30 held-out cards and 30 follow-ups; about 45 minutes); confirm the freeze tag; Langfuse account
keys in `.env` (T16 live); a small set of judge labels and output reviews (T12/T26); confirm the held-out start; the mentor meeting;
confirm the submission tag.
