Every time the build departs from the plan, add a dated entry with the reason.

## 2026-11-15, step 0

- **`.gitignore` keeps `models/**` out of git but lets `MANIFEST.json` through.** The plan lists `models/` as ignored and also says to commit the manifest that lives inside it; git cannot re-include a file under an ignored folder, so the pattern is `models/**`, `!models/**/`, `!models/**/MANIFEST.json`.
- **The internal package registry is set in `pyproject.toml`** (`[[tool.uv.index]]` and `allow-insecure-host`), not only passed as flags. The plan says to use the flags every time; putting them in the file makes a plain `uv sync` work from a clean checkout, which the step's done-when list requires. The values are the ones in chapter 2.
- **Library versions are the latest patch releases the registry offered on 2026-11-15**, which are a little newer than the
  versions listed in chapter 2 (for example fastapi 0.163.0 instead of 0.162.5, onnxruntime 1.32.0 instead of 1.31.1,
  playwright 1.65.2 instead of 1.65.1). The plan says to pin what is actually installed; `uv.lock` does that.
