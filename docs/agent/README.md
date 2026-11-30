# Investigator

How an investigation runs, in code order. `docs/TECHNICAL_REPORT.md` has the design and the reasons for it.

1. `queue.watch_queue` copies waiting detector incidents into durable queue rows and runs one investigation at a time on a worker thread.
   After a restart, interrupted work resumes from saved evidence.
2. `checklist` reads the runbooks and runs up to 10 read-only tools with arguments built by code, skipping repeated calls.
3. `labels.label_signal` turns each stored tool result into supports, contradicts, neutral or unavailable, using `spec/thresholds.toml`.
   It never orders causes, and missing data stays unavailable rather than becoming zero.
4. `retest` checks the primary monitor again on up to two new final buckets. Only a confirmed re-test goes on to the model.
5. `model_ranker` sends the labelled evidence to the model for an order. `repair_citations` and `drop_uncited_candidates` fix or remove
   unsupported candidates, and `ranking.validate_ranking` accepts or rejects the result. One revision is allowed, then human review.
6. A validated ranking triggers a retrieval search for past incidents. The report is built by code, with `outcome=inconclusive` and
   `validated=false`. Retrieved snippets are hints and never become evidence.
7. `store` keeps checkpoints, an append-only event log and the evidence in `data/investigator.db`.

`followups` is a standalone core for questions after a report. It is not wired into the viewer.

## Running it without waiting

- `uv run python tools/fast_workflow.py --rag` runs the whole path offline on synthetic data with a scripted ranking, and prints a
  snapshot file to open. Without `--rag` the incident has no cause evidence and ends in human review, as it should.
- `uv run python tools/fast_alarm.py` replays a simulated step fault through the real detector and prints the first alarm.
- `docs/agent/offline-model-replay.md` replays a saved investigation against a model.
- Tests: `tests/integration/test_fast_workflow.py`, `tests/integration/test_fast_alarm.py`.

## Model settings

`uv run rca configure-model` saves the key without echo to `data/model-settings.json` (ignored by git, mode 600); environment variables
take priority. `uv run rca configure-model --check` tests the connection. Never paste a key into a review note.
