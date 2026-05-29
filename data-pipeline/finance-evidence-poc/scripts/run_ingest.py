#!/usr/bin/env python3
from __future__ import annotations

import argparse
from pathlib import Path

from finance_evidence_poc.ingest import ingest_roots


def main() -> int:
    parser = argparse.ArgumentParser(description="Build the evidence normalization layer from result folders.")
    parser.add_argument("roots", nargs="+", help="Input results directories.")
    parser.add_argument(
        "--output-dir",
        default="/home/maoyd/finance_evidence_poc/data",
        help="Directory for DuckDB and Parquet outputs.",
    )
    args = parser.parse_args()

    roots = [Path(root).expanduser().resolve() for root in args.roots]
    output_dir = Path(args.output_dir).expanduser().resolve()
    result = ingest_roots(roots, output_dir)
    print(
        f"documents={result.documents} evidence_blocks={result.evidence_blocks} "
        f"table_evidence={result.table_evidence} skipped={result.skipped}"
    )
    print(f"output_dir={output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
