from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, Optional

SourceInterface = Literal["akshare", "tushare", "official"]
DataCategory = Literal[
    "market_quote",
    "company_basic",
    "financial_report",
    "macro_economy",
    "economic_calendar",
    "industry_data",
    "index_data",
]
EntityType = Literal["company", "index", "macro_indicator", "industry", "economic_event"]
SourceGrade = Literal["A", "B", "C"]
PeriodType = Literal["spot", "daily", "weekly", "monthly", "quarterly", "annual", "event"]


@dataclass
class RawCacheRecord:
    """Registry entry for a raw external data fetch."""

    cache_id: str
    source_interface: SourceInterface
    api_name: str
    params_json: str
    fetched_at: str
    parquet_path: str
    record_count: int
    status: str
    error_msg: Optional[str] = None
    ttl_seconds: int = 86400


@dataclass
class NormalizedExternalRecord:
    """Standardized external data record ready for research layer consumption."""

    record_id: str
    data_source: SourceInterface
    api_name: str
    data_category: DataCategory
    entity_type: EntityType
    entity_name: Optional[str]
    entity_code: Optional[str]
    metric_name: Optional[str]
    metric_value: Optional[str]
    metric_value_numeric: Optional[float]
    period_type: PeriodType
    period_label: Optional[str]
    unit: Optional[str]
    currency: Optional[str] = None
    fetched_at: str = ""
    normalized_at: str = ""
    source_grade: SourceGrade = "C"
    research_ready: bool = False
    raw_cache_id: Optional[str] = None
    metadata_json: str = "{}"


@dataclass
class CompanySymbolMapping:
    """Mapping between canonical company name and market symbol."""

    mapping_id: str
    company_name_canonical: str
    symbol: str
    name_matched: str
    market: str
    data_source: SourceInterface
    source_grade: SourceGrade
    mapped_at: str
    confidence: float = 0.0
    metadata_json: str = "{}"


@dataclass
class ExternalDataCollectionConfig:
    """Configuration for an external data collection run."""

    akshare_enabled: bool = True
    tushare_enabled: bool = False
    tushare_token: Optional[str] = None
    official_enabled: bool = False
    company_limit: int = 8
    raw_cache_dir: str = "data/external_raw"
    external_db_path: str = "data/external.duckdb"
    enable_raw_cache: bool = True
    akshare_apis: list[str] = field(default_factory=lambda: [
        "stock_zh_a_spot_em",
        "stock_individual_info_em",
        "stock_zh_index_spot_em",
        "stock_sector_spot",
        "macro_china_gdp",
        "macro_china_cpi",
        "macro_china_ppi",
    ])
    tushare_apis: list[str] = field(default_factory=lambda: [
        "gdp",
        "cpi",
        "ppi",
        "money_supply",
        "trade_cal",
        "stock_basic",
    ])
