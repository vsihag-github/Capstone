# LLM fact-card review sheet (449 cards, all drafts)

Headline figures, causes, slice and ids are written by code. Judge only what the model wrote: readings, ruled-out cause, decoy.
Mark each card OK, FIX or REJECT. Nothing here is approved until you say so.

---

## inc-0001: single, cause(s): payment_failure
Slice: apparel / ios / tail | Headline (code-owned): checkout_completion down 36% (primary_failure_share) | Ruled out: traffic_mix
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `payment_failure.stage_signature` **supports** (drop = 0.36, p_value = 0.00012, start_within = 0.04)  
  _spec meaning: Checkout completion rate down at least 10% (p below 0.01), and checkout start rate within 8%_
- `payment_failure.route_failure_rate` **supports** (ratio = 2.8)  
  _spec meaning: Primary-route failure rate at least 2 times baseline, starting in the alignment window_

**Ruled out**
- traffic_mix via `mix.mix_effect_share` (mix_share = 0.064)

**Current validator**: passes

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
- `price.change_in_data` **supports** (coverage_drop = 0.99)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price.cart_per_click_drop` **supports** (click_within = 0.045, drop = 0.1)  
  _spec meaning: Add-to-cart per click down at least 10% and click share within 8%_
- `price_promo.promo_code_errors` **supports** (ratio = 3.8)  
  _spec meaning: Promo-code error rate at least 3 times baseline, with a code end date in the alignment window_

**Ruled out**
- payment_failure via `payment_failure.stage_signature` (drop = 0.013)

**Current validator**: passes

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
- `ranking.click_share_drop` **supports** (cart_within = 0.022, drop = 0.1, p_value = 0.0011)  
  _spec meaning: Click share down at least 10% (p below 0.01) and add-to-cart per click within 8%_
- `ranking.replay_quality_drop` **supports** (drop = 0.2)  
  _spec meaning: Average quality down at least 10% on the new settings_
- `ranking.config_diff_material` **supports** (change = 0.34)  
  _spec meaning: At least one setting changed by 25% or more_

**Ruled out**
- latency via `latency.percentiles_rise` (p95_ratio = 1.03, timeout_ratio = 1.41)

**Decoy**: deploy: "Updated search service dependencies and optimized resource allocation for improved stability." (309 min before onset)

**Current validator**: passes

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
- `payment_failure.stage_signature` **supports** (drop = 0.49, p_value = 0.007, start_within = 0.043)  
  _spec meaning: Checkout completion rate down at least 10% (p below 0.01), and checkout start rate within 8%_
- `payment_failure.route_failure_rate` **supports** (ratio = 3.6)  
  _spec meaning: Primary-route failure rate at least 2 times baseline, starting in the alignment window_

**Ruled out**
- price_promo via `price_promo.promo_code_errors` (deviation = 0.12)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0005: single, cause(s): ranking
Slice: home / android / head | Headline (code-owned): click_share down 25% (ranker_setting) | Ruled out: traffic_mix
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `ranking.change_in_log` **supports** (no numbers; logged change: ranker_config)  
  _spec meaning: A ranker_config change in the alignment window_
- `ranking.click_share_drop` **supports** (cart_within = 0.048, drop = 0.25, p_value = 0.0028)  
  _spec meaning: Click share down at least 10% (p below 0.01) and add-to-cart per click within 8%_
- `ranking.replay_quality_drop` **supports** (drop = 0.18)  
  _spec meaning: Average quality down at least 10% on the new settings_

**Ruled out**
- traffic_mix via `mix.mix_effect_share` (mix_share = 0.073)

**Current validator**: passes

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
- `inventory.unavailable_rise` **supports** (ratio = 4.9, rise_points = 0.098)  
  _spec meaning: Unavailable share in the affected categories up at least 5 points and at least 2 times baseline, rise started in the window_
- `inventory.top_items_unavailable` **supports** (share = 0.55)  
  _spec meaning: At least 15% of the baseline top-100 clicked items unavailable_
- `inventory.cart_per_click_drop` **supports** (drop = 0.1)  
  _spec meaning: Add-to-cart per click down at least 10%_

**Ruled out**
- price_promo via `price_promo.promo_code_errors` (deviation = 0.065)

**Current validator**: passes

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
- `inventory.unavailable_rise` **supports** (ratio = 4.8, rise_points = 0.061)  
  _spec meaning: Unavailable share in the affected categories up at least 5 points and at least 2 times baseline, rise started in the window_
- `inventory.top_items_unavailable` **supports** (share = 0.75)  
  _spec meaning: At least 15% of the baseline top-100 clicked items unavailable_
- `inventory.cart_per_click_drop` **supports** (drop = 0.38)  
  _spec meaning: Add-to-cart per click down at least 10%_

**Ruled out**
- latency via `latency.percentiles_rise` (p95_ratio = 1.11, timeout_ratio = 1.41)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0008: single, cause(s): inventory
Slice: electronics / ios / torso | Headline (code-owned): cart_per_click down 19% (unavailable_share) | Ruled out: delivery_fee
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `inventory.unavailable_rise` **supports** (ratio = 4.0, rise_points = 0.061)  
  _spec meaning: Unavailable share in the affected categories up at least 5 points and at least 2 times baseline, rise started in the window_
- `inventory.top_items_unavailable` **supports** (share = 0.31)  
  _spec meaning: At least 15% of the baseline top-100 clicked items unavailable_
- `inventory.cart_per_click_drop` **supports** (drop = 0.19)  
  _spec meaning: Add-to-cart per click down at least 10%_

**Ruled out**
- delivery_fee via `delivery_fee.stage_signature` (drop = 0.017)

**Current validator**: passes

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
- `ranking.click_share_drop` **supports** (cart_within = 0.052, drop = 0.36, p_value = 0.00074)  
  _spec meaning: Click share down at least 10% (p below 0.01) and add-to-cart per click within 8%_
- `ranking.config_diff_material` **supports** (change = 0.48)  
  _spec meaning: At least one setting changed by 25% or more_

**Ruled out**
- delivery_fee via `delivery_fee.stage_signature` (drop = 0.021)

**Current validator**: passes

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
- `delivery_fee.stage_signature` **supports** (drop = 0.36, other_stages_within = 0.035, p_value = 0.0016)  
  _spec meaning: Checkout start rate down at least 10% (p below 0.01), and click share and add-to-cart per click each within 8%_
- `delivery_fee.policy_change_in_log` **supports** (no numbers; logged change: shipping_policy)  
  _spec meaning: A shipping_policy change in the alignment window_
- `delivery_fee.fee_material` **supports** (raise = 0.55)  
  _spec meaning: The threshold or the fee raised by 25% or more_

**Ruled out**
- inventory via `inventory.unavailable_rise` (rise_points = 0.0051)

**Current validator**: passes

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
- `latency.percentiles_rise` **supports** (p95_ratio = 2.4, timeout_rate = 0.011, timeout_ratio = 5.3)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `latency.drop_is_broad` **supports** (segment_share = 0.37)  
  _spec meaning: No single segment explains more than 50% of the shortfall_

**Ruled out**
- traffic_mix via `mix.mix_effect_share` (mix_share = 0.18)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0013: single, cause(s): ranking
Slice: apparel / web / head | Headline (code-owned): click_share down 37% (ranker_setting) | Ruled out: delivery_fee
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `ranking.change_in_log` **supports** (no numbers; logged change: ranker_config)  
  _spec meaning: A ranker_config change in the alignment window_
- `ranking.click_share_drop` **supports** (cart_within = 0.021, drop = 0.37, p_value = 7.9e-05)  
  _spec meaning: Click share down at least 10% (p below 0.01) and add-to-cart per click within 8%_
- `ranking.replay_quality_drop` **supports** (drop = 0.15)  
  _spec meaning: Average quality down at least 10% on the new settings_

**Ruled out**
- delivery_fee via `delivery_fee.stage_signature` (drop = 0.013)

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
- none

**Ruled out**
- delivery_fee via `delivery_fee.stage_signature` (drop = 0.037)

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
- `delivery_fee.stage_signature` **supports** (drop = 0.29, other_stages_within = 0.048, p_value = 7.9e-05)  
  _spec meaning: Checkout start rate down at least 10% (p below 0.01), and click share and add-to-cart per click each within 8%_
- `delivery_fee.fee_material` **supports** (raise = 0.61)  
  _spec meaning: The threshold or the fee raised by 25% or more_
- `delivery_fee.policy_change_in_log` **supports** (no numbers; logged change: shipping_policy)  
  _spec meaning: A shipping_policy change in the alignment window_

**Ruled out**
- price_promo via `price_promo.promo_code_errors` (deviation = 0.097)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0016: single, cause(s): delivery_fee
Slice: electronics / ios / torso | Headline (code-owned): checkout_start down 16% (delivery_fee) | Ruled out: price_promo
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `delivery_fee.stage_signature` **supports** (drop = 0.16, other_stages_within = 0.049, p_value = 0.0027)  
  _spec meaning: Checkout start rate down at least 10% (p below 0.01), and click share and add-to-cart per click each within 8%_
- `delivery_fee.policy_change_in_log` **supports** (no numbers; logged change: shipping_policy)  
  _spec meaning: A shipping_policy change in the alignment window_
- `delivery_fee.fee_material` **supports** (raise = 0.62)  
  _spec meaning: The threshold or the fee raised by 25% or more_

**Ruled out**
- price_promo via `price_promo.promo_code_errors` (deviation = 0.094)

**Current validator**: passes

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
- `price.change_in_data` **supports** (coverage_drop = 0.99)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price.cart_per_click_drop` **supports** (click_within = 0.043, drop = 0.24)  
  _spec meaning: Add-to-cart per click down at least 10% and click share within 8%_
- `price_promo.promo_code_errors` **supports** (ratio = 3.9)  
  _spec meaning: Promo-code error rate at least 3 times baseline, with a code end date in the alignment window_

**Ruled out**
- delivery_fee via `delivery_fee.stage_signature` (drop = 0.033)

**Current validator**: passes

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
- `mix.mix_effect_share` **supports** (mix_share = 0.82, rate_share = 0.31)  
  _spec meaning: Mix share at least 60% and the rate effect at most 40% of the total change_
- `mix.segment_rates_flat` **supports** (fall = 0.037, p_value = 0.0053)  
  _spec meaning: Every segment with at least 15% of traffic is down less than 8%_
- `mix.campaign_in_log` **supports** (no numbers; logged change: campaign)  
  _spec meaning: A campaign entry in the window_

**Ruled out**
- latency via `latency.percentiles_rise` (p95_ratio = 1.05, timeout_ratio = 1.36)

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
- `price.change_in_data` **supports** (coverage_drop = 0.99, price_rise = 0.16)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price.cart_per_click_drop` **supports** (click_within = 0.057, drop = 0.18)  
  _spec meaning: Add-to-cart per click down at least 10% and click share within 8%_
- `ranking.change_in_log` **supports** (no numbers; logged change: ranker_config)  
  _spec meaning: A ranker_config change in the alignment window_
- `ranking.click_share_drop` **supports** (cart_within = 0.051, drop = 0.16, p_value = 0.001)  
  _spec meaning: Click share down at least 10% (p below 0.01) and add-to-cart per click within 8%_

**Ruled out**
- delivery_fee via `delivery_fee.stage_signature` (drop = 0.023)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0020: single, cause(s): delivery_fee
Slice: electronics / web / head | Headline (code-owned): checkout_start down 14% (free_delivery_threshold) | Ruled out: payment_failure
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `delivery_fee.stage_signature` **supports** (drop = 0.14, other_stages_within = 0.055, p_value = 0.004)  
  _spec meaning: Checkout start rate down at least 10% (p below 0.01), and click share and add-to-cart per click each within 8%_
- `delivery_fee.policy_change_in_log` **supports** (no numbers; logged change: shipping_policy)  
  _spec meaning: A shipping_policy change in the alignment window_
- `delivery_fee.fee_material` **supports** (raise = 0.43)  
  _spec meaning: The threshold or the fee raised by 25% or more_

**Ruled out**
- payment_failure via `payment_failure.route_failure_rate` (deviation = 0.09)

**Current validator**: passes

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
- `latency.percentiles_rise` **supports** (p95_ratio = 2.5, timeout_rate = 0.0077, timeout_ratio = 6.5)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `latency.drop_is_broad` **supports** (segment_share = 0.26)  
  _spec meaning: No single segment explains more than 50% of the shortfall_

**Ruled out**
- payment_failure via `payment_failure.stage_signature` (drop = 0.016)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0022: single, cause(s): traffic_mix
Slice: toys / android / torso | Headline (code-owned): overall_kpi down 21% (android_share) | Ruled out: inventory
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `mix.mix_effect_share` **supports** (mix_share = 0.88, rate_share = 0.24)  
  _spec meaning: Mix share at least 60% and the rate effect at most 40% of the total change_
- `mix.segment_rates_flat` **supports** (fall = 0.044, p_value = 0.0003)  
  _spec meaning: Every segment with at least 15% of traffic is down less than 8%_

**Ruled out**
- inventory via `inventory.unavailable_rise` (rise_points = 0.0042)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0023: inconclusive, cause(s): none confirmed
Slice: home / web / tail | Headline (code-owned): overall_kpi down 34% (none) | Ruled out: inventory
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- none

**Ruled out**
- inventory via `inventory.unavailable_rise` (rise_points = 0.0077)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0024: single, cause(s): inventory
Slice: home / web / tail | Headline (code-owned): cart_per_click down 35% (unavailable_share) | Ruled out: delivery_fee
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `inventory.unavailable_rise` **supports** (ratio = 3.3, rise_points = 0.092)  
  _spec meaning: Unavailable share in the affected categories up at least 5 points and at least 2 times baseline, rise started in the window_
- `inventory.top_items_unavailable` **supports** (share = 0.62)  
  _spec meaning: At least 15% of the baseline top-100 clicked items unavailable_
- `inventory.cart_per_click_drop` **supports** (drop = 0.35)  
  _spec meaning: Add-to-cart per click down at least 10%_

**Ruled out**
- delivery_fee via `delivery_fee.stage_signature` (drop = 0.019)

**Current validator**: passes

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
- `delivery_fee.stage_signature` **supports** (drop = 0.12, other_stages_within = 0.039, p_value = 0.0035)  
  _spec meaning: Checkout start rate down at least 10% (p below 0.01), and click share and add-to-cart per click each within 8%_
- `delivery_fee.policy_change_in_log` **supports** (no numbers; logged change: shipping_policy)  
  _spec meaning: A shipping_policy change in the alignment window_
- `ranking.change_in_log` **supports** (no numbers; logged change: ranker_config)  
  _spec meaning: A ranker_config change in the alignment window_
- `ranking.click_share_drop` **supports** (cart_within = 0.029, drop = 0.12, p_value = 0.00021)  
  _spec meaning: Click share down at least 10% (p below 0.01) and add-to-cart per click within 8%_

**Ruled out**
- inventory via `inventory.unavailable_rise` (rise_points = 0.004)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0026: single, cause(s): ranking
Slice: electronics / android / head | Headline (code-owned): click_share down 39% (ranker_setting) | Ruled out: payment_failure
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `ranking.change_in_log` **supports** (no numbers; logged change: ranker_config)  
  _spec meaning: A ranker_config change in the alignment window_
- `ranking.click_share_drop` **supports** (cart_within = 0.019, drop = 0.39, p_value = 0.00036)  
  _spec meaning: Click share down at least 10% (p below 0.01) and add-to-cart per click within 8%_
- `ranking.config_diff_material` **supports** (change = 0.55)  
  _spec meaning: At least one setting changed by 25% or more_

**Ruled out**
- payment_failure via `payment_failure.stage_signature` (drop = 0.021)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0027: single, cause(s): payment_failure
Slice: electronics / ios / torso | Headline (code-owned): checkout_completion down 46% (primary_failure_share) | Ruled out: latency
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `payment_failure.stage_signature` **supports** (drop = 0.46, p_value = 0.0051, start_within = 0.057)  
  _spec meaning: Checkout completion rate down at least 10% (p below 0.01), and checkout start rate within 8%_
- `payment_failure.route_failure_rate` **supports** (ratio = 3.6)  
  _spec meaning: Primary-route failure rate at least 2 times baseline, starting in the alignment window_

**Ruled out**
- latency via `latency.percentiles_rise` (p95_ratio = 1.12, timeout_ratio = 1.09)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0028: single, cause(s): price_promo
Slice: apparel / android / head | Headline (code-owned): checkout_completion down 13% (promo_code_order_share) | Ruled out: latency
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `price.change_in_data` **supports** (price_rise = 0.12)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price_promo.promo_code_errors` **supports** (ratio = 5.1)  
  _spec meaning: Promo-code error rate at least 3 times baseline, with a code end date in the alignment window_
- `price.cart_per_click_drop` **missing** (no numbers)  
  _spec meaning: Add-to-cart per click down less than 3%_
- `price.change_in_log` **supports** (no numbers; logged change: promotion)  
  _spec meaning: A price_list or promotion change in the window_

**Ruled out**
- latency via `latency.percentiles_rise` (p95_ratio = 1.08, timeout_ratio = 1.38)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0029: false_lead, cause(s): inventory
Slice: electronics / android / torso | Headline (code-owned): cart_per_click down 40% (unavailable_share) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `inventory.unavailable_rise` **supports** (ratio = 4.2, rise_points = 0.11)  
  _spec meaning: Unavailable share in the affected categories up at least 5 points and at least 2 times baseline, rise started in the window_
- `inventory.top_items_unavailable` **supports** (share = 0.4)  
  _spec meaning: At least 15% of the baseline top-100 clicked items unavailable_
- `inventory.feed_failure_logged` **missing** (no numbers)
- `inventory.cart_per_click_drop` **supports** (drop = 0.4)  
  _spec meaning: Add-to-cart per click down at least 10%_

**Ruled out**
- ranking via `ranking.config_diff_material` (change = 0.0)

**Decoy**: ranker_config: "Updated ranker configuration for Android devices, including minor adjustments to relevance scoring and diversity parameters for torso queries." (265 min before onset)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0030: multi, cause(s): latency, payment_failure
Slice: beauty / android / torso | Headline (code-owned): click_share down 23% (slowdown_factor); checkout_completion down 15% (primary_failure_share) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `latency.percentiles_rise` **supports** (p95_ratio = 3.6, timeout_rate = 0.012, timeout_ratio = 4.2)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `latency.drop_is_broad` **supports** (segment_share = 0.16)  
  _spec meaning: No single segment explains more than 50% of the shortfall_
- `payment_failure.stage_signature` **supports** (drop = 0.15, p_value = 0.00027, start_within = 0.026)  
  _spec meaning: Checkout completion rate down at least 10% (p below 0.01), and checkout start rate within 8%_
- `payment_failure.route_failure_rate` **supports** (ratio = 4.8)  
  _spec meaning: Primary-route failure rate at least 2 times baseline, starting in the alignment window_

**Ruled out**
- ranking via `ranking.config_diff_material` (change = 0.0)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0031: single, cause(s): inventory
Slice: apparel / android / tail | Headline (code-owned): cart_per_click down 37% (unavailable_share) | Ruled out: latency
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `inventory.unavailable_rise` **supports** (ratio = 3.9, rise_points = 0.12)  
  _spec meaning: Unavailable share in the affected categories up at least 5 points and at least 2 times baseline, rise started in the window_
- `inventory.cart_per_click_drop` **supports** (drop = 0.37)  
  _spec meaning: Add-to-cart per click down at least 10%_

**Ruled out**
- latency via `latency.percentiles_rise` (p95_ratio = 1.11, timeout_ratio = 1.23)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0032: single, cause(s): latency
Slice: electronics / android / tail | Headline (code-owned): click_share down 12% (slowdown_factor) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `latency.percentiles_rise` **supports** (p95_ratio = 2.9, timeout_rate = 0.011, timeout_ratio = 5.4)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `latency.drop_is_broad` **supports** (segment_share = 0.15)  
  _spec meaning: No single segment explains more than 50% of the shortfall_

**Ruled out**
- ranking via `ranking.config_diff_material` (change = 0.0)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0033: single, cause(s): ranking
Slice: home / android / head | Headline (code-owned): click_share down 37% (ranker_setting) | Ruled out: payment_failure
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `ranking.change_in_log` **supports** (no numbers; logged change: ranker_config)  
  _spec meaning: A ranker_config change in the alignment window_
- `ranking.click_share_drop` **supports** (cart_within = 0.017, drop = 0.37, p_value = 0.0043)  
  _spec meaning: Click share down at least 10% (p below 0.01) and add-to-cart per click within 8%_
- `ranking.replay_quality_drop` **supports** (drop = 0.17)  
  _spec meaning: Average quality down at least 10% on the new settings_

**Ruled out**
- payment_failure via `payment_failure.route_failure_rate` (deviation = 0.15)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0034: inconclusive, cause(s): none confirmed
Slice: toys / android / torso | Headline (code-owned): overall_kpi down 22% (none) | Ruled out: traffic_mix
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- none

**Ruled out**
- traffic_mix via `mix.mix_effect_share` (mix_share = 0.079)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0035: single, cause(s): delivery_fee
Slice: toys / web / tail | Headline (code-owned): checkout_start down 33% (free_delivery_threshold) | Ruled out: latency
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `delivery_fee.stage_signature` **supports** (drop = 0.33, other_stages_within = 0.018, p_value = 0.0053)  
  _spec meaning: Checkout start rate down at least 10% (p below 0.01), and click share and add-to-cart per click each within 8%_
- `delivery_fee.policy_change_in_log` **supports** (no numbers; logged change: shipping_policy)  
  _spec meaning: A shipping_policy change in the alignment window_
- `delivery_fee.fee_material` **supports** (raise = 0.51)  
  _spec meaning: The threshold or the fee raised by 25% or more_

**Ruled out**
- latency via `latency.percentiles_rise` (p95_ratio = 1.09, timeout_ratio = 1.4)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0036: single, cause(s): price_promo
Slice: electronics / android / torso | Headline (code-owned): cart_per_click down 10% (price_multiplier) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `price.change_in_data` **supports** (price_rise = 0.14)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price.cart_per_click_drop` **supports** (click_within = 0.028, drop = 0.1)  
  _spec meaning: Add-to-cart per click down at least 10% and click share within 8%_

**Ruled out**
- ranking via `ranking.config_diff_material` (change = 0.0)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0037: single, cause(s): delivery_fee
Slice: toys / ios / head | Headline (code-owned): checkout_start down 25% (delivery_fee) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `delivery_fee.stage_signature` **supports** (drop = 0.25, other_stages_within = 0.034, p_value = 0.00055)  
  _spec meaning: Checkout start rate down at least 10% (p below 0.01), and click share and add-to-cart per click each within 8%_
- `delivery_fee.policy_change_in_log` **supports** (no numbers; logged change: shipping_policy)  
  _spec meaning: A shipping_policy change in the alignment window_
- `delivery_fee.fee_material` **supports** (raise = 0.48)  
  _spec meaning: The threshold or the fee raised by 25% or more_

**Ruled out**
- ranking via `ranking.config_diff_material` (change = 0.0)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0038: false_lead, cause(s): price_promo
Slice: electronics / ios / torso | Headline (code-owned): cart_per_click down 32% (promotion_coverage_multiplier) | Ruled out: inventory
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `price.change_in_data` **supports** (coverage_drop = 0.99)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price.cart_per_click_drop` **supports** (click_within = 0.05, drop = 0.32)  
  _spec meaning: Add-to-cart per click down at least 10% and click share within 8%_
- `price.change_in_log` **supports** (no numbers; logged change: promotion)  
  _spec meaning: A price_list or promotion change in the window_
- `price_promo.promo_code_errors` **supports** (ratio = 6.5)  
  _spec meaning: Promo-code error rate at least 3 times baseline, with a code end date in the alignment window_

**Ruled out**
- inventory via `inventory.unavailable_rise` (rise_points = 0.0034)

**Decoy**: feed_sync: "Updated product descriptions and imagery for multiple electronics items." (265 min before onset)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0039: single, cause(s): price_promo
Slice: toys / android / tail | Headline (code-owned): checkout_completion down 33% (promo_code_leave_share) | Ruled out: delivery_fee
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `price.change_in_data` **supports** (coverage_drop = 0.99)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price_promo.promo_code_errors` **supports** (ratio = 6.3)  
  _spec meaning: Promo-code error rate at least 3 times baseline, with a code end date in the alignment window_
- `price.cart_per_click_drop` **missing** (no numbers)  
  _spec meaning: Add-to-cart per click down less than 3%_

**Ruled out**
- delivery_fee via `delivery_fee.stage_signature` (drop = 0.028)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0040: single, cause(s): payment_failure
Slice: toys / ios / tail | Headline (code-owned): checkout_completion down 14% (primary_failure_share) | Ruled out: inventory
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `payment_failure.stage_signature` **supports** (drop = 0.14, p_value = 0.00052, start_within = 0.025)  
  _spec meaning: Checkout completion rate down at least 10% (p below 0.01), and checkout start rate within 8%_
- `payment_failure.route_failure_rate` **supports** (ratio = 3.3)  
  _spec meaning: Primary-route failure rate at least 2 times baseline, starting in the alignment window_

**Ruled out**
- inventory via `inventory.unavailable_rise` (rise_points = 0.0068)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0041: single, cause(s): ranking
Slice: home / ios / tail | Headline (code-owned): click_share down 35% (ranker_setting) | Ruled out: traffic_mix
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `ranking.change_in_log` **supports** (no numbers; logged change: ranker_config)  
  _spec meaning: A ranker_config change in the alignment window_
- `ranking.click_share_drop` **supports** (cart_within = 0.021, drop = 0.35, p_value = 0.00012)  
  _spec meaning: Click share down at least 10% (p below 0.01) and add-to-cart per click within 8%_
- `ranking.replay_quality_drop` **supports** (drop = 0.19)  
  _spec meaning: Average quality down at least 10% on the new settings_

**Ruled out**
- traffic_mix via `mix.mix_effect_share` (mix_share = 0.063)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0042: single, cause(s): latency
Slice: electronics / web / head | Headline (code-owned): click_share down 47% (slowdown_factor) | Ruled out: price_promo
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `latency.percentiles_rise` **supports** (p95_ratio = 2.7, timeout_rate = 0.0095, timeout_ratio = 4.7)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `latency.drop_is_broad` **supports** (segment_share = 0.37)  
  _spec meaning: No single segment explains more than 50% of the shortfall_

**Ruled out**
- price_promo via `price_promo.promo_code_errors` (deviation = 0.13)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0043: single, cause(s): traffic_mix
Slice: beauty / ios / tail | Headline (code-owned): overall_kpi down 15% (tail_share) | Ruled out: delivery_fee
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `mix.mix_effect_share` **supports** (mix_share = 0.87, rate_share = 0.31)  
  _spec meaning: Mix share at least 60% and the rate effect at most 40% of the total change_
- `mix.segment_rates_flat` **supports** (fall = 0.045, p_value = 0.00092)  
  _spec meaning: Every segment with at least 15% of traffic is down less than 8%_

**Ruled out**
- delivery_fee via `delivery_fee.stage_signature` (drop = 0.037)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0044: single, cause(s): price_promo
Slice: home / web / head | Headline (code-owned): checkout_completion down 35% (promo_code_leave_share) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `price.change_in_data` **supports** (price_rise = 0.12)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price_promo.promo_code_errors` **supports** (ratio = 7.0)  
  _spec meaning: Promo-code error rate at least 3 times baseline, with a code end date in the alignment window_
- `price.cart_per_click_drop` **missing** (no numbers)  
  _spec meaning: Add-to-cart per click down less than 3%_

**Ruled out**
- ranking via `ranking.config_diff_material` (change = 0.0)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0045: single, cause(s): inventory
Slice: apparel / ios / head | Headline (code-owned): cart_per_click down 20% (unavailable_share) | Ruled out: traffic_mix
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `inventory.unavailable_rise` **supports** (ratio = 4.5, rise_points = 0.11)  
  _spec meaning: Unavailable share in the affected categories up at least 5 points and at least 2 times baseline, rise started in the window_
- `inventory.cart_per_click_drop` **supports** (drop = 0.2)  
  _spec meaning: Add-to-cart per click down at least 10%_
- `inventory.top_items_unavailable` **supports** (share = 0.76)  
  _spec meaning: At least 15% of the baseline top-100 clicked items unavailable_

**Ruled out**
- traffic_mix via `mix.mix_effect_share` (mix_share = 0.066)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0046: single, cause(s): traffic_mix
Slice: electronics / android / torso | Headline (code-owned): overall_kpi down 13% (android_share) | Ruled out: inventory
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `mix.mix_effect_share` **supports** (mix_share = 0.86, rate_share = 0.23)  
  _spec meaning: Mix share at least 60% and the rate effect at most 40% of the total change_
- `mix.segment_rates_flat` **supports** (fall = 0.018, p_value = 0.0066)  
  _spec meaning: Every segment with at least 15% of traffic is down less than 8%_

**Ruled out**
- inventory via `inventory.unavailable_rise` (rise_points = 0.0069)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0047: single, cause(s): latency
Slice: electronics / ios / head | Headline (code-owned): click_share down 50% (slowdown_factor) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `latency.percentiles_rise` **supports** (p95_ratio = 1.8, timeout_rate = 0.0077, timeout_ratio = 4.3)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `latency.drop_is_broad` **supports** (segment_share = 0.18)  
  _spec meaning: No single segment explains more than 50% of the shortfall_

**Ruled out**
- ranking via `ranking.click_share_drop` (drop = 0.02)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0048: single, cause(s): price_promo
Slice: electronics / ios / tail | Headline (code-owned): cart_per_click down 39% (price_multiplier) | Ruled out: inventory
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `price.change_in_data` **supports** (coverage_drop = 0.99)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price.cart_per_click_drop` **supports** (click_within = 0.056, drop = 0.39)  
  _spec meaning: Add-to-cart per click down at least 10% and click share within 8%_
- `price_promo.promo_code_errors` **supports** (ratio = 6.4)  
  _spec meaning: Promo-code error rate at least 3 times baseline, with a code end date in the alignment window_

**Ruled out**
- inventory via `inventory.unavailable_rise` (rise_points = 0.0034)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0049: multi, cause(s): latency, ranking
Slice: home / ios / tail | Headline (code-owned): click_share down 42% (slowdown_factor) | Ruled out: delivery_fee
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `latency.percentiles_rise` **supports** (p95_ratio = 2.1, timeout_rate = 0.0088, timeout_ratio = 5.3)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `latency.drop_is_broad` **supports** (segment_share = 0.38)  
  _spec meaning: No single segment explains more than 50% of the shortfall_
- `ranking.change_in_log` **supports** (no numbers; logged change: ranker_config)  
  _spec meaning: A ranker_config change in the alignment window_
- `ranking.click_share_drop` **supports** (cart_within = 0.045, drop = 0.42, p_value = 0.0017)  
  _spec meaning: Click share down at least 10% (p below 0.01) and add-to-cart per click within 8%_
- `ranking.replay_quality_drop` **supports** (drop = 0.14)  
  _spec meaning: Average quality down at least 10% on the new settings_
- `ranking.config_diff_material` **supports** (change = 0.38)  
  _spec meaning: At least one setting changed by 25% or more_

**Ruled out**
- delivery_fee via `delivery_fee.stage_signature` (drop = 0.016)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0050: single, cause(s): delivery_fee
Slice: electronics / web / head | Headline (code-owned): checkout_start down 31% (free_delivery_threshold) | Ruled out: inventory
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `delivery_fee.stage_signature` **supports** (drop = 0.31, other_stages_within = 0.052, p_value = 0.0021)  
  _spec meaning: Checkout start rate down at least 10% (p below 0.01), and click share and add-to-cart per click each within 8%_
- `delivery_fee.policy_change_in_log` **supports** (no numbers; logged change: shipping_policy)  
  _spec meaning: A shipping_policy change in the alignment window_
- `delivery_fee.fee_material` **supports** (raise = 0.47)  
  _spec meaning: The threshold or the fee raised by 25% or more_

**Ruled out**
- inventory via `inventory.unavailable_rise` (rise_points = 0.0036)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0051: single, cause(s): traffic_mix
Slice: toys / web / tail | Headline (code-owned): overall_kpi down 26% (tail_share) | Ruled out: latency
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `mix.mix_effect_share` **supports** (mix_share = 0.84, rate_share = 0.25)  
  _spec meaning: Mix share at least 60% and the rate effect at most 40% of the total change_
- `mix.segment_rates_flat` **supports** (fall = 0.045, p_value = 0.00025)  
  _spec meaning: Every segment with at least 15% of traffic is down less than 8%_
- `mix.campaign_in_log` **supports** (no numbers; logged change: campaign)  
  _spec meaning: A campaign entry in the window_

**Ruled out**
- latency via `latency.percentiles_rise` (p95_ratio = 1.03, timeout_ratio = 1.4)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0052: single, cause(s): inventory
Slice: electronics / web / tail | Headline (code-owned): cart_per_click down 24% (unavailable_share) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `inventory.unavailable_rise` **supports** (ratio = 3.1, rise_points = 0.089)  
  _spec meaning: Unavailable share in the affected categories up at least 5 points and at least 2 times baseline, rise started in the window_
- `inventory.top_items_unavailable` **supports** (share = 0.31)  
  _spec meaning: At least 15% of the baseline top-100 clicked items unavailable_
- `inventory.cart_per_click_drop` **supports** (drop = 0.24)  
  _spec meaning: Add-to-cart per click down at least 10%_

**Ruled out**
- ranking via `ranking.config_diff_material` (change = 0.0)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0053: inconclusive, cause(s): none confirmed
Slice: toys / web / head | Headline (code-owned): overall_kpi down 12% (none) | Ruled out: payment_failure
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- none

**Ruled out**
- payment_failure via `payment_failure.route_failure_rate` (deviation = 0.087)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0054: multi, cause(s): latency, price_promo
Slice: apparel / web / torso | Headline (code-owned): click_share down 24% (slowdown_factor); checkout_completion down 21% (promo_code_leave_share) | Ruled out: traffic_mix
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `latency.percentiles_rise` **supports** (p95_ratio = 2.8, timeout_rate = 0.0089, timeout_ratio = 5.2)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `latency.drop_is_broad` **supports** (segment_share = 0.2)  
  _spec meaning: No single segment explains more than 50% of the shortfall_
- `price.change_in_data` **supports** (price_rise = 0.17)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price_promo.promo_code_errors` **supports** (ratio = 6.7)  
  _spec meaning: Promo-code error rate at least 3 times baseline, with a code end date in the alignment window_
- `price.cart_per_click_drop` **missing** (no numbers)  
  _spec meaning: Add-to-cart per click down less than 3%_

**Ruled out**
- traffic_mix via `mix.mix_effect_share` (mix_share = 0.13)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0055: single, cause(s): price_promo
Slice: apparel / web / head | Headline (code-owned): cart_per_click down 10% (price_multiplier) | Ruled out: latency
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `price.change_in_data` **supports** (coverage_drop = 0.64)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price.cart_per_click_drop` **supports** (click_within = 0.041, drop = 0.1)  
  _spec meaning: Add-to-cart per click down at least 10% and click share within 8%_
- `price_promo.promo_code_errors` **supports** (ratio = 7.4)  
  _spec meaning: Promo-code error rate at least 3 times baseline, with a code end date in the alignment window_

**Ruled out**
- latency via `latency.percentiles_rise` (p95_ratio = 1.08, timeout_ratio = 1.26)

**Current validator**: passes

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

## inc-0057: single, cause(s): delivery_fee
Slice: home / web / tail | Headline (code-owned): checkout_start down 11% (delivery_fee) | Ruled out: payment_failure
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `delivery_fee.stage_signature` **supports** (drop = 0.11, other_stages_within = 0.061, p_value = 0.0015)  
  _spec meaning: Checkout start rate down at least 10% (p below 0.01), and click share and add-to-cart per click each within 8%_
- `delivery_fee.policy_change_in_log` **supports** (no numbers; logged change: shipping_policy)  
  _spec meaning: A shipping_policy change in the alignment window_
- `delivery_fee.fee_material` **supports** (raise = 0.55)  
  _spec meaning: The threshold or the fee raised by 25% or more_

**Ruled out**
- payment_failure via `payment_failure.stage_signature` (drop = 0.027)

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
- `inventory.unavailable_rise` **supports** (ratio = 2.6, rise_points = 0.097)  
  _spec meaning: Unavailable share in the affected categories up at least 5 points and at least 2 times baseline, rise started in the window_
- `inventory.cart_per_click_drop` **supports** (drop = 0.1)  
  _spec meaning: Add-to-cart per click down at least 10%_
- `mix.mix_effect_share` **supports** (mix_share = 0.81, rate_share = 0.31)  
  _spec meaning: Mix share at least 60% and the rate effect at most 40% of the total change_

**Ruled out**
- delivery_fee via `delivery_fee.stage_signature` (drop = 0.022)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0059: multi, cause(s): latency, price_promo
Slice: toys / android / torso | Headline (code-owned): click_share down 20% (slowdown_factor); cart_per_click down 19% (price_multiplier) | Ruled out: delivery_fee
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `latency.percentiles_rise` **supports** (p95_ratio = 2.1, timeout_rate = 0.011, timeout_ratio = 4.2)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `price.change_in_data` **supports** (coverage_drop = 0.8, price_rise = 0.14)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price_promo.promo_code_errors` **supports** (ratio = 4.6)  
  _spec meaning: Promo-code error rate at least 3 times baseline, with a code end date in the alignment window_

**Ruled out**
- delivery_fee via `delivery_fee.stage_signature` (drop = 0.031)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0060: single, cause(s): payment_failure
Slice: beauty / web / tail | Headline (code-owned): checkout_completion down 21% (primary_failure_share) | Ruled out: price_promo
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `payment_failure.stage_signature` **supports** (drop = 0.21, p_value = 0.00016, start_within = 0.042)  
  _spec meaning: Checkout completion rate down at least 10% (p below 0.01), and checkout start rate within 8%_
- `payment_failure.route_failure_rate` **supports** (ratio = 5.0)  
  _spec meaning: Primary-route failure rate at least 2 times baseline, starting in the alignment window_

**Ruled out**
- price_promo via `price_promo.promo_code_errors` (deviation = 0.062)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0061: single, cause(s): ranking
Slice: apparel / android / head | Headline (code-owned): click_share down 47% (ranker_setting) | Ruled out: delivery_fee
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `ranking.change_in_log` **supports** (no numbers; logged change: ranker_config)  
  _spec meaning: A ranker_config change in the alignment window_
- `ranking.click_share_drop` **supports** (cart_within = 0.018, drop = 0.47, p_value = 0.0063)  
  _spec meaning: Click share down at least 10% (p below 0.01) and add-to-cart per click within 8%_
- `ranking.replay_quality_drop` **supports** (drop = 0.16)  
  _spec meaning: Average quality down at least 10% on the new settings_
- `ranking.config_diff_material` **supports** (change = 0.39)  
  _spec meaning: At least one setting changed by 25% or more_

**Ruled out**
- delivery_fee via `delivery_fee.stage_signature` (drop = 0.023)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0062: single, cause(s): price_promo
Slice: toys / ios / torso | Headline (code-owned): cart_per_click down 18% (promotion_coverage_multiplier) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `price.change_in_data` **supports** (coverage_drop = 0.61)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price.cart_per_click_drop` **supports** (click_within = 0.04, drop = 0.18)  
  _spec meaning: Add-to-cart per click down at least 10% and click share within 8%_
- `price_promo.promo_code_errors` **supports** (ratio = 3.9)  
  _spec meaning: Promo-code error rate at least 3 times baseline, with a code end date in the alignment window_

**Ruled out**
- ranking via `ranking.config_diff_material` (change = 0.0)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0063: inconclusive, cause(s): none confirmed
Slice: beauty / web / tail | Headline (code-owned): overall_kpi down 22% (none) | Ruled out: delivery_fee
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- none

**Ruled out**
- delivery_fee via `delivery_fee.stage_signature` (drop = 0.022)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0064: multi, cause(s): payment_failure, ranking
Slice: apparel / web / tail | Headline (code-owned): checkout_completion down 45% (primary_failure_share); click_share down 44% (ranker_setting) | Ruled out: inventory
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `payment_failure.stage_signature` **supports** (drop = 0.45, p_value = 0.0016, start_within = 0.03)  
  _spec meaning: Checkout completion rate down at least 10% (p below 0.01), and checkout start rate within 8%_
- `payment_failure.route_failure_rate` **supports** (ratio = 4.4)  
  _spec meaning: Primary-route failure rate at least 2 times baseline, starting in the alignment window_
- `ranking.click_share_drop` **supports** (cart_within = 0.027, drop = 0.44, p_value = 0.00083)  
  _spec meaning: Click share down at least 10% (p below 0.01) and add-to-cart per click within 8%_
- `ranking.change_in_log` **supports** (no numbers; logged change: ranker_config)  
  _spec meaning: A ranker_config change in the alignment window_

**Ruled out**
- inventory via `inventory.unavailable_rise` (rise_points = 0.0053)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0065: single, cause(s): traffic_mix
Slice: electronics / android / tail | Headline (code-owned): overall_kpi down 13% (android_share) | Ruled out: inventory
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `mix.mix_effect_share` **supports** (mix_share = 0.74, rate_share = 0.21)  
  _spec meaning: Mix share at least 60% and the rate effect at most 40% of the total change_
- `mix.segment_rates_flat` **supports** (fall = 0.057, p_value = 0.00014)  
  _spec meaning: Every segment with at least 15% of traffic is down less than 8%_

**Ruled out**
- inventory via `inventory.unavailable_rise` (rise_points = 0.0067)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0066: transient, cause(s): none confirmed
Slice: toys / ios / head | Headline (code-owned): overall_kpi down 11% (none) | Ruled out: n/a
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

## inc-0067: multi, cause(s): price_promo, traffic_mix
Slice: electronics / android / head | Headline (code-owned): checkout_completion down 34% (promo_code_order_share); overall_kpi down 11% (android_share) | Ruled out: inventory
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `price.change_in_data` **supports** (price_rise = 0.2)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price_promo.promo_code_errors` **supports** (ratio = 7.4)  
  _spec meaning: Promo-code error rate at least 3 times baseline, with a code end date in the alignment window_
- `price.cart_per_click_drop` **missing** (no numbers)  
  _spec meaning: Add-to-cart per click down less than 3%_
- `price.change_in_log` **supports** (no numbers; logged change: promotion)  
  _spec meaning: A price_list or promotion change in the window_
- `mix.mix_effect_share` **supports** (mix_share = 0.79, rate_share = 0.11)  
  _spec meaning: Mix share at least 60% and the rate effect at most 40% of the total change_
- `mix.segment_rates_flat` **supports** (fall = 0.052, p_value = 0.00091)  
  _spec meaning: Every segment with at least 15% of traffic is down less than 8%_
- `mix.campaign_in_log` **supports** (no numbers; logged change: campaign)  
  _spec meaning: A campaign entry in the window_

**Ruled out**
- inventory via `inventory.unavailable_rise` (rise_points = 0.0053)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0068: transient, cause(s): none confirmed
Slice: apparel / ios / head | Headline (code-owned): overall_kpi down 18% (none) | Ruled out: n/a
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

## inc-0069: single, cause(s): price_promo
Slice: toys / android / tail | Headline (code-owned): checkout_completion down 20% (promo_code_leave_share) | Ruled out: latency
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `price.change_in_data` **supports** (coverage_drop = 0.68)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price_promo.promo_code_errors` **supports** (ratio = 6.2)  
  _spec meaning: Promo-code error rate at least 3 times baseline, with a code end date in the alignment window_
- `price.cart_per_click_drop` **missing** (no numbers)  
  _spec meaning: Add-to-cart per click down less than 3%_

**Ruled out**
- latency via `latency.percentiles_rise` (p95_ratio = 1.12, timeout_ratio = 1.11)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0070: single, cause(s): latency
Slice: home / ios / torso | Headline (code-owned): click_share down 30% (slowdown_factor) | Ruled out: price_promo
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `latency.percentiles_rise` **supports** (p95_ratio = 2.3, timeout_rate = 0.0064)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `latency.drop_is_broad` **supports** (segment_share = 0.25)  
  _spec meaning: No single segment explains more than 50% of the shortfall_

**Ruled out**
- price_promo via `price_promo.promo_code_errors` (deviation = 0.087)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0071: single, cause(s): price_promo
Slice: home / ios / head | Headline (code-owned): checkout_completion down 24% (promo_code_leave_share) | Ruled out: latency
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `price.change_in_data` **supports** (coverage_drop = 0.67)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price_promo.promo_code_errors` **supports** (ratio = 6.3)  
  _spec meaning: Promo-code error rate at least 3 times baseline, with a code end date in the alignment window_
- `price.cart_per_click_drop` **missing** (no numbers)  
  _spec meaning: Add-to-cart per click down less than 3%_

**Ruled out**
- latency via `latency.percentiles_rise` (p95_ratio = 1.13, timeout_ratio = 1.33)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0072: single, cause(s): payment_failure
Slice: electronics / ios / head | Headline (code-owned): checkout_completion down 36% (primary_failure_share) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `payment_failure.stage_signature` **supports** (drop = 0.36, p_value = 0.0015, start_within = 0.023)  
  _spec meaning: Checkout completion rate down at least 10% (p below 0.01), and checkout start rate within 8%_
- `payment_failure.route_failure_rate` **supports** (ratio = 4.1)  
  _spec meaning: Primary-route failure rate at least 2 times baseline, starting in the alignment window_

**Ruled out**
- ranking via `ranking.config_diff_material` (change = 0.0)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0073: single, cause(s): latency
Slice: electronics / android / tail | Headline (code-owned): click_share down 24% (slowdown_factor) | Ruled out: delivery_fee
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `latency.percentiles_rise` **supports** (p95_ratio = 2.6, timeout_rate = 0.0098, timeout_ratio = 4.1)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `latency.drop_is_broad` **supports** (segment_share = 0.3)  
  _spec meaning: No single segment explains more than 50% of the shortfall_

**Ruled out**
- delivery_fee via `delivery_fee.stage_signature` (drop = 0.021)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0074: single, cause(s): price_promo
Slice: home / android / tail | Headline (code-owned): checkout_completion down 24% (promo_code_leave_share) | Ruled out: delivery_fee
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `price.change_in_data` **supports** (coverage_drop = 0.99)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price_promo.promo_code_errors` **supports** (ratio = 7.3)  
  _spec meaning: Promo-code error rate at least 3 times baseline, with a code end date in the alignment window_
- `price.cart_per_click_drop` **missing** (no numbers)  
  _spec meaning: Add-to-cart per click down less than 3%_

**Ruled out**
- delivery_fee via `delivery_fee.stage_signature` (drop = 0.017)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0075: single, cause(s): latency
Slice: beauty / android / tail | Headline (code-owned): click_share down 43% (slowdown_factor) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `latency.percentiles_rise` **supports** (p95_ratio = 2.8, timeout_rate = 0.0091)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `latency.drop_is_broad` **supports** (segment_share = 0.2)  
  _spec meaning: No single segment explains more than 50% of the shortfall_

**Ruled out**
- ranking via `ranking.config_diff_material` (change = 0.0)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0076: multi, cause(s): delivery_fee, traffic_mix
Slice: toys / ios / tail | Headline (code-owned): checkout_start down 39% (delivery_fee); overall_kpi down 11% (tail_share) | Ruled out: payment_failure
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `delivery_fee.stage_signature` **supports** (drop = 0.39, other_stages_within = 0.048, p_value = 0.00051)  
  _spec meaning: Checkout start rate down at least 10% (p below 0.01), and click share and add-to-cart per click each within 8%_
- `delivery_fee.policy_change_in_log` **supports** (no numbers; logged change: shipping_policy)  
  _spec meaning: A shipping_policy change in the alignment window_
- `delivery_fee.fee_material` **supports** (raise = 0.46)  
  _spec meaning: The threshold or the fee raised by 25% or more_
- `mix.mix_effect_share` **supports** (mix_share = 0.7, rate_share = 0.26)  
  _spec meaning: Mix share at least 60% and the rate effect at most 40% of the total change_
- `mix.segment_rates_flat` **supports** (fall = 0.059, p_value = 0.00082)  
  _spec meaning: Every segment with at least 15% of traffic is down less than 8%_

**Ruled out**
- payment_failure via `payment_failure.route_failure_rate` (deviation = 0.093)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0077: single, cause(s): latency
Slice: toys / web / torso | Headline (code-owned): click_share down 47% (slowdown_factor) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `latency.percentiles_rise` **supports** (p95_ratio = 2.8, timeout_rate = 0.01, timeout_ratio = 5.8)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `latency.drop_is_broad` **supports** (segment_share = 0.24)  
  _spec meaning: No single segment explains more than 50% of the shortfall_

**Ruled out**
- ranking via `ranking.replay_quality_drop` (change = 0.021)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0078: single, cause(s): ranking
Slice: apparel / web / tail | Headline (code-owned): click_share down 19% (ranker_setting) | Ruled out: latency
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `ranking.change_in_log` **supports** (no numbers; logged change: ranker_config)  
  _spec meaning: A ranker_config change in the alignment window_
- `ranking.click_share_drop` **supports** (cart_within = 0.018, drop = 0.19, p_value = 0.00037)  
  _spec meaning: Click share down at least 10% (p below 0.01) and add-to-cart per click within 8%_
- `ranking.replay_quality_drop` **supports** (drop = 0.17)  
  _spec meaning: Average quality down at least 10% on the new settings_

**Ruled out**
- latency via `latency.percentiles_rise` (p95_ratio = 1.12, timeout_ratio = 1.18)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0079: single, cause(s): price_promo
Slice: electronics / web / head | Headline (code-owned): checkout_completion down 31% (promo_code_order_share) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `price.change_in_data` **supports** (coverage_drop = 0.99)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price_promo.promo_code_errors` **supports** (ratio = 5.0)  
  _spec meaning: Promo-code error rate at least 3 times baseline, with a code end date in the alignment window_
- `price.cart_per_click_drop` **missing** (no numbers)  
  _spec meaning: Add-to-cart per click down less than 3%_

**Ruled out**
- ranking via `ranking.config_diff_material` (change = 0.0)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0080: single, cause(s): inventory
Slice: apparel / android / head | Headline (code-owned): cart_per_click down 16% (unavailable_share) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `inventory.unavailable_rise` **supports** (ratio = 4.8, rise_points = 0.066)  
  _spec meaning: Unavailable share in the affected categories up at least 5 points and at least 2 times baseline, rise started in the window_
- `inventory.cart_per_click_drop` **supports** (drop = 0.16)  
  _spec meaning: Add-to-cart per click down at least 10%_
- `inventory.top_items_unavailable` **supports** (share = 0.53)  
  _spec meaning: At least 15% of the baseline top-100 clicked items unavailable_

**Ruled out**
- ranking via `ranking.config_diff_material` (change = 0.0)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0081: multi, cause(s): payment_failure, ranking
Slice: beauty / ios / torso | Headline (code-owned): checkout_completion down 41% (primary_failure_share); click_share down 12% (ranker_setting) | Ruled out: latency
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `payment_failure.stage_signature` **supports** (drop = 0.41, p_value = 0.0057, start_within = 0.038)  
  _spec meaning: Checkout completion rate down at least 10% (p below 0.01), and checkout start rate within 8%_
- `payment_failure.route_failure_rate` **supports** (ratio = 4.2)  
  _spec meaning: Primary-route failure rate at least 2 times baseline, starting in the alignment window_
- `ranking.change_in_log` **supports** (no numbers; logged change: ranker_config)  
  _spec meaning: A ranker_config change in the alignment window_
- `ranking.click_share_drop` **supports** (cart_within = 0.018, drop = 0.12, p_value = 0.00057)  
  _spec meaning: Click share down at least 10% (p below 0.01) and add-to-cart per click within 8%_

**Ruled out**
- latency via `latency.percentiles_rise` (p95_ratio = 1.02, timeout_ratio = 1.41)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0082: inconclusive, cause(s): none confirmed
Slice: home / android / tail | Headline (code-owned): overall_kpi down 24% (none) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- none

**Ruled out**
- ranking via `ranking.config_diff_material` (change = 0.0)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0083: multi, cause(s): inventory, traffic_mix
Slice: home / ios / tail | Headline (code-owned): cart_per_click down 20% (unavailable_share); overall_kpi down 15% (tail_share) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `inventory.unavailable_rise` **supports** (ratio = 4.5, rise_points = 0.091)  
  _spec meaning: Unavailable share in the affected categories up at least 5 points and at least 2 times baseline, rise started in the window_
- `inventory.cart_per_click_drop` **supports** (drop = 0.2)  
  _spec meaning: Add-to-cart per click down at least 10%_
- `mix.mix_effect_share` **supports** (mix_share = 0.8, rate_share = 0.28)  
  _spec meaning: Mix share at least 60% and the rate effect at most 40% of the total change_

**Ruled out**
- ranking via `ranking.replay_quality_drop` (change = 0.013)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0084: single, cause(s): traffic_mix
Slice: toys / ios / tail | Headline (code-owned): overall_kpi down 26% (tail_share) | Ruled out: delivery_fee
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `mix.mix_effect_share` **supports** (mix_share = 0.74, rate_share = 0.094)  
  _spec meaning: Mix share at least 60% and the rate effect at most 40% of the total change_
- `mix.segment_rates_flat` **supports** (fall = 0.045, p_value = 0.00091)  
  _spec meaning: Every segment with at least 15% of traffic is down less than 8%_

**Ruled out**
- delivery_fee via `delivery_fee.stage_signature` (drop = 0.037)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0085: single, cause(s): traffic_mix
Slice: apparel / ios / tail | Headline (code-owned): overall_kpi down 22% (tail_share) | Ruled out: payment_failure
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `mix.mix_effect_share` **supports** (mix_share = 0.86, rate_share = 0.2)  
  _spec meaning: Mix share at least 60% and the rate effect at most 40% of the total change_
- `mix.segment_rates_flat` **supports** (fall = 0.027, p_value = 0.0043)  
  _spec meaning: Every segment with at least 15% of traffic is down less than 8%_

**Ruled out**
- payment_failure via `payment_failure.route_failure_rate` (deviation = 0.16)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0086: single, cause(s): latency
Slice: electronics / web / head | Headline (code-owned): click_share down 14% (slowdown_factor) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `latency.percentiles_rise` **supports** (p95_ratio = 3.0, timeout_rate = 0.012)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `latency.drop_is_broad` **supports** (segment_share = 0.36)  
  _spec meaning: No single segment explains more than 50% of the shortfall_

**Ruled out**
- ranking via `ranking.config_diff_material` (change = 0.0)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0087: single, cause(s): delivery_fee
Slice: home / ios / head | Headline (code-owned): checkout_start down 24% (delivery_fee) | Ruled out: payment_failure
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `delivery_fee.stage_signature` **supports** (drop = 0.24, other_stages_within = 0.052, p_value = 0.0004)  
  _spec meaning: Checkout start rate down at least 10% (p below 0.01), and click share and add-to-cart per click each within 8%_
- `delivery_fee.policy_change_in_log` **supports** (no numbers; logged change: shipping_policy)  
  _spec meaning: A shipping_policy change in the alignment window_
- `delivery_fee.fee_material` **supports** (raise = 0.41)  
  _spec meaning: The threshold or the fee raised by 25% or more_

**Ruled out**
- payment_failure via `payment_failure.route_failure_rate` (deviation = 0.078)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0088: single, cause(s): inventory
Slice: electronics / web / torso | Headline (code-owned): cart_per_click down 17% (unavailable_share) | Ruled out: delivery_fee
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `inventory.unavailable_rise` **supports** (ratio = 3.0, rise_points = 0.082)  
  _spec meaning: Unavailable share in the affected categories up at least 5 points and at least 2 times baseline, rise started in the window_
- `inventory.top_items_unavailable` **supports** (share = 0.4)  
  _spec meaning: At least 15% of the baseline top-100 clicked items unavailable_
- `inventory.cart_per_click_drop` **supports** (drop = 0.17)  
  _spec meaning: Add-to-cart per click down at least 10%_

**Ruled out**
- delivery_fee via `delivery_fee.stage_signature` (drop = 0.024)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0089: single, cause(s): traffic_mix
Slice: home / android / tail | Headline (code-owned): overall_kpi down 12% (android_share) | Ruled out: inventory
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `mix.mix_effect_share` **supports** (mix_share = 0.84, rate_share = 0.13)  
  _spec meaning: Mix share at least 60% and the rate effect at most 40% of the total change_
- `mix.segment_rates_flat` **supports** (fall = 0.037, p_value = 6.6e-05)  
  _spec meaning: Every segment with at least 15% of traffic is down less than 8%_

**Ruled out**
- inventory via `inventory.unavailable_rise` (rise_points = 0.0027)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0090: inconclusive, cause(s): none confirmed
Slice: toys / ios / tail | Headline (code-owned): overall_kpi down 32% (none) | Ruled out: traffic_mix
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- none

**Ruled out**
- traffic_mix via `mix.mix_effect_share` (mix_share = 0.055)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0091: inconclusive, cause(s): none confirmed
Slice: home / android / tail | Headline (code-owned): overall_kpi down 31% (none) | Ruled out: delivery_fee
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- none

**Ruled out**
- delivery_fee via `delivery_fee.stage_signature` (drop = 0.022)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0092: inconclusive, cause(s): none confirmed
Slice: home / ios / head | Headline (code-owned): overall_kpi down 24% (none) | Ruled out: traffic_mix
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- none

**Ruled out**
- traffic_mix via `mix.mix_effect_share` (mix_share = 0.12)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0093: multi, cause(s): inventory, latency
Slice: electronics / android / torso | Headline (code-owned): cart_per_click down 26% (unavailable_share); click_share down 19% (slowdown_factor) | Ruled out: delivery_fee
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `inventory.unavailable_rise` **supports** (ratio = 4.8, rise_points = 0.097)  
  _spec meaning: Unavailable share in the affected categories up at least 5 points and at least 2 times baseline, rise started in the window_
- `inventory.cart_per_click_drop` **supports** (drop = 0.26)  
  _spec meaning: Add-to-cart per click down at least 10%_
- `latency.percentiles_rise` **supports** (p95_ratio = 2.4, timeout_rate = 0.011, timeout_ratio = 7.4)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `latency.drop_is_broad` **supports** (segment_share = 0.22)  
  _spec meaning: No single segment explains more than 50% of the shortfall_

**Ruled out**
- delivery_fee via `delivery_fee.stage_signature` (drop = 0.011)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0094: single, cause(s): ranking
Slice: apparel / android / head | Headline (code-owned): click_share down 47% (ranker_setting) | Ruled out: inventory
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `ranking.change_in_log` **supports** (no numbers; logged change: ranker_config)  
  _spec meaning: A ranker_config change in the alignment window_
- `ranking.click_share_drop` **supports** (cart_within = 0.044, drop = 0.47, p_value = 0.00056)  
  _spec meaning: Click share down at least 10% (p below 0.01) and add-to-cart per click within 8%_
- `ranking.replay_quality_drop` **supports** (drop = 0.21)  
  _spec meaning: Average quality down at least 10% on the new settings_

**Ruled out**
- inventory via `inventory.unavailable_rise` (rise_points = 0.0039)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0095: inconclusive, cause(s): none confirmed
Slice: apparel / web / torso | Headline (code-owned): overall_kpi down 24% (none) | Ruled out: payment_failure
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- none

**Ruled out**
- payment_failure via `payment_failure.stage_signature` (drop = 0.029)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0096: single, cause(s): traffic_mix
Slice: beauty / android / tail | Headline (code-owned): overall_kpi down 13% (android_share) | Ruled out: delivery_fee
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `mix.mix_effect_share` **supports** (mix_share = 0.8, rate_share = 0.27)  
  _spec meaning: Mix share at least 60% and the rate effect at most 40% of the total change_
- `mix.segment_rates_flat` **supports** (fall = 0.027, p_value = 0.00025)  
  _spec meaning: Every segment with at least 15% of traffic is down less than 8%_

**Ruled out**
- delivery_fee via `delivery_fee.stage_signature` (drop = 0.019)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0097: single, cause(s): payment_failure
Slice: home / ios / tail | Headline (code-owned): checkout_completion down 36% (primary_failure_share) | Ruled out: latency
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `payment_failure.stage_signature` **supports** (drop = 0.36, p_value = 0.00048, start_within = 0.043)  
  _spec meaning: Checkout completion rate down at least 10% (p below 0.01), and checkout start rate within 8%_
- `payment_failure.route_failure_rate` **supports** (ratio = 4.4)  
  _spec meaning: Primary-route failure rate at least 2 times baseline, starting in the alignment window_

**Ruled out**
- latency via `latency.percentiles_rise` (p95_ratio = 1.13, timeout_ratio = 1.16)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0098: single, cause(s): traffic_mix
Slice: home / ios / tail | Headline (code-owned): overall_kpi down 23% (tail_share) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `mix.mix_effect_share` **supports** (mix_share = 0.76, rate_share = 0.21)  
  _spec meaning: Mix share at least 60% and the rate effect at most 40% of the total change_
- `mix.segment_rates_flat` **supports** (fall = 0.04, p_value = 0.00013)  
  _spec meaning: Every segment with at least 15% of traffic is down less than 8%_

**Ruled out**
- ranking via `ranking.click_share_drop` (drop = 0.026)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0099: single, cause(s): ranking
Slice: apparel / ios / tail | Headline (code-owned): click_share down 40% (ranker_setting) | Ruled out: traffic_mix
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `ranking.change_in_log` **supports** (no numbers; logged change: ranker_config)  
  _spec meaning: A ranker_config change in the alignment window_
- `ranking.click_share_drop` **supports** (cart_within = 0.044, drop = 0.4, p_value = 0.0036)  
  _spec meaning: Click share down at least 10% (p below 0.01) and add-to-cart per click within 8%_
- `ranking.replay_quality_drop` **supports** (drop = 0.25)  
  _spec meaning: Average quality down at least 10% on the new settings_
- `ranking.config_diff_material` **supports** (change = 0.53)  
  _spec meaning: At least one setting changed by 25% or more_

**Ruled out**
- traffic_mix via `mix.mix_effect_share` (mix_share = 0.056)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0100: false_lead, cause(s): payment_failure
Slice: electronics / ios / head | Headline (code-owned): checkout_completion down 16% (primary_failure_share) | Ruled out: latency
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `payment_failure.stage_signature` **supports** (drop = 0.16, p_value = 0.00013, start_within = 0.05)  
  _spec meaning: Checkout completion rate down at least 10% (p below 0.01), and checkout start rate within 8%_
- `payment_failure.route_failure_rate` **supports** (ratio = 3.9)  
  _spec meaning: Primary-route failure rate at least 2 times baseline, starting in the alignment window_

**Ruled out**
- latency via `latency.percentiles_rise` (p95_ratio = 1.1, timeout_ratio = 1.17)

**Decoy**: deploy: "Updated search indexing service to improve data consistency across all regions, including minor bug fixes." (300 min before onset)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0101: single, cause(s): inventory
Slice: toys / android / head | Headline (code-owned): cart_per_click down 18% (unavailable_share) | Ruled out: latency
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `inventory.unavailable_rise` **supports** (ratio = 2.9, rise_points = 0.11)  
  _spec meaning: Unavailable share in the affected categories up at least 5 points and at least 2 times baseline, rise started in the window_
- `inventory.cart_per_click_drop` **supports** (drop = 0.18)  
  _spec meaning: Add-to-cart per click down at least 10%_
- `inventory.top_items_unavailable` **supports** (share = 0.77)  
  _spec meaning: At least 15% of the baseline top-100 clicked items unavailable_

**Ruled out**
- latency via `latency.percentiles_rise` (p95_ratio = 1.07, timeout_ratio = 1.2)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0102: multi, cause(s): payment_failure, ranking
Slice: beauty / web / tail | Headline (code-owned): checkout_completion down 31% (primary_failure_share); click_share down 11% (ranker_setting) | Ruled out: traffic_mix
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `payment_failure.stage_signature` **supports** (drop = 0.31, p_value = 0.00034, start_within = 0.017)  
  _spec meaning: Checkout completion rate down at least 10% (p below 0.01), and checkout start rate within 8%_
- `payment_failure.route_failure_rate` **supports** (ratio = 2.8)  
  _spec meaning: Primary-route failure rate at least 2 times baseline, starting in the alignment window_
- `ranking.change_in_log` **supports** (no numbers; logged change: ranker_config)  
  _spec meaning: A ranker_config change in the alignment window_
- `ranking.click_share_drop` **supports** (cart_within = 0.05, drop = 0.11, p_value = 0.00095)  
  _spec meaning: Click share down at least 10% (p below 0.01) and add-to-cart per click within 8%_

**Ruled out**
- traffic_mix via `mix.mix_effect_share` (mix_share = 0.17)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0103: single, cause(s): ranking
Slice: home / android / head | Headline (code-owned): click_share down 45% (ranker_setting) | Ruled out: price_promo
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `ranking.change_in_log` **supports** (no numbers; logged change: ranker_config)  
  _spec meaning: A ranker_config change in the alignment window_
- `ranking.click_share_drop` **supports** (cart_within = 0.033, drop = 0.45, p_value = 0.00033)  
  _spec meaning: Click share down at least 10% (p below 0.01) and add-to-cart per click within 8%_
- `ranking.replay_quality_drop` **supports** (drop = 0.15)  
  _spec meaning: Average quality down at least 10% on the new settings_

**Ruled out**
- price_promo via `price_promo.promo_code_errors` (deviation = 0.049)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0104: single, cause(s): traffic_mix
Slice: home / android / torso | Headline (code-owned): overall_kpi down 22% (android_share) | Ruled out: price_promo
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `mix.mix_effect_share` **supports** (mix_share = 0.76, rate_share = 0.092)  
  _spec meaning: Mix share at least 60% and the rate effect at most 40% of the total change_
- `mix.segment_rates_flat` **supports** (fall = 0.063, p_value = 0.0017)  
  _spec meaning: Every segment with at least 15% of traffic is down less than 8%_

**Ruled out**
- price_promo via `price_promo.promo_code_errors` (deviation = 0.13)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0105: single, cause(s): price_promo
Slice: electronics / web / tail | Headline (code-owned): cart_per_click down 13% (price_multiplier) | Ruled out: inventory
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `price.change_in_data` **supports** (coverage_drop = 0.69)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price.cart_per_click_drop` **supports** (click_within = 0.033, drop = 0.13)  
  _spec meaning: Add-to-cart per click down at least 10% and click share within 8%_

**Ruled out**
- inventory via `inventory.unavailable_rise` (rise_points = 0.0045)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0106: inconclusive, cause(s): none confirmed
Slice: home / web / tail | Headline (code-owned): overall_kpi down 29% (none) | Ruled out: latency
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- none

**Ruled out**
- latency via `latency.percentiles_rise` (p95_ratio = 1.06, timeout_ratio = 1.15)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0107: single, cause(s): payment_failure
Slice: toys / web / tail | Headline (code-owned): checkout_completion down 23% (primary_failure_share) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `payment_failure.stage_signature` **supports** (drop = 0.23, p_value = 0.00094, start_within = 0.046)  
  _spec meaning: Checkout completion rate down at least 10% (p below 0.01), and checkout start rate within 8%_
- `payment_failure.route_failure_rate` **supports** (ratio = 4.2)  
  _spec meaning: Primary-route failure rate at least 2 times baseline, starting in the alignment window_

**Ruled out**
- ranking via `ranking.config_diff_material` (change = 0.0)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0108: single, cause(s): ranking
Slice: beauty / web / torso | Headline (code-owned): click_share down 35% (ranker_setting) | Ruled out: price_promo
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `ranking.change_in_log` **supports** (no numbers; logged change: ranker_config)  
  _spec meaning: A ranker_config change in the alignment window_
- `ranking.click_share_drop` **supports** (cart_within = 0.031, drop = 0.35, p_value = 0.0011)  
  _spec meaning: Click share down at least 10% (p below 0.01) and add-to-cart per click within 8%_
- `ranking.replay_quality_drop` **supports** (drop = 0.14)  
  _spec meaning: Average quality down at least 10% on the new settings_

**Ruled out**
- price_promo via `price_promo.promo_code_errors` (deviation = 0.096)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0109: inconclusive, cause(s): none confirmed
Slice: toys / web / torso | Headline (code-owned): overall_kpi down 24% (none) | Ruled out: inventory
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- none

**Ruled out**
- inventory via `inventory.unavailable_rise` (rise_points = 0.006)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0110: single, cause(s): delivery_fee
Slice: electronics / web / tail | Headline (code-owned): checkout_start down 40% (free_delivery_threshold) | Ruled out: inventory
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `delivery_fee.stage_signature` **supports** (drop = 0.4, other_stages_within = 0.038, p_value = 0.00019)  
  _spec meaning: Checkout start rate down at least 10% (p below 0.01), and click share and add-to-cart per click each within 8%_
- `delivery_fee.policy_change_in_log` **supports** (no numbers; logged change: shipping_policy)  
  _spec meaning: A shipping_policy change in the alignment window_
- `delivery_fee.fee_material` **supports** (raise = 0.55)  
  _spec meaning: The threshold or the fee raised by 25% or more_

**Ruled out**
- inventory via `inventory.unavailable_rise` (rise_points = 0.0027)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0111: single, cause(s): inventory
Slice: toys / android / torso | Headline (code-owned): cart_per_click down 40% (unavailable_share) | Ruled out: delivery_fee
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `inventory.unavailable_rise` **supports** (ratio = 2.5, rise_points = 0.11)  
  _spec meaning: Unavailable share in the affected categories up at least 5 points and at least 2 times baseline, rise started in the window_
- `inventory.cart_per_click_drop` **supports** (drop = 0.4)  
  _spec meaning: Add-to-cart per click down at least 10%_

**Ruled out**
- delivery_fee via `delivery_fee.stage_signature` (drop = 0.011)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0112: multi, cause(s): latency, ranking
Slice: beauty / web / torso | Headline (code-owned): click_share down 40% (slowdown_factor) | Ruled out: price_promo
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `latency.percentiles_rise` **supports** (p95_ratio = 3.2, timeout_rate = 0.0084, timeout_ratio = 5.5)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `latency.drop_is_broad` **supports** (segment_share = 0.15)  
  _spec meaning: No single segment explains more than 50% of the shortfall_
- `ranking.change_in_log` **supports** (no numbers; logged change: ranker_config)  
  _spec meaning: A ranker_config change in the alignment window_
- `ranking.click_share_drop` **supports** (cart_within = 0.03, drop = 0.4, p_value = 0.00015)  
  _spec meaning: Click share down at least 10% (p below 0.01) and add-to-cart per click within 8%_
- `ranking.replay_quality_drop` **supports** (drop = 0.21)  
  _spec meaning: Average quality down at least 10% on the new settings_

**Ruled out**
- price_promo via `price_promo.promo_code_errors` (deviation = 0.09)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0113: inconclusive, cause(s): none confirmed
Slice: toys / ios / head | Headline (code-owned): overall_kpi down 38% (none) | Ruled out: inventory
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- none

**Ruled out**
- inventory via `inventory.unavailable_rise` (rise_points = 0.0036)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0114: single, cause(s): inventory
Slice: electronics / ios / tail | Headline (code-owned): cart_per_click down 28% (unavailable_share) | Ruled out: latency
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `inventory.unavailable_rise` **supports** (ratio = 4.7, rise_points = 0.08)  
  _spec meaning: Unavailable share in the affected categories up at least 5 points and at least 2 times baseline, rise started in the window_
- `inventory.top_items_unavailable` **supports** (share = 0.7)  
  _spec meaning: At least 15% of the baseline top-100 clicked items unavailable_
- `inventory.cart_per_click_drop` **supports** (drop = 0.28)  
  _spec meaning: Add-to-cart per click down at least 10%_

**Ruled out**
- latency via `latency.percentiles_rise` (p95_ratio = 1.07, timeout_ratio = 1.1)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0115: false_lead, cause(s): payment_failure
Slice: toys / web / head | Headline (code-owned): checkout_completion down 22% (primary_failure_share) | Ruled out: latency
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `payment_failure.stage_signature` **supports** (drop = 0.22, p_value = 0.0016, start_within = 0.021)  
  _spec meaning: Checkout completion rate down at least 10% (p below 0.01), and checkout start rate within 8%_
- `payment_failure.route_failure_rate` **supports** (ratio = 3.1)  
  _spec meaning: Primary-route failure rate at least 2 times baseline, starting in the alignment window_

**Ruled out**
- latency via `latency.percentiles_rise` (p95_ratio = 1.12, timeout_ratio = 1.1)

**Decoy**: deploy: "Updated core search service, including minor UI adjustments and performance optimizations for specific query types." (321 min before onset)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0116: single, cause(s): payment_failure
Slice: electronics / web / tail | Headline (code-owned): checkout_completion down 16% (primary_failure_share) | Ruled out: traffic_mix
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `payment_failure.stage_signature` **supports** (drop = 0.16, p_value = 0.004, start_within = 0.031)  
  _spec meaning: Checkout completion rate down at least 10% (p below 0.01), and checkout start rate within 8%_
- `payment_failure.route_failure_rate` **supports** (ratio = 2.5)  
  _spec meaning: Primary-route failure rate at least 2 times baseline, starting in the alignment window_

**Ruled out**
- traffic_mix via `mix.mix_effect_share` (mix_share = 0.2)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0117: multi, cause(s): inventory, latency
Slice: apparel / android / head | Headline (code-owned): cart_per_click down 12% (unavailable_share); click_share down 12% (slowdown_factor) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `inventory.unavailable_rise` **supports** (ratio = 2.8, rise_points = 0.065)  
  _spec meaning: Unavailable share in the affected categories up at least 5 points and at least 2 times baseline, rise started in the window_
- `inventory.top_items_unavailable` **supports** (share = 0.67)  
  _spec meaning: At least 15% of the baseline top-100 clicked items unavailable_
- `inventory.cart_per_click_drop` **supports** (drop = 0.12)  
  _spec meaning: Add-to-cart per click down at least 10%_
- `latency.percentiles_rise` **supports** (p95_ratio = 1.9, timeout_rate = 0.0087, timeout_ratio = 4.7)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `latency.drop_is_broad` **supports** (segment_share = 0.19)  
  _spec meaning: No single segment explains more than 50% of the shortfall_

**Ruled out**
- ranking via `ranking.config_diff_material` (change = 0.0)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0118: single, cause(s): ranking
Slice: toys / web / tail | Headline (code-owned): click_share down 24% (ranker_setting) | Ruled out: traffic_mix
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `ranking.change_in_log` **supports** (no numbers; logged change: ranker_config)  
  _spec meaning: A ranker_config change in the alignment window_
- `ranking.click_share_drop` **supports** (cart_within = 0.033, drop = 0.24, p_value = 0.00083)  
  _spec meaning: Click share down at least 10% (p below 0.01) and add-to-cart per click within 8%_
- `ranking.replay_quality_drop` **supports** (drop = 0.13)  
  _spec meaning: Average quality down at least 10% on the new settings_

**Ruled out**
- traffic_mix via `mix.mix_effect_share` (mix_share = 0.2)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0119: single, cause(s): payment_failure
Slice: toys / web / tail | Headline (code-owned): checkout_completion down 30% (primary_failure_share) | Ruled out: latency
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `payment_failure.stage_signature` **supports** (drop = 0.3, p_value = 0.004, start_within = 0.039)  
  _spec meaning: Checkout completion rate down at least 10% (p below 0.01), and checkout start rate within 8%_
- `payment_failure.route_failure_rate` **supports** (ratio = 2.8)  
  _spec meaning: Primary-route failure rate at least 2 times baseline, starting in the alignment window_

**Ruled out**
- latency via `latency.percentiles_rise` (p95_ratio = 1.13, timeout_ratio = 1.34)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0120: single, cause(s): ranking
Slice: apparel / ios / tail | Headline (code-owned): click_share down 17% (ranker_setting) | Ruled out: payment_failure
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `ranking.change_in_log` **supports** (no numbers; logged change: ranker_config)  
  _spec meaning: A ranker_config change in the alignment window_
- `ranking.click_share_drop` **supports** (cart_within = 0.058, drop = 0.17, p_value = 0.00017)  
  _spec meaning: Click share down at least 10% (p below 0.01) and add-to-cart per click within 8%_
- `ranking.replay_quality_drop` **supports** (drop = 0.25)  
  _spec meaning: Average quality down at least 10% on the new settings_

**Ruled out**
- payment_failure via `payment_failure.stage_signature` (drop = 0.039)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0121: inconclusive, cause(s): none confirmed
Slice: apparel / ios / tail | Headline (code-owned): overall_kpi down 47% (none) | Ruled out: delivery_fee
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- none

**Ruled out**
- delivery_fee via `delivery_fee.stage_signature` (drop = 0.038)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0122: inconclusive, cause(s): none confirmed
Slice: beauty / web / tail | Headline (code-owned): overall_kpi down 24% (none) | Ruled out: price_promo
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- none

**Ruled out**
- price_promo via `price_promo.promo_code_errors` (deviation = 0.072)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0123: transient, cause(s): none confirmed
Slice: home / ios / torso | Headline (code-owned): overall_kpi down 11% (none) | Ruled out: n/a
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

## inc-0124: inconclusive, cause(s): none confirmed
Slice: electronics / ios / tail | Headline (code-owned): overall_kpi down 36% (none) | Ruled out: payment_failure
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- none

**Ruled out**
- payment_failure via `payment_failure.stage_signature` (drop = 0.035)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0125: multi, cause(s): delivery_fee, payment_failure
Slice: beauty / ios / torso | Headline (code-owned): checkout_start down 15% (free_delivery_threshold); checkout_completion down 15% (primary_failure_share) | Ruled out: traffic_mix
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `delivery_fee.stage_signature` **supports** (drop = 0.15, other_stages_within = 0.059, p_value = 0.0025)  
  _spec meaning: Checkout start rate down at least 10% (p below 0.01), and click share and add-to-cart per click each within 8%_
- `delivery_fee.policy_change_in_log` **supports** (no numbers; logged change: shipping_policy)  
  _spec meaning: A shipping_policy change in the alignment window_
- `delivery_fee.fee_material` **supports** (raise = 0.43)  
  _spec meaning: The threshold or the fee raised by 25% or more_
- `payment_failure.stage_signature` **supports** (drop = 0.15, p_value = 0.0042, start_within = 0.017)  
  _spec meaning: Checkout completion rate down at least 10% (p below 0.01), and checkout start rate within 8%_
- `payment_failure.route_failure_rate` **supports** (ratio = 4.3)  
  _spec meaning: Primary-route failure rate at least 2 times baseline, starting in the alignment window_

**Ruled out**
- traffic_mix via `mix.mix_effect_share` (mix_share = 0.069)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0126: single, cause(s): latency
Slice: electronics / web / tail | Headline (code-owned): click_share down 24% (slowdown_factor) | Ruled out: price_promo
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `latency.percentiles_rise` **supports** (p95_ratio = 3.5, timeout_rate = 0.0063, timeout_ratio = 4.7)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `latency.drop_is_broad` **supports** (segment_share = 0.22)  
  _spec meaning: No single segment explains more than 50% of the shortfall_
- `latency.deploy_in_log` **supports** (no numbers; logged change: deploy)  
  _spec meaning: A search-service deploy in the window_

**Ruled out**
- price_promo via `price_promo.promo_code_errors` (deviation = 0.11)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0127: single, cause(s): inventory
Slice: toys / android / torso | Headline (code-owned): cart_per_click down 40% (unavailable_share) | Ruled out: traffic_mix
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `inventory.unavailable_rise` **supports** (ratio = 2.4, rise_points = 0.11)  
  _spec meaning: Unavailable share in the affected categories up at least 5 points and at least 2 times baseline, rise started in the window_
- `inventory.top_items_unavailable` **supports** (share = 0.44)  
  _spec meaning: At least 15% of the baseline top-100 clicked items unavailable_
- `inventory.cart_per_click_drop` **supports** (drop = 0.4)  
  _spec meaning: Add-to-cart per click down at least 10%_

**Ruled out**
- traffic_mix via `mix.mix_effect_share` (mix_share = 0.2)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0128: single, cause(s): ranking
Slice: beauty / web / torso | Headline (code-owned): click_share down 50% (ranker_setting) | Ruled out: price_promo
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `ranking.change_in_log` **supports** (no numbers; logged change: ranker_config)  
  _spec meaning: A ranker_config change in the alignment window_
- `ranking.click_share_drop` **supports** (cart_within = 0.053, drop = 0.5, p_value = 0.0022)  
  _spec meaning: Click share down at least 10% (p below 0.01) and add-to-cart per click within 8%_
- `ranking.replay_quality_drop` **supports** (drop = 0.17)  
  _spec meaning: Average quality down at least 10% on the new settings_

**Ruled out**
- price_promo via `price_promo.promo_code_errors` (deviation = 0.09)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0129: single, cause(s): inventory
Slice: electronics / web / tail | Headline (code-owned): cart_per_click down 29% (unavailable_share) | Ruled out: price_promo
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `inventory.unavailable_rise` **supports** (ratio = 3.0, rise_points = 0.09)  
  _spec meaning: Unavailable share in the affected categories up at least 5 points and at least 2 times baseline, rise started in the window_
- `inventory.cart_per_click_drop` **supports** (drop = 0.29)  
  _spec meaning: Add-to-cart per click down at least 10%_

**Ruled out**
- price_promo via `price_promo.promo_code_errors` (deviation = 0.1)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0130: single, cause(s): latency
Slice: beauty / web / head | Headline (code-owned): click_share down 12% (slowdown_factor) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `latency.percentiles_rise` **supports** (p95_ratio = 3.7, timeout_rate = 0.0064)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `latency.drop_is_broad` **supports** (segment_share = 0.24)  
  _spec meaning: No single segment explains more than 50% of the shortfall_

**Ruled out**
- ranking via `ranking.config_diff_material` (change = 0.0)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0131: single, cause(s): traffic_mix
Slice: beauty / web / tail | Headline (code-owned): overall_kpi down 19% (tail_share) | Ruled out: delivery_fee
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `mix.mix_effect_share` **supports** (mix_share = 0.75, rate_share = 0.081)  
  _spec meaning: Mix share at least 60% and the rate effect at most 40% of the total change_
- `mix.segment_rates_flat` **supports** (fall = 0.023, p_value = 0.0012)  
  _spec meaning: Every segment with at least 15% of traffic is down less than 8%_

**Ruled out**
- delivery_fee via `delivery_fee.stage_signature` (drop = 0.035)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0132: inconclusive, cause(s): none confirmed
Slice: toys / android / tail | Headline (code-owned): overall_kpi down 50% (none) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- none

**Ruled out**
- ranking via `ranking.config_diff_material` (change = 0.0)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0133: single, cause(s): payment_failure
Slice: toys / web / torso | Headline (code-owned): checkout_completion down 26% (primary_failure_share) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `payment_failure.stage_signature` **supports** (drop = 0.26, p_value = 0.00043, start_within = 0.057)  
  _spec meaning: Checkout completion rate down at least 10% (p below 0.01), and checkout start rate within 8%_
- `payment_failure.route_failure_rate` **supports** (ratio = 4.4)  
  _spec meaning: Primary-route failure rate at least 2 times baseline, starting in the alignment window_

**Ruled out**
- ranking via `ranking.config_diff_material` (change = 0.0)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0134: inconclusive, cause(s): none confirmed
Slice: electronics / web / head | Headline (code-owned): overall_kpi down 12% (none) | Ruled out: payment_failure
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- none

**Ruled out**
- payment_failure via `payment_failure.route_failure_rate` (deviation = 0.065)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0135: inconclusive, cause(s): none confirmed
Slice: home / ios / tail | Headline (code-owned): overall_kpi down 18% (none) | Ruled out: inventory
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- none

**Ruled out**
- inventory via `inventory.unavailable_rise` (rise_points = 0.0075)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0136: multi, cause(s): latency, price_promo
Slice: apparel / ios / torso | Headline (code-owned): click_share down 10% (slowdown_factor); checkout_completion down 10% (promo_code_order_share) | Ruled out: delivery_fee
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `latency.percentiles_rise` **supports** (p95_ratio = 3.7, timeout_rate = 0.012, timeout_ratio = 5.5)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `latency.drop_is_broad` **supports** (segment_share = 0.4)  
  _spec meaning: No single segment explains more than 50% of the shortfall_
- `latency.deploy_in_log` **supports** (no numbers; logged change: deploy)  
  _spec meaning: A search-service deploy in the window_
- `price.change_in_data` **supports** (coverage_drop = 0.99, price_rise = 0.11)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price_promo.promo_code_errors` **supports** (ratio = 7.1)  
  _spec meaning: Promo-code error rate at least 3 times baseline, with a code end date in the alignment window_
- `price.cart_per_click_drop` **missing** (no numbers)  
  _spec meaning: Add-to-cart per click down less than 3%_

**Ruled out**
- delivery_fee via `delivery_fee.stage_signature` (drop = 0.023)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0137: single, cause(s): delivery_fee
Slice: beauty / android / torso | Headline (code-owned): checkout_start down 21% (free_delivery_threshold) | Ruled out: inventory
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `delivery_fee.stage_signature` **supports** (drop = 0.21, other_stages_within = 0.058, p_value = 6.5e-05)  
  _spec meaning: Checkout start rate down at least 10% (p below 0.01), and click share and add-to-cart per click each within 8%_
- `delivery_fee.policy_change_in_log` **supports** (no numbers; logged change: shipping_policy)  
  _spec meaning: A shipping_policy change in the alignment window_
- `delivery_fee.fee_material` **supports** (raise = 0.54)  
  _spec meaning: The threshold or the fee raised by 25% or more_

**Ruled out**
- inventory via `inventory.unavailable_rise` (rise_points = 0.0036)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0138: multi, cause(s): inventory, traffic_mix
Slice: electronics / android / torso | Headline (code-owned): cart_per_click down 38% (unavailable_share); overall_kpi down 10% (android_share) | Ruled out: price_promo
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `inventory.unavailable_rise` **supports** (ratio = 4.1, rise_points = 0.095)  
  _spec meaning: Unavailable share in the affected categories up at least 5 points and at least 2 times baseline, rise started in the window_
- `inventory.cart_per_click_drop` **supports** (drop = 0.38)  
  _spec meaning: Add-to-cart per click down at least 10%_
- `mix.mix_effect_share` **supports** (mix_share = 0.73, rate_share = 0.15)  
  _spec meaning: Mix share at least 60% and the rate effect at most 40% of the total change_
- `mix.segment_rates_flat` **supports** (fall = 0.056, p_value = 0.00014)  
  _spec meaning: Every segment with at least 15% of traffic is down less than 8%_

**Ruled out**
- price_promo via `price_promo.promo_code_errors` (deviation = 0.074)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0139: false_lead, cause(s): ranking
Slice: beauty / android / head | Headline (code-owned): click_share down 13% (ranker_setting) | Ruled out: delivery_fee
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `ranking.change_in_log` **supports** (no numbers; logged change: ranker_config)  
  _spec meaning: A ranker_config change in the alignment window_
- `ranking.click_share_drop` **supports** (cart_within = 0.055, drop = 0.13, p_value = 0.00087)  
  _spec meaning: Click share down at least 10% (p below 0.01) and add-to-cart per click within 8%_
- `ranking.replay_quality_drop` **supports** (drop = 0.14)  
  _spec meaning: Average quality down at least 10% on the new settings_
- `ranking.config_diff_material` **supports** (change = 0.5)  
  _spec meaning: At least one setting changed by 25% or more_

**Ruled out**
- delivery_fee via `delivery_fee.stage_signature` (drop = 0.023)

**Decoy**: shipping_policy: "Updated shipping policy for beauty category on Android devices. No changes to thresholds or fees. This was a minor text update." (191 min before onset)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0140: single, cause(s): price_promo
Slice: apparel / ios / torso | Headline (code-owned): checkout_completion down 37% (promo_code_leave_share) | Ruled out: inventory
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `price.change_in_data` **supports** (coverage_drop = 0.87)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price_promo.promo_code_errors` **supports** (ratio = 5.9)  
  _spec meaning: Promo-code error rate at least 3 times baseline, with a code end date in the alignment window_
- `price.cart_per_click_drop` **missing** (no numbers)  
  _spec meaning: Add-to-cart per click down less than 3%_

**Ruled out**
- inventory via `inventory.unavailable_rise` (rise_points = 0.0024)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0141: single, cause(s): inventory
Slice: beauty / ios / head | Headline (code-owned): cart_per_click down 21% (unavailable_share) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `inventory.unavailable_rise` **supports** (ratio = 2.9, rise_points = 0.096)  
  _spec meaning: Unavailable share in the affected categories up at least 5 points and at least 2 times baseline, rise started in the window_
- `inventory.top_items_unavailable` **supports** (share = 0.54)  
  _spec meaning: At least 15% of the baseline top-100 clicked items unavailable_
- `inventory.cart_per_click_drop` **supports** (drop = 0.21)  
  _spec meaning: Add-to-cart per click down at least 10%_

**Ruled out**
- ranking via `ranking.config_diff_material` (change = 0.0)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0142: single, cause(s): inventory
Slice: apparel / android / tail | Headline (code-owned): cart_per_click down 15% (unavailable_share) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `inventory.unavailable_rise` **supports** (ratio = 3.9, rise_points = 0.099)  
  _spec meaning: Unavailable share in the affected categories up at least 5 points and at least 2 times baseline, rise started in the window_
- `inventory.cart_per_click_drop` **supports** (drop = 0.15)  
  _spec meaning: Add-to-cart per click down at least 10%_

**Ruled out**
- ranking via `ranking.config_diff_material` (change = 0.0)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0143: single, cause(s): latency
Slice: home / android / torso | Headline (code-owned): click_share down 25% (slowdown_factor) | Ruled out: price_promo
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `latency.percentiles_rise` **supports** (p95_ratio = 2.4, timeout_rate = 0.0065, timeout_ratio = 4.0)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `latency.drop_is_broad` **supports** (segment_share = 0.39)  
  _spec meaning: No single segment explains more than 50% of the shortfall_

**Ruled out**
- price_promo via `price_promo.promo_code_errors` (deviation = 0.12)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0144: single, cause(s): payment_failure
Slice: electronics / android / head | Headline (code-owned): checkout_completion down 19% (primary_failure_share) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `payment_failure.stage_signature` **supports** (drop = 0.19, p_value = 0.0067, start_within = 0.055)  
  _spec meaning: Checkout completion rate down at least 10% (p below 0.01), and checkout start rate within 8%_
- `payment_failure.route_failure_rate` **supports** (ratio = 4.9)  
  _spec meaning: Primary-route failure rate at least 2 times baseline, starting in the alignment window_

**Ruled out**
- ranking via `ranking.config_diff_material` (change = 0.0)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0145: single, cause(s): inventory
Slice: beauty / android / head | Headline (code-owned): cart_per_click down 22% (unavailable_share) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `inventory.unavailable_rise` **supports** (ratio = 3.9, rise_points = 0.081)  
  _spec meaning: Unavailable share in the affected categories up at least 5 points and at least 2 times baseline, rise started in the window_
- `inventory.cart_per_click_drop` **supports** (drop = 0.22)  
  _spec meaning: Add-to-cart per click down at least 10%_

**Ruled out**
- ranking via `ranking.config_diff_material` (change = 0.0)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0146: single, cause(s): latency
Slice: toys / web / tail | Headline (code-owned): click_share down 20% (slowdown_factor) | Ruled out: traffic_mix
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `latency.percentiles_rise` **supports** (p95_ratio = 2.8, timeout_rate = 0.008, timeout_ratio = 7.2)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `latency.drop_is_broad` **supports** (segment_share = 0.32)  
  _spec meaning: No single segment explains more than 50% of the shortfall_

**Ruled out**
- traffic_mix via `mix.mix_effect_share` (mix_share = 0.062)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0147: single, cause(s): price_promo
Slice: toys / web / tail | Headline (code-owned): cart_per_click down 36% (promotion_coverage_multiplier) | Ruled out: traffic_mix
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `price.change_in_data` **supports** (coverage_drop = 0.99)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price.cart_per_click_drop` **supports** (click_within = 0.046, drop = 0.36)  
  _spec meaning: Add-to-cart per click down at least 10% and click share within 8%_
- `price_promo.promo_code_errors` **supports** (ratio = 6.2)  
  _spec meaning: Promo-code error rate at least 3 times baseline, with a code end date in the alignment window_

**Ruled out**
- traffic_mix via `mix.mix_effect_share` (mix_share = 0.17)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0148: single, cause(s): latency
Slice: apparel / web / head | Headline (code-owned): click_share down 37% (slowdown_factor) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `latency.percentiles_rise` **supports** (p95_ratio = 3.5, timeout_rate = 0.01, timeout_ratio = 7.3)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `latency.drop_is_broad` **supports** (segment_share = 0.35)  
  _spec meaning: No single segment explains more than 50% of the shortfall_

**Ruled out**
- ranking via `ranking.config_diff_material` (change = 0.0)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0149: single, cause(s): payment_failure
Slice: toys / android / torso | Headline (code-owned): checkout_completion down 36% (primary_failure_share) | Ruled out: traffic_mix
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `payment_failure.stage_signature` **supports** (drop = 0.36, p_value = 0.00036, start_within = 0.056)  
  _spec meaning: Checkout completion rate down at least 10% (p below 0.01), and checkout start rate within 8%_
- `payment_failure.route_failure_rate` **supports** (ratio = 5.0)  
  _spec meaning: Primary-route failure rate at least 2 times baseline, starting in the alignment window_

**Ruled out**
- traffic_mix via `mix.mix_effect_share` (mix_share = 0.099)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0150: single, cause(s): payment_failure
Slice: beauty / ios / tail | Headline (code-owned): checkout_completion down 32% (primary_failure_share) | Ruled out: delivery_fee
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `payment_failure.stage_signature` **supports** (drop = 0.32, p_value = 0.00017, start_within = 0.043)  
  _spec meaning: Checkout completion rate down at least 10% (p below 0.01), and checkout start rate within 8%_
- `payment_failure.route_failure_rate` **supports** (ratio = 4.4)  
  _spec meaning: Primary-route failure rate at least 2 times baseline, starting in the alignment window_

**Ruled out**
- delivery_fee via `delivery_fee.stage_signature` (drop = 0.01)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0151: single, cause(s): latency
Slice: beauty / android / tail | Headline (code-owned): click_share down 13% (slowdown_factor) | Ruled out: inventory
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `latency.percentiles_rise` **supports** (p95_ratio = 3.6, timeout_rate = 0.0068, timeout_ratio = 4.7)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `latency.drop_is_broad` **supports** (segment_share = 0.26)  
  _spec meaning: No single segment explains more than 50% of the shortfall_

**Ruled out**
- inventory via `inventory.unavailable_rise` (rise_points = 0.0034)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0152: single, cause(s): delivery_fee
Slice: home / android / head | Headline (code-owned): checkout_start down 20% (delivery_fee) | Ruled out: traffic_mix
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `delivery_fee.stage_signature` **supports** (drop = 0.2, other_stages_within = 0.02, p_value = 0.0027)  
  _spec meaning: Checkout start rate down at least 10% (p below 0.01), and click share and add-to-cart per click each within 8%_
- `delivery_fee.policy_change_in_log` **supports** (no numbers; logged change: shipping_policy)  
  _spec meaning: A shipping_policy change in the alignment window_
- `delivery_fee.fee_material` **supports** (raise = 0.35)  
  _spec meaning: The threshold or the fee raised by 25% or more_

**Ruled out**
- traffic_mix via `mix.mix_effect_share` (mix_share = 0.14)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0153: single, cause(s): delivery_fee
Slice: home / web / tail | Headline (code-owned): checkout_start down 17% (delivery_fee) | Ruled out: traffic_mix
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `delivery_fee.stage_signature` **supports** (drop = 0.17, other_stages_within = 0.051, p_value = 0.00012)  
  _spec meaning: Checkout start rate down at least 10% (p below 0.01), and click share and add-to-cart per click each within 8%_
- `delivery_fee.policy_change_in_log` **supports** (no numbers; logged change: shipping_policy)  
  _spec meaning: A shipping_policy change in the alignment window_
- `delivery_fee.fee_material` **supports** (raise = 0.46)  
  _spec meaning: The threshold or the fee raised by 25% or more_

**Ruled out**
- traffic_mix via `mix.mix_effect_share` (mix_share = 0.089)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0154: single, cause(s): latency
Slice: electronics / web / tail | Headline (code-owned): click_share down 21% (slowdown_factor) | Ruled out: payment_failure
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `latency.percentiles_rise` **supports** (p95_ratio = 2.4, timeout_rate = 0.008, timeout_ratio = 5.6)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `latency.drop_is_broad` **supports** (segment_share = 0.34)  
  _spec meaning: No single segment explains more than 50% of the shortfall_

**Ruled out**
- payment_failure via `payment_failure.route_failure_rate` (deviation = 0.095)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0155: inconclusive, cause(s): none confirmed
Slice: toys / android / head | Headline (code-owned): overall_kpi down 32% (none) | Ruled out: inventory
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- none

**Ruled out**
- inventory via `inventory.unavailable_rise` (rise_points = 0.005)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0156: single, cause(s): traffic_mix
Slice: electronics / ios / tail | Headline (code-owned): overall_kpi down 13% (tail_share) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `mix.mix_effect_share` **supports** (mix_share = 0.81, rate_share = 0.1)  
  _spec meaning: Mix share at least 60% and the rate effect at most 40% of the total change_
- `mix.segment_rates_flat` **supports** (fall = 0.025, p_value = 0.00048)  
  _spec meaning: Every segment with at least 15% of traffic is down less than 8%_

**Ruled out**
- ranking via `ranking.config_diff_material` (change = 0.0)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0157: single, cause(s): traffic_mix
Slice: home / android / tail | Headline (code-owned): overall_kpi down 24% (android_share) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `mix.mix_effect_share` **supports** (mix_share = 0.88, rate_share = 0.15)  
  _spec meaning: Mix share at least 60% and the rate effect at most 40% of the total change_
- `mix.segment_rates_flat` **supports** (fall = 0.052, p_value = 0.00016)  
  _spec meaning: Every segment with at least 15% of traffic is down less than 8%_

**Ruled out**
- ranking via `ranking.click_share_drop` (drop = 0.015)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0158: transient, cause(s): none confirmed
Slice: electronics / ios / tail | Headline (code-owned): overall_kpi down 10% (none) | Ruled out: n/a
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

## inc-0159: single, cause(s): latency
Slice: toys / web / head | Headline (code-owned): click_share down 13% (slowdown_factor) | Ruled out: traffic_mix
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `latency.percentiles_rise` **supports** (p95_ratio = 2.8, timeout_rate = 0.012, timeout_ratio = 3.6)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `latency.drop_is_broad` **supports** (segment_share = 0.12)  
  _spec meaning: No single segment explains more than 50% of the shortfall_

**Ruled out**
- traffic_mix via `mix.mix_effect_share` (mix_share = 0.17)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0160: transient, cause(s): none confirmed
Slice: electronics / web / tail | Headline (code-owned): overall_kpi down 16% (none) | Ruled out: n/a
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

## inc-0161: transient, cause(s): none confirmed
Slice: toys / ios / torso | Headline (code-owned): overall_kpi down 10% (none) | Ruled out: n/a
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

## inc-0162: single, cause(s): payment_failure
Slice: toys / web / tail | Headline (code-owned): checkout_completion down 46% (primary_failure_share) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `payment_failure.stage_signature` **supports** (drop = 0.46, p_value = 0.0023, start_within = 0.062)  
  _spec meaning: Checkout completion rate down at least 10% (p below 0.01), and checkout start rate within 8%_
- `payment_failure.route_failure_rate` **supports** (ratio = 4.4)  
  _spec meaning: Primary-route failure rate at least 2 times baseline, starting in the alignment window_

**Ruled out**
- ranking via `ranking.config_diff_material` (change = 0.0)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0163: multi, cause(s): latency, price_promo
Slice: home / web / head | Headline (code-owned): click_share down 44% (slowdown_factor); checkout_completion down 19% (promo_code_order_share) | Ruled out: delivery_fee
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `latency.percentiles_rise` **supports** (p95_ratio = 3.2, timeout_rate = 0.011, timeout_ratio = 6.8)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `latency.drop_is_broad` **supports** (segment_share = 0.26)  
  _spec meaning: No single segment explains more than 50% of the shortfall_
- `latency.deploy_in_log` **missing** (no numbers)
- `price.change_in_data` **supports** (coverage_drop = 0.72, price_rise = 0.18)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price.cart_per_click_drop` **missing** (no numbers)  
  _spec meaning: Add-to-cart per click down less than 3%_
- `price.change_in_log` **missing** (no numbers)
- `price_promo.promo_code_errors` **supports** (ratio = 4.5)  
  _spec meaning: Promo-code error rate at least 3 times baseline, with a code end date in the alignment window_

**Ruled out**
- delivery_fee via `delivery_fee.stage_signature` (drop = 0.022)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0164: inconclusive, cause(s): none confirmed
Slice: home / ios / torso | Headline (code-owned): overall_kpi down 34% (none) | Ruled out: latency
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- none

**Ruled out**
- latency via `latency.percentiles_rise` (p95_ratio = 1.09, timeout_ratio = 1.19)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0165: transient, cause(s): none confirmed
Slice: beauty / android / torso | Headline (code-owned): overall_kpi down 11% (none) | Ruled out: n/a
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

## inc-0166: single, cause(s): traffic_mix
Slice: apparel / android / head | Headline (code-owned): overall_kpi down 20% (android_share) | Ruled out: inventory
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `mix.mix_effect_share` **supports** (mix_share = 0.82, rate_share = 0.31)  
  _spec meaning: Mix share at least 60% and the rate effect at most 40% of the total change_
- `mix.segment_rates_flat` **supports** (fall = 0.024, p_value = 0.00039)  
  _spec meaning: Every segment with at least 15% of traffic is down less than 8%_
- `mix.campaign_in_log` **supports** (no numbers; logged change: campaign)  
  _spec meaning: A campaign entry in the window_

**Ruled out**
- inventory via `inventory.unavailable_rise` (rise_points = 0.0079)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0167: transient, cause(s): none confirmed
Slice: toys / ios / tail | Headline (code-owned): overall_kpi down 19% (none) | Ruled out: n/a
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

## inc-0168: multi, cause(s): inventory, traffic_mix
Slice: toys / android / torso | Headline (code-owned): cart_per_click down 26% (unavailable_share); overall_kpi down 12% (android_share) | Ruled out: delivery_fee
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `inventory.unavailable_rise` **supports** (ratio = 4.8, rise_points = 0.11)  
  _spec meaning: Unavailable share in the affected categories up at least 5 points and at least 2 times baseline, rise started in the window_
- `inventory.top_items_unavailable` **supports** (share = 0.36)  
  _spec meaning: At least 15% of the baseline top-100 clicked items unavailable_
- `inventory.cart_per_click_drop` **supports** (drop = 0.26)  
  _spec meaning: Add-to-cart per click down at least 10%_
- `mix.mix_effect_share` **supports** (mix_share = 0.81, rate_share = 0.31)  
  _spec meaning: Mix share at least 60% and the rate effect at most 40% of the total change_
- `mix.segment_rates_flat` **supports** (fall = 0.046, p_value = 0.00068)  
  _spec meaning: Every segment with at least 15% of traffic is down less than 8%_

**Ruled out**
- delivery_fee via `delivery_fee.stage_signature` (drop = 0.025)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0169: single, cause(s): ranking
Slice: electronics / ios / head | Headline (code-owned): click_share down 42% (ranker_setting) | Ruled out: price_promo
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `ranking.change_in_log` **supports** (no numbers; logged change: ranker_config)  
  _spec meaning: A ranker_config change in the alignment window_
- `ranking.click_share_drop` **supports** (cart_within = 0.057, drop = 0.42, p_value = 0.00032)  
  _spec meaning: Click share down at least 10% (p below 0.01) and add-to-cart per click within 8%_
- `ranking.replay_quality_drop` **supports** (drop = 0.22)  
  _spec meaning: Average quality down at least 10% on the new settings_

**Ruled out**
- price_promo via `price_promo.promo_code_errors` (deviation = 0.068)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0170: single, cause(s): latency
Slice: electronics / web / head | Headline (code-owned): click_share down 16% (slowdown_factor) | Ruled out: inventory
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `latency.percentiles_rise` **supports** (p95_ratio = 2.3, timeout_rate = 0.011, timeout_ratio = 5.9)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `latency.drop_is_broad` **supports** (segment_share = 0.21)  
  _spec meaning: No single segment explains more than 50% of the shortfall_

**Ruled out**
- inventory via `inventory.unavailable_rise` (rise_points = 0.0058)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0171: transient, cause(s): none confirmed
Slice: apparel / android / tail | Headline (code-owned): overall_kpi down 17% (none) | Ruled out: n/a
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

## inc-0172: single, cause(s): inventory
Slice: home / web / head | Headline (code-owned): cart_per_click down 40% (unavailable_share) | Ruled out: latency
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `inventory.unavailable_rise` **supports** (ratio = 3.7, rise_points = 0.071)  
  _spec meaning: Unavailable share in the affected categories up at least 5 points and at least 2 times baseline, rise started in the window_
- `inventory.top_items_unavailable` **supports** (share = 0.29)  
  _spec meaning: At least 15% of the baseline top-100 clicked items unavailable_
- `inventory.cart_per_click_drop` **supports** (drop = 0.4)  
  _spec meaning: Add-to-cart per click down at least 10%_

**Ruled out**
- latency via `latency.percentiles_rise` (p95_ratio = 1.03, timeout_ratio = 1.42)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0173: single, cause(s): delivery_fee
Slice: home / ios / tail | Headline (code-owned): checkout_start down 11% (free_delivery_threshold) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `delivery_fee.stage_signature` **supports** (drop = 0.11, other_stages_within = 0.041, p_value = 0.00024)  
  _spec meaning: Checkout start rate down at least 10% (p below 0.01), and click share and add-to-cart per click each within 8%_
- `delivery_fee.policy_change_in_log` **supports** (no numbers; logged change: shipping_policy)  
  _spec meaning: A shipping_policy change in the alignment window_
- `delivery_fee.fee_material` **supports** (raise = 0.36)  
  _spec meaning: The threshold or the fee raised by 25% or more_

**Ruled out**
- ranking via `ranking.config_diff_material` (change = 0.0)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0174: single, cause(s): traffic_mix
Slice: apparel / android / tail | Headline (code-owned): overall_kpi down 19% (android_share) | Ruled out: payment_failure
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `mix.mix_effect_share` **supports** (mix_share = 0.73, rate_share = 0.16)  
  _spec meaning: Mix share at least 60% and the rate effect at most 40% of the total change_
- `mix.segment_rates_flat` **supports** (fall = 0.063, p_value = 0.00061)  
  _spec meaning: Every segment with at least 15% of traffic is down less than 8%_

**Ruled out**
- payment_failure via `payment_failure.stage_signature` (drop = 0.03)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0175: single, cause(s): traffic_mix
Slice: beauty / ios / tail | Headline (code-owned): overall_kpi down 24% (tail_share) | Ruled out: delivery_fee
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `mix.mix_effect_share` **supports** (mix_share = 0.84, rate_share = 0.14)  
  _spec meaning: Mix share at least 60% and the rate effect at most 40% of the total change_
- `mix.segment_rates_flat` **supports** (fall = 0.047, p_value = 0.0027)  
  _spec meaning: Every segment with at least 15% of traffic is down less than 8%_

**Ruled out**
- delivery_fee via `delivery_fee.stage_signature` (drop = 0.038)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0176: single, cause(s): price_promo
Slice: home / web / head | Headline (code-owned): checkout_completion down 31% (promo_code_leave_share) | Ruled out: payment_failure
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `price.change_in_data` **supports** (coverage_drop = 0.73)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price_promo.promo_code_errors` **supports** (ratio = 7.4)  
  _spec meaning: Promo-code error rate at least 3 times baseline, with a code end date in the alignment window_
- `price.cart_per_click_drop` **missing** (no numbers)  
  _spec meaning: Add-to-cart per click down less than 3%_

**Ruled out**
- payment_failure via `payment_failure.stage_signature` (drop = 0.033)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0177: inconclusive, cause(s): none confirmed
Slice: electronics / ios / head | Headline (code-owned): overall_kpi down 12% (none) | Ruled out: traffic_mix
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- none

**Ruled out**
- traffic_mix via `mix.mix_effect_share` (mix_share = 0.08)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0178: transient, cause(s): none confirmed
Slice: apparel / web / head | Headline (code-owned): overall_kpi down 19% (none) | Ruled out: n/a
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

## inc-0179: single, cause(s): ranking
Slice: beauty / ios / torso | Headline (code-owned): click_share down 28% (ranker_setting) | Ruled out: payment_failure
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `ranking.change_in_log` **supports** (no numbers; logged change: ranker_config)  
  _spec meaning: A ranker_config change in the alignment window_
- `ranking.click_share_drop` **supports** (cart_within = 0.027, drop = 0.28, p_value = 0.0046)  
  _spec meaning: Click share down at least 10% (p below 0.01) and add-to-cart per click within 8%_
- `ranking.replay_quality_drop` **supports** (drop = 0.18)  
  _spec meaning: Average quality down at least 10% on the new settings_

**Ruled out**
- payment_failure via `payment_failure.route_failure_rate` (deviation = 0.14)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0180: single, cause(s): ranking
Slice: apparel / ios / torso | Headline (code-owned): click_share down 44% (ranker_setting) | Ruled out: inventory
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `ranking.change_in_log` **supports** (no numbers; logged change: ranker_config)  
  _spec meaning: A ranker_config change in the alignment window_
- `ranking.click_share_drop` **supports** (cart_within = 0.044, drop = 0.44, p_value = 0.00052)  
  _spec meaning: Click share down at least 10% (p below 0.01) and add-to-cart per click within 8%_
- `ranking.replay_quality_drop` **supports** (drop = 0.2)  
  _spec meaning: Average quality down at least 10% on the new settings_

**Ruled out**
- inventory via `inventory.unavailable_rise` (rise_points = 0.0028)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0181: inconclusive, cause(s): none confirmed
Slice: toys / ios / tail | Headline (code-owned): overall_kpi down 47% (none) | Ruled out: payment_failure
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- none

**Ruled out**
- payment_failure via `payment_failure.route_failure_rate` (deviation = 0.084)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0182: false_lead, cause(s): price_promo
Slice: toys / ios / tail | Headline (code-owned): checkout_completion down 28% (promo_code_leave_share) | Ruled out: inventory
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `price.change_in_data` **supports** (coverage_drop = 0.68)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price.cart_per_click_drop` **missing** (no numbers)  
  _spec meaning: Add-to-cart per click down less than 3%_
- `price.change_in_log` **supports** (no numbers; logged change: promotion)  
  _spec meaning: A price_list or promotion change in the window_
- `price_promo.promo_code_errors` **supports** (ratio = 7.4)  
  _spec meaning: Promo-code error rate at least 3 times baseline, with a code end date in the alignment window_

**Ruled out**
- inventory via `inventory.unavailable_rise` (rise_points = 0.0075)

**Decoy**: feed_sync: "Updated product descriptions for several toy categories due to new compliance requirements. No price or inventory changes." (324 min before onset)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0183: transient, cause(s): none confirmed
Slice: apparel / ios / tail | Headline (code-owned): overall_kpi down 14% (none) | Ruled out: n/a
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

## inc-0184: single, cause(s): inventory
Slice: beauty / android / torso | Headline (code-owned): cart_per_click down 25% (unavailable_share) | Ruled out: traffic_mix
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `inventory.unavailable_rise` **supports** (ratio = 2.7, rise_points = 0.11)  
  _spec meaning: Unavailable share in the affected categories up at least 5 points and at least 2 times baseline, rise started in the window_
- `inventory.cart_per_click_drop` **supports** (drop = 0.25)  
  _spec meaning: Add-to-cart per click down at least 10%_
- `inventory.top_items_unavailable` **supports** (share = 0.59)  
  _spec meaning: At least 15% of the baseline top-100 clicked items unavailable_

**Ruled out**
- traffic_mix via `mix.mix_effect_share` (mix_share = 0.06)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0185: single, cause(s): delivery_fee
Slice: home / web / head | Headline (code-owned): checkout_start down 14% (delivery_fee) | Ruled out: latency
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `delivery_fee.stage_signature` **supports** (drop = 0.14, other_stages_within = 0.054, p_value = 0.0047)  
  _spec meaning: Checkout start rate down at least 10% (p below 0.01), and click share and add-to-cart per click each within 8%_
- `delivery_fee.policy_change_in_log` **supports** (no numbers; logged change: shipping_policy)  
  _spec meaning: A shipping_policy change in the alignment window_
- `delivery_fee.fee_material` **supports** (raise = 0.32)  
  _spec meaning: The threshold or the fee raised by 25% or more_

**Ruled out**
- latency via `latency.percentiles_rise` (p95_ratio = 1.1, timeout_ratio = 1.33)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0186: multi, cause(s): inventory, price_promo
Slice: electronics / web / head | Headline (code-owned): cart_per_click down 25% (unavailable_share); checkout_completion down 19% (promo_code_leave_share) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `inventory.unavailable_rise` **supports** (ratio = 3.1, rise_points = 0.078)  
  _spec meaning: Unavailable share in the affected categories up at least 5 points and at least 2 times baseline, rise started in the window_
- `inventory.cart_per_click_drop` **supports** (drop = 0.25)  
  _spec meaning: Add-to-cart per click down at least 10%_
- `inventory.top_items_unavailable` **supports** (share = 0.53)  
  _spec meaning: At least 15% of the baseline top-100 clicked items unavailable_
- `price.change_in_data` **supports** (coverage_drop = 0.61, price_rise = 0.14)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price_promo.promo_code_errors` **supports** (ratio = 7.3)  
  _spec meaning: Promo-code error rate at least 3 times baseline, with a code end date in the alignment window_
- `price.cart_per_click_drop` **supports** (click_within = 0.051, drop = 0.25)  
  _spec meaning: Add-to-cart per click down at least 10% and click share within 8%_

**Ruled out**
- ranking via `ranking.config_diff_material` (change = 0.0)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0187: inconclusive, cause(s): none confirmed
Slice: apparel / ios / torso | Headline (code-owned): overall_kpi down 43% (none) | Ruled out: latency
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- none

**Ruled out**
- latency via `latency.percentiles_rise` (p95_ratio = 1.11, timeout_ratio = 1.41)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0188: single, cause(s): delivery_fee
Slice: toys / ios / torso | Headline (code-owned): checkout_start down 28% (delivery_fee) | Ruled out: price_promo
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `delivery_fee.stage_signature` **supports** (drop = 0.28, other_stages_within = 0.033, p_value = 8.6e-05)  
  _spec meaning: Checkout start rate down at least 10% (p below 0.01), and click share and add-to-cart per click each within 8%_
- `delivery_fee.policy_change_in_log` **supports** (no numbers; logged change: shipping_policy)  
  _spec meaning: A shipping_policy change in the alignment window_
- `delivery_fee.fee_material` **supports** (raise = 0.32)  
  _spec meaning: The threshold or the fee raised by 25% or more_

**Ruled out**
- price_promo via `price_promo.promo_code_errors` (deviation = 0.084)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0189: inconclusive, cause(s): none confirmed
Slice: toys / web / torso | Headline (code-owned): overall_kpi down 46% (none) | Ruled out: inventory
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- none

**Ruled out**
- inventory via `inventory.unavailable_rise` (rise_points = 0.005)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0190: single, cause(s): payment_failure
Slice: electronics / android / torso | Headline (code-owned): checkout_completion down 22% (primary_failure_share) | Ruled out: price_promo
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `payment_failure.stage_signature` **supports** (drop = 0.22, p_value = 0.00012, start_within = 0.041)  
  _spec meaning: Checkout completion rate down at least 10% (p below 0.01), and checkout start rate within 8%_
- `payment_failure.route_failure_rate` **supports** (ratio = 4.9)  
  _spec meaning: Primary-route failure rate at least 2 times baseline, starting in the alignment window_

**Ruled out**
- price_promo via `price_promo.promo_code_errors` (deviation = 0.056)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0192: inconclusive, cause(s): none confirmed
Slice: electronics / web / head | Headline (code-owned): overall_kpi down 42% (none) | Ruled out: inventory
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- none

**Ruled out**
- inventory via `inventory.unavailable_rise` (rise_points = 0.0044)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0193: false_lead, cause(s): traffic_mix
Slice: toys / android / tail | Headline (code-owned): overall_kpi down 16% (tail_share) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `mix.mix_effect_share` **supports** (mix_share = 0.88, rate_share = 0.16)  
  _spec meaning: Mix share at least 60% and the rate effect at most 40% of the total change_
- `mix.segment_rates_flat` **supports** (fall = 0.043, p_value = 0.00031)  
  _spec meaning: Every segment with at least 15% of traffic is down less than 8%_

**Ruled out**
- ranking via `ranking.click_share_drop` (drop = 0.036)

**Decoy**: ranker_config: "Updated product relevance weights based on recent user feedback for toy category queries." (317 min before onset)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0194: multi, cause(s): latency, traffic_mix
Slice: electronics / android / tail | Headline (code-owned): click_share down 24% (slowdown_factor); overall_kpi down 20% (tail_share) | Ruled out: inventory
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `latency.percentiles_rise` **supports** (p95_ratio = 3.4, timeout_rate = 0.0088, timeout_ratio = 7.5)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `latency.drop_is_broad` **supports** (segment_share = 0.31)  
  _spec meaning: No single segment explains more than 50% of the shortfall_
- `mix.mix_effect_share` **supports** (mix_share = 0.66, rate_share = 0.14)  
  _spec meaning: Mix share at least 60% and the rate effect at most 40% of the total change_
- `mix.segment_rates_flat` **supports** (fall = 0.052, p_value = 0.0041)  
  _spec meaning: Every segment with at least 15% of traffic is down less than 8%_

**Ruled out**
- inventory via `inventory.unavailable_rise` (rise_points = 0.004)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0195: false_lead, cause(s): inventory
Slice: home / android / torso | Headline (code-owned): cart_per_click down 26% (unavailable_share) | Ruled out: latency
Model: gemini-2.5-flash-ptu, 2 attempt(s)

**Readings**
- `inventory.unavailable_rise` **supports** (ratio = 3.4, rise_points = 0.075)  
  _spec meaning: Unavailable share in the affected categories up at least 5 points and at least 2 times baseline, rise started in the window_
- `inventory.top_items_unavailable` **supports** (share = 0.45)  
  _spec meaning: At least 15% of the baseline top-100 clicked items unavailable_
- `inventory.cart_per_click_drop` **supports** (drop = 0.26)  
  _spec meaning: Add-to-cart per click down at least 10%_

**Ruled out**
- latency via `latency.percentiles_rise` (p95_ratio = 1.03, timeout_ratio = 1.28)

**Decoy**: deploy: "A minor update to the search service was deployed, focusing on internal logging improvements without affecting core functionality." (301 min before onset)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0196: single, cause(s): price_promo
Slice: toys / android / tail | Headline (code-owned): checkout_completion down 27% (promo_code_order_share) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `price.change_in_data` **supports** (price_rise = 0.19)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price_promo.promo_code_errors` **supports** (ratio = 4.0)  
  _spec meaning: Promo-code error rate at least 3 times baseline, with a code end date in the alignment window_
- `price.cart_per_click_drop` **missing** (no numbers)  
  _spec meaning: Add-to-cart per click down less than 3%_

**Ruled out**
- ranking via `ranking.replay_quality_drop` (change = 0.016)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0197: false_lead, cause(s): ranking
Slice: electronics / ios / torso | Headline (code-owned): click_share down 14% (ranker_setting) | Ruled out: price_promo
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `ranking.change_in_log` **supports** (no numbers; logged change: ranker_config)  
  _spec meaning: A ranker_config change in the alignment window_
- `ranking.click_share_drop` **supports** (cart_within = 0.027, drop = 0.14, p_value = 0.0023)  
  _spec meaning: Click share down at least 10% (p below 0.01) and add-to-cart per click within 8%_
- `ranking.replay_quality_drop` **supports** (drop = 0.17)  
  _spec meaning: Average quality down at least 10% on the new settings_
- `ranking.config_diff_material` **supports** (change = 0.45)  
  _spec meaning: At least one setting changed by 25% or more_

**Ruled out**
- price_promo via `price_promo.promo_code_errors` (deviation = 0.041)

**Decoy**: promotion: "Updated promotional banner for summer sales campaign." (150 min before onset)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0198: inconclusive, cause(s): none confirmed
Slice: beauty / web / tail | Headline (code-owned): overall_kpi down 43% (none) | Ruled out: inventory
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- none

**Ruled out**
- inventory via `inventory.unavailable_rise` (rise_points = 0.0075)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0199: inconclusive, cause(s): none confirmed
Slice: apparel / ios / head | Headline (code-owned): overall_kpi down 23% (none) | Ruled out: payment_failure
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- none

**Ruled out**
- payment_failure via `payment_failure.route_failure_rate` (deviation = 0.043)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0200: inconclusive, cause(s): none confirmed
Slice: beauty / ios / torso | Headline (code-owned): overall_kpi down 17% (none) | Ruled out: latency
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- none

**Ruled out**
- latency via `latency.percentiles_rise` (p95_ratio = 1.08, timeout_ratio = 1.28)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0201: single, cause(s): latency
Slice: electronics / web / torso | Headline (code-owned): click_share down 44% (slowdown_factor) | Ruled out: delivery_fee
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `latency.percentiles_rise` **supports** (p95_ratio = 1.9, timeout_rate = 0.012)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `latency.drop_is_broad` **supports** (segment_share = 0.22)  
  _spec meaning: No single segment explains more than 50% of the shortfall_

**Ruled out**
- delivery_fee via `delivery_fee.stage_signature` (drop = 0.029)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0202: inconclusive, cause(s): none confirmed
Slice: apparel / android / torso | Headline (code-owned): overall_kpi down 43% (none) | Ruled out: payment_failure
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- none

**Ruled out**
- payment_failure via `payment_failure.stage_signature` (drop = 0.022)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0203: single, cause(s): payment_failure
Slice: electronics / ios / tail | Headline (code-owned): checkout_completion down 35% (primary_failure_share) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `payment_failure.stage_signature` **supports** (drop = 0.35, p_value = 0.0005, start_within = 0.042)  
  _spec meaning: Checkout completion rate down at least 10% (p below 0.01), and checkout start rate within 8%_
- `payment_failure.route_failure_rate` **supports** (ratio = 4.7)  
  _spec meaning: Primary-route failure rate at least 2 times baseline, starting in the alignment window_

**Ruled out**
- ranking via `ranking.config_diff_material` (change = 0.0)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0204: single, cause(s): inventory
Slice: electronics / ios / torso | Headline (code-owned): cart_per_click down 13% (unavailable_share) | Ruled out: delivery_fee
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `inventory.unavailable_rise` **supports** (ratio = 2.5, rise_points = 0.061)  
  _spec meaning: Unavailable share in the affected categories up at least 5 points and at least 2 times baseline, rise started in the window_
- `inventory.top_items_unavailable` **supports** (share = 0.71)  
  _spec meaning: At least 15% of the baseline top-100 clicked items unavailable_
- `inventory.cart_per_click_drop` **supports** (drop = 0.13)  
  _spec meaning: Add-to-cart per click down at least 10%_

**Ruled out**
- delivery_fee via `delivery_fee.stage_signature` (drop = 0.014)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0205: single, cause(s): payment_failure
Slice: home / ios / torso | Headline (code-owned): checkout_completion down 10% (primary_failure_share) | Ruled out: price_promo
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `payment_failure.stage_signature` **supports** (drop = 0.1, p_value = 0.00074, start_within = 0.023)  
  _spec meaning: Checkout completion rate down at least 10% (p below 0.01), and checkout start rate within 8%_
- `payment_failure.route_failure_rate` **supports** (ratio = 4.1)  
  _spec meaning: Primary-route failure rate at least 2 times baseline, starting in the alignment window_

**Ruled out**
- price_promo via `price_promo.promo_code_errors` (deviation = 0.077)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0206: transient, cause(s): none confirmed
Slice: apparel / ios / head | Headline (code-owned): overall_kpi down 13% (none) | Ruled out: n/a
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

## inc-0207: inconclusive, cause(s): none confirmed
Slice: toys / web / tail | Headline (code-owned): overall_kpi down 41% (none) | Ruled out: delivery_fee
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- none

**Ruled out**
- delivery_fee via `delivery_fee.stage_signature` (drop = 0.014)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0208: single, cause(s): payment_failure
Slice: home / android / head | Headline (code-owned): checkout_completion down 40% (primary_failure_share) | Ruled out: price_promo
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `payment_failure.stage_signature` **supports** (drop = 0.4, p_value = 0.00052, start_within = 0.062)  
  _spec meaning: Checkout completion rate down at least 10% (p below 0.01), and checkout start rate within 8%_
- `payment_failure.route_failure_rate` **supports** (ratio = 4.8)  
  _spec meaning: Primary-route failure rate at least 2 times baseline, starting in the alignment window_

**Ruled out**
- price_promo via `price_promo.promo_code_errors` (deviation = 0.12)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0209: transient, cause(s): none confirmed
Slice: electronics / android / torso | Headline (code-owned): overall_kpi down 10% (none) | Ruled out: n/a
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

## inc-0210: false_lead, cause(s): traffic_mix
Slice: beauty / android / torso | Headline (code-owned): overall_kpi down 21% (android_share) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `mix.mix_effect_share` **supports** (mix_share = 0.84, rate_share = 0.26)  
  _spec meaning: Mix share at least 60% and the rate effect at most 40% of the total change_
- `mix.segment_rates_flat` **supports** (fall = 0.043, p_value = 0.0021)  
  _spec meaning: Every segment with at least 15% of traffic is down less than 8%_

**Ruled out**
- ranking via `ranking.click_share_drop` (drop = 0.037)

**Decoy**: ranker_config: "Updated search ranking algorithm parameters for improved relevance. No functional changes to the underlying model." (150 min before onset)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0211: multi, cause(s): delivery_fee, price_promo
Slice: home / web / torso | Headline (code-owned): checkout_start down 18% (delivery_fee); checkout_completion down 11% (promo_code_leave_share) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `delivery_fee.stage_signature` **supports** (drop = 0.18, other_stages_within = 0.041, p_value = 0.00042)  
  _spec meaning: Checkout start rate down at least 10% (p below 0.01), and click share and add-to-cart per click each within 8%_
- `delivery_fee.policy_change_in_log` **supports** (no numbers; logged change: shipping_policy)  
  _spec meaning: A shipping_policy change in the alignment window_
- `price.change_in_data` **supports** (coverage_drop = 0.99, price_rise = 0.17)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price_promo.promo_code_errors` **supports** (ratio = 4.8)  
  _spec meaning: Promo-code error rate at least 3 times baseline, with a code end date in the alignment window_
- `price.cart_per_click_drop` **missing** (no numbers)  
  _spec meaning: Add-to-cart per click down less than 3%_

**Ruled out**
- ranking via `ranking.replay_quality_drop` (change = 0.023)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0212: single, cause(s): delivery_fee
Slice: toys / web / tail | Headline (code-owned): checkout_start down 38% (delivery_fee) | Ruled out: inventory
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `delivery_fee.stage_signature` **supports** (drop = 0.38, other_stages_within = 0.016, p_value = 0.0013)  
  _spec meaning: Checkout start rate down at least 10% (p below 0.01), and click share and add-to-cart per click each within 8%_
- `delivery_fee.policy_change_in_log` **supports** (no numbers; logged change: shipping_policy)  
  _spec meaning: A shipping_policy change in the alignment window_
- `delivery_fee.fee_material` **supports** (raise = 0.39)  
  _spec meaning: The threshold or the fee raised by 25% or more_

**Ruled out**
- inventory via `inventory.unavailable_rise` (rise_points = 0.0054)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0213: single, cause(s): ranking
Slice: electronics / android / tail | Headline (code-owned): click_share down 19% (ranker_setting) | Ruled out: latency
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `ranking.change_in_log` **supports** (no numbers; logged change: ranker_config)  
  _spec meaning: A ranker_config change in the alignment window_
- `ranking.click_share_drop` **supports** (cart_within = 0.044, drop = 0.19, p_value = 0.0036)  
  _spec meaning: Click share down at least 10% (p below 0.01) and add-to-cart per click within 8%_

**Ruled out**
- latency via `latency.percentiles_rise` (p95_ratio = 1.06, timeout_ratio = 1.1)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0214: single, cause(s): price_promo
Slice: electronics / ios / head | Headline (code-owned): cart_per_click down 21% (price_multiplier) | Ruled out: payment_failure
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `price.change_in_data` **supports** (coverage_drop = 0.86)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price.cart_per_click_drop` **supports** (click_within = 0.024, drop = 0.21)  
  _spec meaning: Add-to-cart per click down at least 10% and click share within 8%_

**Ruled out**
- payment_failure via `payment_failure.stage_signature` (drop = 0.032)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0215: single, cause(s): price_promo
Slice: beauty / web / head | Headline (code-owned): checkout_completion down 14% (promo_code_leave_share) | Ruled out: payment_failure
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `price.change_in_data` **supports** (price_rise = 0.11)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price_promo.promo_code_errors` **supports** (ratio = 4.2)  
  _spec meaning: Promo-code error rate at least 3 times baseline, with a code end date in the alignment window_
- `price.cart_per_click_drop` **missing** (no numbers)  
  _spec meaning: Add-to-cart per click down less than 3%_
- `price.change_in_log` **supports** (no numbers; logged change: promotion)  
  _spec meaning: A price_list or promotion change in the window_

**Ruled out**
- payment_failure via `payment_failure.stage_signature` (drop = 0.025)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0216: single, cause(s): payment_failure
Slice: electronics / android / tail | Headline (code-owned): checkout_completion down 48% (primary_failure_share) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `payment_failure.stage_signature` **supports** (drop = 0.48, p_value = 0.00016, start_within = 0.064)  
  _spec meaning: Checkout completion rate down at least 10% (p below 0.01), and checkout start rate within 8%_
- `payment_failure.route_failure_rate` **supports** (ratio = 3.6)  
  _spec meaning: Primary-route failure rate at least 2 times baseline, starting in the alignment window_

**Ruled out**
- ranking via `ranking.replay_quality_drop` (change = 0.016)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0217: single, cause(s): price_promo
Slice: toys / ios / torso | Headline (code-owned): cart_per_click down 14% (price_multiplier) | Ruled out: inventory
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `price.change_in_data` **supports** (price_rise = 0.18)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price.cart_per_click_drop` **supports** (click_within = 0.035, drop = 0.14)  
  _spec meaning: Add-to-cart per click down at least 10% and click share within 8%_

**Ruled out**
- inventory via `inventory.unavailable_rise` (rise_points = 0.006)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0218: single, cause(s): payment_failure
Slice: electronics / web / tail | Headline (code-owned): checkout_completion down 23% (primary_failure_share) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `payment_failure.stage_signature` **supports** (drop = 0.23, p_value = 0.0063, start_within = 0.021)  
  _spec meaning: Checkout completion rate down at least 10% (p below 0.01), and checkout start rate within 8%_
- `payment_failure.route_failure_rate` **supports** (ratio = 3.9)  
  _spec meaning: Primary-route failure rate at least 2 times baseline, starting in the alignment window_

**Ruled out**
- ranking via `ranking.replay_quality_drop` (change = 0.019)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0219: multi, cause(s): latency, payment_failure
Slice: toys / ios / head | Headline (code-owned): click_share down 18% (slowdown_factor); checkout_completion down 11% (primary_failure_share) | Ruled out: delivery_fee
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `latency.percentiles_rise` **supports** (p95_ratio = 2.1, timeout_rate = 0.0088, timeout_ratio = 4.1)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `payment_failure.stage_signature` **supports** (drop = 0.11, p_value = 0.005, start_within = 0.052)  
  _spec meaning: Checkout completion rate down at least 10% (p below 0.01), and checkout start rate within 8%_
- `payment_failure.route_failure_rate` **supports** (ratio = 2.6)  
  _spec meaning: Primary-route failure rate at least 2 times baseline, starting in the alignment window_

**Ruled out**
- delivery_fee via `delivery_fee.stage_signature` (drop = 0.023)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0220: single, cause(s): inventory
Slice: beauty / web / tail | Headline (code-owned): cart_per_click down 20% (unavailable_share) | Ruled out: price_promo
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `inventory.unavailable_rise` **supports** (ratio = 3.6, rise_points = 0.07)  
  _spec meaning: Unavailable share in the affected categories up at least 5 points and at least 2 times baseline, rise started in the window_
- `inventory.top_items_unavailable` **supports** (share = 0.77)  
  _spec meaning: At least 15% of the baseline top-100 clicked items unavailable_
- `inventory.feed_failure_logged` **missing** (no numbers)
- `inventory.cart_per_click_drop` **supports** (drop = 0.2)  
  _spec meaning: Add-to-cart per click down at least 10%_

**Ruled out**
- price_promo via `price_promo.promo_code_errors` (deviation = 0.047)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0221: single, cause(s): latency
Slice: electronics / web / tail | Headline (code-owned): click_share down 11% (slowdown_factor) | Ruled out: inventory
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `latency.percentiles_rise` **supports** (p95_ratio = 2.9, timeout_rate = 0.012, timeout_ratio = 6.4)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `latency.drop_is_broad` **supports** (segment_share = 0.2)  
  _spec meaning: No single segment explains more than 50% of the shortfall_

**Ruled out**
- inventory via `inventory.unavailable_rise` (rise_points = 0.0063)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0222: multi, cause(s): delivery_fee, inventory
Slice: apparel / web / head | Headline (code-owned): checkout_start down 18% (delivery_fee); cart_per_click down 14% (unavailable_share) | Ruled out: price_promo
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `delivery_fee.stage_signature` **supports** (drop = 0.18, other_stages_within = 0.019, p_value = 0.0005)  
  _spec meaning: Checkout start rate down at least 10% (p below 0.01), and click share and add-to-cart per click each within 8%_
- `delivery_fee.policy_change_in_log` **supports** (no numbers; logged change: shipping_policy)  
  _spec meaning: A shipping_policy change in the alignment window_
- `inventory.unavailable_rise` **supports** (ratio = 3.8, rise_points = 0.069)  
  _spec meaning: Unavailable share in the affected categories up at least 5 points and at least 2 times baseline, rise started in the window_
- `inventory.cart_per_click_drop` **supports** (drop = 0.14)  
  _spec meaning: Add-to-cart per click down at least 10%_

**Ruled out**
- price_promo via `price_promo.promo_code_errors` (deviation = 0.063)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0223: single, cause(s): ranking
Slice: beauty / web / torso | Headline (code-owned): click_share down 40% (ranker_setting) | Ruled out: latency
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `ranking.change_in_log` **supports** (no numbers; logged change: ranker_config)  
  _spec meaning: A ranker_config change in the alignment window_
- `ranking.click_share_drop` **supports** (cart_within = 0.045, drop = 0.4, p_value = 0.0007)  
  _spec meaning: Click share down at least 10% (p below 0.01) and add-to-cart per click within 8%_
- `ranking.replay_quality_drop` **supports** (drop = 0.19)  
  _spec meaning: Average quality down at least 10% on the new settings_

**Ruled out**
- latency via `latency.percentiles_rise` (p95_ratio = 1.12, timeout_ratio = 1.1)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0224: inconclusive, cause(s): none confirmed
Slice: beauty / web / tail | Headline (code-owned): overall_kpi down 24% (none) | Ruled out: payment_failure
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- none

**Ruled out**
- payment_failure via `payment_failure.stage_signature` (drop = 0.019)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0225: single, cause(s): price_promo
Slice: home / web / torso | Headline (code-owned): checkout_completion down 13% (promo_code_leave_share) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `price.change_in_data` **supports** (price_rise = 0.18)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price_promo.promo_code_errors` **supports** (ratio = 4.0)  
  _spec meaning: Promo-code error rate at least 3 times baseline, with a code end date in the alignment window_
- `price.change_in_log` **supports** (no numbers; logged change: promotion)  
  _spec meaning: A price_list or promotion change in the window_
- `price.cart_per_click_drop` **missing** (no numbers)  
  _spec meaning: Add-to-cart per click down less than 3%_

**Ruled out**
- ranking via `ranking.config_diff_material` (change = 0.0)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0226: transient, cause(s): none confirmed
Slice: toys / ios / torso | Headline (code-owned): overall_kpi down 19% (none) | Ruled out: n/a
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

## inc-0227: single, cause(s): ranking
Slice: apparel / web / tail | Headline (code-owned): click_share down 41% (ranker_setting) | Ruled out: payment_failure
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `ranking.change_in_log` **supports** (no numbers; logged change: ranker_config)  
  _spec meaning: A ranker_config change in the alignment window_
- `ranking.click_share_drop` **supports** (cart_within = 0.031, drop = 0.41, p_value = 9.1e-05)  
  _spec meaning: Click share down at least 10% (p below 0.01) and add-to-cart per click within 8%_
- `ranking.replay_quality_drop` **supports** (drop = 0.14)  
  _spec meaning: Average quality down at least 10% on the new settings_

**Ruled out**
- payment_failure via `payment_failure.stage_signature` (drop = 0.038)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0228: inconclusive, cause(s): none confirmed
Slice: apparel / android / tail | Headline (code-owned): overall_kpi down 49% (none) | Ruled out: delivery_fee
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- none

**Ruled out**
- delivery_fee via `delivery_fee.stage_signature` (drop = 0.034)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0229: multi, cause(s): latency, price_promo
Slice: electronics / ios / head | Headline (code-owned): click_share down 38% (slowdown_factor); checkout_completion down 17% (promo_code_leave_share) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `latency.percentiles_rise` **supports** (p95_ratio = 2.0, timeout_rate = 0.012, timeout_ratio = 7.0)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `latency.drop_is_broad` **supports** (segment_share = 0.26)  
  _spec meaning: No single segment explains more than 50% of the shortfall_
- `price.change_in_data` **supports** (price_rise = 0.12)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price_promo.promo_code_errors` **supports** (ratio = 6.2)  
  _spec meaning: Promo-code error rate at least 3 times baseline, with a code end date in the alignment window_
- `price.cart_per_click_drop` **missing** (no numbers)  
  _spec meaning: Add-to-cart per click down less than 3%_

**Ruled out**
- ranking via `ranking.replay_quality_drop` (change = 0.023)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0230: transient, cause(s): none confirmed
Slice: electronics / web / torso | Headline (code-owned): overall_kpi down 17% (none) | Ruled out: n/a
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

## inc-0231: single, cause(s): price_promo
Slice: toys / ios / tail | Headline (code-owned): cart_per_click down 12% (promotion_coverage_multiplier) | Ruled out: traffic_mix
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `price.change_in_data` **supports** (coverage_drop = 0.82)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price.cart_per_click_drop` **supports** (click_within = 0.016, drop = 0.12)  
  _spec meaning: Add-to-cart per click down at least 10% and click share within 8%_
- `price_promo.promo_code_errors` **supports** (ratio = 4.2)  
  _spec meaning: Promo-code error rate at least 3 times baseline, with a code end date in the alignment window_

**Ruled out**
- traffic_mix via `mix.mix_effect_share` (mix_share = 0.074)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0232: inconclusive, cause(s): none confirmed
Slice: home / web / tail | Headline (code-owned): overall_kpi down 36% (none) | Ruled out: inventory
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- none

**Ruled out**
- inventory via `inventory.unavailable_rise` (rise_points = 0.005)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0233: single, cause(s): price_promo
Slice: beauty / android / torso | Headline (code-owned): cart_per_click down 25% (promotion_coverage_multiplier) | Ruled out: inventory
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `price.change_in_data` **supports** (coverage_drop = 0.7)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price.cart_per_click_drop` **supports** (click_within = 0.035, drop = 0.25)  
  _spec meaning: Add-to-cart per click down at least 10% and click share within 8%_

**Ruled out**
- inventory via `inventory.unavailable_rise` (rise_points = 0.0056)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0234: single, cause(s): inventory
Slice: electronics / web / head | Headline (code-owned): cart_per_click down 31% (unavailable_share) | Ruled out: price_promo
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `inventory.unavailable_rise` **supports** (ratio = 4.9, rise_points = 0.12)  
  _spec meaning: Unavailable share in the affected categories up at least 5 points and at least 2 times baseline, rise started in the window_
- `inventory.top_items_unavailable` **supports** (share = 0.52)  
  _spec meaning: At least 15% of the baseline top-100 clicked items unavailable_
- `inventory.cart_per_click_drop` **supports** (drop = 0.31)  
  _spec meaning: Add-to-cart per click down at least 10%_

**Ruled out**
- price_promo via `price_promo.promo_code_errors` (deviation = 0.077)

**Current validator**: passes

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
- `delivery_fee.stage_signature` **supports** (drop = 0.17, other_stages_within = 0.025, p_value = 0.00014)  
  _spec meaning: Checkout start rate down at least 10% (p below 0.01), and click share and add-to-cart per click each within 8%_
- `delivery_fee.policy_change_in_log` **supports** (no numbers; logged change: shipping_policy)  
  _spec meaning: A shipping_policy change in the alignment window_
- `delivery_fee.fee_material` **supports** (raise = 0.31)  
  _spec meaning: The threshold or the fee raised by 25% or more_

**Ruled out**
- inventory via `inventory.unavailable_rise` (rise_points = 0.0045)

**Decoy**: feed_sync: "Product catalog data updated." (143 min before onset)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0236: single, cause(s): traffic_mix
Slice: electronics / web / tail | Headline (code-owned): overall_kpi down 23% (tail_share) | Ruled out: payment_failure
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `mix.mix_effect_share` **supports** (mix_share = 0.74, rate_share = 0.27)  
  _spec meaning: Mix share at least 60% and the rate effect at most 40% of the total change_
- `mix.segment_rates_flat` **supports** (fall = 0.045, p_value = 9.5e-05)  
  _spec meaning: Every segment with at least 15% of traffic is down less than 8%_

**Ruled out**
- payment_failure via `payment_failure.stage_signature` (drop = 0.014)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0237: single, cause(s): payment_failure
Slice: apparel / web / head | Headline (code-owned): checkout_completion down 19% (primary_failure_share) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `payment_failure.stage_signature` **supports** (drop = 0.19, p_value = 0.00065, start_within = 0.039)  
  _spec meaning: Checkout completion rate down at least 10% (p below 0.01), and checkout start rate within 8%_
- `payment_failure.route_failure_rate` **supports** (ratio = 4.8)  
  _spec meaning: Primary-route failure rate at least 2 times baseline, starting in the alignment window_

**Ruled out**
- ranking via `ranking.config_diff_material` (change = 0.0)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0238: multi, cause(s): inventory, price_promo
Slice: apparel / android / torso | Headline (code-owned): cart_per_click down 15% (unavailable_share) | Ruled out: latency
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `inventory.unavailable_rise` **supports** (ratio = 4.0, rise_points = 0.11)  
  _spec meaning: Unavailable share in the affected categories up at least 5 points and at least 2 times baseline, rise started in the window_
- `inventory.top_items_unavailable` **supports** (share = 0.49)  
  _spec meaning: At least 15% of the baseline top-100 clicked items unavailable_
- `inventory.cart_per_click_drop` **supports** (drop = 0.15)  
  _spec meaning: Add-to-cart per click down at least 10%_
- `price.change_in_data` **supports** (coverage_drop = 0.99, price_rise = 0.11)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price.cart_per_click_drop` **supports** (click_within = 0.039, drop = 0.15)  
  _spec meaning: Add-to-cart per click down at least 10% and click share within 8%_
- `price_promo.promo_code_errors` **supports** (ratio = 5.6)  
  _spec meaning: Promo-code error rate at least 3 times baseline, with a code end date in the alignment window_

**Ruled out**
- latency via `latency.percentiles_rise` (p95_ratio = 1.07, timeout_ratio = 1.21)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0239: multi, cause(s): latency, ranking
Slice: apparel / web / head | Headline (code-owned): click_share down 24% (slowdown_factor) | Ruled out: inventory
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `latency.percentiles_rise` **supports** (p95_ratio = 2.8, timeout_rate = 0.011, timeout_ratio = 5.8)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `latency.drop_is_broad` **supports** (segment_share = 0.26)  
  _spec meaning: No single segment explains more than 50% of the shortfall_
- `ranking.change_in_log` **supports** (no numbers; logged change: ranker_config)  
  _spec meaning: A ranker_config change in the alignment window_
- `ranking.click_share_drop` **supports** (cart_within = 0.053, drop = 0.24, p_value = 0.00031)  
  _spec meaning: Click share down at least 10% (p below 0.01) and add-to-cart per click within 8%_
- `ranking.replay_quality_drop` **supports** (drop = 0.16)  
  _spec meaning: Average quality down at least 10% on the new settings_
- `ranking.config_diff_material` **supports** (change = 0.31)  
  _spec meaning: At least one setting changed by 25% or more_

**Ruled out**
- inventory via `inventory.unavailable_rise` (rise_points = 0.0072)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0240: single, cause(s): ranking
Slice: electronics / web / head | Headline (code-owned): click_share down 28% (ranker_setting) | Ruled out: latency
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `ranking.change_in_log` **supports** (no numbers; logged change: ranker_config)  
  _spec meaning: A ranker_config change in the alignment window_
- `ranking.click_share_drop` **supports** (cart_within = 0.031, drop = 0.28, p_value = 0.00077)  
  _spec meaning: Click share down at least 10% (p below 0.01) and add-to-cart per click within 8%_
- `ranking.replay_quality_drop` **supports** (drop = 0.18)  
  _spec meaning: Average quality down at least 10% on the new settings_

**Ruled out**
- latency via `latency.percentiles_rise` (p95_ratio = 1.12, timeout_ratio = 1.29)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0241: single, cause(s): delivery_fee
Slice: beauty / android / tail | Headline (code-owned): checkout_start down 25% (free_delivery_threshold) | Ruled out: price_promo
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `delivery_fee.stage_signature` **supports** (drop = 0.25, other_stages_within = 0.064, p_value = 0.00067)  
  _spec meaning: Checkout start rate down at least 10% (p below 0.01), and click share and add-to-cart per click each within 8%_
- `delivery_fee.fee_material` **supports** (raise = 0.51)  
  _spec meaning: The threshold or the fee raised by 25% or more_
- `delivery_fee.policy_change_in_log` **supports** (no numbers; logged change: shipping_policy)  
  _spec meaning: A shipping_policy change in the alignment window_

**Ruled out**
- price_promo via `price_promo.promo_code_errors` (deviation = 0.15)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0242: inconclusive, cause(s): none confirmed
Slice: toys / web / tail | Headline (code-owned): overall_kpi down 26% (none) | Ruled out: delivery_fee
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- none

**Ruled out**
- delivery_fee via `delivery_fee.stage_signature` (drop = 0.014)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0243: single, cause(s): inventory
Slice: toys / web / head | Headline (code-owned): cart_per_click down 28% (unavailable_share) | Ruled out: latency
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `inventory.unavailable_rise` **supports** (ratio = 3.4, rise_points = 0.083)  
  _spec meaning: Unavailable share in the affected categories up at least 5 points and at least 2 times baseline, rise started in the window_
- `inventory.cart_per_click_drop` **supports** (drop = 0.28)  
  _spec meaning: Add-to-cart per click down at least 10%_
- `inventory.top_items_unavailable` **supports** (share = 0.75)  
  _spec meaning: At least 15% of the baseline top-100 clicked items unavailable_

**Ruled out**
- latency via `latency.percentiles_rise` (p95_ratio = 1.07, timeout_ratio = 1.15)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0244: inconclusive, cause(s): none confirmed
Slice: home / web / torso | Headline (code-owned): overall_kpi down 50% (none) | Ruled out: inventory
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- none

**Ruled out**
- inventory via `inventory.unavailable_rise` (rise_points = 0.0038)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0245: single, cause(s): payment_failure
Slice: beauty / android / tail | Headline (code-owned): checkout_completion down 30% (primary_failure_share) | Ruled out: delivery_fee
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `payment_failure.stage_signature` **supports** (drop = 0.3, p_value = 0.00019, start_within = 0.025)  
  _spec meaning: Checkout completion rate down at least 10% (p below 0.01), and checkout start rate within 8%_
- `payment_failure.route_failure_rate` **supports** (ratio = 4.0)  
  _spec meaning: Primary-route failure rate at least 2 times baseline, starting in the alignment window_

**Ruled out**
- delivery_fee via `delivery_fee.stage_signature` (drop = 0.021)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0246: multi, cause(s): latency, price_promo
Slice: beauty / web / head | Headline (code-owned): click_share down 40% (slowdown_factor); checkout_completion down 15% (promo_code_order_share) | Ruled out: traffic_mix
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `latency.percentiles_rise` **supports** (p95_ratio = 2.3, timeout_rate = 0.0075, timeout_ratio = 6.2)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `latency.drop_is_broad` **supports** (segment_share = 0.13)  
  _spec meaning: No single segment explains more than 50% of the shortfall_
- `latency.deploy_in_log` **supports** (no numbers; logged change: deploy)  
  _spec meaning: A search-service deploy in the window_
- `price.change_in_data` **supports** (coverage_drop = 0.99, price_rise = 0.19)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price_promo.promo_code_errors` **supports** (ratio = 5.5)  
  _spec meaning: Promo-code error rate at least 3 times baseline, with a code end date in the alignment window_
- `price.change_in_log` **supports** (no numbers; logged change: promotion)  
  _spec meaning: A price_list or promotion change in the window_
- `price.cart_per_click_drop` **missing** (no numbers)  
  _spec meaning: Add-to-cart per click down less than 3%_

**Ruled out**
- traffic_mix via `mix.mix_effect_share` (mix_share = 0.18)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0247: single, cause(s): inventory
Slice: home / web / tail | Headline (code-owned): cart_per_click down 33% (unavailable_share) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `inventory.unavailable_rise` **supports** (ratio = 3.6, rise_points = 0.071)  
  _spec meaning: Unavailable share in the affected categories up at least 5 points and at least 2 times baseline, rise started in the window_
- `inventory.cart_per_click_drop` **supports** (drop = 0.33)  
  _spec meaning: Add-to-cart per click down at least 10%_

**Ruled out**
- ranking via `ranking.config_diff_material` (change = 0.0)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0248: single, cause(s): payment_failure
Slice: apparel / web / tail | Headline (code-owned): checkout_completion down 23% (primary_failure_share) | Ruled out: price_promo
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `payment_failure.stage_signature` **supports** (drop = 0.23, p_value = 0.00083, start_within = 0.018)  
  _spec meaning: Checkout completion rate down at least 10% (p below 0.01), and checkout start rate within 8%_
- `payment_failure.route_failure_rate` **supports** (ratio = 2.6)  
  _spec meaning: Primary-route failure rate at least 2 times baseline, starting in the alignment window_

**Ruled out**
- price_promo via `price_promo.promo_code_errors` (deviation = 0.081)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0249: single, cause(s): ranking
Slice: beauty / web / torso | Headline (code-owned): click_share down 39% (ranker_setting) | Ruled out: traffic_mix
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `ranking.change_in_log` **supports** (no numbers; logged change: ranker_config)  
  _spec meaning: A ranker_config change in the alignment window_
- `ranking.click_share_drop` **supports** (cart_within = 0.064, drop = 0.39, p_value = 0.00016)  
  _spec meaning: Click share down at least 10% (p below 0.01) and add-to-cart per click within 8%_
- `ranking.replay_quality_drop` **supports** (drop = 0.15)  
  _spec meaning: Average quality down at least 10% on the new settings_

**Ruled out**
- traffic_mix via `mix.mix_effect_share` (mix_share = 0.13)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0250: single, cause(s): price_promo
Slice: home / web / torso | Headline (code-owned): cart_per_click down 36% (price_multiplier) | Ruled out: latency
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `price.change_in_data` **supports** (coverage_drop = 0.7)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price.cart_per_click_drop` **supports** (click_within = 0.062, drop = 0.36)  
  _spec meaning: Add-to-cart per click down at least 10% and click share within 8%_
- `price_promo.promo_code_errors` **supports** (ratio = 5.7)  
  _spec meaning: Promo-code error rate at least 3 times baseline, with a code end date in the alignment window_

**Ruled out**
- latency via `latency.percentiles_rise` (p95_ratio = 1.03, timeout_ratio = 1.08)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0251: single, cause(s): delivery_fee
Slice: electronics / web / torso | Headline (code-owned): checkout_start down 13% (delivery_fee) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `delivery_fee.stage_signature` **supports** (drop = 0.13, other_stages_within = 0.023, p_value = 0.00015)  
  _spec meaning: Checkout start rate down at least 10% (p below 0.01), and click share and add-to-cart per click each within 8%_
- `delivery_fee.policy_change_in_log` **supports** (no numbers; logged change: shipping_policy)  
  _spec meaning: A shipping_policy change in the alignment window_
- `delivery_fee.fee_material` **supports** (raise = 0.32)  
  _spec meaning: The threshold or the fee raised by 25% or more_

**Ruled out**
- ranking via `ranking.config_diff_material` (change = 0.0)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0252: single, cause(s): delivery_fee
Slice: toys / web / torso | Headline (code-owned): checkout_start down 12% (delivery_fee) | Ruled out: payment_failure
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `delivery_fee.stage_signature` **supports** (drop = 0.12, other_stages_within = 0.017, p_value = 0.0012)  
  _spec meaning: Checkout start rate down at least 10% (p below 0.01), and click share and add-to-cart per click each within 8%_
- `delivery_fee.policy_change_in_log` **supports** (no numbers; logged change: shipping_policy)  
  _spec meaning: A shipping_policy change in the alignment window_
- `delivery_fee.fee_material` **supports** (raise = 0.42)  
  _spec meaning: The threshold or the fee raised by 25% or more_

**Ruled out**
- payment_failure via `payment_failure.stage_signature` (drop = 0.026)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0253: inconclusive, cause(s): none confirmed
Slice: apparel / web / head | Headline (code-owned): overall_kpi down 27% (none) | Ruled out: payment_failure
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- none

**Ruled out**
- payment_failure via `payment_failure.stage_signature` (drop = 0.036)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0254: single, cause(s): latency
Slice: home / web / torso | Headline (code-owned): click_share down 12% (slowdown_factor) | Ruled out: inventory
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `latency.percentiles_rise` **supports** (p95_ratio = 3.4, timeout_rate = 0.012, timeout_ratio = 5.4)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `latency.drop_is_broad` **supports** (segment_share = 0.31)  
  _spec meaning: No single segment explains more than 50% of the shortfall_

**Ruled out**
- inventory via `inventory.unavailable_rise` (rise_points = 0.0066)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0255: multi, cause(s): latency, price_promo
Slice: home / ios / head | Headline (code-owned): click_share down 35% (slowdown_factor); checkout_completion down 16% (promo_code_order_share) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `latency.percentiles_rise` **supports** (p95_ratio = 2.9, timeout_rate = 0.0064, timeout_ratio = 5.7)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `latency.drop_is_broad` **supports** (segment_share = 0.35)  
  _spec meaning: No single segment explains more than 50% of the shortfall_
- `price.change_in_data` **supports** (price_rise = 0.13)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price_promo.promo_code_errors` **supports** (ratio = 4.0)  
  _spec meaning: Promo-code error rate at least 3 times baseline, with a code end date in the alignment window_
- `price.cart_per_click_drop` **missing** (no numbers)  
  _spec meaning: Add-to-cart per click down less than 3%_

**Ruled out**
- ranking via `ranking.config_diff_material` (change = 0.0)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0256: single, cause(s): traffic_mix
Slice: home / android / tail | Headline (code-owned): overall_kpi down 26% (android_share) | Ruled out: latency
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `mix.mix_effect_share` **supports** (mix_share = 0.79, rate_share = 0.29)  
  _spec meaning: Mix share at least 60% and the rate effect at most 40% of the total change_
- `mix.segment_rates_flat` **supports** (fall = 0.053, p_value = 0.00026)  
  _spec meaning: Every segment with at least 15% of traffic is down less than 8%_

**Ruled out**
- latency via `latency.percentiles_rise` (p95_ratio = 1.05, timeout_ratio = 1.36)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0257: inconclusive, cause(s): none confirmed
Slice: home / ios / tail | Headline (code-owned): overall_kpi down 44% (none) | Ruled out: payment_failure
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- none

**Ruled out**
- payment_failure via `payment_failure.route_failure_rate` (deviation = 0.12)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0258: single, cause(s): ranking
Slice: beauty / web / torso | Headline (code-owned): click_share down 28% (ranker_setting) | Ruled out: price_promo
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `ranking.change_in_log` **supports** (no numbers; logged change: ranker_config)  
  _spec meaning: A ranker_config change in the alignment window_
- `ranking.click_share_drop` **supports** (cart_within = 0.057, drop = 0.28, p_value = 0.00051)  
  _spec meaning: Click share down at least 10% (p below 0.01) and add-to-cart per click within 8%_
- `ranking.replay_quality_drop` **supports** (drop = 0.23)  
  _spec meaning: Average quality down at least 10% on the new settings_
- `ranking.config_diff_material` **supports** (change = 0.42)  
  _spec meaning: At least one setting changed by 25% or more_

**Ruled out**
- price_promo via `price_promo.promo_code_errors` (deviation = 0.13)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0259: single, cause(s): payment_failure
Slice: electronics / ios / tail | Headline (code-owned): checkout_completion down 44% (primary_failure_share) | Ruled out: price_promo
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `payment_failure.stage_signature` **supports** (drop = 0.44, p_value = 0.0061, start_within = 0.061)  
  _spec meaning: Checkout completion rate down at least 10% (p below 0.01), and checkout start rate within 8%_
- `payment_failure.route_failure_rate` **supports** (ratio = 3.7)  
  _spec meaning: Primary-route failure rate at least 2 times baseline, starting in the alignment window_

**Ruled out**
- price_promo via `price_promo.promo_code_errors` (deviation = 0.11)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0260: single, cause(s): payment_failure
Slice: beauty / android / torso | Headline (code-owned): checkout_completion down 12% (primary_failure_share) | Ruled out: traffic_mix
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `payment_failure.stage_signature` **supports** (drop = 0.12, p_value = 0.00049, start_within = 0.054)  
  _spec meaning: Checkout completion rate down at least 10% (p below 0.01), and checkout start rate within 8%_
- `payment_failure.route_failure_rate` **supports** (ratio = 3.7)  
  _spec meaning: Primary-route failure rate at least 2 times baseline, starting in the alignment window_

**Ruled out**
- traffic_mix via `mix.mix_effect_share` (mix_share = 0.16)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0261: single, cause(s): payment_failure
Slice: apparel / ios / tail | Headline (code-owned): checkout_completion down 19% (primary_failure_share) | Ruled out: traffic_mix
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `payment_failure.stage_signature` **supports** (drop = 0.19, p_value = 0.00018, start_within = 0.023)  
  _spec meaning: Checkout completion rate down at least 10% (p below 0.01), and checkout start rate within 8%_
- `payment_failure.route_failure_rate` **supports** (ratio = 3.2)  
  _spec meaning: Primary-route failure rate at least 2 times baseline, starting in the alignment window_

**Ruled out**
- traffic_mix via `mix.mix_effect_share` (mix_share = 0.11)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0262: single, cause(s): traffic_mix
Slice: electronics / android / torso | Headline (code-owned): overall_kpi down 26% (android_share) | Ruled out: inventory
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `mix.mix_effect_share` **supports** (mix_share = 0.68, rate_share = 0.3)  
  _spec meaning: Mix share at least 60% and the rate effect at most 40% of the total change_
- `mix.segment_rates_flat` **supports** (fall = 0.05, p_value = 0.00043)  
  _spec meaning: Every segment with at least 15% of traffic is down less than 8%_

**Ruled out**
- inventory via `inventory.unavailable_rise` (rise_points = 0.0023)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0263: multi, cause(s): delivery_fee, price_promo
Slice: electronics / android / tail | Headline (code-owned): checkout_start down 18% (free_delivery_threshold); cart_per_click down 18% (price_multiplier) | Ruled out: payment_failure
Model: gemini-2.5-flash-ptu, 2 attempt(s)

**Readings**
- `delivery_fee.stage_signature` **supports** (drop = 0.18, other_stages_within = 0.03, p_value = 0.00058)  
  _spec meaning: Checkout start rate down at least 10% (p below 0.01), and click share and add-to-cart per click each within 8%_
- `delivery_fee.policy_change_in_log` **supports** (no numbers; logged change: shipping_policy)  
  _spec meaning: A shipping_policy change in the alignment window_
- `price.change_in_data` **supports** (coverage_drop = 0.75, price_rise = 0.12)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price.cart_per_click_drop` **supports** (click_within = 0.052, drop = 0.18)  
  _spec meaning: Add-to-cart per click down at least 10% and click share within 8%_

**Ruled out**
- payment_failure via `payment_failure.stage_signature` (drop = 0.038)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0264: single, cause(s): traffic_mix
Slice: toys / android / tail | Headline (code-owned): overall_kpi down 21% (android_share) | Ruled out: payment_failure
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `mix.mix_effect_share` **supports** (mix_share = 0.79, rate_share = 0.18)  
  _spec meaning: Mix share at least 60% and the rate effect at most 40% of the total change_
- `mix.segment_rates_flat` **supports** (fall = 0.019, p_value = 0.0004)  
  _spec meaning: Every segment with at least 15% of traffic is down less than 8%_

**Ruled out**
- payment_failure via `payment_failure.stage_signature` (drop = 0.033)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0265: single, cause(s): ranking
Slice: toys / web / head | Headline (code-owned): click_share down 29% (ranker_setting) | Ruled out: traffic_mix
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `ranking.change_in_log` **supports** (no numbers; logged change: ranker_config)  
  _spec meaning: A ranker_config change in the alignment window_
- `ranking.click_share_drop` **supports** (cart_within = 0.032, drop = 0.29, p_value = 7.7e-05)  
  _spec meaning: Click share down at least 10% (p below 0.01) and add-to-cart per click within 8%_
- `ranking.replay_quality_drop` **supports** (drop = 0.16)  
  _spec meaning: Average quality down at least 10% on the new settings_

**Ruled out**
- traffic_mix via `mix.mix_effect_share` (mix_share = 0.18)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0266: single, cause(s): price_promo
Slice: apparel / ios / torso | Headline (code-owned): cart_per_click down 31% (price_multiplier) | Ruled out: latency
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `price.change_in_data` **supports** (coverage_drop = 0.99)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price.cart_per_click_drop` **supports** (click_within = 0.024, drop = 0.31)  
  _spec meaning: Add-to-cart per click down at least 10% and click share within 8%_

**Ruled out**
- latency via `latency.percentiles_rise` (p95_ratio = 1.06, timeout_ratio = 1.29)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0267: single, cause(s): traffic_mix
Slice: apparel / android / tail | Headline (code-owned): overall_kpi down 15% (tail_share) | Ruled out: inventory
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `mix.mix_effect_share` **supports** (mix_share = 0.76, rate_share = 0.16)  
  _spec meaning: Mix share at least 60% and the rate effect at most 40% of the total change_
- `mix.segment_rates_flat` **supports** (fall = 0.047, p_value = 0.00023)  
  _spec meaning: Every segment with at least 15% of traffic is down less than 8%_

**Ruled out**
- inventory via `inventory.unavailable_rise` (rise_points = 0.0074)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0268: single, cause(s): inventory
Slice: toys / android / tail | Headline (code-owned): cart_per_click down 16% (unavailable_share) | Ruled out: delivery_fee
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `inventory.unavailable_rise` **supports** (ratio = 4.1, rise_points = 0.075)  
  _spec meaning: Unavailable share in the affected categories up at least 5 points and at least 2 times baseline, rise started in the window_
- `inventory.cart_per_click_drop` **supports** (drop = 0.16)  
  _spec meaning: Add-to-cart per click down at least 10%_

**Ruled out**
- delivery_fee via `delivery_fee.stage_signature` (drop = 0.023)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0269: single, cause(s): delivery_fee
Slice: electronics / web / head | Headline (code-owned): checkout_start down 17% (free_delivery_threshold) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `delivery_fee.stage_signature` **supports** (drop = 0.17, other_stages_within = 0.054, p_value = 0.00082)  
  _spec meaning: Checkout start rate down at least 10% (p below 0.01), and click share and add-to-cart per click each within 8%_
- `delivery_fee.policy_change_in_log` **supports** (no numbers; logged change: shipping_policy)  
  _spec meaning: A shipping_policy change in the alignment window_
- `delivery_fee.fee_material` **supports** (raise = 0.38)  
  _spec meaning: The threshold or the fee raised by 25% or more_

**Ruled out**
- ranking via `ranking.config_diff_material` (change = 0.0)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0270: single, cause(s): latency
Slice: toys / android / head | Headline (code-owned): click_share down 50% (slowdown_factor) | Ruled out: payment_failure
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `latency.percentiles_rise` **supports** (p95_ratio = 2.6, timeout_rate = 0.011)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `latency.drop_is_broad` **supports** (segment_share = 0.11)  
  _spec meaning: No single segment explains more than 50% of the shortfall_

**Ruled out**
- payment_failure via `payment_failure.stage_signature` (drop = 0.035)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0271: single, cause(s): latency
Slice: toys / web / tail | Headline (code-owned): click_share down 38% (slowdown_factor) | Ruled out: payment_failure
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `latency.percentiles_rise` **supports** (p95_ratio = 2.8, timeout_rate = 0.0088, timeout_ratio = 3.9)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `latency.drop_is_broad` **supports** (segment_share = 0.18)  
  _spec meaning: No single segment explains more than 50% of the shortfall_

**Ruled out**
- payment_failure via `payment_failure.stage_signature` (drop = 0.032)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0272: transient, cause(s): none confirmed
Slice: apparel / ios / tail | Headline (code-owned): overall_kpi down 13% (none) | Ruled out: n/a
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

## inc-0273: single, cause(s): delivery_fee
Slice: electronics / android / torso | Headline (code-owned): checkout_start down 31% (delivery_fee) | Ruled out: inventory
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `delivery_fee.stage_signature` **supports** (drop = 0.31, other_stages_within = 0.053, p_value = 0.00016)  
  _spec meaning: Checkout start rate down at least 10% (p below 0.01), and click share and add-to-cart per click each within 8%_
- `delivery_fee.policy_change_in_log` **supports** (no numbers; logged change: shipping_policy)  
  _spec meaning: A shipping_policy change in the alignment window_
- `delivery_fee.fee_material` **supports** (raise = 0.54)  
  _spec meaning: The threshold or the fee raised by 25% or more_

**Ruled out**
- inventory via `inventory.unavailable_rise` (rise_points = 0.0068)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0274: single, cause(s): delivery_fee
Slice: beauty / ios / tail | Headline (code-owned): checkout_start down 18% (free_delivery_threshold) | Ruled out: latency
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `delivery_fee.stage_signature` **supports** (drop = 0.18, other_stages_within = 0.052, p_value = 0.00082)  
  _spec meaning: Checkout start rate down at least 10% (p below 0.01), and click share and add-to-cart per click each within 8%_
- `delivery_fee.policy_change_in_log` **supports** (no numbers; logged change: shipping_policy)  
  _spec meaning: A shipping_policy change in the alignment window_
- `delivery_fee.fee_material` **supports** (raise = 0.46)  
  _spec meaning: The threshold or the fee raised by 25% or more_

**Ruled out**
- latency via `latency.percentiles_rise` (p95_ratio = 1.1, timeout_ratio = 1.37)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0275: single, cause(s): ranking
Slice: apparel / android / head | Headline (code-owned): click_share down 36% (ranker_setting) | Ruled out: payment_failure
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `ranking.change_in_log` **supports** (no numbers; logged change: ranker_config)  
  _spec meaning: A ranker_config change in the alignment window_
- `ranking.click_share_drop` **supports** (cart_within = 0.036, drop = 0.36, p_value = 0.00031)  
  _spec meaning: Click share down at least 10% (p below 0.01) and add-to-cart per click within 8%_
- `ranking.replay_quality_drop` **supports** (drop = 0.15)  
  _spec meaning: Average quality down at least 10% on the new settings_

**Ruled out**
- payment_failure via `payment_failure.route_failure_rate` (deviation = 0.15)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0276: single, cause(s): payment_failure
Slice: electronics / web / head | Headline (code-owned): checkout_completion down 16% (primary_failure_share) | Ruled out: latency
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `payment_failure.stage_signature` **supports** (drop = 0.16, p_value = 0.0027, start_within = 0.028)  
  _spec meaning: Checkout completion rate down at least 10% (p below 0.01), and checkout start rate within 8%_
- `payment_failure.route_failure_rate` **supports** (ratio = 4.7)  
  _spec meaning: Primary-route failure rate at least 2 times baseline, starting in the alignment window_

**Ruled out**
- latency via `latency.percentiles_rise` (p95_ratio = 1.13, timeout_ratio = 1.12)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0277: single, cause(s): ranking
Slice: electronics / android / tail | Headline (code-owned): click_share down 40% (ranker_setting) | Ruled out: delivery_fee
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `ranking.change_in_log` **supports** (no numbers; logged change: ranker_config)  
  _spec meaning: A ranker_config change in the alignment window_
- `ranking.click_share_drop` **supports** (cart_within = 0.061, drop = 0.4, p_value = 0.0012)  
  _spec meaning: Click share down at least 10% (p below 0.01) and add-to-cart per click within 8%_
- `ranking.config_diff_material` **supports** (change = 0.31)  
  _spec meaning: At least one setting changed by 25% or more_

**Ruled out**
- delivery_fee via `delivery_fee.stage_signature` (drop = 0.023)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0278: single, cause(s): ranking
Slice: home / android / head | Headline (code-owned): click_share down 49% (ranker_setting) | Ruled out: delivery_fee
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `ranking.change_in_log` **supports** (no numbers; logged change: ranker_config)  
  _spec meaning: A ranker_config change in the alignment window_
- `ranking.click_share_drop` **supports** (cart_within = 0.053, drop = 0.49, p_value = 0.00037)  
  _spec meaning: Click share down at least 10% (p below 0.01) and add-to-cart per click within 8%_
- `ranking.replay_quality_drop` **supports** (drop = 0.16)  
  _spec meaning: Average quality down at least 10% on the new settings_

**Ruled out**
- delivery_fee via `delivery_fee.stage_signature` (drop = 0.028)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0279: single, cause(s): payment_failure
Slice: apparel / ios / torso | Headline (code-owned): checkout_completion down 24% (primary_failure_share) | Ruled out: inventory
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `payment_failure.stage_signature` **supports** (drop = 0.24, p_value = 7.5e-05, start_within = 0.025)  
  _spec meaning: Checkout completion rate down at least 10% (p below 0.01), and checkout start rate within 8%_
- `payment_failure.route_failure_rate` **supports** (ratio = 2.8)  
  _spec meaning: Primary-route failure rate at least 2 times baseline, starting in the alignment window_

**Ruled out**
- inventory via `inventory.unavailable_rise` (rise_points = 0.0036)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0280: single, cause(s): traffic_mix
Slice: beauty / android / head | Headline (code-owned): overall_kpi down 22% (android_share) | Ruled out: delivery_fee
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `mix.mix_effect_share` **supports** (mix_share = 0.88, rate_share = 0.1)  
  _spec meaning: Mix share at least 60% and the rate effect at most 40% of the total change_
- `mix.segment_rates_flat` **supports** (fall = 0.026, p_value = 0.0019)  
  _spec meaning: Every segment with at least 15% of traffic is down less than 8%_

**Ruled out**
- delivery_fee via `delivery_fee.stage_signature` (drop = 0.026)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0281: multi, cause(s): delivery_fee, inventory
Slice: apparel / ios / head | Headline (code-owned): checkout_start down 19% (delivery_fee); cart_per_click down 14% (unavailable_share) | Ruled out: price_promo
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `delivery_fee.stage_signature` **supports** (drop = 0.19, other_stages_within = 0.042, p_value = 0.00047)  
  _spec meaning: Checkout start rate down at least 10% (p below 0.01), and click share and add-to-cart per click each within 8%_
- `delivery_fee.policy_change_in_log` **supports** (no numbers; logged change: shipping_policy)  
  _spec meaning: A shipping_policy change in the alignment window_
- `inventory.unavailable_rise` **supports** (ratio = 3.4, rise_points = 0.06)  
  _spec meaning: Unavailable share in the affected categories up at least 5 points and at least 2 times baseline, rise started in the window_
- `inventory.cart_per_click_drop` **supports** (drop = 0.14)  
  _spec meaning: Add-to-cart per click down at least 10%_

**Ruled out**
- price_promo via `price_promo.promo_code_errors` (deviation = 0.075)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0282: single, cause(s): price_promo
Slice: toys / web / head | Headline (code-owned): cart_per_click down 32% (promotion_coverage_multiplier) | Ruled out: delivery_fee
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `price.change_in_data` **supports** (coverage_drop = 0.99)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price.cart_per_click_drop` **supports** (click_within = 0.039, drop = 0.32)  
  _spec meaning: Add-to-cart per click down at least 10% and click share within 8%_

**Ruled out**
- delivery_fee via `delivery_fee.stage_signature` (drop = 0.018)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0283: false_lead, cause(s): delivery_fee
Slice: electronics / ios / tail | Headline (code-owned): checkout_start down 13% (delivery_fee) | Ruled out: price_promo
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `delivery_fee.stage_signature` **supports** (drop = 0.13, other_stages_within = 0.024, p_value = 0.0028)  
  _spec meaning: Checkout start rate down at least 10% (p below 0.01), and click share and add-to-cart per click each within 8%_
- `delivery_fee.policy_change_in_log` **supports** (no numbers; logged change: shipping_policy)  
  _spec meaning: A shipping_policy change in the alignment window_
- `delivery_fee.fee_material` **supports** (raise = 0.47)  
  _spec meaning: The threshold or the fee raised by 25% or more_

**Ruled out**
- price_promo via `price_promo.promo_code_errors` (deviation = 0.065)

**Decoy**: promotion: "Updated promotional banner text and call-to-action for seasonal sale. No changes to discount percentages or eligibility." (234 min before onset)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0284: transient, cause(s): none confirmed
Slice: apparel / web / head | Headline (code-owned): overall_kpi down 10% (none) | Ruled out: n/a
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

## inc-0285: multi, cause(s): delivery_fee, latency
Slice: toys / ios / head | Headline (code-owned): checkout_start down 28% (free_delivery_threshold); click_share down 20% (slowdown_factor) | Ruled out: price_promo
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `delivery_fee.stage_signature` **supports** (drop = 0.28, other_stages_within = 0.03, p_value = 0.0002)  
  _spec meaning: Checkout start rate down at least 10% (p below 0.01), and click share and add-to-cart per click each within 8%_
- `delivery_fee.policy_change_in_log` **supports** (no numbers; logged change: shipping_policy)  
  _spec meaning: A shipping_policy change in the alignment window_
- `delivery_fee.fee_material` **supports** (raise = 0.31)  
  _spec meaning: The threshold or the fee raised by 25% or more_
- `latency.percentiles_rise` **supports** (p95_ratio = 2.3, timeout_rate = 0.008, timeout_ratio = 5.2)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `latency.drop_is_broad` **supports** (segment_share = 0.28)  
  _spec meaning: No single segment explains more than 50% of the shortfall_

**Ruled out**
- price_promo via `price_promo.promo_code_errors` (deviation = 0.044)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0286: inconclusive, cause(s): none confirmed
Slice: electronics / android / head | Headline (code-owned): overall_kpi down 37% (none) | Ruled out: inventory
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- none

**Ruled out**
- inventory via `inventory.unavailable_rise` (rise_points = 0.0038)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0287: multi, cause(s): latency, price_promo
Slice: home / ios / tail | Headline (code-owned): click_share down 26% (slowdown_factor); checkout_completion down 22% (promo_code_leave_share) | Ruled out: traffic_mix
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `latency.percentiles_rise` **supports** (p95_ratio = 2.5, timeout_rate = 0.012, timeout_ratio = 4.7)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `latency.drop_is_broad` **supports** (segment_share = 0.34)  
  _spec meaning: No single segment explains more than 50% of the shortfall_
- `latency.deploy_in_log` **missing** (no numbers)
- `price.change_in_data` **supports** (coverage_drop = 0.99, price_rise = 0.1)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price.cart_per_click_drop` **missing** (no numbers)  
  _spec meaning: Add-to-cart per click down less than 3%_
- `price.change_in_log` **missing** (no numbers)
- `price_promo.promo_code_errors` **supports** (ratio = 6.7)  
  _spec meaning: Promo-code error rate at least 3 times baseline, with a code end date in the alignment window_

**Ruled out**
- traffic_mix via `mix.mix_effect_share` (mix_share = 0.16)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0288: single, cause(s): ranking
Slice: beauty / ios / torso | Headline (code-owned): click_share down 40% (ranker_setting) | Ruled out: payment_failure
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `ranking.change_in_log` **supports** (no numbers; logged change: ranker_config)  
  _spec meaning: A ranker_config change in the alignment window_
- `ranking.click_share_drop` **supports** (cart_within = 0.039, drop = 0.4, p_value = 0.00048)  
  _spec meaning: Click share down at least 10% (p below 0.01) and add-to-cart per click within 8%_
- `ranking.replay_quality_drop` **supports** (drop = 0.23)  
  _spec meaning: Average quality down at least 10% on the new settings_

**Ruled out**
- payment_failure via `payment_failure.route_failure_rate` (deviation = 0.08)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0289: single, cause(s): price_promo
Slice: toys / android / head | Headline (code-owned): checkout_completion down 23% (promo_code_leave_share) | Ruled out: traffic_mix
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `price.change_in_data` **supports** (coverage_drop = 0.99, price_rise = 0.15)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price_promo.promo_code_errors` **supports** (ratio = 4.8)  
  _spec meaning: Promo-code error rate at least 3 times baseline, with a code end date in the alignment window_
- `price.cart_per_click_drop` **missing** (no numbers)  
  _spec meaning: Add-to-cart per click down less than 3%_

**Ruled out**
- traffic_mix via `mix.mix_effect_share` (mix_share = 0.13)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0290: false_lead, cause(s): inventory
Slice: home / android / torso | Headline (code-owned): cart_per_click down 36% (unavailable_share) | Ruled out: price_promo
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `inventory.unavailable_rise` **supports** (ratio = 5.0, rise_points = 0.11)  
  _spec meaning: Unavailable share in the affected categories up at least 5 points and at least 2 times baseline, rise started in the window_
- `inventory.top_items_unavailable` **supports** (share = 0.48)  
  _spec meaning: At least 15% of the baseline top-100 clicked items unavailable_
- `inventory.cart_per_click_drop` **supports** (drop = 0.36)  
  _spec meaning: Add-to-cart per click down at least 10%_

**Ruled out**
- price_promo via `price_promo.promo_code_errors` (deviation = 0.12)

**Decoy**: promotion: "Updated promotional banner for seasonal clearance sale, adjusting display frequency across several product categories." (294 min before onset)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0291: single, cause(s): ranking
Slice: home / web / torso | Headline (code-owned): click_share down 12% (ranker_setting) | Ruled out: inventory
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `ranking.change_in_log` **supports** (no numbers; logged change: ranker_config)  
  _spec meaning: A ranker_config change in the alignment window_
- `ranking.click_share_drop` **supports** (cart_within = 0.042, drop = 0.12, p_value = 0.0046)  
  _spec meaning: Click share down at least 10% (p below 0.01) and add-to-cart per click within 8%_
- `ranking.replay_quality_drop` **supports** (drop = 0.2)  
  _spec meaning: Average quality down at least 10% on the new settings_

**Ruled out**
- inventory via `inventory.unavailable_rise` (rise_points = 0.0051)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0292: single, cause(s): delivery_fee
Slice: apparel / ios / head | Headline (code-owned): checkout_start down 17% (free_delivery_threshold) | Ruled out: price_promo
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `delivery_fee.stage_signature` **supports** (drop = 0.17, other_stages_within = 0.026, p_value = 0.0054)  
  _spec meaning: Checkout start rate down at least 10% (p below 0.01), and click share and add-to-cart per click each within 8%_
- `delivery_fee.policy_change_in_log` **supports** (no numbers; logged change: shipping_policy)  
  _spec meaning: A shipping_policy change in the alignment window_
- `delivery_fee.fee_material` **supports** (raise = 0.52)  
  _spec meaning: The threshold or the fee raised by 25% or more_

**Ruled out**
- price_promo via `price_promo.promo_code_errors` (deviation = 0.1)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0293: single, cause(s): delivery_fee
Slice: beauty / android / head | Headline (code-owned): checkout_start down 16% (delivery_fee) | Ruled out: traffic_mix
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `delivery_fee.stage_signature` **supports** (drop = 0.16, other_stages_within = 0.061, p_value = 0.00019)  
  _spec meaning: Checkout start rate down at least 10% (p below 0.01), and click share and add-to-cart per click each within 8%_
- `delivery_fee.policy_change_in_log` **supports** (no numbers; logged change: shipping_policy)  
  _spec meaning: A shipping_policy change in the alignment window_
- `delivery_fee.fee_material` **supports** (raise = 0.35)  
  _spec meaning: The threshold or the fee raised by 25% or more_

**Ruled out**
- traffic_mix via `mix.mix_effect_share` (mix_share = 0.054)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0294: single, cause(s): payment_failure
Slice: home / android / torso | Headline (code-owned): checkout_completion down 24% (primary_failure_share) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `payment_failure.stage_signature` **supports** (drop = 0.24, p_value = 7e-05, start_within = 0.027)  
  _spec meaning: Checkout completion rate down at least 10% (p below 0.01), and checkout start rate within 8%_
- `payment_failure.route_failure_rate` **supports** (ratio = 4.3)  
  _spec meaning: Primary-route failure rate at least 2 times baseline, starting in the alignment window_

**Ruled out**
- ranking via `ranking.config_diff_material` (change = 0.0)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0295: inconclusive, cause(s): none confirmed
Slice: toys / android / torso | Headline (code-owned): overall_kpi down 34% (none) | Ruled out: delivery_fee
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- none

**Ruled out**
- delivery_fee via `delivery_fee.stage_signature` (drop = 0.02)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0296: inconclusive, cause(s): none confirmed
Slice: apparel / ios / head | Headline (code-owned): overall_kpi down 50% (none) | Ruled out: traffic_mix
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- none

**Ruled out**
- traffic_mix via `mix.mix_effect_share` (mix_share = 0.19)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0297: single, cause(s): inventory
Slice: toys / android / torso | Headline (code-owned): cart_per_click down 19% (unavailable_share) | Ruled out: latency
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `inventory.unavailable_rise` **supports** (ratio = 3.6, rise_points = 0.12)  
  _spec meaning: Unavailable share in the affected categories up at least 5 points and at least 2 times baseline, rise started in the window_
- `inventory.top_items_unavailable` **supports** (share = 0.47)  
  _spec meaning: At least 15% of the baseline top-100 clicked items unavailable_
- `inventory.cart_per_click_drop` **supports** (drop = 0.19)  
  _spec meaning: Add-to-cart per click down at least 10%_

**Ruled out**
- latency via `latency.percentiles_rise` (p95_ratio = 1.11, timeout_ratio = 1.21)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0298: single, cause(s): delivery_fee
Slice: home / web / head | Headline (code-owned): checkout_start down 13% (free_delivery_threshold) | Ruled out: inventory
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `delivery_fee.stage_signature` **supports** (drop = 0.13, other_stages_within = 0.03, p_value = 0.0024)  
  _spec meaning: Checkout start rate down at least 10% (p below 0.01), and click share and add-to-cart per click each within 8%_
- `delivery_fee.policy_change_in_log` **supports** (no numbers; logged change: shipping_policy)  
  _spec meaning: A shipping_policy change in the alignment window_
- `delivery_fee.fee_material` **supports** (raise = 0.57)  
  _spec meaning: The threshold or the fee raised by 25% or more_

**Ruled out**
- inventory via `inventory.unavailable_rise` (rise_points = 0.0054)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0299: single, cause(s): latency
Slice: toys / ios / head | Headline (code-owned): click_share down 43% (slowdown_factor) | Ruled out: inventory
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `latency.percentiles_rise` **supports** (p95_ratio = 2.3, timeout_rate = 0.008, timeout_ratio = 6.1)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `latency.drop_is_broad` **supports** (segment_share = 0.16)  
  _spec meaning: No single segment explains more than 50% of the shortfall_

**Ruled out**
- inventory via `inventory.unavailable_rise` (rise_points = 0.0027)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0300: single, cause(s): delivery_fee
Slice: home / android / tail | Headline (code-owned): checkout_start down 16% (delivery_fee) | Ruled out: price_promo
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `delivery_fee.stage_signature` **supports** (drop = 0.16, other_stages_within = 0.034, p_value = 0.00037)  
  _spec meaning: Checkout start rate down at least 10% (p below 0.01), and click share and add-to-cart per click each within 8%_
- `delivery_fee.policy_change_in_log` **supports** (no numbers; logged change: shipping_policy)  
  _spec meaning: A shipping_policy change in the alignment window_
- `delivery_fee.fee_material` **supports** (raise = 0.44)  
  _spec meaning: The threshold or the fee raised by 25% or more_

**Ruled out**
- price_promo via `price_promo.promo_code_errors` (deviation = 0.073)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0301: single, cause(s): delivery_fee
Slice: toys / android / head | Headline (code-owned): checkout_start down 12% (delivery_fee) | Ruled out: traffic_mix
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `delivery_fee.stage_signature` **supports** (drop = 0.12, other_stages_within = 0.055, p_value = 7.6e-05)  
  _spec meaning: Checkout start rate down at least 10% (p below 0.01), and click share and add-to-cart per click each within 8%_
- `delivery_fee.policy_change_in_log` **supports** (no numbers; logged change: shipping_policy)  
  _spec meaning: A shipping_policy change in the alignment window_
- `delivery_fee.fee_material` **supports** (raise = 0.52)  
  _spec meaning: The threshold or the fee raised by 25% or more_

**Ruled out**
- traffic_mix via `mix.mix_effect_share` (mix_share = 0.16)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0302: single, cause(s): latency
Slice: toys / android / torso | Headline (code-owned): click_share down 11% (slowdown_factor) | Ruled out: traffic_mix
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `latency.percentiles_rise` **supports** (p95_ratio = 2.1, timeout_rate = 0.0078, timeout_ratio = 4.3)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `latency.drop_is_broad` **supports** (segment_share = 0.23)  
  _spec meaning: No single segment explains more than 50% of the shortfall_

**Ruled out**
- traffic_mix via `mix.mix_effect_share` (mix_share = 0.16)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0303: single, cause(s): inventory
Slice: apparel / ios / tail | Headline (code-owned): cart_per_click down 13% (unavailable_share) | Ruled out: delivery_fee
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `inventory.unavailable_rise` **supports** (ratio = 2.9, rise_points = 0.084)  
  _spec meaning: Unavailable share in the affected categories up at least 5 points and at least 2 times baseline, rise started in the window_
- `inventory.top_items_unavailable` **supports** (share = 0.33)  
  _spec meaning: At least 15% of the baseline top-100 clicked items unavailable_
- `inventory.cart_per_click_drop` **supports** (drop = 0.13)  
  _spec meaning: Add-to-cart per click down at least 10%_

**Ruled out**
- delivery_fee via `delivery_fee.stage_signature` (drop = 0.014)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0304: transient, cause(s): none confirmed
Slice: home / ios / head | Headline (code-owned): overall_kpi down 17% (none) | Ruled out: n/a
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

## inc-0305: inconclusive, cause(s): none confirmed
Slice: electronics / ios / torso | Headline (code-owned): overall_kpi down 20% (none) | Ruled out: payment_failure
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- none

**Ruled out**
- payment_failure via `payment_failure.stage_signature` (drop = 0.012)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0306: single, cause(s): latency
Slice: beauty / web / torso | Headline (code-owned): click_share down 16% (slowdown_factor) | Ruled out: inventory
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `latency.percentiles_rise` **supports** (p95_ratio = 2.5, timeout_rate = 0.0084)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `latency.drop_is_broad` **supports** (segment_share = 0.24)  
  _spec meaning: No single segment explains more than 50% of the shortfall_

**Ruled out**
- inventory via `inventory.unavailable_rise` (rise_points = 0.0065)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0307: single, cause(s): delivery_fee
Slice: toys / ios / torso | Headline (code-owned): checkout_start down 35% (delivery_fee) | Ruled out: price_promo
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `delivery_fee.stage_signature` **supports** (drop = 0.35, other_stages_within = 0.056, p_value = 0.00058)  
  _spec meaning: Checkout start rate down at least 10% (p below 0.01), and click share and add-to-cart per click each within 8%_
- `delivery_fee.policy_change_in_log` **supports** (no numbers; logged change: shipping_policy)  
  _spec meaning: A shipping_policy change in the alignment window_
- `delivery_fee.fee_material` **supports** (raise = 0.48)  
  _spec meaning: The threshold or the fee raised by 25% or more_

**Ruled out**
- price_promo via `price_promo.promo_code_errors` (deviation = 0.09)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0308: multi, cause(s): inventory, traffic_mix
Slice: toys / android / tail | Headline (code-owned): cart_per_click down 29% (unavailable_share); overall_kpi down 22% (tail_share) | Ruled out: payment_failure
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `inventory.unavailable_rise` **supports** (ratio = 3.2, rise_points = 0.076)  
  _spec meaning: Unavailable share in the affected categories up at least 5 points and at least 2 times baseline, rise started in the window_
- `inventory.cart_per_click_drop` **supports** (drop = 0.29)  
  _spec meaning: Add-to-cart per click down at least 10%_
- `mix.mix_effect_share` **supports** (mix_share = 0.86, rate_share = 0.16)  
  _spec meaning: Mix share at least 60% and the rate effect at most 40% of the total change_
- `mix.segment_rates_flat` **supports** (fall = 0.063, p_value = 0.0026)  
  _spec meaning: Every segment with at least 15% of traffic is down less than 8%_

**Ruled out**
- payment_failure via `payment_failure.stage_signature` (drop = 0.038)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0309: single, cause(s): ranking
Slice: home / ios / head | Headline (code-owned): click_share down 28% (ranker_setting) | Ruled out: price_promo
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `ranking.change_in_log` **supports** (no numbers; logged change: ranker_config)  
  _spec meaning: A ranker_config change in the alignment window_
- `ranking.click_share_drop` **supports** (cart_within = 0.039, drop = 0.28, p_value = 0.00039)  
  _spec meaning: Click share down at least 10% (p below 0.01) and add-to-cart per click within 8%_
- `ranking.replay_quality_drop` **supports** (drop = 0.21)  
  _spec meaning: Average quality down at least 10% on the new settings_

**Ruled out**
- price_promo via `price_promo.promo_code_errors` (deviation = 0.046)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0310: single, cause(s): payment_failure
Slice: electronics / ios / tail | Headline (code-owned): checkout_completion down 14% (primary_failure_share) | Ruled out: traffic_mix
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `payment_failure.stage_signature` **supports** (drop = 0.14, p_value = 0.00049, start_within = 0.019)  
  _spec meaning: Checkout completion rate down at least 10% (p below 0.01), and checkout start rate within 8%_
- `payment_failure.route_failure_rate` **supports** (ratio = 3.0)  
  _spec meaning: Primary-route failure rate at least 2 times baseline, starting in the alignment window_

**Ruled out**
- traffic_mix via `mix.mix_effect_share` (mix_share = 0.15)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0311: multi, cause(s): delivery_fee, inventory
Slice: home / web / tail | Headline (code-owned): checkout_start down 28% (free_delivery_threshold); cart_per_click down 22% (unavailable_share) | Ruled out: traffic_mix
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `delivery_fee.stage_signature` **supports** (drop = 0.28, other_stages_within = 0.056, p_value = 0.00012)  
  _spec meaning: Checkout start rate down at least 10% (p below 0.01), and click share and add-to-cart per click each within 8%_
- `delivery_fee.policy_change_in_log` **supports** (no numbers; logged change: shipping_policy)  
  _spec meaning: A shipping_policy change in the alignment window_
- `delivery_fee.fee_material` **supports** (raise = 0.51)  
  _spec meaning: The threshold or the fee raised by 25% or more_
- `inventory.unavailable_rise` **supports** (ratio = 3.5, rise_points = 0.068)  
  _spec meaning: Unavailable share in the affected categories up at least 5 points and at least 2 times baseline, rise started in the window_
- `inventory.top_items_unavailable` **supports** (share = 0.45)  
  _spec meaning: At least 15% of the baseline top-100 clicked items unavailable_
- `inventory.cart_per_click_drop` **supports** (drop = 0.22)  
  _spec meaning: Add-to-cart per click down at least 10%_

**Ruled out**
- traffic_mix via `mix.mix_effect_share` (mix_share = 0.13)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0312: single, cause(s): price_promo
Slice: electronics / ios / torso | Headline (code-owned): checkout_completion down 31% (promo_code_order_share) | Ruled out: payment_failure
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `price.change_in_data` **supports** (price_rise = 0.14)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price_promo.promo_code_errors` **supports** (ratio = 7.0)  
  _spec meaning: Promo-code error rate at least 3 times baseline, with a code end date in the alignment window_
- `price.cart_per_click_drop` **missing** (no numbers)  
  _spec meaning: Add-to-cart per click down less than 3%_

**Ruled out**
- payment_failure via `payment_failure.stage_signature` (drop = 0.026)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0313: single, cause(s): inventory
Slice: beauty / ios / head | Headline (code-owned): cart_per_click down 25% (unavailable_share) | Ruled out: payment_failure
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `inventory.unavailable_rise` **supports** (ratio = 4.9, rise_points = 0.11)  
  _spec meaning: Unavailable share in the affected categories up at least 5 points and at least 2 times baseline, rise started in the window_
- `inventory.top_items_unavailable` **supports** (share = 0.59)  
  _spec meaning: At least 15% of the baseline top-100 clicked items unavailable_
- `inventory.cart_per_click_drop` **supports** (drop = 0.25)  
  _spec meaning: Add-to-cart per click down at least 10%_

**Ruled out**
- payment_failure via `payment_failure.stage_signature` (drop = 0.021)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0314: single, cause(s): price_promo
Slice: apparel / ios / tail | Headline (code-owned): checkout_completion down 40% (promo_code_leave_share) | Ruled out: latency
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `price.change_in_data` **supports** (coverage_drop = 0.9)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price_promo.promo_code_errors` **supports** (ratio = 6.5)  
  _spec meaning: Promo-code error rate at least 3 times baseline, with a code end date in the alignment window_
- `price.cart_per_click_drop` **missing** (no numbers)  
  _spec meaning: Add-to-cart per click down less than 3%_

**Ruled out**
- latency via `latency.percentiles_rise` (p95_ratio = 1.08, timeout_ratio = 1.32)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0315: single, cause(s): delivery_fee
Slice: beauty / ios / head | Headline (code-owned): checkout_start down 28% (free_delivery_threshold) | Ruled out: traffic_mix
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `delivery_fee.stage_signature` **supports** (drop = 0.28, other_stages_within = 0.051, p_value = 0.00049)  
  _spec meaning: Checkout start rate down at least 10% (p below 0.01), and click share and add-to-cart per click each within 8%_
- `delivery_fee.policy_change_in_log` **supports** (no numbers; logged change: shipping_policy)  
  _spec meaning: A shipping_policy change in the alignment window_
- `delivery_fee.fee_material` **supports** (raise = 0.31)  
  _spec meaning: The threshold or the fee raised by 25% or more_

**Ruled out**
- traffic_mix via `mix.mix_effect_share` (mix_share = 0.15)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0316: transient, cause(s): none confirmed
Slice: home / android / tail | Headline (code-owned): overall_kpi down 14% (none) | Ruled out: n/a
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

## inc-0317: multi, cause(s): delivery_fee, inventory
Slice: home / ios / torso | Headline (code-owned): checkout_start down 20% (free_delivery_threshold); cart_per_click down 19% (unavailable_share) | Ruled out: payment_failure
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `delivery_fee.stage_signature` **supports** (drop = 0.2, other_stages_within = 0.034, p_value = 0.00036)  
  _spec meaning: Checkout start rate down at least 10% (p below 0.01), and click share and add-to-cart per click each within 8%_
- `delivery_fee.policy_change_in_log` **supports** (no numbers; logged change: shipping_policy)  
  _spec meaning: A shipping_policy change in the alignment window_
- `delivery_fee.fee_material` **supports** (raise = 0.44)  
  _spec meaning: The threshold or the fee raised by 25% or more_
- `inventory.unavailable_rise` **supports** (ratio = 2.7, rise_points = 0.1)  
  _spec meaning: Unavailable share in the affected categories up at least 5 points and at least 2 times baseline, rise started in the window_
- `inventory.top_items_unavailable` **supports** (share = 0.75)  
  _spec meaning: At least 15% of the baseline top-100 clicked items unavailable_
- `inventory.cart_per_click_drop` **supports** (drop = 0.19)  
  _spec meaning: Add-to-cart per click down at least 10%_

**Ruled out**
- payment_failure via `payment_failure.route_failure_rate` (deviation = 0.15)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0318: inconclusive, cause(s): none confirmed
Slice: home / android / head | Headline (code-owned): overall_kpi down 37% (none) | Ruled out: inventory
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- none

**Ruled out**
- inventory via `inventory.unavailable_rise` (rise_points = 0.0037)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0319: single, cause(s): payment_failure
Slice: home / android / torso | Headline (code-owned): checkout_completion down 43% (primary_failure_share) | Ruled out: price_promo
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `payment_failure.stage_signature` **supports** (drop = 0.43, p_value = 0.0016, start_within = 0.046)  
  _spec meaning: Checkout completion rate down at least 10% (p below 0.01), and checkout start rate within 8%_
- `payment_failure.route_failure_rate` **supports** (ratio = 3.8)  
  _spec meaning: Primary-route failure rate at least 2 times baseline, starting in the alignment window_

**Ruled out**
- price_promo via `price_promo.promo_code_errors` (deviation = 0.13)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0320: single, cause(s): delivery_fee
Slice: beauty / web / head | Headline (code-owned): checkout_start down 19% (delivery_fee) | Ruled out: traffic_mix
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `delivery_fee.stage_signature` **supports** (drop = 0.19, other_stages_within = 0.05, p_value = 0.00019)  
  _spec meaning: Checkout start rate down at least 10% (p below 0.01), and click share and add-to-cart per click each within 8%_
- `delivery_fee.policy_change_in_log` **supports** (no numbers; logged change: shipping_policy)  
  _spec meaning: A shipping_policy change in the alignment window_
- `delivery_fee.fee_material` **supports** (raise = 0.34)  
  _spec meaning: The threshold or the fee raised by 25% or more_

**Ruled out**
- traffic_mix via `mix.mix_effect_share` (mix_share = 0.072)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0321: multi, cause(s): payment_failure, price_promo
Slice: home / web / torso | Headline (code-owned): checkout_completion down 43% (primary_failure_share) | Ruled out: delivery_fee
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `payment_failure.stage_signature` **supports** (drop = 0.43, p_value = 0.00028, start_within = 0.055)  
  _spec meaning: Checkout completion rate down at least 10% (p below 0.01), and checkout start rate within 8%_
- `payment_failure.route_failure_rate` **supports** (ratio = 2.6)  
  _spec meaning: Primary-route failure rate at least 2 times baseline, starting in the alignment window_
- `price.change_in_data` **supports** (coverage_drop = 0.99, price_rise = 0.18)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price_promo.promo_code_errors` **supports** (ratio = 3.7)  
  _spec meaning: Promo-code error rate at least 3 times baseline, with a code end date in the alignment window_
- `price.cart_per_click_drop` **missing** (no numbers)  
  _spec meaning: Add-to-cart per click down less than 3%_

**Ruled out**
- delivery_fee via `delivery_fee.stage_signature` (drop = 0.021)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0322: multi, cause(s): inventory, latency
Slice: apparel / android / head | Headline (code-owned): cart_per_click down 24% (unavailable_share); click_share down 19% (slowdown_factor) | Ruled out: payment_failure
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `inventory.unavailable_rise` **supports** (ratio = 3.4, rise_points = 0.12)  
  _spec meaning: Unavailable share in the affected categories up at least 5 points and at least 2 times baseline, rise started in the window_
- `inventory.cart_per_click_drop` **supports** (drop = 0.24)  
  _spec meaning: Add-to-cart per click down at least 10%_
- `latency.percentiles_rise` **supports** (p95_ratio = 3.4, timeout_rate = 0.011)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `latency.drop_is_broad` **supports** (segment_share = 0.14)  
  _spec meaning: No single segment explains more than 50% of the shortfall_

**Ruled out**
- payment_failure via `payment_failure.route_failure_rate` (deviation = 0.073)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0323: single, cause(s): traffic_mix
Slice: electronics / android / torso | Headline (code-owned): overall_kpi down 11% (android_share) | Ruled out: latency
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `mix.mix_effect_share` **supports** (mix_share = 0.79, rate_share = 0.081)  
  _spec meaning: Mix share at least 60% and the rate effect at most 40% of the total change_
- `mix.segment_rates_flat` **supports** (fall = 0.016, p_value = 0.002)  
  _spec meaning: Every segment with at least 15% of traffic is down less than 8%_

**Ruled out**
- latency via `latency.percentiles_rise` (p95_ratio = 1.08, timeout_ratio = 1.2)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0324: single, cause(s): inventory
Slice: toys / web / head | Headline (code-owned): cart_per_click down 37% (unavailable_share) | Ruled out: payment_failure
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `inventory.unavailable_rise` **supports** (ratio = 3.9, rise_points = 0.081)  
  _spec meaning: Unavailable share in the affected categories up at least 5 points and at least 2 times baseline, rise started in the window_
- `inventory.cart_per_click_drop` **supports** (drop = 0.37)  
  _spec meaning: Add-to-cart per click down at least 10%_

**Ruled out**
- payment_failure via `payment_failure.stage_signature` (drop = 0.019)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0325: transient, cause(s): none confirmed
Slice: electronics / web / head | Headline (code-owned): overall_kpi down 13% (none) | Ruled out: n/a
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

## inc-0326: single, cause(s): payment_failure
Slice: beauty / web / head | Headline (code-owned): checkout_completion down 37% (primary_failure_share) | Ruled out: inventory
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `payment_failure.stage_signature` **supports** (drop = 0.37, p_value = 0.0061, start_within = 0.033)  
  _spec meaning: Checkout completion rate down at least 10% (p below 0.01), and checkout start rate within 8%_
- `payment_failure.route_failure_rate` **supports** (ratio = 4.5)  
  _spec meaning: Primary-route failure rate at least 2 times baseline, starting in the alignment window_

**Ruled out**
- inventory via `inventory.unavailable_rise` (rise_points = 0.0065)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0327: single, cause(s): payment_failure
Slice: electronics / ios / tail | Headline (code-owned): checkout_completion down 48% (primary_failure_share) | Ruled out: price_promo
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `payment_failure.stage_signature` **supports** (drop = 0.48, p_value = 0.00013, start_within = 0.029)  
  _spec meaning: Checkout completion rate down at least 10% (p below 0.01), and checkout start rate within 8%_
- `payment_failure.route_failure_rate` **supports** (ratio = 3.9)  
  _spec meaning: Primary-route failure rate at least 2 times baseline, starting in the alignment window_

**Ruled out**
- price_promo via `price_promo.promo_code_errors` (deviation = 0.056)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0328: single, cause(s): delivery_fee
Slice: home / android / head | Headline (code-owned): checkout_start down 30% (delivery_fee) | Ruled out: price_promo
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `delivery_fee.stage_signature` **supports** (drop = 0.3, other_stages_within = 0.043, p_value = 0.0018)  
  _spec meaning: Checkout start rate down at least 10% (p below 0.01), and click share and add-to-cart per click each within 8%_
- `delivery_fee.policy_change_in_log` **supports** (no numbers; logged change: shipping_policy)  
  _spec meaning: A shipping_policy change in the alignment window_
- `delivery_fee.fee_material` **supports** (raise = 0.58)  
  _spec meaning: The threshold or the fee raised by 25% or more_

**Ruled out**
- price_promo via `price_promo.promo_code_errors` (deviation = 0.066)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0329: multi, cause(s): inventory, payment_failure
Slice: home / android / tail | Headline (code-owned): cart_per_click down 33% (unavailable_share); checkout_completion down 29% (primary_failure_share) | Ruled out: traffic_mix
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `inventory.unavailable_rise` **supports** (ratio = 4.0, rise_points = 0.12)  
  _spec meaning: Unavailable share in the affected categories up at least 5 points and at least 2 times baseline, rise started in the window_
- `inventory.top_items_unavailable` **supports** (share = 0.65)  
  _spec meaning: At least 15% of the baseline top-100 clicked items unavailable_
- `inventory.cart_per_click_drop` **supports** (drop = 0.33)  
  _spec meaning: Add-to-cart per click down at least 10%_
- `payment_failure.stage_signature` **supports** (drop = 0.29, p_value = 0.0003, start_within = 0.019)  
  _spec meaning: Checkout completion rate down at least 10% (p below 0.01), and checkout start rate within 8%_
- `payment_failure.route_failure_rate` **supports** (ratio = 4.7)  
  _spec meaning: Primary-route failure rate at least 2 times baseline, starting in the alignment window_

**Ruled out**
- traffic_mix via `mix.mix_effect_share` (mix_share = 0.07)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0330: single, cause(s): price_promo
Slice: toys / web / head | Headline (code-owned): checkout_completion down 19% (promo_code_leave_share) | Ruled out: inventory
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `price.change_in_data` **supports** (coverage_drop = 0.79, price_rise = 0.11)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price.cart_per_click_drop` **missing** (no numbers)  
  _spec meaning: Add-to-cart per click down less than 3%_
- `price.change_in_log` **supports** (no numbers; logged change: promotion)  
  _spec meaning: A price_list or promotion change in the window_
- `price_promo.promo_code_errors` **supports** (ratio = 5.5)  
  _spec meaning: Promo-code error rate at least 3 times baseline, with a code end date in the alignment window_

**Ruled out**
- inventory via `inventory.unavailable_rise` (rise_points = 0.0068)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0331: inconclusive, cause(s): none confirmed
Slice: beauty / ios / head | Headline (code-owned): overall_kpi down 18% (none) | Ruled out: traffic_mix
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- none

**Ruled out**
- traffic_mix via `mix.mix_effect_share` (mix_share = 0.16)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0332: inconclusive, cause(s): none confirmed
Slice: apparel / ios / head | Headline (code-owned): overall_kpi down 13% (none) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- none

**Ruled out**
- ranking via `ranking.config_diff_material` (change = 0.0)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0333: single, cause(s): traffic_mix
Slice: toys / android / torso | Headline (code-owned): overall_kpi down 27% (android_share) | Ruled out: payment_failure
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `mix.mix_effect_share` **supports** (mix_share = 0.67, rate_share = 0.2)  
  _spec meaning: Mix share at least 60% and the rate effect at most 40% of the total change_
- `mix.segment_rates_flat` **supports** (fall = 0.05, p_value = 0.00014)  
  _spec meaning: Every segment with at least 15% of traffic is down less than 8%_

**Ruled out**
- payment_failure via `payment_failure.stage_signature` (drop = 0.019)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0334: inconclusive, cause(s): none confirmed
Slice: apparel / android / head | Headline (code-owned): overall_kpi down 35% (none) | Ruled out: latency
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- none

**Ruled out**
- latency via `latency.percentiles_rise` (p95_ratio = 1.06, timeout_ratio = 1.4)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0335: single, cause(s): price_promo
Slice: electronics / ios / tail | Headline (code-owned): cart_per_click down 12% (price_multiplier) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `price.change_in_data` **supports** (coverage_drop = 0.99, price_rise = 0.14)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price.cart_per_click_drop` **supports** (click_within = 0.038, drop = 0.12)  
  _spec meaning: Add-to-cart per click down at least 10% and click share within 8%_
- `price_promo.promo_code_errors` **supports** (ratio = 5.4)  
  _spec meaning: Promo-code error rate at least 3 times baseline, with a code end date in the alignment window_

**Ruled out**
- ranking via `ranking.config_diff_material` (change = 0.0)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0336: single, cause(s): price_promo
Slice: toys / android / tail | Headline (code-owned): cart_per_click down 15% (price_multiplier) | Ruled out: traffic_mix
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `price.change_in_data` **supports** (coverage_drop = 0.64)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price.cart_per_click_drop` **supports** (click_within = 0.05, drop = 0.15)  
  _spec meaning: Add-to-cart per click down at least 10% and click share within 8%_
- `price_promo.promo_code_errors` **supports** (ratio = 3.7)  
  _spec meaning: Promo-code error rate at least 3 times baseline, with a code end date in the alignment window_

**Ruled out**
- traffic_mix via `mix.mix_effect_share` (mix_share = 0.19)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0337: single, cause(s): delivery_fee
Slice: home / web / head | Headline (code-owned): checkout_start down 12% (delivery_fee) | Ruled out: traffic_mix
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `delivery_fee.stage_signature` **supports** (drop = 0.12, other_stages_within = 0.059, p_value = 0.0001)  
  _spec meaning: Checkout start rate down at least 10% (p below 0.01), and click share and add-to-cart per click each within 8%_
- `delivery_fee.policy_change_in_log` **supports** (no numbers; logged change: shipping_policy)  
  _spec meaning: A shipping_policy change in the alignment window_
- `delivery_fee.fee_material` **supports** (raise = 0.6)  
  _spec meaning: The threshold or the fee raised by 25% or more_

**Ruled out**
- traffic_mix via `mix.mix_effect_share` (mix_share = 0.16)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0338: multi, cause(s): delivery_fee, traffic_mix
Slice: apparel / android / torso | Headline (code-owned): checkout_start down 14% (free_delivery_threshold); overall_kpi down 10% (android_share) | Ruled out: price_promo
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `delivery_fee.stage_signature` **supports** (drop = 0.14, other_stages_within = 0.061, p_value = 0.0001)  
  _spec meaning: Checkout start rate down at least 10% (p below 0.01), and click share and add-to-cart per click each within 8%_
- `delivery_fee.policy_change_in_log` **supports** (no numbers; logged change: shipping_policy)  
  _spec meaning: A shipping_policy change in the alignment window_
- `mix.mix_effect_share` **supports** (mix_share = 0.83, rate_share = 0.31)  
  _spec meaning: Mix share at least 60% and the rate effect at most 40% of the total change_

**Ruled out**
- price_promo via `price_promo.promo_code_errors` (deviation = 0.073)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0339: inconclusive, cause(s): none confirmed
Slice: beauty / ios / head | Headline (code-owned): overall_kpi down 16% (none) | Ruled out: traffic_mix
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- none

**Ruled out**
- traffic_mix via `mix.mix_effect_share` (mix_share = 0.067)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0340: inconclusive, cause(s): none confirmed
Slice: beauty / ios / tail | Headline (code-owned): overall_kpi down 13% (none) | Ruled out: traffic_mix
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- none

**Ruled out**
- traffic_mix via `mix.mix_effect_share` (mix_share = 0.19)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0341: single, cause(s): delivery_fee
Slice: home / ios / tail | Headline (code-owned): checkout_start down 28% (delivery_fee) | Ruled out: latency
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `delivery_fee.stage_signature` **supports** (drop = 0.28, other_stages_within = 0.031, p_value = 0.0062)  
  _spec meaning: Checkout start rate down at least 10% (p below 0.01), and click share and add-to-cart per click each within 8%_
- `delivery_fee.policy_change_in_log` **supports** (no numbers; logged change: shipping_policy)  
  _spec meaning: A shipping_policy change in the alignment window_
- `delivery_fee.fee_material` **supports** (raise = 0.53)  
  _spec meaning: The threshold or the fee raised by 25% or more_

**Ruled out**
- latency via `latency.percentiles_rise` (p95_ratio = 1.02, timeout_ratio = 1.26)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0342: multi, cause(s): latency, price_promo
Slice: beauty / web / tail | Headline (code-owned): click_share down 50% (slowdown_factor); cart_per_click down 22% (price_multiplier) | Ruled out: inventory
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `latency.percentiles_rise` **supports** (p95_ratio = 2.8, timeout_rate = 0.0096, timeout_ratio = 7.2)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `price.change_in_data` **supports** (price_rise = 0.17)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price.cart_per_click_drop` **supports** (click_within = 0.031, drop = 0.22)  
  _spec meaning: Add-to-cart per click down at least 10% and click share within 8%_

**Ruled out**
- inventory via `inventory.unavailable_rise` (rise_points = 0.0064)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0343: inconclusive, cause(s): none confirmed
Slice: apparel / web / head | Headline (code-owned): overall_kpi down 39% (none) | Ruled out: latency
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- none

**Ruled out**
- latency via `latency.percentiles_rise` (p95_ratio = 1.11, timeout_ratio = 1.4)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0344: single, cause(s): latency
Slice: toys / android / torso | Headline (code-owned): click_share down 12% (slowdown_factor) | Ruled out: payment_failure
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `latency.percentiles_rise` **supports** (p95_ratio = 3.5, timeout_rate = 0.009, timeout_ratio = 5.2)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `latency.drop_is_broad` **supports** (segment_share = 0.26)  
  _spec meaning: No single segment explains more than 50% of the shortfall_

**Ruled out**
- payment_failure via `payment_failure.stage_signature` (drop = 0.023)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0345: transient, cause(s): none confirmed
Slice: electronics / android / head | Headline (code-owned): overall_kpi down 19% (none) | Ruled out: n/a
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

## inc-0346: inconclusive, cause(s): none confirmed
Slice: apparel / android / torso | Headline (code-owned): overall_kpi down 13% (none) | Ruled out: payment_failure
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- none

**Ruled out**
- payment_failure via `payment_failure.stage_signature` (drop = 0.022)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0347: single, cause(s): inventory
Slice: apparel / web / torso | Headline (code-owned): cart_per_click down 17% (unavailable_share) | Ruled out: payment_failure
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `inventory.unavailable_rise` **supports** (ratio = 2.5, rise_points = 0.1)  
  _spec meaning: Unavailable share in the affected categories up at least 5 points and at least 2 times baseline, rise started in the window_
- `inventory.top_items_unavailable` **supports** (share = 0.49)  
  _spec meaning: At least 15% of the baseline top-100 clicked items unavailable_
- `inventory.cart_per_click_drop` **supports** (drop = 0.17)  
  _spec meaning: Add-to-cart per click down at least 10%_

**Ruled out**
- payment_failure via `payment_failure.route_failure_rate` (deviation = 0.091)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0348: single, cause(s): ranking
Slice: toys / ios / torso | Headline (code-owned): click_share down 37% (ranker_setting) | Ruled out: price_promo
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `ranking.change_in_log` **supports** (no numbers; logged change: ranker_config)  
  _spec meaning: A ranker_config change in the alignment window_
- `ranking.click_share_drop` **supports** (cart_within = 0.019, drop = 0.37, p_value = 0.00035)  
  _spec meaning: Click share down at least 10% (p below 0.01) and add-to-cart per click within 8%_
- `ranking.replay_quality_drop` **supports** (drop = 0.16)  
  _spec meaning: Average quality down at least 10% on the new settings_

**Ruled out**
- price_promo via `price_promo.promo_code_errors` (deviation = 0.16)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0349: single, cause(s): ranking
Slice: electronics / web / tail | Headline (code-owned): click_share down 18% (ranker_setting) | Ruled out: latency
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `ranking.change_in_log` **supports** (no numbers; logged change: ranker_config)  
  _spec meaning: A ranker_config change in the alignment window_
- `ranking.click_share_drop` **supports** (cart_within = 0.017, drop = 0.18, p_value = 0.00015)  
  _spec meaning: Click share down at least 10% (p below 0.01) and add-to-cart per click within 8%_
- `ranking.replay_quality_drop` **supports** (drop = 0.23)  
  _spec meaning: Average quality down at least 10% on the new settings_

**Ruled out**
- latency via `latency.percentiles_rise` (p95_ratio = 1.11, timeout_ratio = 1.11)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0350: inconclusive, cause(s): none confirmed
Slice: home / android / tail | Headline (code-owned): overall_kpi down 32% (none) | Ruled out: inventory
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- none

**Ruled out**
- inventory via `inventory.unavailable_rise` (rise_points = 0.005)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0351: single, cause(s): payment_failure
Slice: toys / ios / head | Headline (code-owned): checkout_completion down 34% (primary_failure_share) | Ruled out: delivery_fee
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `payment_failure.stage_signature` **supports** (drop = 0.34, p_value = 0.00013, start_within = 0.023)  
  _spec meaning: Checkout completion rate down at least 10% (p below 0.01), and checkout start rate within 8%_
- `payment_failure.route_failure_rate` **supports** (ratio = 3.1)  
  _spec meaning: Primary-route failure rate at least 2 times baseline, starting in the alignment window_

**Ruled out**
- delivery_fee via `delivery_fee.stage_signature` (drop = 0.035)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0352: inconclusive, cause(s): none confirmed
Slice: toys / ios / torso | Headline (code-owned): overall_kpi down 33% (none) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- none

**Ruled out**
- ranking via `ranking.config_diff_material` (change = 0.0)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0353: single, cause(s): ranking
Slice: home / android / torso | Headline (code-owned): click_share down 30% (ranker_setting) | Ruled out: latency
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `ranking.change_in_log` **supports** (no numbers; logged change: ranker_config)  
  _spec meaning: A ranker_config change in the alignment window_
- `ranking.click_share_drop` **supports** (cart_within = 0.026, drop = 0.3, p_value = 0.0011)  
  _spec meaning: Click share down at least 10% (p below 0.01) and add-to-cart per click within 8%_
- `ranking.config_diff_material` **supports** (change = 0.37)  
  _spec meaning: At least one setting changed by 25% or more_
- `ranking.replay_quality_drop` **supports** (drop = 0.24)  
  _spec meaning: Average quality down at least 10% on the new settings_

**Ruled out**
- latency via `latency.percentiles_rise` (p95_ratio = 1.03, timeout_ratio = 1.23)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0354: transient, cause(s): none confirmed
Slice: electronics / android / head | Headline (code-owned): overall_kpi down 13% (none) | Ruled out: n/a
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

## inc-0355: single, cause(s): delivery_fee
Slice: apparel / ios / torso | Headline (code-owned): checkout_start down 26% (free_delivery_threshold) | Ruled out: payment_failure
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `delivery_fee.stage_signature` **supports** (drop = 0.26, other_stages_within = 0.035, p_value = 0.00018)  
  _spec meaning: Checkout start rate down at least 10% (p below 0.01), and click share and add-to-cart per click each within 8%_
- `delivery_fee.policy_change_in_log` **supports** (no numbers; logged change: shipping_policy)  
  _spec meaning: A shipping_policy change in the alignment window_
- `delivery_fee.fee_material` **supports** (raise = 0.47)  
  _spec meaning: The threshold or the fee raised by 25% or more_

**Ruled out**
- payment_failure via `payment_failure.route_failure_rate` (deviation = 0.13)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0356: single, cause(s): traffic_mix
Slice: apparel / android / tail | Headline (code-owned): overall_kpi down 11% (tail_share) | Ruled out: price_promo
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `mix.mix_effect_share` **supports** (mix_share = 0.67, rate_share = 0.23)  
  _spec meaning: Mix share at least 60% and the rate effect at most 40% of the total change_
- `mix.segment_rates_flat` **supports** (fall = 0.039, p_value = 0.0019)  
  _spec meaning: Every segment with at least 15% of traffic is down less than 8%_

**Ruled out**
- price_promo via `price_promo.promo_code_errors` (deviation = 0.044)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0357: single, cause(s): inventory
Slice: beauty / web / torso | Headline (code-owned): cart_per_click down 16% (unavailable_share) | Ruled out: traffic_mix
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `inventory.unavailable_rise` **supports** (ratio = 3.9, rise_points = 0.12)  
  _spec meaning: Unavailable share in the affected categories up at least 5 points and at least 2 times baseline, rise started in the window_
- `inventory.top_items_unavailable` **supports** (share = 0.33)  
  _spec meaning: At least 15% of the baseline top-100 clicked items unavailable_
- `inventory.cart_per_click_drop` **supports** (drop = 0.16)  
  _spec meaning: Add-to-cart per click down at least 10%_

**Ruled out**
- traffic_mix via `mix.mix_effect_share` (mix_share = 0.096)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0358: single, cause(s): payment_failure
Slice: toys / android / tail | Headline (code-owned): checkout_completion down 48% (primary_failure_share) | Ruled out: latency
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `payment_failure.stage_signature` **supports** (drop = 0.48, p_value = 0.0033, start_within = 0.035)  
  _spec meaning: Checkout completion rate down at least 10% (p below 0.01), and checkout start rate within 8%_
- `payment_failure.route_failure_rate` **supports** (ratio = 4.9)  
  _spec meaning: Primary-route failure rate at least 2 times baseline, starting in the alignment window_

**Ruled out**
- latency via `latency.percentiles_rise` (p95_ratio = 1.03, timeout_ratio = 1.3)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0359: single, cause(s): price_promo
Slice: beauty / android / torso | Headline (code-owned): checkout_completion down 13% (promo_code_leave_share) | Ruled out: inventory
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `price.change_in_data` **supports** (price_rise = 0.2)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price_promo.promo_code_errors` **supports** (ratio = 6.9)  
  _spec meaning: Promo-code error rate at least 3 times baseline, with a code end date in the alignment window_
- `price.cart_per_click_drop` **missing** (no numbers)  
  _spec meaning: Add-to-cart per click down less than 3%_
- `price.change_in_log` **supports** (no numbers; logged change: promotion)  
  _spec meaning: A price_list or promotion change in the window_

**Ruled out**
- inventory via `inventory.unavailable_rise` (rise_points = 0.0025)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0360: single, cause(s): latency
Slice: apparel / android / tail | Headline (code-owned): click_share down 35% (slowdown_factor) | Ruled out: traffic_mix
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `latency.percentiles_rise` **supports** (p95_ratio = 2.8)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `latency.drop_is_broad` **supports** (segment_share = 0.2)  
  _spec meaning: No single segment explains more than 50% of the shortfall_

**Ruled out**
- traffic_mix via `mix.mix_effect_share` (mix_share = 0.19)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0361: single, cause(s): traffic_mix
Slice: home / android / torso | Headline (code-owned): overall_kpi down 23% (android_share) | Ruled out: price_promo
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `mix.mix_effect_share` **supports** (mix_share = 0.86, rate_share = 0.11)  
  _spec meaning: Mix share at least 60% and the rate effect at most 40% of the total change_
- `mix.segment_rates_flat` **supports** (fall = 0.063, p_value = 0.0063)  
  _spec meaning: Every segment with at least 15% of traffic is down less than 8%_
- `mix.campaign_in_log` **supports** (no numbers; logged change: campaign)  
  _spec meaning: A campaign entry in the window_

**Ruled out**
- price_promo via `price_promo.promo_code_errors` (deviation = 0.11)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0362: single, cause(s): latency
Slice: toys / android / torso | Headline (code-owned): click_share down 49% (slowdown_factor) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `latency.percentiles_rise` **supports** (p95_ratio = 3.3, timeout_rate = 0.008, timeout_ratio = 7.3)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `latency.drop_is_broad` **supports** (segment_share = 0.12)  
  _spec meaning: No single segment explains more than 50% of the shortfall_

**Ruled out**
- ranking via `ranking.config_diff_material` (change = 0.0)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0363: single, cause(s): payment_failure
Slice: apparel / web / head | Headline (code-owned): checkout_completion down 11% (primary_failure_share) | Ruled out: traffic_mix
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `payment_failure.stage_signature` **supports** (drop = 0.11, p_value = 0.00011, start_within = 0.035)  
  _spec meaning: Checkout completion rate down at least 10% (p below 0.01), and checkout start rate within 8%_
- `payment_failure.route_failure_rate` **supports** (ratio = 4.8)  
  _spec meaning: Primary-route failure rate at least 2 times baseline, starting in the alignment window_

**Ruled out**
- traffic_mix via `mix.mix_effect_share` (mix_share = 0.12)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0364: single, cause(s): traffic_mix
Slice: beauty / android / head | Headline (code-owned): overall_kpi down 17% (android_share) | Ruled out: delivery_fee
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `mix.mix_effect_share` **supports** (mix_share = 0.9, rate_share = 0.29)  
  _spec meaning: Mix share at least 60% and the rate effect at most 40% of the total change_
- `mix.segment_rates_flat` **supports** (fall = 0.047, p_value = 0.0014)  
  _spec meaning: Every segment with at least 15% of traffic is down less than 8%_
- `mix.campaign_in_log` **supports** (no numbers; logged change: campaign)  
  _spec meaning: A campaign entry in the window_

**Ruled out**
- delivery_fee via `delivery_fee.stage_signature` (drop = 0.038)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0365: single, cause(s): latency
Slice: toys / web / head | Headline (code-owned): click_share down 33% (slowdown_factor) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `latency.percentiles_rise` **supports** (p95_ratio = 3.3, timeout_rate = 0.01, timeout_ratio = 7.4)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `latency.drop_is_broad` **supports** (segment_share = 0.17)  
  _spec meaning: No single segment explains more than 50% of the shortfall_

**Ruled out**
- ranking via `ranking.click_share_drop` (drop = 0.04)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0366: multi, cause(s): latency, price_promo
Slice: apparel / web / torso | Headline (code-owned): click_share down 14% (slowdown_factor); checkout_completion down 13% (promo_code_leave_share) | Ruled out: payment_failure
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `latency.percentiles_rise` **supports** (p95_ratio = 2.5, timeout_rate = 0.0085, timeout_ratio = 4.3)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `latency.drop_is_broad` **supports** (segment_share = 0.1)  
  _spec meaning: No single segment explains more than 50% of the shortfall_
- `latency.deploy_in_log` **missing** (no numbers)
- `price.change_in_data` **supports** (coverage_drop = 0.99, price_rise = 0.15)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price.cart_per_click_drop` **missing** (no numbers)  
  _spec meaning: Add-to-cart per click down less than 3%_
- `price.change_in_log` **missing** (no numbers)
- `price_promo.promo_code_errors` **supports** (ratio = 5.1)  
  _spec meaning: Promo-code error rate at least 3 times baseline, with a code end date in the alignment window_

**Ruled out**
- payment_failure via `payment_failure.stage_signature` (drop = 0.011)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0367: transient, cause(s): none confirmed
Slice: beauty / android / tail | Headline (code-owned): overall_kpi down 13% (none) | Ruled out: n/a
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

## inc-0368: single, cause(s): price_promo
Slice: toys / android / tail | Headline (code-owned): cart_per_click down 10% (price_multiplier) | Ruled out: latency
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `price.change_in_data` **supports** (coverage_drop = 0.8)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price.cart_per_click_drop` **supports** (click_within = 0.054, drop = 0.1)  
  _spec meaning: Add-to-cart per click down at least 10% and click share within 8%_

**Ruled out**
- latency via `latency.percentiles_rise` (p95_ratio = 1.11, timeout_ratio = 1.1)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0369: multi, cause(s): latency, ranking
Slice: toys / android / torso | Headline (code-owned): click_share down 47% (slowdown_factor) | Ruled out: price_promo
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `latency.percentiles_rise` **supports** (p95_ratio = 2.0, timeout_rate = 0.0071, timeout_ratio = 6.9)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `ranking.change_in_log` **supports** (no numbers; logged change: ranker_config)  
  _spec meaning: A ranker_config change in the alignment window_
- `ranking.click_share_drop` **supports** (cart_within = 0.047, drop = 0.47, p_value = 0.0023)  
  _spec meaning: Click share down at least 10% (p below 0.01) and add-to-cart per click within 8%_

**Ruled out**
- price_promo via `price_promo.promo_code_errors` (deviation = 0.15)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0370: single, cause(s): price_promo
Slice: beauty / android / torso | Headline (code-owned): cart_per_click down 29% (promotion_coverage_multiplier) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `price.change_in_data` **supports** (coverage_drop = 0.99)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price.cart_per_click_drop` **supports** (click_within = 0.022, drop = 0.29)  
  _spec meaning: Add-to-cart per click down at least 10% and click share within 8%_
- `price_promo.promo_code_errors` **supports** (ratio = 6.1)  
  _spec meaning: Promo-code error rate at least 3 times baseline, with a code end date in the alignment window_

**Ruled out**
- ranking via `ranking.config_diff_material` (change = 0.0)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0371: inconclusive, cause(s): none confirmed
Slice: home / android / head | Headline (code-owned): overall_kpi down 40% (none) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- none

**Ruled out**
- ranking via `ranking.replay_quality_drop` (change = 0.022)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0372: transient, cause(s): none confirmed
Slice: toys / web / tail | Headline (code-owned): overall_kpi down 12% (none) | Ruled out: n/a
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

## inc-0373: single, cause(s): price_promo
Slice: electronics / web / torso | Headline (code-owned): checkout_completion down 30% (promo_code_leave_share) | Ruled out: traffic_mix
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `price.change_in_data` **supports** (coverage_drop = 0.99)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price_promo.promo_code_errors` **supports** (ratio = 6.8)  
  _spec meaning: Promo-code error rate at least 3 times baseline, with a code end date in the alignment window_
- `price.cart_per_click_drop` **missing** (no numbers)  
  _spec meaning: Add-to-cart per click down less than 3%_
- `price.change_in_log` **supports** (no numbers; logged change: promotion)  
  _spec meaning: A price_list or promotion change in the window_

**Ruled out**
- traffic_mix via `mix.mix_effect_share` (mix_share = 0.11)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0374: single, cause(s): delivery_fee
Slice: apparel / ios / torso | Headline (code-owned): checkout_start down 12% (delivery_fee) | Ruled out: payment_failure
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `delivery_fee.stage_signature` **supports** (drop = 0.12, other_stages_within = 0.06, p_value = 0.00015)  
  _spec meaning: Checkout start rate down at least 10% (p below 0.01), and click share and add-to-cart per click each within 8%_
- `delivery_fee.policy_change_in_log` **supports** (no numbers; logged change: shipping_policy)  
  _spec meaning: A shipping_policy change in the alignment window_
- `delivery_fee.fee_material` **supports** (raise = 0.47)  
  _spec meaning: The threshold or the fee raised by 25% or more_

**Ruled out**
- payment_failure via `payment_failure.route_failure_rate` (deviation = 0.11)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0375: single, cause(s): payment_failure
Slice: apparel / android / head | Headline (code-owned): checkout_completion down 47% (primary_failure_share) | Ruled out: delivery_fee
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `payment_failure.stage_signature` **supports** (drop = 0.47, p_value = 0.0026, start_within = 0.037)  
  _spec meaning: Checkout completion rate down at least 10% (p below 0.01), and checkout start rate within 8%_
- `payment_failure.route_failure_rate` **supports** (ratio = 4.0)  
  _spec meaning: Primary-route failure rate at least 2 times baseline, starting in the alignment window_

**Ruled out**
- delivery_fee via `delivery_fee.stage_signature` (drop = 0.019)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0376: single, cause(s): inventory
Slice: toys / ios / tail | Headline (code-owned): cart_per_click down 18% (unavailable_share) | Ruled out: delivery_fee
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `inventory.unavailable_rise` **supports** (ratio = 3.1, rise_points = 0.081)  
  _spec meaning: Unavailable share in the affected categories up at least 5 points and at least 2 times baseline, rise started in the window_
- `inventory.top_items_unavailable` **supports** (share = 0.52)  
  _spec meaning: At least 15% of the baseline top-100 clicked items unavailable_
- `inventory.cart_per_click_drop` **supports** (drop = 0.18)  
  _spec meaning: Add-to-cart per click down at least 10%_

**Ruled out**
- delivery_fee via `delivery_fee.stage_signature` (drop = 0.03)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0377: single, cause(s): traffic_mix
Slice: apparel / android / head | Headline (code-owned): overall_kpi down 15% (android_share) | Ruled out: price_promo
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `mix.mix_effect_share` **supports** (mix_share = 0.8, rate_share = 0.22)  
  _spec meaning: Mix share at least 60% and the rate effect at most 40% of the total change_
- `mix.segment_rates_flat` **supports** (fall = 0.033, p_value = 0.0012)  
  _spec meaning: Every segment with at least 15% of traffic is down less than 8%_

**Ruled out**
- price_promo via `price.change_in_data` (coverage_change = 0.038, price_change = 0.0076)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0378: single, cause(s): traffic_mix
Slice: beauty / web / tail | Headline (code-owned): overall_kpi down 23% (tail_share) | Ruled out: delivery_fee
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `mix.mix_effect_share` **supports** (mix_share = 0.9, rate_share = 0.2)  
  _spec meaning: Mix share at least 60% and the rate effect at most 40% of the total change_
- `mix.segment_rates_flat` **supports** (fall = 0.019, p_value = 0.00036)  
  _spec meaning: Every segment with at least 15% of traffic is down less than 8%_

**Ruled out**
- delivery_fee via `delivery_fee.stage_signature` (drop = 0.029)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0379: single, cause(s): inventory
Slice: beauty / ios / head | Headline (code-owned): cart_per_click down 26% (unavailable_share) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `inventory.unavailable_rise` **supports** (ratio = 4.7, rise_points = 0.067)  
  _spec meaning: Unavailable share in the affected categories up at least 5 points and at least 2 times baseline, rise started in the window_
- `inventory.cart_per_click_drop` **supports** (drop = 0.26)  
  _spec meaning: Add-to-cart per click down at least 10%_

**Ruled out**
- ranking via `ranking.config_diff_material` (change = 0.0)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0380: single, cause(s): traffic_mix
Slice: apparel / android / tail | Headline (code-owned): overall_kpi down 16% (android_share) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `mix.mix_effect_share` **supports** (mix_share = 0.73, rate_share = 0.22)  
  _spec meaning: Mix share at least 60% and the rate effect at most 40% of the total change_
- `mix.segment_rates_flat` **supports** (fall = 0.053, p_value = 0.0003)  
  _spec meaning: Every segment with at least 15% of traffic is down less than 8%_

**Ruled out**
- ranking via `ranking.replay_quality_drop` (change = 0.021)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0381: single, cause(s): latency
Slice: toys / web / head | Headline (code-owned): click_share down 38% (slowdown_factor) | Ruled out: payment_failure
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `latency.percentiles_rise` **supports** (p95_ratio = 3.5, timeout_rate = 0.012, timeout_ratio = 6.0)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `latency.drop_is_broad` **supports** (segment_share = 0.25)  
  _spec meaning: No single segment explains more than 50% of the shortfall_

**Ruled out**
- payment_failure via `payment_failure.stage_signature` (drop = 0.038)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0382: multi, cause(s): inventory, latency
Slice: beauty / android / torso | Headline (code-owned): cart_per_click down 31% (unavailable_share); click_share down 12% (slowdown_factor) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `inventory.unavailable_rise` **supports** (ratio = 5.0, rise_points = 0.061)  
  _spec meaning: Unavailable share in the affected categories up at least 5 points and at least 2 times baseline, rise started in the window_
- `inventory.cart_per_click_drop` **supports** (drop = 0.31)  
  _spec meaning: Add-to-cart per click down at least 10%_
- `latency.percentiles_rise` **supports** (p95_ratio = 2.5, timeout_rate = 0.0099, timeout_ratio = 6.8)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_

**Ruled out**
- ranking via `ranking.click_share_drop` (drop = 0.034)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0383: single, cause(s): latency
Slice: beauty / android / tail | Headline (code-owned): click_share down 10% (slowdown_factor) | Ruled out: price_promo
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `latency.percentiles_rise` **supports** (p95_ratio = 2.2, timeout_rate = 0.011, timeout_ratio = 7.5)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `latency.drop_is_broad` **supports** (segment_share = 0.32)  
  _spec meaning: No single segment explains more than 50% of the shortfall_

**Ruled out**
- price_promo via `price_promo.promo_code_errors` (deviation = 0.14)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0384: multi, cause(s): price_promo, ranking
Slice: apparel / ios / torso | Headline (code-owned): cart_per_click down 20% (price_multiplier); click_share down 10% (ranker_setting) | Ruled out: latency
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `price.change_in_data` **supports** (price_rise = 0.13)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price.cart_per_click_drop` **supports** (click_within = 0.019, drop = 0.2)  
  _spec meaning: Add-to-cart per click down at least 10% and click share within 8%_
- `ranking.change_in_log` **supports** (no numbers; logged change: ranker_config)  
  _spec meaning: A ranker_config change in the alignment window_
- `ranking.click_share_drop` **supports** (cart_within = 0.038, drop = 0.1, p_value = 0.0011)  
  _spec meaning: Click share down at least 10% (p below 0.01) and add-to-cart per click within 8%_

**Ruled out**
- latency via `latency.percentiles_rise` (p95_ratio = 1.02, timeout_ratio = 1.32)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0385: single, cause(s): traffic_mix
Slice: beauty / ios / tail | Headline (code-owned): overall_kpi down 26% (tail_share) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `mix.mix_effect_share` **supports** (mix_share = 0.71, rate_share = 0.27)  
  _spec meaning: Mix share at least 60% and the rate effect at most 40% of the total change_
- `mix.segment_rates_flat` **supports** (fall = 0.017, p_value = 0.003)  
  _spec meaning: Every segment with at least 15% of traffic is down less than 8%_
- `mix.campaign_in_log` **supports** (no numbers; logged change: campaign)  
  _spec meaning: A campaign entry in the window_

**Ruled out**
- ranking via `ranking.config_diff_material` (change = 0.0)

**Current validator**: passes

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
- `latency.percentiles_rise` **supports** (p95_ratio = 3.7, timeout_rate = 0.011, timeout_ratio = 5.6)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `latency.drop_is_broad` **supports** (segment_share = 0.33)  
  _spec meaning: No single segment explains more than 50% of the shortfall_

**Ruled out**
- price_promo via `price_promo.promo_code_errors` (deviation = 0.069)

**Decoy**: price_list: "Updated pricing for selected toy categories, focusing on small changes to align with seasonal demand." (242 min before onset)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0387: single, cause(s): traffic_mix
Slice: toys / ios / tail | Headline (code-owned): overall_kpi down 22% (tail_share) | Ruled out: delivery_fee
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `mix.mix_effect_share` **supports** (mix_share = 0.74, rate_share = 0.15)  
  _spec meaning: Mix share at least 60% and the rate effect at most 40% of the total change_
- `mix.segment_rates_flat` **supports** (fall = 0.042, p_value = 0.00054)  
  _spec meaning: Every segment with at least 15% of traffic is down less than 8%_

**Ruled out**
- delivery_fee via `delivery_fee.stage_signature` (drop = 0.03)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0388: multi, cause(s): inventory, latency
Slice: home / android / head | Headline (code-owned): cart_per_click down 12% (unavailable_share); click_share down 10% (slowdown_factor) | Ruled out: payment_failure
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `inventory.unavailable_rise` **supports** (ratio = 4.9, rise_points = 0.095)  
  _spec meaning: Unavailable share in the affected categories up at least 5 points and at least 2 times baseline, rise started in the window_
- `inventory.top_items_unavailable` **supports** (share = 0.69)  
  _spec meaning: At least 15% of the baseline top-100 clicked items unavailable_
- `inventory.cart_per_click_drop` **supports** (drop = 0.12)  
  _spec meaning: Add-to-cart per click down at least 10%_
- `latency.percentiles_rise` **supports** (p95_ratio = 3.1, timeout_rate = 0.011, timeout_ratio = 4.1)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `latency.drop_is_broad` **supports** (segment_share = 0.39)  
  _spec meaning: No single segment explains more than 50% of the shortfall_

**Ruled out**
- payment_failure via `payment_failure.route_failure_rate` (deviation = 0.13)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0389: single, cause(s): delivery_fee
Slice: beauty / web / tail | Headline (code-owned): checkout_start down 15% (free_delivery_threshold) | Ruled out: price_promo
Model: gemini-2.5-flash-ptu, 2 attempt(s)

**Readings**
- `delivery_fee.stage_signature` **supports** (drop = 0.15, other_stages_within = 0.029, p_value = 0.001)  
  _spec meaning: Checkout start rate down at least 10% (p below 0.01), and click share and add-to-cart per click each within 8%_
- `delivery_fee.policy_change_in_log` **supports** (no numbers; logged change: shipping_policy)  
  _spec meaning: A shipping_policy change in the alignment window_
- `delivery_fee.fee_material` **supports** (raise = 0.34)  
  _spec meaning: The threshold or the fee raised by 25% or more_

**Ruled out**
- price_promo via `price_promo.promo_code_errors` (deviation = 0.15)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0390: inconclusive, cause(s): none confirmed
Slice: apparel / android / tail | Headline (code-owned): overall_kpi down 29% (none) | Ruled out: payment_failure
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- none

**Ruled out**
- payment_failure via `payment_failure.stage_signature` (drop = 0.035)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0391: transient, cause(s): none confirmed
Slice: home / ios / head | Headline (code-owned): overall_kpi down 15% (none) | Ruled out: n/a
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

## inc-0392: single, cause(s): traffic_mix
Slice: electronics / ios / tail | Headline (code-owned): overall_kpi down 19% (tail_share) | Ruled out: price_promo
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `mix.mix_effect_share` **supports** (mix_share = 0.69, rate_share = 0.31)  
  _spec meaning: Mix share at least 60% and the rate effect at most 40% of the total change_
- `mix.segment_rates_flat` **supports** (fall = 0.027, p_value = 0.0023)  
  _spec meaning: Every segment with at least 15% of traffic is down less than 8%_

**Ruled out**
- price_promo via `price.change_in_data` (coverage_change = 0.059, price_change = 0.0071)

**Current validator**: passes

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
- `ranking.click_share_drop` **supports** (cart_within = 0.037, drop = 0.39, p_value = 0.0049)  
  _spec meaning: Click share down at least 10% (p below 0.01) and add-to-cart per click within 8%_
- `mix.mix_effect_share` **supports** (mix_share = 0.66, rate_share = 0.24)  
  _spec meaning: Mix share at least 60% and the rate effect at most 40% of the total change_

**Ruled out**
- inventory via `inventory.unavailable_rise` (rise_points = 0.0029)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0394: single, cause(s): traffic_mix
Slice: toys / web / tail | Headline (code-owned): overall_kpi down 15% (tail_share) | Ruled out: latency
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `mix.mix_effect_share` **supports** (mix_share = 0.83, rate_share = 0.24)  
  _spec meaning: Mix share at least 60% and the rate effect at most 40% of the total change_
- `mix.segment_rates_flat` **supports** (fall = 0.045, p_value = 0.0026)  
  _spec meaning: Every segment with at least 15% of traffic is down less than 8%_

**Ruled out**
- latency via `latency.percentiles_rise` (p95_ratio = 1.1, timeout_ratio = 1.08)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0395: single, cause(s): delivery_fee
Slice: electronics / web / head | Headline (code-owned): checkout_start down 33% (free_delivery_threshold) | Ruled out: inventory
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `delivery_fee.stage_signature` **supports** (drop = 0.33, other_stages_within = 0.053, p_value = 0.0011)  
  _spec meaning: Checkout start rate down at least 10% (p below 0.01), and click share and add-to-cart per click each within 8%_
- `delivery_fee.policy_change_in_log` **supports** (no numbers; logged change: shipping_policy)  
  _spec meaning: A shipping_policy change in the alignment window_
- `delivery_fee.fee_material` **supports** (raise = 0.47)  
  _spec meaning: The threshold or the fee raised by 25% or more_

**Ruled out**
- inventory via `inventory.unavailable_rise` (rise_points = 0.0057)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0396: single, cause(s): ranking
Slice: beauty / web / torso | Headline (code-owned): click_share down 15% (ranker_setting) | Ruled out: price_promo
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `ranking.change_in_log` **supports** (no numbers; logged change: ranker_config)  
  _spec meaning: A ranker_config change in the alignment window_
- `ranking.click_share_drop` **supports** (cart_within = 0.055, drop = 0.15, p_value = 8.7e-05)  
  _spec meaning: Click share down at least 10% (p below 0.01) and add-to-cart per click within 8%_
- `ranking.replay_quality_drop` **supports** (drop = 0.14)  
  _spec meaning: Average quality down at least 10% on the new settings_

**Ruled out**
- price_promo via `price_promo.promo_code_errors` (deviation = 0.055)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0397: single, cause(s): price_promo
Slice: electronics / web / tail | Headline (code-owned): cart_per_click down 26% (price_multiplier) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `price.change_in_data` **supports** (coverage_drop = 0.99, price_rise = 0.17)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price.cart_per_click_drop` **supports** (click_within = 0.038, drop = 0.26)  
  _spec meaning: Add-to-cart per click down at least 10% and click share within 8%_
- `price_promo.promo_code_errors` **supports** (ratio = 5.9)  
  _spec meaning: Promo-code error rate at least 3 times baseline, with a code end date in the alignment window_

**Ruled out**
- ranking via `ranking.config_diff_material` (change = 0.0)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0398: multi, cause(s): delivery_fee, price_promo
Slice: toys / ios / tail | Headline (code-owned): checkout_start down 18% (delivery_fee); cart_per_click down 11% (promotion_coverage_multiplier) | Ruled out: payment_failure
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `delivery_fee.stage_signature` **supports** (drop = 0.18, other_stages_within = 0.054, p_value = 0.0071)  
  _spec meaning: Checkout start rate down at least 10% (p below 0.01), and click share and add-to-cart per click each within 8%_
- `delivery_fee.policy_change_in_log` **supports** (no numbers; logged change: shipping_policy)  
  _spec meaning: A shipping_policy change in the alignment window_
- `delivery_fee.fee_material` **supports** (raise = 0.43)  
  _spec meaning: The threshold or the fee raised by 25% or more_
- `price.change_in_data` **supports** (coverage_drop = 0.99)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price.cart_per_click_drop` **supports** (click_within = 0.05, drop = 0.11)  
  _spec meaning: Add-to-cart per click down at least 10% and click share within 8%_

**Ruled out**
- payment_failure via `payment_failure.stage_signature` (drop = 0.021)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0399: multi, cause(s): latency, price_promo
Slice: electronics / web / tail | Headline (code-owned): click_share down 27% (slowdown_factor); checkout_completion down 12% (promo_code_leave_share) | Ruled out: delivery_fee
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `latency.percentiles_rise` **supports** (p95_ratio = 3.2, timeout_rate = 0.01, timeout_ratio = 4.5)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `latency.drop_is_broad` **supports** (segment_share = 0.16)  
  _spec meaning: No single segment explains more than 50% of the shortfall_
- `latency.deploy_in_log` **supports** (no numbers; logged change: deploy)  
  _spec meaning: A search-service deploy in the window_
- `price.change_in_data` **supports** (coverage_drop = 0.72, price_rise = 0.18)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price.cart_per_click_drop` **missing** (no numbers)  
  _spec meaning: Add-to-cart per click down less than 3%_
- `price.change_in_log` **supports** (no numbers; logged change: promotion)  
  _spec meaning: A price_list or promotion change in the window_
- `price_promo.promo_code_errors` **supports** (ratio = 7.4)  
  _spec meaning: Promo-code error rate at least 3 times baseline, with a code end date in the alignment window_

**Ruled out**
- delivery_fee via `delivery_fee.stage_signature` (drop = 0.016)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0400: multi, cause(s): payment_failure, price_promo
Slice: electronics / android / head | Headline (code-owned): checkout_completion down 43% (primary_failure_share) | Ruled out: delivery_fee
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `payment_failure.stage_signature` **supports** (drop = 0.43, p_value = 0.00018, start_within = 0.059)  
  _spec meaning: Checkout completion rate down at least 10% (p below 0.01), and checkout start rate within 8%_
- `payment_failure.route_failure_rate` **supports** (ratio = 2.5)  
  _spec meaning: Primary-route failure rate at least 2 times baseline, starting in the alignment window_
- `price.change_in_data` **supports** (coverage_drop = 0.72, price_rise = 0.1)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price.cart_per_click_drop` **missing** (no numbers)  
  _spec meaning: Add-to-cart per click down less than 3%_
- `price.change_in_log` **supports** (no numbers; logged change: promotion)  
  _spec meaning: A price_list or promotion change in the window_
- `price_promo.promo_code_errors` **supports** (ratio = 3.9)  
  _spec meaning: Promo-code error rate at least 3 times baseline, with a code end date in the alignment window_

**Ruled out**
- delivery_fee via `delivery_fee.stage_signature` (drop = 0.016)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0401: multi, cause(s): latency, traffic_mix
Slice: home / android / tail | Headline (code-owned): click_share down 19% (slowdown_factor); overall_kpi down 17% (android_share) | Ruled out: price_promo
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `latency.percentiles_rise` **supports** (p95_ratio = 3.1, timeout_rate = 0.0097, timeout_ratio = 7.0)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `latency.drop_is_broad` **supports** (segment_share = 0.29)  
  _spec meaning: No single segment explains more than 50% of the shortfall_
- `mix.mix_effect_share` **supports** (mix_share = 0.75, rate_share = 0.16)  
  _spec meaning: Mix share at least 60% and the rate effect at most 40% of the total change_
- `mix.segment_rates_flat` **supports** (fall = 0.02, p_value = 0.0013)  
  _spec meaning: Every segment with at least 15% of traffic is down less than 8%_

**Ruled out**
- price_promo via `price_promo.promo_code_errors` (deviation = 0.12)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0402: inconclusive, cause(s): none confirmed
Slice: electronics / android / head | Headline (code-owned): overall_kpi down 28% (none) | Ruled out: inventory
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- none

**Ruled out**
- inventory via `inventory.unavailable_rise` (rise_points = 0.0053)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0403: inconclusive, cause(s): none confirmed
Slice: beauty / ios / tail | Headline (code-owned): overall_kpi down 38% (none) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- none

**Ruled out**
- ranking via `ranking.config_diff_material` (change = 0.0)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0404: inconclusive, cause(s): none confirmed
Slice: electronics / android / head | Headline (code-owned): overall_kpi down 24% (none) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- none

**Ruled out**
- ranking via `ranking.replay_quality_drop` (change = 0.013)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0405: single, cause(s): traffic_mix
Slice: home / web / tail | Headline (code-owned): overall_kpi down 11% (tail_share) | Ruled out: latency
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `mix.mix_effect_share` **supports** (mix_share = 0.79, rate_share = 0.18)  
  _spec meaning: Mix share at least 60% and the rate effect at most 40% of the total change_
- `mix.segment_rates_flat` **supports** (fall = 0.041, p_value = 0.00061)  
  _spec meaning: Every segment with at least 15% of traffic is down less than 8%_

**Ruled out**
- latency via `latency.percentiles_rise` (p95_ratio = 1.11, timeout_ratio = 1.22)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0406: single, cause(s): latency
Slice: electronics / ios / torso | Headline (code-owned): click_share down 45% (slowdown_factor) | Ruled out: traffic_mix
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `latency.percentiles_rise` **supports** (p95_ratio = 3.4, timeout_rate = 0.011, timeout_ratio = 4.0)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `latency.drop_is_broad` **supports** (segment_share = 0.29)  
  _spec meaning: No single segment explains more than 50% of the shortfall_

**Ruled out**
- traffic_mix via `mix.mix_effect_share` (mix_share = 0.11)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0407: false_lead, cause(s): price_promo
Slice: beauty / web / head | Headline (code-owned): checkout_completion down 40% (promo_code_leave_share) | Ruled out: delivery_fee
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `price.change_in_data` **supports** (coverage_drop = 0.96)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price.cart_per_click_drop` **missing** (no numbers)  
  _spec meaning: Add-to-cart per click down less than 3%_
- `price.change_in_log` **supports** (no numbers; logged change: promotion)  
  _spec meaning: A price_list or promotion change in the window_
- `price_promo.promo_code_errors` **supports** (ratio = 5.1)  
  _spec meaning: Promo-code error rate at least 3 times baseline, with a code end date in the alignment window_

**Ruled out**
- delivery_fee via `delivery_fee.stage_signature` (drop = 0.037)

**Decoy**: shipping_policy: "Updated shipping policy to reflect new regional delivery options. No changes to fees or thresholds were made." (283 min before onset)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0408: single, cause(s): latency
Slice: beauty / web / tail | Headline (code-owned): click_share down 24% (slowdown_factor) | Ruled out: delivery_fee
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `latency.percentiles_rise` **supports** (p95_ratio = 3.0, timeout_rate = 0.012)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `latency.drop_is_broad` **supports** (segment_share = 0.36)  
  _spec meaning: No single segment explains more than 50% of the shortfall_

**Ruled out**
- delivery_fee via `delivery_fee.stage_signature` (drop = 0.014)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0409: single, cause(s): latency
Slice: electronics / android / torso | Headline (code-owned): click_share down 27% (slowdown_factor) | Ruled out: traffic_mix
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `latency.percentiles_rise` **supports** (p95_ratio = 2.8, timeout_rate = 0.0065, timeout_ratio = 6.3)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `latency.drop_is_broad` **supports** (segment_share = 0.22)  
  _spec meaning: No single segment explains more than 50% of the shortfall_

**Ruled out**
- traffic_mix via `mix.mix_effect_share` (mix_share = 0.1)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0410: false_lead, cause(s): latency
Slice: beauty / ios / head | Headline (code-owned): click_share down 49% (slowdown_factor) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `latency.percentiles_rise` **supports** (p95_ratio = 3.6, timeout_rate = 0.007, timeout_ratio = 5.3)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `latency.drop_is_broad` **supports** (segment_share = 0.16)  
  _spec meaning: No single segment explains more than 50% of the shortfall_
- `latency.deploy_in_log` **missing** (no numbers)

**Ruled out**
- ranking via `ranking.config_diff_material` (change = 0.0)

**Decoy**: ranker_config: "Updated search result display logic for mobile devices to prioritize relevance for specific head queries." (326 min before onset)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0411: single, cause(s): traffic_mix
Slice: apparel / android / tail | Headline (code-owned): overall_kpi down 24% (android_share) | Ruled out: latency
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `mix.mix_effect_share` **supports** (mix_share = 0.79, rate_share = 0.13)  
  _spec meaning: Mix share at least 60% and the rate effect at most 40% of the total change_
- `mix.segment_rates_flat` **supports** (fall = 0.062, p_value = 7.6e-05)  
  _spec meaning: Every segment with at least 15% of traffic is down less than 8%_

**Ruled out**
- latency via `latency.percentiles_rise` (p95_ratio = 1.11, timeout_ratio = 1.26)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0412: false_lead, cause(s): traffic_mix
Slice: home / android / tail | Headline (code-owned): overall_kpi down 27% (tail_share) | Ruled out: delivery_fee
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `mix.mix_effect_share` **supports** (mix_share = 0.73, rate_share = 0.27)  
  _spec meaning: Mix share at least 60% and the rate effect at most 40% of the total change_
- `mix.segment_rates_flat` **supports** (fall = 0.062, p_value = 0.00048)  
  _spec meaning: Every segment with at least 15% of traffic is down less than 8%_
- `mix.campaign_in_log` **missing** (no numbers)

**Ruled out**
- delivery_fee via `delivery_fee.stage_signature` (drop = 0.029)

**Decoy**: shipping_policy: "Updated the free shipping threshold and adjusted the delivery zone boundaries. No changes to per-item shipping costs or expedited options." (217 min before onset)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0413: single, cause(s): ranking
Slice: home / ios / torso | Headline (code-owned): click_share down 30% (ranker_setting) | Ruled out: traffic_mix
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `ranking.change_in_log` **supports** (no numbers; logged change: ranker_config)  
  _spec meaning: A ranker_config change in the alignment window_
- `ranking.click_share_drop` **supports** (cart_within = 0.058, drop = 0.3, p_value = 0.004)  
  _spec meaning: Click share down at least 10% (p below 0.01) and add-to-cart per click within 8%_
- `ranking.replay_quality_drop` **supports** (drop = 0.2)  
  _spec meaning: Average quality down at least 10% on the new settings_
- `ranking.config_diff_material` **supports** (change = 0.55)  
  _spec meaning: At least one setting changed by 25% or more_

**Ruled out**
- traffic_mix via `mix.mix_effect_share` (mix_share = 0.14)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0414: multi, cause(s): payment_failure, price_promo
Slice: home / ios / tail | Headline (code-owned): checkout_completion down 14% (primary_failure_share) | Ruled out: delivery_fee
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `payment_failure.stage_signature` **supports** (drop = 0.14, p_value = 0.00021, start_within = 0.043)  
  _spec meaning: Checkout completion rate down at least 10% (p below 0.01), and checkout start rate within 8%_
- `payment_failure.route_failure_rate` **supports** (ratio = 5.0)  
  _spec meaning: Primary-route failure rate at least 2 times baseline, starting in the alignment window_
- `price.change_in_data` **supports** (coverage_drop = 0.99, price_rise = 0.16)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price.cart_per_click_drop` **missing** (no numbers)  
  _spec meaning: Add-to-cart per click down less than 3%_
- `price_promo.promo_code_errors` **supports** (ratio = 4.9)  
  _spec meaning: Promo-code error rate at least 3 times baseline, with a code end date in the alignment window_

**Ruled out**
- delivery_fee via `delivery_fee.stage_signature` (drop = 0.027)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0415: false_lead, cause(s): latency
Slice: beauty / android / head | Headline (code-owned): click_share down 25% (slowdown_factor) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `latency.percentiles_rise` **supports** (p95_ratio = 3.3, timeout_rate = 0.01, timeout_ratio = 6.0)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `latency.drop_is_broad` **supports** (segment_share = 0.17)  
  _spec meaning: No single segment explains more than 50% of the shortfall_
- `latency.deploy_in_log` **supports** (no numbers; logged change: deploy)  
  _spec meaning: A search-service deploy in the window_

**Ruled out**
- ranking via `ranking.config_diff_material` (change = 0.0)

**Decoy**: ranker_config: "Updated search result ranking algorithm to improve relevance for long-tail queries. No changes to core ranking signals." (295 min before onset)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0416: single, cause(s): price_promo
Slice: home / android / torso | Headline (code-owned): checkout_completion down 25% (promo_code_order_share) | Ruled out: payment_failure
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `price.change_in_data` **supports** (coverage_drop = 0.84)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price_promo.promo_code_errors` **supports** (ratio = 5.4)  
  _spec meaning: Promo-code error rate at least 3 times baseline, with a code end date in the alignment window_
- `price.cart_per_click_drop` **missing** (no numbers)  
  _spec meaning: Add-to-cart per click down less than 3%_

**Ruled out**
- payment_failure via `payment_failure.stage_signature` (drop = 0.031)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0417: multi, cause(s): payment_failure, traffic_mix
Slice: beauty / web / tail | Headline (code-owned): checkout_completion down 41% (primary_failure_share); overall_kpi down 20% (tail_share) | Ruled out: delivery_fee
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `payment_failure.stage_signature` **supports** (drop = 0.41, p_value = 0.0035, start_within = 0.042)  
  _spec meaning: Checkout completion rate down at least 10% (p below 0.01), and checkout start rate within 8%_
- `payment_failure.route_failure_rate` **supports** (ratio = 4.3)  
  _spec meaning: Primary-route failure rate at least 2 times baseline, starting in the alignment window_
- `mix.mix_effect_share` **supports** (mix_share = 0.78, rate_share = 0.12)  
  _spec meaning: Mix share at least 60% and the rate effect at most 40% of the total change_
- `mix.segment_rates_flat` **supports** (fall = 0.025, p_value = 0.0034)  
  _spec meaning: Every segment with at least 15% of traffic is down less than 8%_

**Ruled out**
- delivery_fee via `delivery_fee.stage_signature` (drop = 0.024)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0418: transient, cause(s): none confirmed
Slice: home / android / tail | Headline (code-owned): overall_kpi down 16% (none) | Ruled out: n/a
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

## inc-0419: single, cause(s): latency
Slice: home / android / tail | Headline (code-owned): click_share down 41% (slowdown_factor) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `latency.percentiles_rise` **supports** (p95_ratio = 3.5, timeout_rate = 0.0081, timeout_ratio = 5.0)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `latency.drop_is_broad` **supports** (segment_share = 0.29)  
  _spec meaning: No single segment explains more than 50% of the shortfall_

**Ruled out**
- ranking via `ranking.config_diff_material` (change = 0.0)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0420: single, cause(s): ranking
Slice: beauty / ios / tail | Headline (code-owned): click_share down 38% (ranker_setting) | Ruled out: price_promo
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `ranking.change_in_log` **supports** (no numbers; logged change: ranker_config)  
  _spec meaning: A ranker_config change in the alignment window_
- `ranking.click_share_drop` **supports** (cart_within = 0.02, drop = 0.38, p_value = 0.00053)  
  _spec meaning: Click share down at least 10% (p below 0.01) and add-to-cart per click within 8%_
- `ranking.replay_quality_drop` **supports** (drop = 0.23)  
  _spec meaning: Average quality down at least 10% on the new settings_
- `ranking.config_diff_material` **supports** (change = 0.6)  
  _spec meaning: At least one setting changed by 25% or more_

**Ruled out**
- price_promo via `price_promo.promo_code_errors` (deviation = 0.074)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0421: single, cause(s): latency
Slice: apparel / ios / tail | Headline (code-owned): click_share down 49% (slowdown_factor) | Ruled out: price_promo
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `latency.percentiles_rise` **supports** (p95_ratio = 3.3, timeout_rate = 0.0063, timeout_ratio = 4.2)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `latency.drop_is_broad` **supports** (segment_share = 0.24)  
  _spec meaning: No single segment explains more than 50% of the shortfall_

**Ruled out**
- price_promo via `price_promo.promo_code_errors` (deviation = 0.12)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0422: single, cause(s): inventory
Slice: apparel / android / torso | Headline (code-owned): cart_per_click down 14% (unavailable_share) | Ruled out: payment_failure
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `inventory.unavailable_rise` **supports** (ratio = 4.6, rise_points = 0.1)  
  _spec meaning: Unavailable share in the affected categories up at least 5 points and at least 2 times baseline, rise started in the window_
- `inventory.top_items_unavailable` **supports** (share = 0.4)  
  _spec meaning: At least 15% of the baseline top-100 clicked items unavailable_
- `inventory.cart_per_click_drop` **supports** (drop = 0.14)  
  _spec meaning: Add-to-cart per click down at least 10%_

**Ruled out**
- payment_failure via `payment_failure.route_failure_rate` (deviation = 0.061)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0423: single, cause(s): price_promo
Slice: toys / web / head | Headline (code-owned): checkout_completion down 40% (promo_code_order_share) | Ruled out: payment_failure
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `price.change_in_data` **supports** (coverage_drop = 0.87)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price_promo.promo_code_errors` **supports** (ratio = 7.1)  
  _spec meaning: Promo-code error rate at least 3 times baseline, with a code end date in the alignment window_
- `price.cart_per_click_drop` **missing** (no numbers)  
  _spec meaning: Add-to-cart per click down less than 3%_
- `price.change_in_log` **missing** (no numbers)

**Ruled out**
- payment_failure via `payment_failure.stage_signature` (drop = 0.019)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0424: inconclusive, cause(s): none confirmed
Slice: apparel / android / tail | Headline (code-owned): overall_kpi down 46% (none) | Ruled out: delivery_fee
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- none

**Ruled out**
- delivery_fee via `delivery_fee.stage_signature` (drop = 0.038)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0425: single, cause(s): ranking
Slice: beauty / web / head | Headline (code-owned): click_share down 41% (ranker_setting) | Ruled out: delivery_fee
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `ranking.change_in_log` **supports** (no numbers; logged change: ranker_config)  
  _spec meaning: A ranker_config change in the alignment window_
- `ranking.click_share_drop` **supports** (cart_within = 0.026, drop = 0.41, p_value = 0.00012)  
  _spec meaning: Click share down at least 10% (p below 0.01) and add-to-cart per click within 8%_
- `ranking.replay_quality_drop` **supports** (drop = 0.24)  
  _spec meaning: Average quality down at least 10% on the new settings_

**Ruled out**
- delivery_fee via `delivery_fee.stage_signature` (drop = 0.012)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0426: single, cause(s): inventory
Slice: home / ios / torso | Headline (code-owned): cart_per_click down 36% (unavailable_share) | Ruled out: payment_failure
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `inventory.unavailable_rise` **supports** (ratio = 2.9, rise_points = 0.089)  
  _spec meaning: Unavailable share in the affected categories up at least 5 points and at least 2 times baseline, rise started in the window_
- `inventory.top_items_unavailable` **supports** (share = 0.45)  
  _spec meaning: At least 15% of the baseline top-100 clicked items unavailable_
- `inventory.cart_per_click_drop` **supports** (drop = 0.36)  
  _spec meaning: Add-to-cart per click down at least 10%_

**Ruled out**
- payment_failure via `payment_failure.stage_signature` (drop = 0.011)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0427: single, cause(s): payment_failure
Slice: electronics / android / torso | Headline (code-owned): checkout_completion down 47% (primary_failure_share) | Ruled out: delivery_fee
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `payment_failure.stage_signature` **supports** (drop = 0.47, p_value = 0.0022, start_within = 0.043)  
  _spec meaning: Checkout completion rate down at least 10% (p below 0.01), and checkout start rate within 8%_
- `payment_failure.route_failure_rate` **supports** (ratio = 3.1)  
  _spec meaning: Primary-route failure rate at least 2 times baseline, starting in the alignment window_

**Ruled out**
- delivery_fee via `delivery_fee.stage_signature` (drop = 0.031)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0428: single, cause(s): ranking
Slice: toys / ios / tail | Headline (code-owned): click_share down 32% (ranker_setting) | Ruled out: payment_failure
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `ranking.change_in_log` **supports** (no numbers; logged change: ranker_config)  
  _spec meaning: A ranker_config change in the alignment window_
- `ranking.click_share_drop` **supports** (cart_within = 0.05, drop = 0.32, p_value = 0.0014)  
  _spec meaning: Click share down at least 10% (p below 0.01) and add-to-cart per click within 8%_
- `ranking.replay_quality_drop` **supports** (drop = 0.22)  
  _spec meaning: Average quality down at least 10% on the new settings_

**Ruled out**
- payment_failure via `payment_failure.route_failure_rate` (deviation = 0.13)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0429: inconclusive, cause(s): none confirmed
Slice: toys / android / head | Headline (code-owned): overall_kpi down 32% (none) | Ruled out: inventory
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- none

**Ruled out**
- inventory via `inventory.unavailable_rise` (rise_points = 0.0035)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0430: single, cause(s): inventory
Slice: home / ios / torso | Headline (code-owned): cart_per_click down 28% (unavailable_share) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `inventory.unavailable_rise` **supports** (ratio = 2.5, rise_points = 0.067)  
  _spec meaning: Unavailable share in the affected categories up at least 5 points and at least 2 times baseline, rise started in the window_
- `inventory.top_items_unavailable` **supports** (share = 0.69)  
  _spec meaning: At least 15% of the baseline top-100 clicked items unavailable_
- `inventory.cart_per_click_drop` **supports** (drop = 0.28)  
  _spec meaning: Add-to-cart per click down at least 10%_

**Ruled out**
- ranking via `ranking.config_diff_material` (change = 0.0)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0431: multi, cause(s): inventory, price_promo
Slice: apparel / ios / tail | Headline (code-owned): cart_per_click down 16% (unavailable_share); checkout_completion down 16% (promo_code_order_share) | Ruled out: traffic_mix
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `inventory.unavailable_rise` **supports** (ratio = 4.1, rise_points = 0.1)  
  _spec meaning: Unavailable share in the affected categories up at least 5 points and at least 2 times baseline, rise started in the window_
- `inventory.top_items_unavailable` **supports** (share = 0.66)  
  _spec meaning: At least 15% of the baseline top-100 clicked items unavailable_
- `inventory.cart_per_click_drop` **supports** (drop = 0.16)  
  _spec meaning: Add-to-cart per click down at least 10%_
- `price.change_in_data` **supports** (price_rise = 0.12)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price_promo.promo_code_errors` **supports** (ratio = 5.1)  
  _spec meaning: Promo-code error rate at least 3 times baseline, with a code end date in the alignment window_

**Ruled out**
- traffic_mix via `mix.mix_effect_share` (mix_share = 0.19)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0432: inconclusive, cause(s): none confirmed
Slice: toys / web / torso | Headline (code-owned): overall_kpi down 12% (none) | Ruled out: price_promo
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- none

**Ruled out**
- price_promo via `price_promo.promo_code_errors` (deviation = 0.16)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0433: single, cause(s): inventory
Slice: electronics / ios / torso | Headline (code-owned): cart_per_click down 14% (unavailable_share) | Ruled out: payment_failure
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `inventory.unavailable_rise` **supports** (ratio = 4.9, rise_points = 0.092)  
  _spec meaning: Unavailable share in the affected categories up at least 5 points and at least 2 times baseline, rise started in the window_
- `inventory.cart_per_click_drop` **supports** (drop = 0.14)  
  _spec meaning: Add-to-cart per click down at least 10%_

**Ruled out**
- payment_failure via `payment_failure.route_failure_rate` (deviation = 0.11)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0434: transient, cause(s): none confirmed
Slice: apparel / android / tail | Headline (code-owned): overall_kpi down 13% (none) | Ruled out: n/a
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

## inc-0435: single, cause(s): inventory
Slice: apparel / android / tail | Headline (code-owned): cart_per_click down 26% (unavailable_share) | Ruled out: latency
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `inventory.unavailable_rise` **supports** (ratio = 3.2, rise_points = 0.062)  
  _spec meaning: Unavailable share in the affected categories up at least 5 points and at least 2 times baseline, rise started in the window_
- `inventory.top_items_unavailable` **supports** (share = 0.41)  
  _spec meaning: At least 15% of the baseline top-100 clicked items unavailable_
- `inventory.cart_per_click_drop` **supports** (drop = 0.26)  
  _spec meaning: Add-to-cart per click down at least 10%_

**Ruled out**
- latency via `latency.percentiles_rise` (p95_ratio = 1.06, timeout_ratio = 1.12)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0436: multi, cause(s): delivery_fee, latency
Slice: electronics / ios / tail | Headline (code-owned): checkout_start down 18% (free_delivery_threshold); click_share down 16% (slowdown_factor) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `delivery_fee.stage_signature` **supports** (drop = 0.18, other_stages_within = 0.039, p_value = 0.00017)  
  _spec meaning: Checkout start rate down at least 10% (p below 0.01), and click share and add-to-cart per click each within 8%_
- `delivery_fee.policy_change_in_log` **supports** (no numbers; logged change: shipping_policy)  
  _spec meaning: A shipping_policy change in the alignment window_
- `latency.percentiles_rise` **supports** (p95_ratio = 1.8, timeout_rate = 0.011, timeout_ratio = 5.2)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `latency.drop_is_broad` **supports** (segment_share = 0.2)  
  _spec meaning: No single segment explains more than 50% of the shortfall_

**Ruled out**
- ranking via `ranking.config_diff_material` (change = 0.0)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0437: single, cause(s): inventory
Slice: apparel / ios / tail | Headline (code-owned): cart_per_click down 32% (unavailable_share) | Ruled out: traffic_mix
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `inventory.unavailable_rise` **supports** (ratio = 4.4, rise_points = 0.12)  
  _spec meaning: Unavailable share in the affected categories up at least 5 points and at least 2 times baseline, rise started in the window_
- `inventory.top_items_unavailable` **supports** (share = 0.29)  
  _spec meaning: At least 15% of the baseline top-100 clicked items unavailable_
- `inventory.cart_per_click_drop` **supports** (drop = 0.32)  
  _spec meaning: Add-to-cart per click down at least 10%_

**Ruled out**
- traffic_mix via `mix.mix_effect_share` (mix_share = 0.1)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0438: single, cause(s): delivery_fee
Slice: home / android / torso | Headline (code-owned): checkout_start down 19% (delivery_fee) | Ruled out: traffic_mix
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `delivery_fee.stage_signature` **supports** (drop = 0.19, other_stages_within = 0.041, p_value = 9.4e-05)  
  _spec meaning: Checkout start rate down at least 10% (p below 0.01), and click share and add-to-cart per click each within 8%_
- `delivery_fee.policy_change_in_log` **supports** (no numbers; logged change: shipping_policy)  
  _spec meaning: A shipping_policy change in the alignment window_
- `delivery_fee.fee_material` **supports** (raise = 0.6)  
  _spec meaning: The threshold or the fee raised by 25% or more_

**Ruled out**
- traffic_mix via `mix.mix_effect_share` (mix_share = 0.13)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0439: transient, cause(s): none confirmed
Slice: beauty / android / tail | Headline (code-owned): overall_kpi down 11% (none) | Ruled out: n/a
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

## inc-0440: multi, cause(s): payment_failure, delivery_fee
Slice: home / web / tail | Headline (code-owned): checkout_completion down 24% (primary_failure_share); checkout_start down 23% (free_delivery_threshold) | Ruled out: traffic_mix
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `payment_failure.stage_signature` **supports** (drop = 0.24, p_value = 0.00031, start_within = 0.026)  
  _spec meaning: Checkout completion rate down at least 10% (p below 0.01), and checkout start rate within 8%_
- `payment_failure.route_failure_rate` **supports** (ratio = 4.8)  
  _spec meaning: Primary-route failure rate at least 2 times baseline, starting in the alignment window_
- `delivery_fee.stage_signature` **supports** (drop = 0.23, other_stages_within = 0.037, p_value = 0.0045)  
  _spec meaning: Checkout start rate down at least 10% (p below 0.01), and click share and add-to-cart per click each within 8%_
- `delivery_fee.policy_change_in_log` **supports** (no numbers; logged change: shipping_policy)  
  _spec meaning: A shipping_policy change in the alignment window_

**Ruled out**
- traffic_mix via `mix.mix_effect_share` (mix_share = 0.19)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0441: single, cause(s): latency
Slice: toys / web / head | Headline (code-owned): click_share down 37% (slowdown_factor) | Ruled out: inventory
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `latency.percentiles_rise` **supports** (p95_ratio = 2.8, timeout_rate = 0.012, timeout_ratio = 5.7)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `latency.drop_is_broad` **supports** (segment_share = 0.14)  
  _spec meaning: No single segment explains more than 50% of the shortfall_

**Ruled out**
- inventory via `inventory.unavailable_rise` (rise_points = 0.0073)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0442: single, cause(s): payment_failure
Slice: beauty / web / tail | Headline (code-owned): checkout_completion down 48% (primary_failure_share) | Ruled out: delivery_fee
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `payment_failure.stage_signature` **supports** (drop = 0.48, p_value = 0.00045, start_within = 0.045)  
  _spec meaning: Checkout completion rate down at least 10% (p below 0.01), and checkout start rate within 8%_
- `payment_failure.route_failure_rate` **supports** (ratio = 3.9)  
  _spec meaning: Primary-route failure rate at least 2 times baseline, starting in the alignment window_

**Ruled out**
- delivery_fee via `delivery_fee.stage_signature` (drop = 0.037)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0443: multi, cause(s): payment_failure, price_promo
Slice: home / android / head | Headline (code-owned): checkout_completion down 33% (primary_failure_share); cart_per_click down 14% (promotion_coverage_multiplier) | Ruled out: delivery_fee
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `payment_failure.stage_signature` **supports** (drop = 0.33, p_value = 0.0029, start_within = 0.056)  
  _spec meaning: Checkout completion rate down at least 10% (p below 0.01), and checkout start rate within 8%_
- `payment_failure.route_failure_rate` **supports** (ratio = 3.4)  
  _spec meaning: Primary-route failure rate at least 2 times baseline, starting in the alignment window_
- `price.change_in_data` **supports** (coverage_drop = 0.86)  
  _spec meaning: Price index up at least 8%, or promotion coverage down at least 50%, started in the window_
- `price.cart_per_click_drop` **supports** (click_within = 0.02, drop = 0.14)  
  _spec meaning: Add-to-cart per click down at least 10% and click share within 8%_
- `price_promo.promo_code_errors` **supports** (ratio = 5.0)  
  _spec meaning: Promo-code error rate at least 3 times baseline, with a code end date in the alignment window_

**Ruled out**
- delivery_fee via `delivery_fee.stage_signature` (drop = 0.031)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0444: multi, cause(s): latency, ranking
Slice: home / ios / head | Headline (code-owned): click_share down 45% (slowdown_factor) | Ruled out: price_promo
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `latency.percentiles_rise` **supports** (p95_ratio = 2.4, timeout_rate = 0.012, timeout_ratio = 7.0)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `ranking.change_in_log` **supports** (no numbers; logged change: ranker_config)  
  _spec meaning: A ranker_config change in the alignment window_
- `ranking.click_share_drop` **supports** (cart_within = 0.044, drop = 0.45, p_value = 0.00076)  
  _spec meaning: Click share down at least 10% (p below 0.01) and add-to-cart per click within 8%_

**Ruled out**
- price_promo via `price_promo.promo_code_errors` (deviation = 0.15)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0445: single, cause(s): ranking
Slice: home / android / head | Headline (code-owned): click_share down 22% (ranker_setting) | Ruled out: traffic_mix
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `ranking.change_in_log` **supports** (no numbers; logged change: ranker_config)  
  _spec meaning: A ranker_config change in the alignment window_
- `ranking.click_share_drop` **supports** (cart_within = 0.041, drop = 0.22, p_value = 0.00044)  
  _spec meaning: Click share down at least 10% (p below 0.01) and add-to-cart per click within 8%_
- `ranking.replay_quality_drop` **supports** (drop = 0.19)  
  _spec meaning: Average quality down at least 10% on the new settings_

**Ruled out**
- traffic_mix via `mix.mix_effect_share` (mix_share = 0.13)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0446: false_lead, cause(s): delivery_fee
Slice: electronics / web / torso | Headline (code-owned): checkout_start down 24% (free_delivery_threshold) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `delivery_fee.stage_signature` **supports** (drop = 0.24, other_stages_within = 0.022, p_value = 9.6e-05)  
  _spec meaning: Checkout start rate down at least 10% (p below 0.01), and click share and add-to-cart per click each within 8%_
- `delivery_fee.policy_change_in_log` **supports** (no numbers; logged change: shipping_policy)  
  _spec meaning: A shipping_policy change in the alignment window_
- `delivery_fee.fee_material` **supports** (raise = 0.51)  
  _spec meaning: The threshold or the fee raised by 25% or more_

**Ruled out**
- ranking via `ranking.config_diff_material` (change = 0.0)

**Decoy**: ranker_config: "Updated search result ranking algorithm to prioritize items with higher user engagement. Minor adjustments to weightings applied." (152 min before onset)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0447: single, cause(s): traffic_mix
Slice: beauty / android / tail | Headline (code-owned): overall_kpi down 25% (tail_share) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `mix.mix_effect_share` **supports** (mix_share = 0.72, rate_share = 0.19)  
  _spec meaning: Mix share at least 60% and the rate effect at most 40% of the total change_
- `mix.segment_rates_flat` **supports** (fall = 0.022, p_value = 0.00071)  
  _spec meaning: Every segment with at least 15% of traffic is down less than 8%_

**Ruled out**
- ranking via `ranking.config_diff_material` (change = 0.0)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0448: single, cause(s): traffic_mix
Slice: toys / android / tail | Headline (code-owned): overall_kpi down 15% (android_share) | Ruled out: delivery_fee
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `mix.mix_effect_share` **supports** (mix_share = 0.77, rate_share = 0.2)  
  _spec meaning: Mix share at least 60% and the rate effect at most 40% of the total change_
- `mix.segment_rates_flat` **supports** (fall = 0.018, p_value = 0.0013)  
  _spec meaning: Every segment with at least 15% of traffic is down less than 8%_

**Ruled out**
- delivery_fee via `delivery_fee.stage_signature` (drop = 0.035)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0449: single, cause(s): inventory
Slice: home / android / head | Headline (code-owned): cart_per_click down 25% (unavailable_share) | Ruled out: ranking
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `inventory.unavailable_rise` **supports** (ratio = 4.6, rise_points = 0.062)  
  _spec meaning: Unavailable share in the affected categories up at least 5 points and at least 2 times baseline, rise started in the window_
- `inventory.top_items_unavailable` **supports** (share = 0.63)  
  _spec meaning: At least 15% of the baseline top-100 clicked items unavailable_
- `inventory.cart_per_click_drop` **supports** (drop = 0.25)  
  _spec meaning: Add-to-cart per click down at least 10%_

**Ruled out**
- ranking via `ranking.config_diff_material` (change = 0.0)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---

## inc-0450: single, cause(s): latency
Slice: toys / ios / head | Headline (code-owned): click_share down 34% (slowdown_factor) | Ruled out: payment_failure
Model: gemini-2.5-flash-ptu, 1 attempt(s)

**Readings**
- `latency.percentiles_rise` **supports** (p95_ratio = 2.7, timeout_rate = 0.012, timeout_ratio = 7.3)  
  _spec meaning: p95 at least 1.5 times baseline, or timeout rate at least 3 times baseline and at least 0.5%_
- `latency.drop_is_broad` **supports** (segment_share = 0.14)  
  _spec meaning: No single segment explains more than 50% of the shortfall_

**Ruled out**
- payment_failure via `payment_failure.route_failure_rate` (deviation = 0.1)

**Current validator**: passes

- [ ] Evidence points at the named cause(s) and not at something else
- [ ] Numbers are believable for this kind of incident and not copy-pasted from other cards
- [ ] The ruled-out cause is excluded for a sensible reason
- [ ] Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause
- Verdict: OK / FIX / REJECT   Notes: 

---
