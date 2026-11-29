# Portfolio write-up: Autonomous RCA Investigator

A short, self-contained description of the project for a portfolio page, a CV line or an interview. It states what was built, the
decisions that mattered, what was measured and what was not. Numbers are filled in only from committed result files; slots marked
**(fill after the run)** are waiting for the held-out evaluation. The shop is simulated (about a fifth of its product titles and queries are real public text from two open datasets; see `THIRD_PARTY_NOTICES.md`). The longer explanation is in
[PROJECT_GUIDE.md](PROJECT_GUIDE.md); every change and its reason is in [CHANGES.md](CHANGES.md).

## One-paragraph pitch

An AI investigator for an online shop: when conversion drops, it gathers evidence with read-only tools, asks a small hosted language
model (Qwen3-8B, 8k window) to rank possible causes, and lets **code verify every claim** before reporting, saying "inconclusive"
rather than guessing. It runs against a simulated shop that injects known faults, so its answers can be graded against the truth. The
project is as much about **measuring an AI system honestly** as about building one: frozen test sets, a one-shot final run enforced by a
guard, a comparison with a no-AI baseline, and a sorted account of every failure.

## The problem and the constraints

Root-cause analysis for a metric drop is slow, manual work, and an AI that sounds confident while being wrong is worse than no AI. The
capstone (Track B) made it harder on purpose: one small hosted model, an 8,192-token window, at most 10 model calls per query, a
corpus of 500 to 2,000 documents, a frozen gold set of 60 to 100 items, and no frontier model in the evaluated system. The design
question became: *what should a small model be trusted with, and what must code own?*

## How it works

```mermaid
flowchart LR
    S[Simulated shop<br/>shoppers, funnel, change log] -->|publishes telemetry| D[Detector<br/>CUSUM monitors]
    O[Operator<br/>injects a fault] -->|sealed truth| T[(Truth store<br/>never visible to the agent)]
    O --> S
    D -->|alarm| Q[Investigation queue]
    Q --> C[Checklist<br/>typed read-only tools]
    C --> L[Labels<br/>supports / contradicts / unavailable]
    L --> R[Re-test on fresh data]
    R -->|confirmed| M[Qwen3-8B<br/>ranks causes]
    M --> G[Gate in code<br/>repair mix-ups, validate citations]
    G --> H[Retrieval hints<br/>dated, not evidence]
    H --> P[Report<br/>hypothesis or inconclusive]
    R -->|recovered| N[No confirmed drop]
    G -->|rejected| V[Human review]
```

Code does the arithmetic, the labelling, the re-test, the citation check and the budget; the model orders causes and words a
rationale. Retrieval over past-incident records (hybrid keyword and vector search, vectors from the hosted embeddings endpoint)
supplies *hints* that are labelled as not evidence.

## How it is evaluated

```mermaid
flowchart LR
    G1[Gold sets<br/>80 + 60 synthetic incidents<br/>frozen with hashed manifests] --> DEV[Dev set: 20<br/>tune, repeat freely]
    DEV --> F[Freeze<br/>config + code tree + corpus + policy hashes<br/>git tags]
    F --> GUARD{Guard<br/>tree unchanged?<br/>not run before?}
    GUARD --> HELD[Held-out: 60 unseen<br/>one run]
    HELD --> SC[Score by each item's rule<br/>sealed truth]
    SC --> CMP[Paired comparison<br/>vs rule-based baseline]
    SC --> TAX[Failure taxonomy<br/>retrieval, reasoning, tool-call, hallucination]
    SC --> TR[Langfuse traces<br/>with scores]
```

Three layers are measured: **retrieval** (precision, recall, MRR), **reasoning** (citation validity, labels) and the **final result**
(pass rate, top-1/top-3, abstention, confident-wrong rate, cost). Every rate carries a 95% interval. The agent is compared with a
rule-based program with no AI on the same incidents; a strict secondary row never counts a model outage as a correct "I can't tell".

## Decisions worth talking about

| Decision | Why | Alternative rejected |
|---|---|---|
| Code owns the verdict; the model proposes an order | In a separate implementation's evaluation, a model alone abstained correctly 30% of the time against 80% for rules | trusting the model's own answer |
| Repair a *mix-up* in citations, never an *invented* id | A mix-up (a real signal cited for the wrong cause) is a labelling slip code can fix safely; an invented id signals an unreliable answer and must fail | reject everything (5 of 20 dev answers were lost) or repair everything (hides fabrication) |
| Freeze everything before the held-out run, and enforce it in a guard | A tuned result is not a measurement; the guard checks the manifest root, the scoring-policy hash, the exact source tree and that no run exists | trusting discipline |
| Pre-register the decision rule and a strict secondary row | A conclusion fixed before the data cannot be adjusted to flatter it | choosing the reading afterwards |
| Use the hosted embeddings endpoint and prove it equals the local model | The endpoint is part of the brief; cosine 1.0 on a check shows the index is unchanged | local only |
| Read the 8k window as a measured limit | Endpoint probes: 8,000 tokens accepted, 8,300 rejected; prompts average about 3,600 tokens, so the window is not the binding constraint (dev, 20 calls) | assuming 32k |
| Keep failures visible | A taxonomy and a "model failure" flag make the reasons for failure countable | reporting only the pass rate |

## What I would highlight as engineering

- A **trustworthy evaluation pipeline**: synthetic gold sets with sealed truth, hashed manifests, a scoring policy whose hash is part
  of each frozen config, a one-run lock, paired statistics (bootstrap interval, exact McNemar test).
- **Defensive integration of a small model**: strict JSON output, typed tool arguments, a token budget with a hard prompt cap, a call
  budget of 10, retries counted, untrusted text marked as data.
- **Operability**: one trace per investigation in Langfuse (tool, model and event spans with token counts, no keys, no prompt text by
  default), a Docker Compose deployment with a read-only root filesystem and dropped capabilities, a read-only Streamlit viewer.
- **Honest engineering process**: every departure from the plan is dated with a reason (`docs/deviations.md`), an independent review
  was run and acted on, and the change log says what changed and why.

## Stack

Python 3.12, FastAPI and htmx (console), Streamlit (viewer), SQLite with FTS5 (keyword index and event log), Pydantic, httpx,
NumPy, ONNX Runtime and the `bge-small-en-v1.5` embedder (local fallback), Qwen3-8B served by vLLM behind the upGrad gateway,
Langfuse, Docker Compose, `uv`, pytest (about 300 test files) and Ruff. About 24,000 lines of source.

## Results

| What | Result |
|---|---|
| Dev set (20 incidents, tuning only), after the pre-freeze changes | 10 passed, 0 errored (`docs/review/results/submitted_dev_v3_metrics.json`) |
| Held-out set (60 unseen incidents, one run): pass rate with 95% interval | **0.43** [0.32, 0.55] (`docs/EVALUATION_REPORT.md`) |
| Paired comparison with the rule-based baseline (0.73 [0.62, 0.83]) | difference **−0.30** [−0.43, −0.17]: rules better. Abstention is the main gap (40% against 85%) |
| Failure taxonomy (pre-labelled by code; a person confirms) | 34 of 60 failed: 28 reasoning errors, 6 unclassified |
| Reasoning layer | only 15% of the model's rankings had valid citations as written; the gate made 98% reportable; top cause right for 74% of single-cause incidents |
| Retrieval layer | hybrid hit@3 0.92 with the stage in the query, but about chance (0.42) with the query the agent sends today |
| Prompt size against the window | about 3,600 tokens per call against a 6,000 cap and an 8,192 window (dev, 20 calls) |

How to read it: the point is the measurement, not a win. A result below the no-AI baseline, with its causes sorted and explained, is
a valid and useful finding.

## What I learned

- A small model is good at ordering and wording and unreliable at facts, citations and knowing when it cannot tell. Put the facts
  in code.
- The harness's assumptions can matter as much as the agent: a one-shot snapshot at alert time made two incidents look unsolved that
  the live system would re-check later. Look at *why* an item fails before tuning anything.
- A resume-by-default test runner silently skipped a re-run; defaults that save time can hide a stale result.
- Claims age: the documents said "Docker not run" and "no Streamlit" after both had changed. Verifying each claim against the code or a
  result file, and keeping a change log, is cheap and worth it.
- An independent review early finds the problems you have stopped seeing (a dead endpoint scoring as a correct abstention, a
  "frozen" config that did not freeze the code).

## Honest limitations

The corpus has 473 documents against the minimum of 500 (the planned 50 hand-written records were never supplied). There is no refusal
policy, personal-data handling or injection suite in this investigator. The baseline rows come from a separate implementation's
simulator. The held-out set is 60 items, so intervals are wide. The investigator takes a single alert-time snapshot in the harness
where the live system would re-check later. The scripted corpus records were drafted with AI assistance (see `corpus/PROVENANCE.md`) and
the reports say so.

## Links

Repository and branch: `vsihag-github/Capstone`, `evals_langfuse_submission`. Reports: the evaluation report and the technical report
(PDFs at the paths the submission links to). Traces: one public Langfuse trace per real run **(fill after the run)**. Demo: the
recorded walkthrough **(update after the run)**. Related implementation of the same idea: `deepak-m1shra/agentic-ai-capstone`.

## Role and contribution

**(To be written by the author in their own words: what you personally designed, built, measured and decided, and what the team did.
The evaluation methodology, the harness, the tracing and the deployment described above are the parts added in this branch; say which
of them you did.)**

## A 60-second version for an interview

"I built an AI investigator that explains why an online shop's sales dropped, on a simulated shop so I could grade it against the
truth. The model is small, so I gave it a narrow job: order the likely causes. Code gathers the evidence, labels it, re-tests the drop
and checks every citation, and the system says 'inconclusive' when it cannot tell. The part I'm proudest of is the evaluation: frozen
test sets, a guard that allows exactly one final run, a comparison against a no-AI baseline, and a classification of every failure. The
honest takeaway was that a small model alone cannot abstain, which is why the checking code owns the verdict."
