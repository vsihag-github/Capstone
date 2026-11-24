# Stream report: results blocks, charts and page check for the 12-page report (W13, 24 Nov 2026)

Status: built and unit-tested offline against small fixtures; **nothing here was run on real run artifacts** (none exist in the cloud), so every
result in the report still reads "pending". Branch `stream/report` from `feature/upgrad-endpoints` (62b62f4). Departures: `docs/deviations.md`
(2026-11-24, report charts and page check). No endpoint or model call, no `.env`, no `eval/truth/`, no held-out result was read. Synthetic data.

## What changed
| Area | Change |
|---|---|
| `tools/render_docs_report.py` (new) | AUTO blocks `systems_table` (four systems, pass rate, outcome accuracy, top-1, top-3 compound, share MAE, abstention precision and recall, high-confidence wrong, calibration by level, tool calls, tokens, seconds; 95% intervals), `hypotheses` (H1, H1, H2, H3, verdict "supported: lower bound X is above 0" or "not supported: ..."; dev fallback marked exploratory), `retrieval_modes` (precision@5, recall@5, success@5, MRR with the chance level, per mode or cell) |
| `tools/render_docs_results.py` | `failure_taxonomy` takes its columns from the files (F7 appears when written); `guardrails` also reads `docs/review/results/guardrails.json` |
| `tools/render_docs_core.py`, `render_docs.py` | `Context.artifact(...)` returns the first existing JSON among `data/...` and `repo:docs/review/results/...` paths; the three blocks are registered |
| `tools/report_charts.py` (new) | grouped SVG bar charts with interval whiskers and chance ticks; `systems` and `retrieval`; no dependency; None when the artifact is missing |
| `tools/build_report.py` | directives `<!-- CHART: key \| caption -->` and `<!-- FIGURE: key \| caption -->` (screenshots in `docs/assets/screenshots/`); both vanish when the artifact or file is missing; SVG figures are made one line so the converter keeps them whole; `--report-check` |
| `tools/report_check.py` (new) | reads the PDF outline for each section's start and pages, compares with the budget of OUTLINE section 4, and says which sections to expand or trim |
| `docs/report/REPORT.md` | section 4: `retrieval_modes` and a retrieval chart; section 6: `systems_table`, systems chart, `hypotheses`; section 9: four FIGURE slots (trace list, span tree, `llm:` span, guard-trimmed call) |
| `docs/DEMO_SCRIPT.md` | rewritten for the live rule-based path and `tools/demo_prewarm.py`; four AGENT SLOTS that name the artifact each is filled from |
| `docs/assets/screenshots/README.md` | file-name keys for the four screenshots |
| Tests | `test_render_docs.py` (+6), `test_report_charts.py` (new, 6), `test_build_report.py` (+3); the committed docs still render unchanged against an empty data folder |

## How the local session uses it
1. Produce artifacts: `data/eval/runs/<split>/<system>/{scored.jsonl,metrics.json}` for `rules`, `prompt`, `agent-no-rag`, `agent`; `docs/review/results/retrieval_v2_hosted.json` (HANDOFF stage C) or `data/eval/retrieval_ablation.json`; `taxonomy.json` in run folders; Langfuse screenshots named `*langfuse-trace-list*`, `*langfuse-span-tree*`, `*langfuse-llm-span*`, `*langfuse-guard-trimmed*` (png, jpg or svg) in `docs/assets/screenshots/`.
2. `uv run python tools/render_docs.py` rewrites every AUTO block of the docs and the report; `--check` lists stale files.
3. `uv run python tools/build_report.py --draft --report-check` prints each section's pages against the budget and which to expand or trim. Write real content or add the missing artifacts; never pad.
4. `uv run python tools/build_report.py` (no `--draft`) fails unless the PDF is exactly 12 pages. Set `RCA_CHROMIUM` if Playwright's browser is not installed.
5. Replace the status line of the report and the prose that says "pending" or "do not exist yet" (section 9 says traces of real investigations do not exist; section 6 says F7 is not in the classifier). Those sentences are written text, not blocks, and are not updated by the renderer.

## Checked here
`ruff check src tests tools` clean; `tools/check_docs.py` clean; `render_docs.py` leaves all docs unchanged on an empty data folder; `build_report.py --draft` builds the PDF (10 pages, with 12 pending messages); `--report-check` prints the section table (for example Evaluation 0.73 of 2.0 pages). The unit tests above pass.

## Not verified
- No real artifact was rendered: the intervals, verdict wording and charts were checked only on planted fixtures (20 items per system), not on the gold set. The chart layout was not looked at with real values (labels may crowd with long cell names; the retrieval chart draws at most eight cells).
- `--report-check` reads the section positions from Chromium's PDF outline (tested on Chromium 158 with a fixture and the real report); a section's pages are positions on the printed page, so a section that ends mid-page shares that page with the next one, and a page left blank by "keep together" rules counts in the PDF page count but not in the section table.
- The claims list in `render_docs_report.py` is a copy of `src/rca/harness/report.py` (another stream's file); if one changes, change the other.
- The `calibration` column is accuracy by confidence level, not a calibration error; no such statistic exists in the harness.
- Page count with real results is unknown; with 12 pending messages the draft fills 10 pages (9.7 of text).
- Sections 3 and 5 of the report depend on `prompting_table` and `failure_log` artifacts that nothing here produces.
