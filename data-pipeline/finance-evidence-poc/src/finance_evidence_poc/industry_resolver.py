from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Optional

import duckdb
from rapidfuzz import fuzz, process

# AKShare is imported lazily to avoid proxy issues at module load time


# 行业名称 → 内部规则包别名映射
# AKShare 返回的"行业"字段示例：银行Ⅱ、调味发酵品Ⅱ、证券Ⅱ、白酒Ⅱ
INDUSTRY_ALIAS_MAP = {
    # 银行业
    "银行": "banking",
    "银行Ⅱ": "banking",
    "银行Ⅲ": "banking",
    # 证券/期货
    "证券": "securities",
    "证券Ⅱ": "securities",
    "证券Ⅲ": "securities",
    "期货": "securities",
    "多元金融": "securities",
    # 保险
    "保险": "insurance",
    "保险Ⅱ": "insurance",
    # 食品饮料
    "调味发酵品": "food_beverage",
    "调味发酵品Ⅱ": "food_beverage",
    "调味发酵品Ⅲ": "food_beverage",
    "白酒": "food_beverage",
    "白酒Ⅱ": "food_beverage",
    "白酒Ⅲ": "food_beverage",
    "啤酒": "food_beverage",
    "啤酒Ⅱ": "food_beverage",
    "非白酒": "food_beverage",
    "食品加工": "food_beverage",
    "食品加工Ⅱ": "food_beverage",
    # 汽车制造
    "乘用车": "automotive",
    "乘用车Ⅱ": "automotive",
    "商用车": "automotive",
    "商用车Ⅱ": "automotive",
    "汽车零部件": "automotive",
    "汽车零部件Ⅱ": "automotive",
    # 医药
    "化学制药": "pharma",
    "化学制药Ⅱ": "pharma",
    "中药": "pharma",
    "中药Ⅱ": "pharma",
    "生物制品": "pharma",
    "生物制品Ⅱ": "pharma",
    "医药商业": "pharma",
    "医药商业Ⅱ": "pharma",
    # 软件/IT
    "软件开发": "software_it",
    "软件开发Ⅱ": "software_it",
    "计算机设备": "software_it",
    "计算机设备Ⅱ": "software_it",
    "IT服务": "software_it",
    "IT服务Ⅱ": "software_it",
    # 半导体
    "半导体": "semiconductor",
    "半导体Ⅱ": "semiconductor",
    # 电力/能源
    "电力": "power_energy",
    "电力Ⅱ": "power_energy",
    "电力Ⅲ": "power_energy",
    "热力": "power_energy",
    "热力Ⅱ": "power_energy",
    # 化工
    "化学原料": "chemicals",
    "化学原料Ⅱ": "chemicals",
    "化学制品": "chemicals",
    "化学制品Ⅱ": "chemicals",
    # 环保
    "环境治理": "environmental",
    "环境治理Ⅱ": "environmental",
    # 通信/电子
    "通信设备": "telecom_electronics",
    "通信设备Ⅱ": "telecom_electronics",
    "军工电子": "telecom_electronics",
    "军工电子Ⅱ": "telecom_electronics",
    "消费电子": "telecom_electronics",
    "消费电子Ⅱ": "telecom_electronics",
    # 家电
    "白色家电": "home_appliances",
    "白色家电Ⅱ": "home_appliances",
    "黑色家电": "home_appliances",
    "黑色家电Ⅱ": "home_appliances",
    # 航空/军工
    "航空装备": "aerospace",
    "航空装备Ⅱ": "aerospace",
    "航天装备": "aerospace",
    "航天装备Ⅱ": "aerospace",
    # 新材料
    "电子化学品": "new_materials",
    "电子化学品Ⅱ": "new_materials",
    "金属新材料": "new_materials",
    "金属新材料Ⅱ": "new_materials",
}


# 启发式关键词映射（AKShare查询失败时的fallback）
HEURISTIC_KEYWORDS = {
    "banking": ["银行", "农商行", "城商行", "村镇银行"],
    "securities": ["证券", "期货", "投行", "券商"],
    "insurance": ["保险", "人寿", "财险", "太保", "平安保险"],
    "food_beverage": ["白酒", "啤酒", "食品", "饮料", "乳业", "榨菜", "酱油", "醋", "调味品"],
    "automotive": ["汽车", "整车", "客车", "货车", "卡车"],
    "pharma": ["药业", "制药", "生物", "医药", "医疗", "健康"],
    "software_it": ["软件", "信息", "科技", "网络", "办公", "数据", "智能"],
    "semiconductor": ["半导体", "芯片", "集成电路", "微电子"],
    "power_energy": ["电力", "热电", "火电", "水电", "风电", "光伏", "能源"],
    "chemicals": ["化工", "化学", "材料"],
    "environmental": ["环保", "环境", "水务", "污水处理"],
    "telecom_electronics": ["通信", "电子", "光电", "导航", "雷达"],
    "home_appliances": ["家电", "电器", "海尔", "美的", "格力"],
    "aerospace": ["航空", "航天", "飞机", "军工", "重机"],
    "new_materials": ["新材", "材料", "复合"],
}


def _extract_company_short_name(company_name: str) -> str:
    """从完整公司名提取简称，用于AKShare模糊匹配。"""
    if not company_name:
        return ""
    # 去掉常见的后缀
    name = re.sub(r"股份有限公司$", "", company_name)
    name = re.sub(r"有限公司$", "", name)
    name = re.sub(r"集团公司$", "", name)
    name = re.sub(r"集团$", "", name)
    name = re.sub(r"有限责任公司$", "", name)
    name = re.sub(r"\s+", "", name)
    return name.strip()


class IndustryResolver:
    """
    公司名 → 行业分类解析器。
    
    流程：
    1. 查本地 DuckDB 缓存
    2. 未命中 → AKShare 查询（全量代码表模糊匹配 + 个股信息查询）
    3. AKShare 失败 → 启发式关键词 fallback
    4. 结果写入缓存
    """

    def __init__(self, cache_path: Optional[Path] = None, ttl_hours: int = 168):
        self.cache_path = Path(cache_path or "data/industry_cache.duckdb")
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        self.ttl_hours = ttl_hours
        self._con: Optional[duckdb.DuckDBPyConnection] = None
        self._stock_code_map: Optional[dict[str, str]] = None
        self._ensure_cache_table()

    def _db(self) -> duckdb.DuckDBPyConnection:
        if self._con is None:
            self._con = duckdb.connect(str(self.cache_path))
        return self._con

    def _ensure_cache_table(self) -> None:
        self._db().execute(
            """
            CREATE TABLE IF NOT EXISTS company_industry (
                company_name VARCHAR PRIMARY KEY,
                stock_code VARCHAR,
                stock_name VARCHAR,
                industry_raw VARCHAR,
                industry_alias VARCHAR,
                source VARCHAR NOT NULL,  -- 'akshare', 'heuristic', 'manual'
                confidence FLOAT NOT NULL DEFAULT 1.0,
                fetched_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )

    def _load_stock_code_map(self) -> dict[str, str]:
        """从AKShare加载全量A股代码名称映射，缓存到内存。"""
        if self._stock_code_map is not None:
            return self._stock_code_map
        
        # 尝试从缓存表加载
        try:
            df = self._db().execute(
                "SELECT stock_name, stock_code FROM company_industry WHERE source = 'akshare_code_map'"
            ).fetchdf()
            if len(df) > 5000:
                self._stock_code_map = dict(zip(df["stock_name"], df["stock_code"]))
                return self._stock_code_map
        except Exception:
            pass

        # AKShare查询
        old_env = {k: os.environ.pop(k, None) for k in ["HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"]}
        try:
            import akshare as ak
            df = ak.stock_info_a_code_name()
            self._stock_code_map = dict(zip(df["name"].astype(str), df["code"].astype(str)))
            # 写入缓存（用特殊source标记）
            self._db().execute("DELETE FROM company_industry WHERE source = 'akshare_code_map'")
            for name, code in self._stock_code_map.items():
                self._db().execute(
                    """
                    INSERT INTO company_industry (company_name, stock_code, stock_name, industry_raw, industry_alias, source, confidence)
                    VALUES (?, ?, ?, ?, ?, 'akshare_code_map', 1.0)
                    """,
                    [name, code, name, None, None],
                )
            return self._stock_code_map
        finally:
            for k, v in old_env.items():
                if v is not None:
                    os.environ[k] = v

    def _fetch_industry_from_akshare(self, company_name: str) -> Optional[tuple[str, str, str, float]]:
        """
        通过AKShare查询公司行业。
        返回: (stock_code, stock_name, industry_raw, confidence)
        """
        code_map = self._load_stock_code_map()
        short_name = _extract_company_short_name(company_name)
        
        if not short_name:
            return None

        # 模糊匹配
        candidates = list(code_map.keys())
        matches = process.extract(short_name, candidates, scorer=fuzz.WRatio, limit=3)
        if not matches:
            return None

        best_match, score, _ = matches[0]
        if score < 60:
            return None

        stock_code = code_map[best_match]
        confidence = min(score / 100.0, 1.0)

        # 查询个股信息获取行业
        old_env = {k: os.environ.pop(k, None) for k in ["HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"]}
        try:
            import akshare as ak
            info = ak.stock_individual_info_em(symbol=stock_code)
            industry_row = info[info["item"] == "行业"]
            if industry_row.empty:
                return None
            industry_raw = str(industry_row["value"].values[0])
            return stock_code, best_match, industry_raw, confidence
        except Exception:
            return None
        finally:
            for k, v in old_env.items():
                if v is not None:
                    os.environ[k] = v

    def _heuristic_resolve(self, company_name: str) -> Optional[tuple[str, float]]:
        """启发式关键词匹配。"""
        if not company_name:
            return None
        for alias, keywords in HEURISTIC_KEYWORDS.items():
            for kw in keywords:
                if kw in company_name:
                    return alias, 0.6  # 启发式匹配的置信度较低
        return None

    def resolve(self, company_name: str) -> tuple[Optional[str], float]:
        """
        解析公司所属行业规则包别名。
        
        返回: (industry_alias, confidence)
        industry_alias 为 None 表示未知行业，使用通用规则。
        """
        if not company_name:
            return None, 0.0

        # 1. 查缓存
        cached = self._db().execute(
            "SELECT industry_alias, confidence, fetched_at FROM company_industry WHERE company_name = ? AND source != 'akshare_code_map'",
            [company_name],
        ).fetchone()

        if cached:
            industry_alias, conf, _ = cached
            # 即使缓存命中，industry_alias 可能为 None（AKShare查询过但没查到）
            return industry_alias, float(conf)

        # 2. AKShare查询
        ak_result = self._fetch_industry_from_akshare(company_name)
        if ak_result:
            stock_code, stock_name, industry_raw, confidence = ak_result
            industry_alias = INDUSTRY_ALIAS_MAP.get(industry_raw)
            source = "akshare"
            self._db().execute(
                """
                INSERT INTO company_industry (company_name, stock_code, stock_name, industry_raw, industry_alias, source, confidence)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(company_name) DO UPDATE SET
                    stock_code = excluded.stock_code,
                    stock_name = excluded.stock_name,
                    industry_raw = excluded.industry_raw,
                    industry_alias = excluded.industry_alias,
                    source = excluded.source,
                    confidence = excluded.confidence,
                    fetched_at = current_timestamp
                """,
                [company_name, stock_code, stock_name, industry_raw, industry_alias, source, confidence],
            )
            return industry_alias, confidence

        # 3. 启发式fallback
        heuristic = self._heuristic_resolve(company_name)
        if heuristic:
            alias, conf = heuristic
            self._db().execute(
                """
                INSERT INTO company_industry (company_name, stock_code, stock_name, industry_raw, industry_alias, source, confidence)
                VALUES (?, NULL, NULL, NULL, ?, 'heuristic', ?)
                ON CONFLICT(company_name) DO UPDATE SET
                    industry_alias = excluded.industry_alias,
                    source = excluded.source,
                    confidence = excluded.confidence,
                    fetched_at = now()
                """,
                [company_name, alias, conf],
            )
            return alias, conf

        # 4. 完全未知，记录为NULL
        self._db().execute(
            """
            INSERT INTO company_industry (company_name, stock_code, stock_name, industry_raw, industry_alias, source, confidence)
            VALUES (?, NULL, NULL, NULL, NULL, 'unknown', 0.0)
            ON CONFLICT(company_name) DO NOTHING
            """,
            [company_name],
        )
        return None, 0.0

    def close(self) -> None:
        if self._con:
            self._con.close()
            self._con = None

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
