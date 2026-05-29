#!/usr/bin/env python3
from __future__ import annotations

from pathlib import Path

from finance_evidence_poc.research_report import build_internal_research_report


def main() -> int:
    data_dir = Path("/home/maoyd/finance_evidence_poc/data")
    build_internal_research_report(data_dir / "evidence.duckdb", data_dir)
    print(f"report={data_dir / 'internal_research_report_v1.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
