from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re

import duckdb
import pandas as pd
from rapidfuzz import fuzz, process

from .facts import RESEARCH_WHITELIST_METRICS
from .utils import json_dumps


@dataclass
class SuggestionBuildResult:
    company_suggestions: int
    metric_suggestions: int
    unit_suggestions: int
    period_suggestions: int


COMPANY_SUFFIX_RE = re.compile(r"(股份有限公司|有限责任公司|有限公司|集团|银行|证券|保险)")

EXTRA_METRIC_CANONICALS = {
    "利润总额",
    "负债总额",
    "资产负债率",
    "流动比率",
    "速动比率",
    "扣非基本每股收益",
    "扣非加权平均净资产收益率",
}


def _safe_ratio(score: float) -> float:
    return round(float(score) / 100.0, 4)


def _extract_company_candidate(raw_name: str) -> str | None:
    if not raw_name:
        return None
    text = re.sub(r"(?<=[\u4e00-\u9fff])\s+(?=[\u4e00-\u9fff])", "", raw_name.strip())
    if text.startswith("公司 "):
        return None
    match = re.search(
        r"[\u4e00-\u9fffA-Za-z0-9·（）()\-]+(?:集团股份有限公司|银行股份有限公司|证券股份有限公司|保险股份有限公司|股份有限公司|有限责任公司|有限公司)",
        text,
    )
    if match:
        return match.group(0)
    short_match = re.search(r"[\u4e00-\u9fffA-Za-z0-9·（）()\-]{2,12}(?:集团|银行|证券|保险)$", text)
    if short_match:
        return short_match.group(0)
    return None


def _metric_heuristic(metric_name_raw: str) -> str | None:
    metric = metric_name_raw.strip()
    metric = re.sub(r"\(元/股\)|\(元\)|\(%\)$", "", metric)
    replacements = {
        "归属于上市公司股东的扣除非经常性损益后的净利润": "扣非归母净利润",
        "归属于上市公司股东的净利润": "归母净利润",
        "经营活动产生的现金流量净额": "经营现金流净额",
        "归属于上市公司股东的净资产": "归母净资产",
        "加权平均净资产收益率": "加权平均净资产收益率",
        "扣除非经常性损益后的基本每股收益": "扣非基本每股收益",
        "扣除非经常性损益后的加权平均净资产收益率": "扣非加权平均净资产收益率",
    }
    return replacements.get(metric)


def _suggest_metric(metric_name_raw: str, candidates: list[str]) -> tuple[str | None, float, str]:
    heuristic = _metric_heuristic(metric_name_raw)
    if heuristic:
        return heuristic, 0.99, "heuristic"
    best = process.extractOne(metric_name_raw, candidates, scorer=fuzz.WRatio)
    if not best:
        return None, 0.0, "none"
    suggestion, score, _ = best
    if score < 72:
        return None, _safe_ratio(score), "low_score"
    return suggestion, _safe_ratio(score), "rapidfuzz"


def _suggest_unit(unit: str, currency: str, metric_name_canonical: str | None) -> tuple[str | None, str | None, float, str]:
    u = (unit or "").strip()
    c = (currency or "").strip()
    if metric_name_canonical in {"基本每股收益", "稀释每股收益", "扣非基本每股收益"}:
        return "CNY_PER_SHARE", "CNY", 0.98, "per_share_metric"
    if metric_name_canonical in {"加权平均净资产收益率", "扣非加权平均净资产收益率", "资产负债率"}:
        return "PERCENT", "CNY", 0.95, "percent_metric"
    known = {
        "元": ("CNY", "CNY"),
        "人民币元": ("CNY", "CNY"),
        "千元": ("CNY_THOUSAND", "CNY"),
        "千元）": ("CNY_THOUSAND", "CNY"),
        "万元": ("CNY_TEN_THOUSAND", "CNY"),
        "人民币百万元": ("CNY_MILLION", "CNY"),
    }
    if u in known:
        return known[u][0], known[u][1], 0.98, "known_unit"
    if not u and metric_name_canonical:
        return "CNY_UNKNOWN_SCALE", "CNY", 0.7, "missing_unit_inferred"
    return None, None, 0.0, "manual_review"


def _suggest_period(period_label_canonical: str) -> tuple[str | None, float, str]:
    p = (period_label_canonical or "").strip()
    if not p:
        return None, 0.0, "none"
    if p in {"2023", "2024", "2025", "Q1", "Q2", "Q3", "Q4"}:
        return p, 1.0, "already_canonical"
    if re.fullmatch(r"20\d{2}-12-31", p):
        return p[:4], 0.9, "year_end_to_year"
    if p.endswith("_adj_before") or p.endswith("_adj_after"):
        return p.split("_")[0], 0.75, "adjusted_year_variant"
    if p in {"CURRENT_PERIOD_AMOUNT", "PRIOR_PERIOD_AMOUNT", "CURRENT_AMOUNT", "PRIOR_AMOUNT"}:
        return p, 0.6, "amount_bucket"
    if p in {"REPORT_PERIOD_END", "REPORT_PERIOD_END_DELTA", "YEAR_OVER_YEAR_DELTA", "YEAR_OVER_YEAR_DELTA_PCT", "PERIOD_OVER_PERIOD_DELTA_PCT"}:
        return p, 0.6, "delta_bucket"
    return None, 0.0, "manual_review"


def build_normalization_suggestions(duckdb_path: Path, output_dir: Path) -> SuggestionBuildResult:
    output_dir.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(duckdb_path), read_only=True)

    canonical_companies = [
        row[0]
        for row in con.execute(
            "select distinct company_name_canonical from facts_for_research_v1 where company_name_canonical is not null order by 1"
        ).fetchall()
    ]
    canonical_metrics = sorted(RESEARCH_WHITELIST_METRICS | EXTRA_METRIC_CANONICALS)

    company_rows = con.execute(
        """
        select distinct company_name
        from financial_facts
        where company_name_canonical is null and company_name is not null
        order by company_name
        """
    ).fetchall()
    company_suggestions: list[dict] = []
    for (raw_name,) in company_rows:
        extracted = _extract_company_candidate(raw_name)
        suggestion = None
        confidence = 0.0
        method = "manual_review"
        if extracted:
            best = process.extractOne(extracted, canonical_companies, scorer=fuzz.WRatio)
            if best and best[1] >= 70:
                suggestion = best[0]
                confidence = _safe_ratio(best[1])
                method = "rapidfuzz_extracted"
        company_suggestions.append(
            {
                "company_name_raw": raw_name,
                "suggested_company_canonical": suggestion,
                "confidence": confidence,
                "method": method,
            }
        )

    metric_rows = con.execute(
        """
        select metric_name_raw, count(*) as freq
        from financial_facts
        where metric_name_canonical is null
        group by 1
        order by freq desc, metric_name_raw
        """
    ).fetchall()
    metric_suggestions: list[dict] = []
    for metric_name_raw, freq in metric_rows:
        suggestion, confidence, method = _suggest_metric(metric_name_raw, canonical_metrics)
        metric_suggestions.append(
            {
                "metric_name_raw": metric_name_raw,
                "freq": freq,
                "suggested_metric_canonical": suggestion,
                "confidence": confidence,
                "method": method,
            }
        )

    unit_rows = con.execute(
        """
        select metric_name_canonical, coalesce(unit,''), coalesce(currency,''), count(*) as freq
        from financial_facts
        where unit_canonical is null or currency_canonical is null or unit_canonical = 'CNY_UNKNOWN_SCALE'
        group by 1, 2, 3
        order by freq desc, 1, 2, 3
        """
    ).fetchall()
    unit_suggestions: list[dict] = []
    for metric_name_canonical, unit, currency, freq in unit_rows:
        suggested_unit, suggested_currency, confidence, method = _suggest_unit(unit, currency, metric_name_canonical)
        unit_suggestions.append(
            {
                "metric_name_canonical": metric_name_canonical,
                "unit_raw": unit,
                "currency_raw": currency,
                "freq": freq,
                "suggested_unit_canonical": suggested_unit,
                "suggested_currency_canonical": suggested_currency,
                "confidence": confidence,
                "method": method,
            }
        )

    period_rows = con.execute(
        """
        select period_label_canonical, count(*) as freq
        from financial_facts
        group by 1
        order by freq desc, period_label_canonical
        """
    ).fetchall()
    period_suggestions: list[dict] = []
    for period, freq in period_rows:
        suggestion, confidence, method = _suggest_period(period)
        if suggestion == period and method == "already_canonical":
            continue
        period_suggestions.append(
            {
                "period_label_canonical": period,
                "freq": freq,
                "suggested_period_bucket": suggestion,
                "confidence": confidence,
                "method": method,
            }
        )

    suggestions_db = output_dir / "normalization_suggestions.duckdb"
    if suggestions_db.exists():
        suggestions_db.unlink()
    out = duckdb.connect(str(suggestions_db))
    company_df = pd.DataFrame(company_suggestions, columns=["company_name_raw", "freq", "suggested_company_canonical", "confidence", "method"])
    metric_df = pd.DataFrame(metric_suggestions, columns=["metric_name_raw", "freq", "suggested_metric_canonical", "confidence", "method"])
    unit_df = pd.DataFrame(unit_suggestions, columns=["metric_name_canonical", "unit_raw", "currency_raw", "freq", "suggested_unit_canonical", "suggested_currency_canonical", "confidence", "method"])
    period_df = pd.DataFrame(period_suggestions, columns=["period_label_canonical", "freq", "suggested_period_bucket", "confidence", "method"])
    out.register("company_suggestions_df", company_df)
    out.register("metric_suggestions_df", metric_df)
    out.register("unit_suggestions_df", unit_df)
    out.register("period_suggestions_df", period_df)
    out.execute("create table company_suggestions as select * from company_suggestions_df")
    out.execute("create table metric_suggestions as select * from metric_suggestions_df")
    out.execute("create table unit_suggestions as select * from unit_suggestions_df")
    out.execute("create table period_suggestions as select * from period_suggestions_df")
    out.execute(f"COPY company_suggestions TO '{(output_dir / 'company_suggestions.parquet').as_posix()}' (FORMAT PARQUET)")
    out.execute(f"COPY metric_suggestions TO '{(output_dir / 'metric_suggestions.parquet').as_posix()}' (FORMAT PARQUET)")
    out.execute(f"COPY unit_suggestions TO '{(output_dir / 'unit_suggestions.parquet').as_posix()}' (FORMAT PARQUET)")
    out.execute(f"COPY period_suggestions TO '{(output_dir / 'period_suggestions.parquet').as_posix()}' (FORMAT PARQUET)")
    out.close()
    con.close()

    report_lines = [
        "# Normalization Suggestions Report",
        "",
        "This layer is read-only and proposes candidates for later review or skillization.",
        "",
        f"- company_suggestions: {len(company_suggestions)}",
        f"- metric_suggestions: {len(metric_suggestions)}",
        f"- unit_suggestions: {len(unit_suggestions)}",
        f"- period_suggestions: {len(period_suggestions)}",
        "",
        "## Skillization candidates",
        "",
        "- `company-canonical-suggester`: stable input/output, suitable for future skill packaging.",
        "- `metric-canonical-suggester`: high-frequency long-tail cleanup, suitable for future skill packaging.",
        "- `unit-period-normalization-suggester`: useful as a review assistant, but should remain suggestion-only.",
        "",
        "## Top metric suggestions",
        "",
        "| metric_name_raw | freq | suggested_metric_canonical | confidence | method |",
        "|---|---:|---|---:|---|",
    ]
    for row in metric_suggestions[:30]:
        report_lines.append(
            f"| {row['metric_name_raw']} | {row['freq']} | {row['suggested_metric_canonical'] or ''} | {row['confidence']:.3f} | {row['method']} |"
        )
    report_lines.extend(
        [
            "",
            "## Top unit suggestions",
            "",
            "| metric_name_canonical | unit_raw | currency_raw | freq | suggested_unit_canonical | suggested_currency_canonical | confidence | method |",
            "|---|---|---|---:|---|---|---:|---|",
        ]
    )
    for row in unit_suggestions[:30]:
        report_lines.append(
            f"| {row['metric_name_canonical'] or ''} | {row['unit_raw']} | {row['currency_raw']} | {row['freq']} | {row['suggested_unit_canonical'] or ''} | {row['suggested_currency_canonical'] or ''} | {row['confidence']:.3f} | {row['method']} |"
        )
    report_lines.extend(
        [
            "",
            "## Top period suggestions",
            "",
            "| period_label_canonical | freq | suggested_period_bucket | confidence | method |",
            "|---|---:|---|---:|---|",
        ]
    )
    for row in period_suggestions[:30]:
        report_lines.append(
            f"| {row['period_label_canonical']} | {row['freq']} | {row['suggested_period_bucket'] or ''} | {row['confidence']:.3f} | {row['method']} |"
        )
    (output_dir / "normalization_suggestions_report.md").write_text("\n".join(report_lines), encoding="utf-8")

    return SuggestionBuildResult(
        company_suggestions=len(company_suggestions),
        metric_suggestions=len(metric_suggestions),
        unit_suggestions=len(unit_suggestions),
        period_suggestions=len(period_suggestions),
    )
