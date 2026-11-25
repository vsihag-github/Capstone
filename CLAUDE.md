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

## State on 24 Nov, night (all build streams and the documentation streams are merged into `feature/upgrad-endpoints`)
Done and merged: simulator, detector, 13 tools, sealed truth, hybrid retrieval, audited 1,000-record corpus (1,023 documents), gateway with
pre-flight token guard, response cache and replay, Langfuse hooks (live trace verified), digest reducer, verdict engine and Rule-based baseline,
attribution, citation validator, gold set generated into `eval/` (80 incidents, 30 follow-ups, 30 refusals, 80 queries, probes), harness with
held-out guards, S6 glue G1-G7 (Rule-based baseline dev run, retrieval v2), judge harness, guardrails, approval with undo, Streamlit screens, Dockerfile/CI,
documentation set from D1 and D3 (`docs/*.md`, checker `docs/check_docs.py`). Gates green: ruff, spec-check 18/18, corpus audit 0/1000, freeze --verify.
Tests that need the pinned Qwen tokenizer skip when `models/qwen3-8b` is absent (`rca setup-model` installs it).
**Gold set: re-frozen after the 6 MUST-FIX fixes (`stream/goldfix`, root hash `b942c9297a4a5122ea72e15b360ae9526c3584007ea230e9cdf445eb26b5ba36`); the tag `eval-frozen-v1` is NOT created.**
A person must first review the flagged cards (guide `docs/GOLD_REVIEW_GUIDE.md`; `uv run python tools/render_gold_review.py --focus` -> `data/review/gold_review_focus.md`; log `docs/review/GOLD_REVIEW_LOG.md`; flagged items are in
`docs/review/GOLD_PRESCREEN.md` and "Left for the human review" in `docs/review/streams/goldfix.md`), then run `uv run python -m rca.harness.freeze --tag-dry-run` and create the tag.
Live demo path (rule-based verdict, report, plan, tracing context, replay recording) is merged (`stream/s7`). Held-out guard: baselines have their own config tags
(`rules-frozen-v1`, `prompt-frozen-v1`), agents use `dev-final-v1` (`docs/deviations.md` 24 Nov; `tools/make_baseline_config.py`).
**Live evaluation runs on the user's machine** (cloud cannot reach the endpoints): read `docs/HANDOFF.md`; next steps and where each runs: `docs/review/TASKS.md`
("Remaining work", "Where each work item runs"). Branch prompts for the gated sessions: `docs/review/NEXT_SESSIONS.md`.
**Also merged on 24 Nov night:** the agent loop and the agent harness systems (`stream/agent`, offline, never run against a real model), the single-prompt baseline with three strategies
(`stream/single-prompt`, offline), server-side refusal, failure class F7 and per-item detection (`stream/refusal-and-taxonomy`), report tooling (`stream/report`), and an independent model review of the
whole gold set (`stream/gold-review`, `docs/review/GOLD_REVIEW_LOG.md`: nothing forces a regeneration if its exclusions and rules are adopted). Merged: `stream/scoring-policy` (the review's decisions in a hashed `spec/scoring_policy.toml`, folded into every frozen config); the person responsible confirmed the four contested decisions
on 24 Nov (`docs/review/GOLD_REVIEW_LOG.md` section 8). The gold set is ready to tag.
**Not done:** the tag `eval-frozen-v1` and the tag `rules-frozen-v1` (a person creates them: exact commands in `docs/HANDOFF.md` stage 0 and 1); the rule-based and single-prompt baselines on held-out; every run that needs the model (dev tuning of the
single prompt and the agent, judge calibration, held-out run); Docker re-run with the live path; `tools/clean_machine_test.sh`; demo video; final report PDF. Rule-based baseline dev result (synthetic, n=20): outcome accuracy 0.80 [0.60,0.95], 0 LLM calls.
**Held-out truth is committed in `eval/truth/`: sessions that write prompts or agent code must not read it, `eval/gold/incidents.jsonl` (full answers, not sealed) or any held-out gold.**

## Rules
- Secrets: never print, paste, log or commit a key. Keys live only in `.env`, certificates in `data/certs/` (both git-ignored). Do not read
  `.env`; run `tools/smoke_endpoints.py`, which reads it. TLS verification stays on, always.
- Track B limits: at most 10 agent steps per query; corpus 500-2,000 documents; 60-100 gold items frozen before agent code; no frontier
  model in the evaluated system; Streamlit front end.
- Code computes every number; the model never does arithmetic. Report only measured numbers; label synthetic and pilot data as such.
- Every departure from the plan goes in `docs/deviations.md` with a date and a reason. Do not rewrite working code just to match the doc pack.
- Style and guards: ruff, line length 130; files under 600 lines; no system clock outside `core/clock.py` (a meta test enforces it);
  nothing in the investigator packages or `rca/ui` may import `rca.truth` or call `/operator` (a boundary test enforces it); one exception: `rca/ui/client.py` calls the
  operator routes for the Demo controls page, on the demo shop only.
- Commit small and often with clear messages; push to `feature/upgrad-endpoints` only.

## Work is organised as tasks and streams
`docs/review/TASKS.md` is the source of truth: the full scope of `docs/review/EVAL_PLAN.md` at its original sizes plus a 1,000-record
corpus, split into streams (S1-S5, corpus, agent, report) with the files each owns. Take only your stream's tasks and edit only its files.
No LLM agent node is written before the tag `eval-frozen-v1` and the recorded the recorded rule-based and single-prompt baselines.

## Next, in order
1. Run the smoke test; fix gateway/embeddings problems it shows (a 400 on `seed`, `chat_template_kwargs` or `response_format` means
   stop sending that parameter). Then `--context-probe`; if the token estimator undercounts, lower the prompt limit in `rca/llm/prompt.py`.
2. Phase 2, the evaluation plan, in three layers: retrieval (recall, precision, MRR), reasoning (LLM-as-judge), final result; freeze the
   gold set before agent code. Mentor notes: improve the gold data with a guided round and a critique round; document each design choice
   with its alternatives and why one was chosen; call out any special setting or data point and why it was used.
3. Then guardrails (Phase 3) and the agent loop on the existing 13 tools; scale the corpus to 1,000 only with the audit as the critic.
