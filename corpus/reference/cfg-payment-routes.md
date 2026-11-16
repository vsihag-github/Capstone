+++
id = "cfg-payment-routes"
type = "config"
title = "Configuration: payment routes and failover"
date = "2025-01-01"
source = "generated"
[facts]
spec_path = "causes.cause.payment_failure.knobs"
spec_value = "{\"primary_failure_share\": {\"max\": 0.8, \"min\": 0.0, \"note\": \"share of payment attempts that fail on the primary route; baseline 0.05; 0.15 to 0.60 reachable\", \"ranges_from\": null}}"
+++
## Purpose
Configuration: payment routes and failover. This synthetic reference describes the declared configuration at causes.cause.payment_failure.knobs; verify live values with tools before using it as evidence.

## Interpretation
The facts table is generated from the typed specification. A stored baseline is not an observed incident measurement.

## Operational use
Compare the present system with the current specification and consult the relevant runbook before proposing a fix.
