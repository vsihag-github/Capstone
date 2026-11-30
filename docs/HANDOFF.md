# Handover

Written on 29 Nov 2026 for whoever takes this over. The extension runs to 2 Dec 2026. Read this first, then `README.md`.

## Where things stand

The branch `evals_langfuse_submission` (pull request #2 into `main`) adds tracing, Docker, a Streamlit viewer and the evaluation to the
investigator that was originally submitted. The investigator itself was changed only where a bug or a Track B limit required it; every
change is in `docs/CHANGES.md` with its reason.

The held-out run is done and can't be repeated (the guard keeps a lock, and the lock and log are in `docs/review/runs/`). The
investigator passed 26 of 60 incidents (0.43) and the rule-based baseline 44 of 60 (0.73), so the baseline did better. The three
evaluation layers are measured, and `docs/EVALUATION_REPORT.md` has all the numbers. The two PDFs at the repository root are built from
`docs/EVALUATION_REPORT.md` and `docs/TECHNICAL_REPORT.md`.

## What is still open

In rough order of importance.

1. Someone other than the author should run Docker from a fresh clone on their own machine. The author did it once on a Mac and all
   three services came up healthy; nobody else has. `docs/VALIDATION_HANDOFF.md` has the steps, what to expect and a form to report back.
2. Confirm the failure labels. 34 of the 60 held-out incidents failed, and a program pre-labelled each one (28 wrong ranking, 6 it could
   not classify). A person should check them, then change the two sentences that still say "pending" (section 7 of the evaluation
   report, section 11 of the technical report) and rebuild the PDFs. The review sheet is made by `tools/taxonomy_review_sheet.py`, but it
   needs the run folder `data/eval/runs_b/heldout/submitted/heldout-run-1`. That folder is git-ignored on purpose (it holds item-level
   data) and exists only on the machine that ran the evaluation. Ask the author to keep it and back it up.
3. The demo video has not been checked for out-of-date content. Look for the old 12-call limit, any claim of "no evaluation" or "no
   held-out result", Langfuse described as not deployed, and any scores. If it quotes nothing, leave it. If it does, a two-minute
   addendum on the results and tracing is enough (script at the end of this note).
4. The short link `beyondtokens.s.gy/langfuse-tracing` should point at one of the public traces listed in `docs/OBSERVABILITY.md`. Those
   five traces show tool calls, model calls and token counts but not prompt text, which is off by default (`RCA_TRACE_CONTENT=1` turns
   it on; it needs a fresh run on the practice incidents, which can be repeated).
5. Keys: the independent review said a key had been pasted into a note in `docs/deviations.md`. A scan on 30 Nov of all 225 commits and every
   current file found no real credential: the only matches are three test files with obviously fake values, and no `.env`, model-settings
   or certificate file was ever committed. The review's claim could not be reproduced, probably because it misread the line that explains
   why `rca configure-model` exists. One precaution remains: the console's review notes are stored in the local `data/` folder (not in git),
   so if anyone ever pasted a real key into one, that key should be replaced (upGrad keys through upGrad's student support, Langfuse keys
   under the project's API key settings).
6. The licence: `LICENSE` is MIT with "Team Beyond Tokens" as the holder. The owner of the repository has to agree to that.
7. Merge the pull request once the Docker check above has passed.

## Things not to change

The held-out configuration is frozen (`docs/review/configs/submitted-frozen-v1.json`, tag `submitted-frozen-v1`). It pins the source tree,
so changing anything under `src/`, `spec/` or `corpus/` makes the numbers in the reports describe different code. (Today the branch's
`src/` hash differs from the frozen one for a harmless reason: the read-only viewer, `src/rca/ui/streamlit_app.py`, was fixed after the run.
Everything else under `src/` is identical; check with `git diff 6cfbfa7 HEAD --stat -- src`, which should list only that file.) If you must change
something, say in `docs/deviations.md` that it came after the evaluation, and do not edit the reports' numbers.

The scoring policy, the gold sets under `eval/` and `eval_b/`, and the sealed truth files stay as they are.

## Where the numbers come from

Every figure in the two reports is in a file under `docs/review/results/`:

| File | Holds |
|---|---|
| `submitted_eval_b_metrics.json` | the held-out run: pass rate, abstention, by family, calibration |
| `submitted_fresh_comparison.json` | the paired comparison with the rule-based baseline |
| `fresh_rules_metrics.json` | the baseline's own run on the same set (from the other implementation) |
| `submitted_reasoning_eval_b.json` | citation validity and ranking quality |
| `submitted_retrieval_eval.json` | the retrieval layer |
| `submitted_taxonomy_eval_b.json` | the failure pre-labels (counts only) |
| `submitted_dev_v3_metrics.json` | the last practice run (10 of 20) |

Results marked as inferred in the reports (the 17 rankings that needed unsupported candidates dropped) were read from the event log and
are not counted separately in a file.

## Known problems

- On a clean machine 7 unit and meta tests fail and 5 error out (a checklist end-time test, an operator test, two corpus-promotion tests, two timeline tests,
  the no-system-clock test, which flags `generate.py`, `llm.py` and `gateway.py`, and a fixture for the truth-boundary tests). They failed at the frozen
  commit too. The rest, 1,426 tests, pass. `ruff check src tests tools` reports 54 findings (51 are long lines), all in code that predates this branch; `src/` is frozen, so they stay. Plain `pytest` skips the 162 generated edge-case stubs; run them with `-m owed`.
- The remediation grounding code (`src/rca/remediation/grounding.py`, `queries.py`) is not called from the live path and was not evaluated. If
  it were, it would fail with the real client: two of its model purposes (`remediation_queries`, `rank_remediation`) are not registered in
  `src/rca/llm/client.py`, and it opens its own call budget on top of the investigation's. Treat remediation as a foundation only.
- The corpus has 473 documents; the brief's minimum is 500. The 50 hand-written records in the plan were never written.
- There is no refusal policy or personal-data handling. Five offline tests check the ranking gate against planted instructions
  (`tests/unit/test_injection_guardrails.py`), but with a scripted model; nobody has tested the real model against injection. A short
  script that plants the same instruction in about 20 practice incidents and counts how often the planted cause reaches a report would
  settle it.
- The comparison with the baseline uses that baseline's rows from the other implementation's simulator. Running the rule-based system on
  the practice set here and comparing would settle whether the two worlds match. It was not done.

## How to rebuild things

The Markdown sources of the two reports are in `docs/`, and the figures in `docs/assets/diagrams/`. To rebuild a PDF, edit the
Markdown and run `uv run python tools/render_report_pdf.py technical` (or `evaluation`). It needs only this repository and a browser:
Playwright is a dev dependency, so after `uv sync` run `uv run playwright install chromium` once, or set `RCA_CHROMIUM` to an installed
Chrome or Chromium. The script prints the page count and fails if the technical report is not exactly 12 pages. The PDFs are written to
the repository root, where the submission links to them.

To re-run the practice incidents (this does not touch the held-out set): `uv run --env-file .env python tools/eval_run.py --split dev --system submitted --fresh`.
The held-out run itself will refuse to start a second time.

To see how much the practice result moves from run to run on the same code (about 20 minutes, needs `.env`): `bash tools/repeat_dev_runs.sh`. It runs the
practice incidents three times into `data/eval/repeat/` and prints which incidents changed. Nobody has run it yet, so the reports make no claim about run-to-run spread.

## Who to ask

The author of the evaluation and the reports has the run data on one Mac and wrote the change log, so questions about why something
was done are usually answered in `docs/CHANGES.md` or `docs/deviations.md` first. The other team member worked on the original
investigator and its corpus.

## Script for a two-minute demo addendum

"Here is how we measured it. The test was 60 incidents the investigator had never seen. We froze the exact code and settings first, and
a guard allowed one run only. It passed 43 percent. A plain rule-based program with no model passed 73 percent on the same incidents,
so the rules did better. The gap is mostly abstention: when the right answer is 'inconclusive', the investigator said so 40 percent of
the time and the rule-based program 85 percent. The model keeps naming causes when the evidence is missing.

We also measured retrieval and reasoning on their own. Search finds a relevant past incident in its top three 92 percent of the time
when it is told the failing stage, but only at chance level with the query the investigator sends today. And only 15 percent of the
model's rankings cited correctly as written; the gate in our code repairs the rest, which is why code owns the verdict.

Every investigation is a trace in Langfuse, with each tool call and model call and its token count. Here is one. The whole system
starts with one Docker command."

Show, in order: Figure 2 of the technical report, Figure 3, a Langfuse trace, then `docker compose ps`.

