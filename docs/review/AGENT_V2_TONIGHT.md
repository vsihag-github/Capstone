# Agent v2: the run sheet for the Mac (26 Nov night and 27 Nov morning)

Follows `docs/review/AGENT_V2_PROTOCOL.md` exactly; read its sections 3-5 once. One request at a time, one terminal, the key only in
`.env`. Times assume about **20 s per incident** (the dev speed of 25 Nov) plus world building; the **worst case** is the held-out
speed of 25 Nov (about 172 s per incident). Synthetic data throughout.

## Before you start (no key, about 5 minutes)

```bash
git checkout feature/upgrad-endpoints && git pull --no-rebase origin feature/upgrad-endpoints && uv sync --group ui   # stream/agent-v2 is already merged here
uv run pytest tests/unit/test_agent_v2.py -q                    # 16 passed
ls data/corpus.db                                               # the document index must exist (else: uv run rca build-corpus --allow-incomplete)
uv run python -m rca.harness.fresh --verify --out eval_b        # root 6f96f300...; it prints the tag command:
git tag -a eval-b-frozen-v1 -m 'Second held-out set frozen (synthetic, fresh seed). Root hash 6f96f300d6a9a1d5094d1d8c5f20c0c89a4d32ec113a76b0f7f8797bbac4a34c. Not looked at before the v2 runs.'
```

## Order of work

| step | what | key? | typical | worst case |
|---|---|---|---|---|
| 1 | rules on the fresh set (code only; can run while you read) | no | 20-30 min CPU | same |
| 2 | v2 on dev, untuned | yes | 10 min | 60 min |
| 3 | at most 3 dev tuning iterations (protocol section 3) | yes | 30 min | 3 h (then skip, see stop rule) |
| 4 | freeze `dev-final-v2` and tag it | no | 5 min | 5 min |
| 5 | v2 on the fresh set, once | yes | 30-35 min | 3 h |
| 6 | optional: v1 on the fresh set, once | yes | 30-35 min | 3 h |
| 7 | comparisons, commit, push | no | 5 min | 5 min |

Typical key time: about **1 h 15 min** without step 6, **1 h 50 min** with it.

**1. Rules on the fresh set** (no key):

```bash
bash tools/agent_v2_fresh.sh "<your name>" rules
```

**2. v2 on dev, untuned** (key; 20 items):

```bash
uv run python tools/agent_config.py --write-v2 data/agent/agent_v2.json      # config_hash 1be8dda6...
RCA_AGENT_CONFIG=data/agent/agent_v2.json uv run --env-file .env rca eval-run --split dev --system agent-v2 --runs-dir data/eval/runs_v2
cat data/eval/runs_v2/dev/agent-v2/metrics.json | head -40
```

Write the row in `docs/review/results/agent_v2_tuning_report.md` (pass, outcome, top-1, top-3, abstention, high-confidence-wrong,
tokens, tool calls, failing ids, artifact citations). Check in `items.jsonl` that events `findings_multi` appear (the v2 text step ran).

**3. Tuning, at most 3 iterations** (key). Change only the keys the protocol allows in `data/agent/agent_v2.json` (`text_queries`,
`lenient_ids`, `text_candidates` 1-3, `labeler_snippets` 3-6, `critic_first`, `custom_query`, the text of `prompts_v2.labeler_multi`
and `prompts.planner`), one change per iteration, then:

```bash
uv run python tools/agent_config.py --check data/agent/agent_v2.json
RCA_AGENT_CONFIG=data/agent/agent_v2.json uv run --env-file .env rca eval-run --split dev --system agent-v2 --runs-dir data/eval/runs_v2 --fresh
```

Keep a change only if the dev pass rate rises (ties: fewer tokens); otherwise undo it. Record every iteration, kept or not. Honest
expectation: dev cannot show a gain (0 of the 4 dev failures are reachable, AGENT_DIAGNOSIS.md section 7); if nothing beats the
untuned run, freeze the untuned file. Do not spend more than 3 iterations whatever happens.

**4. Freeze** (no key):

```bash
uv run python tools/make_baseline_config.py --system agent-v2 --prompts-file data/agent/agent_v2.json   # writes docs/review/configs/dev-final-v2.json
git tag -a dev-final-v2 -m 'Config frozen (synthetic). config_hash: <the printed hash>'
# put the hash in AGENT_V2_PROTOCOL.md section 7, then:
git add docs/review/configs/dev-final-v2.json docs/review/AGENT_V2_PROTOCOL.md docs/review/results/agent_v2_tuning_report.md
git commit -m "Freeze dev-final-v2 (dev tuning table, config hash)" && git push origin feature/upgrad-endpoints
```

The tag must exist before step 5; the commit with the hash goes out before step 5 starts (it is the proof the config was frozen first).

**5. v2 on the fresh set, once** (key): `bash tools/agent_v2_fresh.sh "<your name>" agent-v2`

**6. Optional, v1 on the fresh set, once** (key): `bash tools/agent_v2_fresh.sh "<your name>" agent`

**7. Comparisons** (no key):

```bash
bash tools/agent_v2_fresh.sh "<your name>" compare
git add docs/review/results/agent_v2_fresh_comparisons.json docs/review/results/fresh_*_metrics.json
git commit -m "Fresh held-out set: rules, agent-v2 (and v1), pre-registered comparisons (aggregates only)" && git push origin feature/upgrad-endpoints
git push origin eval-b-frozen-v1 dev-final-v2
```

Report P1 first, whatever it says. Do not open `eval_b/truth/` or the per-item fresh rows before step 7 is committed.

## If something goes wrong

* **An item errors** (one bad reply, a timeout on one world): leave it. It stays errored and is scored as failed; never re-run one item.
* **The endpoint is slow** (the first 3 dev items take more than 60 s each on average): skip step 3, freeze the untuned v2 (step 4)
  and write a line in `docs/deviations.md` ("tuning skipped: endpoint at N s per item"). Skip step 6 too.
* **The endpoint is down or the run crashes before the first item is written:** the lock exists, so start a second run with
  `bash tools/agent_v2_fresh.sh "<your name>" <system> --rerun` and write the reason in `docs/deviations.md`.
  `paired_compare_b.py` uses the latest finished run and names it in its output.
* **The run dies part-way** (after some items): do not re-run on the strength of a partial result. If the endpoint was the cause,
  a `--rerun` is allowed once with the reason recorded; the partial run is kept and named in the report.
* **Never** re-run a held-out system because of its numbers, and never change the v2 file after the tag.

## Stop rule

* **Key-time budget: 3 hours in total** across tonight and tomorrow morning. Drop work in this order: tuning iterations (step 3), then
  the v1 fresh run (step 6). Step 5 is the one that must happen.
* **Hard stop:** do not start step 5 after **Fri 27 Nov 07:30** (it can take up to 3 h; submission is 12:00). If step 5 has not
  finished by **10:30**, stop it, record "v2 fresh run not completed (N of 60 items)" in `docs/deviations.md`, and report the
  diagnosis, the dev v2 numbers (labelled dev) and the rules' fresh numbers only. Do not quote a partial held-out pass rate as a result.

## What to expect (stated before the runs)

From the dev traces (AGENT_DIAGNOSIS.md section 7): v2 should change the fresh pass count by **0 to +2 items** (about +1), with a
risk of **-1 to -2** on abstention items; the citation count on text-supported items should rise. P1 needs about +9 items, so it will
most likely be **not supported**. That is a result; report it as one.
