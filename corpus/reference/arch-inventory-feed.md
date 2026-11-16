+++
id = "arch-inventory-feed"
type = "architecture"
title = "Architecture: the inventory feed and availability flags"
date = "2025-01-01"
source = "generated"
[facts]
spec_path = "shop.catalog"
spec_value = "{\"candidates_per_query\": 200, \"discount_max\": 0.3, \"discount_min\": 0.1, \"distinct_queries\": 5000, \"out_of_stock_share\": 0.05, \"price_median\": {\"apparel\": 35.0, \"beauty\": 22.0, \"electronics\": 120.0, \"home\": 45.0, \"toys\": 25.0}, \"price_sigma\": 0.45, \"products\": 10000, \"products_per_category\": 2000, \"promotion_share\": 0.15, \"queries_head\": 150, \"queries_tail\": 4000, \"queries_torso\": 850, \"seed\": 20261114, \"seed_file\": \"spec/seed/seed.json\", \"seed_share\": 0.2}"
+++
## Purpose
Architecture: the inventory feed and availability flags. This synthetic reference describes the declared configuration at shop.catalog; verify live values with tools before using it as evidence.

## Interpretation
The facts table is generated from the typed specification. A stored baseline is not an observed incident measurement.

## Operational use
Compare the present system with the current specification and consult the relevant runbook before proposing a fix.
