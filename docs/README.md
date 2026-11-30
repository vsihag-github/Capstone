# Documentation

Start with the repository `README.md` for what the project is and how to run it. This folder holds the rest.

## Read first

| Document | What it is |
|---|---|
| [PROJECT_GUIDE.md](PROJECT_GUIDE.md) | the project end to end, from a plain-language start to the evaluation and what is left |
| [HANDOFF.md](HANDOFF.md) | what is done, what is open, what must not change, for whoever takes this over |

## The two reports

The submitted PDFs are at the repository root. Their Markdown sources are here; `tools/render_report_pdf.py` rebuilds the PDFs.

| Source | PDF |
|---|---|
| [TECHNICAL_REPORT.md](TECHNICAL_REPORT.md) | `Autonomous_RCA_Investigator_Illustrated_Technical_Report.pdf` (12 pages) |
| [EVALUATION_REPORT.md](EVALUATION_REPORT.md) | `Autonomous_RCA_Investigator_Illustrated_Eval_Report.pdf` |

## Running and checking

| Document | What it is |
|---|---|
| [DEPLOYMENT.md](DEPLOYMENT.md) | the Docker setup and how to use the Streamlit viewer |
| [VALIDATION_HANDOFF.md](VALIDATION_HANDOFF.md) | a step-by-step local check of the three apps, with expected results and a form to report back |
| [OBSERVABILITY.md](OBSERVABILITY.md) | Langfuse tracing and the public example traces |

## Evaluation

| Document | What it is |
|---|---|
| [review/EVAL_PLAN_THEIRS.md](review/EVAL_PLAN_THEIRS.md) | the evaluation plan, written before any run |
| [review/configs/submitted-frozen-v1.json](review/configs/submitted-frozen-v1.json) | the frozen configuration of the held-out run |
| [review/runs/run.log](review/runs/run.log) | the log of the one held-out run (and its lock file) |
| [review/results/](review/results/README.md) | every result file, with where it came from |

## Project record

| Document | What it is |
|---|---|
| [CHANGES.md](CHANGES.md) | every change made on the evaluation branch, with the reason |
| [deviations.md](deviations.md) | each departure from the plan, dated, with numbers |

## Components

Notes on parts of the system, written while building it.

| Document | What it is |
|---|---|
| [agent/README.md](agent/README.md) | the investigator: checklist, labels, re-test, ranking and its gate, retrieval hints |
| [agent/offline-model-replay.md](agent/offline-model-replay.md) | replaying recorded model calls offline |
| [console/README.md](console/README.md) | the investigator console |
| [llm/README.md](llm/README.md) | the model gateway |
| [remediation/README.md](remediation/README.md) | the guarded remediation plan builder |
| [shop-metrics/README.md](shop-metrics/README.md) | the shop's live metrics |
| [detector-tuning.md](detector-tuning.md) | how the detector's thresholds were tuned and its false-alarm rate |
| [calibration.md](calibration.md) | the calibration of the simulated shop |

`assets/` holds the figures and screenshots used by the reports and guides.
