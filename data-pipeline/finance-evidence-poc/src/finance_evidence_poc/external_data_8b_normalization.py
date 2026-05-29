from __future__ import annotations

import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import duckdb
import pandas as pd

from .external_data_schema import (
    CompanySymbolMapping,
    DataCategory,
    EntityType,
    NormalizedExternalRecord,
    PeriodType,
    SourceGrade,
    SourceInterface,
)
from .utils import json_dumps


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _generate_id(prefix: str = "rec") -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


class ExternalDataNormalizer:
    """8B normalization layer: standardizes raw external data into research-ready records."""

    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        self._ensure_tables()

    def _ensure_tables(self) -> None:
        con = duckdb.connect(str(self.db_path))
        con.execute(
            """
            create table if not exists normalized_external_data (
                record_id varchar primary key,
                data_source varchar not null,
                api_name varchar not null,
                data_category varchar not null,
                entity_type varchar not null,
                entity_name varchar,
                entity_code varchar,
                metric_name varchar,
                metric_value varchar,
                metric_value_numeric double,
                period_type varchar not null,
                period_label varchar,
                unit varchar,
                currency varchar,
                fetched_at varchar not null,
                normalized_at varchar not null,
                source_grade varchar not null,
                research_ready boolean not null default false,
                raw_cache_id varchar,
                metadata_json varchar not null default '{}'
            )
            """
        )
        con.execute(
            """
            create table if not exists external_company_mapping (
                mapping_id varchar primary key,
                company_name_canonical varchar not null,
                symbol varchar not null,
                name_matched varchar not null,
                market varchar not null,
                data_source varchar not null,
                source_grade varchar not null,
                mapped_at varchar not null,
                confidence double not null default 0.0,
                metadata_json varchar not null default '{}'
            )
            """
        )
        con.execute(
            """
            create table if not exists external_macro_data (
                record_id varchar primary key,
                indicator_name varchar not null,
                indicator_code varchar,
                period_label varchar not null,
                period_type varchar not null,
                value_raw varchar,
                value_numeric double,
                unit varchar,
                yoy_change numeric,
                data_source varchar not null,
                api_name varchar not null,
                source_grade varchar not null,
                fetched_at varchar not null,
                normalized_at varchar not null,
                raw_cache_id varchar,
                metadata_json varchar not null default '{}'
            )
            """
        )
        con.execute(
            """
            create table if not exists external_market_quotes (
                record_id varchar primary key,
                entity_type varchar not null,
                entity_name varchar not null,
                entity_code varchar not null,
                quote_date varchar,
                open_price double,
                high_price double,
                low_price double,
                close_price double,
                volume double,
                amount double,
                change_pct double,
                turnover_rate double,
                pe_ttm double,
                pb double,
                data_source varchar not null,
                api_name varchar not null,
                source_grade varchar not null,
                fetched_at varchar not null,
                normalized_at varchar not null,
                raw_cache_id varchar,
                metadata_json varchar not null default '{}'
            )
            """
        )
        con.execute(
            """
            create table if not exists external_economic_calendar (
                record_id varchar primary key,
                event_date varchar not null,
                event_time varchar,
                country varchar,
                event_name varchar not null,
                importance varchar,
                previous_value varchar,
                forecast_value varchar,
                actual_value varchar,
                unit varchar,
                data_source varchar not null,
                api_name varchar not null,
                source_grade varchar not null,
                fetched_at varchar not null,
                normalized_at varchar not null,
                raw_cache_id varchar,
                metadata_json varchar not null default '{}'
            )
            """
        )
        con.close()

    def _clear_api_normalized(self, api_name: str, raw_cache_id: Optional[str] = None) -> None:
        con = duckdb.connect(str(self.db_path))
        con.execute("delete from normalized_external_data where api_name = ?", [api_name])
        con.execute("delete from external_macro_data where api_name = ?", [api_name])
        con.execute("delete from external_market_quotes where api_name = ?", [api_name])
        con.execute("delete from external_economic_calendar where api_name = ?", [api_name])
        con.close()

    def clear_all_normalized(self) -> None:
        con = duckdb.connect(str(self.db_path))
        con.execute("delete from normalized_external_data")
        con.execute("delete from external_macro_data")
        con.execute("delete from external_market_quotes")
        con.execute("delete from external_economic_calendar")
        con.execute("delete from external_company_mapping")
        con.close()

    # ------------------------------------------------------------------
    # AKShare normalizers
    # ------------------------------------------------------------------

    def normalize_akshare_stock_spot(self, df: pd.DataFrame, raw_cache_id: str) -> list[NormalizedExternalRecord]:
        if df.empty:
            return []
        ts = _now_iso()
        records: list[NormalizedExternalRecord] = []
        col_map = {
            "名称": "entity_name",
            "代码": "entity_code",
            "最新价": "close_price",
            "涨跌幅": "change_pct",
            "涨跌额": "change_amount",
            "成交量": "volume",
            "成交额": "amount",
            "振幅": "amplitude",
            "最高": "high",
            "最低": "low",
            "今开": "open",
            "昨收": "prev_close",
            "量比": "volume_ratio",
            "换手率": "turnover_rate",
            "市盈率-动态": "pe_dynamic",
            "市净率": "pb",
            "总市值": "total_mv",
            "流通市值": "float_mv",
            "涨速": "rise_speed",
            "5分钟涨跌": "change_5min",
            "60日涨跌幅": "change_60d",
            "年初至今涨跌幅": "change_ytd",
        }
        for _, row in df.iterrows():
            name = str(row.get("名称", ""))
            code = str(row.get("代码", ""))
            if not name or not code:
                continue
            metadata = {}
            for cn, en in col_map.items():
                if cn in row and cn not in ("名称", "代码"):
                    metadata[en] = row[cn]
            records.append(
                NormalizedExternalRecord(
                    record_id=_generate_id("akspot"),
                    data_source="akshare",
                    api_name="stock_zh_a_spot_em",
                    data_category="market_quote",
                    entity_type="company",
                    entity_name=name,
                    entity_code=code,
                    metric_name="spot_summary",
                    metric_value=json_dumps(metadata),
                    metric_value_numeric=None,
                    period_type="spot",
                    period_label=None,
                    unit=None,
                    fetched_at=ts,
                    normalized_at=ts,
                    source_grade="C",
                    research_ready=False,
                    raw_cache_id=raw_cache_id,
                    metadata_json=json_dumps(metadata),
                )
            )
        return records

    def normalize_akshare_index_spot(self, df: pd.DataFrame, raw_cache_id: str) -> list[NormalizedExternalRecord]:
        if df.empty:
            return []
        ts = _now_iso()
        records: list[NormalizedExternalRecord] = []
        for _, row in df.iterrows():
            name = str(row.get("名称", row.get("index_name", "")))
            code = str(row.get("代码", row.get("index_code", "")))
            if not name:
                continue
            metadata = {k: v for k, v in row.to_dict().items() if k not in ("名称", "代码", "index_name", "index_code")}
            records.append(
                NormalizedExternalRecord(
                    record_id=_generate_id("akidx"),
                    data_source="akshare",
                    api_name="stock_zh_index_spot_em",
                    data_category="index_data",
                    entity_type="index",
                    entity_name=name,
                    entity_code=code or None,
                    metric_name="spot_summary",
                    metric_value=json_dumps(metadata),
                    metric_value_numeric=None,
                    period_type="spot",
                    period_label=None,
                    unit=None,
                    fetched_at=ts,
                    normalized_at=ts,
                    source_grade="C",
                    research_ready=True,
                    raw_cache_id=raw_cache_id,
                    metadata_json=json_dumps(metadata),
                )
            )
        return records

    def normalize_akshare_macro_gdp(self, df: pd.DataFrame, raw_cache_id: str) -> list[dict]:
        if df.empty:
            return []
        ts = _now_iso()
        rows: list[dict] = []
        # AKShare GDP columns vary; try common patterns
        period_col = next((c for c in df.columns if "季度" in c or "年度" in c or "时间" in c or "period" in c.lower()), None)
        value_col = next((c for c in df.columns if "GDP" in c or "国内生产总值" in c or "value" in c.lower() or "数值" in c), None)
        yoy_col = next((c for c in df.columns if "同比" in c or "增长" in c or "yoy" in c.lower()), None)

        for _, row in df.iterrows():
            period = str(row.get(period_col, "")) if period_col else ""
            value = str(row.get(value_col, "")) if value_col else ""
            yoy = str(row.get(yoy_col, "")) if yoy_col else None
            try:
                value_num = float(value.replace(",", "")) if value else None
            except (ValueError, TypeError):
                value_num = None
            rows.append({
                "record_id": _generate_id("akgdp"),
                "indicator_name": "国内生产总值(GDP)",
                "indicator_code": "GDP",
                "period_label": period,
                "period_type": "quarterly" if "Q" in period or "季度" in period else "annual",
                "value_raw": value,
                "value_numeric": value_num,
                "unit": "亿元",
                "yoy_change": yoy,
                "data_source": "akshare",
                "api_name": "macro_china_gdp",
                "source_grade": "C",
                "fetched_at": ts,
                "normalized_at": ts,
                "raw_cache_id": raw_cache_id,
                "metadata_json": json_dumps({"yoy_change": yoy}),
            })
        return rows

    def normalize_akshare_macro_cpi(self, df: pd.DataFrame, raw_cache_id: str) -> list[dict]:
        if df.empty:
            return []
        ts = _now_iso()
        rows: list[dict] = []
        # AKShare CPI usually has 月份, 全国-当月, 全国-同比增长, etc.
        for _, row in df.iterrows():
            period = str(row.iloc[0]) if len(row) > 0 else ""
            value = str(row.iloc[1]) if len(row) > 1 else ""
            yoy = str(row.iloc[2]) if len(row) > 2 else None
            try:
                value_num = float(value.replace(",", "")) if value else None
            except (ValueError, TypeError):
                value_num = None
            rows.append({
                "record_id": _generate_id("akcpi"),
                "indicator_name": "居民消费价格指数(CPI)",
                "indicator_code": "CPI",
                "period_label": period,
                "period_type": "monthly",
                "value_raw": value,
                "value_numeric": value_num,
                "unit": "%",
                "yoy_change": yoy,
                "data_source": "akshare",
                "api_name": "macro_china_cpi",
                "source_grade": "C",
                "fetched_at": ts,
                "normalized_at": ts,
                "raw_cache_id": raw_cache_id,
                "metadata_json": json_dumps({"yoy_change": yoy}),
            })
        return rows

    def normalize_akshare_macro_ppi(self, df: pd.DataFrame, raw_cache_id: str) -> list[dict]:
        if df.empty:
            return []
        ts = _now_iso()
        rows: list[dict] = []
        for _, row in df.iterrows():
            period = str(row.iloc[0]) if len(row) > 0 else ""
            value = str(row.iloc[1]) if len(row) > 1 else ""
            yoy = str(row.iloc[2]) if len(row) > 2 else None
            try:
                value_num = float(value.replace(",", "")) if value else None
            except (ValueError, TypeError):
                value_num = None
            rows.append({
                "record_id": _generate_id("akppi"),
                "indicator_name": "工业生产者出厂价格指数(PPI)",
                "indicator_code": "PPI",
                "period_label": period,
                "period_type": "monthly",
                "value_raw": value,
                "value_numeric": value_num,
                "unit": "%",
                "yoy_change": yoy,
                "data_source": "akshare",
                "api_name": "macro_china_ppi",
                "source_grade": "C",
                "fetched_at": ts,
                "normalized_at": ts,
                "raw_cache_id": raw_cache_id,
                "metadata_json": json_dumps({"yoy_change": yoy}),
            })
        return rows

    def normalize_akshare_sector_spot(self, df: pd.DataFrame, raw_cache_id: str) -> list[NormalizedExternalRecord]:
        if df.empty:
            return []
        ts = _now_iso()
        records: list[NormalizedExternalRecord] = []
        for _, row in df.iterrows():
            name = str(row.get("板块", row.get("板块名称", row.get("名称", ""))))
            code = str(row.get("label", row.get("板块代码", row.get("代码", ""))))
            if not name:
                continue
            metadata = {k: v for k, v in row.to_dict().items() if k not in ("板块", "板块名称", "label", "板块代码", "名称", "代码")}
            records.append(
                NormalizedExternalRecord(
                    record_id=_generate_id("aksec"),
                    data_source="akshare",
                    api_name="stock_sector_spot",
                    data_category="industry_data",
                    entity_type="industry",
                    entity_name=name,
                    entity_code=code or None,
                    metric_name="sector_spot",
                    metric_value=json_dumps(metadata),
                    metric_value_numeric=None,
                    period_type="spot",
                    period_label=None,
                    unit=None,
                    fetched_at=ts,
                    normalized_at=ts,
                    source_grade="C",
                    research_ready=False,
                    raw_cache_id=raw_cache_id,
                    metadata_json=json_dumps(metadata),
                )
            )
        return records

    # ------------------------------------------------------------------
    # Tushare normalizers
    # ------------------------------------------------------------------

    def normalize_tushare_macro_gdp(self, df: pd.DataFrame, raw_cache_id: str) -> list[dict]:
        if df.empty:
            return []
        ts = _now_iso()
        rows: list[dict] = []
        for _, row in df.iterrows():
            period = str(row.get("quarter", ""))
            try:
                gdp_num = float(row.get("gdp", 0)) if pd.notna(row.get("gdp")) else None
                gdp_yoy_num = float(row.get("gdp_yoy", 0)) if pd.notna(row.get("gdp_yoy")) else None
            except (ValueError, TypeError):
                gdp_num = None
                gdp_yoy_num = None
            rows.append({
                "record_id": _generate_id("tsgdp"),
                "indicator_name": "国内生产总值(GDP)",
                "indicator_code": "GDP",
                "period_label": period,
                "period_type": "quarterly",
                "value_raw": str(row.get("gdp", "")),
                "value_numeric": gdp_num,
                "unit": "亿元",
                "yoy_change": str(row.get("gdp_yoy", "")) if gdp_yoy_num is None else gdp_yoy_num,
                "data_source": "tushare",
                "api_name": "gdp",
                "source_grade": "B",
                "fetched_at": ts,
                "normalized_at": ts,
                "raw_cache_id": raw_cache_id,
                "metadata_json": json_dumps(row.to_dict()),
            })
        return rows

    def normalize_tushare_macro_cpi(self, df: pd.DataFrame, raw_cache_id: str) -> list[dict]:
        if df.empty:
            return []
        ts = _now_iso()
        rows: list[dict] = []
        for _, row in df.iterrows():
            period = str(row.get("month", ""))
            try:
                cpi_num = float(row.get("cpi", 0)) if pd.notna(row.get("cpi")) else None
            except (ValueError, TypeError):
                cpi_num = None
            rows.append({
                "record_id": _generate_id("tscpi"),
                "indicator_name": "居民消费价格指数(CPI)",
                "indicator_code": "CPI",
                "period_label": period,
                "period_type": "monthly",
                "value_raw": str(row.get("cpi", "")),
                "value_numeric": cpi_num,
                "unit": "%",
                "yoy_change": None,
                "data_source": "tushare",
                "api_name": "cpi",
                "source_grade": "B",
                "fetched_at": ts,
                "normalized_at": ts,
                "raw_cache_id": raw_cache_id,
                "metadata_json": json_dumps(row.to_dict()),
            })
        return rows

    def normalize_tushare_macro_ppi(self, df: pd.DataFrame, raw_cache_id: str) -> list[dict]:
        if df.empty:
            return []
        ts = _now_iso()
        rows: list[dict] = []
        for _, row in df.iterrows():
            period = str(row.get("month", ""))
            try:
                ppi_num = float(row.get("ppi", 0)) if pd.notna(row.get("ppi")) else None
            except (ValueError, TypeError):
                ppi_num = None
            rows.append({
                "record_id": _generate_id("tsppi"),
                "indicator_name": "工业生产者出厂价格指数(PPI)",
                "indicator_code": "PPI",
                "period_label": period,
                "period_type": "monthly",
                "value_raw": str(row.get("ppi", "")),
                "value_numeric": ppi_num,
                "unit": "%",
                "yoy_change": None,
                "data_source": "tushare",
                "api_name": "ppi",
                "source_grade": "B",
                "fetched_at": ts,
                "normalized_at": ts,
                "raw_cache_id": raw_cache_id,
                "metadata_json": json_dumps(row.to_dict()),
            })
        return rows

    def normalize_tushare_stock_basic(self, df: pd.DataFrame, raw_cache_id: str) -> list[NormalizedExternalRecord]:
        if df.empty:
            return []
        ts = _now_iso()
        records: list[NormalizedExternalRecord] = []
        for _, row in df.iterrows():
            name = str(row.get("name", ""))
            code = str(row.get("ts_code", ""))
            if not name or not code:
                continue
            metadata = {k: v for k, v in row.to_dict().items() if k not in ("name", "ts_code")}
            records.append(
                NormalizedExternalRecord(
                    record_id=_generate_id("tsbasic"),
                    data_source="tushare",
                    api_name="stock_basic",
                    data_category="company_basic",
                    entity_type="company",
                    entity_name=name,
                    entity_code=code,
                    metric_name="basic_info",
                    metric_value=json_dumps(metadata),
                    metric_value_numeric=None,
                    period_type="spot",
                    period_label=None,
                    unit=None,
                    fetched_at=ts,
                    normalized_at=ts,
                    source_grade="B",
                    research_ready=True,
                    raw_cache_id=raw_cache_id,
                    metadata_json=json_dumps(metadata),
                )
            )
        return records

    def normalize_tushare_trade_cal(self, df: pd.DataFrame, raw_cache_id: str) -> list[dict]:
        if df.empty:
            return []
        ts = _now_iso()
        rows: list[dict] = []
        for _, row in df.iterrows():
            rows.append({
                "record_id": _generate_id("tscal"),
                "event_date": str(row.get("cal_date", "")),
                "event_time": None,
                "country": "CN",
                "event_name": "交易日" if str(row.get("is_open", "")) == "1" else "非交易日",
                "importance": "高",
                "previous_value": None,
                "forecast_value": None,
                "actual_value": str(row.get("is_open", "")),
                "unit": None,
                "data_source": "tushare",
                "api_name": "trade_cal",
                "source_grade": "B",
                "fetched_at": ts,
                "normalized_at": ts,
                "raw_cache_id": raw_cache_id,
                "metadata_json": json_dumps(row.to_dict()),
            })
        return rows

    # ------------------------------------------------------------------
    # Persistence helpers
    # ------------------------------------------------------------------

    def insert_normalized_records(self, records: list[NormalizedExternalRecord]) -> None:
        if not records:
            return
        con = duckdb.connect(str(self.db_path))
        for rec in records:
            con.execute(
                """
                insert or replace into normalized_external_data
                (record_id, data_source, api_name, data_category, entity_type, entity_name, entity_code,
                 metric_name, metric_value, metric_value_numeric, period_type, period_label, unit, currency,
                 fetched_at, normalized_at, source_grade, research_ready, raw_cache_id, metadata_json)
                values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    rec.record_id, rec.data_source, rec.api_name, rec.data_category, rec.entity_type,
                    rec.entity_name, rec.entity_code, rec.metric_name, rec.metric_value,
                    rec.metric_value_numeric, rec.period_type, rec.period_label, rec.unit, rec.currency,
                    rec.fetched_at, rec.normalized_at, rec.source_grade, rec.research_ready,
                    rec.raw_cache_id, rec.metadata_json,
                ],
            )
        con.close()

    def insert_macro_records(self, rows: list[dict]) -> None:
        if not rows:
            return
        con = duckdb.connect(str(self.db_path))
        for r in rows:
            con.execute(
                """
                insert or replace into external_macro_data
                (record_id, indicator_name, indicator_code, period_label, period_type, value_raw,
                 value_numeric, unit, yoy_change, data_source, api_name, source_grade,
                 fetched_at, normalized_at, raw_cache_id, metadata_json)
                values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    r["record_id"], r["indicator_name"], r["indicator_code"], r["period_label"],
                    r["period_type"], r["value_raw"], r["value_numeric"], r["unit"], r["yoy_change"],
                    r["data_source"], r["api_name"], r["source_grade"], r["fetched_at"],
                    r["normalized_at"], r["raw_cache_id"], r["metadata_json"],
                ],
            )
        con.close()

    def insert_market_quote_records(self, rows: list[dict]) -> None:
        if not rows:
            return
        con = duckdb.connect(str(self.db_path))
        for r in rows:
            con.execute(
                """
                insert or replace into external_market_quotes
                (record_id, entity_type, entity_name, entity_code, quote_date, open_price, high_price,
                 low_price, close_price, volume, amount, change_pct, turnover_rate, pe_ttm, pb,
                 data_source, api_name, source_grade, fetched_at, normalized_at, raw_cache_id, metadata_json)
                values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    r["record_id"], r["entity_type"], r["entity_name"], r["entity_code"],
                    r.get("quote_date"), r.get("open_price"), r.get("high_price"), r.get("low_price"),
                    r.get("close_price"), r.get("volume"), r.get("amount"), r.get("change_pct"),
                    r.get("turnover_rate"), r.get("pe_ttm"), r.get("pb"),
                    r["data_source"], r["api_name"], r["source_grade"], r["fetched_at"],
                    r["normalized_at"], r.get("raw_cache_id"), r.get("metadata_json", "{}"),
                ],
            )
        con.close()

    def insert_economic_calendar_records(self, rows: list[dict]) -> None:
        if not rows:
            return
        con = duckdb.connect(str(self.db_path))
        for r in rows:
            con.execute(
                """
                insert or replace into external_economic_calendar
                (record_id, event_date, event_time, country, event_name, importance, previous_value,
                 forecast_value, actual_value, unit, data_source, api_name, source_grade,
                 fetched_at, normalized_at, raw_cache_id, metadata_json)
                values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    r["record_id"], r["event_date"], r["event_time"], r["country"], r["event_name"],
                    r["importance"], r["previous_value"], r["forecast_value"], r["actual_value"],
                    r["unit"], r["data_source"], r["api_name"], r["source_grade"], r["fetched_at"],
                    r["normalized_at"], r["raw_cache_id"], r["metadata_json"],
                ],
            )
        con.close()

    def insert_company_mappings(self, mappings: list[CompanySymbolMapping]) -> None:
        if not mappings:
            return
        con = duckdb.connect(str(self.db_path))
        for m in mappings:
            con.execute(
                """
                insert or replace into external_company_mapping
                (mapping_id, company_name_canonical, symbol, name_matched, market, data_source,
                 source_grade, mapped_at, confidence, metadata_json)
                values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    m.mapping_id, m.company_name_canonical, m.symbol, m.name_matched, m.market,
                    m.data_source, m.source_grade, m.mapped_at, m.confidence, m.metadata_json,
                ],
            )
        con.close()

    def export_parquets(self, output_dir: Path) -> dict[str, str]:
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        con = duckdb.connect(str(self.db_path))
        tables = [
            "normalized_external_data",
            "external_company_mapping",
            "external_macro_data",
            "external_market_quotes",
            "external_economic_calendar",
        ]
        paths: dict[str, str] = {}
        for table in tables:
            try:
                path = output_dir / f"{table}.parquet"
                con.execute(f"COPY {table} TO '{path.as_posix()}' (FORMAT PARQUET)")
                paths[table] = str(path)
            except Exception:
                pass
        con.close()
        return paths
