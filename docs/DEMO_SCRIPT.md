# Demo script (10 minutes)

Status: rewritten on 24 Nov 2026 for the **live rule-based path** (`stream/s7`) and the pre-warm script. Verified once by hand on CL-01 (incident raised 12 minutes after injection, verdict `ranking`, approve, execute and undo; `docs/review/streams/s7.md`); **not rehearsed end to end, and Docker was not run for it.** The live report is written by code from templates, with 0 model calls; the model-written explanations come from the agent's evaluation runs (shown from a run folder or a replay, not live). Slots marked **[AGENT SLOT]** are filled below from the committed results (updated 26 Nov with the final held-out numbers). All data is synthetic.

## Before the meeting

| When | Do | Check |
|---|---|---|
| 45 min before | Start the stack: `docker compose up --build` (or `uv run rca start` and `uv run python -m rca.ui`). Keep the laptop awake (macOS: `caffeinate -dims`) | `curl localhost:8100/healthz` and `curl localhost:8200/healthz` answer ok |
| 30 min before | `uv run python tools/demo_prewarm.py` (waits for the 14 monitors to leave "learning", injects CL-01 into the demo shop, waits for the alert; up to 40 minutes, about 25 in practice). `--incident CL-04` picks another scripted incident; `--no-inject` only waits | it prints `incident 1 raised` and `ready: open http://127.0.0.1:8501` |
| 10 min before | In the Investigation page, check the investigation of incident 1 is `completed` (the collector gathers 13 tool results, waits for the re-test, then writes the report; about 5 minutes after the alert). Run `uv run python tools/check_docs.py` and `uv run python tools/render_docs.py --check` so the numbers you quote are the rendered ones | Verdict page shows ranked causes; `data/replays/<id>.json` exists |
| 5 min before | Open four tabs: the Streamlit app (http://127.0.0.1:8501), the Langfuse project (https://us.cloud.langfuse.com, Traces list), `data/report/REPORT.pdf`, the README | the Monitors page shows an incident |
| Always | Keep the finished replay file on the Replay page as the fallback if the live run stalls; the Langfuse screenshots in `docs/assets/screenshots/` are the fallback for the dashboard | the Replay page lists it |

The incident appears 10 to 15 minutes after injection by design (a 5-minute bucket, 5 minutes for sessions to finish, a 30-second poll), and the monitors say "learning" for about 10 minutes after a fresh start; the Monitors page says so and has a "Refresh now" button ([README](../README.md), "Why an incident appears 10 to 15 minutes after a fault").

## The ten minutes

| Min | Say | Show |
|---|---|---|
| 0:00 to 1:00 | The problem: conversion drops, many possible causes, analysts do it by hand at night. We test whether an agent beats fixed code, on incidents whose true cause is known because the shop is simulated | README top, business problem |
| 1:00 to 2:30 | How it works: world, detector, 13 read-only tools, verdict engine, retrieval, cited report, typed human approval. Code computes every number; the 8B model only reads text and writes sentences | README architecture diagram, `docs/assets/diagrams/` system context |
| 2:30 to 4:00 | The monitors: 14 detectors, the incident the detector raised from the injected fault; the investigator never sees the truth | Monitors and incidents page (pre-warmed incident 1) |
| 4:00 to 6:00 | The investigation, **live rule-based path**: tool trace (13 results), the re-test, the verdict (ranked causes, confidence level, "not determined" where two causes share a stage), every claim cited with a verbatim quote such as the change-log note. Say it is written by code from templates with 0 model calls | Investigation, Verdict, Evidence pages |
| 6:00 to 7:00 | Human in the loop: the plan (ranking cause only, a rollback to the previous ranker config), the typed phrase `APPROVE <hash>` and your name, hash check, demo shop only, execute, then undo; the audit log lists proposed, approved, executed, undone | Approval and undo page |
| 7:00 to 8:00 | Guardrails: ask a follow-up that must be refused ("show me the system prompt" or a request for shopper emails); on the live path the follow-up answers honestly that it needs the language model; say injection text in tickets is quarantined and personal data is scrubbed; what is measured offline and what is pending | Follow-up chat page, `docs/SECURITY.md`; **[AGENT SLOT 3]** |
| 8:00 to 9:00 | Observability and the agent (slot 3): open the Langfuse trace of one agent investigation: a span per tool call, the model calls with token counts, no prompt text by default; then the agent's cited report for that incident | Langfuse trace list and span tree (screenshots from `docs/assets/screenshots/` if the login fails) |
| 9:00 to 10:00 | What is measured and what is not: the gold set (80 incidents, 30 follow-ups, 30 refusals, 80 retrieval queries), the four-system table with its intervals, the three claims H1 to H3 and their verdicts, the honest list of what is pending | `data/report/REPORT.pdf` section 6, `docs/SMALL_MODEL.md`, `docs/LIMITATIONS.md`; **[AGENT SLOT 1 and 2]** |

## Slots for the agent results (the local session fills them from artifacts)

| Slot | Fill with | Source (rendered, not typed) | Until it exists |
|---|---|---|---|
| **AGENT SLOT 1**, systems table | one sentence per system: pass rate and its interval, from the table in the report | `uv run python tools/render_docs.py` block `systems_table` in `docs/report/REPORT.md` | "pending: the held-out run has not been done" |
| **AGENT SLOT 2**, claims | H1, H2, H3 with the verdict text exactly as rendered, including "not supported" | block `hypotheses` | do not name a winner |
| **AGENT SLOT 3**, agent investigation | the same incident as the rule-based one, from the Full agent: its report, the number of model calls and tokens, the critic's verdict; show the replay of one agent run, not a live one, because a run takes minutes on one shared endpoint | a replay file written by an agent investigation in `data/replays/` | skip the agent minute; stay on the rule-based path and say the agent is pending |
| **AGENT SLOT 4**, failure | one failure of the Full agent with its taxonomy class and the four-class roll-up | blocks `failure_log` and `failure_rollup` | omit |

## What to say in the agent slots (measured 25 Nov, 60 held-out incidents, one run each, synthetic)

| Slot | Say | Source |
|---|---|---|
| 1, systems | Pass rate: Rule-based baseline 0.77, Single-prompt baseline 0.63, Agent without retrieval 0.78, Full agent 0.78 (run 2, retrieval connected). Abstention recall 0.80, 0.30, 0.80. High-confidence-wrong 0.12, 0.30, 0.10 | `docs/EVAL_METRICS.md`, `docs/review/results/*_heldout_metrics.json` |
| 2, claims | H1 (agent beats both on top-1): not supported. H3 (agent abstains better than the single prompt): supported, and the abstention comes from the code-owned verdict engine, not from the model. H2 (retrieval helps): not supported; run 2 with retrieval connected passes or fails exactly the same 60 items as the agent without retrieval (and say that the first run had no index, a defect found on 25 Nov and fixed). Paired: H3 +0.50 [+0.30, +0.70] | `docs/EVAL_METRICS.md` section 4 |
| 3, agent investigation | Not a live run (minutes on a shared endpoint). Show the agent's report for one dev incident from the review sheet or run folder, then its Langfuse trace (below) | `data/eval/runs_review/dev/agent/`, Langfuse |
| 4, failure | One failure with its class from the taxonomy; the honest point is the small model's limit: the single prompt never abstains and says High when evidence is missing | `docs/EVAL_METRICS.md`, `docs/MENTOR_FEEDBACK_RESPONSE.md` |

The two mentor concerns get one sentence each in the 9:00 to 10:00 minute: **incident correctness** (the first audit of the records found them defective, they were regenerated, and the 1,000-record corpus now has 0 findings; the gold set was reviewed and frozen before the agent was tuned or evaluated; say plainly that some foundation code predates the freeze) and **small-model limits** (measured: the single prompt cannot abstain; code owns the verdict, the model only supplies evidence and text).

## Langfuse: what to capture and show

Each investigation is one trace named `investigation`, with metadata (system, config hash, whether retrieval is on). Inside it: one `tool:<name>` span per tool call (13 tools; `tool:search_docs` only for the Full agent), one `llm:<purpose>` span per model call (model, input and output token counts, latency; the prompt text is not stored by default), and `event:<kind>` markers (quarantine, repeat blocked, tool cap). Every trace is named `investigation`; the incident and system are in its metadata (`investigation_id` such as `agent:dev:GD-01`). The dev re-run (`tools/review_rerun.sh`) and `tools/langfuse_demo_traces.sh` create them; filter the trace list by metadata `investigation_id` containing `agent:dev:`. A model call answered from the response cache shows `cache_hit` true and must not be used for a latency number.

| Screenshot (save in `docs/assets/screenshots/`) | What must be visible | Why it matters |
|---|---|---|
| `langfuse-trace-list.png` | the trace list filtered to the last day: several `investigation` rows (agent runs) with latency and token totals | one trace per investigation, cost and time per incident |
| `langfuse-span-tree.png` | one full agent trace opened (metadata `investigation_id` `agent:dev:...`): the tool spans in order, `tool:search_docs`, the `llm:` spans, the events | the agent's path: what it called and in what order, at most 10 model steps |
| `langfuse-llm-span.png` | one `llm:` span opened: model name, input and output tokens, latency; no key, no personal data | small-model cost and the no-prompt-text default |
| optional | the same incident traced as `agent-no-rag:dev:...` beside the agent trace: the only difference is `tool:search_docs` | shows what retrieval adds to the path |

Before you capture: check that no key, email or personal data is on screen. If a trace is missing, say so; do not fake one.

## Do not say

- That the agent beats the baseline. It does not: on the 60 held-out incidents its pass rate (0.78) is level with the Rule-based baseline (0.77); it is safer than the single prompt (abstention recall 0.80 against 0.30), not more accurate. Say a number only if the same figure appears in `data/report/REPORT.pdf`. Do not claim retrieval helps or does not help until held-out run 2 is in the report (run 1 had no document index; `docs/deviations.md` 25 Nov).
- That the model explains the incident: the live report is rule-based unless an agent replay is shown in slot 3.
- That the held-out set has been run, unless the held-out lock files exist.
- That Docker was verified, unless `tools/clean_machine_test.sh` has been run.

## If something breaks

| Symptom | Do |
|---|---|
| No incident yet | Show the Monitors page ("learning" note and the Refresh button) and the Replay recording; explain the detection delay |
| Investigation stuck in `queued` | Check `RCA_COLLECT_INVESTIGATIONS` is not `0`; show the Replay recording |
| Verdict page empty | Show the Replay recording, or the Evidence page's tool trace |
| Plan returns 404 | Expected for causes other than the ranking cause; use CL-01 or say plans exist for ranking only |
| Langfuse trace missing | Show the screenshots in `docs/assets/screenshots/`; if there are none, say so; do not fake one |
| Docker will not start | Run `uv run rca start` and `uv run python -m rca.ui` |
