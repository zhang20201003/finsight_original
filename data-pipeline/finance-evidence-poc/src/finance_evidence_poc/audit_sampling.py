from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import random
import re
from collections import Counter

from bs4 import BeautifulSoup
import duckdb


PAGE_TAG_RE = re.compile(r"^\[PDF_PAGE:\s*(\d+)\]\s*$")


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


def _table_flat_text(rows: list[list[str]]) -> str:
    return "\n".join(" | ".join(cell.strip() for cell in row if cell is not None) for row in rows)


def _metric_match(table_text: str, metric_name_raw: str, metric_name_canonical: str) -> bool:
    candidates = [metric_name_raw.strip(), metric_name_canonical.strip()]
    expanded = {
        "归母净利润": ["归属于上市公司股东的净利润", "归属于母公司所有者的净利润", "归属于本行股东的净利润"],
        "扣非归母净利润": ["归属于上市公司股东的扣除非经常性损益的净利润", "归属于母公司所有者的扣除非经常性损益的净利润", "归属于本行股东的扣除非经常性损益的净利润"],
        "经营现金流净额": ["经营活动产生的现金流量净额"],
        "归母净资产": ["归属于上市公司股东的净资产", "归属于母公司所有者权益", "归属于本行普通股股东的每股净资产"],
    }
    for item in expanded.get(metric_name_canonical, []):
        candidates.append(item)
    return any(candidate and candidate in table_text for candidate in candidates)


@dataclass
class AuditSamplingResult:
    samples_total: int
    passed: int
    failed: int
    failure_counts: dict[str, int]


def _load_markdown_excerpt(md_path: Path, page_no: int | None, line_start: int | None, line_end: int | None) -> str:
    if not md_path.exists():
        return ""
    lines = md_path.read_text(encoding="utf-8", errors="ignore").splitlines()
    if page_no is not None:
        page_lines: list[str] = []
        current_page = None
        for line in lines:
            tag = PAGE_TAG_RE.match(line.strip())
            if tag:
                current_page = int(tag.group(1))
                continue
            if current_page == page_no:
                page_lines.append(line)
        if page_lines:
            return "\n".join(page_lines[:20]).strip()[:1200]
    if line_start is not None:
        start = max(0, line_start - 2)
        end = min(len(lines), (line_end or line_start) + 2)
        return "\n".join(lines[start:end]).strip()[:1200]
    return "\n".join(lines[:20]).strip()[:1200]


def run_audit_sampling(
    duckdb_path: Path,
    output_dir: Path,
    seed: int = 42,
    sample_size: int = 12,
    source_view: str = "facts_for_research_v1",
    output_name: str = "audit_sampling_report.md",
) -> AuditSamplingResult:
    con = duckdb.connect(str(duckdb_path), read_only=True)
    base_rows = con.execute(
        f"""
        select
          f.fact_id,
          f.doc_id,
          coalesce(f.company_name_canonical, '') as company_name_canonical,
          f.metric_name_raw,
          coalesce(f.metric_name_canonical, '') as metric_name_canonical,
          coalesce(f.period_label_canonical, f.period_label) as period_label,
          f.value_raw,
          f.page_no,
          f.table_chunk_id,
          f.source_table_evidence_id,
          f.confidence,
          d.source_md_path,
          tc.heading_path as table_heading,
          tc.table_text,
          tc.table_html,
          te.line_start,
          te.line_end,
          te.page_no as te_page_no
        from {source_view} f
        join documents d using (doc_id)
        left join table_chunks tc on f.table_chunk_id = tc.table_chunk_id
        left join table_evidence te on f.source_table_evidence_id = te.table_evidence_id
        """
    ).fetchall()
    con.close()

    random.seed(seed)
    samples = random.sample(base_rows, min(sample_size, len(base_rows)))

    lines: list[str] = []
    lines.append("# Audit Sampling Report")
    lines.append("")
    lines.append(f"- source_view: {source_view}")
    lines.append(f"- seed: {seed}")
    lines.append(f"- sample_size: {len(samples)}")
    lines.append("")

    passed = 0
    failed = 0
    failure_counter: Counter[str] = Counter()

    for idx, row in enumerate(samples, start=1):
        (
            fact_id,
            doc_id,
            company_name,
            metric_name_raw,
            metric_name_canonical,
            period_label,
            value_raw,
            page_no,
            table_chunk_id,
            source_table_evidence_id,
            confidence,
            source_md_path,
            table_heading,
            table_text,
            table_html,
            line_start,
            line_end,
            te_page_no,
        ) = row

        md_path = Path(source_md_path)
        parsed_rows = _parse_html_table(table_html or "")
        flat_table_text = _table_flat_text(parsed_rows)
        checks = {
            "doc_exists": md_path.exists(),
            "fact_has_page": page_no is not None,
            "table_chunk_exists": bool(table_chunk_id),
            "table_evidence_exists": bool(source_table_evidence_id),
            "page_alignment": page_no == te_page_no if page_no is not None and te_page_no is not None else False,
            "metric_in_table_text": _metric_match(flat_table_text, str(metric_name_raw), str(metric_name_canonical)),
            "value_in_table_text": str(value_raw) in flat_table_text,
            "html_present": bool(table_html),
        }
        status = "PASS" if all(checks.values()) else "FAIL"
        if status == "PASS":
            passed += 1
        else:
            failed += 1
            for key, value in checks.items():
                if not value:
                    failure_counter[key] += 1

        excerpt = _load_markdown_excerpt(md_path, page_no, line_start, line_end)
        lines.append(f"## Sample {idx} | {status}")
        lines.append("")
        lines.append(f"- fact_id: `{fact_id}`")
        lines.append(f"- doc_id: `{doc_id}`")
        lines.append(f"- company: {company_name}")
        lines.append(f"- metric_name_raw: {metric_name_raw}")
        lines.append(f"- metric_name_canonical: {metric_name_canonical}")
        lines.append(f"- period: {period_label}")
        lines.append(f"- value_raw: {value_raw}")
        lines.append(f"- page_no: {page_no}")
        lines.append(f"- table_chunk_id: `{table_chunk_id}`")
        lines.append(f"- source_table_evidence_id: `{source_table_evidence_id}`")
        lines.append(f"- confidence: {confidence}")
        lines.append("")
        lines.append("| check | result |")
        lines.append("|---|---|")
        for key, value in checks.items():
            lines.append(f"| {key} | {value} |")
        lines.append("")
        lines.append("### Table Preview")
        lines.append("")
        lines.append("```text")
        lines.append((table_text or "")[:800])
        lines.append("```")
        lines.append("")
        lines.append("### Parsed Table Text")
        lines.append("")
        lines.append("```text")
        lines.append(flat_table_text[:1200])
        lines.append("```")
        lines.append("")
        lines.append("### Raw Markdown Excerpt")
        lines.append("")
        lines.append("```text")
        lines.append(excerpt)
        lines.append("```")
        lines.append("")

    lines.insert(2, f"- passed: {passed}")
    lines.insert(3, f"- failed: {failed}")
    (output_dir / output_name).write_text("\n".join(lines), encoding="utf-8")
    return AuditSamplingResult(
        samples_total=len(samples),
        passed=passed,
        failed=failed,
        failure_counts=dict(failure_counter),
    )
