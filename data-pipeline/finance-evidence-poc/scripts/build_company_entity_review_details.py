#!/usr/bin/env python3
from __future__ import annotations

from pathlib import Path

from finance_evidence_poc.company_entity_review import build_company_entity_review_details


def main() -> int:
    data_dir = Path("/home/maoyd/finance_evidence_poc/data")
    result = build_company_entity_review_details(
        data_dir / "company_entity_registry.duckdb",
        data_dir,
    )
    print(
        f"review_items={result.review_items} "
        f"report={data_dir / 'company_entity_review_details.md'}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
