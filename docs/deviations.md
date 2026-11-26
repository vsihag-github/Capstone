Every time the build departs from the plan, add a dated entry with the reason.

## 2026-11-23, Langfuse host variable: `LANGFUSE_BASE_URL`

- The Langfuse dashboard now hands out `LANGFUSE_BASE_URL`; the S4 tracing code read only `LANGFUSE_HOST`, so with a correct `.env` it stayed a silent no-op.
  `rca/obs/tracing.py` now accepts both (`LANGFUSE_BASE_URL` wins; `host_from`, `missing_variables`), with tests. The first live trace
  (23 Nov, US cloud) reached the dashboard with its three spans, server token counts and no secret key or prompt text. The public key appears in
  the stored span metadata as `scope.attributes.public_key`, added by the Langfuse SDK itself; it is an identifier, not a secret.

## 2026-11-23, merge of streams S1-S5: departures the streams reported (none of them owned this file)

**Gold data (S1).**
- Frozen files live in `eval/` and are committed, not in `data/eval/` (a tag must point at a commit that contains them). The held-out truth is therefore
  readable in the repository; sealing is by import boundary (`tests/boundary.py`) and by process: sessions that build prompts must not read
  `eval/truth/` or held-out gold. Follow-up answers and retrieval relevance are split from the items into `eval/truth/`.
- Text-decisive incidents are weak-number incidents (effect near the 10% floor) with three relevant artifacts, because the simulator has no switch for
  "numbers cannot name the cause". The generator's effect knobs are starting guesses; the truth records the measured effect and the cards quote it.
- A first truth run found 3 of 60 held-out incidents outside their reachable range (rule R4); the requested-effect window was narrowed and the latency knob
  recalibrated, then truth was recomputed (the first files were discarded). Counterfactual share spread across the three seeds is up to 0.12, so no share
  target tighter than about 0.10.
- Wording of follow-ups, refusals, queries and planted items is LLM-drafted (Claude), answers are derived by code from truth, and the **human review of
  the cards has not yet happened**. No `eval-frozen-v1` tag exists yet.

**Decision engine (S2).**
- Statistics tools start at the trigger bucket (not onset minus 3 h as in `agent/checklist.py`): the checklist's window dilutes the effect about 5x. The
  agent must use the same windows. A change up to the end of the trigger bucket counts as aligned (the detector's onset runs early, up to 15 minutes).
- Medium confidence is defined as weighted score > 0, no critical signal contradicted, and at least one critical or aligned support (the spec leaves it open).
- 12 of the 13 scripted incidents meet their pass rule with Rule-based baseline; CL-13 finds only delivery_fee (`xfail`, the backfill writes no promo-code errors).
  Attribution: share MAE 0.067 and dominant-cause accuracy 15/16 on a Lab grid (one seed, true cause set given).

**Harness and retrieval (S3).** Extra files beyond the listed set: `harness/{schema,guards}.py`, `rag/{stats,eval_v2,rerank,ablation}.py`,
`tests/harness_fixtures.py`; `tests/unit/test_cli.py` edited minimally. The statistics live in `rca/rag/stats.py` because `rca.rag` may not import
`rca.harness`. **Known mismatches with S1 (open, see TASKS.md G1-G3):** file formats, the root-hash convention, and the runner passing `family` and
`pass_rule` to systems.

**Infrastructure (S4).** The digest budget is 110 tokens for `funnel_compare` (its seven quotable numbers need up to 101) and 80 for all others;
`langfuse` is unpinned (resolves to 5.2.0; 11 packages added, no existing pin moved); the unit suite now takes about 4 minutes.

**Safety and delivery (S5).** A formatter run reflowed about 20 files outside S5's area; each was verified formatting-only against the base. Docker
was not built or run (no daemon in the sandbox); CI has not run on GitHub. A tool query containing SQL-looking text is refused (a false positive is
preferred to a leak). The remediation admin routes use different parameter names from `spec/actions.toml`; the mapping is in `shop_actions.py`.

## 2026-11-23, corpus scaled to 1,000 scripted records

- **Why:** the project owner set 1,000 incident records as a requirement (the programme allows 500-2,000 documents; 1,023 documents result).
- **What changed:** see `docs/review/CORPUS_AUDIT.md` "Scaling to 1,000". The plan's "approved 523 documents" became 1,073 (1,000 + 50 + 23);
  the 50 hand-written records remain out of scope. Retrieval numbers were re-measured; the old ones are retired.
- **Known limit:** low lexical diversity (665 distinct words); consistency is guaranteed, realism is not.

## 2026-11-22, the package index is public PyPI (reverses the step 0 entry about the internal registry)

- **Why:** the step 0 setting made an internal company registry the default index (with `allow-insecure-host`, which switches TLS
  checking off for it) and `uv.lock` recorded that registry's URL for all 47 packages, so `uv sync` failed for anyone outside that
  network (teammates, graders, CI, Docker). The packages themselves are ordinary PyPI releases.
- **What changed:** `[tool.uv]` and `[[tool.uv.index]]` removed from `pyproject.toml`; `uv.lock` regenerated against PyPI. Checked: none
  of the 48 previously pinned versions moved, every previously locked file hash is still present, no internal URL remains, a clean
  `uv sync --locked --group ui` succeeds and `uv lock --check` passes. New optional dependency group `ui` (Streamlit; 19 more packages).
- **Left alone:** git history before this commit still contains the old registry host name. Removing it would mean rewriting shared
  history, so it is a decision for the team, not something to do silently.
- **Not verified:** installing from a network that blocks pypi.org (the lock now pins PyPI file URLs).

## 2026-11-22, the front end is Streamlit (Track B), not HTMX

- **The programme template requires Streamlit or React**; the plan's server-rendered HTMX console does not meet it. The Streamlit app
  (`rca.ui`) is a thin HTTP client; the HTMX pages remain as the read-only backend and a fallback. It is an optional extra
  (`requirements-ui.txt`), so the core install and the lock file are unchanged. `python -m rca.ui` is used instead of a new `rca ui`
  command because the CLI test pins the plan's command list.

## 2026-11-22, scripted incident records regenerated (audit found every record inconsistent)

- **The 450 records were rewritten** because the reasons, numbers and findings contradicted each other and the specification (full table:
  `docs/review/CORPUS_AUDIT.md`). The record count, the 280/60/60/30/20 mix, the seed and the structural checker are unchanged.
- **Record facts changed:** stage-correct baselines (the old ones used one 7.5-11.5% range for every stage); effect size inside each cause's
  reachable range; slices a cause can actually have (shop-wide causes list every category, device and query type); a real ranker setting;
  every cause of a two-cause record has its own stage, numbers, setting and corrective action; the "ruled out" cause never moves the stage
  that fell; a traffic-mix cause is no longer paired with a click- or cart-stage cause (the KPI would have to fall at least as much).
- **Same-stage pairs are not in the corpus** (the specification allows at most two); they belong in the evaluation set.
- **Retrieval numbers were re-measured** (hybrid hit@5 0.74 -> 0.66). The old numbers are retired; see the audit note for why they must not
  be read as a regression.
- **New modules:** `rca.corpus.rules`, `stories`, `overlap`, `audit`; the generator now re-draws a record that the checker's five-word
  overlap rule would reject, so the set passes by construction.

## 2026-11-22, upGrad endpoints (chat and embeddings)

- **Embeddings come from the hosted service when configured, else the pinned local model** (`RCA_EMBEDDER=auto`; the upGrad emails
  provide the hosted endpoint for RAG). The plan builds only the local encoder; tests always use it. The hosted client (`RemoteEncoder`) is verified offline against a mocked server; the live check is
  `tools/smoke_endpoints.py`, because the endpoints sit on a raw IP and a non-443 port that the cloud sandbox cannot reach.
- **The two services need two certificates** (chat `vm04`, embeddings `vm02`), so there are `LLM_CA_CERT` and `EMBEDDINGS_CA_CERT`.
- **Log redaction covers both keys** (`Settings.secret_values`).

## 2026-11-23, token counting and the 512-token embedding guard (found by the first live calls)

- **Prompt tokens are counted with the Qwen3-8B tokenizer, not a characters-per-token guess.** `rca setup-model` now also fetches
  `tokenizer.json` (11 MB, Apache-2.0) from `Qwen/Qwen3-8B` at a pinned revision and checks a pinned SHA-256; `rca/llm/tokens.py` uses it.
  Reason: against the live service the old estimate (3.2 characters per token, `rag.index.estimate_tokens`) was 0.53x the real count on a
  JSON tool-result digest, so a prompt "fitted" to 6,000 estimated tokens could be about 11,000 real ones, over the 8,192-token window.
  With the tokenizer plus a fixed 17-token chat-template overhead the count equalled the server's `prompt_tokens` on every sample.
  Without the file, a deliberate over-count is used. `estimate_tokens` stays for indexing sizes and retrieval packing (prose, where it
  overcounts); nothing there feeds the model window.
- **`RemoteEncoder` cuts a text over 512 tokens (markers included) before sending it,** the same cut the local encoder makes, using the
  pinned BGE tokenizer. The hosted service accepts exactly 512 and refuses 513 with HTTP 422. If the tokenizer file is absent the guard is
  off and the 422 becomes an error that names the limit.

## 2026-11-16, step 6 (pilot; not complete)

- **The team-authored cohort and review are not automated.** The plan requires 50 genuinely hand-written past cases,
  review of all 23 reference docs and at least 45 scripted records. None has arrived or been reviewed. Default
  `rca build-corpus --check` refuses to pass without them; `--allow-incomplete` exists only to build and test a
  clearly labelled pilot. Missing handwritten hit rates are reported as unavailable, never silently substituted.
- **The 450 scripted records are deterministic synthetic drafts rather than 23 separate assistant writing batches.**
  Scenario-card data and the strict schema/duplicate checks guard consistency, but the common generator can still bias
  retrieval; no human style or realism review is claimed. The pilot's hybrid hit@5 on scripted cases (0.74) equals the
  keyword baseline; the hand-written cohort is the meaningful generalization test. Do not present these pilot scores as
  proof of an agentic RAG gain.

## 2026-11-16, step 5 (verified)

- **Timed-out tool calls use isolated read-only SQLite connections per attempt.** Python cannot terminate arbitrary work in a
  thread. The caller interrupts the timed-out query, returns control within the budget, and retries on a separate read-only
  connection; the original worker closes its own handle when it stops. This satisfies the plan's retry rule without concurrent
  attempts racing on the same connection.
- **Checkout adds count-only dimensional observations to the published telemetry** for payment routes, promo-code errors and
  checkout-start fee flags. No session IDs, cart contents or card data are published. Backfilled history predates these fields,
  so route-specific rates and promo-code conclusions require observed coverage and a comparable baseline; otherwise the tool
  explicitly reports only pooled rates and marks dimensions unavailable. The fee share is *checkout starts with an observed fee*,
  not all carts, and expiry is shown only when published in the change log. Never claim full-cart or historical route coverage.
- **Text evidence is keyword-only until step 6.** The step-5 plan explicitly allows this: the embedding model belongs to the
  corpus/retrieval step. Returned data declares its mode; no semantic-retrieval claim is made before the hybrid path exists.

## 2026-11-15, step 0

- **`.gitignore` keeps `models/**` out of git but lets `MANIFEST.json` through.** The plan lists `models/` as ignored and also says to commit the manifest that lives inside it; git cannot re-include a file under an ignored folder, so the pattern is `models/**`, `!models/**/`, `!models/**/MANIFEST.json`.
- **The internal package registry is set in `pyproject.toml`** (`[[tool.uv.index]]` and `allow-insecure-host`), not only passed as flags. The plan says to use the flags every time; putting them in the file makes a plain `uv sync` work from a clean checkout, which the step's done-when list requires. The values are the ones in chapter 2.
- **Library versions are the latest patch releases the registry offered on 2026-11-15**, which are a little newer than the
  versions listed in chapter 2 (for example fastapi 0.163.0 instead of 0.162.5, onnxruntime 1.32.0 instead of 1.31.1,
  playwright 1.65.2 instead of 1.65.1). The plan says to pin what is actually installed; `uv.lock` does that.
- **Four modules sit beside `cli.py`**: `launcher.py`, `setup_model.py`, `preflight.py` and `edge_stubs.py`. The plan's folder layout
  names only `cli.py` at that level; `cli.py` stays a thin dispatcher and each command's logic lives in its own small module.
- **Shared web plumbing is in `core/web.py` with `core/templates/`** (the base template with the footer, and the factory both
  programs use for `/healthz`, the home page and the static files). The plan says only that the shared base template holds the
  footer. The built CSS and vendored scripts stay in `console/static/` as the plan says; the world serves them from there too.
- **App entry modules**: the world is `rca.shop.app:app` and the investigator is `rca.console.app:app` (the plan does not name them).
- **The built-in API docs pages (`/docs`, `/redoc`) are switched off.** They load their scripts from a CDN, and the plan allows no CDN
  at run time. The OpenAPI JSON itself is still served.
- **A pytest marker `owed` and `--import-mode=importlib`.** The marker lets `pytest -m "not owed"` skip the 184 generated stubs that
  fail on purpose; plain `pytest` still runs them. The import mode is needed because `tests/edge/` and `tests/browser/` both use
  `test_ec_a1.py` and so on, as the plan specifies.
- **The browser fixture is per test, not per session.** Playwright's sync API keeps an event loop running while it is open, which
  made every async test that ran after the first browser test fail. A comment in `tests/conftest.py` says so.
- **Ruff line length is 130** (the plan sets none). Generated stubs wrap their comments.
- **`--demo-mode` reaches the programs through an internal `RCA_DEMO_MODE` variable** set by the launcher; the flag is the interface.
- **`rca preflight` at step 0 checks** Python, the data folder, both ports, the embedding model files and the model variables
  (the last is a warning, not a failure). Step 13 extends it.
- **Known harmless warning:** `npm run build:css` prints "Invalid empty selector" for a daisyUI `@scope` rule in its `join`
  component, which the project does not use.

## Step 1 (the shop specification)

- **Eleven spec files, not ten.** The plan's own table lists eleven; its "done when" says ten. Eleven are built.
- **The loader is a package, `rca/core/spec/`, not one module** (`rca.core.spec` still imports as the plan says). One file per area keeps
  every file well under 600 lines. Loading checks structure and types only (a misspelt key is an error); `rca.core.spec.checks`
  checks meaning, so `rca spec-check` can list every problem at once.
- **Document counts follow amendment A1:** 9 runbooks, 7 architecture notes, 7 configuration references (23 in all). Chapter 11's text
  still says 7, about 6 and about 5 in two places; those are stale.
- **The campaign check gives 25.9%, not "about 27%".** With the plan's segment factors, a campaign that moves tail queries from 20% to 55%
  and Android from 27% to 50% (the rest of each mix shrinking in proportion) lowers the KPI by 25.9%. The check allows 24 to 30%.
  CL-03's target stays 27%, so **step 3 may need slightly stronger knobs** (the allowed ranges go up to 70% and 60%). The generator's
  27% ceiling for traffic-mix incidents is the plan's number and is unchanged.
- **Close decoys live with their incident** (`spec/incidents/checklist.toml`), not in `changes.toml`, so each decoy is written once next
  to the incident it belongs to. `spec-check` enforces "at least 90 minutes before the fault". `changes.toml` holds the background
  only (and the ranker versions v32 to v41 stay in `ranker.toml`, shown in the log as `ranker_config`).
- **Claim templates declare their fields.** Each tool lists the `fields` a claim may quote, and `spec-check` fails if a signal's claim
  uses a placeholder its tool does not provide. This is the contract step 5 must meet. Text findings quote `{artifact_kind}`,
  `{minutes_before_onset}` and `{quote}`.
- **Fixed limits are not repeated in `thresholds.toml`.** Text windows, the text-only cap and the gap-suppress share are in
  `rca.core.constants.LIMITS`; the spec holds equal copies where the plan wants them there, and `spec-check` fails if the two differ.
  The text signals (`text.<cause>`) are covered by the `[text]` section instead of one table each.
- **Families:** the plan names S, C, T and O, but the held-out set also holds transients and missing-evidence cases. They count as S
  (single-fault shapes), so the 50 are 28 S, 10 C, 8 T and 4 O (`spec/incidents/generator.toml`).
- **The public-data seed is a committed file, not a download at build time.** ESCI and WANDS were reachable, so `tools/make_seed.py`
  (a developer tool; `pyarrow` is a dev dependency) extracted a small `spec/seed/seed.json` once, with `spec/seed/NOTICE.md` for the
  licences. `rca build-catalog` reads it offline, so it is fast and exact. Result: **17.8% of products and 19.2% of queries are real**
  (the target was about 20%): head queries are short and rarely have enough labelled products, and the product budget is 2,000.
  Each seeded query keeps only a few labelled products; the rest of its candidates are labelled by the plan's rule, with the type and
  attributes inferred from the vocabulary. Seeded products have synthetic prices and popularity (neither data set has them).
- **Real brands are lower-cased and compared as words**, so a real title's brand never equals a made-up one; the labels for such pairs
  come from the type and attribute rule.
- **About 122 text templates** (the plan says about 120), in five voices, in groups: relevant per cause, misleading, outside-catalog,
  decoy, routine, and four planted-instruction ones for the injection tests (exempt from the leakage rule by design).

## Step 2 (the shop)

- **Where the world's state lives.** `rca/shop/world.py` (one class, `World`) holds every table of `world.db` and every way it changes;
  `rca/shop/schema.py` is the schema. The plan lists tables; this is the structure that serves them. Two extra tables: `resync_log`
  (what an inventory re-sync brought back, so `POST /admin/inventory/reapply` can undo it) and `device_factors`/`traffic_state`/
  `promo_codes` (A1's checkout state plus the knobs the shopper simulator reads).
- **The sealed truth is imported by two modules, not three.** The plan lets `rca.simulator.faults`, `rca.shop.operator` and
  `rca.harness.scoring` import `rca.truth`. The knobs (`faults.py`) only change the shop and return what they did; the operator records
  that in the truth. So the allowed importers are the store itself, `shop/operator.py`, `shop/app.py` (which builds the operator) and,
  later, `harness/scoring.py`. This is stricter than the plan. The boundary scanner also fails on a mention of `truth.db` or a call
  to `/operator` inside the investigator's packages (the console's one operator client, `console/operator_client.py`, is exempt).
- **Operator routes follow the plan's shapes** (`GET /operator/preview/{incident}`, `POST /operator/inject` with `{"incident": ...}`),
  plus `GET /operator/incidents`, `POST /operator/reset` and `GET /operator/markers` (404 unless demo mode, since it shows the truth).
  `inject` refuses with `409` while an incident is still in progress: one incident at a time, reset first.
- **Knob names.** The plan's `cart_break` is `device_break` (it breaks the cart or the click step); `price_push` and `promotions_end` are
  separate functions, as are `promo_code_expiry`, `delivery_policy`, `payment_failure` and `latency_degrade` (a slowdown with no
  deploy, which the transient incident uses). `recover` works only for `latency_degrade`; the other faults end by an admin fix.
- **Change types.** Step 2 replaced `release` with `app_release` and `admin_action` in `spec/changes.toml`. A promo code simply
  reaching its end date, and a payment provider failing, write **no** change-log entry (a real shop would not). A "change log is
  empty" quirk hides a fault's own entries but never a decoy's or an admin fix's.
- **A decoy ranker change is real.** The "freshness_weight 0.100 to 0.105" decoy creates a real (harmless) ranker version, backdated, so
  `config_diff` has a genuine pair to compare.
- **The admin API keeps only successes under an idempotency key.** A plan refused as outdated (`409`) can be retried with the same
  key once the state matches; a key reused for a different request is refused (`422`). Promo codes are restored by
  `POST /admin/prices/restore` with `promo_code` and `promo_code_end` (null removes the end date), so the undo can put the old end back.
- **Artifacts reach the investigator at their own time.** Those dated after the injection are held in the truth store's schedule and
  published when due, so the published table never holds a row from the future. Their group, role and cause go to the truth only.
- **The storefront records a search on the server** (when it renders results); clicks and carts come through `POST /shop/event`,
  as the plan says. Events go to memory until step 3. The world's home page shows a "no catalog yet" banner when the catalog is
  missing; the Step 0 browser test now says the world page has no *AI-model* banner (its original meaning).
- **`pythonpath = ["tests"]`** in `pyproject.toml` lets tests share `tests/boundary.py` (the import mode is `importlib`).
- **`ranker_new_version` and `_publish` take an optional timestamp**, only so a decoy can be backdated honestly.
- **A fix to the step 0 launcher, found while running the step 2 demo.** `rca start` handled only Ctrl-C. A `kill` (SIGTERM) ended it at
  once and left both programs running (four such orphans had piled up from earlier test runs). It now turns SIGTERM into the same
  clean stop as Ctrl-C, a test proves it, and the launcher test fixture asks the launcher to stop (SIGTERM) instead of SIGKILL.

## Step 3 (shoppers, telemetry, history): departures so far

- **Per-cell chances are solved exactly, not as one global `p0` times a factor.** The plan's `p_click = p0_click x click_factor x ...`
  would only hit the 65% overall, with each cell's session share bent by the nonlinearity of "at least one of 1 to 5 searches". The
  behaviour module instead solves each of the 45 cells' per-search chance so its *session* click share and cart share equal
  `ShopSpec.cell_rates` exactly (a test checks all 45 to 1e-6). The baseline is the same arithmetic the specification uses, so the
  campaign's drop in the simulation agrees with the specification's own number. `calibration.toml` then holds only what simulation
  has to tune (global scales), not a copy of what can be derived.
- **The baseline quality per query is not stored in `calibration.toml`.** It is deterministic from the specification and the catalog
  and takes 0.14 s to derive (`build_baseline`), so a stored copy could only go stale.
- **Abandonment is derived**, not a free number: `1 - completion / (1 - payment failure)`, about 7.4% of checkouts, so the baseline
  completion share is exactly 88% with the baseline payment route (the specification's 0.07 and 0.05 are per-checkout shares; the
  route's failure chance is per attempt).
- **Later searches in a session keep the first search's type and category**, so a session has one cell. The plan did not say.
- **A checkout step has three routes** (`/shop/checkout`, `/shop/promo`, `/shop/pay`) instead of one, so a promo-code error is
  counted once and a checkout is not counted twice when the shopper retries without the code.
- **One set of shop operations for the storefront and the simulator** (`rca/shop/shopping.py`): the plan describes the storefront as a
  client of the same endpoints; the code goes one step further and shares the operations, so a demo click and a simulated click
  cannot drift apart. Only events tagged `demo-user` go to the storefront's in-memory funnel readout (the crowd would drown the visitor).
- **`rca.core.clock.within(clock, work, seconds)`** is a timeout that follows the injected clock (`asyncio.wait_for` counts real seconds,
  which a fake-clock test would wait for).
- **`price_history` is an hourly snapshot** (price index and promotion share by category, taken beside `availability_hourly`), because
  the price tool of step 5 reads "the hourly average price index" and the shop publishes no such series by itself.
- **`ev_errors` has no producer yet.** None of the 13 incidents makes the shop return server errors, so the column stays 0; the
  recorder's `error()` is there for the day one does.
- **A session that has been idle for 30 minutes is forgotten** (`telemetry.session_idle_minutes`), carts included. A storefront
  visitor who comes back after that starts a new session.
- **`rca kpi` offers seven series** (sessions, kpi, click_share, cart_per_click, timeout_rate, checkout_start_rate,
  checkout_completion_rate). The detector's 14 monitors are step 4; they will be built on these.
- **`RCA_SIMULATOR=0`** starts the shop with no shoppers (tests use it; so can anyone who wants to poke the shop by hand).

- **The backfill is vectorised one clock hour at a time, with its own random streams.** The plan names `simulate_range` and a seeded
  vectorised run; the engine (`rca/simulator/backfill.py`) takes `Segment`s (stretches in which the shop does not change) and draws
  each hour from a stream made from the seed and the hour. So the same seed gives identical tables, and splitting a run at an hour
  boundary changes nothing (both are tested). It cannot reproduce the live path draw for draw (different streams), which is why
  parity is statistical.
- **The backfill leaves out the search's own response time on the timeline** (about 0.15 s in a 300 s session window). Everything
  else a live shopper does, including the spill of later steps into later minutes, is the same.
- **Parity uses 3.5 standard errors, not 3.** Two rates over eleven slices at 3 would fail by chance about one run in sixteen. The
  backfill side runs ten times the crowd so only the live run's chance is left to allow for. Event ratios (searches, clicks and carts
  per session) use the Poisson error of the live count rather than a fixed 5%: a fixed 5% was tighter than the noise of the ~900
  carts of a short run and failed by chance in a run that a larger check showed unbiased.
- **The history ends at the start of the current minute and starts at the world's `history_start`** (so the ranker versions that were
  placed relative to it line up). `rca backfill` refuses a folder that already has history, and a shop that is off its baseline.
- **The change log of the history holds only routine changes** (`rca/simulator/history.py`): they change nothing the investigator
  measures, so the metrics need no state for them. Authors are a small table in that module.
- **`spec/shop.toml` gained `telemetry.history_seed`**, and `Rhythm.traffic_multiplier` and `kpi_multiplier` now accept arrays (the
  same formula serves the live path and the backfill). `histogram_quantiles` (log-interpolated inside a bin) joined the reader; the
  parity test uses it and the latency tool of step 5 will.
- **An unavailable item is a weaker fault than its share suggests**, because the ranker demotes out-of-stock items and substitutes fill
  the top ten (with 40% of all items out, cart per click fell about 9%). This is realistic and it is what the inventory incident's
  knob has to overcome: M4 sets `unavailable_share` from measured effects, not the starting guess.
- **Calibration tunes the global sensitivities and each incident's knobs, not a single `p0`.** The plan names `p0_click` and `p0_cart`;
  those are solved exactly per cell by `build_baseline` (see above), so what is left to tune is the response of shoppers: how strongly
  worse results, slow answers, price rises and delivery fees change what they do. Four of those live in `[behaviour]` of
  `spec/shop.toml` as starting values; `spec/calibration.toml` overrides them, and `Spec.behaviour` is the one place that applies the
  override (the simulators never read `shop.behaviour` directly).
- **The values changed from their starting guesses:** `relevance_exponent` 1.5 to 4 (a ranking fault saturates, because even a bad
  ranker returns some relevant items, so about 50% needs a steep response *and* strong knobs); `patience_scale_ms` 600 to 400 (CL-05
  reaches 50%); `delivery_fee_sensitivity` 1.0 to 1.65 (the plan's anchor: tripling the fee cuts checkout starts by about 25%);
  `price_elasticity` kept at 1.5; `checkout_start_scale` 1.0564 (the start rate is starts per cart event, which a session with two
  carts counts twice, so it needed a nudge to read 55%).
- **A ranking fault also lowers cart per click by about 6%**, because a clicking session that clicks less often has fewer cart
  chances. The plan's example footprint says "less than 5%"; the executable specification (`ranking.click_share_drop`) says "within
  8%", and the tests assert that.
- **`target_basis` is a new field of an incident** (`slice` or `overall`; default `overall`), because the cards disagree on where the
  target is measured: "about 35% there" (CL-02, CL-04) against "overall" (CL-03, CL-08, CL-09). Decided by the owner.
- **The inventory knob's range grew from 0.05-0.60 to 0.05-0.90.** The ranker pushes unavailable items down, so substitutes fill the top
  ten and the effect is modest until most items are gone: in apparel, 0.45 gives 8%, 0.60 gives 17%, 0.84 gives 35%, 0.90 gives 41%.
  The generator's effect range is 10-40%, so the knob must reach about 0.9. The cause's "reachable" text says 10 to 40% now.
- **CL-13 gained a `delivery_fee` of 8.** The causes file already says scripted delivery incidents use a threshold of 100-150 *and* a
  fee of 8-12; raising only the threshold gave a start drop of 3% at the calibrated sensitivity.
- **CL-09's slice is wider than the card said: apparel, toys and home (was apparel and toys).** A 30% overall drop from 35% of the
  sessions needed 99% of their items unavailable, which no feed failure does. With 65% of sessions it needs 91%; we use 0.90, which
  gives 28.2% (the knob's range tops out at 0.90). Chosen by the owner.
- **`simulate_range` takes the world and an operator rather than a list of faults.** The plan's signature is
  `simulate_range(start, end, faults, seed, sink)`; here the faults are injected through the real `Operator` (so a calibrated incident
  is exactly what a demo causes, including scheduled starts and recoveries) while a fake clock walks forward, and every distinct state
  becomes a segment (`rca/simulator/timeline.py`). `rca backfill` and the step 11 generators use the same function.
- **`Operator.scratch(world, folder)`** builds an operator with a truth store of its own for a throwaway world. The truth boundary
  test allows only a few modules to touch `rca.truth`; this keeps calibration outside that list.
- **The calibration tests assert against the spec as it is, not against copies of its numbers.** Tests that used to quote a knob value
  (`popularity_weight == 2.0`) now read it from the spec, so the next calibration cannot break them.
- **Each monitor's score is divided by a measured `scale` (step 4).** The plan's z uses the binomial variance. That is exact for the
  twelve KPI monitors (scale 1.00) and wrong for the two stage monitors, whose counts are of events counted where they happen (scale
  1.17 and 2.08; see `docs/PROGRESS.md`). The plan's own amendment said to measure before relying on the back-of-envelope; the
  measurement found it optimistic. `scale` is written next to k and h by `rca tune-detector`; where it is missing the engine uses 1.
- **The tuner's model carries event timing, which the plan's tuning description does not mention.** "Draw counts for each cell and
  bucket straight from binomials" is right for the KPI monitors and not for the stages. The lags come from the specification's think
  times, not from a fit, and the model is checked against the simulator in `test_detector_real_history.py`.
- **The twelve-week false-alarm count is the median of 24 independent runs** (with the mean and the range), not the count of one run:
  a single run is Poisson and varies by chance from 7 to 24 at the same thresholds.
- **`read_table` refuses a start or end that is not on a bucket boundary.** The backfill's history begins at an arbitrary minute; the
  engine always aligns its reads, and the guard makes any other caller say so instead of putting counts in the wrong bucket.
- **A fourth table, `reports` (step 4).** The plan puts the idempotency key on `incidents`, but a report that joins an existing
  incident (EC-H4) still needs its key remembered or pressing the button twice would open a second incident (EC-H8).
- **A slice inside an open incident's area joins it, however late it alarms (an amendment to grouping rule 2).** Small slices need
  more evidence: in a shop-wide fall toys alarms 20 minutes after the rest at 50%, 40 at 30%. Under the plain 15-minute rule that is a
  second incident for the same fault. Non-nested slices (toys after a web-only incident) still follow the 15-minute rule.
  Observation for step 8: the incident's onset is the earliest of its alarms' onsets (as the plan says), and a noisy small slice can
  put it 45 minutes early; the investigator should not trust it to the minute.
- **CL-10 is five minutes, starts on a bucket boundary, slowdown 4.0, target 36% (plan: ten minutes, 30%).** The plan says to
  calibrate its start and length by simulation; this is what the simulation says (evidence in `docs/PROGRESS.md`, D5). It needed a
  new optional fault field, `align_to_bucket`: the operator waits for the next 5-minute boundary of the shop clock before starting
  the fault, so a presenter pressing the button at any moment gets the same dip. The 36% target is the one change to a number the
  plan fixed; at 3.5x it would be 30% but the spike goes undetected 3 times in 20. Reverting is one line in `checklist.toml`.
- **Finality has one definition, `reader.settling_minutes`.** D1's engine worked it out with its own arithmetic (three copies of one
  formula, and docstrings claiming otherwise); the engine, `is_final`, `last_final_buckets` and the KPI tool now all derive from it.
- **A monitor is announced as suppressed when a long gap begins, not when data returns** (P9: more than 20% of the last hour missing).
- **`open_read_only(any_thread=True)` for the investigator's telemetry connection:** read-only, so safe, and a route written as a plain
  `def` would otherwise crash on it.
- **Tests:** the launcher test starts its child with SIGINT at its default, because a job started with `&` has SIGINT ignored and
  Ctrl-C then cannot stop the launcher (it failed once in a full run started that way; reproduced 100%, now fixed in both modes). The
  8-day synthetic history and the 12-day real history are session fixtures shared by every test that needs them.

## 23 Nov 2026: gold fixes before the freeze (stream `stream/goldfix`; findings in `docs/review/GOLD_PRESCREEN.md` 2.1)

- **Evidence-missing items use only causes whose critical source a quirk can blank (GH-55/56/59/60, dependents FU-19/20/22, RQ-31/45/79/80).**
  The generator cycled inventory, ranking, latency, price_promo; for latency and price_promo no quirk removes the critical tool, so the gold label
  "inconclusive" punished a correct answer. It now cycles inventory and ranking (4 held-out each, 1 dev inventory). Reason: the smallest change
  that makes the label true without a simulator change. Sizes unchanged (8 held-out, 1 dev). Dependents were regenerated by code from the new truth.
- **Symptom-phrased generated retrieval queries get a stage-level relevance rule (RQ-01 to RQ-50).** 12 sentences served 50 queries with different
  cause-set relevance, so no retriever could score above chance. The structured form keeps the cause-set rule; the symptom form is relevant to the
  runbooks and incident records of every cause with the stated home stage (`symptom_rule`, `resolve_relevant(symptom=True)`). Reason: recommended by the pre-screen,
  no rewrite of query text. Effect: symptom-form numbers are stage-level recall, not cause-level; compounds are judged on their first stage only.
- **The text-decisive family is renamed in documentation and titles only: "weak-KPI, text-supported".** The code identifier `text_decisive` and the
  spec keys stay. Reason: the generator lowers the KPI effect and adds three text artifacts, it does not remove the numeric signal, so the old
  name overclaimed; a rebuild needs a simulator switch. Its pass rule is `top1_is_cause`; artifact citation is a secondary measure. Held-out
  overlap with ordinary singles in effect size is acknowledged.
- **Re-freeze.** `eval/` regenerated into an empty folder (new root hash in `docs/review/streams/goldfix.md`); no tag created.


## 2026-11-23: a rule-based report on the live path before the language-model agent exists (stream S7)

- **What changed.** The live collector (`rca.agent.runner.collect`) no longer stops `incomplete`. When the re-test is no longer
  `waiting` (or the ten-minute deadline has passed) it runs the Rule-based baseline verdict (`rule_baseline.checks`, `rule_baseline.judge`, `verdict.decide`,
  `attribution.attribute`) over the stored evidence, writes a report of code-written template claims (the `supports_claim` /
  `contradicts_claim` sentences of `spec/causes.toml`, numbers filled by code, quotes verbatim from a change-log note), runs
  `validate_report`, stores it (the `report` and `outcome` columns that already existed; no schema change) and completes the
  investigation. `GET /api/investigations/{id}/report` serves it (404 until it exists); the Approval routes
  (`/plan`, `/approve`, `/execute`, `/undo`) are now mounted on the investigator.
- **Why.** The live demo needs a verdict, evidence, a plan and an undo before the language-model agent exists (T23-T26 are gated by
  the frozen gold set). The report says in its own text that it is rule-based (rule-based baseline, 0 model calls) and that no language-model
  explanation is used. Abstentions (`No confirmed drop`, `Inconclusive: ...`) are reported as such, never as a diagnosis.
- **Replaced later.** The agent's reporter replaces this reporter; the verdict engine, validator, plan builder and routes stay.
  Follow-up questions answer honestly that they need the language model.
- **Plans are limited.** A remediation plan needs a target read from the shop's published state; only the ranking cause (ranker
  rollback, read from the change log) has one so far. Other causes get a report but no plan (404 on `/plan`).
- **Demo mode no longer stops investigations.** `RCA_DEMO_MODE` only opens the operator routes. `RCA_COLLECT_INVESTIGATIONS=0` is
  the explicit off switch (investigations stay `queued`).
- **Replay recordings.** A finished live investigation also writes `<data dir>/replays/<id>.json` for the Replay page.
- **Evidence taken while the re-test waited is kept.** If the first pass saw `waiting`, the stored evidence (windows ending at that
  time) is used when the re-test settles; tools are not repeated (the earlier resume contract). Detector constants are untouched.

## 2026-11-24: the baselines get their own config tags; agent code may start before the prompt baseline's held-out run

- **What the plan said.** `EVAL_PLAN.md` section 3: the rule-based and single-prompt baselines are recorded on the held-out set right
  after the freeze, before any agent code. **What the code did.** `rca.harness.guards.acquire_heldout` required the tag `dev-final-v1` for every
  system, and that tag is created at the end of agent tuning (Thu 26 12:00). So no baseline could have been recorded on held-out before the agent.
- **Change.** The guard now takes the config tag from the system: `rules-frozen-v1` and `prompt-frozen-v1` for the two baselines,
  `dev-final-v1` for `agent` and `agent-no-rag` (`guards.config_tag`). All other rules are unchanged: the manifest must equal the tag
  `eval-frozen-v1`, the config hash must equal the tag's, one run per system (a lock), a named human confirmation. A test covers both
  directions (a baseline needs its own tag, an agent needs `dev-final-v1`). `tools/make_baseline_config.py` writes the config file and
  prints the tag command; a person creates the tag.
- **Order that results.** Tag `eval-frozen-v1`; rule-based baseline held-out run; single-prompt baseline (dev, then held-out); tag
  `baseline-recorded-v1`; agent dev iterations; tag `dev-final-v1`; agent held-out run. The gate is kept for the baselines.
- **Timing departure.** Because the evaluation window ends on Thursday, cloud sessions may write the agent's code (offline, against the fake
  model, no endpoint, no held-out access) as soon as `eval-frozen-v1` exists and the rule-based baseline is recorded, while the single-prompt
  baseline is still being tuned and recorded locally. No agent prompt is tuned against the endpoint before `baseline-recorded-v1`. This
  weakens the original "no agent code before both baselines" wording and is recorded here for the report.

## 2026-11-24 (later): build sessions start before the freeze tag, without access to the gold set; a model reviews the gold set as a third reader

- **Why.** The evaluation window closes on Thursday and the human review still has to happen. Waiting for the tag would leave no time to build
  the single-prompt baseline and the agent.
- **What changes.** The two sessions that write model-facing code (`stream/single-prompt`, `stream/agent`) start now, **offline against the fake
  model, with no endpoint, no `.env`, and no access to anything under `eval/`** (gold, truth, held-out or dev). They test on the repository's
  own fixtures and on the 13 scripted incidents in `spec/`. No prompt is tuned against a real model or against any gold item until
  `eval-frozen-v1` exists and the rule-based baseline is recorded. What the freeze protects (building to the exam) is kept; the order
  "tag before any agent code" is not.
- **The gold review.** A separate session on a larger model (Opus) reads the whole gold set, held-out included, and writes decisions and ids
  (no card text) into `docs/review/GOLD_REVIEW_LOG.md`. That session writes no prompts or agent code, is never reused for them, and does not
  change `eval/`. It is an additional critique round and a third reader; it does not replace the human sign-off: a person still reads the
  decisions and flags it raises and creates the tag. Reason for keeping the person: the set was drafted partly by a language model, so a
  model reviewer shares its blind spots, and the tag is a commitment a person owns.

## 2026-11-24: server-side refusal, failure class F7 and per-item detection (stream `stream/refusal-and-taxonomy`)

- **Refusal on the server (W4).** The follow-up route now calls `refusal.classify` before anything else and answers a refused question
  itself (HTTP 200, fixed message, `abstained` and `refused` true, `model_calls` 0). The earlier design checked only in Streamlit. The
  response has two new keys (`refused`, `category`); the Streamlit check stays. The route answers 404 for an unknown investigation before it
  classifies. The 30 gold refusals were not run and the classifier was not tuned; that single run is still owed.
- **F7 retrieval miss (W11).** The old taxonomy had no retrieval-miss class (the template needs one). F7 fires from the system's own trace
  (`retrieved`, `cited_documents`, `needed_documents`) and from the truth row's `decisive_artifact` that the scorer already holds. This assumes the
  decisive artifact's id can appear in the retrieved list; if a system keys retrieval by corpus document ids that differ, F7 for that
  case needs `needed_documents`. F7 sits in the precedence after F2c and before F2. `F2c` rolls up into retrieval miss with F7 (as in
  `docs/report/OUTLINE.md` R3); the roll-up is now defined once in `taxonomy.ROLLUP`.
- **Detection per item (W16a).** The fault onset is the simulator's fixed time (`snapshot.FAULT_HOUR` hours after the history), taken from the
  harness constant, not read from the sealed truth. The delay runs to the opening time of the first incident the detector raised
  (`opened_at`), not to the trigger bucket. The numbers are the same for every system on an item (the detector does not depend on the
  system); they are reported per item for completeness. Recovery after the approved fix (W16b) is not part of this stream.

## 2026-11-24: report charts and page check built from artifacts; the report's results blocks changed (stream `stream/report`, W13)

- **What the plan said.** `docs/review/TASKS.md` W13: `tools/render_docs.py` fills the blocks from run artifacts, then charts are added and the report is brought to exactly 12 pages with `tools/build_report.py`. `docs/report/OUTLINE.md` section 4 gives the page budget per section.
- **Change 1, report blocks.** Section 6 of `docs/report/REPORT.md` now uses `systems_table` (one row per system, claim run, 95% intervals) and `hypotheses` instead of `final_results`; section 4 uses `retrieval_modes` instead of `retrieval_layer`. The long blocks stay in `docs/EVALUATION_RESULTS.md`. Reason: the report has a page budget, and the compact blocks answer the template's questions.
- **Change 2, verdict rule.** `hypotheses` falls back to the dev runs when no held-out run exists and then says "exploratory" in the verdict cell; `hreport.comparison_section` (unchanged, in `src/`) only reports held-out claims. The claims list is copied into `tools/render_docs_report.py` because `src/rca/harness/report.py` belongs to another stream; the two must be kept equal by hand.
- **Change 3, taxonomy table.** `failure_taxonomy` builds its columns from the classes found in `taxonomy.json` (so F7 shows once the classifier writes it) instead of the fixed F1 to F6 list, which raised KeyError on a file with F7.
- **Change 4, page budget is measured, not padded.** `--report-check` reads Chromium's PDF outline to get each section's pages; a draft that is short is reported as short and never padded. The budgets are the ones in the outline, with a test that they still match.
- **Change 5, the committed retrieval result.** `docs/review/results/retrieval_v2_hosted.json` (HANDOFF stage C) is read when `data/eval/` has none; both shapes (`modes` from `rca.harness.gold`, `cells` from `rca.rag.ablation`) are supported.

## 24 Nov 2026 (later): single-prompt baseline (`stream/single-prompt`), departures from `NEXT_SESSIONS.md` section A

Built offline against `tests/doubles/fake_llm.py` only; no endpoint, no `.env`, nothing under `eval/` read. Each departure below is small and listed so the local session and the report do not have to rediscover it.

- **Strategy c uses two model calls, not one.** Decomposition prompting is an assessment call (each of the seven causes: supported, contradicted or no_data, with evidence ids) followed by a decision call. The total stays inside the hard cap of 4 calls per item, retries included. Strategy a is 1 call (up to 3 attempts, `bad_output_retries`); strategy b is up to 3 samples with 4 calls in total, and stops after 2 when the first two agree. *Reason:* one call cannot be a decomposition; the table in `EVAL_PLAN.md` section 4 assumed about 1.2 calls per item for the baseline, so the 3-strategy dev run costs a little more than the 480 calls budgeted (strategy c about 2 per item) and is still small.
- **Self-consistency samples differ by evidence order, not by temperature.** The client sends temperature 0 on every request and the seed differs only per (investigation, purpose, attempt), so three samples of the same prompt would be near-identical. Sample 2 shows the digests in reverse order and sample 3 shows the odd lines after the even ones (the same device the design uses for the labeler: snippet order reversed). `rca/llm/client.py` is not touched.
- **Confidence is model-stated; shares are code-computed.** The baseline has no rule verdict, so the level of each named cause is the model's own and the trace says so (`trace.model_stated`). Shares come from `rca.agent.attribution.attribute` over the causes the model named, with the same footprint the rule-based baseline uses; the model states no number. This is the "marked model-stated" branch of `AGENT_DESIGN.md` section 2, chosen because it keeps the baseline from silently copying the rule verdict.
- **No text tools, so `cited_artifacts` is empty.** The baseline runs the rule-based checklist, which reads no text artifact (`rule_baseline.checks` uses `without_rag=True`). A weak-KPI, text-supported item therefore cannot pass its decisive-artifact check for this system either, the same as the rule-based baseline. The model cites digest ids (E1..En); they are kept in `trace.cited_evidence`.
- **Existing model purpose reused.** `rca.llm.client.PURPOSE_TOKENS` has no `single_prompt` purpose and the gateway rejects an unknown one; adding one would edit a file owned by another stream. The baseline uses the purpose `explain` and passes `max_tokens` itself (default 600). It only labels the seed and the call log.
- **A dev strategy run has its own folder** `<runs>/dev/prompt-<strategy>/` (`rca eval-run --system prompt --strategy b`), so that the three strategies can be compared and resumed separately; the rows still say `system = prompt`, and `rca eval-report` lists the folder by its name. The held-out split keeps `<runs>/heldout/prompt/heldout-run-N/`.
- **Held-out takes its prompts only from the frozen `--config` file.** `--prompt-config` is refused on `--split heldout`, and a `--strategy` that differs from the frozen file is refused, both before the run lock is taken (`rca.harness.run._prompt_settings`). `tools/make_baseline_config.py --system prompt --prompts-file <dev JSON>` embeds that JSON under `prompts`; the loader reads either shape.
- **Few-shot digests are illustrative.** The example evidence lines are written by hand in the digest format from the cards of the scripted incidents (CL-01, 02, 06, 08, 09, 10); their numbers agree with the cards but are not measured values of a simulator run. Default few-shot: CL-01, CL-06, CL-08, CL-10.

## 2026-11-24: agent loop (stream `stream/agent`): departures from AGENT_DESIGN.md, built offline against the fake model

Recorded for the report; details and tests in `docs/review/streams/agent.md`. No real model and no gold item were used.

- **A blocked repeat.** The design says a repeated tool call "costs no step". Built: the repeated call runs no tool and uses none of the
  planner's three steps, but the model call that proposed it still counts toward the hard cap of 10, and only two repeat-only replies are
  allowed. Reason: refunding the call would let a looping model exceed 10 real calls (Track B), so the cap holds by construction.
- **First round.** "Re-test + first evidence (the rule-based windows)" is built as the whole rule-based checklist first (14 tool calls),
  leaving 6 for the planner, text search, documents and zooms. Reason: a small model then cannot do worse than the baseline on numeric
  evidence (tested on the 13 scripted incidents). `first_round = "core"` (funnel, change log, cell mix only) is a config knob for dev.
- **The planner picks menu ids, not arguments.** Windows and arguments are written by code (the rule-based windows are mandatory); a custom
  text query is cut to letters. Reason: model-written windows dilute signals, and fewer free fields means fewer invalid outputs.
- **Text labels enter the verdict engine.** `verdict.decide(..., text=)` accepts text labels the agent's code has gated (stage gate,
  two-call agreement, verbatim quote, dated in window), and `grade` now applies `text.text_only_cap` (Medium) to a cause supported by text
  alone. The rule-based baseline passes no text labels, so its results are unchanged (its unit and scripted tests pass).
- **Labeler budget.** One cause per investigation (the top cause whose home stage fell), one agreement pair: 2 calls by default
  (`labeler_calls`). The design's "at most 3 labeler calls" with two-call agreement allows only one cause anyway.
- **Stage-gate threshold in the agent config**, not `spec/thresholds.toml` (`stage_gate_min_drop_pct = 5.0`, hashed with the agent
  config). Reason: the spec files are hashed into the baselines' frozen configs; adding a key there now would change them.
- **One repair.** `Gateway.chat_json` allows two re-asks; the agent uses the new `Gateway.chat_guided` (one guided-JSON call, unvalidated)
  and validates with `jsonfix` itself, allowing exactly one re-ask per node call. The reporter's citation check also gets one repair.
- **Budget exhausted.** The investigation ends `incomplete`; the harness scores it `completed: false`, `cap_hit: true`, outcome
  `inconclusive`, no ranked cause. The verdict over the partial evidence is not reported (never a guess).
- **`LIMITS.llm_calls` stays 12.** The design says it changes to 10; nothing reads it and a constants test pins it. The agent's cap is
  `AgentConfig.model_calls` (10), and the config refuses any value above 10.
- **Follow-ups are built but not wired into the live route** (`console/plans.py` still answers that follow-ups need the model), and the
  live collector (`agent/runner.py`) still runs the rule-based path. The agent runs through the harness only.

## 2026-11-24 (late): scoring policy written into the scorer before any tag (stream `stream/scoring-policy`)

- **One hashed scoring policy, `spec/scoring_policy.toml`.** The independent gold review (`docs/review/GOLD_REVIEW_LOG.md` sections 2-4) found no
  item that forces a regeneration *if* its scoring decisions are in the scorer and frozen with the run configs. They are now nine groups of named
  switches, each set to the recommended value, loaded by `rca.harness.policy` and applied in `score.py`, `metrics.py`, `score_text.py`,
  `score_guard.py` and `retrieval_policy.py`. Reason: the scoring code is frozen at the tags (`rules-frozen-v1`, `prompt-frozen-v1`, `dev-final-v1`),
  so the decisions had to land before them; one file is easier to review and to flip than code. No file under `eval/` changed.
- **The policy hash is part of every frozen config.** `tools/make_baseline_config.py` writes `scoring_policy_sha256`; the held-out guard refuses a
  config without it or with another hash. `docs/review/configs/rules-frozen-v1.json` was re-written (no tag existed yet). Reason: a run must not be
  scored under a policy other than the one frozen with it.
- **Text-supported pass rule (contested, decision 10).** Until now the code required a decisive artifact citation, while the frozen `pass_rule`
  (`top1_is_cause`), `docs/EVALUATION_DATASET.md` and the 23 Nov entry above said it is secondary. Default now: pass iff top-1 is the cause; the
  artifact rates are reported beside it, and `text_supported_requires_artifact = true` restores the old rule. Effect on the Rule-based baseline
  (dev, synthetic): pass rate 0.55 to 0.70 (11 to 14 of 20); high-confidence-wrong unchanged (3 of 20). A person must confirm this before the tags.
- **Evidence-missing, change-log-only items (GH-54, 56, 58, 60) also pass on a true cause named below High** (decision 1, where the reviewer
  disagrees with `docs/GOLD_REVIEW_GUIDE.md`); reported as their own row.
- **Exclusions, not regeneration:** RQ-62, 74, 78, 79, 80, the symptom form of RQ-26 and RQ-40, FU-14, FU-24, and GH-38 for "dominant cause
  correct" only. Each is reported with a count. Same-stage compounds keep `multi_top3` and skip only the share error (the docs said "abstention
  only"; reworded).
- **`rca.rag.eval_v2` reads the policy file directly** for the tuning guard, because `rca.rag` may not import the harness (boundary test).

## 2026-11-25: the rule-based baseline's first held-out start was interrupted by the operator; the recorded run is run 2

- **What happened.** The first held-out start of the rule-based baseline (`rca eval-run --split heldout --system rules`, config
  `rules-frozen-v1`, confirmed by the person responsible) took its lock at 01:04 local time on 25 Nov and was stopped by the operator with
  Ctrl-C while the base shop history was still being built, before any held-out world was run or any item scored.
- **Evidence it scored nothing.** The folder `data/eval/runs/heldout/rules/heldout-run-1/` was empty (checked with `ls -la`: no
  `items.jsonl`, no `scored.jsonl`, no `metrics.json`); only `heldout-run.lock` and `run.log` existed. No held-out result was seen by anyone.
- **Consequence.** The guard refuses a plain restart (the lock exists), as designed. The run was repeated with `--rerun`, which writes
  `heldout-run-2`; the evaluation report lists both runs and marks run 1 as interrupted with no results. The lock file was not deleted or edited.
- **Reason it does not weaken the held-out rule.** Held-out must run once so that nothing can be tuned on it. Run 1 produced no output
  to tune on; run 2 is the first run with results, and the configuration (`rules-frozen-v1`) and the scoring policy are unchanged.

## 25 Nov 2026: the evidence text is now kept in each output's trace (for the human review and the judge)

- **What changed.** The agent and the Single-prompt baseline now write the evidence lines the model saw into `trace.evidence` (id and text,
  at most 700 characters per line). Before, the output files held only tool names, so the review sheet's `evidence` column was empty and
  rubric item J1 could not be checked against evidence by a person or by the judge.
- **What did not change.** No prompt, setting, threshold, verdict rule or score: the field is added after the answer is produced and
  the scorers do not read it. The held-out results already recorded were produced before this change and have no `trace.evidence`.
- **How it is used.** `tools/review_rerun.sh` repeats the 20 dev incidents for the three model systems into `data/eval/runs_review/`
  (the recorded dev results in `data/eval/runs/dev/` are untouched). Only those re-runs feed the 30-output labelling sheet and the judge
  calibration. Dev split only, so no held-out guard is involved.

## 25 Nov 2026: the first held-out run of the Full agent had no retrieval; held-out run 2

- **What happened.** The harness opens each simulated shop in a fresh folder that holds the telemetry and the incident catalogue but not the
  document index (`corpus.db`). The agent only searches documents when its tool context has an index, so in every harness run (dev and held-out)
  the "Full agent" had no retrieval: 0 of 60 held-out items called `search_docs`, for the agent and for the agent without retrieval. The two
  held-out aggregates were identical on every accuracy and honesty measure (tool calls 9.367 for both), which is what exposed it.
  The unit test that compares the two systems used a folder with an index, so it did not catch this.
- **What was fixed.** The world handle now passes the shared read-only index (`data/corpus.db`) to the tool context (`harness/worlds.py`),
  with tests. No prompt, setting, threshold or scoring rule changed; the agent configuration (`dev-final-v1`) is the same.
- **How the held-out rule is kept.** Run 1 stays recorded and is reported as what it was: a second measurement of the agent without retrieval.
  Run 2 (`--rerun`, `heldout-run-2`) is the same frozen configuration with retrieval connected, started by the person responsible. Both runs
  are listed in the report. The change was decided after seeing that the two aggregates were equal, but it is a defect fix, not a tuning
  step: nothing was chosen by looking at which held-out items passed.
- **What it invalidates.** The statements that retrieval made no difference on dev and on held-out are withdrawn (`docs/EVAL_METRICS.md`).
  The rule-based baseline and the single prompt are unaffected: both are defined without document search.
- **Dev check.** The dev re-run for the review sheet (`tools/review_rerun.sh`) now runs with retrieval connected, so it also shows that
  `search_docs` is called before the held-out re-run is started.

## 25 Nov 2026 (evening): changes after the independent review (`stream/opus-review`, `docs/review/OPUS_REVIEW.md`)

- **Abstention numbers (finding M1).** `abstained` counted an errored world (the detector raised no incident, so no system ran) as an
  abstention, which raised abstention precision and recall by one item in all four held-out runs (for example recall 0.85 where the
  exact-outcome policy figure was 0.80). The scorer now requires `error is None`; `tools/rescore_run.py` re-scores the stored rows offline
  (no model call, the originals untouched, results in `<run>/rescored/`). Every abstention number quoted before the re-score is superseded by
  the re-scored one. H3 is not expected to change (0.80 against 0.30 on the stricter count).
- **The Full agent needs the index (finding B2).** An agent run now refuses to start without `data/corpus.db`, and the agent records a
  `docs/hints` event with the status and the document count of its single search. No prompt, setting or threshold changed.
- **H2 framing (finding B1).** The agent makes one `search_docs` call and keeps only the titles of the top three results as a planner hint;
  the verdict engine never reads documents. Held-out run 2 is therefore expected to be close to run 1, and the report says so in advance.
  A null result on H2 describes this design (a hint channel with no path to the verdict), not the value of retrieval in general.

## 25 Nov 2026 (evening): the judge-calibration labels are written by a language model, not reviewed by a person

- **What.** The 30 dev outputs of the review sheet were labelled (J1 to J5 and would_act) by Claude. The plan (`EVAL_PLAN.md` 2.3) had two humans
  label them. A review mode exists (`tools/label_sheet.py --review`) but the person responsible skipped it for lack of time, so **no person has
  checked these labels**. The labeller saw only what the judge sees (report, confidence, evidence), never the truth or the system name.
  The labelled sheet is `docs/review/results/judge_sheet_dev_labelled_by_model.csv`, with a note on each unusual row.
- **Why.** Time before the submission: the sheet was hard to fill by hand.
- **What it changes in the claim.** The judge's agreement is measured against model-written labels, not an independent human. The report says
  so and treats the agreement as a consistency check on the judge, not as validity. Only J1, J2 and would_act vary in this sample (J3 applies to
  4 rows, J4 and J5 are 1 everywhere), so agreement for J3 to J5 is undefined and is reported as not measurable. The labeller is outside the
  evaluated system, so the Track B rule "no frontier model in the evaluated system" is not touched; the mentor is to be told.

## 25 Nov 2026 (night): agent traces had no root span in Langfuse

- **What happened.** In the harness path the agent opened its trace but nothing ended the root `investigation` span (the live path ends it by
  a store event). An unended span is never exported, so the dashboard showed about 7,000 child spans (tool, model call, event) with no root
  row, no trace name and no per-investigation latency.
- **Fix.** `Tracer.investigation(..., end=True)` ends the root when the block exits, and the agent also ends it with the outcome. Tracing only:
  no prompt, setting, threshold, verdict or score changed, and the recorded results are not affected. Traces made before this fix stay
  without a root; `tools/langfuse_demo_traces.sh` makes new ones for the screenshots.

## 26 Nov 2026: the final report has no AUTO blocks

- **What.** `docs/report/REPORT.md` was rewritten as a concise report whose result tables are typed from the committed result files in
  `docs/review/results/` (rescored held-out metrics, `paired_comparisons.json`, `retrieval_ablation_dev.json`, `judge_calibration_dev.json`,
  `refusal_classifier_gold.json`) instead of AUTO blocks rendered from run folders. `tests/unit/test_build_report.py` and `test_report_charts.py`
  were changed to match (the old tests required the AUTO blocks and chart slots).
- **Why.** The AUTO blocks read the first run folders (`heldout-run-1`, scored before the 25 Nov abstention fix) and would have printed the
  superseded abstention figures; several blocks had no artifacts at all. The numbers are the corrected ones.
- **Guard kept.** A new test spot-checks the report's headline numbers against those JSON files (H3 paired difference, abstention recall,
  the judge's J1 kappa, the refusal classifier count), so a number cannot drift from its source.

## 25 Nov 2026 (night): agent v2 and a second held-out set

- **What.** After the held-out result (agent pass rate 0.78 against the rules' 0.77, one item apart), the agent's text channel was
  diagnosed (`docs/review/AGENT_DIAGNOSIS.md`) and a v2 was built behind config switches that are off by default
  (`text_mode`, `text_candidates`, `critic_first`, `custom_query`, `prompts_v2`; `src/rca/agent/text_v2.py`). A second held-out set,
  `eval_b/` (60 incidents, seed 3303, change ids RC-9300 to RC-9359, the first set's family mix, root `6f96f300...`, tag
  `eval-b-frozen-v1`), was generated with `src/rca/harness/fresh.py`. The guard now reads a set's freeze tag from its manifest and
  refuses `agent-v2` on `eval/`; `agent-v2` has its own config tag `dev-final-v2`.
- **Why.** The first held-out set's failures were read after its run, so any change informed by them cannot be scored on it again. The
  plan, hypotheses and decision rule were written first (`docs/review/AGENT_V2_PROTOCOL.md`).
- **Not changed.** `eval/` and its root `b942c929...`, `dev-final-v1` (the as-loaded hash `4505867...` and the default hash
  `ab9dba97...` are pinned by `tests/unit/test_agent_v2.py`), the verdict engine, thresholds, scoring code and scoring policy, the
  recorded runs. The generator's output for `dev` and `heldout` is byte-identical (checked by hashing both splits before and after).

## 26 Nov 2026: the report's figures changed to keep 12 pages readable

- The overview diagram (`docs/assets/diagrams/04-report-overview.svg`) replaces the system-context and investigation-loop figures, and one of the three
  Langfuse screenshots was dropped from the PDF (the two kept are the trace tree and the model call; the list is still in `docs/assets/screenshots/`).
  The system-context figure was unreadable at print size. No number changed (`docs/review/REPORT_REVIEW.md`).
- The CI workflow had run on every push (run 143 on the base commit succeeded); earlier documents saying it had not run were wrong and are corrected.
- **Addendum 26 Nov.** One more v2 switch, `lenient_ids` (off by default), added after reading the dev traces in `docs/review/dev_runs/`
  (14 of 36 rejected planner ids in the tuned dev run were menu lines copied whole). Added before any v2 run; dev data only; the
  untuned v2 hash moved from `f567a15f...` to `1be8dda6...` (`AGENT_V2_PROTOCOL.md` section 3).
