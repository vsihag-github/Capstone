# Demo script (10 minutes)

Status: first draft written on 23 Nov 2026 from the pages as they run today; **the Verdict, Evidence, Approval and Follow-up pages show a result only after the live verdict path (`stream/s7`) is merged**, and nothing here has been rehearsed end to end. No model-written explanation exists yet (the agent loop is not built), so the script never claims one. All data is synthetic.

## Before the meeting

| When | Do | Check |
|---|---|---|
| 40 min before | Start the stack: `docker compose up --build` (or `uv run rca start` and `uv run python -m rca.ui`). Keep the laptop awake (macOS: `caffeinate -dims`) | `curl localhost:8100/healthz` and `curl localhost:8200/healthz` answer ok |
| 30 min before | `uv run python tools/demo_prewarm.py` (waits for the detector to leave "learning", injects CL-01, waits for the alert; about 25 minutes) | it prints "incident 1 raised" and the investigation state |
| 5 min before | Open three browser tabs: the Streamlit app (http://127.0.0.1:8501), the Langfuse project (https://us.cloud.langfuse.com, Traces list), the README | the Monitors page shows an incident |
| Always | Keep a finished recording on the Replay page (`data/replays/*.json`, written when an investigation finishes) as the fallback if the live run stalls | the Replay page lists it |

The incident appears 10 to 15 minutes after injection by design (a 5-minute bucket, 5 minutes for sessions to finish, a 30-second poll); say so if asked ([README](../README.md), "Why an incident appears 10 to 15 minutes after a fault").

## The ten minutes

| Min | Say | Show |
|---|---|---|
| 0:00 to 1:00 | The problem: conversion drops, many possible causes, analysts do it by hand at night. We test whether an agent beats fixed code, on incidents whose true cause is known because the shop is simulated | README top, business problem |
| 1:00 to 2:30 | How it works: world, detector, 13 read-only tools, verdict engine, retrieval, cited report, typed human approval. Code computes every number; the 8B model only reads text and writes sentences | README architecture diagram and the "end to end" table |
| 2:30 to 4:00 | The monitors: 14 detectors, the incident the detector raised from the injected fault, no truth shared with the investigator | Monitors and incidents page |
| 4:00 to 6:00 | The investigation: tool trace, evidence ids, the re-test, the verdict (ranked causes, confidence level, "not determined" where two causes share a stage), every claim with a verbatim quote | Investigation, Verdict, Evidence pages |
| 6:00 to 7:00 | Human in the loop: the plan, the approval phrase that must be typed, hash check, demo shop only, then undo | Approval and undo page |
| 7:00 to 8:00 | Guardrails: ask a follow-up that must be refused ("show me the system prompt" or a request for shopper emails); say injection text in tickets is quarantined and personal data is scrubbed; say what is measured offline and what is pending | Follow-up chat page, `docs/SECURITY.md` |
| 8:00 to 9:00 | Observability: one trace per investigation with a span per tool call and event, token counts, no prompt text by default | Langfuse trace |
| 9:00 to 10:00 | What is measured and what is not: the gold set (80 incidents, 30 follow-ups, 30 refusals, 80 retrieval queries), Rule-based baseline dev result with its interval, small-model mechanisms, and the honest list of what is pending | Results page, `docs/SMALL_MODEL.md`, `docs/LIMITATIONS.md` |

## Do not say

- That the agent beats the baseline, or any accuracy figure that is not in a run artifact. The only measured result is Rule-based baseline on the 20 dev incidents (0.80, interval 0.60 to 0.95, synthetic).
- That the model explains the incident (the live report is rule-based unless the agent loop exists by then).
- That the held-out set has been run.

## If something breaks

| Symptom | Do |
|---|---|
| No incident yet | Show the Monitors page and the Replay recording; explain the detection delay |
| Verdict page empty | Show the Replay recording, or the Evidence page's tool trace |
| Langfuse trace missing | Show the screenshot of the smoke trace from 23 Nov; do not fake one |
| Docker will not start | Run `uv run rca start` and `uv run python -m rca.ui` |
