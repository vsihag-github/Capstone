# Handoff: run the live evaluation on your own machine

Status: rewritten on 24 Nov 2026. It replaces the 22 Nov smoke-test handoff (the endpoints and Langfuse have since been verified once). Everything in the repository that needs no key is built and pushed; **everything that calls the language model needs your local `.env`, and the cloud sandbox cannot reach the upGrad endpoints.** This page tells a Claude Code session on your machine how to set up, what to run, in what order and which rules to keep. Nothing here contains a key. All data is synthetic.

## 1. Why local, and how the work is split

| Where | What runs there |
|---|---|
| **Your machine (Claude Code in VS Code)** | everything that calls the chat or embeddings endpoint, Langfuse, Docker, the held-out run, tags, the final report build, the demo recording |
| **Cloud sessions** (branches `stream/*`) | code that can be built and tested offline against the fake model (`tests/doubles/fake_llm.py`): the single-prompt baseline, the agent nodes, the server-side refusal check, taxonomy, report tooling. The local session merges their branches into `feature/upgrad-endpoints` |

Keys live only in `.env`, certificates only in `data/certs/` (both git-ignored). The project setting `.claude/settings.json` denies reading `.env`; use `tools/check_env.py` and the smoke tests, which read it for you.

## 2. Set up (about 15 minutes)

```bash
git clone https://github.com/deepak-m1shra/agentic-ai-capstone.git     # or: git pull in your existing clone
cd agentic-ai-capstone
git checkout feature/upgrad-endpoints && git pull origin feature/upgrad-endpoints
uv sync --group ui                       # Python 3.12 is pinned by .python-version
code .                                   # VS Code; Python: Select Interpreter -> .venv
```

1. **Certificates** in `data/certs/` (create the folder): `vm04-ca.crt` for chat, `vm02-ca.crt` for embeddings. They are different files; TLS verification stays on.
2. **`.env`**: copy `.env.example` to `.env` and fill `LLM_API_KEY` and `EMBEDDINGS_API_KEY` (URLs, model names and certificate paths are already filled). For tracing add `LANGFUSE_BASE_URL=https://us.cloud.langfuse.com`, `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`. Programs do not read `.env` themselves: run them as `uv run --env-file .env <command>`, or export the variables in the terminal.
3. **Models**: `uv run rca setup-model` (the local embedding model and the Qwen tokenizer, hashes verified, once). Without the Qwen tokenizer the token-exact tests skip.
4. **Office network**: read `docs/OFFICE_NETWORK.md` if PyPI or the endpoints are blocked.

Checks, in this order (all must pass before any evaluation):

```bash
uv run python tools/check_env.py --require tracing         # names and shapes only, never values
uv run python tools/smoke_endpoints.py                     # chat and embeddings: RESULT: chat PASS, embeddings PASS
uv run python tools/smoke_langfuse.py                      # RESULT: PASS and a trace link
uv run ruff check src tests tools && uv run rca spec-check
uv run python -m rca.corpus.audit                          # 0 findings
uv run python -m rca.harness.freeze --verify               # root hash b942c929... (the frozen gold set)
uv run pytest tests/unit -m "not owed" -q                  # about 7 minutes
```

| Symptom | Fix |
|---|---|
| `certificate file not found` | check the file names in `data/certs/` and the paths in `.env` |
| TLS or `SSLError` | wrong certificate for that service: chat = vm04, embeddings = vm02 |
| HTTP 401 | wrong key or URL for your group |
| HTTP 429 | a teammate is using the shared key (one active request per key); wait and rerun |
| `parameter ...: HTTP 400` | the server rejects that optional setting; stop sending it |
| `ESTIMATOR UNDERCOUNTS` | lower the prompt limit in `rca/llm/prompt.py` |
| cannot reach the endpoint | not on a network that can reach `103.42.50.41:1034/1035`; try another network or VPN |

## 3. Rules for every session on this machine

- **The gate.** No model-written agent node before the tag `eval-frozen-v1` and the recorded baselines. Prompts and settings are tuned on the 20 **dev** incidents only.
- **Held-out is sealed.** `eval/truth/` is committed, so **a session that writes prompts or agent code must not open `eval/truth/`, `eval/gold/incidents.jsonl` (it holds the full answers), held-out gold, or any per-item held-out result.** The human starts held-out runs; prompt authors see aggregates afterwards.
- **Secrets.** Never print, paste, log or commit a key. Do not read `.env`. TLS verification stays on.
- **No frontier model** in the evaluated system. At most 10 model calls per query. Code computes every number.
- **One request at a time** on the shared key. Check no teammate is running before a long run.
- **Git.** Push only to `feature/upgrad-endpoints` (or a `stream/*` branch). Never push to `main`, never force-push. Small commits with clear messages and no attribution trailers.
- **Files** under 600 lines, ruff line length 130, no system clock outside `core/clock.py`, investigator packages and `rca/ui` never import `rca.truth` or `rca.harness`.
- **Record every departure** in `docs/deviations.md` with a date and a reason.

## 4. First prompt for Claude Code on your machine

Paste this into Claude Code opened in the repository:

> Read `docs/HANDOFF.md`, `CLAUDE.md`, `docs/review/TASKS.md` (sections "Pending for 24 Nov morning" and "Remaining work: method and estimates") and `docs/review/EVAL_PLAN.md` section 4. Run the checks in `docs/HANDOFF.md` section 2 and report the results. Then continue with the next unfinished stage in section 5 of the handoff. Obey the rules in section 3: do not read `.env`, `eval/truth/` or held-out files. Stop and ask me before any held-out run or tag.

## 5. The live-evaluation runbook

Order matters: the gate decides it. Key time is exclusive endpoint time from `docs/review/EVAL_PLAN.md` section 4.

| Stage | What | Commands (all `uv run --env-file .env ...` where a key is needed) | Key time | Artifact | Done when |
|---|---|---|---|---|---|
| **0. Gate** (you) | review the gold cards (guide: `docs/GOLD_REVIEW_GUIDE.md`, about 1 hour), freeze tag | `python tools/render_gold_review.py --focus`, review `data/review/gold_review_focus.md`, fill `docs/review/GOLD_REVIEW_LOG.md`; `python -m rca.harness.freeze --tag-dry-run`, then run the printed `git tag -a eval-frozen-v1 ...` | 0 | tag `eval-frozen-v1` | `git tag -l eval-frozen-v1` shows it |
| **1. Rule-based baseline, held-out** (you) | record the baseline that needs no key, after the freeze and before any agent code | `python tools/make_baseline_config.py --system rules`, commit the file, create the printed tag `rules-frozen-v1`, then `rca eval-run --split heldout --system rules --config docs/review/configs/rules-frozen-v1.json --confirmed-by "<your name>"` | 0 (about 15 min CPU) | `data/eval/runs/heldout/rules/heldout-run-1/` | lock file exists; `metrics.json` written |
| **A. Single-prompt baseline** | three strategies on dev, choose the best, then one held-out run | `rca eval-run --split dev --system prompt` per strategy (strategy selected by the branch's option); write the chosen prompt file; `python tools/make_baseline_config.py --system prompt --prompts-file <file>`; tag `prompt-frozen-v1`; `rca eval-run --split heldout --system prompt --config docs/review/configs/prompt-frozen-v1.json --confirmed-by "<your name>"`; then tag `baseline-recorded-v1` | about 0.7 h | dev and held-out run folders | both baselines recorded and the tag exists |
| **B. Agent dev iterations** | at most about 12 runs on the 20 dev incidents, tuning prompts only on dev; planner snapshots (50), labeler micro-eval (100), determinism check (5 incidents twice), Agent without retrieval on dev | `rca eval-run --split dev --system agent` and `--system agent-no-rag`; the component evals from `EVAL_PLAN.md` 2.3 | about 2.6 h | `data/eval/runs/dev/agent/` | the agent runs end to end on at least 5 dev incidents by **Wed 25 18:00**, else switch to the planner-only mode and record it |
| **C. Retrieval live** | hosted embeddings, reranker and chunking comparisons, paired bootstrap | `python -m rca.harness.gold --index data/corpus.db --out docs/review/results/retrieval_v2_hosted.json` with `RCA_EMBEDDER=auto`, plus the ablation runs (`python -m rca.rag.ablation ...`) | small | `docs/review/results/` | numbers with chance baselines |
| **D. Judge and freeze** | two people label 30 dev outputs, tune the judge prompt (at most 3 rounds), context ladder (reduced), guardrail dry runs; then freeze the agent config | `rca eval-judge-pack`, `rca eval-judge-collect`; `python tools/make_baseline_config.py --system agent --prompts-file <agent config>`; tag `dev-final-v1` | about 1.3 h | `docs/review/configs/dev-final-v1.json` | tag exists, hash recorded |
| **E. Held-out run** (you start it) | once, in the window **Thu 26, 13:00 to 17:00** | `rca eval-run --split heldout --system agent-no-rag ...` then `--system agent ...` (both with `--config docs/review/configs/dev-final-v1.json --confirmed-by "<your name>"`), then the judge over the three systems, follow-ups, refusals, injection and personal-data runs | about 1.9 h | `data/eval/runs/heldout/` | lock files exist for each system; no rerun |
| **F. After the run** | human review (30 outputs) and judge validation, failure taxonomy, Langfuse screenshots, results rendered into the docs, 12-page report, demo recording, clean-machine test, tag `v1.0-submission` (you confirm) | `rca eval-review-pack`, `rca eval-report`, `python tools/render_docs.py`, `python tools/build_report.py`, `tools/clean_machine_test.sh` | 0 | `docs/review/results/`, `data/report/REPORT.pdf` | report is exactly 12 pages; docs checker passes |

The last two held-out runs (agent, then agent without retrieval) are one command: `bash tools/finish_heldout.sh "<your name>"` (it checks the tag, runs each system once, and pushes only the aggregate metrics file).

If a held-out command is refused, read the message: it names the rule (tag missing, hash different, lock exists, no confirmation). Never edit a frozen file to get past it.

## 6. What to commit and what to hand back

- Commit metrics and aggregate results under `docs/review/results/` (outside `eval/`: a run folder inside `eval/` would break the freeze check) and the small config files under `docs/review/configs/`.
- Do not commit `data/` (git-ignored), keys, certificates, per-item held-out outputs, or screenshots containing keys.
- After each stage, run `uv run python tools/render_docs.py`, `uv run python tools/check_docs.py` and push to `feature/upgrad-endpoints`.
- Share aggregates (tables, intervals) with the cloud sessions and the mentor; never paste held-out per-item results into a session that edits prompts.

## 7. What a cloud session needs from you

Cloud sessions build branches `stream/*`. When one finishes, merge it: `git fetch origin && git merge --no-ff origin/stream/<name>`, run ruff, spec-check, the audit, the freeze check and the unit tests, then push. They never have your keys.

## 8. Reference

The live demo path, the guide and the metrics: `README.md`, `docs/PROJECT_GUIDE.md`, `docs/EVAL_METRICS.md`, `docs/MENTOR_MEETING.md`, `docs/DEMO_SCRIPT.md`. The plan and estimates: `docs/review/EVAL_PLAN.md`, `docs/review/TASKS.md`. The agent design: `docs/review/AGENT_DESIGN.md`. Endpoint facts: `docs/review/ENDPOINT_CHECK.md`, `docs/llm/README.md`. Word meanings: `docs/TERMINOLOGY.md`, `docs/GLOSSARY.md`.
