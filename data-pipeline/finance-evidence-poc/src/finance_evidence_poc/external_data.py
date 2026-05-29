from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import duckdb
import pandas as pd

from .external_data_8a_collection import AKShareCollector, RawCacheManager, TushareCollector
from .external_data_8b_normalization import ExternalDataNormalizer
from .external_data_schema import CompanySymbolMapping, ExternalDataCollectionConfig
from .utils import json_dumps


@dataclass
class ExternalProbeResult:
    companies_total: int
    companies_mapped: int
    akshare_apis_attempted: int
    akshare_apis_ok: int
    tushare_apis_attempted: int
    tushare_apis_ok: int
    normalized_records: int
    macro_records: int
    market_quote_records: int
    economic_calendar_records: int
    errors: list[str] = field(default_factory=list)


def _normalize_company_to_cninfo(name: str) -> str:
    return (
        name.replace("股份有限公司", "")
        .replace("集团股份有限公司", "")
        .replace("集团有限公司", "")
        .replace("有限公司", "")
        .replace("有限责任公司", "")
        .replace(" CORPORATION", "")
        .replace(" COMPANY LIMITED", "")
        .strip()
    )


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def probe_external_financials(
    duckdb_path: Path,
    output_dir: Path,
    config: Optional[ExternalDataCollectionConfig] = None,
) -> ExternalProbeResult:
    """
    Layer 8 orchestrator: 8A collection + 8B normalization.

    Priority 1: AKShare broad coverage
    Priority 2: Tushare structured macro/research data
    """
    config = config or ExternalDataCollectionConfig()
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    raw_cache_dir = output_dir / "external_raw"
    external_db_path = output_dir / "external.duckdb"

    cache_mgr = RawCacheManager(raw_cache_dir, external_db_path, ttl_seconds=86400)
    normalizer = ExternalDataNormalizer(external_db_path)
    normalizer.clear_all_normalized()

    result = ExternalProbeResult(
        companies_total=0,
        companies_mapped=0,
        akshare_apis_attempted=0,
        akshare_apis_ok=0,
        tushare_apis_attempted=0,
        tushare_apis_ok=0,
        normalized_records=0,
        macro_records=0,
        market_quote_records=0,
        economic_calendar_records=0,
    )

    # ------------------------------------------------------------------
    # 8A.1 AKShare — broad coverage, quick access
    # ------------------------------------------------------------------
    ak = AKShareCollector(cache_mgr)
    ak_apis = config.akshare_apis

    # 1) stock_zh_a_spot_em — A-share spot (broad market coverage)
    if "stock_zh_a_spot_em" in ak_apis:
        result.akshare_apis_attempted += 1
        try:
            df_spot = ak.stock_zh_a_spot_em()
            result.akshare_apis_ok += 1
            cache_rec = cache_mgr.save("akshare", "stock_zh_a_spot_em", {}, df_spot, status="ok")
            records = normalizer.normalize_akshare_stock_spot(df_spot, cache_rec.cache_id)
            normalizer.insert_normalized_records(records)
            result.normalized_records += len(records)
        except Exception as exc:
            result.errors.append(f"akshare.stock_zh_a_spot_em: {exc}")
            cache_mgr.save("akshare", "stock_zh_a_spot_em", {}, None, status="error", error_msg=str(exc)[:500])

    # 2) stock_zh_index_spot_em — index spot
    if "stock_zh_index_spot_em" in ak_apis:
        result.akshare_apis_attempted += 1
        try:
            df_idx = ak.stock_zh_index_spot_em()
            result.akshare_apis_ok += 1
            cache_rec = cache_mgr.save("akshare", "stock_zh_index_spot_em", {}, df_idx, status="ok")
            records = normalizer.normalize_akshare_index_spot(df_idx, cache_rec.cache_id)
            normalizer.insert_normalized_records(records)
            result.normalized_records += len(records)
        except Exception as exc:
            result.errors.append(f"akshare.stock_zh_index_spot_em: {exc}")
            cache_mgr.save("akshare", "stock_zh_index_spot_em", {}, None, status="error", error_msg=str(exc)[:500])

    # 3) stock_sector_spot — industry sectors
    if "stock_sector_spot" in ak_apis:
        result.akshare_apis_attempted += 1
        try:
            df_sec = ak.stock_sector_spot()
            result.akshare_apis_ok += 1
            cache_rec = cache_mgr.save("akshare", "stock_sector_spot", {}, df_sec, status="ok")
            records = normalizer.normalize_akshare_sector_spot(df_sec, cache_rec.cache_id)
            normalizer.insert_normalized_records(records)
            result.normalized_records += len(records)
        except Exception as exc:
            result.errors.append(f"akshare.stock_sector_spot: {exc}")
            cache_mgr.save("akshare", "stock_sector_spot", {}, None, status="error", error_msg=str(exc)[:500])

    # 4) macro_china_gdp
    if "macro_china_gdp" in ak_apis:
        result.akshare_apis_attempted += 1
        try:
            df_gdp = ak.macro_china_gdp()
            result.akshare_apis_ok += 1
            cache_rec = cache_mgr.save("akshare", "macro_china_gdp", {}, df_gdp, status="ok")
            rows = normalizer.normalize_akshare_macro_gdp(df_gdp, cache_rec.cache_id)
            normalizer.insert_macro_records(rows)
            result.macro_records += len(rows)
        except Exception as exc:
            result.errors.append(f"akshare.macro_china_gdp: {exc}")
            cache_mgr.save("akshare", "macro_china_gdp", {}, None, status="error", error_msg=str(exc)[:500])

    # 5) macro_china_cpi
    if "macro_china_cpi" in ak_apis:
        result.akshare_apis_attempted += 1
        try:
            df_cpi = ak.macro_china_cpi()
            result.akshare_apis_ok += 1
            cache_rec = cache_mgr.save("akshare", "macro_china_cpi", {}, df_cpi, status="ok")
            rows = normalizer.normalize_akshare_macro_cpi(df_cpi, cache_rec.cache_id)
            normalizer.insert_macro_records(rows)
            result.macro_records += len(rows)
        except Exception as exc:
            result.errors.append(f"akshare.macro_china_cpi: {exc}")
            cache_mgr.save("akshare", "macro_china_cpi", {}, None, status="error", error_msg=str(exc)[:500])

    # 6) macro_china_ppi
    if "macro_china_ppi" in ak_apis:
        result.akshare_apis_attempted += 1
        try:
            df_ppi = ak.macro_china_ppi()
            result.akshare_apis_ok += 1
            cache_rec = cache_mgr.save("akshare", "macro_china_ppi", {}, df_ppi, status="ok")
            rows = normalizer.normalize_akshare_macro_ppi(df_ppi, cache_rec.cache_id)
            normalizer.insert_macro_records(rows)
            result.macro_records += len(rows)
        except Exception as exc:
            result.errors.append(f"akshare.macro_china_ppi: {exc}")
            cache_mgr.save("akshare", "macro_china_ppi", {}, None, status="error", error_msg=str(exc)[:500])

    # ------------------------------------------------------------------
    # Company mapping from internal facts_for_research_v1
    # ------------------------------------------------------------------
    con = duckdb.connect(str(duckdb_path), read_only=True)
    companies = con.execute(
        """
        select distinct company_name_canonical
        from facts_for_research_v1
        where company_name_canonical is not null
        order by company_name_canonical
        """
    ).fetchall()
    con.close()

    company_names = [row[0] for row in companies][: config.company_limit]
    result.companies_total = len(company_names)

    # Try to map companies using AKShare spot data, fallback to stock_info_a_code_name
    spot_df = None
    try:
        spot_df = ak.stock_zh_a_spot_em()
    except Exception:
        pass

    # Fallback: use basic code/name list if spot_em fails
    code_name_df = None
    if spot_df is None or spot_df.empty:
        try:
            code_name_df = ak.stock_info_a_code_name()
        except Exception:
            pass

    mappings: list[CompanySymbolMapping] = []
    for company in company_names:
        keyword = _normalize_company_to_cninfo(company)
        mapping = CompanySymbolMapping(
            mapping_id=f"map_{uuid.uuid4().hex[:8]}",
            company_name_canonical=company,
            symbol="",
            name_matched="",
            market="A-share",
            data_source="akshare",
            source_grade="C",
            mapped_at=_now_iso(),
            confidence=0.0,
            metadata_json="{}",
        )
        matched = False
        if spot_df is not None and not spot_df.empty:
            subset = spot_df[spot_df["名称"].astype(str).str.contains(keyword, na=False)]
            if not subset.empty:
                first = subset.iloc[0]
                mapping.symbol = str(first.get("代码", ""))
                mapping.name_matched = str(first.get("名称", ""))
                mapping.confidence = 0.8
                mapping.metadata_json = json_dumps({
                    "latest_price": first.get("最新价"),
                    "turnover": first.get("成交额"),
                })
                matched = True
        elif code_name_df is not None and not code_name_df.empty:
            subset = code_name_df[code_name_df["name"].astype(str).str.contains(keyword, na=False)]
            if not subset.empty:
                first = subset.iloc[0]
                mapping.symbol = str(first.get("code", ""))
                mapping.name_matched = str(first.get("name", ""))
                mapping.confidence = 0.6
                mapping.metadata_json = json_dumps({"source": "stock_info_a_code_name"})
                matched = True
        if matched:
            result.companies_mapped += 1
        mappings.append(mapping)

    normalizer.insert_company_mappings(mappings)

    # ------------------------------------------------------------------
    # 8A.2 Tushare — structured macro/research data
    # ------------------------------------------------------------------
    if config.tushare_enabled and config.tushare_token:
        ts = TushareCollector(cache_mgr, token=config.tushare_token)
        ts_apis = config.tushare_apis

        # macro GDP
        if "gdp" in ts_apis:
            result.tushare_apis_attempted += 1
            try:
                df = ts.gdp()
                result.tushare_apis_ok += 1
                cache_rec = cache_mgr.save("tushare", "gdp", {}, df, status="ok")
                rows = normalizer.normalize_tushare_macro_gdp(df, cache_rec.cache_id)
                normalizer.insert_macro_records(rows)
                result.macro_records += len(rows)
            except Exception as exc:
                result.errors.append(f"tushare.gdp: {exc}")
                cache_mgr.save("tushare", "gdp", {}, None, status="error", error_msg=str(exc)[:500])

        # macro CPI
        if "cpi" in ts_apis:
            result.tushare_apis_attempted += 1
            try:
                df = ts.cpi()
                result.tushare_apis_ok += 1
                cache_rec = cache_mgr.save("tushare", "cpi", {}, df, status="ok")
                rows = normalizer.normalize_tushare_macro_cpi(df, cache_rec.cache_id)
                normalizer.insert_macro_records(rows)
                result.macro_records += len(rows)
            except Exception as exc:
                result.errors.append(f"tushare.cpi: {exc}")
                cache_mgr.save("tushare", "cpi", {}, None, status="error", error_msg=str(exc)[:500])

        # macro PPI
        if "ppi" in ts_apis:
            result.tushare_apis_attempted += 1
            try:
                df = ts.ppi()
                result.tushare_apis_ok += 1
                cache_rec = cache_mgr.save("tushare", "ppi", {}, df, status="ok")
                rows = normalizer.normalize_tushare_macro_ppi(df, cache_rec.cache_id)
                normalizer.insert_macro_records(rows)
                result.macro_records += len(rows)
            except Exception as exc:
                result.errors.append(f"tushare.ppi: {exc}")
                cache_mgr.save("tushare", "ppi", {}, None, status="error", error_msg=str(exc)[:500])

        # money supply
        if "money_supply" in ts_apis:
            result.tushare_apis_attempted += 1
            try:
                df = ts.money_supply()
                result.tushare_apis_ok += 1
                cache_mgr.save("tushare", "money_supply", {}, df, status="ok")
            except Exception as exc:
                result.errors.append(f"tushare.money_supply: {exc}")
                cache_mgr.save("tushare", "money_supply", {}, None, status="error", error_msg=str(exc)[:500])

        # trade calendar
        if "trade_cal" in ts_apis:
            result.tushare_apis_attempted += 1
            try:
                df = ts.trade_cal()
                result.tushare_apis_ok += 1
                cache_rec = cache_mgr.save("tushare", "trade_cal", {}, df, status="ok")
                rows = normalizer.normalize_tushare_trade_cal(df, cache_rec.cache_id)
                normalizer.insert_economic_calendar_records(rows)
                result.economic_calendar_records += len(rows)
            except Exception as exc:
                result.errors.append(f"tushare.trade_cal: {exc}")
                cache_mgr.save("tushare", "trade_cal", {}, None, status="error", error_msg=str(exc)[:500])

        # stock basic
        if "stock_basic" in ts_apis:
            result.tushare_apis_attempted += 1
            try:
                df = ts.stock_basic()
                result.tushare_apis_ok += 1
                cache_rec = cache_mgr.save("tushare", "stock_basic", {}, df, status="ok")
                records = normalizer.normalize_tushare_stock_basic(df, cache_rec.cache_id)
                normalizer.insert_normalized_records(records)
                result.normalized_records += len(records)
            except Exception as exc:
                result.errors.append(f"tushare.stock_basic: {exc}")
                cache_mgr.save("tushare", "stock_basic", {}, None, status="error", error_msg=str(exc)[:500])

    # ------------------------------------------------------------------
    # 8B — Final exports
    # ------------------------------------------------------------------
    normalizer.export_parquets(output_dir)

    # Keep backward-compatible table
    _write_legacy_company_status(external_db_path, output_dir, mappings)

    return result


def _write_legacy_company_status(external_db_path: Path, output_dir: Path, mappings: list[CompanySymbolMapping]) -> None:
    """Write backward-compatible external_company_status table."""
    records = []
    for m in mappings:
        records.append({
            "company_name_canonical": m.company_name_canonical,
            "search_keyword": _normalize_company_to_cninfo(m.company_name_canonical),
            "status": "matched_spot" if m.symbol else "not_found",
            "symbol": m.symbol or None,
            "name": m.name_matched or None,
            "market": m.market,
            "report_year_probe": None,
            "metadata_json": m.metadata_json,
        })
    if records:
        df = pd.DataFrame(records)
        ext = duckdb.connect(str(external_db_path))
        ext.register("legacy_df", df)
        ext.execute("create or replace table external_company_status as select * from legacy_df")
        ext.execute(
            f"COPY external_company_status TO '{(output_dir / 'external_company_status.parquet').as_posix()}' (FORMAT PARQUET)"
        )
        ext.close()
