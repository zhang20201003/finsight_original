#!/usr/bin/env python3
from __future__ import annotations

from pathlib import Path

from finance_evidence_poc.core_exports import build_core_exports


def main() -> int:
    data_dir = Path("/home/maoyd/finance_evidence_poc/data")
    result = build_core_exports(
        data_dir / "evidence.duckdb",
        data_dir,
        registry_path=data_dir / "company_entity_registry.duckdb",
    )
    print(
        f"core_flow_rows={result.core_flow_rows} "
        f"core_stock_rows={result.core_stock_rows} "
        f"evidence_cards={result.evidence_cards}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
