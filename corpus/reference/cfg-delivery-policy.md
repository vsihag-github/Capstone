+++
id = "cfg-delivery-policy"
type = "config"
title = "Configuration: free-delivery threshold and fee"
date = "2025-01-01"
source = "generated"
[facts]
spec_path = "causes.cause.delivery_fee.knobs"
spec_value = "{\"delivery_fee\": {\"max\": 15.0, \"min\": 4.0, \"note\": \"currency units; baseline 4; 8 to 12 for the scripted incidents\", \"ranges_from\": null}, \"free_delivery_threshold\": {\"max\": 200.0, \"min\": 50.0, \"note\": \"currency units; baseline 50; 100 to 150 for the scripted incidents\", \"ranges_from\": null}}"
+++
## Purpose
Configuration: free-delivery threshold and fee. This synthetic reference describes the declared configuration at causes.cause.delivery_fee.knobs; verify live values with tools before using it as evidence.

## Interpretation
The facts table is generated from the typed specification. A stored baseline is not an observed incident measurement.

## Operational use
Compare the present system with the current specification and consult the relevant runbook before proposing a fix.
