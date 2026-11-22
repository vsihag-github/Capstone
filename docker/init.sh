#!/bin/sh
# One-shot preparation of the shared data volume: catalog and seven days of history. Safe to run again (it skips finished work).
# Set INIT_BUILD_CORPUS=1 to also build the retrieval index (needs the embeddings settings, or the local model in /app/models).
set -eu
cd /app
[ -f "$RCA_DATA_DIR/catalog.db" ] || rca build-catalog
python -c "from pathlib import Path; from rca import backfill; raise SystemExit(backfill.run_if_needed(Path('$RCA_DATA_DIR')))"
if [ "${INIT_BUILD_CORPUS:-0}" = "1" ] && [ ! -f "$RCA_DATA_DIR/corpus.db" ]; then
  rca build-corpus --allow-incomplete
fi
echo "init done"
