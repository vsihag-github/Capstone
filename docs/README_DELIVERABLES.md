# Deliverables: where each one lives on this branch (28 Nov 2026)

Branch `evals_langfuse_submission` (prepared on the fork branch `submitted-repo-minimal`), cut from `main` at `8ab71ef`. The change log is [CHANGES.md](CHANGES.md); the whole-project guide is [PROJECT_GUIDE.md](PROJECT_GUIDE.md). Items added after the deadline are listed in
`docs/deviations.md` (28 Nov); gaps found in the submitted line are in `docs/review/GAPS.md`. All data is synthetic.
Source labels: **this line** = `vsihag-github/capstone`; **other line** = `deepak-m1shra/agentic-ai-capstone`,
`feature/upgrad-endpoints` at `4ce7355`.

| # | Deliverable | Where | State |
|---|---|---|---|
| 1 | Git repository with the full agent stack | `src/rca/` (detector, `tools/`, `agent/`, `rag/`, `remediation/`, `console/`); `README.md` | present (this line). Known gaps: call budget 12 > 10, remediation purposes missing, corpus 473 < 500, 10 failing tests (`docs/review/GAPS.md`) |
| 2 | Trace dashboard with real query executions | `src/rca/obs/`, hooks in `llm/gateway.py`, `tools/base.py`, `agent/store.py`, `agent/queue.py`; `docs/OBSERVABILITY.md`; `tools/langfuse_demo_traces.sh` | five public traces from the held-out run are listed in `docs/OBSERVABILITY.md` (29 Nov); the code is tested offline |
| 3 | Evaluation report with failure taxonomy | gold sets `eval/`, `eval_b/`; `spec/scoring_policy.toml`; `src/rca/harness/` (wrapper `systems/submitted.py`); plan `docs/review/EVAL_PLAN_THEIRS.md`; PDF `Autonomous_RCA_Investigator_Illustrated_Eval_Report.pdf` (this line, 28 Nov) | **this line's investigator is not measured yet**. `docs/EVAL_METRICS.md` and `docs/review/results/` hold the other line's measurements of its own systems, not of this line |
| 4 | 12-page technical report | `Autonomous_RCA_Investigator_Illustrated_Technical_Report.pdf` (this line, 27 Nov) | present, unchanged; page count not checked here |
| 5 | 10-minute live demo | none | **not prepared**: no script or recording (`docs/PROGRESS.md`, "Demo readiness: not started") |
| + | Working deployment (Docker) | `Dockerfile`, `docker-compose.yml`, `docker/init.sh`; `docs/DEPLOYMENT.md` | added; static check passes (`tests/meta/test_docker_files.py`); **run** on a Mac from a fresh clone on 29 Nov: shop, investigator and ui healthy |
| + | Front end | console at `http://127.0.0.1:8200` (`src/rca/console/`) | present, but it is FastAPI/htmx, **not Streamlit** |

## What was measured, and by whom

| Measurement | Source | Code that produced it |
|---|---|---|
| Test suite: 1,660 passed, 10 failed, 5 errors; ruff 54 findings | this line at `8ab71ef`, run in the cloud sandbox on 28 Nov | `pytest -m "not owed" --ignore=tests/browser`, `ruff check src tests tools` |
| Gold-set hashes verify (`b942c929…`, `6f96f300…`) | this branch | `rca.harness.freeze --verify`, `rca.harness.fresh --verify` |
| Held-out and eval_b metrics, paired comparisons, judge calibration, retrieval ablations | **other line** (its systems, its runs) | that repository's `src/rca/agent`, `src/rca/harness/systems` |

## Not yet run (all need the Mac: model endpoint, Langfuse or Docker)

`tools/langfuse_demo_traces.sh`; `docker compose up --build`; the dev and eval_b runs of `submitted`, the paired test against the
Rule-based baseline, the taxonomy counts and the guardrail measurements (`docs/review/EVAL_PLAN_THEIRS.md` section 2).
