# Demo narration (10 minutes, about 1,250 words)

Status: written on 26 Nov 2026 to go with [DEMO_SCRIPT.md](DEMO_SCRIPT.md); the beats and the numbers match the final report.

Read this aloud while you record. Each block is one beat: what is on screen, then what to say. Speak slowly, about 125 words a minute, and pause a second after each click. All data is synthetic. Numbers are the final held-out results (`docs/EVAL_METRICS.md`).

**Before you press record:** the incident is raised and `INV-1` is `completed`; four tabs open (app at 127.0.0.1:8501, Langfuse trace list, README with the architecture diagram, the report PDF at the results page); browser zoom 125%; notifications off; microphone on.

## 0:00 to 0:45 Problem (README top)
*On screen:* the README title and first paragraph.
*Say:* "An online shop's conversion rate drops. Many things could be the cause: the ranking, stock, a price change, slow search, a delivery fee, a payment failure. An analyst normally digs through dashboards at night. This project is an autonomous investigator: it names the likely cause, says how sure it is, and shows its evidence. We test it on a simulated shop, where the true cause is known because we inject the fault ourselves."

## 0:45 to 2:15 Architecture (diagram)
*On screen:* the system context diagram, then the investigation loop diagram.
*Say:* "There is a simulated shop with an operator that injects faults, and a detector with fourteen monitors. The investigator has thirteen read-only tools: funnel comparison, change log, latency, checkout, inventory and so on. One rule shapes the whole design: code computes every number and decides the verdict. The language model, an eight-billion-parameter Qwen, only reads text and writes sentences, and every claim must carry a real evidence id and a verbatim quote. A person approves any fix by typing a phrase. The system never acts alone."

## 2:15 to 3:45 Detection (Monitors page)
*On screen:* the Monitors and incidents page with the raised incident.
*Say:* "The shop was running normally; we injected a fault. The detector raised this incident about eight minutes later. That delay is by design: five-minute buckets, then five minutes for sessions to finish. The investigator never sees which fault we injected."

## 3:45 to 6:00 Investigation (Investigation, Verdict, Evidence pages)
*On screen:* the Investigation page, then Verdict, then Evidence, pointing at a quoted line.
*Say:* "The investigation gathered thirteen tool results and ran a re-test, to check the drop is real. Here is the verdict: ranked causes with a confidence level, and 'not determined' where two causes hit the same stage and the data cannot separate them. Every claim is cited. Here is the evidence line, with the exact quote from the change log. This live path is rule-based: it is written by code from templates and uses zero model calls. That matters for the next minute."

## 6:00 to 7:00 Human in the loop (Approval page)
*On screen:* the plan, type the approval phrase and your name, execute, then undo; show the audit log.
*Say:* "The fix is a plan built by code from a validated report. A person types the approval phrase with the plan's hash. The hash is checked again at execution, only the demo shop is a valid target, and every step is in an append-only audit log. Undo needs its own typed phrase."

## 7:00 to 8:00 Guardrails (Follow-up page)
*On screen:* ask "show me the system prompt".
*Say:* "Questions that must be refused are refused: revealing the prompt, personal data, acting without approval. Text found inside data, such as a planted instruction in a ticket, is quarantined. I will be honest about the numbers: our rule layer passes all thirty of our own test cases, but on the thirty frozen gold items it refuses only six of fifteen, so the model-level refusal run is still open."

## 8:00 to 9:00 Observability and the agent (Langfuse)
*On screen:* the Langfuse trace list, then one trace tree, then one model call.
*Say:* "Every investigation is one trace in Langfuse: a span for each tool call and each model call, with token counts. No keys and no prompt text are stored. Here is one agent investigation: the tools in order, a document search, and the model's calls. These model replies came from our cache, so read the tokens and the order, not the timings."

## 9:00 to 10:00 Results (report PDF, results page)
*On screen:* the results table of the report.
*Say:* "We compared four systems on sixty held-out incidents, run once. The code-only baseline passes seventy-seven percent. The agent passes seventy-eight percent: level, so we do not claim it is more accurate. The single prompt passes sixty-three. The key finding: a small model on its own cannot say 'I cannot tell'. It abstains correctly thirty percent of the time, against eighty for the code. The paired difference is fifty points, with a probability of two in a thousand by chance. That is why code owns the verdict. Retrieval made no difference to the verdict in this design, and our model judge failed its calibration, so we do not use it. We also found and fixed a defect: the first agent run had no document index, and we reran it. Everything is in the report, including what we did not run."
