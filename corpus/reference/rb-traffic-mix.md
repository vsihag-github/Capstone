+++
id = "rb-traffic-mix"
type = "runbook"
title = "Runbook: traffic mix shift"
date = "2025-01-01"
source = "generated"
cause = "traffic_mix"
checklist = ["mix.mix_effect_share", "mix.segment_rates_flat", "mix.campaign_in_log", "text.traffic_mix"]
+++
## Scope
A campaign changes who is shopping (more tail queries and Android sessions) while each segment converts as before. Use current measurements; this page is guidance, not proof.

## Ordered checklist
- mix.mix_effect_share: Mix share at least 60% and the rate effect at most 40% of the total change. Tool: mix_vs_rate.
- mix.segment_rates_flat: Every segment with at least 15% of traffic is down less than 8%. Tool: segment_breakdown.
- mix.campaign_in_log: A campaign entry in the window. Tool: change_log.
- text.traffic_mix: A valid text finding for this cause. Tool: search_evidence_text.

## Typical fixes
no catalog action; annotate the campaign shift: confirm the mechanism and require approval before any change.

## Not this cause if
mix.mix_effect_share: Mix share 25% or less; mix.segment_rates_flat: A segment with at least 15% of traffic is down 15% or more (p below 0.01). Do not turn a missing signal into a contradiction.

## Related documents
Consult the relevant architecture and configuration references; check the current tools before drawing conclusions.
