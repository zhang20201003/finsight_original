from __future__ import annotations

from pathlib import Path

import duckdb


SAMPLE_COMPANIES = [
    "富士康工业互联网股份有限公司",
    "沪士电子股份有限公司",
    "东领益智造股份有限公司",
    "北京赛微电子股份有限公司",
    "深圳新宙邦科技股份有限公司",
]

ANNUAL_METRICS = [
    "营业收入",
    "归母净利润",
    "经营现金流净额",
    "总资产",
    "归母净资产",
]

QUARTERLY_METRICS = [
    "营业收入",
    "归母净利润",
    "经营现金流净额",
]


def _safe(text: object) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ")


def _display_value(raw_value: object, normalized_value: object, unit: object) -> str:
    unit_text = str(unit or "")
    if normalized_value not in (None, "") and unit_text not in {"", "CNY_UNKNOWN_SCALE"}:
        return str(normalized_value)
    return str(raw_value)


def build_internal_research_report(db_path: Path, output_dir: Path) -> None:
    con = duckdb.connect(str(db_path), read_only=True)
    companies_sql = ", ".join("'" + company + "'" for company in SAMPLE_COMPANIES)
    metrics_sql = ", ".join("'" + metric + "'" for metric in (ANNUAL_METRICS + QUARTERLY_METRICS))

    lines: list[str] = []
    lines.append("# Internal Research Report v1")
    lines.append("")
    lines.append("## Scope")
    lines.append("")
    lines.append("- Sample companies: " + "、".join(SAMPLE_COMPANIES))
    lines.append("- Annual focus: 2025 year-end and 2025 full-year core metrics")
    lines.append("- Quarterly focus: Q1-Q4 for revenue, attributable net profit, and operating cash flow")
    lines.append("- Source: `facts_for_research_v1` from the internal finance evidence pipeline")
    lines.append("")
    lines.append("> Note: normalized periods and canonical units are shown when available. Cross-company comparison is more consistent than before, but still not a fully normalized industry benchmark.")
    lines.append("")

    coverage_rows = con.execute(
        f"""
        select company_name_canonical, metric_name_canonical, count(*) as fact_count
        from facts_for_research_v1
        where company_name_canonical in ({companies_sql})
          and metric_name_canonical in ({metrics_sql})
        group by 1, 2
        order by 1, 2
        """
    ).fetchall()
    lines.append("## Coverage")
    lines.append("")
    lines.append("| company | metric | fact_count |")
    lines.append("|---|---|---:|")
    for row in coverage_rows:
        lines.append(f"| {_safe(row[0])} | {_safe(row[1])} | {row[2]} |")
    lines.append("")

    lines.append("## 2025 Annual Core Metrics")
    lines.append("")
    for metric in ANNUAL_METRICS:
        lines.append(f"### {metric}")
        lines.append("")
        rows = con.execute(
            f"""
            with ranked as (
              select
                company_name_canonical,
                value_raw,
                value_normalized,
                coalesce(unit_canonical, unit, '') as unit,
                coalesce(currency_canonical, currency, '') as currency,
                doc_id,
                page_no,
                row_number() over (
                  partition by company_name_canonical, metric_name_canonical, period_label_canonical
                  order by
                    case
                      when unit_canonical in ('CNY','CNY_THOUSAND','CNY_TEN_THOUSAND','CNY_MILLION','CNY_PER_SHARE','PERCENT') then 0
                      when unit_canonical = 'CNY_UNKNOWN_SCALE' then 1
                      else 2
                    end,
                    confidence desc,
                    page_no asc,
                    fact_id asc
                ) as rn
              from facts_for_research_v1
              where company_name_canonical in ({companies_sql})
                and metric_name_canonical = ?
                and period_label_canonical = '2025'
            )
            select company_name_canonical, value_raw, value_normalized, unit, currency, doc_id, page_no
            from ranked
            where rn = 1
            order by company_name_canonical
            """,
            [metric],
        ).fetchall()
        lines.append("| company | display_value | raw_value | unit | currency | source |")
        lines.append("|---|---|---|---|---|---|")
        for company, value_raw, value_normalized, unit, currency, doc_id, page_no in rows:
            source = f"`{doc_id}` p.{page_no}"
            display_value = _display_value(value_raw, value_normalized, unit)
            lines.append(f"| {_safe(company)} | {_safe(display_value)} | {_safe(value_raw)} | {_safe(unit)} | {_safe(currency)} | {source} |")
        lines.append("")

    lines.append("## 2025 Quarterly Core Metrics")
    lines.append("")
    for metric in QUARTERLY_METRICS:
        lines.append(f"### {metric}")
        lines.append("")
        rows = con.execute(
            f"""
            with ranked as (
              select
                company_name_canonical,
                period_label_canonical,
                value_raw,
                value_normalized,
                coalesce(unit_canonical, unit, '') as unit,
                coalesce(currency_canonical, currency, '') as currency,
                doc_id,
                page_no,
                row_number() over (
                  partition by company_name_canonical, metric_name_canonical, period_label_canonical
                  order by
                    case
                      when unit_canonical in ('CNY','CNY_THOUSAND','CNY_TEN_THOUSAND','CNY_MILLION','CNY_PER_SHARE','PERCENT') then 0
                      when unit_canonical = 'CNY_UNKNOWN_SCALE' then 1
                      else 2
                    end,
                    confidence desc,
                    page_no asc,
                    fact_id asc
                ) as rn
              from facts_for_research_v1
              where company_name_canonical in ({companies_sql})
                and metric_name_canonical = ?
                and period_label_canonical in ('Q1','Q2','Q3','Q4')
            )
            select company_name_canonical, period_label_canonical, value_raw, value_normalized, unit, currency, doc_id, page_no
            from ranked
            where rn = 1
            order by company_name_canonical, period_label_canonical
            """,
            [metric],
        ).fetchall()
        lines.append("| company | period | display_value | raw_value | unit | currency | source |")
        lines.append("|---|---|---|---|---|---|---|")
        for company, period, value_raw, value_normalized, unit, currency, doc_id, page_no in rows:
            source = f"`{doc_id}` p.{page_no}"
            display_value = _display_value(value_raw, value_normalized, unit)
            lines.append(f"| {_safe(company)} | {_safe(period)} | {_safe(display_value)} | {_safe(value_raw)} | {_safe(unit)} | {_safe(currency)} | {source} |")
        lines.append("")

    lines.append("## Normalized Comparison Snapshot")
    lines.append("")
    lines.append("> This section only keeps annual 2025 facts whose canonical units are directly comparable across the sample companies.")
    lines.append("")
    norm_rows = con.execute(
        f"""
        with ranked as (
          select
            company_name_canonical,
            metric_name_canonical,
            period_label_canonical,
            value_raw,
            value_normalized,
            coalesce(unit_canonical, unit, '') as unit,
            coalesce(currency_canonical, currency, '') as currency,
            row_number() over (
              partition by company_name_canonical, metric_name_canonical, period_label_canonical
              order by
                case
                  when unit_canonical in ('CNY','CNY_THOUSAND','CNY_TEN_THOUSAND','CNY_MILLION','CNY_PER_SHARE','PERCENT') then 0
                  when unit_canonical = 'CNY_UNKNOWN_SCALE' then 1
                  else 2
                end,
                confidence desc,
                page_no asc,
                fact_id asc
            ) as rn
          from facts_for_research_v1
          where company_name_canonical in ({companies_sql})
            and metric_name_canonical in ('营业收入','归母净利润','经营现金流净额')
            and period_label_canonical = '2025'
        )
        select company_name_canonical, metric_name_canonical, value_raw, value_normalized, unit, currency
        from ranked
        where rn = 1 and unit in ('CNY','CNY_THOUSAND','CNY_TEN_THOUSAND','CNY_MILLION')
        order by metric_name_canonical, company_name_canonical
        """
    ).fetchall()
    lines.append("| metric | company | normalized_value | raw_value | unit | currency |")
    lines.append("|---|---|---:|---|---|---|")
    for company, metric, value_raw, value_normalized, unit, currency in norm_rows:
        lines.append(
            f"| {_safe(metric)} | {_safe(company)} | {_safe(value_normalized)} | {_safe(value_raw)} | {_safe(unit)} | {_safe(currency)} |"
        )
    lines.append("")

    lines.append("## Initial Observations")
    lines.append("")
    obs_rows = con.execute(
        f"""
        with ranked as (
          select
            company_name_canonical,
            metric_name_canonical,
            period_label_canonical,
            value_raw,
            value_normalized,
            coalesce(unit_canonical, unit, '') as unit,
            row_number() over (
              partition by company_name_canonical, metric_name_canonical, period_label_canonical
              order by
                case
                  when unit_canonical in ('CNY','CNY_THOUSAND','CNY_TEN_THOUSAND','CNY_MILLION','CNY_PER_SHARE','PERCENT') then 0
                  when unit_canonical = 'CNY_UNKNOWN_SCALE' then 1
                  else 2
                end,
                confidence desc,
                page_no asc,
                fact_id asc
            ) as rn
          from facts_for_research_v1
          where company_name_canonical in ({companies_sql})
            and metric_name_canonical in ('营业收入','归母净利润','经营现金流净额')
        ),
        annual_snapshot as (
          select
            company_name_canonical,
            metric_name_canonical,
            max(case when period_label_canonical = '2025' and rn = 1 then coalesce(cast(value_normalized as varchar), value_raw) end) as v2025,
            max(case when period_label_canonical = '2024' and rn = 1 then coalesce(cast(value_normalized as varchar), value_raw) end) as v2024
          from ranked
          group by 1, 2
        )
        select company_name_canonical, metric_name_canonical, coalesce(v2024,''), coalesce(v2025,'')
        from annual_snapshot
        order by company_name_canonical, metric_name_canonical
        """
    ).fetchall()
    lines.append("- The report now prefers one best fact per company/metric/period instead of listing duplicate annual rows.")
    lines.append("- When unit canonicalization is strong enough, annual 2024 vs 2025 snapshots below prefer normalized values.")
    lines.append("- Remaining `CNY_UNKNOWN_SCALE` rows still need manual or rule-based follow-up before strict peer comparison.")
    lines.append("")
    lines.append("| company | metric | 2024 | 2025 |")
    lines.append("|---|---|---|---|")
    for company, metric, v2024, v2025 in obs_rows:
        lines.append(f"| {_safe(company)} | {_safe(metric)} | {_safe(v2024)} | {_safe(v2025)} |")
    lines.append("")

    lines.append("## Limitations")
    lines.append("")
    lines.append("- External trusted data layer is wired but not yet available in the current network environment.")
    lines.append("- Period labels are partially canonicalized; some date-like annual labels still coexist with year-only labels.")
    lines.append("- Unit normalization across all companies is not yet complete.")
    lines.append("- Metric canonicalization currently covers only a first whitelist of common financial metrics.")
    lines.append("")

    output_path = output_dir / "internal_research_report_v1.md"
    output_path.write_text("\n".join(lines), encoding="utf-8")
    con.close()
