#!/usr/bin/env python3
from __future__ import annotations

from pathlib import Path

from finance_evidence_poc.search_index import build_search_index
from finance_evidence_poc.search_reporting import write_search_report


def main() -> int:
    data_dir = Path("/home/maoyd/finance_evidence_poc/data")
    duckdb_path = data_dir / "evidence.duckdb"
    sqlite_path = data_dir / "search_index.sqlite"
    registry_path = data_dir / "company_entity_registry.duckdb"
    result = build_search_index(duckdb_path, sqlite_path, registry_path=registry_path)
    write_search_report(sqlite_path, data_dir)
    print(
        f"documents={result.documents} chunk_docs={result.chunk_docs} "
        f"fact_docs={result.fact_docs} sqlite={sqlite_path}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
