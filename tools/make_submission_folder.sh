#!/usr/bin/env bash
# Stage everything the LMS submission needs into ONE folder you can drag into Google Drive (data/submission/).
#   bash tools/make_submission_folder.sh [git-ref]        # default ref: HEAD (use v1.0-submission after you tag it)
# Needs Chromium for the PDFs (uv run playwright install chromium). The demo video is not made here: copy it in by hand.
set -euo pipefail
cd "$(dirname "$0")/.."
REF="${1:-HEAD}"
OUT=data/submission
rm -rf "$OUT" && mkdir -p "$OUT/05_langfuse_screenshots" "$OUT/06_result_files"
cp docs/report/REPORT.pdf "$OUT/01_technical_report_12_pages.pdf"
uv run python tools/build_submission_pdf.py eval
cp docs/submission/EVALUATION_REPORT.pdf "$OUT/02_evaluation_report.pdf"
git archive --format=zip --prefix=agentic-ai-capstone/ -o "$OUT/04_repository_snapshot.zip" "$REF"
cp docs/assets/screenshots/langfuse-*.png "$OUT/05_langfuse_screenshots/"
cp docs/review/results/*.json docs/review/results/*.md "$OUT/06_result_files/" 2>/dev/null || true
cp README.md "$OUT/README.md"
echo "03_demo_video: copy your recording here (mp4, under 10 minutes, with subtitles)" > "$OUT/03_PUT_THE_DEMO_VIDEO_HERE.txt"
echo "staged in $OUT:"; ls -la "$OUT"
