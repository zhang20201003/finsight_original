#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WIKI_ROOT="${1:-/home/maoyd/wiki}"
PDF2MD_ROOT="${PDF2MD_ROOT:-/home/maoyd/pdf2md_web}"
RESULTS_DIR="${RESULTS_DIR:-$PDF2MD_ROOT/results}"
OLD_WIKI="${OLD_WIKI:-$WIKI_ROOT}"
OUTPUT="${OUTPUT:-/home/maoyd/wiki_rebuild_$(date -u +%Y%m%dT%H%M%SZ)}"

python3 "$SCRIPT_DIR/rebuild_wiki_v2.py" \
  --pdf2md-root "$PDF2MD_ROOT" \
  --results-dir "$RESULTS_DIR" \
  --old-wiki "$OLD_WIKI" \
  --output "$OUTPUT"

printf '%s\n' "$OUTPUT"
