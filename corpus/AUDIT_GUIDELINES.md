# Scripted-incident audit guidelines (v1)

Scope: `records/scripted/inc-*.md` (450 synthetic records). Purpose: catch **semantic** hallucinations.
`rca.corpus.check` already covers structure (front matter, headings, token budget, number matching); this file does not repeat it.

## Ground rules

1. **The spec is the only source of truth.** Every claim is checked against `spec/causes.toml`, `actions.toml`, `shop.toml`, `documents.toml`. If a record and the spec disagree, the record is wrong.
2. **Front matter is the contract; prose must follow it.** Order of authority: spec > front matter (`causes`, `kind`, `outcome`, `facts`) > body.
3. **No new facts.** Body may state only what the front matter or the spec supports. No invented systems, teams, tools, ids, numbers, or telemetry.
4. **Silence beats invention.** If a sentence cannot be tied to the spec or the card, delete it. Don't rewrite it into something plausible.

Tags: `[M]` mechanical (script it), `[J]` needs a judge (LLM or human). Severity: **B** = blocker (fix before use), **m** = minor.
Counts are violations found in the current corpus by a quick scan (of 450).

## A. Facts must match the world (spec-derived)

| ID | Rule | Source | Sev | Now |
|----|------|--------|-----|-----|
| G1 `[M]` | `stage` is one of `click_share`, `cart_per_click`, `checkout_start`, `checkout_completion`, and it is a home stage of the **lead cause**. `traffic_mix` has no home stage (no break in the shop) and `inconclusive`/`transient` have no cause, so none of them may use a made-up stage like `observed_rate` or `mix_share`. Use `overall_kpi` for these. | `causes.home_stages`; `add_to_cart` = `cart_per_click` | B | 90 `observed_rate`, plus every `mix_share` record |
| G2 `[M]` | `setting` is a knob of a cause listed in `causes`. For no-cause records it is `none` (not `unknown`). A `promo_code_*` knob forces stage `checkout_completion`; `price_multiplier` / `promotion_coverage_multiplier` force `cart_per_click`. A traffic-mix knob fixes the slice: `android_share` needs device `android`, `tail_share` needs query type `tail` (a campaign that pulled in Android sessions cannot show on an iOS slice). | `causes.knobs` | B | 23 + traffic_mix slice |
| G3 `[M]` | Rates are for the **named stage** and on its real scale: `click_share` ~65%, `cart_per_click` ~14%, overall KPI ~9.1%, `checkout_start` ~55%, `checkout_completion` ~88% (baseline within +/-15% of spec). `change_percent = round((baseline-observed)/baseline*100)`, observed < baseline. | `shop.scale` | B | 107 |
| G4 `[M]` | For `delivery_fee` and `payment_failure` the overall KPI does **not** move. Never quote their drop as the KPI; quote the stage rate (G3). | `causes.reachable_kpi_drop` | B | 107 |
| G5 `[M]` | `change_percent` is inside the cause's reachable drop: ranking 10-60, latency 10-55, payment_failure 10-60, inventory / price_promo / delivery_fee 10-40, traffic_mix <=27. Multi: <= the largest cap among its causes. | `causes.reachable_kpi_drop` | B | 25 single + 11 multi |
| G6 `[M]` | `severity` follows magnitude (>=35 critical, >=20 major, else minor). A `transient` ("no confirmed drop") must come out `minor`, so its magnitude is capped at 19. An `inconclusive` record is a real, unexplained drop, so it keeps the severity its magnitude implies. *(Amended after the first draft of this file, which wrongly forced inconclusive to minor.)* | design choice, flag for owner | B | 19 |

## B. Cause must match the story

| ID | Rule | Sev |
|----|------|-----|
| G7 `[J]` | **Mechanism match.** The timeline's trigger describes the mechanism of each cause in `causes` (per `causes.mechanism`), and no cause outside `causes` is presented as the cause. Ranking is a ranker config change, latency a search-service deploy, inventory a failed feed sync, price_promo a price/promo/promo-code change, delivery_fee a shipping-policy change, payment_failure a primary-route failure with a working backup, traffic_mix a campaign audience shift. | B |
| G8 `[J]` | **Evidence uses the right signals.** Evidence cites checklist signals by id and tool (`causes.signals`), described in the spec's wording without digits: at least two for a single-cause record, at least one per cause for a pair (length budget). A signal may not be cited for a cause the record does not name, and `transient` / `inconclusive` records cite none. | B |
| G9 `[M+J]` | **Multi-cause completeness.** Each cause in `causes` gets its own trigger, its own signal, and its own action, in the same order as `causes`. If two causes share a home stage, the text must say the split is "not determined" (as the spec does). A second cause that only shows up in one padding sentence fails. | B (38 of 60) |
| G10 `[J]` | **Ruled-out must be rule-out-able.** The alternative hypothesis is a catalog cause that is **not** in `causes`. The stated reason must be a real contradiction from that cause's own signals (`causes.contradicts`), not "its expected stage was absent". If the alternative shares the observed home stage (e.g. ranking vs latency on `click_share`), stage alone cannot exclude it; the reason must name the discriminating signal (e.g. latency percentiles). | m |

## C. Outcome, kind, and resolution must agree

| ID | Rule | Sev |
|----|------|-----|
| G11 `[M]` | **Corrective action = catalog action of each cause**: ranking `ranker_config_rollback`, latency `service_deploy_rollback`, inventory `inventory_feed_resync`, price_promo `price_promo_restore`, delivery_fee `delivery_threshold_restore`, payment_failure `payment_route_switch`. `traffic_mix` gets a note and no rollback. `transient`: monitor, no action. `inconclusive`: request evidence, no action. | B |
| G12 `[J]` | **Kind semantics.** `single`: one cause confirmed. `false_lead`: names the harmless suspected change **and** states the true cause was confirmed (not merely "considered"). `transient`: the dip recovered by itself and no durable decline was confirmed. `inconclusive`: says which of "outside the catalog" or "evidence missing/conflicting", asserts no cause, executes no action. | B (20 false_lead, 30 transient) |
| G13 `[J]` | **No self-contradiction.** A `resolved` record must not say the case "remains unresolved/uncertain" or "closed with evidence gaps"; a `transient` must not talk about an inconclusive label; Summary, Timeline, Evidence, Resolution tell one story. | B (229) |
| G17 `[M]` | **Remediation is verifiable and honest.** Every `Resolution` says how to verify (re-test the stage until the drop is no longer significant, and check the other stages) and carries a `Recovery:` statement. A single-cause action record also carries the action's `Undo:` and `Risk:` from `actions.toml`. A recovery time appears **only** where the catalog gives one (`expected_effect` says "within N buckets": ranking and latency, N x `bucket_minutes`, written in words); every other action says no time is cataloged. Transient and inconclusive records state that no recovery time applies. Retrieved remediation never carries live parameter values. | B |

## D. Prose hygiene

| ID | Rule | Sev |
|----|------|-----|
| G14 `[M]` | No template debris: `unknown was not established`, `X was considered` for a confirmed cause, raw knob/stage ids read as English (`at observed rate`), dangling or truncated sentences, placeholders. | B (90) |
| G15 `[M]` | Body matches metadata: category, device, query type in Summary; every Timeline date equals `date`; `change_ids` present; the title names the real stage, not a placeholder. | m |
| G16 `[J]` | Scope honesty: the record stays labelled as a synthetic past case, never claims it is evidence for a current alert, and carries no scoring change ids (RC-9000+). | B |

## Audit procedure (per document)

1. Run `[M]` rules G1-G6, G11, G14, G15, G17 as a script; they need no model.
2. Run `[J]` rules G7-G10, G12, G13, G16 with a judge that gets **only**: the record, the cause entries it names from `causes.toml`, and the relevant action. Output strictly: `{rule, pass|fail, quote, reason}`. A fail with no verbatim quote is discarded.
3. Verdict: `PASS` (no B failures), `FIX` (fixable from the card + spec), or `ESCALATE` (the card itself is incoherent, e.g. G5/G6 need a regenerated magnitude).
4. Fix in this order: front-matter facts (G1-G6) -> action (G11) -> prose (everything else). Re-run all rules after each fix; a fix must not break the 250-500 token limit or the number-matching rule in `check.py`.
5. Log findings with `python -m rca.corpus --audit --audit-log corpus/audit/<name>.json` (per-record rule, severity, message). Never mark a doc human-reviewed from this audit (see `REVIEW.md`).

## Where to fix: root cause first

`check.py` re-derives every card from `facts.py` (seed 61026) and rejects any record whose facts differ ("scripted scenario differs from seeded card"). `author.py` also refuses to overwrite edited drafts. So:

- G1-G6, G11 and the 'second cause missing' part of G9 come from `facts.py` / `author.py`: fix the generator once, regenerate, and 450 records heal together.
- Only G7, G8, G10, G12, G13 outliers that survive regeneration should be edited by hand, and only together with the matching card change.
- Changing `facts.py` changes the spec hash baseline in `PROVENANCE.md`; re-record it.

## Status of the scripted records

- Automated rules (`[M]` plus keyword proxies for G7-G13) are implemented in `src/rca/corpus/audit.py`; run `uv run python -m rca.corpus --audit`.
- Before: 0/450 records passed (`corpus/audit/before.json`; taken before the slice rule in G2 existed). After the generator fix: 450/450 (`corpus/audit/after.json`).
- The keyword proxies cannot judge prose quality. A person still has to read a sample for the `[J]` rules (see `REVIEW.md`); a passing audit is not a review.
- The prose is rebuilt from `spec/causes.toml` mechanisms and signals by `narrative.py` and `phrasebook.py`. Regenerate with the authoring helper after any spec or phrasebook change, and re-run `--check` and `--audit`.
- After regenerating, rebuild the retrieval index: `uv run rca build-corpus --allow-incomplete` (its version hash covers the corpus files).
