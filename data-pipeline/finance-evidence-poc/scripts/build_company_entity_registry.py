#!/usr/bin/env python3
from __future__ import annotations

from pathlib import Path

from finance_evidence_poc.company_entity_registry import build_company_entity_registry


def main() -> int:
    data_dir = Path("/home/maoyd/finance_evidence_poc/data")
    result = build_company_entity_registry(data_dir / "evidence.duckdb", data_dir)
    print(
        f"entities={result.entities} aliases={result.aliases} "
        f"report={data_dir / 'company_entity_registry_report.md'}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
