# Offline ranking replay (no new incident)

This experiment **does not create or restart incidents** and does not write `investigator.db`. It uses saved tool outputs, saved code-owned signal labels and a confirmed final-data re-test from an existing investigation. It exercises the current **ranking stage**, not the complete autonomous investigator, RAG retrieval, tool selection, or report generation. Records that stopped before the re-test/labels (for example INV-10) cannot be used; choose an investigation with saved evidence and `retest_result.status=confirmed`. These are historical snapshots, not fresh measurements.

From the repository root, while on VPN (database accessible):

```sh
uv run python tools/replay_model.py prepare INV-11
```

The private snapshot contains the **exact model system prompt and ranking packet**, including summaries and numbers of saved tool results and signal labels. It contains **no sealed truth**. Inspect it before sending it to any model, and don't share it publicly. By default `data/` is gitignored and snapshot files are created with permissions `0600`. You can copy this private snapshot to an authorized machine with model access, along with your own explicitly authorized sealed-truth DB for *local scoring only*. Do not send truth to the model.

**Verify the mapping between investigation and ground-truth ID** with the operator/offline scoring records first. Numeric investigation IDs are *not* truth IDs. For this local dataset, INV-11's 2026-11-23 18:50 UTC trigger falls within `TRUTH-0006` (2026-11-22 17:13–2026-11-24 12:37 UTC). Then, off VPN, with locally configured model credentials (`uv run rca configure-model`; never put secrets on the CLI):

```sh
uv run python tools/replay_model.py run data/replays/INV-11-snapshot-2.json --truth-id TRUTH-0006
```

Use the snapshot path printed by your `prepare` command (the suffix may differ). This timestamp match identifies the active injected incident for scoring; it **does not** establish that any LLM conclusion is correct.

The ignored private result file `data/replays/INV-11-TRUTH-0006-result.json` contains raw model answers, validation errors, predicted cause taxonomy IDs and a top-1/exact-set comparison against the chosen truth. **A valid ranking is not a validated diagnosis.** Abstention is recorded explicitly; an invalid response or failed model request remains unscored. Preparing again automatically creates `INV-11-snapshot-2.json`, then `-3.json`, and so on, without changing earlier snapshots. The path printed by `prepare` is the one to pass to `run`. An explicit `--out` still refuses to overwrite; results also refuse to overwrite, so use a new `--out` for another model trial. It makes at most two ranking attempts, with code-owned validation feedback on the second; it never requests new tools. It does not log or send the API key as part of the snapshot.

If the model is inaccessible on VPN, only run `prepare` there. Run `run` off VPN where you are authorized to use the model and handle the shop's synthetic data. If model access is absent, no response or comparison is fabricated.
