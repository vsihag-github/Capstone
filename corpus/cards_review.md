# LLM fact-card review sheet (29 cards, all drafts)

Headline figures, causes, slice and ids are written by code. Judge only what the model wrote: readings, ruled-out cause, decoy.
Mark each card OK, FIX or REJECT. Nothing here is approved until you say so.

---

## inc-0001: single, cause(s): payment_failure
Slice: apparel / ios / tail | Headline (code-owned): checkout_completion down 36% (primary_failure_share) | Ruled out: traffic_mix
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `payment_failure.stage_signature` **supports** (drop = 0.36, p_value = 0.005, start_within = 0.02)  
  _spec meaning: Checkout completion rate down at least 10% (p below 0.01), and checkout start rate within 8%_
- `payment_failure.route_failure_rate` **supports** (ratio = 2.5)  
  _spec meaning: Primary-route failure rate at least 2 times baseline, starting in the alignment window_

**Ruled out**
- traffic_mix via `mix.mix_effect_share` (mix_share = 0.15)

**Current validator**: FAILS: payment_failure.stage_signature: start_within=0.02 is far from the target value 0.04 given in value_hints (use that value); mix.mix_effect_share: mix_share=0.15 is far from the target value 0.064 given in value_hints (use that value)

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0002: single, cause(s): price_promo
Slice: toys / ios / torso | Headline (code-owned): cart_per_click down 10% (promotion_coverage_multiplier) | Ruled out: payment_failure
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `price.change_in_data` **supports** (coverage_drop = 0.55, price_rise = 0.0)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price.cart_per_click_drop` **supports** (click_within = 0.05, drop = 0.1)  
  _spec meaning: Add-to-cart per click down at least 10% and click share within 8%_
- `price.change_in_log` **supports** (no numbers; logged change: promotion)  
  _spec meaning: A price_list or promotion change in the window_

**Ruled out**
- payment_failure via `payment_failure.stage_signature` (drop = 0.03)

**Current validator**: FAILS: price.change_in_data: coverage_drop=0.55 is far from the target value 0.99 given in value_hints (use that value); price.change_in_data: price_rise=0.0 is far from the target value 0.099 given in value_hints (use that value); payment_failure.stage_signature: drop=0.03 is far from the target value 0.013 given in value_hints (use that value)

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0003: false_lead, cause(s): ranking
Slice: apparel / web / tail | Headline (code-owned): click_share down 10% (ranker_setting) | Ruled out: latency
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `ranking.change_in_log` **supports** (no numbers; logged change: ranker_config)  
  _spec meaning: A ranker_config change in the alignment window_
- `ranking.click_share_drop` **supports** (cart_within = 0.05, drop = 0.1, p_value = 0.005)  
  _spec meaning: Click share down at least 10% (p below 0.01) and add-to-cart per click within 8%_

**Ruled out**
- payment_failure via `payment_failure.stage_signature` (drop = 0.03)

**Decoy**: price_list: "A minor update to the price list was deployed on the same day."

**Current validator**: FAILS: card JSON does not match the current schema (1 problem(s)); regenerate it

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0004: single, cause(s): payment_failure
Slice: electronics / android / head | Headline (code-owned): checkout_completion down 49% (primary_failure_share) | Ruled out: price_promo
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `payment_failure.stage_signature` **supports** (drop = 0.49, p_value = 0.005, start_within = 0.03)  
  _spec meaning: Checkout completion rate down at least 10% (p below 0.01), and checkout start rate within 8%_
- `payment_failure.route_failure_rate` **supports** (ratio = 2.5)  
  _spec meaning: Primary-route failure rate at least 2 times baseline, starting in the alignment window_

**Ruled out**
- price_promo via `price.change_in_data` (coverage_change = 0.05, price_change = 0.01)

**Current validator**: FAILS: payment_failure.stage_signature: start_within=0.03 is far from the target value 0.043 given in value_hints (use that value); payment_failure.route_failure_rate: ratio=2.5 is far from the target value 3.6 given in value_hints (use that value); price.change_in_data: coverage_change=0.05 is far from the target value 0.031 given in value_hints (use that value)

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0005: single, cause(s): ranking
Slice: home / android / head | Headline (code-owned): click_share down 25% (ranker_setting) | Ruled out: traffic_mix
Model: gemini-2.5-flash-ptu, 2 attempt(s)

**Readings**
- `ranking.change_in_log` **supports** (no numbers; logged change: ranker_config)  
  _spec meaning: A ranker_config change in the alignment window_
- `ranking.click_share_drop` **supports** (cart_within = 0.03, drop = 0.25, p_value = 0.005)  
  _spec meaning: Click share down at least 10% (p below 0.01) and add-to-cart per click within 8%_
- `ranking.config_diff_material` **supports** (change = 0.3)  
  _spec meaning: At least one setting changed by 25% or more_

**Ruled out**
- traffic_mix via `mix.mix_effect_share` (mix_share = 0.2, rate_share = 0.8)

**Current validator**: FAILS: ranking.click_share_drop: cart_within=0.03 is far from the target value 0.048 given in value_hints (use that value); ranking.config_diff_material: change=0.3 is far from the target value 0.46 given in value_hints (use that value); mix.mix_effect_share: mix_share=0.2 is far from the target value 0.073 given in value_hints (use that value)

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0006: single, cause(s): inventory
Slice: apparel / android / tail | Headline (code-owned): cart_per_click down 10% (unavailable_share) | Ruled out: price_promo
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `inventory.unavailable_rise` **supports** (ratio = 2.5, rise_points = 0.08)  
  _spec meaning: Unavailable share in the affected categories up at least 5 points and at least 2 times baseline, rise started in the window_
- `inventory.top_items_unavailable` **supports** (share = 0.2)  
  _spec meaning: At least 15% of the baseline top-100 clicked items unavailable_
- `inventory.cart_per_click_drop` **supports** (drop = 0.1)  
  _spec meaning: Add-to-cart per click down at least 10%_

**Ruled out**
- price_promo via `price.change_in_data` (coverage_change = 0.05, price_change = 0.01)

**Current validator**: FAILS: inventory.unavailable_rise: ratio=2.5 is far from the target value 4.9 given in value_hints (use that value); inventory.top_items_unavailable: share=0.2 is far from the target value 0.55 given in value_hints (use that value); price.change_in_data: coverage_change=0.05 is far from the target value 0.073 given in value_hints (use that value)

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0007: single, cause(s): inventory
Slice: toys / ios / torso | Headline (code-owned): cart_per_click down 38% (unavailable_share) | Ruled out: latency
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `inventory.unavailable_rise` **supports** (ratio = 2.5, rise_points = 0.07)  
  _spec meaning: Unavailable share in the affected categories up at least 5 points and at least 2 times baseline, rise started in the window_
- `inventory.cart_per_click_drop` **supports** (drop = 0.38)  
  _spec meaning: Add-to-cart per click down at least 10%_
- `inventory.top_items_unavailable` **supports** (share = 0.18)  
  _spec meaning: At least 15% of the baseline top-100 clicked items unavailable_

**Ruled out**
- latency via `latency.percentiles_rise` (p95_ratio = 1.1, timeout_ratio = 1.2)

**Current validator**: FAILS: inventory.unavailable_rise: ratio=2.5 is far from the target value 4.8 given in value_hints (use that value); inventory.top_items_unavailable: share=0.18 is far from the target value 0.75 given in value_hints (use that value)

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0009: single, cause(s): ranking
Slice: electronics / web / tail | Headline (code-owned): click_share down 36% (ranker_setting) | Ruled out: delivery_fee
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `ranking.change_in_log` **supports** (no numbers; logged change: ranker_config)  
  _spec meaning: A ranker_config change in the alignment window_
- `ranking.click_share_drop` **supports** (cart_within = 0.01, drop = 0.36, p_value = 0.001)  
  _spec meaning: Click share down at least 10% (p below 0.01) and add-to-cart per click within 8%_
- `ranking.replay_quality_drop` **supports** (drop = 0.15)  
  _spec meaning: Average quality down at least 10% on the new settings_

**Ruled out**
- delivery_fee via `delivery_fee.stage_signature` (drop = 0.03)

**Current validator**: FAILS: ranking.click_share_drop: cart_within=0.01 is far from the target value 0.052 given in value_hints (use that value); delivery_fee.stage_signature: drop=0.03 is far from the target value 0.021 given in value_hints (use that value)

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0010: transient, cause(s): none confirmed
Slice: home / android / tail | Headline (code-owned): overall_kpi down 18% (none) | Ruled out: n/a
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- none

**Ruled out**

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0011: single, cause(s): delivery_fee
Slice: home / web / torso | Headline (code-owned): checkout_start down 36% (free_delivery_threshold) | Ruled out: inventory
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `delivery_fee.stage_signature` **supports** (drop = 0.36, other_stages_within = 0.03, p_value = 0.005)  
  _spec meaning: Checkout start rate down at least 10% (p below 0.01), and click share and add-to-cart per click each within 8%_
- `delivery_fee.policy_change_in_log` **supports** (no numbers; logged change: shipping_policy)  
  _spec meaning: A shipping_policy change in the alignment window_
- `delivery_fee.fee_material` **supports** (raise = 0.3)  
  _spec meaning: The threshold or the fee raised by 25% or more_

**Ruled out**
- inventory via `inventory.unavailable_rise` (rise_points = 0.005)

**Current validator**: FAILS: delivery_fee.fee_material: raise=0.3 is far from the target value 0.55 given in value_hints (use that value)

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0012: single, cause(s): latency
Slice: apparel / ios / torso | Headline (code-owned): click_share down 36% (slowdown_factor) | Ruled out: traffic_mix
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `latency.percentiles_rise` **supports** (p95_ratio = 1.8, timeout_rate = 0.007, timeout_ratio = 4.0)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `latency.drop_is_broad` **supports** (segment_share = 0.4)  
  _spec meaning: No single segment explains more than 50% of the shortfall_
- `latency.deploy_in_log` **supports** (no numbers; logged change: deploy)  
  _spec meaning: A search-service deploy in the window_

**Ruled out**
- traffic_mix via `mix.mix_effect_share` (mix_share = 0.2)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0014: inconclusive, cause(s): none confirmed
Slice: home / web / tail | Headline (code-owned): overall_kpi down 39% (none) | Ruled out: delivery_fee
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `delivery_fee.stage_signature` **contradicts** (drop = 0.04)  
  _spec meaning: Checkout start rate down less than 5%_
- `delivery_fee.policy_change_in_log` **missing** (no numbers)  
  _spec meaning: No such change from 6 hours before onset to 10 minutes after, and the log is available_
- `delivery_fee.fee_material` **missing** (no numbers)  
  _spec meaning: Neither changed_

**Ruled out**
- delivery_fee via `delivery_fee.stage_signature` (drop = 0.04)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0015: single, cause(s): delivery_fee
Slice: apparel / web / tail | Headline (code-owned): checkout_start down 29% (delivery_fee) | Ruled out: price_promo
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `delivery_fee.stage_signature` **supports** (drop = 0.29, other_stages_within = 0.03, p_value = 0.005)  
  _spec meaning: Checkout start rate down at least 10% (p below 0.01), and click share and add-to-cart per click each within 8%_
- `delivery_fee.policy_change_in_log` **supports** (no numbers; logged change: shipping_policy)  
  _spec meaning: A shipping_policy change in the alignment window_
- `delivery_fee.fee_material` **supports** (raise = 0.35)  
  _spec meaning: The threshold or the fee raised by 25% or more_

**Ruled out**
- price_promo via `price.change_in_data` (coverage_change = 0.05, price_change = 0.01)

**Current validator**: FAILS: delivery_fee.stage_signature: other_stages_within=0.03 is far from the target value 0.048 given in value_hints (use that value); delivery_fee.fee_material: raise=0.35 is far from the target value 0.61 given in value_hints (use that value); price.change_in_data: coverage_change=0.05 is far from the target value 0.078 given in value_hints (use that value)

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0017: single, cause(s): price_promo
Slice: apparel / ios / tail | Headline (code-owned): cart_per_click down 24% (promotion_coverage_multiplier) | Ruled out: delivery_fee
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `price.change_in_data` **supports** (coverage_drop = 0.55, price_rise = 0.0)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price.cart_per_click_drop` **supports** (click_within = 0.05, drop = 0.24)  
  _spec meaning: Add-to-cart per click down at least 10% and click share within 8%_

**Ruled out**
- delivery_fee via `delivery_fee.stage_signature` (drop = 0.03)

**Current validator**: FAILS: price.change_in_data: coverage_drop=0.55 is far from the target value 0.99 given in value_hints (use that value); price.change_in_data: price_rise=0.0 is far from the target value 0.14 given in value_hints (use that value)

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0018: single, cause(s): traffic_mix
Slice: beauty / android / tail | Headline (code-owned): overall_kpi down 14% (android_share) | Ruled out: latency
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `mix.mix_effect_share` **supports** (mix_share = 0.75, rate_share = 0.25)  
  _spec meaning: Mix share at least 60% and the rate effect at most 40% of the total change_
- `mix.campaign_in_log` **supports** (no numbers; logged change: campaign)  
  _spec meaning: A campaign entry in the window_

**Ruled out**
- latency via `latency.percentiles_rise` (p95_ratio = 1.1, timeout_ratio = 1.2)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0019: multi, cause(s): price_promo, ranking
Slice: home / ios / head | Headline (code-owned): cart_per_click down 18% (price_multiplier); click_share down 16% (ranker_setting) | Ruled out: delivery_fee
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `price.change_in_data` **supports** (coverage_drop = 0.55, price_rise = 0.1)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price.cart_per_click_drop` **supports** (click_within = 0.05, drop = 0.18)  
  _spec meaning: Add-to-cart per click down at least 10% and click share within 8%_
- `ranking.change_in_log` **supports** (no numbers; logged change: ranker_config)  
  _spec meaning: A ranker_config change in the alignment window_
- `ranking.click_share_drop` **supports** (cart_within = 0.03, drop = 0.16, p_value = 0.005)  
  _spec meaning: Click share down at least 10% (p below 0.01) and add-to-cart per click within 8%_

**Ruled out**
- delivery_fee via `delivery_fee.stage_signature` (drop = 0.03)

**Current validator**: FAILS: price.change_in_data: coverage_drop=0.55 is far from the target value 0.99 given in value_hints (use that value); price.change_in_data: price_rise=0.1 is far from the target value 0.16 given in value_hints (use that value); ranking.click_share_drop: cart_within=0.03 is far from the target value 0.051 given in value_hints (use that value); delivery_fee.stage_signature: drop=0.03 is far from the target value 0.023 given in value_hints (use that value)

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0021: single, cause(s): latency
Slice: apparel / android / tail | Headline (code-owned): click_share down 31% (slowdown_factor) | Ruled out: payment_failure
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `latency.percentiles_rise` **supports** (p95_ratio = 1.8)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `latency.deploy_in_log` **supports** (no numbers; logged change: deploy)  
  _spec meaning: A search-service deploy in the window_
- `latency.drop_is_broad` **supports** (segment_share = 0.4)  
  _spec meaning: No single segment explains more than 50% of the shortfall_

**Ruled out**
- payment_failure via `payment_failure.stage_signature` (drop = 0.03)

**Current validator**: FAILS: latency.percentiles_rise: p95_ratio=1.8 is far from the target value 2.5 given in value_hints (use that value); latency.drop_is_broad: segment_share=0.4 is far from the target value 0.26 given in value_hints (use that value); payment_failure.stage_signature: drop=0.03 is far from the target value 0.016 given in value_hints (use that value)

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0025: multi, cause(s): delivery_fee, ranking
Slice: toys / android / head | Headline (code-owned): checkout_start down 12% (free_delivery_threshold); click_share down 12% (ranker_setting) | Ruled out: inventory
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `delivery_fee.stage_signature` **supports** (drop = 0.12, other_stages_within = 0.02, p_value = 0.005)  
  _spec meaning: Checkout start rate down at least 10% (p below 0.01), and click share and add-to-cart per click each within 8%_
- `delivery_fee.policy_change_in_log` **supports** (no numbers; logged change: shipping_policy)  
  _spec meaning: A shipping_policy change in the alignment window_
- `ranking.change_in_log` **supports** (no numbers; logged change: ranker_config)  
  _spec meaning: A ranker_config change in the alignment window_
- `ranking.click_share_drop` **supports** (cart_within = 0.03, drop = 0.12, p_value = 0.008)  
  _spec meaning: Click share down at least 10% (p below 0.01) and add-to-cart per click within 8%_

**Ruled out**
- inventory via `inventory.unavailable_rise` (rise_points = 0.005)

**Current validator**: FAILS: delivery_fee.stage_signature: other_stages_within=0.02 is far from the target value 0.039 given in value_hints (use that value); ranking.click_share_drop: p_value=0.008 is far from the target value 0.00021 given in value_hints (use that value)

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0029: false_lead, cause(s): inventory
Slice: electronics / android / torso | Headline (code-owned): cart_per_click down 40% (unavailable_share) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 2 attempt(s)

**Readings**
- `inventory.unavailable_rise` **supports** (ratio = 2.5, rise_points = 0.06)  
  _spec meaning: Unavailable share in the affected categories up at least 5 points and at least 2 times baseline, rise started in the window_
- `inventory.top_items_unavailable` **supports** (share = 0.18)  
  _spec meaning: At least 15% of the baseline top-100 clicked items unavailable_
- `inventory.cart_per_click_drop` **supports** (drop = 0.4)  
  _spec meaning: Add-to-cart per click down at least 10%_

**Ruled out**
- ranking via `ranking.click_share_drop` (drop = 0.03)

**Decoy**: ranker_config: "A minor adjustment to the ranking algorithm was deployed, but it had no measurable impact."

**Current validator**: FAILS: card JSON does not match the current schema (1 problem(s)); regenerate it

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0030: multi, cause(s): latency, payment_failure
Slice: beauty / android / torso | Headline (code-owned): click_share down 23% (slowdown_factor); checkout_completion down 15% (primary_failure_share) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 2 attempt(s)

**Readings**
- `latency.percentiles_rise` **supports** (p95_ratio = 1.8, timeout_rate = 0.008, timeout_ratio = 3.5)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `payment_failure.stage_signature` **supports** (drop = 0.15, p_value = 0.005, start_within = 0.03)  
  _spec meaning: Checkout completion rate down at least 10% (p below 0.01), and checkout start rate within 8%_
- `payment_failure.route_failure_rate` **supports** (ratio = 2.5)  
  _spec meaning: Primary-route failure rate at least 2 times baseline, starting in the alignment window_

**Ruled out**
- ranking via `ranking.change_in_log` (no numbers)

**Current validator**: FAILS: latency.percentiles_rise: p95_ratio=1.8 is far from the target value 3.6 given in value_hints (use that value); payment_failure.route_failure_rate: ratio=2.5 is far from the target value 4.8 given in value_hints (use that value)

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0038: false_lead, cause(s): price_promo
Slice: electronics / ios / torso | Headline (code-owned): cart_per_click down 32% (promotion_coverage_multiplier) | Ruled out: inventory
Model: gemini-2.5-flash-ptu, 2 attempt(s)

**Readings**
- `price.change_in_data` **supports** (coverage_drop = 0.55)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price.cart_per_click_drop` **supports** (click_within = 0.05, drop = 0.32)  
  _spec meaning: Add-to-cart per click down at least 10% and click share within 8%_
- `price.change_in_log` **supports** (no numbers; logged change: promotion)  
  _spec meaning: A price_list or promotion change in the window_
- `price_promo.promo_code_errors` **missing** (no numbers)  
  _spec meaning: Error rate within 20% of baseline_

**Ruled out**
- inventory via `inventory.unavailable_rise` (rise_points = 0.005)

**Decoy**: feed_sync: "A routine inventory feed sync occurred, but no issues were detected."

**Current validator**: FAILS: card JSON does not match the current schema (1 problem(s)); regenerate it

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0056: transient, cause(s): none confirmed
Slice: electronics / ios / head | Headline (code-owned): overall_kpi down 10% (none) | Ruled out: n/a
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- none

**Ruled out**

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0058: multi, cause(s): inventory, traffic_mix
Slice: apparel / web / tail | Headline (code-owned): cart_per_click down 10% (unavailable_share); overall_kpi down 10% (tail_share) | Ruled out: delivery_fee
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `inventory.unavailable_rise` **supports** (ratio = 2.5, rise_points = 0.06)  
  _spec meaning: Unavailable share in the affected categories up at least 5 points and at least 2 times baseline, rise started in the window_
- `inventory.cart_per_click_drop` **supports** (drop = 0.1)  
  _spec meaning: Add-to-cart per click down at least 10%_
- `mix.mix_effect_share` **supports** (mix_share = 0.65, rate_share = 0.35)  
  _spec meaning: Mix share at least 60% and the rate effect at most 40% of the total change_

**Ruled out**
- delivery_fee via `delivery_fee.stage_signature` (drop = 0.03)

**Current validator**: FAILS: inventory.unavailable_rise: rise_points=0.06 is far from the target value 0.097 given in value_hints (use that value); delivery_fee.stage_signature: drop=0.03 is far from the target value 0.022 given in value_hints (use that value)

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0064: multi, cause(s): payment_failure, ranking
Slice: apparel / web / tail | Headline (code-owned): checkout_completion down 45% (primary_failure_share); click_share down 44% (ranker_setting) | Ruled out: inventory
Model: gemini-2.5-flash-ptu, 2 attempt(s)

**Readings**
- `payment_failure.stage_signature` **supports** (drop = 0.45, p_value = 0.005, start_within = 0.03)  
  _spec meaning: Checkout completion rate down at least 10% (p below 0.01), and checkout start rate within 8%_
- `payment_failure.route_failure_rate` **supports** (ratio = 2.5)  
  _spec meaning: Primary-route failure rate at least 2 times baseline, starting in the alignment window_
- `ranking.change_in_log` **supports** (no numbers; logged change: ranker_config)  
  _spec meaning: A ranker_config change in the alignment window_
- `ranking.click_share_drop` **supports** (cart_within = 0.05, drop = 0.44, p_value = 0.001)  
  _spec meaning: Click share down at least 10% (p below 0.01) and add-to-cart per click within 8%_

**Ruled out**
- inventory via `inventory.unavailable_rise` (rise_points = 0.005)

**Current validator**: FAILS: payment_failure.route_failure_rate: ratio=2.5 is far from the target value 4.4 given in value_hints (use that value); ranking.click_share_drop: cart_within=0.05 is far from the target value 0.027 given in value_hints (use that value)

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0100: false_lead, cause(s): payment_failure
Slice: electronics / ios / head | Headline (code-owned): checkout_completion down 16% (primary_failure_share) | Ruled out: latency
Model: gemini-2.5-flash-ptu, 2 attempt(s)

**Readings**
- `payment_failure.stage_signature` **supports** (drop = 0.16, p_value = 0.005, start_within = 0.03)  
  _spec meaning: Checkout completion rate down at least 10% (p below 0.01), and checkout start rate within 8%_
- `payment_failure.route_failure_rate` **supports** (ratio = 2.5)  
  _spec meaning: Primary-route failure rate at least 2 times baseline, starting in the alignment window_

**Ruled out**
- latency via `latency.percentiles_rise` (p95_ratio = 1.1, timeout_ratio = 1.2)

**Decoy**: deploy: "Minor backend service deploy to improve logging."

**Current validator**: FAILS: card JSON does not match the current schema (1 problem(s)); regenerate it

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0139: false_lead, cause(s): ranking
Slice: beauty / android / head | Headline (code-owned): click_share down 13% (ranker_setting) | Ruled out: delivery_fee
Model: gemini-2.5-flash-ptu, 2 attempt(s)

**Readings**
- `ranking.change_in_log` **supports** (no numbers; logged change: ranker_config)  
  _spec meaning: A ranker_config change in the alignment window_
- `ranking.click_share_drop` **supports** (cart_within = 0.02, drop = 0.13, p_value = 0.005)  
  _spec meaning: Click share down at least 10% (p below 0.01) and add-to-cart per click within 8%_

**Ruled out**
- delivery_fee via `delivery_fee.stage_signature` (drop = 0.03)

**Decoy**: shipping_policy: "Updated shipping policy for international orders."

**Current validator**: FAILS: card JSON does not match the current schema (1 problem(s)); regenerate it

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0235: false_lead, cause(s): delivery_fee
Slice: apparel / ios / head | Headline (code-owned): checkout_start down 17% (delivery_fee) | Ruled out: inventory
Model: gemini-2.5-flash-ptu, 2 attempt(s)

**Readings**
- `delivery_fee.stage_signature` **supports** (drop = 0.17, other_stages_within = 0.03, p_value = 0.005)  
  _spec meaning: Checkout start rate down at least 10% (p below 0.01), and click share and add-to-cart per click each within 8%_
- `delivery_fee.policy_change_in_log` **supports** (no numbers; logged change: shipping_policy)  
  _spec meaning: A shipping_policy change in the alignment window_
- `delivery_fee.fee_material` **supports** (raise = 0.3)  
  _spec meaning: The threshold or the fee raised by 25% or more_

**Ruled out**
- inventory via `inventory.unavailable_rise` (rise_points = 0.005)

**Decoy**: feed_sync: "A routine product feed synchronization occurred, but it was successful."

**Current validator**: FAILS: card JSON does not match the current schema (1 problem(s)); regenerate it

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0386: false_lead, cause(s): latency
Slice: toys / ios / torso | Headline (code-owned): click_share down 20% (slowdown_factor) | Ruled out: price_promo
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `latency.percentiles_rise` **supports** (p95_ratio = 1.8, timeout_rate = 0.007, timeout_ratio = 3.5)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `latency.drop_is_broad` **supports** (segment_share = 0.4)  
  _spec meaning: No single segment explains more than 50% of the shortfall_
- `latency.deploy_in_log` **supports** (no numbers; logged change: deploy)  
  _spec meaning: A search-service deploy in the window_

**Ruled out**
- price_promo via `price.change_in_data` (coverage_change = 0.05, price_change = 0.015)

**Decoy**: promotion: "A minor promotion was launched in a different category during the incident window."

**Current validator**: FAILS: card JSON does not match the current schema (1 problem(s)); regenerate it

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0393: multi, cause(s): ranking, traffic_mix
Slice: electronics / ios / tail | Headline (code-owned): click_share down 39% (ranker_setting); overall_kpi down 18% (tail_share) | Ruled out: inventory
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `ranking.change_in_log` **supports** (no numbers; logged change: ranker_config)  
  _spec meaning: A ranker_config change in the alignment window_
- `ranking.click_share_drop` **supports** (cart_within = 0.05, drop = 0.39, p_value = 0.001)  
  _spec meaning: Click share down at least 10% (p below 0.01) and add-to-cart per click within 8%_
- `mix.mix_effect_share` **supports** (mix_share = 0.65, rate_share = 0.35)  
  _spec meaning: Mix share at least 60% and the rate effect at most 40% of the total change_

**Ruled out**
- inventory via `inventory.unavailable_rise` (rise_points = 0.005)

**Current validator**: FAILS: ranking.click_share_drop: cart_within=0.05 is far from the target value 0.037 given in value_hints (use that value); mix.mix_effect_share: rate_share=0.35 is far from the target value 0.24 given in value_hints (use that value)

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---
