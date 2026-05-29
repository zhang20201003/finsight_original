#!/usr/bin/env python3
from __future__ import annotations

from pathlib import Path

from finance_evidence_poc.audit_sampling import run_audit_sampling


def main() -> int:
    data_dir = Path("/home/maoyd/finance_evidence_poc/data")
    result = run_audit_sampling(data_dir / "evidence.duckdb", data_dir, seed=42, sample_size=12)
    print(
        f"report={data_dir / 'audit_sampling_report.md'} "
        f"samples_total={result.samples_total} passed={result.passed} failed={result.failed}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
