# Agent v2: dev tuning report (26 Nov 2026)

Status: dev only, synthetic, 20 incidents, one run per setting. Pre-registration: `docs/review/AGENT_V2_PROTOCOL.md` section 3 (at most 3 iterations; the untuned v2 is frozen if no iteration beats it).
Source of the numbers: the printed `metrics.json` and `scored.jsonl` of `data/eval/runs_v2/dev/agent-v2` (run on the team's machine); no per-item held-out or fresh-set data was read.

| Run | Pass rate | Outcome acc. | Top-1 single | Top-3 two-cause | Abstention P / R | High-conf. wrong | Tool calls | Tokens | Failed items |
|---|---|---|---|---|---|---|---|---|---|
| v1 (`dev-final-v1`, for reference) | 0.80 | 0.80 | 0.86 (12 of 14) | 3 of 3 | 0.33 / 0.33 | 0.05 | 9.1 | about 7,000 | GD-03, 04, 19, 20 |
| **v2 untuned** | **0.75** | 0.80 | 0.86 | 2 of 3 | 0.33 / 0.33 | 0.10 | 13.3 | 8,557 | GD-03, 04, **17**, 19, 20 |

The text step ran on 13 of 20 items (`findings_multi`) and 9 of 20 outputs cite an artifact; the text-supported family passes 1.0.

**Iterations run: 0. The untuned v2 is frozen** (config hash `1be8dda65af4cb05473a4cf4d9ca371526698a5668bd7c961a545098243035a6`; no iteration beat it, because none was run, to finish before the deadline; this is allowed by the protocol).

**The one regression, GD-17** (delivery fee plus price promotion): v1 ranked both causes (price promotion Medium); v2 ranked only the delivery fee. The two runs make the same first ten tool calls; v2 then also calls `checkout_diagnostics` (probably after the critic suspected payment failure) and three text searches, and the text gates closed for latency, payment failure and traffic mix, not for price promotion. The simulator writes no promo-code errors for a price-promotion fault (`docs/report` notes the same for the rule-based baseline's one scripted miss), so the extra check reads "no promo errors" and the code lowers price promotion. This is the reading from the traces; it was not tested by removing the call. Reported as a finding: **more evidence can lower a true cause when the simulator writes no signature for it**.
