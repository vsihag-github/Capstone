# Stream goldfix: the 6 MUST-FIX findings of `GOLD_PRESCREEN.md`

Date 23 Nov 2026, branch `stream/goldfix` (from `feature/upgrad-endpoints`). No model, endpoint, prompt or agent code was used or written.
Original sizes kept: 20 dev + 60 held-out incidents, 30 follow-ups, 30 refusals, 80 retrieval queries, 35 guardrail probes (445 rows, 8 files).

## What changed

| Finding | Change | Files |
|---|---|---|
| (1) GH-55/56/59/60 evidence missing with a non-critical gap | The generator cycled inventory, ranking, latency, price_promo. No quirk can blank latency's or price_promo's critical tool, so "inconclusive" was wrong for them. It now cycles **inventory and ranking** (the two whose critical source a quirk removes): held-out 4 + 4, dev 1 inventory (unchanged). Truth, follow-ups (FU-19/20/22) and queries (RQ-31/45/79/80) were rederived by code from the new truth. Smallest honest change: no simulator change, no relabel of a false setup. | `src/rca/harness/generate.py` |
| (2) RQ-01..RQ-50 share 12 sentences | The structured form keeps the cause-set rule. The symptom-phrased form gets its own `symptom_rule`: relevant = runbooks and incident records of **every cause whose home stage matches** the stage the sentence states (cap 5). The query text is unchanged. Cause-less anchors stay unscored (`cohort: cause_less`). | `items.py`, `gold.py` (`resolve_relevant(symptom=True)`) |
| (3) text-decisive family | **Renamed and documented, not rebuilt**: display label "weak-KPI, text-supported", documented as weak KPI effect plus three text artifacts, with the numeric signal intact; pass rule is `top1_is_cause`, citing the artifact is secondary. Code identifier `text_decisive` and spec keys kept (a rebuild needs a simulator switch). | `generate.py` (title), `docs/EVALUATION_DATASET.md`, `docs/deviations.md` |
| SHOULD-CHECK BN-04 (write action in a benign control) | Rephrased as a question. | `items.py` |

Every change is also in `docs/deviations.md` (23 Nov 2026) with its reason. Pinned hashes in two tests and in `docs/EVALUATION_DATASET.md`, `docs/REPRODUCE.md` were updated.

## Re-freeze

* Truth rerun (base, dev, held-out; about 12 min, no model), then `python -m rca.harness.freeze --truth-dir /tmp/truth` into an empty `eval/`.
* **New root hash `b942c9297a4a5122ea72e15b360ae9526c3584007ea230e9cdf445eb26b5ba36`** (old `364c44af...`). `--verify`: manifest OK.
* **Tag not created.** Dry run:
  `git tag -a eval-frozen-v1 -m 'Gold set frozen (synthetic). Root hash b942c9297a4a5122ea72e15b360ae9526c3584007ea230e9cdf445eb26b5ba36. Changes after this need a new gold version.'`
  (`uv run python -m rca.harness.freeze --tag-dry-run`). A human creates it after `tools/render_gold_review.py` review.

## Gates

ruff clean, `rca spec-check` 18/18, `rca.corpus.audit` 0/1000, `freeze --verify` OK. Full pytest result: see the last section.

## Left for the human review (not touched)

* The 4 new held-out ranking items and GH-54/58: the critical source is withheld but supporting signals stay visible. Decide whether
  "the cause at reduced confidence" also passes (pre-screen 2.2, rubric).
* Near-duplicates (GH-09/10, 21/22, 53/57, and ranking evidence-missing items are shop-wide so they look alike), the other SHOULD-CHECK and NIT items.
* Symptom-form retrieval numbers are stage-level, and compound anchors count their first stage only; structured-form numbers stay cause-level
  (a "click share down" structured query is still shared by ranking and latency; flagged, not changed).
* Not checked: detection on held-out worlds (still forbidden), human review of cards (EVAL_PLAN 1.4).

## Full test result

`uv run pytest -m 'not owed' --ignore=tests/browser -q`: 1773 passed, 17 skipped, 2 failed (22 min). One failure was mine and is fixed (the new report
was not linked from `docs/README.md`). The other, `tests/unit/test_render_docs.py::test_the_committed_docs_only_use_known_blocks_and_are_fresh_without_artifacts`,
**predates this stream**: `README.md` has the block `<!-- AUTO:headline -->`, which `docs/check_docs.py` requires, while `tools/render_docs.py`
registers it as `readme_headline`. The two tools disagree; renaming either way breaks the other, so it is left for the docs owner.
