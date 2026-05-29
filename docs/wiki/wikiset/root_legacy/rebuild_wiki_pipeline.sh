#!/usr/bin/env bash
set -euo pipefail

WIKI_ROOT="${1:-/home/maoyd/wiki}"
PDF2MD_ROOT="${PDF2MD_ROOT:-/home/maoyd/pdf2md_web}"
RESULTS_DIR="${RESULTS_DIR:-$PDF2MD_ROOT/results}"
OLD_WIKI="${OLD_WIKI:-$WIKI_ROOT}"
OUTPUT="${OUTPUT:-/home/maoyd/wiki_rebuild_$(date -u +%Y%m%dT%H%M%SZ)}"

python3 /home/maoyd/rebuild_wiki_v2.py \
  --pdf2md-root "$PDF2MD_ROOT" \
  --results-dir "$RESULTS_DIR" \
  --old-wiki "$OLD_WIKI" \
  --output "$OUTPUT"

python3 /home/maoyd/extract_company_semantics.py --wiki-root "$OUTPUT"
python3 /home/maoyd/generate_obsidian_graph.py --wiki-root "$OUTPUT"

printf '%s\n' "$OUTPUT"
