from __future__ import annotations

import re
from typing import Optional

from bs4 import BeautifulSoup

from .schema import DocumentRecord, FinancialFactRecord, TableChunkRecord
from .industry_rules import get_rules_for_industry
from .industry_resolver import IndustryResolver

from .utils import json_dumps, sha256_text

NUMERIC_RE = re.compile(r"\d")
UNIT_RE = re.compile(r"单位[:：]?\s*([^\s，,；;]+)")
CURRENCY_RE = re.compile(r"币种[:：]?\s*([^\s，,；;]+)")

ALLOWED_FACT_TITLES = [
    "主要会计数据",
    "主要财务指标",
    "分季度主要财务指标",
    "非经常性损益",
]

PERIOD_ALLOW_RE = re.compile(
    r"(20\d{2}年|20\d{2}\s*年末|20\d{2}\s*年末?|20\d{2}|第一季度|第二季度|第三季度|第四季度|本期|上期|期末|期初)"
)
PERCENT_LABEL_RE = re.compile(r"增减|同比|比上年|变化|百分点|比率|收益率|毛利率|占比")
PERCENT_VALUE_RE = re.compile(r"%|百分点|增加|减少")
NUMERIC_VALUE_RE = re.compile(r"-?\d+(?:,\d{3})*(?:\.\d+)?")

COMPANY_CANONICAL_REPLACEMENTS = [
    ("Eank 中国光大银行", "中国光大银行股份有限公司"),
    ("2025 申万宏源集团股份有限公司", "申万宏源集团股份有限公司"),
    ("国泰海通证券股份有限公司", "国泰海通证券股份有限公司"),
]

METRIC_CANONICAL_RULES = [
    (re.compile(r"^营业收入(\(元\))?$"), "营业收入"),
    (re.compile(r"^归属于上市公司股东的净利润(\(元\))?$"), "归母净利润"),
    (re.compile(r"^归属于上市公司股东的扣除非经常性损益的净利润(\(元\))?$"), "扣非归母净利润"),
    (re.compile(r"^归属于上市公司股东的扣除非经常性损益后的净利润(\(元\))?$"), "扣非归母净利润"),
    (re.compile(r"^经营活动产生的现金流量净额(\(元\))?$"), "经营现金流净额"),
    (re.compile(r"^总资产(\(元\))?$"), "总资产"),
    (re.compile(r"^资产总额(\(元\))?$"), "总资产"),
    (re.compile(r"^负债总额(\(元\))?$"), "负债总额"),
    (re.compile(r"^归属于上市公司股东的净资产(\(元\))?$"), "归母净资产"),
    (re.compile(r"^基本每股收益(\(元/股\))?$"), "基本每股收益"),
    (re.compile(r"^扣除非经常性损益后的基本每股收益(\(元/股\))?$"), "扣非基本每股收益"),
    (re.compile(r"^稀释每股收益(\(元/股\))?$"), "稀释每股收益"),
    (re.compile(r"^加权平均净资产收益率(\(%\))?$"), "加权平均净资产收益率"),
    (re.compile(r"^扣除非经常性损益后的加权平均净资产收益率(\(%\))?$"), "扣非加权平均净资产收益率"),
    (re.compile(r"^利润总额(\(元\))?$"), "利润总额"),
    (re.compile(r"^净利润(\(元\))?$"), "净利润"),
    (re.compile(r"^资产负债率(\(%\))?$"), "资产负债率"),
    (re.compile(r"^流动比率(\(%\))?$"), "流动比率"),
    (re.compile(r"^流动比率$"), "流动比率"),
    (re.compile(r"^速动比率(\(%\))?$"), "速动比率"),
    (re.compile(r"^速动比率$"), "速动比率"),
    (re.compile(r"^利息保障倍数$"), "利息保障倍数"),
    (re.compile(r"^现金利息保障倍数$"), "现金利息保障倍数"),
    # 扩展：更多公司年报中的变体表述
    (re.compile(r"^归属于公司普通股股东的净利润(\(元\))?"), "归母净利润"),
    (re.compile(r"^归属于母公司股东的净利润(\(元\))?"), "归母净利润"),
    (re.compile(r"^归属于母公司普通股股东的净利润(\(元\))?"), "归母净利润"),
    (re.compile(r"^归属于本行股东的净利润(\(元\))?"), "归母净利润"),
    (re.compile(r"^净利润\(归属于母公司股东\)(\(元\))?"), "归母净利润"),
    (re.compile(r"^扣除非经常性损益后归属于公司普通股股东的净利润(\(元\))?"), "扣非归母净利润"),
    (re.compile(r"^归属于母公司股东的扣除非经常性损益的净利润(\(元\))?"), "扣非归母净利润"),
    (re.compile(r"^扣除非经常性损益后归属于母公司普通股股东的净利润(\(元\))?"), "扣非归母净利润"),
    (re.compile(r"^扣除非经常性损益后归属于本行股东的净利润(\(元\))?"), "扣非归母净利润"),
    (re.compile(r"^归属于母公司股东的权益(\(元\))?"), "归母净资产"),
    (re.compile(r"^营业利润(\(元\))?"), "营业利润"),
    (re.compile(r"^其他综合收益(\(元\))?"), "其他综合收益"),
    (re.compile(r"^每股经营活动产生的现金流量净额(\(元/股\))?"), "每股经营现金流"),
    (re.compile(r"^研发投入占营业收入的比例(\(%\))?"), "研发收入比"),
    (re.compile(r"^扣除股份支付影响后的净利润(\(元\))?"), "扣非归母净利润"),
    (re.compile(r"^净利差(\(%\))?"), "净利差"),
    (re.compile(r"^净利息收益率(\(%\))?"), "净利息收益率"),
    (re.compile(r"^平均总资产回报率(\(%\))?"), "平均总资产回报率"),
    (re.compile(r"^成本占收入比率(\(%\))?"), "成本占收入比率"),
    (re.compile(r"^成本收入比(\(%\))?"), "成本占收入比率"),
    (re.compile(r"^利息净收入(\(元\))?"), "利息净收入"),
    (re.compile(r"^手续费及佣金净收入占营业收入比率(\(%\))?"), "手续费及佣金净收入占营业收入比率"),
    (re.compile(r"^贷款和垫款总额(\(元\))?"), "贷款和垫款总额"),
    (re.compile(r"^客户存款总额(\(元\))?"), "客户存款总额"),
    (re.compile(r"^归属于本行普通股股东的基本每股收益(\(元/股\))?"), "基本每股收益"),
    (re.compile(r"^归属于本行普通股股东的净利润(\(元\))?"), "归母净利润"),
    (re.compile(r"^归属于本行普通股股东的平均净资产收益率(\(%\))?"), "加权平均净资产收益率"),
    (re.compile(r"^归属于本行普通股股东的每股净资产(\(人民币元\))?"), "归母净资产"),
    (re.compile(r"^所有者权益总额(\(元\))?"), "归母净资产"),
    (re.compile(r"^扣除非经常性损益后净利润(\(元\))?"), "扣非归母净利润"),
]

RESEARCH_WHITELIST_METRICS = {
    "营业收入",
    "归母净利润",
    "扣非归母净利润",
    "经营现金流净额",
    "总资产",
    "归母净资产",
    "基本每股收益",
    "稀释每股收益",
    "加权平均净资产收益率",
    "利润总额",
    "负债总额",
    "资产负债率",
    "流动比率",
    "速动比率",
    "营业利润",
    "其他综合收益",
    "每股经营现金流",
    "研发收入比",
}

MONETARY_METRICS = {
    "营业收入",
    "归母净利润",
    "扣非归母净利润",
    "经营现金流净额",
    "总资产",
    "归母净资产",
    "利润总额",
    "净利润",
    "负债总额",
}

PER_SHARE_METRICS = {"基本每股收益", "稀释每股收益", "扣非基本每股收益", "每股经营现金流"}
PERCENT_METRICS = {"加权平均净资产收益率", "扣非加权平均净资产收益率", "资产负债率", "研发收入比"}

# 噪音指标过滤：这些行不应该作为核心财务事实提取
SKIP_METRIC_NAMES = {"合计", "其他", "总计", "其中", "减:", "加:", "小计", "项目"}
SKIP_METRIC_PATTERNS = [
    re.compile(r"^减[：:]"),
    re.compile(r"^加[：:]"),
    re.compile(r"^其中[：:]"),
    re.compile(r"^非流动性资产处置损益"),
    re.compile(r"^计入当期损益的政府补助"),
    re.compile(r"^除同公司正常经营业务相关的有效套期保值业务外"),
    re.compile(r"^除上述各项之外的其他营业外收入和支出"),
    re.compile(r"^其他符合非经常性损益定义的损益项目"),
    re.compile(r"^单独进行减值测试的应收款项减值准备转回"),
    re.compile(r"^对外捐赠"),
    re.compile(r"^债务重组损益"),
    re.compile(r"^委托他人投资或管理资产的损益"),
    re.compile(r"^权益法核算的长期股权投资收益"),
    re.compile(r"^非流动资产毁损报废损失"),
    re.compile(r"^其他营业外收支净额"),
    re.compile(r"^非流动资产处置损失合计"),
    re.compile(r"^非流动资产处置利得合计"),
    re.compile(r"^滞纳金"),
    re.compile(r"^政府补助$"),
    re.compile(r"^少数股东权益影响额"),
    re.compile(r"^所得税影响额"),
    re.compile(r"^固定资产处置损失"),
    re.compile(r"^一级资本净额$"),
    re.compile(r"^二级资本净额$"),
    re.compile(r"^核心一级资本净额$"),
    re.compile(r"^EBITDA"),
    re.compile(r"^利息偿付率"),
    re.compile(r"^贷款偿还率"),
    re.compile(r"^拨备覆盖率$"),
    re.compile(r"^手续费及佣金净收入$"),
    re.compile(r"^赔偿款$"),
    re.compile(r"^非流动资产毁损报废利得$"),
    re.compile(r"^非流动资产毁损报废损失$"),
    re.compile(r"^受托经营取得的托管费收入$"),
    re.compile(r"^成本法核算的长期股权投资收益$"),
    re.compile(r"^处置非流动资产收益$"),
    re.compile(r"^代扣个人所得税手续费返还$"),
    re.compile(r"^使用权资产处置收益$"),
    re.compile(r"^资产处置损益$"),
    re.compile(r"^信用减值损失$"),
    re.compile(r"^其他非经常性损益净额$"),
    re.compile(r"^归属于本行股东的非经常性损益$"),
    re.compile(r"^采用公允价值模式进行后续计量的投资性房地产公允价值变动产生的损益"),
    re.compile(r"^与日常活动相关的政府补助"),
    re.compile(r"^交易性金融资产$"),
    re.compile(r"^其他权益工具投资$"),
    re.compile(r"^贷款减值准备$"),
    re.compile(r"^不良贷款率"),
]


def _extract_unit_currency(*texts: Optional[str]) -> tuple[Optional[str], Optional[str]]:
    merged = " ".join(text for text in texts if text)
    unit_match = UNIT_RE.search(merged)
    currency_match = CURRENCY_RE.search(merged)
    return (
        unit_match.group(1) if unit_match else None,
        currency_match.group(1) if currency_match else None,
    )


def _company_canonical(name: Optional[str]) -> Optional[str]:
    if not name:
        return None
    cleaned = name.strip()
    cleaned = re.sub(r"^(20\d{2}\s*)", "", cleaned).strip()
    if cleaned.startswith("公司 "):
        return None
    for raw, canonical in COMPANY_CANONICAL_REPLACEMENTS:
        if cleaned == raw:
            return canonical
    return cleaned


def _metric_canonical(metric_name_raw: str, rules: Optional[list] = None) -> Optional[str]:
    metric = metric_name_raw.strip()
    # 去除脚注编号和注释标记（如 "加权平均净资产收益率(2)" → "加权平均净资产收益率"）
    metric = re.sub(r"\s*\(\d+\)\s*", "", metric)
    metric = re.sub(r"\s*（\d+）\s*", "", metric)
    metric = re.sub(r"\s*\(注\)\s*", "", metric)
    metric = re.sub(r"\s*（注）\s*", "", metric)
    metric = re.sub(r"\s*\[注\]\s*", "", metric)
    # 去除 LaTeX 格式脚注/上标：$^{(1)}$, $^{1,4}$, $^3$, $资本净额^3$
    # 策略：先去掉所有 $ 符号，再去掉 ^数字 上标，避免整块删除导致指标名丢失
    metric = metric.replace("$", "")
    metric = re.sub(r"\^\{[^}]*\}", "", metric)  # ^{1,4}, ^{(1)}
    metric = re.sub(r"\^\d+", "", metric)          # ^3
    metric = metric.strip()
    metric = metric.strip()
    # 去除破折号前缀（如 "— 净利息收入"）
    metric = re.sub(r"^[—–\-－]\s*", "", metric)
    # 去除方法论后缀（如 "资本净额(权重法)"）
    metric = re.sub(r"\(权重法\)|\(高级法\)|\(高级法下考虑资本底线要求\)", "", metric)
    metric = metric.strip()
    # 去除单位后缀（如 "-人民币元/股", "-%", "(元/股)"）
    metric = re.sub(r"[-\-]?人民币元/股$", "", metric)
    metric = re.sub(r"[-\-]?元/股$", "", metric)
    metric = re.sub(r"\(元/股\)$", "", metric)
    metric = re.sub(r"[-\-]?%$", "", metric)
    metric = re.sub(r"\(\%\)$", "", metric)
    metric = metric.strip()
    _rules = rules if rules is not None else METRIC_CANONICAL_RULES
    for pattern, canonical in _rules:
        if pattern.match(metric):
            return canonical
    return None



def _period_label_canonical(period_label: str) -> Optional[str]:
    raw = period_label.strip()
    if not raw:
        return None
    normalized = raw.replace(" ", "").replace("（", "(").replace("）", ")")
    quarter_map = {
        "第一季度": "Q1",
        "第一季度(1-3月份)": "Q1",
        "第二季度": "Q2",
        "第二季度(4-6月份)": "Q2",
        "第三季度": "Q3",
        "第三季度(7-9月份)": "Q3",
        "第四季度": "Q4",
        "第四季度(10-12月份)": "Q4",
    }
    if normalized in quarter_map:
        return quarter_map[normalized]
    m = re.match(r"^(20\d{2})年$", normalized)
    if m:
        return m.group(1)
    m = re.match(r"^(20\d{2})年度$", normalized)
    if m:
        return m.group(1)
    m = re.match(r"^(20\d{2})年末$", normalized)
    if m:
        return f"{m.group(1)}-12-31"
    m = re.match(r"^(20\d{2})年(\d{1,2})月(\d{1,2})日$", normalized)
    if m:
        return f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
    m = re.match(r"^(20\d{2})年调整前$", normalized)
    if m:
        return f"{m.group(1)}_adj_before"
    m = re.match(r"^(20\d{2})年调整后$", normalized)
    if m:
        return f"{m.group(1)}_adj_after"
    m = re.match(r"^(20\d{2})年金额$", normalized)
    if m:
        return m.group(1)
    m = re.match(r"^(20\d{2})-(\d{2})-(\d{2})$", normalized)
    if m:
        return normalized
    named_map = {
        "本期": "CURRENT_PERIOD",
        "上期": "PRIOR_PERIOD",
        "期末": "PERIOD_END",
        "期初": "PERIOD_BEGIN",
        "本期发生额": "CURRENT_PERIOD_AMOUNT",
        "上期发生额": "PRIOR_PERIOD_AMOUNT",
        "本期金额": "CURRENT_AMOUNT",
        "上期金额": "PRIOR_AMOUNT",
        "本报告期末": "REPORT_PERIOD_END",
        "本报告期末比上年末增减": "REPORT_PERIOD_END_DELTA",
        "本年比上年增减": "YEAR_OVER_YEAR_DELTA",
        "本年比上年增减(%)": "YEAR_OVER_YEAR_DELTA_PCT",
        "本期比上年同期增减(%)": "PERIOD_OVER_PERIOD_DELTA_PCT",
    }
    if normalized in named_map:
        return named_map[normalized]
    return raw


def _normalize_unit_currency(metric_name_canonical: Optional[str], unit: Optional[str], currency: Optional[str]) -> tuple[Optional[str], Optional[str], float]:
    raw_unit = (unit or "").replace(" ", "").replace("（", "(").replace("）", ")")
    raw_currency = (currency or "").replace(" ", "")

    if metric_name_canonical in PERCENT_METRICS:
        return "PERCENT", raw_currency or None, 1.0
    if metric_name_canonical in PER_SHARE_METRICS:
        return "CNY_PER_SHARE", "CNY", 1.0

    unit_map = {
        "元": ("CNY", 1.0),
        "人民币元": ("CNY", 1.0),
        "千元": ("CNY_THOUSAND", 1000.0),
        "千元）": ("CNY_THOUSAND", 1000.0),
        "万元": ("CNY_TEN_THOUSAND", 10000.0),
        "人民币百万元": ("CNY_MILLION", 1000000.0),
        "人民币百万元、%": ("CNY_MILLION", 1000000.0),
        "人民币百万元、%、元/股": ("CNY_MILLION", 1000000.0),
    }
    if raw_unit in unit_map:
        unit_canonical, multiplier = unit_map[raw_unit]
    elif raw_unit in {"%", "百分比"}:
        unit_canonical, multiplier = "PERCENT", 1.0
    elif raw_unit == "股":
        unit_canonical, multiplier = "SHARES", 1.0
    elif metric_name_canonical in PERCENT_METRICS and not raw_unit:
        unit_canonical, multiplier = "PERCENT", 1.0
    elif metric_name_canonical in MONETARY_METRICS and not raw_unit:
        unit_canonical, multiplier = "CNY_UNKNOWN_SCALE", 1.0
    else:
        unit_canonical, multiplier = raw_unit or None, 1.0

    currency_map = {
        "人民币": "CNY",
        "人民币元": "CNY",
        "元": "CNY",
    }
    currency_canonical = currency_map.get(raw_currency, raw_currency or None)
    if metric_name_canonical in MONETARY_METRICS and currency_canonical is None:
        currency_canonical = "CNY"
    return unit_canonical, currency_canonical, multiplier


def _refine_unit_inference(
    metric_name_canonical: Optional[str],
    period_label_canonical: Optional[str],
    value_raw: str,
    unit_canonical: Optional[str],
    currency_canonical: Optional[str],
    value_numeric: Optional[float],
) -> tuple[Optional[str], Optional[str], float]:
    if unit_canonical != "CNY_UNKNOWN_SCALE":
        return unit_canonical, currency_canonical, 1.0
    if metric_name_canonical not in MONETARY_METRICS:
        return unit_canonical, currency_canonical, 1.0
    if value_numeric is None:
        return unit_canonical, currency_canonical, 1.0
    canonical_period = period_label_canonical or ""
    annual_or_quarter = bool(
        re.fullmatch(r"20\d{2}", canonical_period)
        or re.fullmatch(r"Q[1-4]", canonical_period)
        or re.fullmatch(r"20\d{2}-12-31", canonical_period)
    )
    looks_like_precise_cny = "." in value_raw or abs(value_numeric) >= 1_000_000_000
    if annual_or_quarter and looks_like_precise_cny:
        return "CNY", currency_canonical or "CNY", 1.0
    return unit_canonical, currency_canonical, 1.0


def _parse_numeric(value_raw: str) -> Optional[float]:
    raw = value_raw.strip()
    if not raw:
        return None
    negative = (raw.startswith("(") and raw.endswith(")")) or (raw.startswith("（") and raw.endswith("）"))
    match = NUMERIC_VALUE_RE.search(raw.replace("（", "").replace("）", "").replace("(", "").replace(")", ""))
    if not match:
        return None
    try:
        value = float(match.group(0).replace(",", ""))
    except ValueError:
        return None
    if negative and value > 0:
        value = -value
    return value


def _table_is_eligible(table: TableChunkRecord) -> bool:
    if table.semantic_role != "financial_statement":
        return False
    merged = " ".join(
        part for part in [
            table.heading_path or "",
            table.table_text or "",
            table.matched_financial_names_json or "",
        ] if part
    )
    return any(title in merged for title in ALLOWED_FACT_TITLES)


def _period_label_allowed(period_label: str) -> bool:
    if not period_label:
        return False
    return bool(PERIOD_ALLOW_RE.search(period_label) or PERCENT_LABEL_RE.search(period_label))


def _value_kind(period_label: str, value_raw: str) -> str:
    if PERCENT_LABEL_RE.search(period_label) or PERCENT_VALUE_RE.search(value_raw):
        return "ratio_or_change"
    return "absolute"


def _parse_html_table(table_html: str) -> list[list[str]]:
    soup = BeautifulSoup(table_html or "", "html.parser")
    rows: list[list[str]] = []
    pending: dict[int, tuple[str, int]] = {}

    for tr in soup.find_all("tr"):
        row: list[str] = []
        col_idx = 0
        cells = tr.find_all(["td", "th"])
        for cell in cells:
            while col_idx in pending:
                value, remaining = pending[col_idx]
                row.append(value)
                if remaining <= 1:
                    del pending[col_idx]
                else:
                    pending[col_idx] = (value, remaining - 1)
                col_idx += 1

            text = " ".join(cell.stripped_strings)
            colspan = int(cell.get("colspan", 1) or 1)
            rowspan = int(cell.get("rowspan", 1) or 1)
            for offset in range(colspan):
                row.append(text)
                if rowspan > 1:
                    pending[col_idx + offset] = (text, rowspan - 1)
            col_idx += colspan

        while col_idx in pending:
            value, remaining = pending[col_idx]
            row.append(value)
            if remaining <= 1:
                del pending[col_idx]
            else:
                pending[col_idx] = (value, remaining - 1)
            col_idx += 1

        if any(cell.strip() for cell in row):
            rows.append(row)

    return rows


def _normalize_row_length(rows: list[list[str]]) -> list[list[str]]:
    width = max((len(row) for row in rows), default=0)
    return [row + [""] * (width - len(row)) for row in rows]


def build_financial_facts(documents: list[DocumentRecord], table_chunks: list[TableChunkRecord], industry_resolver: Optional[IndustryResolver] = None) -> list[FinancialFactRecord]:
    docs_by_id = {doc.doc_id: doc for doc in documents}
    facts: list[FinancialFactRecord] = []

    # 行业感知：为每个文档预解析行业并加载对应规则包
    doc_industry_rules: dict[str, tuple[list, list]] = {}
    doc_industry_alias: dict[str, Optional[str]] = {}
    if industry_resolver is not None:
        for doc in documents:
            alias, _ = industry_resolver.resolve(doc.company_name)
            doc_industry_alias[doc.doc_id] = alias
            doc_industry_rules[doc.doc_id] = get_rules_for_industry(alias)
    else:
        for doc in documents:
            doc_industry_alias[doc.doc_id] = None
            doc_industry_rules[doc.doc_id] = get_rules_for_industry(None)

    for table in table_chunks:
        if not _table_is_eligible(table):
            continue
        if not table.table_html:
            continue
        rows = _normalize_row_length(_parse_html_table(table.table_html))
        if len(rows) < 2:
            continue

        headers = rows[0]
        unit, currency = _extract_unit_currency(table.heading_path, table.table_text)
        doc = docs_by_id[table.doc_id]

        for row_idx, row in enumerate(rows[1:], start=2):
            metric_name = row[0].strip()
            if not metric_name:
                continue
            # 跳过噪音行
            if metric_name in SKIP_METRIC_NAMES:
                continue
            if any(p.match(metric_name) for p in SKIP_METRIC_PATTERNS):
                continue
            for col_idx, value in enumerate(row[1:], start=2):
                value = value.strip()
                if not value or not NUMERIC_RE.search(value):
                    continue
                period_label = headers[col_idx - 1].strip() if col_idx - 1 < len(headers) else ""
                if not period_label:
                    period_label = f"col_{col_idx}"
                if not _period_label_allowed(period_label):
                    continue
                value_kind = _value_kind(period_label, value)
                include_rules, skip_patterns = doc_industry_rules.get(table.doc_id, (METRIC_CANONICAL_RULES, []))
                # 应用行业扩展的SKIP规则
                skip_hit = False
                for sp in skip_patterns:
                    if sp.match(metric_name):
                        skip_hit = True
                        break
                if skip_hit:
                    continue
                metric_name_canonical = _metric_canonical(metric_name, rules=include_rules)
                period_label_canonical = _period_label_canonical(period_label)
                unit_canonical, currency_canonical, multiplier = _normalize_unit_currency(
                    metric_name_canonical, unit, currency
                )
                value_numeric = _parse_numeric(value)
                unit_canonical, currency_canonical, multiplier_override = _refine_unit_inference(
                    metric_name_canonical,
                    period_label_canonical,
                    value,
                    unit_canonical,
                    currency_canonical,
                    value_numeric,
                )
                if multiplier_override != 1.0:
                    multiplier = multiplier_override
                value_normalized = value_numeric * multiplier if value_numeric is not None else None
                fact_id = sha256_text(
                    f"{table.table_chunk_id}|{metric_name}|{period_label}|{value}|{row_idx}|{col_idx}"
                )[:24]
                facts.append(
                    FinancialFactRecord(
                        fact_id=f"{table.doc_id}:fact:{fact_id}",
                        doc_id=table.doc_id,
                        company_name=doc.company_name,
                        company_name_canonical=_company_canonical(doc.company_name),
                        report_year=doc.report_year,
                        report_type=doc.report_type,
                        page_no=table.page_no,
                        table_chunk_id=table.table_chunk_id,
                        source_table_evidence_id=table.source_table_evidence_id,
                        heading_path=table.heading_path,
                        metric_name_raw=metric_name,
                        metric_name_canonical=metric_name_canonical,
                        period_label=period_label,
                        period_label_canonical=period_label_canonical,
                        value_raw=value,
                        value_kind=value_kind,
                        unit=unit,
                        unit_canonical=unit_canonical,
                        currency=currency,
                        currency_canonical=currency_canonical,
                        value_numeric=value_numeric,
                        value_normalized=value_normalized,
                        row_index=row_idx,
                        col_index=col_idx,
                        confidence=0.92 if table.anchor_level == "A" and value_kind == "absolute" else 0.82,
                        needs_review=table.needs_review,
                        metadata_json=json_dumps(
                            {
                                "semantic_role": table.semantic_role,
                                "matched_financial_names_json": table.matched_financial_names_json,
                            }
                        ),
                    )
                )
    return facts
