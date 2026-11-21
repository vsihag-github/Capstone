# Proposed investigation-to-report workflow (review draft)

**Status:** proposed; implementation requires Neha's sign-off. This design changes the Step 8 build plan's
code-owned cause ranking. The model proposes the ordering; code validates evidence and safety constraints
but never silently substitutes a code-generated ranking. Nothing in this document describes a working LLM
investigator today. The current runner collects a fixed checklist, re-tests detector data, and stops
`incomplete` without labels, ranking, or a report. Existing investigations remain historical records.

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
| 8. Revision or abstention | LLM `rank_causes` (at most one revision), then code | Return specific validation failures to model without allowing new facts. If revised ranking still fails, model is unavailable, or budget runs out, emit `inconclusive` with reason; preserve rejected proposals. A valid abstention is itself an accepted inconclusive outcome. | No fake ranking or silent code fallback; `incomplete` applies when budget/deadline prevents completion, not just because the model refuses to rank. |
| 9. Claims and explanation | Code, optionally LLM `explain` | Code builds structured, cited claims for accepted ranking and contrary evidence; validates ownership of evidence IDs, document dates and numeric values. Model writes a concise explanation of the *accepted* result, not a new ranking. Validate prose/citations/numbers; regenerate once, otherwise show claims only. Optional `other_suspicion` on inconclusive results is clearly unscored. | Usable report even if explanation fails; if ranking was never accepted, report says inconclusive. |
| 10. Report and follow-up | Code; optional LLM `followup_plan`/`followup_answer` after report | Persist outcome, accepted/rejected rankings, re-test, evidence index, claims, limitations, budgets, versions and model-call provenance; render timeline and report separately. Later questions use separately validated read-only tools and cannot edit the report. Remediation plans require an accepted supported cause and a still-active check; never auto-apply. | User can distinguish tool output, model proposal, code validation and final outcome. |
| 11. Evaluation and release | Tests + demo | Fault/no-fault/recovered/missing-data, multi-cause, conflicting evidence, corrupt retrieval, model outages, invented citations, prompt injection, deadline/restart; compare with fixed-checklist, without-RAG and no-model baselines, plus clean-checkout demo. | Held-out evaluation and human review before presenting autonomous RCA as complete. |

## LLM interface and safety contract

- Model calls go **only** through the existing gateway. Count every attempt (including retries), persist purpose,
  outcome, timings and budget counters in `llm_calls` **and** readable investigation events. Do not log secrets or
  untrusted full prompts; persist the validated proposal and its citations for audit. Pin `as_of` for the run;
  a re-test may read only newly final data and must record its own time.
- Cap at 12 model-call attempts, 20 tool requests (including rejected ones), 5 minutes of work excluding
  settle waits, and 10 minutes wall-clock. These are current plan values, subject to calibration.
- Strict typed output for `rank_causes`: `abstain`, ordered unique cause IDs from the seven-cause catalog,
  rationale per cause, supporting and contradicting evidence IDs, explicit unresolved gaps, and calibrated
  confidence category. No free-form tool execution, database access, invented cause IDs, or model-supplied
  measurements. Keep retrieved reference text and current evidence in separately marked untrusted blocks.
- Validation is a **gate**, not a hidden scoring algorithm: check ID ownership, timestamps, numbers, whether
  cited signals really apply to that cause, acknowledged counter-evidence, and confidence prerequisites.
  Proposed High requires a confirmed fresh-data re-test, at least two independent supporting signals
  including time alignment, all critical checks available, and no unaddressed contradiction. A missing
  critical signal caps confidence; a cause supported only by text cannot be High. Code may reject, cap a
  confidence claim as invalid and ask for revision, or abstain; it must never quietly rearrange the list.
  Medium/Low thresholds and whether an unranked `unknown` option is always required need sign-off.
- If the re-test is recovered, report `no confirmed drop` without asking for a cause ranking. If it is not
  yet confirmable or unavailable, a model may discuss hypotheses **as hypotheses** but cannot yield a
  confirmed-cause outcome. If the ranking call fails twice or the model is offline, report `inconclusive:
  ranking unavailable`; retain structured evidence and mark explanation unavailable. No-model is not a
  substitute algorithm claiming a root cause.
- RAG: runbooks specify checks and supply context; `search_docs` finds dated historical hints and never
  scores causes. `search_evidence_text` yields current time-bounded artifact candidates; only validated
  extraction can add signals. Evaluate without retrieval to quantify its contribution and failure modes.

## Implementation slices and acceptance gates

1. **Foundation repairs:** fix the console test expecting old `step started` wording; ensure incident queue,
   deadline, idempotent checkpoints, waiting fairness, event ordering and model-call accounting. Historical
   investigations are not retroactively promoted. Tests: concurrent claim, restart at each step, deadline.
2. **Evidence layer:** finish routing and category-specific typed calls, all signal labels and reasons,
   stage-share arithmetic and trace rendering. Tests: all four labels and threshold boundaries per signal,
   missing-data/log distinction and cross-slice gaps; runbook order, 20-call budget.
3. **Agent loop:** integrate gateway, context packet, optional text extraction and validated menu-based
   follow-ups. Tests: malicious snippets, rejected requests, repeats, two-round cap, model outage.
4. **Ranking gate:** typed `rank_causes` proposal, validation, one revision, abstention and multi-cause
   handling. Tests: supported ordering, swapped order (preserved if valid), invented evidence, contradictory
   High, missing critical, recovered/unconfirmable drop, model timeout; assertions on LLM-call events.
5. **Report and UX:** claims and provenance validation, explanation fallback, reports, console, optional
   post-report follow-ups and demo Start control. Tests: cited facts, separate hypotheses, no false plan,
   UI escaping/accessibility, reconnect and replay.
6. **Proof:** end-to-end tests and evaluation against fixed checklist, no-RAG and no-model baselines;
   verify approved model in the actual environment and obtain corpus review before a live demonstration.

## Decisions to approve before implementation

1. **Model authority:** LLM selects and orders candidate causes; code may reject/require revision/abstain,
   **never silently rank in its place**. If model is down, outcome is inconclusive rather than a code-ranked
   diagnosis. Confirm this explicit departure from the original Step 8 plan.
2. **Confidence policy:** approve the conservative High gate above and set Medium/Low rules, treatment of
   conflicts, and whether two candidates can jointly be High (`multi-cause`). Do not claim model confidence
   is statistically calibrated without evaluation.
3. **Re-test gate:** approve no ranking when recovered; hypotheses-only when unconfirmable/unavailable;
   confirm human-report scope and whether a later follow-up may update *only a new investigation*.
4. **Delivery scope:** confirm whether post-report questions, demo Start and remediation-plan display are
   required in this delivery or a subsequent phase. No remediation write action is proposed.
5. **Deployment prerequisites:** approved model endpoint/credentials available locally (never in chat),
   corpus review for historical documents and text artifacts, and permission to evaluate on held-out cases.
