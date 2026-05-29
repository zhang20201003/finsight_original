from __future__ import annotations

from pathlib import Path

import duckdb

from .external_data import ExternalProbeResult


def write_external_report(
    external_db_path: Path,
    output_dir: Path,
    probe_result: ExternalProbeResult | None = None,
) -> None:
    con = duckdb.connect(str(external_db_path), read_only=True)
    lines: list[str] = []
    lines.append("# Layer 8 — 外部可信数据层报告")
    lines.append("")
    lines.append("> 8A = 外部数据采集层 (AKShare + Tushare + 官方源)")
    lines.append("> 8B = 外部数据整理层 (字段标准化 / 来源等级 / 时间戳 / 研究层就绪度)")
    lines.append("")

    # Summary
    lines.append("## 采集概览")
    lines.append("")
    if probe_result:
        lines.append(f"- 内部公司总数: {probe_result.companies_total}")
        lines.append(f"- 公司映射成功: {probe_result.companies_mapped}")
        lines.append(f"- AKShare API 尝试: {probe_result.akshare_apis_attempted}")
        lines.append(f"- AKShare API 成功: {probe_result.akshare_apis_ok}")
        lines.append(f"- Tushare API 尝试: {probe_result.tushare_apis_attempted}")
        lines.append(f"- Tushare API 成功: {probe_result.tushare_apis_ok}")
        lines.append(f"- 标准化记录数: {probe_result.normalized_records}")
        lines.append(f"- 宏观指标记录数: {probe_result.macro_records}")
        lines.append(f"- 市场行情记录数: {probe_result.market_quote_records}")
        lines.append(f"- 经济日历记录数: {probe_result.economic_calendar_records}")
        if probe_result.errors:
            lines.append(f"- 错误数: {len(probe_result.errors)}")
    lines.append("")

    # 8A Raw cache registry
    lines.append("## 8A 原始缓存注册表")
    lines.append("")
    try:
        cache_rows = con.execute(
            """
            select source_interface, api_name, status, record_count, fetched_at
            from raw_cache_registry
            order by source_interface, api_name
            """
        ).fetchall()
        if cache_rows:
            lines.append("| 来源 | API | 状态 | 记录数 | 采集时间 |")
            lines.append("|---|---|---:|---:|---|")
            for row in cache_rows:
                lines.append(f"| {row[0]} | {row[1]} | {row[2]} | {row[3]} | {row[4]} |")
        else:
            lines.append("_暂无原始缓存记录_")
    except Exception:
        lines.append("_raw_cache_registry 表尚未创建_")
    lines.append("")

    # Company mapping
    lines.append("## 公司映射状态")
    lines.append("")
    try:
        mapping_rows = con.execute(
            """
            select company_name_canonical, symbol, name_matched, market, data_source, source_grade, confidence
            from external_company_mapping
            order by company_name_canonical
            """
        ).fetchall()
        if mapping_rows:
            lines.append("| 公司名称 | 代码 | 匹配名称 | 市场 | 来源 | 等级 | 置信度 |")
            lines.append("|---|---|---|---|---|---|---:|")
            for row in mapping_rows:
                lines.append(
                    f"| {row[0]} | {row[1] or ''} | {row[2] or ''} | {row[3]} | {row[4]} | {row[5]} | {row[6]:.2f} |"
                )
        else:
            lines.append("_暂无公司映射记录_")
    except Exception:
        lines.append("_external_company_mapping 表尚未创建_")
    lines.append("")

    # Macro data
    lines.append("## 宏观经济指标")
    lines.append("")
    try:
        macro_rows = con.execute(
            """
            select indicator_name, period_label, period_type, value_raw, value_numeric, unit, yoy_change, data_source, source_grade
            from external_macro_data
            order by indicator_name, period_label
            limit 50
            """
        ).fetchall()
        if macro_rows:
            lines.append("| 指标 | 期间 | 类型 | 原始值 | 数值 | 单位 | 同比 | 来源 | 等级 |")
            lines.append("|---|---|---|---|---:|---|---|---|---|")
            for row in macro_rows:
                yoy = str(row[6] or "")
                if len(yoy) > 20:
                    yoy = yoy[:20] + "..."
                lines.append(
                    f"| {row[0]} | {row[1]} | {row[2]} | {row[3] or ''} | {row[4] or ''} | {row[5] or ''} | {yoy} | {row[7]} | {row[8]} |"
                )
        else:
            lines.append("_暂无宏观经济记录_")
    except Exception:
        lines.append("_external_macro_data 表尚未创建_")
    lines.append("")

    # Normalized external data summary
    lines.append("## 标准化外部数据汇总")
    lines.append("")
    try:
        norm_rows = con.execute(
            """
            select data_source, api_name, data_category, entity_type, count(*) as cnt,
                   count(case when research_ready then 1 end) as ready_cnt
            from normalized_external_data
            group by 1, 2, 3, 4
            order by cnt desc
            """
        ).fetchall()
        if norm_rows:
            lines.append("| 来源 | API | 数据类别 | 实体类型 | 记录数 | 研究就绪 |")
            lines.append("|---|---|---|---|---:|---:|")
            for row in norm_rows:
                lines.append(f"| {row[0]} | {row[1]} | {row[2]} | {row[3]} | {row[4]} | {row[5]} |")
        else:
            lines.append("_暂无标准化记录_")
    except Exception:
        lines.append("_normalized_external_data 表尚未创建_")
    lines.append("")

    # Economic calendar
    lines.append("## 经济日历")
    lines.append("")
    try:
        cal_rows = con.execute(
            """
            select event_date, event_name, importance, actual_value, unit, data_source
            from external_economic_calendar
            order by event_date desc
            limit 30
            """
        ).fetchall()
        if cal_rows:
            lines.append("| 日期 | 事件 | 重要性 | 实际值 | 单位 | 来源 |")
            lines.append("|---|---|---|---|---|---|")
            for row in cal_rows:
                lines.append(f"| {row[0]} | {row[1]} | {row[2] or ''} | {row[3] or ''} | {row[4] or ''} | {row[5]} |")
        else:
            lines.append("_暂无经济日历记录_")
    except Exception:
        lines.append("_external_economic_calendar 表尚未创建_")
    lines.append("")

    # Source grade legend
    lines.append("## 来源等级说明")
    lines.append("")
    lines.append("- **A** — 官方监管/交易所/协会直接源")
    lines.append("- **B** — 结构化商业 API（Tushare 等），schema 稳定，适合研究层")
    lines.append("- **C** — 公开爬取数据（AKShare 等），覆盖面广，schema 可能变动")
    lines.append("")

    # Errors
    if probe_result and probe_result.errors:
        lines.append("## 错误日志")
        lines.append("")
        for err in probe_result.errors:
            lines.append(f"- {err}")
        lines.append("")

    (output_dir / "external_data_report.md").write_text("\n".join(lines), encoding="utf-8")
    con.close()
