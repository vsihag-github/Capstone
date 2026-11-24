# Reproducing the results from a clean clone

Status: **partly verified by running on 22 Nov 2026 (Linux, Python 3.12.3).** Steps 1 to 5 were run in a fresh clone (install, models, catalog,
history, corpus build and audit, the gold-set hash check, the retrieval check). **Not runnable yet, and said so plainly:** the evaluation
runner for the baselines (`rca eval-run --system rules` answers "system Rule-based baseline is not built yet"), the agent, replay from the response cache as a
command, and every live-endpoint step. No git tags existed in the clone (`git tag` was empty), so the tag steps describe the procedure, not a
result. There are **no measured evaluation results in this repository yet**; this page does not state any. All data is synthetic.

## 1. What "reproduce" means here

| Layer | Needs | Deterministic? | Status |
|---|---|---|---|
| The synthetic world (catalog, history) | nothing but the code and fixed seeds | yes (same seeds, same data; the history ends at the time you run it) | verified |
| The corpus (1,000 incident records plus reference documents) and its audit | the local embedder (or hosted) | the records and the audit result yes; the index embeds with either encoder (`meta.embedder` says which) | verified |
| The frozen gold set (80 incidents, 30 follow-ups, 30 refusals, 80 retrieval queries, probes) | nothing | yes, by hash | verified |
| Retrieval check (`rca.rag.evaluate`) | the corpus index | yes (seed 42) | verified |
| Baselines Rule-based baseline and Single-prompt baseline, the agent, the judge, the reports | for Rule-based baseline none; for the rest the chat endpoint | Rule-based baseline yes, the others only through the response cache | **not runnable yet** |

## 2. Install and fetch the models

```bash
git clone https://github.com/deepak-m1shra/agentic-ai-capstone.git && cd agentic-ai-capstone && git checkout feature/upgrad-endpoints
```

```bash
uv sync --locked --group ui
```

```bash
uv run rca setup-model
```

Details, expected output and troubleshooting: `docs/INSTALLATION.md`. `--locked` makes the install fail rather than change `uv.lock`, which is what you
want when reproducing. Expected runtime: about a minute for the install on a warm cache (network-bound otherwise), 8 s for the models.

## 3. Rebuild the world, the corpus and the audit

```bash
uv run rca spec-check
```

```text
spec-check: 18 of 18 checks passed (all good)
```

```bash
uv run rca build-catalog && uv run rca backfill
```

(8.5 s and 17 s.)

```bash
uv run rca build-corpus --allow-incomplete
```

```text
WARNING: pilot-only corpus; team-authored records and human review are still missing
wrote data/corpus.db (corpus version 72e4a82628fb6cde6f533cb9bec9dc4f4a3ca60346aff322da9816a34d6ca56e)
```

(29 s with the local encoder.) The corpus version is a hash of the corpus content: the same on any machine that builds the same records. The audit
is the critic of the 1,000 records and must report no finding:

```bash
uv run python -m rca.corpus --check
```

```bash
uv run python -m rca.corpus.audit
```

```text
0 of 1000 records have at least one finding; 0 have a blocker.
```

## 4. Check the frozen gold set against its hash

The gold set is in the repository under `eval/` (`gold/` is what a system may see; `truth/` is sealed and **must not be read by anyone writing prompts
or agent code**: `CLAUDE.md`, `tests/boundary.py`). `eval/MANIFEST.json` holds a SHA-256 per file and one root hash.

```bash
uv run python -m rca.harness.freeze --verify
```

```text
manifest OK, root hash b942c9297a4a5122ea72e15b360ae9526c3584007ea230e9cdf445eb26b5ba36
```

It recomputes every file's hash and the root. A different number, or "mismatch", means a frozen file changed: do not run any evaluation, restore
the file with `git checkout -- eval/`. `--verify` regenerates nothing and takes about a second. (`rca eval-freeze` is not wired in the CLI yet, so call the module as above; `--tag-dry-run` prints the
tag command and `--create-tag --confirm-freeze` is the human-only step that creates the tag.)

## 5. Retrieval check (offline)

```bash
uv run python -m rca.rag.evaluate
```

It prints JSON for 50 scripted leave-one-out cases (seed 42) on the current index and the local or hosted encoder. On the corpus built in step 3
(local encoder, 13 s) it printed `hit_at_3` / `hit_at_5` of 0.48 / 0.62 (keyword), 0.52 / 0.66 (vector) and 0.56 / 0.62 (hybrid), with the
hand-written cohort reported as unavailable. **Read these as a pilot check on generated records**, not as retrieval quality: the records come
from one generator, 50 cases make one case worth 2 points, and `docs/review/ENDPOINT_CHECK.md` explains why the figure changed between corpus
versions. The number you get must equal this one only if your corpus version equals the one above. The newer retrieval evaluation (`rca.rag.eval_v2`,
gold queries with rule-based relevance, chance baseline) has no command-line entry yet; it runs from tests and from code.

## 6. Tags and guards

| Tag | Meaning | Created by | State on 22 Nov |
|---|---|---|---|
| `eval-frozen-v1` | the gold set is frozen; the tag message carries the root hash from step 4 | a human, after reviewing the gold cards (`--create-tag --confirm-freeze`) | not created (no tags in the clone) |
| `baseline-recorded-v1` | Rule-based baseline and Single-prompt baseline are recorded on the held-out set, before any agent code | a human | not created |
| `dev-final-v1` | prompts, thresholds, model parameters and the judge prompt are frozen as one config hash | a human | not created |
| `v1.0-submission` | the submitted state | a human | not created |

`tools` and sessions never create tags. **The held-out guards** (`src/rca/harness/guards.py`) refuse a held-out run unless: (1) the manifest verifies and its
root hash equals the one in the `eval-frozen-v1` tag message; (2) the config hash equals the one in `dev-final-v1`; (3) no run lock exists for that
system (the lock is created when the run starts); (4) a human confirmation is passed with `--confirmed-by` and written to the run log. A second
run needs `--rerun`, writes `heldout-run-2`, and the report shows both. `--limit` and `--fresh` exist for dev only. With no tags the guard refuses, which
is the correct behaviour today.

## 7. Running the evaluation (blocked today)

The intended commands (`rca eval-run`, `rca eval-report`, `rca eval-review-pack`) are wired in the CLI. Two things to know before you try:

- `--eval-dir` defaults to `data/eval`, but the committed gold set is in `eval/`: pass `--eval-dir eval`.
- On this branch the first system is not built: `uv run rca eval-run --split dev --system rules --eval-dir eval --limit 1` prints
  `rca eval-run: system Rule-based baseline is not built yet (rca.agent.rule_baseline:run_item does not exist)` (the glue task G4 in `docs/review/TASKS.md`). Until it exists, no
  per-incident result can be reproduced from this repository, and `data/eval/runs/` stays empty.

When it exists, the order is: dev first (any number of times, `--split dev`), then once on held-out after the tags. Rule-based baseline needs no endpoint. Single-prompt baseline, the
agent and the judge need the chat endpoint and its one-request-at-a-time budget (`docs/review/EVAL_PLAN.md` section 4).

## 8. Rerunning from the response cache, with no endpoint

The pieces exist as a library (`src/rca/llm/cache.py`), tested offline:

- `ResponseCache` keys a chat reply by the SHA-256 of the canonical request (model, messages, temperature, `max_tokens`, `seed`, response format,
  template kwargs). Modes: `readwrite` (hit returned, miss goes to the endpoint and is stored), `replay` (a miss raises `ReplayMiss`; **the endpoint is never called**),
  `off`. A changed prompt cannot hit a stale entry. Hits are flagged `cache_hit`, so no latency is ever taken from them.
- `ToolTape` records tool results the same way, so a tape plus a cache replays a whole investigation with no endpoint and no database.
- Entries written during the held-out run are never deleted or overwritten (database triggers, not only code).

**Not available as a command today:** no program or CLI switch enables the cache (`docs/CONFIGURATION.md`, section 3), and there are no recorded runs to replay.
Once runs are recorded, rerunning means: same code revision, the same cache file, `replay` mode; any prompt change shows up as a `ReplayMiss` instead
of a silent new call.

## 9. Regenerating reports from artifacts

`rca eval-report --runs-dir data/eval/runs --eval-dir eval --out data/eval/RESULTS.md` is meant to rebuild the Markdown report from the run folders alone (not run here: there are none). Because there are no run folders yet it has nothing to report, and nothing should be quoted from it. The other generated
pages in this repository are rebuilt from committed data and are checked by tests: `uv run python tools/render_api_docs.py --check` (the API page) and
the variable table (`uv run python tools/check_env.py --table`, compared with the code by `tests/unit/test_check_env.py`). The documentation stream D3 owns the
tool that fills result blocks from run artifacts; a block with no artifact must say "pending", never a number.

## 10. Expected runtimes (measured, 4 cores, 22 Nov)

| Step | Time |
|---|---|
| `rca setup-model` | 8 s |
| `rca build-catalog` | 8.5 s |
| `rca backfill` (7 days) | 17 s |
| `rca build-corpus` (local encoder) | 29 s |
| corpus audit | not timed |
| `freeze --verify` | about 1 s |
| `rca.rag.evaluate` | 13 s |
| unit tests | 6 min 22 s (1,355 passed, while other jobs ran on the same cores) |
| whole suite | FULL_TIME_PLACEHOLDER |

## 11. What needs the live endpoints

| Needs | Why | Where it is described |
|---|---|---|
| `tools/smoke_endpoints.py` | the first and only real check of chat and embeddings | `docs/HANDOFF.md` |
| `tools/smoke_langfuse.py` | a trace on the dashboard | `docs/OBSERVABILITY.md` |
| Single-prompt baseline, the agent, the judge, follow-ups, refusals, injection and PII runs | they call Qwen3-8B (one request at a time, 8,192 tokens, 60 per minute) | `docs/review/EVAL_PLAN.md` section 4 |
| Building the corpus with hosted embeddings | optional; the local encoder gives the same vectors (parity cosine 1.0000 recorded in `ENDPOINT_CHECK.md`) | `docs/CONFIGURATION.md` |

Everything else on this page runs offline.

## 12. Troubleshooting

| Symptom | Fix |
|---|---|
| `freeze --verify` reports a mismatch | a file under `eval/` changed; `git checkout -- eval/` and verify again; never regenerate to "fix" it |
| Corpus version differs from the one above | the records or the corpus code changed since this page was written; compare with `git log -- corpus src/rca/corpus` |
| `rca eval-run`: "system ... is not built yet" | expected today (section 7) |
| Held-out run refused | a guard did its job: read the message (tag missing, hash different, lock present, no confirmation) |
| Other install, TLS and port errors | `docs/INSTALLATION.md`, section 11 |
