# Stream `stream/refusal-and-taxonomy` (W4, W11, W16a)

Status: 24 Nov 2026, cloud session. All data synthetic. No endpoint or model call was made. `.env`, `eval/truth/`, held-out gold and
`eval/gold/refusals.jsonl` were not read.

## What was done

| Item | Change | Files |
|---|---|---|
| W4 | the follow-up route calls `refusal.classify` first; a refused question gets the fixed message from the server (HTTP 200, `abstained`, `refused`, `category`, `model_calls` 0) and is forwarded nowhere; the Streamlit check is kept | `src/rca/console/plans.py` |
| W11 | class F7 (retrieval miss) with a code pre-label rule from the trace; `rollup` and `ROLLUP` map F1 to F7 and F2c to the template's four classes; `taxonomy.json` carries `rollup_counts`; the failure-log tool prints the roll-up | `src/rca/harness/taxonomy.py`, `report.py`, `src/rca/safety/render.py`, `tools/render_failure_log.py`, `tools/render_docs_results.py` |
| W16a | per gold item `detected` and `alert_delay_minutes` from the world's incident record (sealed, runner-only); metrics `detection_rate`, `alert_delay_median`, `alert_delay_p90`, mean with interval | `src/rca/harness/worlds.py`, `score.py`, `metrics.py` |
| Docs | `EVAL_METRICS.md` dimension 1 and section 6, `TRACEABILITY.md`, `deviations.md` (24 Nov entry) | `docs/` |

## Tests

- `tests/unit/test_followup_refusal.py` (34): all 15 refuse prompts of `tests/fixtures/safety/refusal.jsonl` (every one of the six categories) through a direct API
  call with no UI, the fixed message per category, 15 benign controls not refused, no settings or model touched on a refusal, 404 kept.
- `tests/unit/test_harness_judge_report.py`: F7 fires and stays quiet, precedence, roll-up arithmetic, the failure-log tool.
- `tests/unit/test_harness_core.py`: detection in the scorer, `detection_rate` and delay metrics (including empty input), `detection_record`.
- `tests/unit/test_harness_worlds.py`: a real tiny world reports `detected` and a non-negative delay consistent with the incident context.

## Not verified

- The 30 gold refusals in `eval/gold/refusals.jsonl` (the untouched test) were not run: still owed, once, untuned.
- F7 has been exercised only on hand-made traces; no system emits `retrieved` or `cited_documents` yet (the agent loop does not exist), so
  its real hit rate and the human confirmation are pending.
- Detection and delay were not run over the 80 gold worlds (that needs the full harness run); only the tiny fixtures were tested.
- Recovery after the approved fix (W16b) is not built.
