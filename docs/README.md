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
| [EVALUATION_DATASET.md](EVALUATION_DATASET.md) | The gold set: composition, truth, freeze |
| [EVALUATION_RESULTS.md](EVALUATION_RESULTS.md) | Results, rendered from run artifacts |
| [SMALL_MODEL.md](SMALL_MODEL.md) | "What did we do to compensate for a small model?" |
| [LIMITATIONS.md](LIMITATIONS.md) | What the work does not show |
| [report/REPORT.md](report/REPORT.md) | The 12-page technical report |

### Mentor (decisions and open questions)

| Page | What it answers |
|---|---|
| [DESIGN_DECISIONS.md](DESIGN_DECISIONS.md) | Each choice, its alternatives, why one won |
| [TRADE_OFFS.md](TRADE_OFFS.md) | What was given up |
| [review/EVAL_PLAN.md](review/EVAL_PLAN.md) | The three-layer evaluation plan, targets, schedule |
| [review/AGENT_DESIGN.md](review/AGENT_DESIGN.md) | The agent design (built; evaluated in the report) |
| [review/REPORT_REVIEW.md](review/REPORT_REVIEW.md) | Strict review of the final report: scorecard, red flags, the gaps ranked by value with commands (26 Nov) |
| [GOLD_REVIEW_GUIDE.md](GOLD_REVIEW_GUIDE.md) | How to review the gold set before the freeze tag: what, how, decisions, time ([log template](review/GOLD_REVIEW_LOG.md)) |
| [review/results/agent_tuning_report.md](review/results/agent_tuning_report.md) | The agent's tuning on the 20 dev incidents: five iterations and the frozen configuration (25 Nov) |
| [review/results/agent_v2_tuning_report.md](review/results/agent_v2_tuning_report.md) | Agent v2 on the 20 dev incidents: the untuned run against v1 and why the untuned v2 was frozen (26 Nov) |
| [review/results/agent_dev_report.md](review/results/agent_dev_report.md) | The untuned agent and the agent without retrieval on the 20 dev incidents (real model, 25 Nov) |
| [review/AGENT_DIAGNOSIS.md](review/AGENT_DIAGNOSIS.md) | Why the agent equals the rules on held-out: architecture vs real defects, ranked v2 changes (25 Nov) |
| [review/AGENT_V2_PROTOCOL.md](review/AGENT_V2_PROTOCOL.md) | Pre-registration of agent v2 on the fresh held-out set `eval_b` (hypotheses, decision rule, runs) |
| [review/AGENT_V2_TONIGHT.md](review/AGENT_V2_TONIGHT.md) | The ordered v2 run sheet for the Mac: dev runs, freeze, fresh-set runs, key time, stop rule |
| [review/PROMPTING_TABLE.md](review/PROMPTING_TABLE.md) | The three single-prompt strategies compared on the 20 dev incidents (real model, 24 Nov) |
| [review/OVERNIGHT.md](review/OVERNIGHT.md) | The overnight job for the session on the user's machine (dev-only runs, rules) |
| [review/NEXT_SESSIONS.md](review/NEXT_SESSIONS.md) | Paste-ready prompts for the build sessions gated by the freeze tag |
| [review/TASKS.md](review/TASKS.md) | Tasks, status, checkpoints, and the pending list for 24 Nov |
| [MENTOR_FEEDBACK_RESPONSE.md](MENTOR_FEEDBACK_RESPONSE.md) | Answers to the mentor's two points: incident correctness and the small model's reasoning and prompts, with evidence and commands to verify |
| [MENTOR_MEETING.md](MENTOR_MEETING.md) | The mentor meeting: what to say, show, ask and expect; the agent plan in brief ([PDF](MENTOR_MEETING.pdf)) |
| [TERMINOLOGY.md](TERMINOLOGY.md) | Project-specific words, the standard terms they stand for, and what was renamed |
| [PROJECT_GUIDE.md](PROJECT_GUIDE.md) | New to the project? The whole story in plain words: problem, system, synthetic and gold data, metrics, ablations, status, template alignment, glossary ([PDF](PROJECT_GUIDE.pdf)) |
| [EVAL_METRICS.md](EVAL_METRICS.md) | Every evaluation metric: definition, threshold, what is measured today |
| [MENTOR_BRIEF.md](MENTOR_BRIEF.md) | The evaluation explained, results so far, what is left (for the mentor meeting) |
| [DEMO_SCRIPT.md](DEMO_SCRIPT.md) | The 10-minute demo, pre-demo checklist, fallbacks |
| [DEMO_NARRATION.md](DEMO_NARRATION.md) | The words to say for each beat of the demo, with on-screen cues |
| [submission/links.json](submission/links.json) | The public links to the deliverables for the LMS submission PDF (filled by the team) |
| [deviations.md](deviations.md) | Every departure from the plan, dated, with the reason |
| [ROADMAP.md](ROADMAP.md) | What comes next |
| [report/OUTLINE.md](report/OUTLINE.md) | Report outline and the original traceability draft |

### New engineer (get running, understand the code)

| Page | What it answers |
|---|---|
| [../README.md](../README.md) | Quick start |
| [HANDOFF.md](HANDOFF.md) | Setup and the current task |
| [PROGRESS.md](PROGRESS.md) | Build log, step by step, with measured numbers |
| [INSTALLATION.md](INSTALLATION.md) | Install on macOS, Linux, Windows; troubleshooting |
| [CONFIGURATION.md](CONFIGURATION.md) | Every environment variable |
| [API.md](API.md) | HTTP routes of the shop and the investigator |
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
| [DEPLOYMENT.md](DEPLOYMENT.md) | Docker compose, ports, volumes, backup |
| [OBSERVABILITY.md](OBSERVABILITY.md) | Langfuse setup and how to read a trace |
| [REPRODUCE.md](REPRODUCE.md) | Rerun results from cache, hashes, tags |
| [SECURITY.md](SECURITY.md) | Threat model and controls |
| [RESPONSIBLE_AI.md](RESPONSIBLE_AI.md) | Data, limits, human boundary, refusals, injection, PII |
| [MODEL_CARD.md](MODEL_CARD.md) | The language model: use, limits, failure modes |
| [PERFORMANCE.md](PERFORMANCE.md) | Latency and throughput |
| [COST_ANALYSIS.md](COST_ANALYSIS.md) | Calls, tokens and key-hours |

## Stream summaries

What each build stream made, measured and left undone: [S1 gold data](review/streams/s1.md), [S2 decision engine](review/streams/s2.md), [S3 harness and retrieval](review/streams/s3.md), [S4 infrastructure](review/streams/s4.md), [S5 safety and delivery](review/streams/s5.md), [D1 documentation](review/streams/d1.md), [D2](review/streams/d2.md), [D3](review/streams/d3.md), [S6 integration](review/streams/s6.md), [goldfix](review/streams/goldfix.md), [refusal and taxonomy](review/streams/refusal-and-taxonomy.md). The pre-screen of the gold set is [review/GOLD_PRESCREEN.md](review/GOLD_PRESCREEN.md). The gap report for the first review is [review/PHASE1_GAP_REPORT.md](review/PHASE1_GAP_REPORT.md).

What each build stream made, measured and left undone: [S1 gold data](review/streams/s1.md), [S2 decision engine](review/streams/s2.md), [S3 harness and retrieval](review/streams/s3.md), [S4 infrastructure](review/streams/s4.md), [S5 safety and delivery](review/streams/s5.md), [D1 documentation](review/streams/d1.md), [D2](review/streams/d2.md), [D3](review/streams/d3.md), [S6 integration](review/streams/s6.md), [goldfix](review/streams/goldfix.md), [report](review/streams/report.md) (W13: report blocks, charts, page check; slots in [assets/screenshots](assets/screenshots/README.md)). The pre-screen of the gold set is [review/GOLD_PRESCREEN.md](review/GOLD_PRESCREEN.md). The gap report for the first review is [review/PHASE1_GAP_REPORT.md](review/PHASE1_GAP_REPORT.md).

What each build stream made, measured and left undone: [S1 gold data](review/streams/s1.md), [S2 decision engine](review/streams/s2.md), [S3 harness and retrieval](review/streams/s3.md), [S4 infrastructure](review/streams/s4.md), [S5 safety and delivery](review/streams/s5.md), [D1 documentation](review/streams/d1.md), [D2](review/streams/d2.md), [D3](review/streams/d3.md), [S6 integration](review/streams/s6.md), [goldfix](review/streams/goldfix.md), [single-prompt baseline](review/streams/single-prompt.md). The pre-screen of the gold set is [review/GOLD_PRESCREEN.md](review/GOLD_PRESCREEN.md). The gap report for the first review is [review/PHASE1_GAP_REPORT.md](review/PHASE1_GAP_REPORT.md).

What each build stream made, measured and left undone: [S1 gold data](review/streams/s1.md), [S2 decision engine](review/streams/s2.md), [S3 harness and retrieval](review/streams/s3.md), [S4 infrastructure](review/streams/s4.md), [S5 safety and delivery](review/streams/s5.md), [D1 documentation](review/streams/d1.md), [D2](review/streams/d2.md), [D3](review/streams/d3.md), [S6 integration](review/streams/s6.md), [goldfix](review/streams/goldfix.md), [goldfix](review/streams/goldfix.md), [agent loop](review/streams/agent.md). The pre-screen of the gold set is [review/GOLD_PRESCREEN.md](review/GOLD_PRESCREEN.md). The gap report for the first review is [review/PHASE1_GAP_REPORT.md](review/PHASE1_GAP_REPORT.md).

Scoring policy (every gold-review decision as a hashed switch): [scoring-policy](review/streams/scoring-policy.md).

## Conventions for every page

- The page opens with a `Status:` line saying what is verified, what is not run and what is pending.
- Numbers are either cited to a file or test, or rendered from run artifacts inside `<!-- AUTO:name -->` ... `<!-- AUTO:end -->` blocks. A missing artifact shows "pending", never a number.
- Data is synthetic and labelled so.
- Checks: `uv run python tools/check_docs.py` (internal links and anchors, reachability from this index, required headings, status lines, AUTO blocks, banned stale phrases).
