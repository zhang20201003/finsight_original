#!/usr/bin/env python3
from __future__ import annotations

from pathlib import Path

from finance_evidence_poc.audit_benchmark import run_audit_benchmark


def main() -> int:
    data_dir = Path("/home/maoyd/finance_evidence_poc/data")
    run_audit_benchmark(data_dir / "evidence.duckdb", data_dir)
    print(f"report={data_dir / 'audit_benchmark_report.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
