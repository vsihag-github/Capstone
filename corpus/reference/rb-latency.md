+++
id = "rb-latency"
type = "runbook"
title = "Runbook: search latency"
date = "2025-01-01"
source = "generated"
cause = "latency"
checklist = ["latency.percentiles_rise", "latency.drop_is_broad", "latency.deploy_in_log", "text.latency"]
+++
## Scope
A search-service deployment makes every request slower, so impatient shoppers leave before results appear. Use current measurements; this page is guidance, not proof.

## Ordered checklist
- latency.percentiles_rise: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%. Tool: latency_stats.
- latency.drop_is_broad: No single segment explains more than 50% of the shortfall. Tool: segment_breakdown.
- latency.deploy_in_log: A search-service deploy in the window. Tool: change_log.
- text.latency: A valid text finding for this cause. Tool: search_evidence_text.

## Typical fixes
service_deploy_rollback: confirm the mechanism and require approval before any change.

## Not this cause if
latency.percentiles_rise: p95 at most 1.15 times and timeouts at most 1.5 times; latency.drop_is_broad: One segment explains 70% or more. Do not turn a missing signal into a contradiction.

## Related documents
Consult the relevant architecture and configuration references; check the current tools before drawing conclusions.
