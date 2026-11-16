+++
id = "rb-price-promo"
type = "runbook"
title = "Runbook: price, promotion or promo-code change"
date = "2025-01-01"
source = "generated"
cause = "price_promo"
checklist = ["price.change_in_data", "price.cart_per_click_drop", "price.change_in_log", "price_promo.promo_code_errors", "text.price_promo"]
+++
## Scope
A price list push raises prices, a promotion ends, or a promo code reaches its end date and fails at checkout. Use current measurements; this page is guidance, not proof.

## Ordered checklist
- price.change_in_data: Price index up at least 8%, or promotion coverage down at least 50%, started in the window. Tool: price_promo_history.
- price.cart_per_click_drop: Add-to-cart per click down at least 10% and click share within 8%. Tool: funnel_compare.
- price.change_in_log: A price_list or promotion change in the window. Tool: change_log.
- price_promo.promo_code_errors: Promo-code error rate at least 3 times baseline, with a code end date in the alignment window. Tool: checkout_diagnostics.
- text.price_promo: A valid text finding for this cause. Tool: search_evidence_text.

## Typical fixes
price_promo_restore: confirm the mechanism and require approval before any change.

## Not this cause if
price.change_in_data: Index change under 2% and coverage change under 10%; price.cart_per_click_drop: Add-to-cart per click down less than 3%; price_promo.promo_code_errors: Error rate within 20% of baseline. Do not turn a missing signal into a contradiction.

## Related documents
Consult the relevant architecture and configuration references; check the current tools before drawing conclusions.
