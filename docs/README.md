# Documentation index

Status: index of every markdown file under `docs/`, checked by `tools/check_docs.py`. Pages marked *planned* are being written by the other documentation streams and may not exist yet; the checker reports a missing planned page as a warning, not an error. Nothing has been evaluated yet, so no page contains results. All data is synthetic.

Start with the [project README](../README.md). Words you do not know are in the [glossary](GLOSSARY.md).

## By audience

### Grader (what was built, how it is judged)

| Page | What it answers |
|---|---|
| [PROBLEM_AND_USE_CASE.md](PROBLEM_AND_USE_CASE.md) | What problem, for whom, a worked example, success criteria, refusals |
| [ARCHITECTURE.md](ARCHITECTURE.md) | Three diagrams and a component-to-code table with tests |
| [TRACEABILITY.md](TRACEABILITY.md) | Each template requirement mapped to files, with its state |
| [DATA_AND_LICENSES.md](DATA_AND_LICENSES.md) | Every data source and model, licence, real versus synthetic |
| [EVALUATION_DATASET.md](EVALUATION_DATASET.md) *(planned)* | The gold set: composition, truth, freeze |
| [EVALUATION_RESULTS.md](EVALUATION_RESULTS.md) *(planned)* | Results, rendered from run artifacts |
| [SMALL_MODEL.md](SMALL_MODEL.md) *(planned)* | "What did we do to compensate for a small model?" |
| [LIMITATIONS.md](LIMITATIONS.md) *(planned)* | What the work does not show |
| [report/REPORT.md](report/REPORT.md) *(planned)* | The 12-page technical report |

### Mentor (decisions and open questions)

| Page | What it answers |
|---|---|
| [DESIGN_DECISIONS.md](DESIGN_DECISIONS.md) *(planned)* | Each choice, its alternatives, why one won |
| [TRADE_OFFS.md](TRADE_OFFS.md) *(planned)* | What was given up |
| [review/EVAL_PLAN.md](review/EVAL_PLAN.md) | The three-layer evaluation plan, targets, schedule |
| [review/AGENT_DESIGN.md](review/AGENT_DESIGN.md) | The agent design (not built) |
| [review/TASKS.md](review/TASKS.md) | Tasks, status, checkpoints |
| [deviations.md](deviations.md) | Every departure from the plan, dated, with the reason |
| [ROADMAP.md](ROADMAP.md) *(planned)* | What comes next |
| [report/OUTLINE.md](report/OUTLINE.md) | Report outline and the original traceability draft |

### New engineer (get running, understand the code)

| Page | What it answers |
|---|---|
| [../README.md](../README.md) | Quick start |
| [HANDOFF.md](HANDOFF.md) | Setup and the current task |
| [PROGRESS.md](PROGRESS.md) | Build log, step by step, with measured numbers |
| [INSTALLATION.md](INSTALLATION.md) *(planned)* | Install on macOS, Linux, Windows; troubleshooting |
| [CONFIGURATION.md](CONFIGURATION.md) *(planned)* | Every environment variable |
| [API.md](API.md) *(planned)* | HTTP routes of the shop and the investigator |
| [OFFICE_NETWORK.md](OFFICE_NETWORK.md) | Company laptops and filtered networks |
| [calibration.md](calibration.md) | How the simulator was calibrated to its targets |
| [detector-tuning.md](detector-tuning.md) | How the change detector was tuned |
| [agent/README.md](agent/README.md), [llm/README.md](llm/README.md), [console/README.md](console/README.md), [remediation/README.md](remediation/README.md) | Short notes on the investigator foundation, model gateway, web app and remediation (written early in the build; each says what was done at that time) |
| [review/CORPUS_AUDIT.md](review/CORPUS_AUDIT.md) | The audit of the incident-record corpus |
| [review/PHASE1_GAP_REPORT.md](review/PHASE1_GAP_REPORT.md) | The first review of what was missing, ranked |
| [review/ENDPOINT_CHECK.md](review/ENDPOINT_CHECK.md) | First live calls to the two upGrad endpoints |

### Operator (run it, watch it, keep it safe)

| Page | What it answers |
|---|---|
| [DEPLOYMENT.md](DEPLOYMENT.md) *(planned)* | Docker compose, ports, volumes, backup |
| [OBSERVABILITY.md](OBSERVABILITY.md) *(planned)* | Langfuse setup and how to read a trace |
| [REPRODUCE.md](REPRODUCE.md) *(planned)* | Rerun results from cache, hashes, tags |
| [SECURITY.md](SECURITY.md) *(planned)* | Threat model and controls |
| [RESPONSIBLE_AI.md](RESPONSIBLE_AI.md) | Data, limits, human boundary, refusals, injection, PII |
| [MODEL_CARD.md](MODEL_CARD.md) | The language model: use, limits, failure modes |
| [PERFORMANCE.md](PERFORMANCE.md) *(planned)* | Latency and throughput |
| [COST_ANALYSIS.md](COST_ANALYSIS.md) *(planned)* | Calls, tokens and key-hours |

## Stream summaries

What each build stream made, measured and left undone: [S1 gold data](review/streams/s1.md), [S2 decision engine](review/streams/s2.md), [S3 harness and retrieval](review/streams/s3.md), [S4 infrastructure](review/streams/s4.md), [S5 safety and delivery](review/streams/s5.md), [D1 documentation](review/streams/d1.md). The gap report for the first review is [review/PHASE1_GAP_REPORT.md](review/PHASE1_GAP_REPORT.md).

## Conventions for every page

- The page opens with a `Status:` line saying what is verified, what is not run and what is pending.
- Numbers are either cited to a file or test, or rendered from run artifacts inside `<!-- AUTO:name -->` ... `<!-- AUTO:end -->` blocks. A missing artifact shows "pending", never a number.
- Data is synthetic and labelled so.
- Checks: `uv run python tools/check_docs.py` (internal links and anchors, reachability from this index, required headings, status lines, AUTO blocks, banned stale phrases).
