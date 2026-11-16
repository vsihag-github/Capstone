+++
id = "rb-delivery-fee"
type = "runbook"
title = "Runbook: delivery threshold or fee change"
date = "2025-01-01"
source = "generated"
cause = "delivery_fee"
checklist = ["delivery_fee.stage_signature", "delivery_fee.policy_change_in_log", "delivery_fee.fee_material", "text.delivery_fee"]
+++
## Scope
A shipping-policy change raises the free-delivery threshold or the fee, so fewer carts start checkout. Use current measurements; this page is guidance, not proof.

## Ordered checklist
- delivery_fee.stage_signature: Checkout start rate down at least 10% (p below 0.01), and click share and add-to-cart per click each within 8%. Tool: funnel_compare.
- delivery_fee.policy_change_in_log: A shipping_policy change in the alignment window. Tool: change_log.
- delivery_fee.fee_material: The threshold or the fee raised by 25% or more. Tool: checkout_diagnostics.
- text.delivery_fee: A valid text finding for this cause. Tool: search_evidence_text.

## Typical fixes
delivery_threshold_restore: confirm the mechanism and require approval before any change.

## Not this cause if
delivery_fee.stage_signature: Checkout start rate down less than 5%; delivery_fee.policy_change_in_log: No such change from 6 hours before onset to 10 minutes after, and the log is available; delivery_fee.fee_material: Neither changed. Do not turn a missing signal into a contradiction.

## Related documents
Consult the relevant architecture and configuration references; check the current tools before drawing conclusions.
