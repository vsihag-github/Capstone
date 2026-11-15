Every time the build departs from the plan, add a dated entry with the reason.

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
