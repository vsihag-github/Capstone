Every time the build departs from the plan, add a dated entry with the reason.

Some entries below name files that were removed on 30 Nov 2026 (`docs/review/GAPS.md`, `docs/review/CRITIC_SUBMISSION.md`, `docs/PROGRESS.md`,
`docs/EVAL_METRICS.md`, `docs/agent/llm-ranked-workflow.md`). They are in git history before commit `7a3ef6a`; the entries stand on their own.

## 2026-11-28, post-deadline minimal additions (branch `post-deadline-minimal`)

Audit in `docs/review/GAPS.md`. Ported files come from `deepak-m1shra/agentic-ai-capstone`, `feature/upgrad-endpoints` at `4ce7355`.

- **Langfuse tracing added after the deadline.** `src/rca/obs/` is copied unchanged except one addition: `review_requested`
  ends the trace, because this line hands an unvalidated ranking to a person instead of finishing. Hooks only, no logic
  change: `gateway.py`, `tools/base.py` (`call_tool` wraps the unchanged body, renamed `_call_tool`), `store.py`, `queue.py`
  (the existing block re-indented under the trace context). Reason: the trace dashboard is a must-have deliverable.
- **The Langfuse SDK is not added to `pyproject.toml`/`uv.lock`.** The lock resolves only against an office registry that the
  cloud cannot reach; relocking against public PyPI would rewrite every entry. Scripts use `uv run --with 'langfuse==5.2.0'`
  (the version verified in the other line). To make it a locked dependency, run `uv add 'langfuse==5.2.0'` on the office network.
- **Docker added after the deadline** (`Dockerfile`, `docker-compose.yml`, `docker/init.sh`), adapted to this line: two
  services (shop, investigator console) instead of three, because this line has no Streamlit front end. The image installs
  the `uv.lock` versions from public PyPI with `uv export`, because the lock's registry is office-only. Not run yet (no Docker
  in the cloud); reason: a working deployment is graded.
- **Evaluation assets imported after the deadline**: `eval/`, `eval_b/` (frozen 24 Nov in the other line, unchanged, both
  verify here), `spec/scoring_policy.toml`, `src/rca/harness/` (without the other line's systems and without
  `retrieval_policy.py`, whose embedder this line lacks), two leaf modules it needs (`src/rca/rag/stats.py`,
  `src/rca/corpus/overlap.py`), `tools/make_baseline_config.py`, `tools/taxonomy_counts.py`, the passing harness tests
  (`tests/unit/test_harness_core.py` minus its `rca eval-run` CLI test, `tests/harness_fixtures.py`), and the other line's
  results (`docs/review/results/`, `docs/EVAL_METRICS.md`), labelled as measured with that line's systems. Three edits to
  ported files: `submitted` added to `BUILTIN_SYSTEMS` (`run.py`), to `BASELINE_SYSTEMS` (`guards.py`, own config tag
  `submitted-frozen-v1`) and to `make_baseline_config.py`. Reason: the evaluation report is a must-have and this line had none.
- **The system wrapper `src/rca/harness/systems/submitted.py`** calls this line's `collect` and `rank_collected` unchanged.
  Its output mapping (`hypothesis`, a validated ranking scored as a cause list) is a scoring choice, pre-registered in
  `docs/review/EVAL_PLAN_THEIRS.md` before any run; this line itself always reports `inconclusive`.
- **Not fixed (their agent logic is out of scope here):** the model-call budget of 12 (Track B allows 10), the two remediation
  purposes missing from `PURPOSE_TOKENS`, the corpus of 473 documents (Track B needs 500), 10 failing tests and 5 errors,
  54 ruff findings, no Streamlit front end. Each is listed in `docs/review/GAPS.md` and needs a decision.

## 2026-11-24, step 7/8 (private live-reloadable model configuration)

- **Avoid requiring a process restart for model settings.** Instead of hardcoding credentials or asking users to inject them into review notes, `rca configure-model` saves a mode-600 file inside git-ignored `data/`; settings reload each retry poll, with environment variables winning. Invalid configuration keeps the queued retry visible. Review text is never loaded as configuration by the app. The previously supplied key was transferred once to private storage after explicit request and validation, but the original append-only note still contains it: rotate it.

## 2026-11-24, step 8 (reviewer-gated pre-network retry)

- **Resume one blocked model ranking from the saved evidence, not the review text.** A response to the specific `language model not configured` failure (no HTTP model calls, confirmed re-test, no ranking proposal) queues one model retry; the worker waits for process-local configuration. Legacy saved responses can request that same one-time retry with a CSRF- and event-version-guarded button. Other failures remain under review. A reviewer note containing credentials is hidden from HTML and SSE, but existing append-only storage cannot be silently rewritten: rotate any key pasted into a note.

## 2026-11-24, step 8 (local unverified reviewer response)

- **Respond to review without pretending to approve a diagnosis.** Until validated reports and signed-off evidence exist, a local reviewer may record a named note or close review as inconclusive, never assert a verified cause. Writes are append-only, event-version and per-process CSRF guarded, loopback-only and unavailable on shared hosting. No retry of the failed model request or alteration of prior INV-5 events is performed.

## 2026-11-22, step 4 (manual closure for a selected incident)

- **An explicit local operator may manually close one waiting detector incident.** The plan closes incidents only after quiet; the user requested a way to end a selected long-running demo incident without rewriting SQLite or resetting all shop faults. `rca close-incident <id> --reason '...' --confirm` closes only the selected row, writes an append-only `manually_closed` audit event, and checks its last activity/event version to reject stale decisions. The route is loopback-only with a CLI-specific header and rejects browser Origin. This does **not** clear monitor CUSUM state, recover faults, replay past alerts, or create a new investigation; previously merged alarms remain with the old incident. It is a local demo operator escape hatch, not a production authorization mechanism.

## 2026-11-22, step 4 (demo incident lifecycle)

- **Close after 5 quiet minutes, not 30.** Neha requested faster demo turnover. `LIMITS.close_after_quiet_minutes` also controls the post-close baseline exclusion tail, so both now use 5 minutes. The detector still requires every attached monitor to clear; shortening the timer does not close an actively alarming incident or turn missing telemetry into healthy data. The change needs an investigator restart to take effect and does not retroactively modify stored closure timestamps.

## 2026-11-21, step 8 (approved design change, partial implementation)

- **Cause ranking is proposed by an LLM, not computed from fixed scores.** Neha explicitly requested
  an agent that weighs competing explanations. Code keeps read-only collection, typed signal labels,
  citations, High-confidence/re-test safety gates, and rejection/abstention; it does not reorder a
  model ranking. If the model fails, an audited human-review handoff replaces silent code ranking.
  See `docs/agent/llm-ranked-workflow.md`. This is not live in the runner yet.
- **Post-report questions are part of this delivery**, with separately validated read-only tool calls
  and answers, not edits to the accepted report. Neha chose to skip reviewer authentication for the
  *local demo only*. Review write actions must be loopback-only, visibly unverified, CSRF/concurrency
  guarded, and disabled for shared hosting. This does not authorize remediation writes. The current
  review queue is read-only and no report/follow-up workflow is running yet.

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


## 28 Nov 2026: Docker image uses an editable install

The code finds `spec/` and `corpus/` relative to its source tree. A regular install put the package in `site-packages`, so the
`init` container failed with "shop.toml: the file is missing". The image now installs the package editable (`-e .`), keeping the
source under `/app/src`. Checked: `docker compose up --build -d` gives a healthy shop, and the investigator starts.

## 28 Nov 2026: fix in `agent/runner.py` (dev, before the freeze `submitted-frozen-v1`)

First dev run of the `submitted` system (20 incidents, one run, synthetic): 5 passed (0.25), 2 errored. Both errors
(`ValueError: persisted ranking no longer passes validation`) came from `publish_inconclusive_report`: after a first model attempt
that was filtered, a clean retry that validated wrote no filter event, and the function published the first attempt's filtered copy,
which then differed from the validated order. It now takes the filtered copy only when it belongs to the same attempt as the last
proposal. Test: `tests/integration/test_stale_filtered_ranking.py` (fails before, passes after). Dev result after the fix: see the
next entry once the dev run is repeated. Nothing is changed after the freeze; the one `eval_b` run uses the frozen code.

Also: the harness resumes an interrupted run and skips items already in `items.jsonl`; a repeated dev run needs `--fresh`.
`harness/systems/submitted.py` now records why a ranking was rejected in the trace (diagnostic only).

## 28 Nov 2026: pre-freeze changes after the independent review (`docs/review/CRITIC_SUBMISSION.md`)

All before `submitted-frozen-v1`; none touches the gold sets or the scoring policy.
- **Model-call limit 10** (`core/constants.py`, `llm/gateway.py`): was 12; Track B allows 10 agent steps. One step is one model call,
  retries included; tool calls are reported separately. Dev must be re-run (the 6 dev results before this change were made with 12).
- **Corpus required**: `submitted` now declares `needs_corpus`, so a run without `data/corpus.db` is refused instead of running
  without historical hints.
- **Trace fields for the failure taxonomy** (`harness/systems/submitted.py`): `tools_called`, `labeler`, `retrieved`,
  `invalid_output`, and `model_failure` (endpoint down, budget out, or the ranking failed validation). Built from the investigation's
  events; they change no outcome.
- **Frozen config pins the code** (`tools/make_baseline_config.py`, `harness/guards.py`): the config records the git HEAD, the hash of
  the `src/` tree, a hash of the corpus files, the call budget and the eval set; the held-out guard refuses a run when `src/` differs
  from the frozen tree or `src/`, `spec/` or `corpus/` has uncommitted changes. Configs of the other systems are unchanged.
- **`submitted` cannot be scored on `eval/` held-out** (`SPENT`): it runs on `eval_b` only.
- **Paired comparison** (`tools/paired_compare_submitted.py`): refuses runs scored under different policies; reads two ways
  (supported / not supported / rules better); adds a secondary row in which an item with a model failure never counts as a pass,
  because a dead endpoint otherwise scores as a correct abstention on the items whose gold answer is "inconclusive".
Not changed: the worlds used for the Rule-based rows come from the other line's simulator (finding 3.2 of the review); see the
next entry when it is resolved.

## 28 Nov 2026: citation repair in the ranking step (dev, before the freeze)

Dev run after the crash fix: 6 of 20 passed; 5 items had a model ranking that their validator rejected twice, because Qwen3-8B cited
signals that belong to other causes and left out labelled contradictions. `agent/model_ranker.py` now repairs the citations in code
before validating (`repair_citations`): it keeps only the supports that code labelled `supports` for that cause, sets `contradicts` to
the signals code labelled `contradicts`, and a candidate left with no support is dropped as before. The model still chooses the
candidates, their order, the confidence and the wording. Nothing unlabelled can reach a report; unknown causes and abstentions still
fail the validator; every repair is logged (`ranking_repaired` event, with the removed citations), and the raw proposal is kept. This
reverses the earlier rule "a fabricated citation fails the whole ranking" (`test_filter_never_repairs_fabricated_citations` became
`test_fabricated_citations_are_removed_and_never_make_a_ranking_valid`). Dev before: 6/20; after: see the next entry.

## 28 Nov 2026: corpus stays at 473 documents (below the 500 minimum)

The plan counts 523 documents (23 reference documents, 450 scripted records, 50 hand-written records). The 50 hand-written records were
never supplied, so the corpus has 473. Raising the scripted count would reshuffle every scripted record and break the checks that
enforce 523, which is not done the day before the mentor session. Stated as a limitation in the reports.

## 28 Nov 2026: Streamlit front end added (read-only)

Track B asks for a Streamlit front end; this line's console is FastAPI/htmx. `src/rca/ui/streamlit_app.py` is a read-only Streamlit
view (incidents and monitors from the investigator's JSON routes; investigations, evidence and events from `investigator.db`, opened
read-only). Approvals, review and retry stay in the htmx console on 8200. It is a third compose service (`ui`, port 8501, the data
volume mounted read-only; changed on 29 Nov, see the entry below); `streamlit>=1.50` is installed in the image next to `langfuse`. Run it without Docker:
`uv run --with streamlit streamlit run src/rca/ui/streamlit_app.py` (checked from a fresh clone on 29 Nov; `uv add --group ui streamlit` also works but edits `pyproject.toml` and `uv.lock`).

## 28 Nov 2026: the citation repair does not repair invented ids (narrowing of the entry above)

`repair_citations` repairs a mix-up only: a real signal id that is not labelled for that cause. A candidate that cites an id existing
nowhere in the spec (an invention), an unknown cause and an abstention are left as they are, so the validator still rejects the whole
ranking. Test: `test_an_invented_signal_id_still_fails_the_ranking_while_a_mix_up_is_repaired`.

## 29 Nov 2026: the corpus index is built and queried with the upGrad embeddings endpoint

upGrad provides an embeddings endpoint "required for RAG as part of Capstone Track B" (their mail of 13 Nov); this line embedded
locally with a pinned ONNX copy of the same model (`bge-small-en-v1.5`). `rag/embed.py` now has the hosted encoder from the other
line (`RemoteEncoder`, 16 texts per request, retry on 429/503, the same token truncation as the local encoder) and `default_encoder`:
with `EMBEDDINGS_BASE_URL` and `EMBEDDINGS_API_KEY` set, index build and search use the hosted service (`RCA_EMBEDDER=auto`; `remote`
refuses to run without it; `local` is the offline fallback and the one the unit tests use). The index records which encoder built it
(`meta.embedder`). The corpus index must be rebuilt with the hosted encoder before the dev run that precedes the freeze.

## 29 Nov 2026: the held-out run of the submitted system on `eval_b`

One run, 60 incidents, from the frozen configuration `submitted-frozen-v1` (hash `74c1b14a…`, source tree `26ba5afc…`). Result: pass
0.43 [0.32, 0.55] against 0.73 [0.62, 0.83] for the rule-based baseline's `eval_b` run of the other implementation; reading under the
pre-registered rule: **rules better** (`docs/EVALUATION_REPORT.md`). During the run a merge of documents and tools into the branch
happened by mistake; afterwards the source-tree hash in the frozen configuration and the one on disk were identical and nothing under
`src`, `spec` or `corpus` was uncommitted, so the run is valid. The paired tool had a bug (it read the policy hash from the wrong place
of `metrics.json`; fixed, [CHANGES.md](CHANGES.md) entry 23) that delayed the comparison but did not change any run.

## 29 Nov 2026: the Streamlit viewer asked for the wrong routes; its data volume is writable

Run for real on a Mac, the viewer's Incidents page showed a 404: it requested `/incidents` and `/monitors`, but the investigator serves
them under `/api`. The offline test had only covered "nothing answers", so it passed. Fixed (`/api/incidents`, `/api/monitors`); a test now
ties the viewer's paths to the investigator's router, and the viewer was driven against a live `rca start` (200 on both routes, no warning
on the Incidents and Monitors pages). The Docker volume of the `ui` service was mounted read-only; because the detector keeps
`investigator.db` in SQLite's WAL mode, which needs a writable `-shm` file even for readers, the mount is now writable. The viewer's code
still opens the database read-only (`mode=ro`) and never writes.

## 29 Nov 2026: the viewer gets a guide page and honest links (second fix after the first live run)

A reviewer opened the viewer in a browser and found no explanation of what to expect, and a sidebar link to `http://investigator:8200`, a
Docker-internal name that a browser cannot open. The viewer now opens on a "Start here" page (what the project is, a live status of the
investigator, what each page shows, how to make an incident, a glossary of states) and its sidebar links use separate public addresses
(`INVESTIGATOR_PUBLIC_URL`, `SHOP_PUBLIC_URL`; the compose file sets them to `127.0.0.1`); the private name is shown only as plain text. A
test asserts that no sidebar link uses the private name. The whole path was run for real on Linux from a fresh clone: a live shop, an injected
incident, the detector's alarm 10 minutes later, ten evidence records in the viewer and in the console. See `docs/VALIDATION_HANDOFF.md`.

## 30 Nov 2026: the source tree on the branch no longer has the frozen hash, because of the Streamlit viewer

The frozen configuration pins the hash of `src/` (`26ba5afc…`, commit `6cfbfa7`). The branch's `src/` hash is now different. The only file that
changed is `src/rca/ui/streamlit_app.py`, the read-only viewer, in two commits made after the held-out run (the `/api` route fix and the
"Start here" page with browser links). None of the investigator, gateway, harness, detector, tool or retrieval code changed, and the corpus
hash still matches. The held-out result therefore still describes the code that produced it. The guard would refuse a second held-out run on
this tree, which is the intended behaviour. Checked on 30 Nov with `git diff 6cfbfa7 HEAD --stat -- src` on a full clone of the branch.

## 30 Nov 2026: final cleanup of the repository

Files removed or moved are listed in `docs/CHANGES.md` entry 42; all remain in the git history. Two comments inside `src/` still mention removed
documents (`src/rca/detector/report.py`, `src/rca/harness/taxonomy.py`). They were left as they are, because changing `src/` would add to the
source-tree difference documented above, and a comment does not affect behaviour.
