#!/usr/bin/env python3
from __future__ import annotations

from pathlib import Path

from finance_evidence_poc.normalization_suggestions import build_normalization_suggestions


def main() -> int:
    data_dir = Path("/home/maoyd/finance_evidence_poc/data")
    result = build_normalization_suggestions(data_dir / "evidence.duckdb", data_dir)
    print(
        f"company_suggestions={result.company_suggestions} "
        f"metric_suggestions={result.metric_suggestions} "
        f"unit_suggestions={result.unit_suggestions} "
        f"period_suggestions={result.period_suggestions}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
