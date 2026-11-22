"""Wording for the scripted incident records: what happened, why it moved the stage, and what the evidence showed, per cause.

Each cause has several paraphrases of every element. They mean the same thing; they exist so records of one cause do not share
long phrases (the corpus checker caps five-word overlap between records). The text carries no digits: numbers come from the card's
facts. A cause that leaves no change in the log says so in its trigger, and the audit (`rca.corpus.audit`, rule A10) checks that.
"""

# cause -> (triggers, reasons, finding clause A, finding clause B). Clause B starts with a conjunction so "A, B" is one sentence.
STORIES: dict[str, tuple[tuple[str, ...], tuple[str, ...], tuple[str, ...], tuple[str, ...]]] = {
    "ranking": (
        (
            "a ranker setting was changed and the change was logged",
            "the search team shipped a ranker configuration change, which the change log records",
            "a new ranker version went live and the log shows the setting change",
            "a relevance weight was adjusted in a ranker release that was logged",
            "a ranker configuration change was published and logged",
            "a tweak to the ranking configuration went live and the change log shows it",
        ),
        (
            "a relevance setting shipped without a canary, so shoppers saw less useful results",
            "the new weights ordered results worse, so fewer shoppers found something worth clicking",
            "the changed setting pushed weaker matches up the page, which cut clicks",
            "the ranker change lowered result quality for shoppers",
            "worse ordering of results meant shoppers clicked less",
            "results were reordered in a way that buried the best matches, so shoppers clicked less",
        ),
        (
            "Click share fell while add-to-cart per click held",
            "Fewer sessions clicked a result, yet those that clicked added to the cart at the usual rate",
            "The drop sat at the click step and cart behaviour after a click was unchanged",
            "Clicks fell and the later stages held steady",
            "Fewer shoppers clicked through from the results page and the later stages looked normal",
        ),
        (
            "and replaying the top queries on the new ranker settings gave lower result quality",
            "and a replay of the top queries with the new settings scored lower on result quality",
            "and re-ranking the most frequent queries under the changed settings lowered result quality",
            "and the configuration comparison showed a material change in the setting",
            "and replaying frequent queries under the new settings returned weaker results",
        ),
    ),
    "inventory": (
        (
            "an inventory feed run failed and stale availability flags were served",
            "a feed sync did not complete and old stock flags stayed live",
            "the scheduled feed update broke and left stale availability data behind",
            "a stock feed failure marked items unavailable",
            "the inventory sync failed and many items showed as unavailable",
        ),
        (
            "a feed failure marked many items unavailable, so shoppers could not add what they found",
            "items looked out of stock in the affected categories, so shoppers could not buy what they clicked",
            "stale availability flags blocked add-to-cart for items that were actually available",
            "unavailable items filled the results, which cut carts",
            "the feed problem hid stock, so clicks no longer turned into carts",
        ),
        (
            "The unavailable share rose in the affected categories",
            "More items than usual were marked unavailable in the affected categories",
            "Availability data showed a jump in unavailable items",
            "The affected categories showed a sharp rise in unavailable items",
        ),
        (
            "and many of the usual top items were unavailable, while click share held and add-to-cart per click fell",
            "while click share held and add-to-cart per click fell",
            "with top clicked items unavailable, so carts fell while clicks held",
            "so add-to-cart per click dropped even though click share held",
        ),
    ),
    "price_promo": (
        (
            "a price list or promotion schedule change was logged",
            "a price push raised list prices and was logged",
            "a promotion ended on schedule and the log shows the price change",
            "the pricing team published a new price list, recorded in the change log",
            "a promotion calendar change took effect and was logged",
        ),
        (
            "prices rose or a promotion ended, so fewer shoppers added to the cart",
            "higher effective prices made shoppers hesitate before adding to the cart",
            "the lost promotion made items cost more, which cut carts",
            "price increases put shoppers off adding items",
            "the new prices reduced the share of clicks that became carts",
        ),
        (
            "The price index rose or promotion coverage fell in the affected categories",
            "Prices were higher or fewer items were promoted in the affected categories",
            "Price data showed a rise in the affected categories",
            "Promotion coverage shrank and prices rose in the affected categories",
        ),
        (
            "and add-to-cart per click fell while click share held",
            "while click share held and add-to-cart per click dropped",
            "so carts per click fell and clicks did not",
            "with add-to-cart per click down and click share unchanged",
        ),
    ),
    "price_promo_code": (
        (
            "a promo code reached its end date and began failing at checkout; no change was logged",
            "the end date of a promo code passed and the code started to error, with nothing in the log",
            "an expired promo code began returning errors at checkout and no log entry exists",
            "a promo code lapsed and checkout rejected it; no change record exists",
            "the code's end date arrived quietly and checkout errors followed, with no logged change",
        ),
        (
            "an expired promo code failed at checkout, so shoppers who relied on it left",
            "shoppers with the expired code hit an error and abandoned",
            "the code error at checkout drove away shoppers who counted on the discount",
            "checkout rejected the expired code and those shoppers left",
            "the lapsed discount code blocked orders from shoppers who used it",
        ),
        (
            "Promo-code errors rose at checkout",
            "Checkout logged more promo-code errors than usual",
            "The error rate for promo codes jumped at checkout",
            "Promo-code failures climbed at checkout",
        ),
        (
            "and checkout completion fell while the earlier stages held",
            "while checkout completion dropped and the earlier stages were steady",
            "so completion fell and the earlier stages held",
            "with completion down and clicks and carts unchanged",
        ),
    ),
    "latency": (
        (
            "a search deployment was logged and every request became slower",
            "a search service release was deployed and request times rose",
            "the logged search deployment was followed by slower responses",
            "a deploy of the search service went out and responses slowed",
            "a search-service deployment landed and latency began to climb",
        ),
        (
            "a search deployment made every request slower, so impatient shoppers left before results appeared",
            "slower responses made shoppers leave before results loaded",
            "the deployment added delay to every search, so some shoppers gave up",
            "longer waits for results cost clicks",
            "request times rose and impatient shoppers abandoned the page",
        ),
        (
            "Response-time percentiles and timeouts rose across all segments",
            "Latency percentiles and the timeout rate climbed in every segment",
            "Slow responses and timeouts increased across all devices and categories",
            "The timeout rate and the slow tail of response times rose everywhere",
        ),
        (
            "so the fall was broad rather than confined to one segment",
            "which shows a broad fall, not one confined to a segment",
            "and the drop was spread across segments",
            "so the decline was shop-wide rather than local",
        ),
    ),
    "delivery_fee": (
        (
            "a shipping policy change raised the free-delivery threshold or the fee and was logged",
            "the delivery policy was updated with a higher fee or threshold, and the log records it",
            "a logged shipping change made delivery costlier for smaller carts",
            "the free-delivery threshold or fee was raised in a logged policy change",
            "a policy change increased delivery charges and was logged",
        ),
        (
            "a shipping policy change raised the cost shown before checkout, so fewer carts started checkout",
            "higher delivery charges surprised shoppers, so fewer began checkout",
            "the new delivery cost put shoppers off starting checkout",
            "shoppers saw a bigger fee and held back from checkout",
            "the costlier delivery reduced the share of carts that reached checkout",
        ),
        (
            "Checkout start fell while click share and add-to-cart per click held",
            "The drop appeared at checkout start and the earlier stages were unchanged",
            "Fewer carts started checkout, and clicks and carts per click held",
            "Checkout start declined while the earlier funnel stages held",
        ),
        (
            "and the fee shown at checkout was higher",
            "and the delivery fee on the checkout page had risen",
            "with a higher delivery fee on display",
            "and the fee at checkout was visibly larger",
        ),
    ),
    "payment_failure": (
        (
            "the primary payment route began rejecting attempts; no change was logged",
            "payment attempts on the primary route started to fail and no change appears in the log",
            "the main payment provider began declining attempts with no logged change",
            "failures began on the primary payment route and nothing was recorded in the change log",
            "the primary route started rejecting payments, with no release or setting change behind it",
        ),
        (
            "the primary payment route rejected attempts while the backup route stayed healthy",
            "payments failed on the primary route even though the backup route worked",
            "a share of payment attempts failed at the primary provider, which cost orders",
            "the primary route declined attempts, so shoppers could not finish paying",
            "failed attempts on the primary route cut completed orders",
        ),
        (
            "Checkout completion fell while the earlier stages held",
            "The drop sat at checkout completion and clicks, carts and checkout starts were steady",
            "Fewer checkouts completed, and the earlier stages were unchanged",
            "Completion declined with the earlier funnel stages unaffected",
        ),
        (
            "and failures were concentrated on the primary route while the backup route stayed healthy",
            "with failures clustered on the primary route and the backup route normal",
            "and the primary route showed the failures while the backup route did not",
            "and route-level failure rates were high on the primary route but normal on the backup",
        ),
    ),
    "traffic_mix": (
        (
            "a campaign was logged and shifted the audience toward tail queries and Android sessions",
            "a marketing campaign launched, the log shows it, and more tail-query and Android sessions arrived",
            "a logged campaign brought a different audience, heavier on tail queries and Android",
            "the campaign calendar shows a new campaign that attracted more tail and Android shoppers",
            "a campaign began and the mix of shoppers shifted toward tail queries and Android",
            "marketing launched a campaign, the log records it, and the audience tilted toward tail queries and Android",
        ),
        (
            "a campaign changed who was shopping while each segment converted as before",
            "the audience changed, but each segment still converted at its usual rate",
            "a different mix of shoppers lowered the overall rate without any break inside a segment",
            "the new mix of shoppers converted less on average, though no segment got worse",
            "who was shopping shifted, not how well each group converted",
            "the shopper mix moved while each group kept its own conversion rate",
        ),
        (
            "The mix effect carried most of the change",
            "Most of the change came from the mix of shoppers",
            "The mix-versus-rate split put most of the change on mix",
            "Mix explained the larger part of the change",
            "The split between mix and rate attributed the bulk of the change to who was shopping",
        ),
        (
            "while segment rates stayed flat and the campaign was logged",
            "and each segment's own rate was flat, with the campaign in the log",
            "with segment rates unchanged and a campaign on record",
            "while no segment's rate moved and the campaign was logged",
            "and every segment held its own rate while a campaign appeared in the log",
        ),
    ),
}

STAGE_NAME = {
    "click_share": "Click share",
    "cart_per_click": "Add-to-cart per click",
    "checkout_start": "Checkout start",
    "checkout_completion": "Checkout completion",
    "observed_rate": "The search-to-cart rate",
}
VERBS = ("fell", "dropped", "declined", "slid")
WHOLE_SHOP = ("across the whole shop", "shop-wide", "for shoppers everywhere", "across every segment")
UNKNOWN_TEXT = {
    "outside_catalog": (
        "the fall is confined to one app or browser, which no catalog cause can do",
        "it affects a single app or browser, and no catalog cause acts on one client alone",
        "only one client was hit, so the failure sits outside the catalog",
        "a single app or browser was hit and no catalog cause acts on one client alone",
        "the problem sits in one client, which is outside what the catalog covers",
    ),
    "evidence_missing": (
        "key evidence was missing, so no catalog cause could be confirmed",
        "the telemetry needed to confirm a cause was absent",
        "without the missing signals no catalog cause could be supported",
        "the data needed to confirm any cause was not available",
        "essential telemetry was missing, so nothing in the catalog could be confirmed",
    ),
    "evidence_conflicting": (
        "the evidence conflicted, so no catalog cause could be confirmed",
        "signals pointed in different directions and none could be confirmed",
        "contradictory signals left every catalog cause unconfirmed",
        "signals disagreed with each other, so no catalog cause could be confirmed",
        "the measurements pulled in opposite directions and settled nothing",
    ),
}
HINTS = (
    "A past case is a hint, never evidence about a current alert.",
    "Treat this earlier case as a hint only; current telemetry decides.",
    "This archived case gives context, not proof about today's alert.",
    "Use it as a pointer; the present data must make the case.",
    "It is a similar past case, not a finding about the current alert.",
    "Past cases suggest where to look; they prove nothing now.",
    "Earlier incidents only suggest where to start looking.",
    "Do not carry the result of this old case over to a new alert.",
    "It informs the search for a cause without settling it.",
)
CLOSINGS = (
    "Investigators compared the slice with the unaffected population before assigning a cause.",
    "A coincident change alone was not enough; timing and stage-specific comparisons were needed.",
    "The label of a past case never replaces checking current telemetry and the change log.",
    "Each claim was tied to a measured comparison rather than to timing alone.",
    "The team separated what the data showed from what the timing suggested.",
    "Evidence for and against each suspect was weighed before the cause was named.",
    "Checks on the slice and on the funnel stage were both needed to separate the causes.",
    "The conclusion rests on the stage that moved and on what the logs recorded.",
    "Nothing was accepted on timing alone; each step was compared with the baseline.",
)
ALERTS = (
    "the alert fired about {d} minutes after onset",
    "the detector alerted {d} minutes after onset",
    "monitoring flagged the drop roughly {d} minutes in",
    "an alert followed about {d} minutes after the start",
    "{d} minutes after onset the monitors raised an alert",
    "the monitors raised the alert about {d} minutes after the fall began",
    "detection came {d} minutes after onset",
)
COMPARES = (
    "investigators compared the affected slice with the baseline at {stage}",
    "the team checked {stage} for the slice against its baseline",
    "analysts inspected the funnel and found the fall at {stage}",
    "the slice was compared with the baseline and the movement was at {stage}",
    "the stage comparison located the change at {stage}",
    "the baseline for the slice was set against the new figures at {stage}",
    "a before-and-after comparison of {stage} confirmed where the funnel broke",
)
ONSETS = ("onset: ", "trigger: ", "the fall began after this: ", "first event: ")
DECOYS = (
    "{label} was suspected first because of nearby timing",
    "Timing pointed at {label} first, but the stage evidence did not",
    "{label} looked likely at first because a related event was nearby",
    "An early suspect was {label}, chosen on timing alone",
    "Another early candidate was {label}, but it did not fit the stage that moved",
    "{label} came up first in discussion because of when things changed",
)
SETTINGS = (
    "The setting under inspection is {s}.",
    "The setting examined was {s}.",
    "Investigators looked at the setting {s}.",
    "The relevant setting is {s}.",
    "The configuration value reviewed was {s}.",
    "Attention went to the setting {s}.",
)
RESOLUTIONS = (
    "Root cause confirmed: {c}. The corrective action{n} {a}. Check the original stage for recovery in the same slice "
    "before closing.",
    "Confirmed cause: {c}. The corrective action{n} {a}; confirm recovery at the original stage and slice.",
    "{c} was the confirmed cause. The corrective action{n} {a}. Verify recovery on the same slice before closing the case.",
    "The root cause was confirmed as {c}. The corrective action{n} {a}. Re-measure the same stage and slice afterwards.",
)
INCONCLUSIVE_RESOLUTIONS = (
    "The recorded outcome was {o}. The corrective action was {a}. Without confirming telemetry, keep the inconclusive label.",
    "The case ended as {o}. The corrective action was {a}. Do not invent a diagnosis from missing signals.",
    "Final disposition: {o}. The corrective action was {a}. A label should wait for measurements that support it.",
)
FALSE_LEAD = (
    "The suspected change was a false lead; the stage signature pointed elsewhere.",
    "The early suspect proved a false lead, because the stage that fell was a different one.",
    "That first suspicion was a false lead: the footprint matched another cause.",
    "The first suspect turned out to be a false lead; another cause matched the stage that fell.",
)

TRANSIENT_SUMMARY = (
    "{stage} dipped {c}% ({b} to {o}) {scope} for about {dip} minutes and recovered before the re-test. "
    "No durable drop was confirmed. {hint}",
    "For about {dip} minutes {stage_l} slipped {c}% ({b} to {o}) {scope}, then recovered by itself before the re-test, "
    "so no durable drop was confirmed. {hint}",
    "A short dip took {stage_l} down {c}% ({b} to {o}) {scope}; it lasted about {dip} minutes and had recovered by "
    "the re-test. Nothing durable was confirmed. {hint}",
    "{stage} briefly fell {c}% ({b} to {o}) {scope}. The dip lasted about {dip} minutes and recovered before the "
    "re-test, so the drop "
    "was not confirmed. {hint}",
)
TRANSIENT_ONSET = (
    "a brief slowdown began with no deploy and no logged change",
    "the dip started suddenly and no release or change was recorded",
    "a short slowdown appeared with nothing in the log to explain it",
    "a momentary slowdown began and no change was logged",
    "a fleeting slowdown started with no release and nothing logged",
    "a slowdown flared briefly and left no entry in the change log",
)
TRANSIENT_CLOSE = (
    "the re-test showed recovery, so the case closed with no confirmed drop",
    "the metric recovered before the re-test and the case closed without a confirmed drop",
    "by the re-test the rate was back to normal, so no drop was confirmed",
    "recovery was visible at the re-test, so the alert was closed as transient",
    "the rate had normalised at the re-test, so the alert did not become an incident",
    "the dip cleared by itself and the re-test confirmed recovery",
)
TRANSIENT_EVIDENCE = (
    "The metric returned to its baseline range on its own, which a lasting cause would not do.",
    "Neither the change log nor the shop logs held an entry that explained the dip.",
    "A fault that clears by itself leaves no durable footprint to attribute.",
    "The shape was a short dip and a full recovery, not a sustained decline.",
    "Before and after the dip the rate sat inside its normal range.",
    "No signal in the funnel stayed abnormal once the slowdown ended.",
)
INCONCLUSIVE_SUMMARY = (
    "{fall}. No catalog cause fits: {reason}. The outcome was inconclusive. {hint}",
    "{fall}. The outcome was inconclusive because {reason}. {hint}",
    "{fall}. No supported cause emerged: {reason}, so the case stayed inconclusive. {hint}",
    "{fall}. Inconclusive: {reason}. {hint}",
)
INCONCLUSIVE_ONSET = (
    "the fall began and no logged change explained it",
    "the drop started and the change log held nothing that matched",
    "a decline began with no aligned change on record",
    "the rate fell and no logged event lined up with it",
    "a decline started that no recorded change could account for",
    "the metric slid with no logged event that matched in time or stage",
)
INCONCLUSIVE_CLOSE = (
    "no catalog cause could be supported, so the case closed as inconclusive",
    "with no supported cause the case was closed as inconclusive",
    "the team could not confirm a catalog cause and closed the case as inconclusive",
    "the evidence did not support any catalog cause, so the case stayed open as inconclusive",
    "no cause cleared the bar for confirmation and the case was closed as inconclusive",
)
INCONCLUSIVE_EVIDENCE = (
    "Each catalog cause was checked and none had both a matching stage and an aligned change.",
    "No single catalog signature matched what the data showed.",
    "The team looked for a supported mechanism and found none that the evidence could carry.",
    "Forcing a label here would have gone beyond what the measurements supported.",
    "Every catalog explanation lacked either the right stage or an aligned change.",
    "The pattern fitted none of the catalog signatures well enough to name one.",
)
