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
