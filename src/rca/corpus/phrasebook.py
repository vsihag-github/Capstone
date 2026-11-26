"""Prose building blocks for scripted incident records.

Every phrase restates something the spec already says (``spec/causes.toml`` mechanisms and signals), without digits:
``check.py`` forbids any number in the body that is not in the facts table. Several variants per slot keep records of the
same cause from copying each other (the checker rejects heavy five-word overlap).
"""

# trigger clause per (cause, knob); the (cause, None) entry is the default for knobs without their own wording
TRIGGERS: dict[tuple[str, str | None], tuple[str, ...]] = {
    ("ranking", None): (
        "a ranker configuration version shipped and changed the relevance weights, so results were ordered worse for shoppers",
        "a new ranker config went live without a canary and reordered results to the shoppers' disadvantage",
        "a config push changed the ranker weights and shoppers began seeing less useful result orders",
        "a relevance configuration change altered the ranker weights and degraded result ordering",
    ),
    ("inventory", None): (
        "an inventory feed failure marked more items unavailable in some categories, so shoppers could not add what they found",
        "a failed feed sync left stale availability flags, so more items showed as unavailable in the affected categories",
        "the product feed broke and a larger share of items in some categories was served as unavailable",
        "a feed update failed and shoppers hit more unavailable items than usual",
    ),
    ("traffic_mix", "tail_share"): (
        "a campaign brought in more tail queries while each segment kept converting as before",
        "a marketing campaign shifted the audience toward tail queries; segment rates themselves stayed put",
    ),
    ("traffic_mix", "android_share"): (
        "a campaign brought in more Android sessions while each segment kept converting as before",
        "a marketing campaign shifted the audience toward Android sessions; segment rates themselves stayed put",
    ),
    ("price_promo", "price_multiplier"): (
        "a price list push raised prices in the affected categories",
        "a price update went out and prices rose in the affected categories",
        "new price data was pushed and shoppers saw higher prices in the affected categories",
        "a repricing job pushed higher prices live in the affected categories",
    ),
    ("price_promo", "promotion_coverage_multiplier"): (
        "a promotion ended and promotion coverage fell in the affected categories",
        "a promotion schedule change removed offers, so promotion coverage dropped in the affected categories",
        "promotions lapsed early and fewer items carried an offer in the affected categories",
        "a campaign of offers wrapped up and fewer items carried a promotion in the affected categories",
    ),
    ("price_promo", "promo_code_order_share"): (
        "a promo code reached its end date and began failing at checkout",
        "a promo code expired and shoppers who applied it got errors at checkout",
        "a promo code's end date passed and orders using it started to error",
        "a promo code lapsed and orders that used it began to error at checkout",
    ),
    ("price_promo", "promo_code_leave_share"): (
        "a promo code reached its end date and shoppers who hit the error left at checkout",
        "an expired promo code produced checkout errors and many shoppers abandoned",
        "a promo code expired, errored at checkout, and shoppers walked away",
        "a promo code ran past its end date, threw checkout errors, and shoppers left",
    ),
    ("latency", None): (
        "a search-service deployment made every request slower, and impatient shoppers left before results appeared",
        "a deployment of the search service slowed all requests and shoppers abandoned the results page",
        "after a search-service deploy every request took longer and shoppers left before results loaded",
        "a new search-service deployment made each request slower and shoppers left before results rendered",
    ),
    ("delivery_fee", "free_delivery_threshold"): (
        "a shipping-policy change raised the free-delivery threshold, so fewer carts started checkout",
        "the shipping policy was updated with a higher free-delivery threshold and fewer carts moved to checkout",
        "a higher free-delivery threshold went live and carts below it stopped starting checkout",
        "the free-delivery threshold moved up and carts below it no longer started checkout",
    ),
    ("delivery_fee", "delivery_fee"): (
        "a shipping-policy change raised the delivery fee, so fewer carts started checkout",
        "the shipping policy was updated with a higher delivery fee and fewer carts moved to checkout",
        "a higher delivery fee went live and fewer shoppers started checkout",
        "the delivery fee was raised and fewer shoppers started checkout",
    ),
    ("payment_failure", None): (
        "the primary payment route began failing for a share of attempts while the backup route still worked",
        "the primary route started rejecting payment attempts although backup capacity remained available",
        "a share of payment attempts failed on the primary route; the backup route was healthy",
        "the primary route failed a share of payment attempts while the backup route stayed healthy",
    ),
}

# evidence phrase per checklist signal id (causes.<cause>.signals); two variants each
SIGNALS: dict[str, tuple[str, ...]] = {
    "ranking.change_in_log": (
        "a ranker_config change sat inside the alignment window",
        "the change log showed a ranker_config change around onset",
    ),
    "ranking.click_share_drop": (
        "click share fell while add-to-cart per click held",
        "click share was clearly down but add-to-cart per click stayed within its normal band",
    ),
    "ranking.replay_quality_drop": (
        "replayed queries scored worse on the new settings",
        "replaying queries showed lower result quality under the new settings",
    ),
    "ranking.config_diff_material": (
        "the config diff showed at least one ranker setting changed materially",
        "comparing versions showed a material change to a ranker setting",
    ),
    "inventory.unavailable_rise": (
        "the unavailable share in the affected categories rose well above baseline, starting inside the window",
        "unavailable items jumped in the affected categories, beginning inside the window",
    ),
    "inventory.top_items_unavailable": (
        "a large part of the usual top clicked items had become unavailable",
        "many of the baseline top clicked items were out of stock",
    ),
    "inventory.feed_failure_logged": (
        "a failed feed_sync was logged inside the window",
        "the change log recorded a failed feed sync in the window",
    ),
    "inventory.cart_per_click_drop": (
        "add-to-cart per click dropped noticeably",
        "fewer clicking sessions added an item to the cart",
    ),
    "mix.mix_effect_share": (
        "most of the change was explained by the mix of traffic rather than by rates",
        "the mix effect accounted for the bulk of the change and the rate effect for little",
    ),
    "mix.segment_rates_flat": (
        "every large segment converted about as before",
        "no large segment showed a real rate drop of its own",
    ),
    "mix.campaign_in_log": (
        "a campaign entry appeared in the change log inside the window",
        "the change log carried a campaign launch around onset",
    ),
    "price.change_in_data": (
        "the price index rose or promotion coverage fell, starting inside the window",
        "price and promotion history showed a rise in prices or a loss of coverage from onset",
    ),
    "price.cart_per_click_drop": (
        "add-to-cart per click fell while click share stayed in its normal range",
        "shoppers still clicked but added fewer items to the cart",
    ),
    "price.change_in_log": (
        "a price_list or promotion change was logged inside the window",
        "the change log recorded a price or promotion change around onset",
    ),
    "price_promo.promo_code_errors": (
        "promo-code errors at checkout ran well above baseline, with a code end date inside the alignment window",
        "checkout diagnostics showed a spike of promo-code errors and a code end date inside the window",
    ),
    "latency.percentiles_rise": (
        "the slowest response times and the timeout rate rose well beyond baseline",
        "latency percentiles and timeouts were both clearly above baseline",
    ),
    "latency.drop_is_broad": (
        "no single segment explained most of the shortfall, so the drop was broad",
        "the shortfall was spread across segments rather than concentrated in one",
    ),
    "latency.deploy_in_log": (
        "a search-service deploy was logged inside the window",
        "the change log showed a search-service deployment around onset",
    ),
    "delivery_fee.stage_signature": (
        "checkout start fell while click share and add-to-cart per click held",
        "only the checkout start rate was down; earlier stages stayed within their normal band",
    ),
    "delivery_fee.policy_change_in_log": (
        "a shipping_policy change was logged inside the alignment window",
        "the change log carried a shipping_policy change around onset",
    ),
    "delivery_fee.fee_material": (
        "the free-delivery threshold or the fee had been raised materially",
        "checkout diagnostics showed a materially higher threshold or fee",
    ),
    "payment_failure.stage_signature": (
        "checkout completion fell while checkout start held steady",
        "only the checkout completion rate was down; checkout start stayed within its normal band",
    ),
    "payment_failure.route_failure_rate": (
        "the primary route failure rate ran well above baseline, starting inside the alignment window",
        "checkout diagnostics showed the primary route failing far more often than usual from onset",
    ),
}

# promo-code incidents never show an add-to-cart signature, so those signals are only eligible for the other price knobs
PROMO_ONLY = {"price_promo.promo_code_errors"}
NOT_PROMO = {"price.change_in_data", "price.cart_per_click_drop"}

# why a *different* catalog cause was ruled out: (no change logged, a decoy change was logged); each cites a real contradiction
RULED_OUT: dict[str, tuple[str, str]] = {
    "ranking": (
        "no ranker configuration change was logged around onset",
        "replayed queries showed no loss of result quality",
    ),
    "inventory": (
        "the unavailable share stayed near its baseline",
        "the unavailable share stayed near its baseline",
    ),
    "traffic_mix": (
        "mix explained only a small part of the change",
        "mix explained only a small part of the change",
    ),
    "price_promo": (
        "price index and promotion coverage stayed near baseline",
        "price index and promotion coverage stayed near baseline",
    ),
    "latency": (
        "response times and timeouts stayed near baseline",
        "response times and timeouts stayed near baseline",
    ),
    "delivery_fee": (
        "no shipping-policy change was logged around onset",
        "the threshold and fee had not been raised materially",
    ),
    "payment_failure": (
        "the primary route failure rate stayed near baseline",
        "the primary route failure rate stayed near baseline",
    ),
}

FLAVOR_TEXT = {
    "outside_catalog": (
        "no catalog cause's signals fit the pattern, which points to a fault outside the catalog",
        "every catalog cause was checked and none of their signal sets fit, so the fault lies outside the catalog",
        "the pattern matched no catalog cause; the likely fault is outside the catalog",
    ),
    "missing_evidence": (
        "a critical signal was missing, so the remaining evidence could not name a catalog cause",
        "key evidence was missing or conflicting and no catalog cause could be judged fairly",
        "conflicting readings and a missing signal left every catalog cause unsupported",
    ),
}

# what a suspected-first change looks like in the log, per cause (false_lead records only)
DECOY_CHANGE = {
    "ranking": "ranker configuration change",
    "inventory": "feed sync change",
    "traffic_mix": "campaign launch",
    "price_promo": "price or promotion change",
    "latency": "search-service deployment",
    "delivery_fee": "shipping-policy change",
    "payment_failure": "payment-route configuration change",
}

HINTS = (
    "This prior incident is a similarity hint, not evidence about a current alert.",
    "A past example cannot establish today's cause.",
    "Similarity does not establish today's cause.",
    "Current telemetry must support any new diagnosis.",
    "Old cases are context rather than current evidence.",
    "Use the earlier event as a hint, never as proof.",
    "Today's alert needs independently measured evidence.",
)

CAUTIONS = (
    "The figures describe this synthetic past case only and must not be carried over to a new alert.",
    "A coincident change alone was not sufficient; timing and stage-specific comparisons were needed.",
    "Investigators compared the slice with the unaffected population before assigning a cause.",
    "The historical label is not a substitute for checking current telemetry and the change log.",
    "No single comparison was trusted on its own.",
    "Segment views were checked before any conclusion was written down.",
    "Timing was treated as a hint, and each claim needed its own supporting signal.",
    "This record is a past example and carries no weight for a new alert beyond similarity.",
)

# ---- sentence pools: str.format templates; wide enough that two records rarely pick the same wording in many slots ----------------
FIGURES = (  # {Name}/{name} stage text, {b} baseline percent, {o} later percent, {c} relative change
    "{Name} started at {b} percent and fell to {o} percent, a relative change of {c}%.",
    "The baseline for {name} was {b} percent against {o} percent afterwards, a relative change of {c}%.",
    "{Name} measured {b} percent at baseline and {o} percent after onset; the relative change is {c}%.",
    "Against a baseline of {b} percent, {name} came in at {o} percent, which is a relative change of {c}%.",
    "{Name} slid from {b} percent to {o} percent, a relative change of {c}%.",
)
STAGE_LINES = (  # {stage}/{setting} are the raw spec ids
    "The affected stage was {stage} and the setting under inspection was {setting}.",
    "Stage under inspection: {stage}; setting: {setting}.",
    "The focal stage was {stage}, paired with setting {setting}.",
    "The stage in question was {stage}; the setting checked was {setting}.",
    "Stage {stage} carried the footprint, with setting {setting} under review.",
)
NO_SETTING_LINES = (  # cause-less records: no catalog knob applies
    "The stage checked was {stage}; no catalog setting applies (setting none).",
    "No catalog setting applies (setting none); the stage examined was {stage}.",
    "Stage {stage} was examined and setting none was recorded because no catalog knob fits.",
    "The footprint sat at {stage} with setting none, since no catalog knob applies.",
)
SECOND_LEG = (
    "At {stage} (setting {setting}) the rate went from {b} to {o} percent, a relative change of {c}%.",
    "The second stage, {stage} (setting {setting}), moved from {b} to {o} percent: a relative change of {c}%.",
    "A second footprint at {stage} (setting {setting}) fell from {b} to {o} percent, a relative change of {c}%.",
)
SIGNAL_OPENERS = (
    "Signals for {}: ", "Checklist for {}: ", "Evidence for {}: ", "Supporting {} signals: ",
    "Findings for {}: ", "What fit {}: ",
)
# used instead when a single cause is in play, so its (long) label is not repeated a third time
SOLO_SIGNAL_OPENERS = ("Signals that held: ", "Checklist hits: ", "The supporting signals were these: ", "What the checklist found: ")
FLAT_KPI = ("The headline search KPI itself did not move.", "The search KPI stayed flat.", "Search KPI was unaffected.")
TRIGGER_PREFIXES = ("onset followed:", "the trigger was:", "initial observation:", "onset reflected:", "first sign:", "the episode began:")
SECOND_TRIGGER_PREFIXES = ("a second trigger overlapped:", "in the same window:", "also around onset:")
DETECT_LINES = (  # {stage}, {minutes}
    "monitoring flagged the {stage} decline after {minutes} minutes.",
    "the detector saw the {stage} decline after {minutes} minutes.",
    "detection took {minutes} minutes from onset.",
    "the alert fired {minutes} minutes after onset.",
    "the drop was caught {minutes} minutes in.",
)
COMPARE_LINES = (
    "analysts compared the affected slice with its baseline and with the unaffected population.",
    "the team checked the cohort against baseline and against unaffected traffic.",
    "the slice was inspected against historical rates and the rest of the shop.",
    "the affected cohort was set beside its own history and the unaffected shoppers.",
    "the cohort was compared with its own past and with shoppers outside the slice.",
    "investigators lined the slice up against baseline rates and unaffected traffic.",
)
OUTCOME_LINES = {
    "single": (
        "the cause was confirmed from independent signals rather than from timing alone.",
        "separate signals agreed on the cause, so timing alone was not relied on.",
        "the cause held up against independent signals before the case closed.",
        "the cause was checked against several independent signals and held.",
        "investigators leaned on independent signals, not on timing, to settle the cause.",
    ),
    "multi": (
        "each cause was confirmed separately before the case closed.",
        "both causes needed their own supporting signals before the case closed.",
        "the two causes were confirmed one by one rather than as a bundle.",
        "each of the two causes was settled on its own evidence.",
    ),
    "false_lead": (
        "the suspected {decoy} was cleared and the cause was confirmed elsewhere.",
        "the {decoy} turned out harmless; the real cause was found elsewhere.",
        "after clearing the {decoy}, investigators confirmed the cause somewhere else.",
    ),
    "transient": (
        "a re-test showed recovery, so no durable decline was confirmed.",
        "the re-test recovered and no lasting decline was confirmed.",
        "once the re-test recovered, no durable decline remained to explain.",
    ),
    "inconclusive": (
        "the case closed as inconclusive; evidence was requested rather than a cause guessed.",
        "no cause was named; the case closed as inconclusive pending more evidence.",
        "the case stayed inconclusive and more evidence was requested instead of guessing.",
    ),
}
ONSET_LINES = {  # {stage}
    "transient": (
        "a short dip appeared in {stage}.",
        "{stage} dipped for a short while.",
        "a brief decline showed up in {stage}.",
        "{stage} sagged briefly.",
    ),
    "inconclusive": (
        "{stage} dropped and no catalog change cleanly explained it.",
        "{stage} fell with no catalog change that fit the drop.",
        "a decline in {stage} appeared without a clearly matching catalog change.",
        "{stage} declined and nothing in the catalog lined up with it.",
    ),
}
TRANSIENT_EVIDENCE = (
    "A re-test recovered to the baseline range, so no durable decline was confirmed.",
    "The re-test came back inside the baseline range; the dip had recovered and nothing durable remained.",
    "After the dip the rate recovered to its usual range, so no lasting decline was confirmed.",
    "Re-testing showed the rate had recovered, and no durable decline was confirmed.",
)
CLOSINGS = {
    "transient": (
        "Final disposition: no confirmed drop. Corrective action: monitor recovery; do not intervene. "
        "The dip recovered, so there was no durable decline to fix.",
        "This case ended as no confirmed drop. Action taken: monitor recovery; do not intervene. "
        "Nothing durable was left to repair after the recovery.",
        "The recorded outcome was no confirmed drop. Next step: monitor recovery; do not intervene, "
        "because the rate had recovered.",
    ),
    "inconclusive": (
        "Final disposition: inconclusive. Action: request additional evidence; do not execute a catalog action. "
        "Do not force a label while key evidence is missing or conflicting.",
        "This case ended as inconclusive. Next step: request additional evidence; do not execute a catalog action. "
        "A label should wait for the missing or conflicting evidence.",
        "The recorded outcome was inconclusive. Action: request additional evidence; do not execute a catalog action. "
        "Guessing a cause from missing or conflicting evidence would be unsafe.",
    ),
}
RESOLVED_HEADS = (
    "Final disposition: resolved.", "This case ended as resolved.", "The recorded outcome was resolved.",
    "Disposition: resolved.", "The case closed as resolved.",
)
VERIFY = (
    "Confirm recovery on the same slice and stage.", "Check the original stage for recovery.",
    "Compare the recovery window with the original slice.", "Verify recovery within this cohort.",
    "Measure the cohort again after the intervention.", "Use the original funnel stage to verify improvement.",
)
SUMMARY_CLAUSES = {  # {a}/{b} cause labels, {decoy} suspected-first change
    "single": ("{a} was the confirmed cause", "the confirmed cause was {a}", "investigators confirmed {a}"),
    "multi": ("{a} and {b} were both confirmed", "both {a} and {b} were confirmed causes", "the causes were {a} and {b}"),
    "false_lead": (
        "an earlier suspect, a {decoy}, was a false lead and {a} was the confirmed cause",
        "a suspected {decoy} proved to be a false lead; {a} was the confirmed cause",
    ),
    "transient": (
        "the dip recovered and no durable decline was confirmed",
        "it recovered and no durable decline was confirmed",
        "the decline did not last and no durable drop was confirmed",
    ),
    "inconclusive": (
        "no catalog cause could be confirmed",
        "investigators could not confirm a catalog cause",
        "none of the catalog causes could be confirmed",
    ),
}
OPENERS = ("An earlier", "A prior", "One archived", "A historical", "An archived")
EPISODE_VERBS = ("episode affected", "episode touched", "case covered", "case involved")

# Remediation wording (rule G17). No digits: check.py counts them as metric numbers. Variants keep records from sharing
# long word sequences; each variant of a group must carry the same facts.
REMEDIATION_VERIFY = (  # {stages}: the funnel stage being re-tested
    "Verify by re-testing {stages} until the drop is no longer significant, and check that the other stages held.",
    "Re-test {stages} after the change until the drop is no longer significant; confirm no other stage got worse.",
    "To verify, re-test {stages} until the drop is no longer significant and watch the other stages.",
    "Afterwards re-test {stages} until the drop is no longer significant, and make sure nothing else slipped.",
    "Confirm the fix by re-testing {stages} until the drop is no longer significant; the other stages should hold.",
)
REMEDIATION_TAIL = (  # {recovery} {undo} {risk}: facts from the action catalog
    "Recovery: {recovery}. Undo: {undo}. Risk: {risk}.",
    "Undo: {undo}. Risk: {risk}. Recovery: {recovery}.",
    "Risk: {risk}. Recovery: {recovery}. Undo: {undo}.",
    "Undo: {undo}. Recovery: {recovery}. Risk: {risk}.",
    "Recovery: {recovery}. Risk: {risk}. Undo: {undo}.",
    "Risk: {risk}. Undo: {undo}. Recovery: {recovery}.",
)
RECOVERY_TIMED = ("expected {claim} {minutes} minutes", "anticipated {claim} {minutes} minutes")
RECOVERY_UNTIMED = (
    "no time is cataloged, so judge it from the re-test",
    "the catalog gives no time, so rely on the re-test",
    "none is cataloged; the re-test decides",
)
REMEDIATION_NO_ACTION = (
    "Nothing in the shop was changed, so verify the audience shift in the campaign data. Recovery: not applicable.",
    "No shop change was made, so confirm the audience shift in the campaign data. Recovery: not applicable.",
)
REMEDIATION_CLOSING = {  # kind -> (verify variants, recovery variants); the two parts are chosen independently
    "transient": (
        (
            "Verify by re-testing the stage once more.",
            "Re-test the stage one more time.",
            "A final re-test of the stage confirms it.",
            "Run one last re-test on the stage.",
        ),
        (
            "Recovery: it recovered without action, so no recovery time applies.",
            "Recovery: the dip cleared on its own, so there is no recovery time to give.",
            "Recovery: no action was taken, so no recovery time applies.",
        ),
    ),
    "inconclusive": (
        (
            "Nothing was changed, so there is nothing to re-test yet; repeat the checklist once the missing signals arrive.",
            "No action was taken, so there is nothing to re-test; run the checklist again when the missing signals come in.",
            "Since nothing was changed there is nothing to re-test; revisit the checklist after the missing signals arrive.",
            "With no change made there is nothing to re-test; go back to the checklist when the missing signals arrive.",
        ),
        ("Recovery: not applicable.", "Recovery: not applicable here."),
    ),
}
