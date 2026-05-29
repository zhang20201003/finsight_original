#!/usr/bin/env python3
from __future__ import annotations

from pathlib import Path

from finance_evidence_poc.candidate_exports import build_candidate_exports


def main() -> int:
    data_dir = Path("/home/maoyd/finance_evidence_poc/data")
    result = build_candidate_exports(
        data_dir / "evidence.duckdb",
        data_dir,
        registry_path=data_dir / "company_entity_registry.duckdb",
    )
    print(
        f"extended_rows={result.extended_rows} "
        f"long_tail_rows={result.long_tail_rows} "
        f"evidence_cards={result.evidence_cards}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
