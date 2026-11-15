# Build progress (read this first when resuming)

The plan is `~/IdeaProjects/rca-capstone-plan/build-plan/build-plan.html` (source: `build-plan/src/*.md`). Decisions are in
`~/IdeaProjects/rca-capstone-plan/decisions/` (A1 is the latest amendment and wins over older decisions). This file says
where the build stands. Update it at every milestone, in the same commit as the work.

## How to resume

1. `git log --oneline | head` and `git status` to see the last milestone.
2. `uv sync` then `uv run pytest -m "not owed"` (everything built must be green) and `uv run ruff check src tests`.
3. Find the first unchecked item below and carry on. Record any departure from the plan in `docs/deviations.md`.
4. Commit at each milestone with a message that names the step.

## Step status

| Step | What | Status |
|---|---|---|
| 0 | Project setup | **done** (see checklist below) |
| 1 | Shop specification | **done** (see checklist below) |
| 2 | The shop | not started |
| 3 | Shoppers, telemetry, history | not started |
| 4 | Detector and incidents | not started |
| 5 | Investigation tools (13) | not started |
| 6 | Corpus and retrieval | not started |
| 7 | Model gateway | not started |
| 8 | The investigator | not started |
| 9 | Remediation | not started |
| 10 | The console | not started |
| 11 | Evaluation harness | not started |
| 12 | Proof of the 92 edge cases | not started |
| 13 | Demo readiness | not started |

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

## Test commands

- `uv run pytest -m "not owed"`: everything built (198 tests at the end of step 1; all green, about 35 seconds).
- `uv run pytest`: also the 184 edge-case stubs that fail on purpose (they shrink as step 12 and the earlier steps implement them).
- `uv run ruff check src tests`: must be clean.

## Open decisions that affect later steps

- **Text use case (UC2): decided 2026-11-15, build it.** The owner said "build the text use case, we can make changes later".
  The 2026-11-14 test showed Qwen finds the right cause in text but flags decoys, so it is built **with the safeguards that test
  pointed to**: (1) a text finding counts only if its cause's home stage is one that code saw fall (stage gate), (2) a finding must
  appear in two calls with the snippet order reversed (two-call agreement), (3) text alone caps a cause at Medium, and (4) a
  `traffic_mix` finding needs the mix-versus-rate signal to support it (it has no home stage). Re-test on fresh cases in step 8
  and report the result in step 11. The owner can still narrow it to a hint or drop it later.

## Notes for whoever continues

- The plan's step 1 owns `spec/` (the single source of truth). Do not hard-code spec values in code.
- Keep every file under 600 lines. Never call the system clock outside `core/clock.py` (a test enforces it).
- Library versions are whatever `uv.lock` holds (the latest patch releases on 2026-11-15; see `docs/deviations.md`).
