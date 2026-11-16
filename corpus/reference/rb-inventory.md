+++
id = "rb-inventory"
type = "runbook"
title = "Runbook: inventory feed failure"
date = "2025-01-01"
source = "generated"
cause = "inventory"
checklist = ["inventory.unavailable_rise", "inventory.top_items_unavailable", "inventory.feed_failure_logged", "inventory.cart_per_click_drop", "text.inventory"]
+++
## Scope
A feed failure marks more items unavailable in some categories, so shoppers cannot add what they find. Use current measurements; this page is guidance, not proof.

## Ordered checklist
- inventory.unavailable_rise: Unavailable share in the affected categories up at least 5 points and at least 2 times baseline, rise started in the window. Tool: inventory_stats.
- inventory.top_items_unavailable: At least 15% of the baseline top-100 clicked items unavailable. Tool: inventory_stats.
- inventory.feed_failure_logged: A failed feed_sync in the window. Tool: change_log.
- inventory.cart_per_click_drop: Add-to-cart per click down at least 10%. Tool: funnel_compare.
- text.inventory: A valid text finding for this cause. Tool: search_evidence_text.

## Typical fixes
inventory_feed_resync: confirm the mechanism and require approval before any change.

## Not this cause if
inventory.unavailable_rise: Up less than 1 point; inventory.top_items_unavailable: 8% or fewer; inventory.cart_per_click_drop: Down less than 3%. Do not turn a missing signal into a contradiction.

## Related documents
Consult the relevant architecture and configuration references; check the current tools before drawing conclusions.
