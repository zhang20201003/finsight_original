from __future__ import annotations

import hashlib
import json
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import duckdb
import pandas as pd

from .external_data_schema import RawCacheRecord, SourceInterface
from .utils import json_dumps


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _cache_id(source: SourceInterface, api: str, params: dict) -> str:
    payload = f"{source}:{api}:{json.dumps(params, sort_keys=True, ensure_ascii=False)}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


class RawCacheManager:
    """Manages raw response caching for external data fetches."""

    def __init__(self, cache_dir: Path, db_path: Path, ttl_seconds: int = 86400):
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = db_path
        self.ttl_seconds = ttl_seconds
        self._ensure_registry()

    def _ensure_registry(self) -> None:
        con = duckdb.connect(str(self.db_path))
        con.execute(
            """
            create table if not exists raw_cache_registry (
                cache_id varchar primary key,
                source_interface varchar not null,
                api_name varchar not null,
                params_json varchar not null,
                fetched_at varchar not null,
                parquet_path varchar not null,
                record_count integer not null,
                status varchar not null,
                error_msg varchar,
                ttl_seconds integer not null default 86400
            )
            """
        )
        con.close()

    def save(
        self,
        source: SourceInterface,
        api: str,
        params: dict,
        df: Optional[pd.DataFrame],
        status: str = "ok",
        error_msg: Optional[str] = None,
    ) -> RawCacheRecord:
        cache_id_val = _cache_id(source, api, params)
        ts = _now_iso()
        safe_api = api.replace("/", "_")
        filename = f"{source}_{safe_api}_{cache_id_val}_{int(time.time())}.parquet"
        parquet_path = self.cache_dir / filename
        record_count = 0

        if df is not None and not df.empty:
            record_count = len(df)
            # Use DuckDB to write parquet to avoid pyarrow dependency
            con = duckdb.connect(":memory:")
            con.register("cache_df", df)
            con.execute(f"COPY cache_df TO '{parquet_path.as_posix()}' (FORMAT PARQUET)")
            con.close()
        else:
            # Write empty schema for traceability via DuckDB
            con = duckdb.connect(":memory:")
            empty_df = pd.DataFrame({"__placeholder": []})
            con.register("empty_df", empty_df)
            con.execute(f"COPY empty_df TO '{parquet_path.as_posix()}' (FORMAT PARQUET)")
            con.close()

        record = RawCacheRecord(
            cache_id=cache_id_val,
            source_interface=source,
            api_name=api,
            params_json=json_dumps(params),
            fetched_at=ts,
            parquet_path=str(parquet_path),
            record_count=record_count,
            status=status,
            error_msg=error_msg,
            ttl_seconds=self.ttl_seconds,
        )

        con = duckdb.connect(str(self.db_path))
        con.execute(
            """
            insert or replace into raw_cache_registry
            (cache_id, source_interface, api_name, params_json, fetched_at, parquet_path, record_count, status, error_msg, ttl_seconds)
            values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                record.cache_id,
                record.source_interface,
                record.api_name,
                record.params_json,
                record.fetched_at,
                record.parquet_path,
                record.record_count,
                record.status,
                record.error_msg,
                record.ttl_seconds,
            ],
        )
        con.close()
        return record

    def load(self, source: SourceInterface, api: str, params: dict) -> Optional[pd.DataFrame]:
        cache_id_val = _cache_id(source, api, params)
        con = duckdb.connect(str(self.db_path))
        row = con.execute(
            "select parquet_path, fetched_at, ttl_seconds from raw_cache_registry where cache_id = ?",
            [cache_id_val],
        ).fetchone()
        con.close()
        if row is None:
            return None
        parquet_path, fetched_at, ttl = row
        fetched_ts = datetime.fromisoformat(fetched_at)
        age_seconds = (datetime.now(timezone.utc) - fetched_ts).total_seconds()
        if age_seconds > ttl:
            return None
        path = Path(parquet_path)
        if not path.exists():
            return None
        # Use DuckDB to read parquet to avoid pyarrow dependency
        con = duckdb.connect(":memory:")
        result = con.execute(f"SELECT * FROM '{path.as_posix()}'").fetchdf()
        con.close()
        return result

    def list_recent(self, limit: int = 100) -> list[RawCacheRecord]:
        con = duckdb.connect(str(self.db_path))
        rows = con.execute(
            """
            select cache_id, source_interface, api_name, params_json, fetched_at, parquet_path,
                   record_count, status, error_msg, ttl_seconds
            from raw_cache_registry
            order by fetched_at desc
            limit ?
            """,
            [limit],
        ).fetchall()
        con.close()
        return [
            RawCacheRecord(
                cache_id=r[0],
                source_interface=r[1],
                api_name=r[2],
                params_json=r[3],
                fetched_at=r[4],
                parquet_path=r[5],
                record_count=r[6],
                status=r[7],
                error_msg=r[8],
                ttl_seconds=r[9],
            )
            for r in rows
        ]


class AKShareCollector:
    """8A collector using AKShare for broad-coverage public financial data."""

    def __init__(self, cache_manager: RawCacheManager):
        self.cache = cache_manager
        self.source: SourceInterface = "akshare"

    def _fetch(self, api: str, params: dict, fetch_fn) -> pd.DataFrame:
        cached = self.cache.load(self.source, api, params)
        if cached is not None:
            return cached
        try:
            df = fetch_fn()
            if df is None:
                df = pd.DataFrame()
            self.cache.save(self.source, api, params, df, status="ok")
            return df
        except Exception as exc:
            self.cache.save(self.source, api, params, None, status="error", error_msg=str(exc)[:500])
            raise

    def stock_zh_a_spot_em(self) -> pd.DataFrame:
        import akshare as ak
        return self._fetch("stock_zh_a_spot_em", {}, ak.stock_zh_a_spot_em)

    def stock_individual_info_em(self, symbol: str) -> pd.DataFrame:
        import akshare as ak
        return self._fetch("stock_individual_info_em", {"symbol": symbol}, lambda: ak.stock_individual_info_em(symbol=symbol))

    def stock_zh_index_spot_em(self) -> pd.DataFrame:
        import akshare as ak
        return self._fetch("stock_zh_index_spot_em", {}, ak.stock_zh_index_spot_em)

    def stock_sector_spot(self) -> pd.DataFrame:
        import akshare as ak
        return self._fetch("stock_sector_spot", {}, ak.stock_sector_spot)

    def macro_china_gdp(self) -> pd.DataFrame:
        import akshare as ak
        return self._fetch("macro_china_gdp", {}, ak.macro_china_gdp)

    def macro_china_cpi(self) -> pd.DataFrame:
        import akshare as ak
        return self._fetch("macro_china_cpi", {}, ak.macro_china_cpi)

    def macro_china_ppi(self) -> pd.DataFrame:
        import akshare as ak
        return self._fetch("macro_china_ppi", {}, ak.macro_china_ppi)

    def stock_zh_a_daily(self, symbol: str, start_date: str, end_date: str) -> pd.DataFrame:
        import akshare as ak
        return self._fetch(
            "stock_zh_a_daily",
            {"symbol": symbol, "start_date": start_date, "end_date": end_date},
            lambda: ak.stock_zh_a_daily(symbol=symbol, start_date=start_date, end_date=end_date),
        )

    def stock_financial_report_sina(self, symbol: str) -> pd.DataFrame:
        import akshare as ak
        return self._fetch(
            "stock_financial_report_sina",
            {"symbol": symbol},
            lambda: ak.stock_financial_report_sina(stock=symbol),
        )

    def stock_yjbb_em(self, date: Optional[str] = None) -> pd.DataFrame:
        import akshare as ak
        params = {"date": date} if date else {}
        return self._fetch("stock_yjbb_em", params, lambda: ak.stock_yjbb_em(date=date))

    def stock_jgdy_tj_em(self, date: Optional[str] = None) -> pd.DataFrame:
        import akshare as ak
        params = {"date": date} if date else {}
        return self._fetch("stock_jgdy_tj_em", params, lambda: ak.stock_jgdy_tj_em(date=date))

    def index_stock_cons_csindex(self, symbol: str = "000001") -> pd.DataFrame:
        import akshare as ak
        return self._fetch(
            "index_stock_cons_csindex",
            {"symbol": symbol},
            lambda: ak.index_stock_cons_csindex(symbol=symbol),
        )

    def stock_info_a_code_name(self) -> pd.DataFrame:
        import akshare as ak
        return self._fetch("stock_info_a_code_name", {}, ak.stock_info_a_code_name)


class TushareCollector:
    """8A collector using Tushare for structured research-grade macro and market data."""

    def __init__(self, cache_manager: RawCacheManager, token: Optional[str] = None):
        self.cache = cache_manager
        self.source: SourceInterface = "tushare"
        self.token = token
        self._pro = None

    def _get_pro(self):
        if self._pro is None:
            import tushare as ts
            if self.token:
                ts.set_token(self.token)
            self._pro = ts.pro_api()
        return self._pro

    def _fetch(self, api: str, params: dict, fetch_fn) -> pd.DataFrame:
        cached = self.cache.load(self.source, api, params)
        if cached is not None:
            return cached
        try:
            df = fetch_fn()
            if df is None:
                df = pd.DataFrame()
            self.cache.save(self.source, api, params, df, status="ok")
            return df
        except Exception as exc:
            self.cache.save(self.source, api, params, None, status="error", error_msg=str(exc)[:500])
            raise

    def gdp(self) -> pd.DataFrame:
        pro = self._get_pro()
        return self._fetch("gdp", {}, lambda: pro.gdp())

    def cpi(self) -> pd.DataFrame:
        pro = self._get_pro()
        return self._fetch("cpi", {}, lambda: pro.cpi())

    def ppi(self) -> pd.DataFrame:
        pro = self._get_pro()
        return self._fetch("ppi", {}, lambda: pro.ppi())

    def money_supply(self) -> pd.DataFrame:
        pro = self._get_pro()
        return self._fetch("money_supply", {}, lambda: pro.money_supply())

    def trade_cal(self, exchange: str = "SSE", start_date: str = "20250101", end_date: str = "20251231") -> pd.DataFrame:
        pro = self._get_pro()
        params = {"exchange": exchange, "start_date": start_date, "end_date": end_date}
        return self._fetch("trade_cal", params, lambda: pro.trade_cal(exchange=exchange, start_date=start_date, end_date=end_date))

    def stock_basic(self, exchange: str = "", list_status: str = "L") -> pd.DataFrame:
        pro = self._get_pro()
        params = {"exchange": exchange, "list_status": list_status}
        return self._fetch("stock_basic", params, lambda: pro.stock_basic(exchange=exchange, list_status=list_status))

    def daily(self, ts_code: str = "", trade_date: str = "") -> pd.DataFrame:
        pro = self._get_pro()
        params = {"ts_code": ts_code, "trade_date": trade_date}
        return self._fetch("daily", params, lambda: pro.daily(ts_code=ts_code, trade_date=trade_date))

    def fina_indicator(self, ts_code: str = "", period: str = "") -> pd.DataFrame:
        pro = self._get_pro()
        params = {"ts_code": ts_code, "period": period}
        return self._fetch("fina_indicator", params, lambda: pro.fina_indicator(ts_code=ts_code, period=period))

    def eco_cal(self, date: str = "", start_date: str = "", end_date: str = "") -> pd.DataFrame:
        pro = self._get_pro()
        params = {"date": date, "start_date": start_date, "end_date": end_date}
        return self._fetch("eco_cal", params, lambda: pro.eco_cal(date=date, start_date=start_date, end_date=end_date))
