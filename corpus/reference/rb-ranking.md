+++
id = "rb-ranking"
type = "runbook"
title = "Runbook: ranking regression"
date = "2025-01-01"
source = "generated"
cause = "ranking"
checklist = ["ranking.change_in_log", "ranking.click_share_drop", "ranking.replay_quality_drop", "ranking.config_diff_material", "text.ranking"]
+++
## Scope
A ranker version changes the weights, so results are ordered worse for shoppers. Use current measurements; this page is guidance, not proof.

## Ordered checklist
- ranking.change_in_log: A ranker_config change in the alignment window. Tool: change_log.
- ranking.click_share_drop: Click share down at least 10% (p below 0.01) and add-to-cart per click within 8%. Tool: funnel_compare.
- ranking.replay_quality_drop: Average quality down at least 10% on the new settings. Tool: replay_queries.
- ranking.config_diff_material: At least one setting changed by 25% or more. Tool: config_diff.
- text.ranking: A valid text finding for this cause. Tool: search_evidence_text.

## Typical fixes
ranker_config_rollback: confirm the mechanism and require approval before any change.

## Not this cause if
ranking.change_in_log: No such change from 6 hours before onset to 10 minutes after, and the log is available; ranking.click_share_drop: Click share down less than 5%; ranking.replay_quality_drop: Quality changed by less than 3%; ranking.config_diff_material: No setting changed. Do not turn a missing signal into a contradiction.

## Related documents
Consult the relevant architecture and configuration references; check the current tools before drawing conclusions.
