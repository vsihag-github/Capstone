# Autonomous RCA Investigator (upGrad Track B capstone)

Final submission: Fri 27 Nov 2026. Mentor meeting: Tue 24 Nov evening. Branch for all work:
`feature/upgrad-endpoints` on the fork `deepak-m1shra/agentic-ai-capstone`. Never push to `main`, never force-push.

## Read first (in this order)
`docs/HANDOFF.md` (setup and the current task), `docs/review/PHASE1_GAP_REPORT.md` (what is missing, ranked),
`docs/review/CORPUS_AUDIT.md` (the incident-records audit), `docs/review/TASKS.md` (tasks, status, checkpoints), `docs/review/AGENT_DESIGN.md`, `docs/review/EVAL_PLAN.md` (Phase 2 plan: gold set, three eval layers, endpoint budget, schedule), `docs/PROGRESS.md`, `docs/deviations.md`, `docs/OFFICE_NETWORK.md`.

## Commands (Python 3.12 is pinned by `.python-version`; use uv)
- `uv sync --group ui`: install everything, including dev tools and Streamlit.
- `uv run python tools/smoke_endpoints.py [--context-probe]`: live check of the two upGrad endpoints (never prints keys).
- `uv run pytest tests/unit -m "not owed" -q` (about 1 minute); the whole suite is `uv run pytest -m "not owed" --ignore=tests/browser -q` (about 10 minutes).
- `uv run ruff check src tests tools`, `uv run rca spec-check`, `uv run python -m rca.corpus --check`, `uv run python -m rca.corpus.audit` (must report 0 findings).
- `uv run rca start` (shop 8100, investigator 8200), then `uv run python -m rca.ui` (Streamlit, 8501).

## State on 23 Nov (streams S1-S5 merged; S6 integration in progress)
Done and merged: simulator, detector, 13 tools, sealed truth, hybrid retrieval, audited 1,000-record corpus (1,023 documents), gateway with
pre-flight token guard, response cache and replay, Langfuse tracing hooks, digest reducer, verdict engine and SYS-R, attribution estimator,
citation validator, gold set generated and frozen into `eval/` (80 incidents, 30 follow-ups, 30 refusals, 80 queries, probes), evaluation
harness with held-out guards, retrieval eval v2, judge harness, guardrails, human approval with undo, Streamlit screens, Dockerfile/CI (not run).
The chat and embeddings endpoints were smoke-tested live (22 Nov); a live Langfuse trace was verified on the US cloud (23 Nov, `tools/smoke_langfuse.py`).
**Not done:** human review of the gold cards and the tag `eval-frozen-v1`; harness-to-gold glue (S6: G1-G7); SYS-R and SYS-P baselines on gold;
the agent loop (design in `docs/review/AGENT_DESIGN.md`); live eval runs; Docker run; the report and demo.
**Held-out truth is committed in `eval/truth/`: sessions that write prompts or agent code must not read it or any held-out gold.**

## Rules
- Secrets: never print, paste, log or commit a key. Keys live only in `.env`, certificates in `data/certs/` (both git-ignored). Do not read
  `.env`; run `tools/smoke_endpoints.py`, which reads it. TLS verification stays on, always.
- Track B limits: at most 10 agent steps per query; corpus 500-2,000 documents; 60-100 gold items frozen before agent code; no frontier
  model in the evaluated system; Streamlit front end.
- Code computes every number; the model never does arithmetic. Report only measured numbers; label synthetic and pilot data as such.
- Every departure from the plan goes in `docs/deviations.md` with a date and a reason. Do not rewrite working code just to match the doc pack.
- Style and guards: ruff, line length 130; files under 600 lines; no system clock outside `core/clock.py` (a meta test enforces it);
  nothing in the investigator packages or `rca/ui` may import `rca.truth` or call `/operator` (a boundary test enforces it).
- Commit small and often with clear messages; push to `feature/upgrad-endpoints` only.

## Work is organised as tasks and streams
`docs/review/TASKS.md` is the source of truth: the full scope of `docs/review/EVAL_PLAN.md` at its original sizes plus a 1,000-record
corpus, split into streams (S1-S5, corpus, agent, report) with the files each owns. Take only your stream's tasks and edit only its files.
No LLM agent node is written before the tag `eval-frozen-v1` and the recorded SYS-R and SYS-P baselines.

## Next, in order
1. Run the smoke test; fix gateway/embeddings problems it shows (a 400 on `seed`, `chat_template_kwargs` or `response_format` means
   stop sending that parameter). Then `--context-probe`; if the token estimator undercounts, lower the prompt limit in `rca/llm/prompt.py`.
2. Phase 2, the evaluation plan, in three layers: retrieval (recall, precision, MRR), reasoning (LLM-as-judge), final result; freeze the
   gold set before agent code. Mentor notes: improve the gold data with a guided round and a critique round; document each design choice
   with its alternatives and why one was chosen; call out any special setting or data point and why it was used.
3. Then guardrails (Phase 3) and the agent loop on the existing 13 tools; scale the corpus to 1,000 only with the audit as the critic.
