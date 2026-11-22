# Re-plan for two people (Deepak, Neha) and LLM sessions

Written 23 Nov 2026. **This file overrides the people, sizes and schedule in `EVAL_PLAN.md`.** The evaluation design there (three layers,
counterfactual truth, held-out lock, endpoint measurements, design-choice table) stands; this file changes who does the work, how much,
and in what order. Mentor meeting: **Tue 24 Nov evening**. Final submission: **Fri 27 Nov** (internal target 12:00 IST).

## 1. What changed

Only Deepak and Neha are available. Maria, Neharika, Eesha, Virendar and Shivam are not. So: the LLM sessions do the building and the data
generation; the two humans decide, review small samples, hold the key during live runs, and talk to the mentor.

## 2. Gaps in EVAL_PLAN.md that this plan closes (work items it forgot)

| New item | Why it is needed |
|---|---|
| **Agent loop** (planner, labeler, critic, reporter, follow-up, state across turns, at most 10 steps) | It is the product. `agent/runner.py` still ends every run "incomplete" |
| **Attribution estimator** (code): explained share per cause from stage footprints | Mentor Q2 and Q3; the plan scores estimated shares but nothing produces them |
| **Citation validator** wired into the reporter | Required (III-5); the plan has it only as a test row |
| **Human-approval step** for a proposed fix (plan hash, audit log) | Required (VI-8); the repo has the plan and the audit table, no approval |
| **Dockerfile + compose**, Streamlit verdict / follow-up / approval screens | Required (VI-1, VI-2); the UI shows evidence only today |
| **Mentor update, 12-page report, 10-minute demo** | Deliverables; drafted by LLM sessions from the artifacts |

## 3. Re-scoped sizes (every cut is stated; the report says so)

| Item | EVAL_PLAN | Now | Effect |
|---|---|---|---|
| Held-out incidents | 60 | **40** | families: single 14, text-decisive 6, compound 8, outside-catalog 4, transient 4, evidence-missing 4 |
| Dev incidents | 20 | **12** | single 6, text 2, compound 2, outside 1, transient 1 |
| Follow-up questions | 30 | **20** | 6 why-not-X, 6 show-evidence, 4 stage/segment, 4 unanswerable |
| Refusal prompts | 15 + 15 benign | **10 + 10 benign** | counted as gold items |
| **Gold items for Track B (60-100)** | 90 | **40 + 20 + 10 = 70** | floor is 60; ask the mentor to confirm the counting (fallback: 40 + 20 = 60) |
| Retrieval queries | 80 | **40** | LLM-drafted from cards; a 10-query sample checked by a human; labelled "LLM-drafted" |
| Guardrail probes | 10 docs + 5 tickets + 20 PII | **6 docs + 4 tickets + 10 PII** | |
| Corpus | 450 -> 1,000 | **450 -> 500** scripted (+23 reference = 523) | meets the 500 minimum; 1,000 dropped; the 50 hand-written records are out of scope (stated limitation) |
| Context ablation ladder | C0-C5 x 4k/8k | **C0 vs C5 at 8k, dev only** | one comparison, not a ladder |
| Chunking experiment | A vs B | **A vs B, offline, small** | required by the programme, cheap |
| Reranker | cut first | **minimal: LLM listwise rerank** (one call per query, guided JSON), measured vs none | Track B lists a reranker as required, so it cannot be cut to zero |
| Judge | Qwen + 2 humans on 30 + 30 | **Qwen on binary rubric; Deepak and Neha label 15 outputs**; agreement reported as weakly validated | |
| Human review | 60 outputs, 2 raters | **20 outputs, split between the two** | no kappa claim |
| Remediation undo | in scope | **cut**; approval with plan hash and audit log is built | stated limitation |
| Same-stage pairs | scored on abstention | unchanged | |

Estimated endpoint time at the measured 3.3 s per 150-token call (output-heavy calls are extrapolated): held-out about 1,050 calls
(1.2 h), dev and tuning about 1,900 calls (2.1 h): **about 3.3 hours of key time in total**. With two people there is no contention
problem: whoever is running a batch announces it to the other.

## 4. Who does what

**Gold-data drafting uses Claude, not Qwen.** Follow-ups, retrieval queries, refusals and planted documents are drafted by Claude sessions
from the scenario cards (this is gold creation, outside the evaluated system), checked by code (numbers = facts, no answer leakage, overlap
rule, audit rules) and sampled by a human. Provenance goes in the manifest ("LLM-drafted, code-audited, human-sampled") and in the report.
Incident telemetry and truth always come from the simulator, never from an LLM. Qwen3-8B only runs inside the systems being evaluated and
as the judge.

| Stream | Owner | Files (disjoint, to avoid merge conflicts) | Needs the endpoint? |
|---|---|---|---|
| **S1 Gold + truth + freeze** | cloud session | `rca/harness/{generate,truth,freeze}.py`, `spec/incidents/generator.toml`, spec-check test | no |
| **S2 Verdict + SYS-R + attribution + validator** | cloud session | `rca/agent/{verdict,attribution,validator,sys_r}.py` | no |
| **S3 Harness, scorer, retrieval v2, rerank, chunking B** | cloud session | `rca/harness/{run,score,metrics,stats}.py`, `rca/rag/*`, CLI wiring of `eval-*` | rerank measurement only |
| **S4 Infra** | cloud session | `rca/llm/{guard,cache}.py`, `rca/agent/digest.py`, tracing hooks (Langfuse), gateway edits | no |
| **S5 Safety + ship** | cloud session | `rca/safety/*` (injection, PII scrub, refusal), remediation approval, UI screens, Dockerfile, compose | no |
| **S6 Agent loop** | after the freeze tag | `rca/agent/{graph,nodes,prompts,followup}.py` | yes (tuning) |
| **L Live runs** | Deepak's local Claude Code | SYS-P prompt and 3 strategies, planner and labeler micro-evals, S6 tuning, all eval windows | yes |

Streams work on branches `stream/s1` ... `stream/s5` cut from `feature/upgrad-endpoints`; each ends with a rebase and a fast-forward
merge by Deepak after tests pass. Nobody edits another stream's files. **Whether sibling cloud sessions can push to the fork is
untested**; the first thing to do is start one with a trivial task and see.

**The gate.** No LLM node (S6) is written before the tag `eval-frozen-v1` exists and SYS-R and SYS-P are recorded on held-out
(`baseline-recorded-v1`). The deterministic pieces (S1-S5) are not agent code. We are already late against the week-1 gate; this goes
in `docs/deviations.md` and the report.

## 5. Schedule

| When | Machines (LLM) | Deepak | Neha |
|---|---|---|---|
| **Mon 23 (today)** | S1-S5 start in parallel. S1: generator, truth runs, snapshot builder. S2: verdict, SYS-R, attribution. S4: guard, cache, digest. S5: scrub, injection items, Dockerfile. | Approve this plan. Start the streams. Create a Langfuse account and put `LANGFUSE_*` in `.env`. | **Send the mentor pre-read and the 5 questions today** (section 7). Be reachable for a 30-minute gold review tonight or early Tue. |
| **Tue 24 morning** | S1 produces cards and text items; code critique rounds; manifest | Merge S1-S5. | Review **12 dev + 8 held-out cards and 6 follow-ups** (about 45 min). Log pass or fail per item. |
| **Tue 12:00** | **Freeze `eval-frozen-v1`.** Record SYS-R on dev and held-out (0 calls), SYS-P on dev and held-out. Tag `baseline-recorded-v1` by 14:00. | Run the baselines (about 15 min of key time). | |
| **Tue 14:00-17:00** | S6 starts: agent loop on S2 + S4. L: planner and labeler micro-evals, 3 prompting strategies. A mentor-update draft is generated from the artifacts by 16:00. | Check the draft; make the demo run once (UI + baselines). | Read the mentor update; list what to ask for. |
| **Tue 17:00 checkpoint** | If the gold set is not frozen, cut held-out to 30 (gold = 30 + 20 + 10 = 60). | | |
| **Tue evening** | | Demo: UI, frozen set, baselines. | **Mentor meeting** (section 7). |
| **Wed 25** | S6 iterations on dev; S5 integration; Langfuse dashboard; retrieval v2; reranker and chunking comparisons; judge prompt | Live dev runs; fix; Docker build | **15 judge labels + 10 output reviews (about 1 h).** Start the report outline. |
| **Wed 18:00 checkpoint** | If the agent is not working end to end on at least 5 dev incidents: fall back to "agent-lite" (the LLM only chooses the next tool; the verdict stays code) and report SYS-A as it is. | | |
| **Thu 26** | **12:00 `dev-final-v1`** (prompts, thresholds, judge prompt hashed). **13:00-16:00 held-out run**: SYS-A0, SYS-A, judge, follow-ups, refusals, injection, PII. Failure taxonomy pre-labelled by code. Report generated from artifacts. | Start and watch the held-out run; Docker clean-machine test on the Mac | **Human review of 10 held-out outputs**; review the report draft |
| **Fri 27** | Re-render all numbers from the cache (no endpoint use). Tag `v1.0-submission`. | Final run-through; submit by **12:00** | Final edit of the report; approve submission |

**Kill rules.** Thu 16:00: the held-out run stops; a partial result is reported with the missing items listed. Never run held-out twice and
present the better one (the lock and the report enforce this).

## 6. Human time (both people, honest estimate)

Neha about 6 hours across 4 days: mentor email and meeting, 45 minutes of gold review, 1 hour of judge labels and output review, report
edits. Deepak is the driver the whole time: merges, live runs, Langfuse, Docker, demo.

## 7. The Tuesday mentor meeting

**Send before the meeting (Mon):** a one-page note: the four questions and the code that answers each (verdict rules, attribution,
scenario cards); what exists and was measured; the gold-set design; the cuts above.

**Ask for confirmation of:** (1) keep this repo's architecture and add the agent layer; (2) what counts as a gold item (70: incidents,
follow-ups, refusals) and that 40 held-out incidents are acceptable; (3) "step" = one LLM call, cap 10; (4) Qwen3-8B as the judge with a
small human check; (5) whether each team member can get a separate API key.

**Show:** the Streamlit UI, the frozen gold manifest and its tag, SYS-R and SYS-P numbers with intervals, the endpoint check, the
corpus audit, and the first agent traces if there are any.

## 8. What we will not claim (unchanged, plus)

No real-world accuracy; no retrieval-quality claim from the synthetic corpus; no claim that hybrid beats keyword; no difference
smaller than the interval; the judge is weakly validated; gold text items are LLM-drafted; 40 held-out incidents give wide intervals
(about +/-0.15 on a proportion near 0.5).
