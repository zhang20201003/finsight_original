#!/usr/bin/env python3
"""Layer 8 build script: 外部可信数据层 (8A采集 + 8B整理)."""
from __future__ import annotations

import os
from pathlib import Path

from finance_evidence_poc.external_data import probe_external_financials
from finance_evidence_poc.external_data_schema import ExternalDataCollectionConfig
from finance_evidence_poc.external_reporting import write_external_report


def main() -> int:
    project_root = Path("/home/maoyd/finance_evidence_poc")
    data_dir = project_root / "data"

    # Read optional Tushare token from env
    tushare_token = os.environ.get("TUSHARE_TOKEN", None)

    # AKShare and some data sources may fail behind certain proxies.
    # Clear local proxy env vars if they cause connection issues.
    for key in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
        if key in os.environ:
            del os.environ[key]

    config = ExternalDataCollectionConfig(
        akshare_enabled=True,
        tushare_enabled=bool(tushare_token),
        tushare_token=tushare_token,
        official_enabled=False,
        company_limit=8,
        raw_cache_dir=str(data_dir / "external_raw"),
        external_db_path=str(data_dir / "external.duckdb"),
    )

    print("[Layer 8] Starting external data collection...")
    result = probe_external_financials(
        duckdb_path=data_dir / "evidence.duckdb",
        output_dir=data_dir,
        config=config,
    )

    print("[Layer 8] Writing report...")
    write_external_report(data_dir / "external.duckdb", data_dir, probe_result=result)

    print(
        f"[Layer 8] Done. "
        f"akshare={result.akshare_apis_ok}/{result.akshare_apis_attempted} "
        f"tushare={result.tushare_apis_ok}/{result.tushare_apis_attempted} "
        f"companies_mapped={result.companies_mapped}/{result.companies_total} "
        f"normalized={result.normalized_records} macro={result.macro_records} "
        f"calendar={result.economic_calendar_records}"
    )
    if result.errors:
        print(f"[Layer 8] Errors ({len(result.errors)}):")
        for err in result.errors:
            print(f"  - {err}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
