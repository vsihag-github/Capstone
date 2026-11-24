# Stream summary: scoring policy

Status: built and unit-tested on 24 Nov 2026 on branch `stream/scoring-policy` (from `feature/upgrad-endpoints` at 1d5c0ef). No model or endpoint
was called, nothing under `eval/` was read by a person or changed (root hash `b942c929...` still verifies), no prompt or agent code was written.

## What changed

| File | What |
|---|---|
| `spec/scoring_policy.toml` | **New.** Every scoring decision of `docs/review/GOLD_REVIEW_LOG.md` (sections 2-4) as a named switch, recommended value as default |
| `src/rca/harness/policy.py` | **New.** Strict loader (unknown keys refused), `file_sha256`, `check_against_config` |
| `src/rca/harness/score.py`, `metrics.py` | Rules 1-5 on incidents. Each scored row carries `passed_before_policy`, `pass_route`, the artifact fields, share tolerance and spread, `dominant_cause_correct`, `abstained_correctly`. `metrics.json` gains a `policy` block: pass rate and high-confidence-wrong before and after, the text-supported rates side by side, the change-log-only row, share error beside spread per item, the dominant-cause exclusion count |
| `src/rca/harness/score_text.py` | **New.** Follow-ups (rule 6, exclusions counted) and refusals (rule 7, fixed scripted context checked) from a classified stance |
| `src/rca/harness/score_guard.py` | **New.** Guardrail scans and normalisation, PD-02 rule, one probe per paired run (rule 8) |
| `src/rca/harness/retrieval_policy.py`, `gold.py`, `rag/eval_v2.py`, `rag/ablation.py` | Rule 9 and the retrieval exclusions: stage-level structured form, look-alike chance, query anchor split, the ablation refuses held-out anchors |
| `src/rca/harness/guards.py`, `run.py`, `tools/make_baseline_config.py` | Policy sha256 in every frozen config; held-out refused on a different policy; metrics written with the policy |
| `docs/review/configs/rules-frozen-v1.json` | Re-written with `scoring_policy_sha256` (no tag existed) |
| docs | `EVALUATION_DATASET.md` "Scoring decisions", `EVAL_METRICS.md`, `LIMITATIONS.md` L34-L36, `TRACEABILITY.md`, `DESIGN_DECISIONS.md` A4 wording, `deviations.md` 24 Nov (late) |

## Tests

`tests/unit/test_scoring_policy.py` and `tests/unit/test_scoring_policy_text.py` (made-up fixtures only): exclusions counted and reported for every
excluded kind; each pass rule both ways (change-log-only and other evidence-missing items, text-supported, shares and same-stage, abstained correctly,
show-evidence includes and equals, FU-16/17, FU-25, FU-28, FU-29/30, premise corrections on BN, explicit declines, fixed context, PD-02, scans for
tickets, phones, cards, addresses, e-mails, retrieval exclusions, look-alike chance, tuning refusal); every switch flipped at least once; the policy hash
changes both a baseline's and an agent's config hash; a held-out run refuses a changed or missing policy hash. Existing tests that assumed the artifact
was required now use the strict switch. Gates run: ruff, `rca spec-check`, corpus audit, `freeze --verify`, `tools/check_docs.py`,
`tools/render_docs.py --check`, the harness unit tests and `tests/meta`.

## Not verified

- **Rule 3 is contested.** The default follows the frozen `pass_rule` and the 23 Nov deviation; a person must confirm before the tags. The before/after
  on the Rule-based baseline (0.55 to 0.70 on dev) was computed from the committed scored rows, not by re-running the baseline.
- The dev run in `docs/review/s6/` was **not** re-scored (that needs the sealed truth); its `metrics.json` has no `policy` block until the next run.
- The scorers for follow-ups, refusals and guardrails take a classified stance and the validator's verdict; nothing classifies a real reply yet.
  The stance list and the TK scan words are our definitions.
- The retrieval report's stage-level and look-alike blocks are built but were not run on the frozen queries (no corpus index here).
- No held-out item, truth row or relevance rule was read; whether GH-54/56/58/60 worlds really show the change through `config_diff` rests on the
  review's code reading.
