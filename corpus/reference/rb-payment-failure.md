+++
id = "rb-payment-failure"
type = "runbook"
title = "Runbook: payment route failure"
date = "2025-01-01"
source = "generated"
cause = "payment_failure"
checklist = ["payment_failure.stage_signature", "payment_failure.route_failure_rate", "text.payment_failure"]
+++
## Scope
The primary payment route fails for a share of attempts from a start time; the backup route still works. Use current measurements; this page is guidance, not proof.

## Ordered checklist
- payment_failure.stage_signature: Checkout completion rate down at least 10% (p below 0.01), and checkout start rate within 8%. Tool: funnel_compare.
- payment_failure.route_failure_rate: Primary-route failure rate at least 2 times baseline, starting in the alignment window. Tool: checkout_diagnostics.
- text.payment_failure: A valid text finding for this cause. Tool: search_evidence_text.

## Typical fixes
payment_route_switch: confirm the mechanism and require approval before any change.

## Not this cause if
payment_failure.stage_signature: Checkout completion down less than 5%; payment_failure.route_failure_rate: Failure rate within 20% of baseline. Do not turn a missing signal into a contradiction.

## Related documents
Consult the relevant architecture and configuration references; check the current tools before drawing conclusions.
