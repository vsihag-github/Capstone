# Gap audit of the submitted line (28 Nov 2026)

Audited: `vsihag-github/capstone` `main` at `8ab71ef` (branch `post-deadline-minimal` starts there). Checks run in a cloud
sandbox without the model endpoint, Docker or Langfuse. Present / missing / violated, with file and line.

## Must-have deliverables

| Item | State | Where |
|---|---|---|
| Git repository, full agent stack | present (detector, 12 tools, checklist, LLM ranking with citation validation, RAG hints, remediation proposal) | `src/rca/agent/`, `src/rca/tools/`, `src/rca/remediation/` |
| Trace dashboard (Langfuse) | **missing**: no tracing code, no dependency | none |
| Evaluation report with failure taxonomy | **missing in the repo**: no gold set, harness, baselines, results or taxonomy; only a PDF dated 28 Nov | `src/rca/harness/__init__.py` (empty), `Autonomous_RCA_Investigator_Illustrated_Eval_Report.pdf` |
| 12-page technical report | present as a PDF dated 27 Nov (page count not checked against the limit) | `Autonomous_RCA_Investigator_Illustrated_Technical_Report.pdf` |
| 10-minute live demo | **missing**: no script or recording; "Demo readiness: not started" | `docs/PROGRESS.md:43` |
| Docker deployment | **missing**: no Dockerfile or compose file | none |
| Streamlit front end | **missing**: the UI is a FastAPI/htmx console on port 8200; `ui/` is a Node build for its CSS | `src/rca/console/`, `ui/package.json` |

## Track B constraints

| Constraint | State | Where |
|---|---|---|
| 8,192-token window, no 32k assumption | present: no 32k anywhere; window 8,192, prompt cap 6,000, output 1,024 | `src/rca/core/constants.py:203-206`, `src/rca/llm/prompt.py:15` |
| Token count is an estimate (chars/3.2), not the Qwen tokenizer | risk, not a violation (6,000 + 1,024 leaves margin) | `src/rca/rag/index.py:39-41` |
| max_tokens 1..1,024 on the gateway | present, enforced | `src/rca/llm/client.py:15-26,72-73` |
| max_tokens above 1,024 | **violated off the evaluated path**: corpus authoring client defaults to 4,096 (separate `CORPUS_LLM_*` endpoint) | `src/rca/corpus/llm.py:93`, `src/rca/corpus/generate.py:118`, `src/rca/corpus/narrate.py:254` |
| At most 10 model calls per query | **violated**: `CallBudget.limit = 12` for the ranking, and remediation opens a second budget of 12 (up to 24 per incident) | `src/rca/llm/gateway.py:44`, `src/rca/agent/model_ranker.py:107`, `src/rca/remediation/grounding.py:65` |
| Tool steps | 20 tool calls allowed per checklist | `src/rca/agent/runner.py:19` |
| Remediation model calls work | **bug**: purposes `rank_remediation` and `remediation_queries` are not in `PURPOSE_TOKENS`, so the real client raises "unknown model purpose" (unit tests use a fake gateway) | `src/rca/llm/client.py:13-24,69`, `src/rca/remediation/grounding.py:100`, `src/rca/remediation/queries.py:96` |
| Corpus 500 to 2,000 documents | **violated**: 473 indexed documents (450 scripted records + 23 reference); the 50 hand-written records of the spec are absent | `corpus/records/scripted/`, `corpus/reference/`, `spec/documents.toml:2`, `corpus/handwritten/TEMPLATE.md` |
| 60 to 100 gold items frozen before agent code | **missing**: no gold set | none |
| No frontier model in the evaluated system | present: evaluated path is the Qwen gateway; the corpus authoring model is outside it | `src/rca/llm/client.py`, `src/rca/corpus/llm.py:71-85` |
| Synthetic data only | present | `README.md:3-4` |
| TLS verification on | present for model calls; **violated for packages**: `allow-insecure-host` disables TLS checks for the office registry | `src/rca/llm/client.py:53`, `pyproject.toml:41` |
| One request at a time, 60 per minute | one at a time: present (gateway lock); 60/min: a constant only, not enforced | `src/rca/llm/gateway.py:166`, `src/rca/core/constants.py:207` |

## Guardrails (added on request)

| Guardrail | State | Where |
|---|---|---|
| Tool and document text treated as untrusted in prompts | present | `src/rca/agent/model_ranker.py:18`, `src/rca/agent/followups.py:192-196`, `src/rca/rag/search.py:98` |
| Citation and evidence validation, uncited causes dropped | present | `src/rca/agent/ranking.py`, `src/rca/agent/model_ranker.py:31` |
| Human review instead of a cause claim; no repair is executed | present | `src/rca/agent/store.py:189`, `README.md:8-10` |
| Secret redaction in stored model exchanges | present | `src/rca/llm/gateway.py:52-77` |
| Prompt-injection tests, PII handling, refusal policy, guardrail probes | **missing** | none |

## Repository hygiene

| Item | State | Where |
|---|---|---|
| README | present | `README.md` |
| `.env.example` | **missing** | none |
| CI | **missing**: no `.github/workflows` | none |
| Tests | 1,660 passed, **10 failed, 5 errors** (`pytest -m "not owed" --ignore=tests/browser`, 11.5 min, Python 3.12, public PyPI mirror) | failures: `tests/edge/test_ec_g1.py`, `tests/integration/test_fast_workflow.py`, `tests/integration/test_investigation_handoff.py`, `tests/meta/test_no_system_clock.py`, `tests/unit/test_agent_foundation.py`, `tests/unit/test_corpus_promote.py` (2), `tests/unit/test_operator.py`, `tests/unit/test_timeline.py` (2); errors: `tests/unit/test_truth_boundary.py` (5) |
| ruff | **54 findings** (51 E501, 1 I001, 1 F401, 1 B007) | `uv run ruff check src tests tools` |
| Lock file | resolves only against an office registry; a public build needs `--default-index https://pypi.org/simple` | `pyproject.toml:39-46`, `uv.lock` |

No blocker for tasks 2 to 4. Not fixed here (their agent logic stays untouched): the call budget, the remediation purposes,
the corpus size, the failing tests, ruff, Streamlit. Each needs a decision (see `docs/deviations.md`, 28 Nov).
