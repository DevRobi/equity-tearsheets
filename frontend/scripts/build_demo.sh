#!/usr/bin/env bash
# Build the static "live snapshot" demo into frontend/out/ (served at /demo/tearsheets).
#   1. record the snapshot first:  python scripts/record_demo.py
#   2. then:                       scripts/build_demo.sh [DEST_DIR]
# The optional DEST_DIR receives a copy of out/ (e.g. the portfolio site's demo/tearsheets/).
set -euo pipefail
cd "$(dirname "$0")/.."

[ -f demo-data/_manifest.json ] || { echo "demo-data/ missing: run scripts/record_demo.py first" >&2; exit 1; }

rm -rf out .next
NEXT_DEMO=1 npx next build
# The snapshot itself is served next to the pages at <basePath>/demo-data/.
rm -rf out/demo-data
cp -R demo-data out/demo-data
# out/api/ only holds a placeholder for the (server-only) stream route.
rm -rf out/api
echo "Demo built: $(du -sh out | cut -f1) in $(pwd)/out"

if [ "${1:-}" != "" ]; then
  mkdir -p "$1"
  rsync -a --delete out/ "$1"/
  echo "Copied to $1"
fi
