# Architecture

Status: verified on 22 Nov 2026 against the code on branch `stream/d1`: every path in the component table exists (`tools/check_docs.py` checks this) and the diagrams were rendered and inspected. **The agent loop (diagram 2) is a design; it is not built.** What runs today, live as well as in the harness, is the fixed-checklist system Rule-based baseline with no language model: the live collector writes a validated rule-based report (23 Nov, [deviations.md](deviations.md)). Nothing here was run against the live model endpoints. All data is synthetic.

## 1. The idea in one paragraph

The project has two halves. The **world** is a simulated online shop with simulated shoppers; it can be made to break in known ways (a bad search ranking, items wrongly marked out of stock, a slow service, and so on). The **investigator** watches the shop's numbers, notices when the conversion rate drops, and works out why. The investigator may only *read* the shop's telemetry through 13 read-only tools. **Code, not the language model, computes every number, ranks the causes and decides the confidence level.** The model (Qwen3-8B, a small 8-billion-parameter model hosted by upGrad) is meant only to choose which check to run next, read free text such as tickets, and write the report text. Every fix is a plan that a person must approve by typing a phrase.

Terms are explained in [GLOSSARY.md](GLOSSARY.md).

## 2. Diagram 1: system context

![System context](assets/diagrams/01-system-context.png)

Vector version: [SVG](assets/diagrams/01-system-context.svg). Source: [01-system-context.mmd](assets/diagrams/01-system-context.mmd).

```mermaid
flowchart TB
  subgraph WORLD["World program (port 8100): synthetic data only"]
    SIM["Shopper simulator<br/>(live and 7-day backfill)"]
    SHOP["Shop<br/>search, cart, checkout,<br/>admin and operator routes"]
    TEL[("telemetry.db<br/>buckets, change log,<br/>hourly snapshots")]
    TRUTH[("truth.db<br/>SEALED TRUTH")]
  end
  subgraph INV["Investigator program (port 8200)"]
    DET["Detector<br/>CUSUM, 14 monitors"]
    AGENT["Rule-based baseline checklist (built)<br/>agent loop (designed, not built)"]
    TOOLS["13 read-only tools<br/>evidence with ids"]
    VER["Verdict engine, attribution,<br/>citation validator (all code)"]
    GW["Model gateway<br/>token guard, cache, call log"]
    RAG[("Retrieval corpus<br/>1,023 documents<br/>FTS5 + vectors")]
    STORE[("investigator.db<br/>incidents, events, state")]
  end
  UI["Streamlit UI (port 8501)<br/>thin client, never opens a database"]
  HAR["Evaluation harness<br/>gold set, scoring, reports"]
  LLM{{"Chat endpoint<br/>Qwen3-8B, port 1034"}}
  EMB{{"Embeddings endpoint<br/>bge-small, port 1035"}}
  LF{{"Langfuse<br/>trace dashboard"}}
  SIM --> SHOP
  SHOP --> TEL
  TEL -- read only --> DET
  DET --> STORE
  DET -- incident --> AGENT
  AGENT --> TOOLS
  TOOLS -- read only --> TEL
  TOOLS --> RAG
  AGENT --> VER
  AGENT --> GW
  GW --> LLM
  RAG -. query vectors .-> EMB
  AGENT -. spans .-> LF
  GW -. spans .-> LF
  UI -- HTTP --> INV
  UI -- "demo controls: inject or reset" --> SHOP
  INV -- "approved fix, demo shop only" --> SHOP
  HAR -- builds worlds, scores --> WORLD
  HAR -- reads for scoring only --> TRUTH
  SHOP -- "operator routes write" --> TRUTH
```

How to read it: solid arrows are calls or reads; dotted arrows are optional or outbound-only. The two programs are separate processes (`rca start` runs both). The investigator reads telemetry through a read-only connection and never opens the truth store. The two hosted endpoints use a raw IP address and non-standard ports, so locked-down networks may block them (see [OFFICE_NETWORK.md](OFFICE_NETWORK.md)).

## 3. Diagram 2: the investigation loop (designed)

![Investigation loop](assets/diagrams/02-investigation-loop.png)

Vector version: [SVG](assets/diagrams/02-investigation-loop.svg). Source: [02-investigation-loop.mmd](assets/diagrams/02-investigation-loop.mmd).

```mermaid
flowchart TB
  subgraph A["1. Investigate (loop, Rule-based baseline today; LLM nodes designed)"]
    direction LR
    T["Trigger: detector<br/>opens an incident"] --> RT["Re-test (code)"]
    RT --> BR["Situation brief (code)<br/>facts, hypotheses,<br/>evidence digests"]
    BR --> PL["Planner (LLM)<br/>next tool call or stop<br/>at most 3 calls"]
    PL --> EX["Executor (code)<br/>whitelist, untrusted wrap<br/>at most 20 tool calls"]
    EX --> LB["Labeler (LLM)<br/>supports / contradicts / neutral<br/>plus verbatim quote, at most 3"]
    LB --> SC["Scorer (code)<br/>verdict, attribution"]
    SC -- "unresolved, budget left" --> BR
  end
  subgraph B["2. Report"]
    direction LR
    CR["Critic (LLM)<br/>1 call, at most 1 revision"] --> RP["Reporter (LLM)<br/>claims, placeholders,<br/>evidence ids. 1 call"]
    RP --> VA{"Validator (code)<br/>ids, quotes, numbers"}
    VA -- "fail: one repair" --> RP
    VA -- "fail again" --> TP["Template report<br/>written by code"]
    VA -- pass --> OUT["Validated report"]
    TP --> OUT
  end
  subgraph C["3. Act (human decides)"]
    direction LR
    PLAN["Fix plan (code)<br/>1 of 6 catalogue actions"] --> HA{"Typed approval<br/>APPROVE + plan hash"}
    HA -- approved --> EXE["Execute on demo shop<br/>hash rechecked"]
    HA -- "refused or stale" --> NO["No change"]
    EXE --> UN["Undo, audit row"]
  end
  A -- "resolved or budget spent" --> B
  B -- "validated report" --> C
  CAP["Hard caps: 10 LLM calls, 20 tool calls,<br/>8,192 tokens per request.<br/>Budget spent = ends incomplete with a reason"] -.-> A
```

What exists and what does not:

| Part of the loop | State |
|---|---|
| Trigger, re-test, executor, scorer (verdict engine, attribution), validator, fix plan, typed approval, undo | **built** and unit-tested, run by code only (Rule-based baseline uses the fixed checklist in place of the planner) |
| Planner, labeler, critic, reporter (the language-model nodes) | **not built.** Design: [review/AGENT_DESIGN.md](review/AGENT_DESIGN.md). They are blocked until the evaluation set is frozen and the baselines are recorded ([review/TASKS.md](review/TASKS.md) "The gate") |
| Caps | The call budget (`CallBudget`) and the 8,192-token pre-flight guard are built (`src/rca/llm/`); the 10-step loop that uses them is not |

A *step* is one language-model call. The programme limit is 10 steps per query.

## 4. Diagram 3: trust boundaries and deployment

![Trust boundaries and deployment](assets/diagrams/03-trust-and-deployment.png)

Vector version: [SVG](assets/diagrams/03-trust-and-deployment.svg). Source: [03-trust-and-deployment.mmd](assets/diagrams/03-trust-and-deployment.mmd).

```mermaid
flowchart TB
  UT["Untrusted text (data, never instructions)<br/>tickets, logs, change notes, retrieved documents,<br/>follow-up questions"]
  subgraph HOST["Your machine: Docker compose, ports bound to 127.0.0.1"]
    GR["Guardrails in code (rca.safety)<br/>wrap and quarantine, tool whitelist,<br/>JSON check, PII scan, secret redaction"]
    UIS["ui (Streamlit) :8501"]
    INV["investigator :8200"]
    SHOP["shop :8100<br/>demo shop only"]
    INIT["init (one-shot)<br/>catalog and history"]
    VOL[("volume rca-data<br/>databases, logs")]
    ENV[/".env and data/certs<br/>read from the environment only<br/>never in the image"/]
  end
  TR[("TRUTH BOUNDARY<br/>truth.db, eval/truth")]
  subgraph EXT["Outside services, TLS verification always on"]
    LLM{{"Qwen3-8B chat"}}
    EMB{{"bge-small embeddings"}}
    LF{{"Langfuse"}}
  end
  UT --> GR --> INV
  UIS --> INV
  UIS -- "demo controls" --> SHOP
  INV -- "read-only tools, approved fix" --> SHOP
  INIT --> VOL
  SHOP --- VOL
  INV --- VOL
  ENV -. keys .-> INV
  INV --> LLM
  INV --> EMB
  INV -. "spans, no keys, no PII" .-> LF
  SHOP -- "operator routes write" --> TR
  INV -. "NO ACCESS: import and /operator<br/>blocked by a boundary test" .- TR
```

| Boundary | Rule | Enforced by |
|---|---|---|
| Untrusted text | Tickets, log lines, change notes, retrieved documents and user questions are data. They are fenced in an `<untrusted>` block and instruction-like sentences are replaced by a marker | `src/rca/safety/untrusted.py` (`tests/unit/test_safety.py`). **The agent nodes do not call it yet because they are not built** |
| Truth boundary | The sealed truth (what fault was injected) is written by the shop's operator and read only by the scorer. The investigator packages must not import `rca.truth` or mention `/operator`; the UI must not import `rca.truth` or `rca.harness`. The UI's *Demo controls* page does call the shop's operator routes to start or reset a demo fault, which a presenter needs; the investigator never does | `tests/boundary.py` run by `tests/unit/test_truth_boundary.py` and `tests/unit/test_harness_boundary.py` |
| Held-out gold | Held-out truth is committed in `eval/truth/`; sessions that write prompts or agent code must not read it | convention in `CLAUDE.md`; hashes in `eval/MANIFEST.json` |
| Secrets | Keys live in `.env` and the process environment only; certificates in `data/certs/`; both git-ignored; TLS verification is always on | `.gitignore`, `src/rca/safety/secrets.py` |
| Actions | The investigator never changes the shop. A fix is a plan from 6 catalogue actions, typed approval, plan hash checked twice, demo shop only, append-only audit, undo | `src/rca/remediation/` (`tests/unit/test_hitl.py`) |
| Containers | One image, services `init`, `shop`, `investigator`, `ui`; ports published on 127.0.0.1 only; read-only root filesystem, all capabilities dropped, non-root user | `docker-compose.yml`, `Dockerfile` (`tests/unit/test_docker_files.py`, static). **Docker has not been built or run** |

## 5. Component table

"Built" means the code exists and its unit tests pass; "designed" means a written design only. A "live" check means a call to the real hosted endpoints.

| Component | Purpose | Code path | Tests | State |
|---|---|---|---|---|
| Shopper simulator | Makes sessions (search, click, cart, checkout), live and as a vectorised 7-day backfill | `src/rca/simulator/` | `tests/unit/test_behaviour.py`, `test_backfill_engine.py`, `test_faults.py`, `test_timeline.py` | built |
| Shop (the world) | Search, cart, checkout, storefront, admin and operator routes; every change goes through one method that writes a change-log row | `src/rca/shop/` | `tests/unit/test_world.py`, `test_admin.py`, `test_operator.py`, `test_search.py`, `test_events.py`, `test_recorder.py` | built |
| Telemetry store | Minute buckets, latency histograms, hourly availability and prices, change log; read-only reader | `src/rca/telemetry/` | `tests/unit/test_telemetry_store.py`, `test_telemetry_resume.py` | built |
| Sealed truth store | Records which fault was injected; separate database | `src/rca/truth/` | `tests/unit/test_truth_boundary.py` | built |
| Detector | CUSUM change detection on 14 monitors, incident manager | `src/rca/detector/` | `tests/unit/test_cusum.py`, `test_detector_engine.py`, `test_detector_loop.py`, `test_detector_model.py`, `test_incidents.py` | built |
| Investigator foundation | Incident queue, re-test, fixed checklist, durable investigation store | `src/rca/agent/` (`queue.py`, `retest.py`, `checklist.py`, `runner.py`, `store.py`) | `tests/unit/test_agent_foundation.py`, `test_agent_retest.py` | built |
| 13 read-only tools | Evidence about KPI, funnel, segments, changes, price, inventory, latency, replay, checkout, text | `src/rca/tools/` | `tests/unit/test_tools_funnel.py`, `test_tools_checkout.py`, `test_tools_menu.py`, `test_tools_published.py`, `test_tools_replay.py`, `test_tools_search_docs.py` | built |
| Verdict engine | Labels each signal, confidence rubric, ranking, outcome rule | `src/rca/agent/verdict.py`, `verdict_signals.py` | `tests/unit/test_verdict_engine.py` | built |
| Attribution estimator | Splits the conversion loss among causes (same-stage pairs: "not determined") | `src/rca/agent/attribution.py` | `tests/unit/test_attribution_estimator.py` | built |
| Citation validator | Checks claim evidence ids, verbatim quotes and numbers | `src/rca/agent/validator.py` | `tests/unit/test_validator_citations.py` | built |
| Rule-based baseline | The no-language-model baseline: checklist plus verdict engine | `src/rca/agent/rule_baseline.py` | `tests/unit/test_rule_baseline_unit.py`, `tests/integration/test_rule_baseline_scripted.py` | built |
| Live rule-based collector | Runs the Rule-based baseline checks on a queued incident, re-tests, then writes and stores a validated rule-based report (0 model calls) and a replay recording | `src/rca/agent/runner.py`, `live_report.py`, `queue.py`, `src/rca/console/investigations.py`, `plans.py` | `tests/integration/test_live_report.py`, `test_agent_collection.py`, `test_investigation_worker.py`, `tests/unit/test_live_report_api.py` | built; verified live on 23 Nov ([review/streams/s7.md](review/streams/s7.md)) |
| Digest reducer | Shrinks tool evidence to at most 80 tokens (110 for one tool) keeping every quotable number | `src/rca/agent/digest.py` | `tests/unit/test_digest.py` | built |
| Agent loop (planner, labeler, critic, reporter) | Language-model nodes around the code nodes | none yet; design in `docs/review/AGENT_DESIGN.md` | none | **designed, not built** |
| Model gateway | The only client of the chat endpoint: queue, retries, call budget, call log, 8,192-token guard, cache and replay | `src/rca/llm/` | `tests/unit/test_llm_gateway.py`, `test_guard.py`, `test_cache.py`, `test_llm_tokens.py` | built; live smoke test passed 22 Nov ([review/ENDPOINT_CHECK.md](review/ENDPOINT_CHECK.md)) |
| Retrieval | Hybrid keyword (SQLite FTS5) plus vector search, fixed-window chunking, listwise LLM reranker, evaluation | `src/rca/rag/` | `tests/unit/test_rag_index.py`, `test_rag_search.py`, `test_rag_v2.py`, `test_remote_embed.py` | built; reranker not measured live |
| Corpus | 1,000 synthetic incident records plus 23 reference documents, generator, checker, audit | `src/rca/corpus/`, `corpus/` | `tests/unit/test_corpus_audit.py`, `test_corpus_author.py`, `test_corpus_review.py` | built; synthetic, not human-reviewed |
| Guardrails | Untrusted-text wrapping, PII scrub, refusal classifier, JSON repair, secret redaction, whitelist, rate limit | `src/rca/safety/` | `tests/unit/test_safety.py`, `test_safety_render.py` | built; offline results only |
| Human approval | Plan, typed approval, hash checks, audit log, undo | `src/rca/remediation/` | `tests/unit/test_hitl.py`, `test_hitl_api.py`, `test_remediation_foundation.py` | built |
| Tracing | Langfuse spans per investigation, LLM call and tool call; no-op without keys | `src/rca/obs/` | `tests/unit/test_obs.py` | built; one live smoke trace verified 23 Nov |
| Investigator web app | HTTP API and event stream of the investigator program (port 8200) | `src/rca/console/` | `tests/unit/test_investigation_api.py` | built (foundation) |
| Streamlit UI | Monitors, investigation, knowledge base, results, demo controls, verdict, approval, follow-up | `src/rca/ui/` | `tests/unit/test_ui.py`, `test_ui_screens.py` | built; browser run on real data pending |
| Gold set and freeze | 80 incidents, 30 follow-ups, 30 refusals, 80 queries, probes; truth and hashes | `eval/`, `src/rca/harness/{generate,snapshot,truth,items,freeze}.py` | `tests/unit/test_harness_gold_generate.py`, `test_harness_gold_items.py`, `test_harness_gold_freeze.py` | built; **not yet reviewed by a person or tagged** |
| Evaluation harness | Item runner, scoring, metrics, intervals, held-out guards, judge, failure taxonomy | `src/rca/harness/` | `tests/unit/test_harness_core.py`, `test_harness_judge_report.py`, `test_harness_boundary.py` | built; the glue to the gold set is not done; no results |
| Launcher and CLI | `rca start`, `rca build-catalog`, `rca backfill`, `rca setup-model`, `rca spec-check`, `rca eval-*` | `src/rca/launcher.py`, `src/rca/cli.py` | `tests/unit/test_launcher.py`, `test_cli.py` | built |
| Specification | The shop, 7 causes, 13 scripted incidents, thresholds, tools, actions, documents | `spec/` | `tests/unit/test_spec_checks.py`, `test_spec_models.py` | built |
| Container files | One image, compose with init step and healthchecks | `Dockerfile`, `docker-compose.yml`, `docker/init.sh` | `tests/unit/test_docker_files.py` | written; **never run** |

## 6. Where the numbers come from

A number in a report is never typed by the model. Tools return numbers inside evidence records; the digest keeps them verbatim; a report claim holds a placeholder such as `{cart_per_click_drop}` that code fills from the cited evidence; the validator rejects any number that no cited evidence holds. The same rule applies to documentation: numbers in these pages are cited to a file or rendered from an artifact, and results that do not exist yet are marked pending.
