+++
id = "cfg-timeouts-limits"
type = "config"
title = "Configuration: timeouts and limits"
date = "2025-01-01"
source = "generated"
[facts]
spec_path = "shop.latency"
spec_value = "{\"check_samples\": 1000000, \"check_seed\": 7, \"fast_median_ms\": 140.0, \"fast_share\": 0.95, \"quantile_tolerance\": 0.1, \"sigma\": 0.45, \"slow_median_ms\": 550.0, \"target_p50_ms\": 150.0, \"target_p95_ms\": 400.0, \"target_p99_ms\": 800.0, \"timeout_ms\": 2000.0}"
+++
## Purpose
Configuration: timeouts and limits. This synthetic reference describes the declared configuration at shop.latency; verify live values with tools before using it as evidence.

## Interpretation
The facts table is generated from the typed specification. A stored baseline is not an observed incident measurement.

## Operational use
Compare the present system with the current specification and consult the relevant runbook before proposing a fix.
