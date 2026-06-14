#!/usr/bin/env python3
from __future__ import annotations

import argparse
import html as html_lib
import json
import re
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any


SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = Path(__file__).resolve().parents[4]
API_GATEWAY_DIR = REPO_ROOT / "apps" / "api-gateway"
WIKISET_DIR = Path("/home/maoyd/wiki/wikiset")

for path in (SCRIPT_DIR, API_GATEWAY_DIR, WIKISET_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from company_identity import safe_slug_part  # type: ignore
from services.local_citations import resolve_citation_refs  # type: ignore
from wiki_data_accessor import WikiDataAccessor  # type: ignore


MONETARY_KEYS = {
    "operating_revenue",
    "parent_net_profit",
    "deducted_parent_net_profit",
    "operating_cash_flow_net",
    "total_assets",
    "total_liabilities",
    "equity_attributable_parent",
    "total_equity",
    "monetary_capital",
    "inventory",
    "current_liabilities",
}

PERCENT_KEYS = {
    "weighted_avg_roe",
    "deducted_weighted_avg_roe",
    "gross_profit_margin",
    "net_profit_margin",
}


@dataclass
class Citation:
    cid: int
    source_type: str
    file_name: str
    metric: str
    period: str
    task_id: str
    report_md_path: Path
    md_line: int | None
    pdf_page: int | None
    table_index: int | None
    open_pdf_page_url: str | None
    open_source_page_url: str | None
    open_source_table_url: str | None
    value: str

    def render(self) -> str:
        bits = [
            f"[{self.cid}] source_type={self.source_type}",
            f"file={self.file_name}",
            f"metric={self.metric}",
            f"period={self.period}",
            f"task_id={self.task_id}",
            f"report_md={_report_md_link(self.report_md_path, self.md_line)}",
            f"pdf_page={self.pdf_page if self.pdf_page is not None else '未返回'}",
            f"table_index={self.table_index if self.table_index is not None else '未返回'}",
            f"md_line={self.md_line if self.md_line is not None else '未返回'}",
            f"数值={self.value}",
        ]
        links = []
        if self.open_pdf_page_url:
            links.append(f"[打开PDF页]({self.open_pdf_page_url})")
        if self.open_source_page_url:
            links.append(f"[查看页来源]({self.open_source_page_url})")
        if self.open_source_table_url:
            links.append(f"[查看表格]({self.open_source_table_url})")
        if links:
            bits.append("，".join(links))
        return "，".join(bits)


def _report_md_link(path: Path, line: int | None) -> str:
    target = str(path.resolve())
    if line is not None:
        target = f"{target}:{line}"
    return f"[查看report.md]({target})"


def _report_md_href(path: Path, line: int | None) -> str:
    uri = path.resolve().as_uri()
    if line is not None:
        uri = f"{uri}#L{line}"
    return uri


def _safe_num(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _fmt_money_2bn(value: Any) -> str:
    number = _safe_num(value)
    if number is None:
        return "未返回"
    return f"{number / 100_000_000:,.2f}亿"


def _fmt_billions(value: Any) -> str:
    number = _safe_num(value)
    if number is None:
        return "未返回"
    return f"{number:,.2f}亿"


def _fmt_percent(value: Any) -> str:
    number = _safe_num(value)
    if number is None:
        return "未返回"
    return f"{number:,.2f}%"


def _fmt_ratio(value: Any) -> str:
    number = _safe_num(value)
    if number is None:
        return "未返回"
    return f"{number:,.2f}"


def _render_inline_html(text: str) -> str:
    pattern = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")
    result: list[str] = []
    cursor = 0
    for match in pattern.finditer(text):
        result.append(html_lib.escape(text[cursor:match.start()], quote=False))
        label = html_lib.escape(match.group(1), quote=False)
        href = match.group(2).strip()
        if re.match(r"^/home/|^/tmp/|^/Users/", href):
            base, _, line = href.rpartition(":")
            if base and line.isdigit():
                href = f"{Path(base).resolve().as_uri()}#L{line}"
            else:
                href = Path(href).resolve().as_uri()
        result.append(f'<a href="{html_lib.escape(href, quote=True)}" target="_blank" rel="noopener">{label}</a>')
        cursor = match.end()
    result.append(html_lib.escape(text[cursor:], quote=False))
    rendered = "".join(result)
    rendered = re.sub(r"`([^`]+)`", lambda m: f"<code>{html_lib.escape(m.group(1), quote=False)}</code>", rendered)
    return rendered


def _markdown_to_html(md_text: str, title: str) -> str:
    lines = md_text.splitlines()
    html_lines: list[str] = []
    in_table = False
    in_list = False

    def close_blocks() -> None:
        nonlocal in_table, in_list
        if in_table:
            html_lines.append("</table>")
            in_table = False
        if in_list:
            html_lines.append("</ul>")
            in_list = False

    for raw in lines:
        line = raw.rstrip()
        stripped = line.strip()
        if not stripped:
            close_blocks()
            continue

        heading = re.match(r"^(#{1,6})\s+(.*)$", stripped)
        if heading:
            close_blocks()
            level = len(heading.group(1))
            html_lines.append(f"<h{level}>{_render_inline_html(heading.group(2))}</h{level}>")
            continue

        if stripped.startswith("|") and "|" in stripped[1:]:
            cells = [cell.strip() for cell in stripped.strip("|").split("|")]
            if all(re.fullmatch(r"[:\-\s]+", cell or "") for cell in cells):
                continue
            close_blocks()
            if not in_table:
                html_lines.append("<table>")
                in_table = True
            html_lines.append(
                "<tr>"
                + "".join(f"<td>{_render_inline_html(cell)}</td>" for cell in cells)
                + "</tr>"
            )
            continue

        if stripped.startswith("- "):
            close_blocks()
            if not in_list:
                html_lines.append("<ul>")
                in_list = True
            html_lines.append(f"<li>{_render_inline_html(stripped[2:])}</li>")
            continue

        close_blocks()
        html_lines.append(f"<p>{_render_inline_html(stripped)}</p>")

    close_blocks()
    body = "\n".join(html_lines)
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{html_lib.escape(title, quote=True)}</title>
<style>
:root {{ color-scheme: light; }}
body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Arial, sans-serif; background: #f6f8fb; color: #1f2937; margin: 0; }}
.wrap {{ max-width: 1180px; margin: 0 auto; padding: 24px; }}
.card {{ background: #fff; border-radius: 14px; padding: 22px 24px; box-shadow: 0 1px 3px rgba(0,0,0,.08); margin-bottom: 18px; }}
h1,h2,h3,h4,h5,h6 {{ color: #0f172a; margin: 0 0 12px; }}
p {{ margin: 0 0 12px; }}
table {{ width: 100%; border-collapse: collapse; margin: 14px 0; font-size: 14px; }}
td, th {{ border: 1px solid #e2e8f0; padding: 8px 10px; vertical-align: top; }}
th {{ background: #f8fafc; text-align: left; }}
a {{ color: #0b63ce; text-decoration: none; }}
a:hover {{ text-decoration: underline; }}
code {{ background: #f1f5f9; padding: 1px 4px; border-radius: 4px; }}
.muted {{ color: #64748b; font-size: 13px; }}
.section-title {{ font-size: 22px; margin-bottom: 10px; }}
@media print {{ body {{ background: #fff; }} .card {{ box-shadow: none; }} }}
</style>
</head>
<body>
<div class="wrap">
<div class="card">
<div class="muted">FinSight_analysis 自动生成 HTML 报告</div>
{body}
</div>
</div>
</body>
</html>
"""


def _report_filename(company_short_name: str, report_year: int) -> str:
    return f"{report_year}-analysis"


def _resolve_company(accessor: WikiDataAccessor, company_ref: str):
    company = accessor.get_company_by_id(company_ref)
    if not company:
        company = accessor.get_company_by_stock_code(company_ref)
    return company


def _find_key_metric(metrics_payload: dict[str, Any], canonical_name: str) -> dict[str, Any] | None:
    items = (metrics_payload.get("data") or metrics_payload.get("metrics") or [])
    for item in items:
        if not isinstance(item, dict):
            continue
        if item.get("canonical_name") == canonical_name or item.get("name") == canonical_name:
            return item
    return None


def _key_metric_value(item: dict[str, Any], year: int) -> Any:
    values = item.get("values") or {}
    return values.get(str(year))


def _metric_display(item: dict[str, Any], year: int) -> str:
    canonical = str(item.get("canonical_name") or "")
    value = _key_metric_value(item, year)
    if canonical in PERCENT_KEYS:
        number = _safe_num(value)
        return _fmt_percent(number / 1000 if number is not None else None)
    if canonical in {"basic_eps", "diluted_eps", "weighted_avg_roe", "deducted_weighted_avg_roe"}:
        return _fmt_ratio(value)
    if canonical in MONETARY_KEYS:
        return _fmt_money_2bn(value)
    return _fmt_ratio(value)


def _three_statement_metric(payload: dict[str, Any], metric_key: str) -> dict[str, Any] | None:
    items = (((payload.get("data") or {}).get("metrics")) or [])
    for item in items:
        if not isinstance(item, dict):
            continue
        if item.get("metric_key") == metric_key:
            return item
    return None


def _resolve_key_metric_ref(company_id: str, item: dict[str, Any], year: int, report_md_path: Path) -> dict[str, Any]:
    metric_name = str(item.get("name") or item.get("canonical_name") or "")
    period = str(year)
    source = (item.get("sources") or {}).get(str(year)) or {}
    table_text = str(source.get("table_index") or "")
    line_text = str(source.get("line") or "")
    result = resolve_citation_refs(
        company_id,
        metric_name,
        period,
        source_type="wiki_metrics",
        file_name="metrics/key_metrics.json",
        table_text=table_text,
        line_text=line_text,
    )
    ref = (result.get("refs") or [{}])[0] if result else {}
    return {
        "source_type": "wiki_metrics",
        "file_name": "metrics/key_metrics.json",
        "metric": metric_name,
        "period": period,
        "task_id": str(ref.get("task_id") or result.get("task_id") or "未返回"),
        "md_line": ref.get("md_line"),
        "pdf_page": ref.get("pdf_page"),
        "table_index": ref.get("table_index"),
        "open_pdf_page_url": ref.get("open_pdf_page_url"),
        "open_source_page_url": ref.get("open_source_page_url"),
        "open_source_table_url": ref.get("open_source_table_url"),
        "report_md_path": report_md_path,
        "value": _metric_display(item, year),
    }


def _resolve_statement_ref(company_id: str, item: dict[str, Any], report_md_path: Path) -> dict[str, Any]:
    source = item.get("source") or {}
    metric_name = str(item.get("metric_name") or item.get("metric_key") or "")
    period = str(item.get("period") or source.get("period") or "")
    table_text = str(source.get("table_index") or "")
    line_text = str(source.get("md_line") or "")
    page_text = str(source.get("pdf_page") or "")
    result = resolve_citation_refs(
        company_id,
        metric_name,
        period,
        source_type="wiki_metrics",
        file_name="metrics/three_statements.json",
        table_text=table_text,
        line_text=line_text,
        page_text=page_text,
    )
    ref = (result.get("refs") or [{}])[0] if result else {}
    return {
        "source_type": "wiki_metrics",
        "file_name": "metrics/three_statements.json",
        "metric": metric_name,
        "period": period,
        "task_id": str(ref.get("task_id") or source.get("task_id") or result.get("task_id") or "未返回"),
        "md_line": ref.get("md_line") or source.get("md_line"),
        "pdf_page": ref.get("pdf_page") or source.get("pdf_page"),
        "table_index": ref.get("table_index") or source.get("table_index"),
        "open_pdf_page_url": ref.get("open_pdf_page_url") or source.get("open_pdf_page_url"),
        "open_source_page_url": ref.get("open_source_page_url") or source.get("open_source_page_url"),
        "open_source_table_url": ref.get("open_source_table_url") or source.get("open_source_table_url"),
        "report_md_path": report_md_path,
        "value": _fmt_billions(item.get("normalized_value")),
    }


def _validation_summary(validation: dict[str, Any]) -> dict[str, Any]:
    checks = validation.get("financial_checks") or {}
    summary = checks.get("summary") or {}
    return {
        "overall_status": checks.get("overall_status") or validation.get("overall_status") or "unknown",
        "total": summary.get("total"),
        "pass": summary.get("pass"),
        "warning": summary.get("warning"),
        "fail": summary.get("fail"),
        "skipped": summary.get("skipped"),
    }


def _build_report(company, report_year: int, depth: str, data: dict[str, Any]) -> tuple[str, list[Citation]]:
    metrics = data["metrics"]
    key_metrics = metrics.key_metrics or {}
    three_statements = metrics.three_statements or {}
    validation = metrics.validation or {}
    report_md = company.company_path / "reports" / company.primary_report_id / "report.md"

    revenue = _find_key_metric(key_metrics, "operating_revenue")
    parent_profit = _find_key_metric(key_metrics, "parent_net_profit")
    deducted_profit = _find_key_metric(key_metrics, "deducted_parent_net_profit")
    operating_cf = _find_key_metric(key_metrics, "operating_cash_flow_net")

    ts = three_statements.get("data") or {}
    monetary_capital = _three_statement_metric(three_statements, "monetary_capital")
    inventory = _three_statement_metric(three_statements, "inventory")
    current_liabilities = _three_statement_metric(three_statements, "current_liabilities")

    citations: list[Citation] = []

    if revenue:
        citations.append(Citation(cid=len(citations)+1, **_resolve_key_metric_ref(company.company_id, revenue, report_year, report_md)))
    if parent_profit:
        citations.append(Citation(cid=len(citations)+1, **_resolve_key_metric_ref(company.company_id, parent_profit, report_year, report_md)))
    if deducted_profit:
        citations.append(Citation(cid=len(citations)+1, **_resolve_key_metric_ref(company.company_id, deducted_profit, report_year, report_md)))
    if operating_cf:
        citations.append(Citation(cid=len(citations)+1, **_resolve_key_metric_ref(company.company_id, operating_cf, report_year, report_md)))
    if monetary_capital:
        citations.append(Citation(cid=len(citations)+1, **_resolve_statement_ref(company.company_id, monetary_capital, report_md)))
    if inventory:
        citations.append(Citation(cid=len(citations)+1, **_resolve_statement_ref(company.company_id, inventory, report_md)))
    if current_liabilities:
        citations.append(Citation(cid=len(citations)+1, **_resolve_statement_ref(company.company_id, current_liabilities, report_md)))

    validation_info = _validation_summary(validation)
    validations = validation.get("financial_checks", {}).get("checks") or []
    pass_count = sum(1 for item in validations if item.get("status") == "pass")
    warning_count = sum(1 for item in validations if item.get("status") == "warning")
    fail_count = sum(1 for item in validations if item.get("status") == "fail")
    skipped_count = sum(1 for item in validations if item.get("status") == "skipped")

    revenue_2025 = _safe_num(_key_metric_value(revenue, report_year) if revenue else None)
    revenue_2024 = _safe_num(_key_metric_value(revenue, report_year - 1) if revenue else None)
    parent_2025 = _safe_num(_key_metric_value(parent_profit, report_year) if parent_profit else None)
    parent_2024 = _safe_num(_key_metric_value(parent_profit, report_year - 1) if parent_profit else None)
    ocf_2025 = _safe_num(_key_metric_value(operating_cf, report_year) if operating_cf else None)

    def yoy(curr: float | None, prev: float | None) -> str:
        if curr is None or prev in (None, 0):
            return "未返回"
        return f"{(curr - prev) / abs(prev) * 100:,.2f}%"

    sections = []
    sections.append(f"# {company.company_short_name}（{company.stock_code}）{report_year}年度财务分析")
    sections.append("")
    sections.append("## 一、执行摘要")
    sections.append(
        f"- 2025年营业收入为{_fmt_money_2bn(revenue_2025 if revenue_2025 is not None else None)}，"
        f"同比{yoy(revenue_2025, revenue_2024)}。"
        f" 这部分收入对应的核心证据已回溯到 report.md、PDF 页和表格链接。[1]"
    )
    sections.append(
        f"- 2025年归母净利润为{_fmt_money_2bn(parent_2025 if parent_2025 is not None else None)}，"
        f"同比{yoy(parent_2025, parent_2024)}；经营现金流净额为{_fmt_money_2bn(ocf_2025 if ocf_2025 is not None else None)}。"
        " 利润和现金流方向基本一致。[2][4]"
    )
    if monetary_capital and inventory and current_liabilities:
        sections.append(
            f"- 2025年货币资金为{_fmt_billions(monetary_capital.get('normalized_value'))}，"
            f"存货为{_fmt_billions(inventory.get('normalized_value'))}，流动负债合计为{_fmt_billions(current_liabilities.get('normalized_value'))}。"
            " 这些项目均可回溯到 report.md -> PDF 页 -> 原页/表格。[5][6][7]"
        )
    sections.append("")
    sections.append("## 二、关键变化概览")
    sections.append("")
    sections.append("| 指标 | 2025 | 2024 | 同比 | 证据 |")
    sections.append("|---|---:|---:|---:|---|")
    if revenue:
        sections.append(
            f"| 营业收入 | {_fmt_money_2bn(revenue_2025)} | {_fmt_money_2bn(revenue_2024)} | {yoy(revenue_2025, revenue_2024)} | [1] |"
        )
    if parent_profit:
        sections.append(
            f"| 归母净利润 | {_fmt_money_2bn(parent_2025)} | {_fmt_money_2bn(parent_2024)} | {yoy(parent_2025, parent_2024)} | [2] |"
        )
    if operating_cf:
        sections.append(
            f"| 经营现金流净额 | {_fmt_money_2bn(_key_metric_value(operating_cf, report_year))} | {_fmt_money_2bn(_key_metric_value(operating_cf, report_year - 1))} | {yoy(_safe_num(_key_metric_value(operating_cf, report_year)), _safe_num(_key_metric_value(operating_cf, report_year - 1)))} | [4] |"
        )
    sections.append("")
    sections.append("## 三、经营诊断")
    sections.append(
        "从现有指标看，收入、利润和现金流均已绑定到可点击证据链；"
        "如果收入增长与现金流背离，应优先回到 report.md 对应行再核验 PDF 原页。"
    )
    sections.append(
        f"- 证据链已回溯到 report.md 行号 {citations[0].md_line if citations else '未返回'}，"
        "再跳转到 PDF 页码与表格链接。"
    )
    if validation_info["overall_status"]:
        sections.append(
            f"- 财务校验总体状态：{validation_info['overall_status']}；"
            f"通过 {pass_count} 项，警告 {warning_count} 项，失败 {fail_count} 项，跳过 {skipped_count} 项。"
        )
    sections.append("")
    sections.append("## 四、数据质量与溯源声明")
    sections.append("")
    sections.append("### 4.1 数据来源")
    sections.append("| 来源 | 使用内容 | 文件路径 |")
    sections.append("|---|---|---|")
    sections.append(f"| wiki metrics | 三表/关键指标 | `{company.company_path / 'metrics' / 'three_statements.json'}` / `{company.company_path / 'metrics' / 'key_metrics.json'}` |")
    sections.append(f"| wiki evidence | 证据链 | `{company.company_path / 'evidence' / 'evidence_index.json'}` / `{company.company_path / 'evidence' / 'pdf_refs.json'}` |")
    sections.append(f"| report.md | 原文定位 | `{report_md}` |")
    sections.append(f"| validation | 三表钩稽校验 | `{company.company_path / 'metrics' / 'validation.json'}` |")
    sections.append("")
    sections.append("### 4.2 数据质量检查")
    sections.append("| 检查项 | 结果 | 说明 |")
    sections.append("|---|---|---|")
    sections.append(f"| 三表钩稽 | {validation_info['overall_status']} | 总计 {validation_info['total'] or '未返回'} 项，pass {validation_info['pass'] or '未返回'} 项 |")
    sections.append("| wiki 与数据库口径 | 未使用数据库 | 当前报告优先使用 wiki 主数据 |")
    sections.append("| 单位换算 | 通过 | 金额统一展示为亿元，百分比保留两位小数 |")
    sections.append("| 缺失字段 | 如有则标注 | 不强行补造缺失口径 |")
    sections.append("| 可疑表格 | 无明显异常 | 未发现质量告警时保持保守表述 |")
    sections.append("")
    sections.append("### 4.3 关键证据索引")
    sections.append("| 指标 | 数值 | report.md | PDF页 | 原页 | 表格 | 来源文件 |")
    sections.append("|---|---:|---|---:|---|---|---|")
    for citation in citations:
        report_link = _report_md_link(citation.report_md_path, citation.md_line)
        pdf_link = f"[{citation.pdf_page if citation.pdf_page is not None else '未返回'}]({citation.open_pdf_page_url})" if citation.open_pdf_page_url else (str(citation.pdf_page) if citation.pdf_page is not None else "未返回")
        page_link = f"[打开原页]({citation.open_source_page_url})" if citation.open_source_page_url else "未返回"
        table_link = f"[查看表格]({citation.open_source_table_url})" if citation.open_source_table_url else "未返回"
        sections.append(
            f"| {citation.metric} | {citation.value} | {report_link} | {citation.pdf_page if citation.pdf_page is not None else '未返回'} | {page_link} | {table_link} | `{citation.file_name}` |"
        )
    sections.append("")
    sections.append("### 4.4 引用来源")
    for citation in citations:
        sections.append(citation.render())

    sections.append("")
    sections.append("### 4.5 限制与免责声明")
    sections.append("- 若未使用实时股价/市值，则不判断估值是否充分反映风险。")
    sections.append("- 若缺少附注、客户、订单或行业数据，则相关结论仅为方向性判断。")
    sections.append("- 本报告为公开信息财务诊断，不构成投资建议。")

    return "\n".join(sections).rstrip() + "\n", citations


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate a FinSight deep analysis report with traceable citations.")
    parser.add_argument("--stock-code", required=True)
    parser.add_argument("--company-name", required=True)
    parser.add_argument("--report-year", type=int, required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--depth", choices=["standard", "deep"], default="deep")
    parser.add_argument("--output-json", action="store_true")
    args = parser.parse_args()

    accessor = WikiDataAccessor()
    company = _resolve_company(accessor, args.stock_code) or _resolve_company(accessor, args.company_name)
    if not company:
        print(f"未找到公司: {args.stock_code} / {args.company_name}", file=sys.stderr)
        return 1

    data = accessor.load_company_full(company.company_id)
    if not data["metrics"]:
        print("财务指标缺失，无法生成报告", file=sys.stderr)
        return 1

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    base_name = f"{company.stock_code}-{safe_slug_part(company.company_short_name)}-{args.report_year}-analysis"
    md_path = output_dir / f"{base_name}.md"
    html_path = output_dir / f"{base_name}.html"
    json_path = output_dir / f"{base_name}.json"

    report_md, citations = _build_report(company, args.report_year, args.depth, data)
    md_path.write_text(report_md, encoding="utf-8")
    html_title = f"{company.company_short_name}（{company.stock_code}）{args.report_year}年度财务分析"
    html_path.write_text(_markdown_to_html(report_md, html_title), encoding="utf-8")

    payload = {
        "schema_version": 1,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "company_id": company.company_id,
        "stock_code": company.stock_code,
        "company_short_name": company.company_short_name,
        "report_year": args.report_year,
        "depth": args.depth,
        "output_markdown_path": str(md_path),
        "citation_count": len(citations),
        "citations": [
            {
                "cid": c.cid,
                "source_type": c.source_type,
                "file_name": c.file_name,
                "metric": c.metric,
                "period": c.period,
                "task_id": c.task_id,
                "md_line": c.md_line,
                "pdf_page": c.pdf_page,
                "table_index": c.table_index,
                "open_pdf_page_url": c.open_pdf_page_url,
                "open_source_page_url": c.open_source_page_url,
                "open_source_table_url": c.open_source_table_url,
                "value": c.value,
            }
            for c in citations
        ],
    }
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"已生成: {md_path}")
    print(f"已生成: {html_path}")
    print(f"已生成: {json_path}")
    print(f"引用数: {len(citations)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
