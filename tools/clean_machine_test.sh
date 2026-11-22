#!/usr/bin/env bash
# Clean-machine check: clone the branch into an empty folder, install from the lock file only, lint, run the unit tests, and (if Docker
# is available) validate the compose file and build the image. Needs network access to public PyPI. Uses no keys and reads no .env.
# Usage: tools/clean_machine_test.sh [branch]   (default: the current branch of this checkout)
set -euo pipefail
BRANCH="${1:-$(git rev-parse --abbrev-ref HEAD)}"
ORIGIN="$(git rev-parse --show-toplevel)"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
git clone --quiet --branch "$BRANCH" --single-branch "$ORIGIN" "$WORK/repo"
cd "$WORK/repo"
test ! -e .env || { echo "FAIL: .env is tracked in git"; exit 1; }
echo "== install from the lock file (public PyPI)"
uv sync --locked --group ui
echo "== lint"
uv run ruff check src tests tools
echo "== spec check and corpus audit"
uv run rca spec-check
uv run python -m rca.corpus.audit
echo "== unit tests"
uv run pytest tests/unit -m "not owed" -q
if command -v docker >/dev/null 2>&1 && docker info >/dev/null 2>&1; then
  echo "== docker compose config and build"
  docker compose config -q
  docker compose build
else
  echo "== docker not available here: skipped compose build (run it on a machine with Docker)"
fi
echo "CLEAN MACHINE CHECK PASSED"
