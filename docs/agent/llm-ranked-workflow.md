# Proposed investigation-to-report workflow (review draft)

**Status:** design decisions from Neha recorded 2026-11-21; end-to-end implementation not complete. This changes
Step 8's code-owned cause ranking. The model proposes the order; code validates evidence and safety
constraints but never silently substitutes its own ranking. If the model cannot produce a valid ranking,
a human reviewer chooses the next action through an explicit audited handoff. The conservative High gate
is accepted and post-report questions are in scope. The current runner collects a fixed checklist,
re-tests detector data, and stops `incomplete` without labels, ranking or a report. Existing investigations
remain historical records.

## Capstone guardrails approved by Neha (2026-11-24)

- **Successful diagnosis:** accept a cause only when current-incident evidence is verified, cited, and passes the code-owned validation gate (including the fresh-data re-test and applicable contradiction/confidence checks). If that gate cannot pass, the outcome is **inconclusive** regardless of model confidence. A retrieved similar incident is context, never proof; reviewer input cannot bypass the evidence gate.
- **Autonomy:** investigation tools are read-only. Recommendations are drafts for engineer review; the investigator does not execute fixes, rollbacks, or other production changes.
- **Evaluation time boundary:** pin each approach to the information available at the incident's as-of time. Any later final data used for the explicitly permitted re-test must be time-stamped and kept separate from initial evidence. Sealed injected-fault truth is available only to the offline scorer, never to retrieval, prompts, tools, report generation, or the investigator's runtime inputs. Apply the same cutoff to fixed-context LLM, single-pass RAG, and agentic runs.
- **MVP scope:** e-commerce conversion incidents first; cross-industry support is a future extension, not a delivery gate.

These are acceptance criteria, **not claims that the report, review, and evaluation paths already implement them**.

## Ownership and sequence

| Step | Owner | Work and persisted output | Exit condition |
|---|---|---|---|
| 0. Queue and snapshot | Code | Claim one incident, pin incident/as-of, corpus/spec/threshold versions, primary slice and budgets; persist checkpoint. | One worker owns the run; resume cannot duplicate calls. |
| 1. Baseline collection | Code + read-only tools | Initial context (KPI/funnel), runbook-ordered calls and typed arguments, deduplicated results and evidence IDs; conditional checkout, category-specific inventory and version-dependent ranking checks. Retrieval is separate from current evidence. | Every planned check is run or has an explicit skipped/unavailable reason. |
| 2. Signal assessment | Code | For each specified signal: `supports`, `contradicts`, `neutral`, or `unavailable`, threshold calculations, coverage, time alignment, criticality, and reason with evidence IDs. Flag contradictions and missing data; never treat an empty/missing log or missing hour as a negative result. | Complete auditable signal table, not a cause ranking. |
| 3. Text extraction, when relevant | LLM `extract` + code | Search current, time-bounded text artifacts (not historical runbooks); model proposes cause, verbatim quote, artifact ID and timestamp. Code checks membership, quote, time and source before accepting additive signals. Past incidents remain hints only. | Invalid/untrusted text cannot become a finding. |
| 4. Initial hypothesis and next checks | LLM `hypothesize` | Give the model bounded signal table, current evidence summaries with IDs, gaps and historical hints marked `not evidence`. Ask for competing candidate causes (including `unknown`), supporting and opposing evidence IDs, and up to three justified menu-only follow-up requests. Record the response and validation errors. | Code validates schema, referenced IDs and admissible requests; no cause is declared yet. |
| 5. Bounded investigation loop | LLM `next_checks`, code + tools | At most two rounds; each request must match a read-only tool menu, validated Pydantic arguments, pinned as-of/window/slice/versions, no duplicates, and remaining budget. Persist accepted/rejected proposals, exact tools and results. Re-label new signals in code; do not erase contrary evidence. | Stop when model says done, no useful menu check remains, or a budget/deadline is reached. |
| 6. Fresh-data gate | Code | Re-test the primary drop on final post-trigger buckets (human reports need their own area-specific rule). Record `confirmed`, `recovered`, `not_yet_confirmable`, or `unavailable`, sample/coverage and timing. Wait without charging calls, subject to deadline. | Recovered means no confirmed drop; unconfirmable/missing data cannot yield a confirmed cause. |
| 7. Cause ranking | LLM `rank_causes` | **Mandatory, explicit LLM call when a confirmed drop can be ranked** after checks and fresh-data gate. Input: bounded, pinned evidence table with IDs, support/contradiction/neutral/unavailable labels, criticality, re-test and trusted derived funnel metrics. Output: ordered candidates, evidence IDs *for and against* each, reason for ordering, uncertainties, confidence category (`high`, `medium`, `low`), and `abstain` option. Store proposed order and rationale separately from accepted verdict. | Code checks each citation and number against this investigation, checks contradictions and critical-signal coverage, enforces re-test gate, and rejects unsupported confidence. **Code does not reorder causes.** |
| 8. Revision or human handoff | LLM `rank_causes` (at most one revision), then code/human | Return specific validation failures once. If ranking still fails, the model is unavailable or abstains, or the budget ends before ranking, persist `awaiting_human_review` with reason and rejected proposals, and notify a reviewer. Record the budget/deadline reason as `incomplete` metadata. | No fake ranking or silent code fallback; review waits for an explicit human decision. |
| 9. Claims and explanation | Code, optionally LLM `explain` | Code builds structured, cited claims for an accepted model ranking or approved human selection, including contrary evidence. Model explains the accepted result, not a new ranking. Validate prose/citations/numbers; regenerate once, otherwise show claims only. Optional `other_suspicion` on inconclusive results is clearly unscored. | A pending human review is never presented as a final diagnosis. |
| 10. Report and follow-up | Code; LLM `followup_plan`/`followup_answer` after report | Persist outcome, provenance (`model` or `human`), review decision, re-test, evidence index, claims, limitations, budgets, versions and model-call provenance; render timeline and report separately. Build post-report questions with validated read-only calls and cited, number-checked answers; notes cannot edit the report. Remediation plans require an accepted supported cause and a still-active check; never auto-apply. | User distinguishes tool output, model proposal, reviewer decision, code validation and final outcome; questions enabled only after report exists. |
| 11. Evaluation and release | Tests + demo | Fault/no-fault/recovered/missing-data, multi-cause, conflicting evidence, corrupt retrieval, model outages, invented citations, prompt injection, deadline/restart; compare with fixed-checklist, without-RAG and no-model baselines, plus clean-checkout demo. | Held-out evaluation and human review before presenting autonomous RCA as complete. |

## LLM interface and safety contract

- Model calls go **only** through the existing gateway. Count every attempt (including retries), persist purpose,
  outcome, timings and budget counters in `llm_calls` **and** readable investigation events. Do not log secrets or
  untrusted full prompts; persist the validated proposal and its citations for audit. Pin `as_of` for the run;
  a re-test may read only newly final data and must record its own time.
- Cap at 12 model-call attempts, 20 tool requests (including rejected ones), 5 minutes of work excluding
  settle waits, and 10 minutes wall-clock. These are current plan values, subject to calibration.
- Strict typed output for `rank_causes`: `abstain`, ordered unique cause IDs from the seven-cause catalog,
  rationale per cause, supporting and contradicting evidence IDs, explicit unresolved gaps, and qualitative
  confidence category. No free-form tool execution, database access, invented cause IDs, or model-supplied
  measurements. Keep retrieved reference text and current evidence in separately marked untrusted blocks.
- Validation is a **gate**, not a hidden scoring algorithm: check ID ownership, timestamps, numbers, whether
  cited signals really apply to that cause, acknowledged counter-evidence, and confidence prerequisites.
  Proposed High requires a confirmed fresh-data re-test, at least two independent supporting signals
  including time alignment, all critical checks available, and no unaddressed contradiction. A missing
  critical signal caps confidence; a cause supported only by text cannot be High. Code rejects invalid
  confidence and asks for revision, but never quietly rearranges the list. **Proposed, not yet approved:**
  Medium/Low are qualitative evidence-backed labels, not calibrated probabilities: Medium needs independent
  non-hint support and no unacknowledged critical contradiction; Low records weaker or conflicting support.
  Multiple High causes are allowed only when each independently passes the approved High gate.
  `unknown`/abstain is always available.
- If the re-test is recovered, report `no confirmed drop` without asking for a cause ranking. If it is not
  yet confirmable or unavailable, a model may discuss hypotheses **as hypotheses** but cannot yield a
  confirmed-cause outcome. If ranking fails validation or the model is offline, persist
  `awaiting_human_review` and show an explicit review-required banner. No-model is not a substitute
  algorithm claiming a root cause.
- RAG: runbooks specify checks and supply context; `search_docs` finds dated historical hints and never
  scores causes. `search_evidence_text` yields current time-bounded artifact candidates; only validated
  extraction can add signals. Evaluate without retrieval to quantify its contribution and failure modes.

## Human review contract (approved handoff)

- Trigger review after a failed ranking validation and one failed revision, model unavailable, explicit
  abstention, or budget/deadline before ranking. **Do not auto-promote an old `incomplete` run.** Publish
  a `review_requested` event with the reason; show `Awaiting human review` in the console and notify via
  an in-app review queue (no external messages or new credentials assumed). The investigation stays pending;
  its provisional evidence page must say **no diagnosis yet**. Include missing/contrary evidence, re-test,
  the last proposed ranking and validation failures, model-call history, versions and budget usage.
- **Local-demo exception (Neha's choice): skip reviewer authentication.** Review write controls must be
  loopback-only and disabled in shared/hosted deployments. Show a permanent `UNVERIFIED DEMO REVIEW`
  warning; an entered display name is *not* a verified identity. Never label a decision `approved by`
  an authenticated person or use it as permission to mutate the shop. Require explicit submit/confirm,
  a reason, anti-CSRF protection, and a version/sequence precondition; a stale decision gets a conflict.
  Persist the action time, unverified display name (if supplied), selected evidence IDs, rationale,
  previous proposal and audit event append-only. No action may alter original tool/model outputs.
- Allowed actions: **request more evidence** (requeue a bounded read-only check and then a fresh ranking
  round if budget permits), **accept a cited ranking** (the model's order or a human-specified order, visibly
  marked `human_selected`), or **mark inconclusive** with reason. Human selection passes the same evidence
  ownership, re-test and confidence gates as a model proposal; a reviewer cannot override missing critical
  evidence into High or call an unconfirmed drop diagnosed. Unsafe selections remain pending with explicit
  validation errors; ask for more evidence or mark inconclusive instead.
- `Human reviewed` is visible on the report beside the selected order, not disguised as an LLM verdict.
  If the reviewer marks inconclusive, produce a final cited inconclusive report so post-report questions
  can still be asked about the *evidence*, without answering as if a cause were established. A review that
  is never completed stays pending, not falsely `report_ready`; cancellation needs an auditable reason.
- No reviewer-selected remediation action runs automatically. Human review is a decision on the report,
  not approval to mutate the shop or rewrite historical incident data.

## Post-report question contract (included in this delivery)

- Enabled after **any finalized report**, including human-reviewed inconclusive reports, but never while
  `awaiting_human_review`. Validate question length (1–300 characters), per-incident limit (10), and no
  concurrent answer. Questions/answers are separate notes; neither changes evidence labels, the accepted
  ranking, the report or a remediation plan.
- `followup_plan` LLM call sees the question, report and tool schemas, and returns up to four read-only
  requests or `cannot_answer`. Code checks tool allowlist, typed arguments, pinned as-of/window, resource
  budget, and no duplicates before calling tools. `followup_answer` sees only validated tool results and
  must cite their evidence IDs; every asserted number must match those results. Retry once on validation
  failure; otherwise withhold the answer. A missing model or unsupported question yields `cannot_answer`.
- Persist the question, tool calls, model call outcomes, citations, rejected claims and answer status in an
  append-only follow-up note. Make answer provenance and time range visible in the console, distinguish
  historical hints from current evidence, and cover injection, stale data, unverifiable claims and outages
  in integration tests.

## Implementation slices and acceptance gates

1. **Foundation repairs:** fix the console test expecting old `step started` wording; ensure incident queue,
   deadline, idempotent checkpoints, waiting fairness, event ordering and model-call accounting. Historical
   investigations are not retroactively promoted. Tests: concurrent claim, restart at each step, deadline.
2. **Evidence layer:** finish routing and category-specific typed calls, all signal labels and reasons,
   stage-share arithmetic and trace rendering. Tests: all four labels and threshold boundaries per signal,
   missing-data/log distinction and cross-slice gaps; runbook order, 20-call budget.
3. **Agent loop:** integrate gateway, context packet, optional text extraction and validated menu-based
   follow-ups. Tests: malicious snippets, rejected requests, repeats, two-round cap, model outage.
4. **Ranking and human gate:** typed `rank_causes` proposal, validation, one revision, abstention,
   multi-cause handling, audited review queue and local-demo human actions. Tests: supported order,
   swapped order (preserved if valid), invented evidence, contradictory High, missing critical, model
   timeout, blocked non-loopback writes, CSRF/stale reviewer actions, re-test gate on human selection,
   and LLM/review events. Never describe unverified demo actions as authenticated approval.
5. **Report and UX:** claims/provenance validation, explanation fallback, reports, human review console,
   **post-report follow-up plan/answer** and demo Start control. Tests: cited facts, separate hypotheses,
   no false plan, question/answer citation checks, limits, outages, UI accessibility, reconnect and replay.
6. **Proof:** end-to-end tests and evaluation against fixed checklist, no-RAG and no-model baselines;
   verify approved model in the actual environment and obtain corpus review before a live demonstration.

## Approved decisions and remaining prerequisites

1. **Approved:** LLM selects and orders candidate causes. Code may reject/ask for one revision but never
   silently ranks instead. If ranking fails or is unavailable, bring it to a human to choose a safe action.
2. **Approved:** conservative High gate above. **Proposed for review:** Medium/Low qualitative rules
   and multiple High candidates only when each passes the gate. Confidence is not a calibrated probability
   until evaluated.
3. **Approved:** post-report questions are in this delivery, including finalized inconclusive reports.
4. **Chosen local-demo exception:** skip reviewer authentication. Limit review writes to loopback,
   visibly mark identity as unverified, include CSRF and concurrency checks; disable write actions for
   shared deployment. A trusted identity provider is required before production/shared hosting.
5. **Open scope detail:** human-report re-test must be implemented; no confirmed diagnosis without fresh
   data. Demo Start and remediation-plan display follow the build plan, but no remediation write is
   included. Approved model endpoint/credentials must be configured locally (never in chat); corpus
   review and held-out evaluation remain release prerequisites.
