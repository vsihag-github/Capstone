# Build progress (read this first when resuming)

The plan is `~/IdeaProjects/rca-capstone-plan/build-plan/build-plan.html` (source: `build-plan/src/*.md`). Decisions are in
`~/IdeaProjects/rca-capstone-plan/decisions/` (A1 is the latest amendment and wins over older decisions). This file says
where the build stands. Update it at every milestone, in the same commit as the work.

## How to resume

1. `git log --oneline | head` and `git status` to see the last milestone.
2. `uv sync` then `uv run pytest -m "not owed"` (everything built must be green) and `uv run ruff check src tests`.
3. Find the first unchecked item below and carry on. Record any departure from the plan in `docs/deviations.md`.
4. Commit at each milestone with a message that names the step.

## Selective manual incident closure (2026-11-22)

`uv run rca close-incident <numeric-id>` previews; `--reason 'why' --confirm` closes **only that waiting detector incident**, through the loopback-only investigator manual-incident route. It requires the last activity and event sequence to match the preview, refuses repeat closure/other states, and records an append-only `manually_closed` event without deleting evidence, rewriting existing investigations, resetting the shop, or clearing monitor alarms. Existing alarms must clear before they can re-alert; the command is not a way to force a new investigation for a fault already merged into an old incident. See [agent/README.md](agent/README.md). No live incident has been manually closed as part of the implementation.

## Quiet-close adjustment (2026-11-22)

For local demo pacing, Neha changed the incident quiet-close period from 30 to **5 minutes**. Tests cover the four/five-minute boundary, flapping monitors, active alarms, and baseline exclusion through five minutes after closure. The historical notes below describe the original 30-minute behavior at the time; see [deviations.md](deviations.md). Restart the investigator to load the new threshold; the current live incident is not force-closed and still needs every attached monitor to clear.

## Recent read-only shop dashboard (2026-11-21)

The world now serves `/store/metrics` and `/shop/metrics/history?hours=2|3` for the latest two or three hours of published minute telemetry. Session and event finality, missing buckets and writer staleness are labelled independently; see [shop-metrics/README.md](shop-metrics/README.md). The workflow HTML now explains the live shopper simulation and `Recorder` telemetry in two lines. Focused API/store/browser tests: 34 passed; Ruff clean. The already running world process must be restarted to load the new routes; no restart or fault injection was done during implementation.

## Step status

| Step | What | Status |
|---|---|---|
| 0 | Project setup | **done** (see checklist below) |
| 1 | Shop specification | **done** (see checklist below) |
| 2 | The shop | **done** (see checklist below) |
| 3 | Shoppers, telemetry, history | **done** (17 of 17 calibration checks) |
| 4 | Detector and incidents | **done** (see the step 4 checklist below; EC-A3, A4, H5, H7 wait for step 8 by design) |
| 5 | Investigation tools (13) | **done** (13 registered; CL-01 footprint/replay, checkout, menu, text and tool-level edge proofs; 897 non-owed tests pass) |
| 6 | Corpus and retrieval | **in progress** (473 synthetic documents and local hybrid index pilot built; 50 team records and human review outstanding) |
| 7 | Model gateway | **in progress** (offline HTTP client, FIFO queue, bounded retries, JSON, streaming, call budget/log and stand-in tests; real model and lifecycle integration pending) |
| 8 | The investigator | **foundation in progress** (queued → checklist → labels → fresh-data re-test; confirmed drops now reach model ranking or human review; no verdict/report yet) |
| 9 | Remediation | **guarded foundation only** (catalog-only draft and append-only audit; no approval/execution/undo) |
| 10 | The console | **read-only foundation only** (investigation list/detail and stored-event SSE; full screens pending) |
| 11 | Evaluation harness | not started |
| 12 | Proof of the 92 edge cases | not started |
| 13 | Demo readiness | not started |

## Restart replay guard after baseline recovery (2026-11-25)

Restoring a usable baseline replayed a previously unrecorded November 23 alarm after the November 25 reset; the old detector opened INC-11 and queued INV-11 from pre-reset data. The detector now rejects alarm buckets older than the latest applied reset, and the queue skips pre-reset triggered incidents even if one already exists. This prevents future replay-generated investigations; it does not erase INC-11 or its append-only investigation history. No new injection or reset was performed to repair these records. Do not mistake a replay-confirmed historical re-test for an investigation of INV-10.

## Baseline exhaustion on INV-10 (2026-11-25)

INV-10 was queued at 18:12 and marked incomplete at 18:45 without any alarm or evidence. At inspection every monitor was `unknown` / `no baseline`, despite telemetry continuing. Its seven previous same-hour days had no usable clean buckets because of overlapping long incident exclusion windows (especially INC-9, open for more than 27 hours); a read-only baseline calculation showed all 14 monitors recover when using clean older same-hour history. The baseline calculator now consults *only* the next seven earlier same-hour days when a monitor has no baseline in the normal week, preserving exclusions and leaving the normal calibration untouched when recent clean data exists. No incident data is substituted as baseline. The queue reports missing detector/baseline explicitly when it cannot alert. INV-10's incomplete record remains immutable; this fix cannot retroactively turn it into a validated diagnosis. Whether the price-list fault crosses calibrated thresholds is a separate question; no successful end-to-end run is claimed.

## Delayed detector alarm / re-test deadline fix (2026-11-24)

INV-7 collected 11 evidence records after a real alarm at 14:05 UTC but stopped before its first post-trigger bucket became final: its re-test deadline was incorrectly anchored to the injection queue time (13:52) rather than the detector alert (14:05). The worker now passes the detector alert time into the context and starts the 10-minute re-test window there. No unconfirmed re-test triggers an LLM call. A final *pre-injection* bucket also opened spurious INV-8 despite INV-7 already existing; the incident manager now ignores these stale detections for new episodes instead of opening another incident. The old INV-7 is retained as an auditable incomplete investigation; it is not backfilled with a made-up conclusion. INV-8 did perform two model calls, but both proposals failed citation validation and require human review. Tests cover the deadline calculation and stale alarms; a full live end-to-end report remains unimplemented.

## Queued episode re-arm fix (2026-11-24)

INV-6 stayed queued after a fresh injection because monitors inherited `in_alarm` from the previous episode: no new transition meant no alarm was attached. The detector now re-arms each monitor once on its first fully post-injection final bucket; the public episode marker is loaded before restart replay. Pre-injection and partial buckets never count as new alarms. An episode with no new alarm exits queued after a 30-minute final-data deadline as incomplete (no diagnosis); the UI explains the wait. Fake-clock unit/integration tests cover one-time re-arm, repeated polls, alarm attachment and the no-alarm deadline. This is not a claim of a validated diagnosis or completed report. See [agent/README.md](agent/README.md).

## Explicit operator episode lifecycle (2026-11-24)

Per request, shop reset publishes a public lifecycle marker. The investigator polls it every 30 seconds and closes the prior episode's open incidents and investigations (`closed_reset`), preserving historical evidence/events. An injection within five minutes of reset fails 409 with the remaining wait; after five minutes a successful injection publishes a fresh public marker and queues a distinct incident/investigation. No truth ID/label/cause is sent across the boundary. The new investigation waits for a real detector alarm before evidence collection; no fabricated diagnosis. See [agent/README.md](agent/README.md).

## Investigation overview and numbering (2026-11-24)

The investigation page lists open detector incidents with their existing investigation, attached-alarm count and last activity. Investigation **display numbers** are consecutive in creation order; immutable `INV-{incident_id}` identifiers remain stable and may have gaps because not every incident started an investigation. CL-04 injected at 12:38 UTC joined open incident #5 (new attached alarm 12:40); no new investigation was generated. The UI explains that shop reset alone does not close a detector incident or replay already-merged alarms. No live incident or investigation was reset by this change. See [agent/README.md](agent/README.md).

## Local model setup and dead-end recovery (2026-11-24)

Model settings can be entered with `uv run rca configure-model` (interactive hidden key), checked with `uv run rca configure-model --check`, and are stored mode 600 in git-ignored `data/model-settings.json`. Environment variables override local settings. The retry worker checks settings each poll, so no restart is needed after the *new* code is loaded. Invalid settings leave the retry queued with an error instead of silently dropping it. The UI names the exact setup/check steps and differentiates missing configuration, attempted calls, review, and validated rankings with no report. INV-5's previously submitted settings were copied into the private file after strict validation, without printing values; the key also remains in an old append-only review event, so it needs rotation.

## Reviewer-triggered model continuation (2026-11-24)

For the narrow case of a confirmed re-test followed by a **pre-network** `language model not configured` error and zero model calls, a saved human note now schedules one continuation, or an older saved note can be continued with a local button. The durable `awaiting_model_configuration` state waits for settings from the process environment (never from a reviewer note); the worker retries ranking from saved evidence, validates any returned proposal, and still never claims a diagnosis/report. Other review causes are not auto-retried. Existing INV-5 was not replayed from reviewer text; any credentials pasted into its note may be compromised and should be rotated. The UI and event stream mask key-like review notes.

## Unverified human review response (2026-11-24)

The local `/investigations/{id}` page now shows a response form for pending reviews: a named note keeps review open, or an explicit inconclusive decision closes it without asserting a cause. Each response is append-only and concurrency-guarded; the route requires a per-process CSRF token, loopback peer and host, and same-origin header when supplied. It is **not** an authenticated approval or an automated retry, and it must not be used on shared hosting. The trace distinguishes a model attempt from a sent/received call and shows validation events. Live INV-5 remains unmodified: confirmed re-test, `model_call_finished` error `language model not configured`, zero HTTP model calls, review pending and no verdict/report. See [agent/README.md](agent/README.md).

## Confirmed re-test → validated ranking handoff (2026-11-21)

The live queue now hands confirmed, final-data re-tests to `propose_ranking` with the saved checklist evidence and signal labels. Model unavailable/invalid/abstain moves the investigation to the read-only human-review queue; interrupted ranking attempts are not silently retried after restart. Validated rankings retain their order and audit events but stop `incomplete` because report/accepted diagnosis is not implemented. Unconfirmed re-tests never call the model. Direct evidence-only callers retain their former `collect` behavior. No live incident was altered or app restarted for this slice. Focused ranking/worker tests pass; see `docs/agent/README.md`.

## LLM-ranked workflow decision and first implementation slices (2026-11-21)

Neha approved the conservative High-confidence gate, an LLM-proposed (code-validated) cause order,
**human review** if the ranking fails or the model is unavailable, and **post-report questions** as part
of delivery. The approved direction and local-demo review limits are documented in
[agent/llm-ranked-workflow.md](agent/llm-ranked-workflow.md). This overrides the original Step 8
code-ranking design; do not treat the proposed steps as implemented. First slices: fixed the trace
heading regression in `test_console_foundation`, corrected stale re-test UI messaging, scoped inventory
checks to the affected category, added a pure typed ranking validation gate and enabled `rank_causes`
(and bounded hypothesis/check-request purposes) in the model client. A typed ranking validation
gate, conservative signal labeler (23 numeric/log signals; 7 text signals unavailable pending
extraction), model ranking request with validated handoff, read-only review queue and a separate
post-report question core now exist. The runner records checklist signal labels atomically (unrun
and text signals stay unavailable), but **does not call the LLM ranker or follow-up core**. No
human-review actions, accepted diagnoses, reports or follow-up question endpoints are live. Review
writes remain disabled. The latest broad non-owed run before label-runner integration passed
**1065 tests (162 deselected)**; focused label-runner tests passed after integration. A new broad
suite after integration is running in `/tmp/rca_labels_full_suite.log`. The live app has not been
restarted to load recent changes.
Neha chose to skip reviewer auth for the local demo: review writes must be loopback-only, visibly
unverified, CSRF/concurrency guarded and disabled on shared hosting. Do not call a demo display name
an authenticated approval.

## Step 0 checklist (plan chapter 10, "Done when")

- [x] Repository, `.gitignore`, `README.md`, `docs/deviations.md`
- [x] `uv sync` works from a clean checkout using the internal index (registry set in `pyproject.toml`)
- [x] Folder layout, one package per area
- [x] `core/constants.py` (7 causes, 14 monitors, 13 tools, 6 actions, limits, identifiers), `core/config.py`
- [x] `core/clock.py` with `FakeClock`; meta test that nothing else reads the system clock
- [x] `core/logging.py`; tests prove the key and a `Bearer` token are hidden (the start of EC-G3)
- [x] `rca --help` lists every command; stubs print "not built yet (step N)"
- [x] `rca start` brings up both programs; both `/healthz` answer; Ctrl-C stops both; no model variables means a banner, never a prompt
- [x] `rca setup-model` fetches the embedding model, verifies the hash, rejects a corrupted file (real download done; `MANIFEST.json` committed)
- [x] The CSS builds, built files committed, a hello page renders in the night theme with the footer
- [x] `tests/conftest.py` fixtures, `data/test-results.json` hook, `run_axe`, Playwright opens the hello page
- [x] Inventory copied to `tests/edge/inventory.toml`; `rca gen-edge-stubs` made 92 + 92 failing stubs; meta coverage test

## Step 1 checklist (plan chapter 11, "Done when")

- [x] All eleven spec files exist and load into typed models (`rca.core.spec`); the plan's "ten" is stale, its own table has eleven
- [x] `rca spec-check` passes (18 checks) and a table-driven test damages one file at a time to show each check can fail
- [x] `rca build-catalog` writes `catalog.db`: 10,000 products, 2,000 per category, 5,000 queries (150 / 850 / 4,000), volume shares 50 / 30 / 20
- [x] A rerun with the same seed gives an identical catalog (a content digest over every row is compared)
- [x] The traffic-weighted KPI from the segment factors is 9.100%; the latency sampler meets the quantile targets
- [x] The thirteen scripted incidents are written; each names a valid cause, slice, decoy, knobs inside their ranges and a full scenario card
- [x] About a fifth of the catalog is real: 17.8% of products and 19.2% of queries from ESCI and WANDS (`spec/seed/seed.json`, with `NOTICE.md`)

## Step 2 checklist (plan chapter 12, "Done when")

- [x] Ranking is deterministic (same inputs, same list); CL-01's weights lower quality by about 24% on the real catalog; a search costs about 0.03 ms
- [x] An unavailable item is demoted and cannot be added to the cart (`add_to_cart`, the storefront button, `POST /shop/event` answers 409)
- [x] Six admin fix routes and six `/reapply` routes: idempotent, `409` with both values when `expected_current` is stale, one change-log row each by `remediation:<approver>` (52 tests)
- [x] `rca inject CL-01` (and each of the 13 incidents) changes the state, writes the change-log rows a real team would, writes the truth, and `rca inject --reset` restores the baseline
- [x] Import boundary: a scanner (`tests/boundary.py`) finds nothing in the real tree and finds every one of seven deliberate breaches; EC-G1's step 2 half is implemented
- [x] Storefront (`/store`): search, results with price, promotion and availability, product page, add to cart, `POST /shop/event`, live funnel with the latest bucket marked provisional; embeddable (no frame-blocking header)
- [x] Browser checks: a whole shopping trip makes no request outside the machine; axe finds no serious WCAG 2.2 AA violation on the three pages; usable by keyboard
- [x] A transient fault ends itself (the operator schedules the recovery in the truth store and a 1 s tick in the app runs it)
- [x] The truth is a separate database (`truth.db`); nothing published (change log, artifacts, config versions) contains a truth id, a cause id or a forbidden word

Where things are: the shop's state is `rca/shop/world.py` (every change goes through one method and writes a change-log row);
the search service `shop/search.py`; the admin API `shop/admin.py`; the knobs `simulator/faults.py` (plan, then run); text artifacts
`shop/artifacts.py`; the operator `shop/operator.py` with routes in `shop/operator_api.py`; the truth store `truth/store.py`; the
published side `telemetry/changelog.py`; the storefront `shop/storefront.py`, `shop/events.py`, `shop/templates/`, `shop/static/`.

## Step 3 checklist (plan chapter 13, "Done when")

Built in milestones; each is committed. Update this list as each one lands.

- [x] **M1a, the behaviour model** (`src/rca/simulator/behaviour.py`, `tests/unit/test_behaviour.py`): plain functions for scalars or
  numpy arrays; per-cell chances solved so the baseline reproduces `ShopSpec.cell_rates` exactly; `StateTables` (what every query
  shows in a given state) for the backfill; spec gained the think times, search-count and cap parameters; `spec/calibration.toml` is
  optional (defaults until `rca calibrate` writes it).
- [x] **M1b, the telemetry store** (`src/rca/telemetry/schema.py`, `aggregates.py`, `reader.py`, `src/rca/kpi.py`): `minute_agg`,
  `lat_hist`, `item_hour`, `availability_hourly`, `price_history`, `logs_sample`, `ingest_status`, `meta`; WAL; `is_final`;
  read-only reader tested from a second process while the world writes; `snapshot`; `rca kpi --monitor all --last 12`.
- [x] **M2, the live simulator** (`src/rca/shop/recorder.py`, `shopping.py`, `shopper_api.py`, `src/rca/simulator/live.py`; tests
  `test_recorder.py`, `test_shopper_api.py`, `test_live_simulator.py`, `test_world_live.py`): the shop's routes record events into
  `Aggregates`; sessions are tasks calling the shop over HTTP; `POST /operator/simulator/pause`; hourly availability and price
  snapshots; `logs_sample`; the storefront now goes through the same operations. Measured: with no tuning the live path gave a
  click share of 64.7%, cart per click 14.0% and KPI 9.07% over 20,800 sessions (targets 65%, 14%, 9.1%); a real `rca start` used
  about 8% CPU. The checkout start rate came out 3 points low (51.8% against 55%): that is M4's `checkout_start_scale`.
- [x] **M3, the backfill** (`rca backfill`; `src/rca/backfill.py`, `src/rca/simulator/backfill.py`, `history.py`; tests
  `test_backfill_engine.py`, `test_backfill_cli.py`, `test_backfill_parity.py`): the same behaviour functions, vectorised one clock
  hour at a time; a fixed seed gives identical tables. The week's change log (promotions, deploys, releases, 336 feed runs, the ranker
  versions inside the history) is written with it. `rca start --backfill-if-needed` exists, and the world warns on start if the
  history is short. **Seven days (5.6 million sessions) take 14 seconds** and a 56 MB file (the plan allowed 30 minutes and
  hundreds of MB).
  - Seven-day baseline: click share 64.88% (target 65 +/- 0.5), cart per click 14.12% (14 +/- 0.5), KPI 9.164% (9.1 +/- 0.2),
    843 timeouts in 5.6 million searches, checkout start 52.5% (M4 tunes it to 55%), completion 88.0%.
  - Parity (15 tests, the same 2 hours both ways): per-slice rates within 3.5 standard errors, mix within 2 points, p50/p95/p99
    within 10%.
  - Power check by mutation: a backfill with carts 6% or 15% too likely, or clicks 8% too likely, fails the parity tests. A bias
    below about 5% does not (the live side has only about 10,000 sessions), which is why M4 also calibrates the backfill's baseline
    at 5.6 million sessions. A one-off larger check (33,000 live sessions against 333,000 backfilled) put every comparison within
    1.3 standard errors. Watch-item: live sat slightly below backfill on KPI in two independent runs (each within noise).
- [x] **M4, calibration** (`rca calibrate`; `src/rca/calibrate.py`, `src/rca/calibration/measure.py` and `solve.py`,
  `src/rca/simulator/timeline.py`; tests `test_timeline.py`, `test_calibration_solve.py`, `test_calibration.py`): **17 of 17 checks on
  target.** The full table is `docs/calibration.md`, regenerated by the command.
  - How it measures: each incident is injected through the real operator at hour 1 of a three-hour simulated run and compared with a
    control that has the same random seed; the drop is over the sessions that began during the fault. A whole table takes 26 seconds.
  - Written to `spec/calibration.toml`: `checkout_start_scale` 1.0564 (a simulated day's start rate 54.95%, target 55), and the
    sensitivities `relevance_exponent` 4 (from 1.5), `patience_scale_ms` 400 (from 600), `delivery_fee_sensitivity` 1.65 (from 1.0).
    `price_elasticity` kept its 1.5. All simulators read the sensitivities through `Spec.behaviour`.
  - Baseline over a simulated day: click share 64.86% (target 65 +/- 0.5), cart per click 14.12% (14 +/- 0.5), KPI 9.16% (9.1 +/- 0.2).
  - Incidents (drop in the basis the incident names; target within 3 points): CL-01 50.2%, CL-02 35.5% (slice), CL-03 26.0% (27),
    CL-04 35.2% (slice), CL-05 49.9%, CL-06 35.2%, CL-07 34.3%, CL-08 25.3%, CL-10 30.3%, CL-11 12.0%, CL-12 completion 24.9% (25),
    CL-13 start 20.5% (20) and completion 10.0% (10). CL-09 28.2% (30).
  - Footprints are asserted from the thresholds the specification gives each cause's signals (ranking: click share down at least
    10%, cart per click within 8%; and so on), at the calibrated knobs. Each single cause bites at a different stage.
  - **Knob changes** (checklist.toml; the cards' text was updated with them): CL-01 `popularity_weight` 2.0 to 2.9; CL-02
    `unavailable_share` 0.45 to 0.84; CL-04 `price_multiplier` 1.30 to 1.35; CL-06 popularity 1.0 to 1.3 and inventory 0.45 to 0.85;
    CL-07 `slowdown_factor` 3.0 to 3.6; CL-08 `cart_factor` 0.4 to 0.25; CL-10 `slowdown_factor` 4.0 to 3.5; CL-11 popularity 0.6 to
    1.1; CL-12 `primary_failure_share` 0.30 to 0.29; CL-13 gained `delivery_fee` 8 (the causes file says scripted delivery incidents
    use a fee of 8 to 12). `causes.toml`: the inventory knob's range is now 0.05 to 0.90 (was 0.60), and its reachable effect "10 to
    40%" (was 50%), which is what the ranker's out-of-stock demotion allows.
  - **Decided by the owner:** `target_kpi_drop` is measured in the faulty slice for CL-02 and CL-04 ("about 35% there") and across
    the shop for CL-03, CL-08 and CL-09 ("overall"). It is the new `target_basis` field of an incident.
  - **CL-09 resolved (owner chose to widen the slice):** its slice is now apparel, toys and home (65% of sessions) at
    `unavailable_share` 0.90, which gives a 28.2% overall KPI drop against 30% (within the 3 points; exactly 30% needs 0.914, outside the
    knob's range). With only apparel and toys (35% of sessions) it would have needed 99% unavailable. The title and card text follow.
    The test is a plain test now, not an `xfail`, and `rca calibrate` exits 0.
  - **Owed to step 4:** CL-10's duration (10 minutes) is kept; the plan says to choose it so the transient alert fires and recovers
    before the re-test settles, and that timing comes from step 4's detector.
  - `rca calibrate --resolve` re-derives the three sensitivities from their anchor incidents without being told them (101 seconds):
    patience 395 (committed 400), relevance exponent 3.84 (4.0), delivery fee sensitivity 1.55 (1.65), each within the solver's
    tolerance, so the committed calibration is reproducible. It was checked once by hand and is not part of the test suite (too slow).
- [ ] Docs: deviations, the parity result, and the calibration table.

## Step 4 checklist (plan chapter 14, "Done when")

Built in milestones; each is committed. Step 3 is complete (17 of 17 calibration checks, `rca calibrate` exits 0).

- [x] **D1, the detector engine** (`src/rca/detector/`: `cusum.py`, `monitors.py`, `data.py`, `baseline.py`, `engine.py`; tests
  `test_cusum.py`, `test_detector_engine.py`, helper `tests/telemetry_fixture.py`): the 14 monitors (names from `rca.core.constants`);
  CUSUM with hand-checked sums; the 7-day same-hour baseline leaving out missing buckets and known incident windows; final buckets
  only (a KPI bucket final five minutes after it closes, a stage bucket at its end); missing means unknown and never zero; more than 20%
  of the last hour missing suppresses the monitor (an alarm raised while suppressed is held back, not lost); under 7 days of history
  every monitor says "learning"; fewer than 30 in the denominator says "insufficient data (n sessions|events)"; a restarted engine
  replays 48 hours and reaches the same alarms as one that watched all along. Until `rca tune-detector` writes k and h, the engine
  uses the design formulas (k from a 20% drop, h from 12 weeks between false alarms by the Siegmund approximation).
- [x] **D2, `rca tune-detector`** (`src/rca/detector/model.py`, `tune.py`, `report.py`, `src/rca/tune_detector.py`; tests
  `test_detector_model.py`, `test_tune_detector.py`, `tests/integration/test_detector_real_history.py`; results in
  `docs/detector-tuning.md`, the thresholds in `spec/thresholds.toml` under a generated block, the JSON in `data/reports/`): a model of
  the shop's counts (cell shares and rates, daily rhythm, the 7-day same-hour baseline estimated from the same data, and the timing of
  events) vectorised over lanes; k from the drop to catch, h solved per monitor from 24 independent 12-week fault-free paths, a fresh
  set of 24 paths to verify, and a delay table from step drops on top of each path's own baseline. The vectorised CUSUM is tested to
  give exactly the alarms of the live scalar one.
  - **False alarms with no fault: median 15, mean 15.2, range 7 to 24 in 12 weeks** across the 14 monitors (budget 6 to 20, met;
    88% of single 12-week runs are inside it, the rest by chance). The count is the median of 24 runs, not one draw: one run's count is
    Poisson, so a single draw of 23 says nothing about the tuning.
  - **Delays match decision D7** once the five-minute finality wait is added. Median minutes for 20 / 30 / 50% drops: whole shop 15 / 12
    / 10 (D7: 15 / 10 / 10), web 25 / 16 / 12 (25 / 15 / 12), home 31 / 20 / 14 (30 / 20 / 15), apparel 41 / 24 / 16 (35 / 25 / 15), toys
    79 / 45 / 27 (75 / 45 / 25). A whole-shop 50% drop alerts in 10 minutes, as the demo needs.
  - **A fault confined to one slice is found by that slice's monitor** while the whole shop barely moves: apparel at 50% alerts in 16
    minutes on its own monitor (the whole shop needs 34); toys at 50% in 27 minutes, found essentially every time by the toys monitor
    and only 26% of the time by the whole shop.
  - **A real-history check changed the design.** The first tuning used a plain binomial model and looked fine. Run on 14 days of
    real simulated, fault-free history, the checkout *stage* monitors raised dozens of false alarms (the KPI monitors were fine). The
    measured spread of the score was 1.00 for every KPI monitor but **1.17 for checkout start and 2.08 for completion**, with strong
    negative autocorrelation (-0.40). Cause: a stage count is counted in the bucket where the event happens, an order follows its
    checkout by about a minute, so about a quarter of each bucket's orders come from checkouts of the bucket before. The model now
    carries that timing (lags from the specification's think times, stages chained as thinnings of each other) and agrees with the
    simulator on the spread (1.173 against 1.169, 2.082 against 2.080), the autocorrelation and the correlation between stages. Each
    monitor's score is divided by its measured `scale` (1.00 for the KPI monitors); k and h are tuned on the standardised score. On
    the real history the tuned detector then gave 3 alarms in 14 days (the model expects 2.3) and no stage alarm.
  - Stage detection is slower than the binomial back-of-envelope in the amendment promised: completion takes 25 / 11 / 8 / 6 minutes
    for 10 / 20 / 30 / 50% drops (it claimed 14 / 7 / 5 / 4); start takes 33 / 14 / 10 / 7. A 25% payment fault (CL-12) is still found
    in about nine minutes.
  - The engine handles a day of real history in 1.2 seconds, so a 48-hour restart replay costs about 2.5 seconds.
- [x] **D3, the incident store and the detector loop** (`src/rca/detector/store.py`, `incidents.py`, `loop.py`, `service.py`; tests
  `test_incidents.py`, `test_detector_loop.py`): `investigator.db` with `incidents`, `incident_alarms` (unique on monitor and bucket),
  `reports` and an append-only `events` log (triggers refuse to change or delete it). Grouping in the plan's order: the same monitor on
  an open incident is added quietly; an alarm or report within 15 minutes of an open incident's last activity merges ("slice X
  added"); otherwise a new incident, "related to N" if that monitor was in one closed within 2 hours; an incident closes after 30
  quiet minutes. Alarms already stored are recognised on a restart, so a replay repeats nothing. Grouping decisions take SQLite's
  write lock first, so threads or processes cannot both find "no incident" (the test fails 3 of 3 without it).
- [x] **D4, the report form and the API** (`reports.py`, `console/incident_api.py`, `console/app.py`): `POST /api/reports`,
  `GET /api/incidents`, `/api/incidents/{id}`, `/api/events?after=`, `/api/monitors`. The form returns every problem at once (422,
  nothing created), a repeated key returns the same incident (200 instead of 201). 39 form-rule tests, 21 API tests.
- [x] **D5, timing and CL-10**: the timing test (the trigger bucket alerts the second it becomes final, bucket k+1 five minutes later;
  and changing `reader.settling_minutes` moves the detector with it), end-to-end runs on the **real simulator** with faults injected
  through the real operator (`tests/live_fault.py`, `test_detector_live_faults.py`): CL-05 (about 50% of the whole shop) alerts in
  about 10 minutes; CL-02 (apparel only) is found by the apparel monitor with the other categories quiet; CL-10 alerts after the dip
  at every phase of the 5-minute grid.
  - **CL-10 changed** (details in `docs/deviations.md`): five minutes, begins on a bucket boundary, slowdown 4.0 (target 36%).
    Measured over 20 seeds each on the real simulator: a ten-minute dip never works (the first bucket alerts and the second is still
    in the dip, so the re-test would confirm it); begun mid-bucket a five-minute dip is missed half the time; aligned, it is caught 17
    of 20 at 3.5x (30%) and 20 of 20 at 4.0x (36%), and the bucket after the trigger is clean noise either way (mean -0.04, sd 0.95).
    `rca calibrate --check`: 17 of 17 on target.
  - **Live run** (the real programs on the real clock, `rca start`, then `rca inject CL-05` at 06:46:19 UTC): incident #1 appeared at
    06:55:00 UTC, 9 minutes after the injection and the moment the first affected bucket became final. Estimated onset 06:45, slices
    all + device:web + query:head merged into one incident (one `incident_opened`, two `slice_added`), and a human report for toys
    sent a minute later joined it (event 4) instead of opening a second. All 14 monitors were `ok` before the injection, and the
    programs stopped cleanly on Ctrl-C. (Reproduce: `/tmp/live_run.sh` is throwaway; the steps are backfill 8 days, start, inject.)
- [x] Edge cases: EC-A1, A2, A5, A6, A7, A8, A9 and EC-H1, H2, H3, H4, H6, H8 are step 4's and their server-side tests pass (their browser twins stay owed for step 10); EC-A3, A4, H5 and H7 are marked step 8 in
  the inventory (they involve a running investigation), so only their grouping side is built here and the stubs stay owed.

## Test commands

- `uv run pytest -m "not owed"`: everything built (844 tests at the end of step 4; all green, about 10 minutes, most of it the
  real-simulator and calibration tests; `tests/unit` alone takes about a minute).
- `uv run pytest`: also the 183 edge-case stubs that fail on purpose (they shrink as step 12 and the earlier steps implement them; EC-G1's edge test is done, its browser flavour waits for the console in step 8).
- `uv run ruff check src tests`: must be clean.

## Open decisions that affect later steps

- **Text use case (UC2): decided 2026-11-15, build it.** The owner said "build the text use case, we can make changes later".
  The 2026-11-14 test showed Qwen finds the right cause in text but flags decoys, so it is built **with the safeguards that test
  pointed to**: (1) a text finding counts only if its cause's home stage is one that code saw fall (stage gate), (2) a finding must
  appear in two calls with the snippet order reversed (two-call agreement), (3) text alone caps a cause at Medium, and (4) a
  `traffic_mix` finding needs the mix-versus-rate signal to support it (it has no home stage). Re-test on fresh cases in step 8
  and report the result in step 11. The owner can still narrow it to a hint or drop it later.

## Step 6 pilot (2026-11-16; NOT an accepted milestone)

- `corpus/records/scripted/` contains 450 **synthetic, programmatically drafted** past cases and `corpus/reference/`
  contains 23 generated reference documents; `corpus/handwritten/TEMPLATE.md` explains the required 50 genuinely
  team-written records. `corpus/PROVENANCE.md` and `corpus/REVIEW.md` explicitly say no human review has happened.
- `uv run rca build-corpus --check --allow-incomplete` passes the automated checker on the current pilot. Without the
  explicit `--allow-incomplete`, the acceptance check fails on **50 missing team-authored records** as intended.
  `uv run rca build-corpus --allow-incomplete` builds `data/corpus.db` (ignored, rebuildable); the pinned local BGE
  embedding files are present and verified. Search is dated, read-only and uses FTS5 + vectors + reciprocal-rank fusion.
  `uv run rca build-corpus --review-pack data/reports/corpus-review-pack.md` prepares a deterministic 23-reference +
  45-record packet; the packet is not a completed human review.
- 50 scripted leave-one-out cases (seed 42; corpus version `edfe41c0…`): keyword hit@3 **0.68**, hit@5 **0.74**; vector **0.70/0.72**;
  hybrid **0.72/0.74**. Handwritten hit rates are **unavailable**, NOT zero or imputed: zero independent cases exist.
  See `data/reports/retrieval-eval.json` (rebuild with `uv run python -m rca.rag.evaluate`). The scripted
  hit@5 of 0.74 does **not** demonstrate hybrid improvement over keyword or generalization to unseen writing.
- Verification: `uv run pytest -m 'not owed' -q` passed **977 tests, 162 deselected**; Ruff and
  `uv run rca spec-check` (18/18) pass. The 50 named retrieval cases use a small synthetic fixture and do not
  replace a real hand-written-case hit-rate evaluation. The corpus is a pilot until 50 independent records arrive,
  all 23 references plus ~45 records receive a recorded team review, and full acceptance is verified. Past incidents remain hints, not live evidence.

## Step 7 offline gateway (2026-11-16; live model NOT verified)

- `src/rca/llm/{client,gateway,prompt}.py` implements the single OpenAI-compatible HTTP door, FIFO model queue,
  bounded 429/timeout/network retries, purpose-specific token limits, deterministic seeds, JSON-schema validation,
  safe error reasons, health cache, streamed completion, prompt fitting and a 12-attempt budget. `CallLog` writes
  metadata only to `llm_calls` in the investigator SQLite database; `tests/doubles/fake_llm.py` is the stand-in.
- Verification: 14 focused gateway tests, the clock meta-test, Ruff and `rca spec-check` (18/18) pass.
  The full non-owed suite reached **990 passed, 162 deselected, 1 failure**: the existing launcher process-kill
  integration test timed out, then passed in isolation (all 3 launcher tests). Do not call the full suite green yet.
- No live endpoint credentials were configured or used during this build. Streaming callback currently publishes
  the validated/stripped final text after the stream ends, not incremental quarter-second chunks: follow up before
  declaring live streaming acceptance. Step 8 must wire lifecycle/events and the PID marker; step 11 handles eval exclusion.
  See `docs/llm/README.md`. The missing 50 human-authored records and review keep step 6 in pilot state.

## Step 8 foundation (in progress; no diagnostic verdict)

- `src/rca/agent/checklist.py` reads seven ordered runbooks and refuses a runbook/spec signal mismatch; tool
  arguments are validated by each registered tool's Pydantic model and identical calls are merged. The code
  skips version-dependent comparisons until published ranker versions are selected and skips text until the
  extraction safety checks exist. `without_rag` omits historical hints for the fixed baseline.
- `src/rca/agent/store.py` persists investigations, append-only events, evidence and finished-step checkpoints.
  `runner.collect` runs the deterministic evidence-only subset on published telemetry; it returns **incomplete**
  with no cause, no explanation and no report. Label evaluation, re-test, settling, queueing and the complete
  resumable state machine remain to build. See `docs/agent/README.md`.

## Long-running detector alarm recovery (2026-11-19)

Live CL-05 was reset without deleting demo history. After a fully healthy final bucket, conversion returned to
8.84% with zero timeouts. The old alert did not close: the unbounded one-sided CUSUM had accumulated
~1,403 points over a long fault, requiring at least 837 healthy five-minute buckets just to clear.
The live CUSUM and the vectorized detector-tuning model now cap the score at the configured alarm
threshold *after* the first crossing; the pre-alarm detection rule and alarm-onset score are unchanged. This bounds the recovery time after
long faults; the existing 30-minute quiet rule still controls incident closure. A unit regression
tests 300 faulty buckets followed by normal buckets. Restart the investigator to replay history
under the corrected rule; never rewrite the existing incident/evidence to simulate a closure.

The first replay showed scores clearing, but subsequent live simulator load produced sparse telemetry
and data-gap suppression after 10:55 UTC. At 12:40 UTC, four KPI monitors were still in alarm
internally despite being *suppressed* on screen; the detector correctly did not close incident 1.
Do not inject CL-02 into this state: its apparel alarm would merge into incident 1. The full non-owed
suite first found a tuner/live CUSUM parity failure (525 passed before stopping); after the
vectorized cap fix, 90 focused detector tests passed. Full-suite rerun still owed. The live
simulator resumed full traffic at 12:36 UTC, but the detector was still showing 14 data-gap
suppressed monitors at 12:43 UTC and incident 1 remained `waiting`. Allow fully populated final
buckets to pass and check all monitors truly cleared plus the 30-minute quiet rule before injecting
a new fault. Do not mistake `suppressed` for `ok` or force a closure by editing SQLite.

### Live data-gap follow-up (2026-11-19)

The missing minutes aligned with macOS clamshell sleep and maintenance dark wakes (`pmset -g log`):
11:01–12:34 UTC had recurring 8–18-minute gaps; 12:58–14:26 UTC contained an 88-minute gap.
The app's writer kept flushing when awake, but a sleeping laptop cannot run shoppers. The
`_flush_forever` loop now warns if a wake-up is over 60 seconds late, naming host sleep/stalls and
explicitly refusing to reconstruct missing shoppers. Keep the host awake for an unattended live demo
(e.g. run `caffeinate -dims uv run rca start` on macOS with the lid open; lid closure can still force
sleep). Do not backfill these gaps as healthy traffic: the detector must keep marking them unknown.
After continuous live traffic resumed, all 14 monitors were `ok` at 18:27 UTC with a final bucket
at 18:15, and incident 1 closed naturally at 13:30 UTC. The earlier warning not to inject CL-02
applied only while the incident was open. No new fault was injected as part of this follow-up.

## Detector data-gap recovery (2026-11-21)

After a restart, missing pre-start buckets made the last-hour suppression rule hold back healthy
live buckets until almost an hour had passed. The detector now keeps that rule for missing or
intermittent data, but lifts suppression after **two consecutive complete, final five-minute
buckets** with adequate counts and a baseline. No old bucket is filled or relabeled; the first
complete bucket still cannot alert while suppression is active. The second may alert using only
observed counts. A new missing bucket resets the consecutive-complete streak. Session-attributed
KPI buckets still settle for five minutes after their end. Regression tests cover both a fault
starting during a gap and a replay following a long gap. Restart the investigator to pick up the
new detector code; do not edit live SQLite state to skip the safety checks.

## Post-trigger re-test slice (2026-11-21)

The evidence-only runner now re-tests detector incidents on complete, final post-trigger buckets,
using the same primary monitor and baseline variance as the detector. The first bucket cannot be
the trigger bucket; missing data, no baseline and insufficient observations never count as recovery.
The worker waits (durably) for final data, resumes without replaying tool calls and stops after a
10-minute investigation deadline. It records the re-test result in the event trace, but still ends
`incomplete` with **no diagnosis or report**: labeling, code-owned levels/verdict, text checks,
validated model explanation and human-report re-tests are outstanding. Previous stored results stay
unchanged. The active app must restart to pick up this code.

## Investigation trace readability (2026-11-21)

The investigation detail page now shows outcome, recorded tool/LLM call counts (including explicit
"no LLM call was made" for evidence-only runs), and a card per recorded event. Each tool result
pairs with its matching persisted call, so the exact tool, check signals, timestamp, status and
summary appear once; full arguments and data remain expandable. Historical duplicate start labels
and invalid tool arguments remain visible rather than being corrected or presented as a diagnosis.

## Investigation detail visibility (2026-11-19)

The read-only investigation page now renders the *stored* tool name, signals, status, summary,
arguments, numbers and result data (collapsed with native `<details>`). Invalid arguments in the
historical `INV-1` are shown as errors, not treated as evidence of a cause. The last `incomplete`
event shows its explicit reason. The follow-up input is disabled with the explanation that questions
require a validated report; the post-report follow-up planner, tool checks, answer validation and
notes from step 8 part 2 are still missing. Do not enable a fake answer box before those exist.

## Live checklist argument defect (2026-11-19)

The first live `INV-1` evidence run completed `incomplete` with 11 records, but most tools
returned invalid-arguments errors: `checklist.plan` looked up every call using the last loop key.
The lookup now uses each call's own validated key; unit and integration tests assert per-tool
arguments and reject invalid-arguments results. The existing `INV-1` evidence is retained as
historical failed collection, not rewritten, diagnosed or silently retried. Future queued
investigations use the corrected checklist.

## Evidence-only worker wired (2026-11-19)

The queue watcher now consumes oldest queued incidents sequentially via a background worker thread,
collects the code-owned read-only checklist (up to 20 tools), persists evidence and checkpoints, then
marks the result `incomplete` explicitly. Interrupted work can resume from persisted evidence, but the
full step-8 state machine and post-trigger re-test are not implemented. No diagnosis, report, approved
remediation or fix is produced. Demo mode queues only (Start button not built).

## Investigation queue handoff (2026-11-19)

Detector incidents previously stayed `waiting` forever because the evidence-only step-8 collector was not
wired to the incident queue. On startup and every 30 seconds, the investigator now durably records each waiting
incident once as an `INV-{incident id}` entry, including incidents found on replay after restart. The page
explicitly marks these "Queued — not yet running". Legacy queued records emitted an inaccurate
`investigation_started` event; the page renders that historical event as queued, while new rows emit
`investigation_queued`. A fresh injection cannot force a new investigation while the old one is
queued: detection may merge new alarms into the existing open incident. This is **not** automated tool execution, diagnosis or a
completed step-8 state machine. Restart `rca start` to load the queue watcher; it must not delete the existing
incident or alter its state.

## Live demo schema fix (2026-11-18)

On a real `rca start`, the step-8 investigation store created `events` before the detector opened its
own `events` table in the same `investigator.db`. Detector ticks then failed with `table events has
no column named ts`; `/api/incidents` remained empty despite alarms in `/api/monitors`.
`InvestigationStore` now uses `investigation_events` and renames the legacy table on the next startup,
retaining any investigation event rows. Regression tests cover both store initialization orders and
migration. **Restart the running `rca start` process with Ctrl-C and start it again** to load the fix;
old running processes keep the previous Python code. Do not delete `data/` or reinject until checking
`/api/incidents`: detector replay may now generate the original incident from existing telemetry.

## Steps 9 and 10 foundations (NOT accepted milestones)

- `src/rca/remediation/plan.py` can construct and hash a catalog-only plan from a *supplied* confirmed report,
  verified-active flags and published-state targets. It does not itself verify that report or shop state. The
  append-only `audit_log` rejects UPDATE/DELETE. No plan is exposed or executable: approval, locking, feedback,
  execution and undo are **not built**. See `docs/remediation/README.md`.
- `src/rca/console/investigations.py` serves read-only investigation list/detail pages and stored-event SSE with
  replay by `Last-Event-ID`. It does not present a verdict or plan; remaining screens, HTMX fragments, charts,
  accessibility browser checks and replay recordings are pending. See `docs/console/README.md`.
- Verification: `uv run pytest -m 'not owed' -q` passed **1007 tests, 162 deselected**; Ruff and
  `uv run rca spec-check` (18/18) pass. Step 8 still lacks the code-owned label/re-test/verdict and a validated
  report. That blocks safe approval and execution. Do not call steps 9 or 10 done or treat an evidence-only
  trace as a diagnosis.

## Notes for whoever continues

- **Step 5 hand-off (2026-11-16, verified):** `src/rca/tools/` holds the shared frame and all 13 registered names;
  `tests/tools_fixture.py` and focused unit, integration and edge tests exercise the evidence. `uv run rca spec-check`
  passed **18/18**, comparing registered names and evidence fields against tools.toml.
  All 13 names register. CL-01's real-simulator funnel footprint and full-catalog replay now have tests. Checkout now
  publishes count-only route/code/fee observations for live sessions; older history has no such dimensions and the tool must
  qualify unavailable comparisons. `tools/menu.py` exists; it accepts the same signal labeller as the checklist will use in
  step 8, so label parity is testable without inventing a second labeller. Step 6 wired `search_docs` to dated
  hybrid retrieval; `search_evidence_text` remains a distinct keyword search over published live artifacts.
  The menu and checklist will share their real label evaluator in step 8 (not yet implemented).
  The first full run exposed a published-table boundary assertion that needed the new count-only checkout table. After
  fixing it, `uv run pytest -m 'not owed' -q` passed **897 tests, 162 deselected**; the focused step-5 suite passed **53**,
  Ruff passed and `uv run rca spec-check` passed 18/18. The generated CL-01 simulator funnel test passes.
  EC-B5's investigation-level verdict and checklist signal labels are step-8 work, not fabricated in step-5 tool tests. The 3-page proposal PDF was found at
  `~/Downloads/Autonomous_RCA_Project_Proposal_6_Weeks.pdf` and read using macOS PDFKit. It calls for hybrid retrieval
  over runbooks, incident reports, architecture and config documents; tool outputs are evidence, not automatically RAG.
  Step 5 is verified; continue with step 6's corpus and retrieval while retaining the listed step-8 obligations.
- **For step 5 (the tools) and step 8 (the investigator):**
  - Read the incident through `IncidentService` / the `/api/incidents` routes, never the detector's tables directly. An incident's
    `alarms` carry each monitor's onset and `alert_time`; the incident's onset is the earliest of them and can sit up to ~45 minutes
    early when a noisy small slice alarms first, so treat it as a hint, not a measurement (see `docs/deviations.md`).
  - Finality: only `reader.final_at`, `is_final`, `last_final_end` and `settling_minutes` decide what is final. Do not recompute it.
  - Alert bucket k is final at T_alert; the re-test reads bucket k+1, final five minutes later (`LIMITS.bucket_minutes`).
  - A small slice can legitimately never alarm. The human report is how those become incidents, and `source` says which it was.
  - The monitors endpoint reports `learning`, `unknown (insufficient data)` and `suppressed (data gap)` with their reasons; step 8's
    evidence labels (Low/Insufficient) should read these, not re-derive them.
  - EC-A3, A4, H5 and H7 involve a running investigation; their stubs stay owed until step 8.
- **Where the time goes in tests:** the real-history and live-fault tests build a 12-day history and run the real simulator (about 25
  seconds of setup each, shared per session); keep new tests off them unless they need the real thing.
- **Throwaway helpers are not committed** (`/tmp/...`). The live end-to-end run is: `rca backfill --days 8`, `rca start`, wait two
  minutes, `rca inject CL-05`, poll `GET /api/incidents`.

- The plan's step 1 owns `spec/` (the single source of truth). Do not hard-code spec values in code.
- Keep every file under 600 lines. Never call the system clock outside `core/clock.py` (a test enforces it).
- Library versions are whatever `uv.lock` holds (the latest patch releases on 2026-11-15; see `docs/deviations.md`).
