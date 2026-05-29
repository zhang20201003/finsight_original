from __future__ import annotations

from pathlib import Path

import duckdb


def _markdown_table(headers: list[str], rows: list[list[object]]) -> list[str]:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join(["---"] * len(headers)) + " |",
    ]
    for row in rows:
        safe = [str(item).replace("|", "\\|").replace("\n", " ") if item is not None else "" for item in row]
        lines.append("| " + " | ".join(safe) + " |")
    return lines


def write_test_report(db_path: Path, output_dir: Path) -> None:
    con = duckdb.connect(str(db_path), read_only=True)
    lines: list[str] = []
    lines.append("# Evidence Test Report")
    lines.append("")
    lines.append("This report focuses on repeatable consistency checks before adding any special fallback logic.")
    lines.append("")

    totals = con.execute(
        """
        select
          (select count(*) from documents) as documents,
          (select count(*) from evidence_blocks) as evidence_blocks,
          (select count(*) from table_evidence) as table_evidence,
          (select count(*) from documents where source_kind = 'legacy_md') as legacy_docs,
          (select count(*) from documents where source_kind = 'structured_result') as structured_docs
        """
    ).fetchone()
    lines.append("## Totals")
    lines.append("")
    lines.append(f"- documents: {totals[0]}")
    lines.append(f"- evidence_blocks: {totals[1]}")
    lines.append(f"- table_evidence: {totals[2]}")
    lines.append(f"- structured_result documents: {totals[4]}")
    lines.append(f"- legacy_md documents: {totals[3]}")
    lines.append("")

    lines.append("## Test 1: Document metadata anomalies")
    lines.append("")
    anomalies = con.execute(
        """
        select
          doc_id,
          coalesce(company_name, '(null)') as company_name,
          coalesce(cast(report_year as varchar), '(null)') as report_year,
          coalesce(report_type, '(null)') as report_type,
          source_kind,
          case
            when company_name is null then 'missing_company'
            when company_name like '%年度报告%' then 'company_contains_report_phrase'
            when company_name like '证券代码：%' then 'company_looks_like_stock_code'
            when report_year is null then 'missing_report_year'
            when report_type is null then 'missing_report_type'
            else 'ok'
          end as anomaly
        from documents
        where
          company_name is null
          or company_name like '%年度报告%'
          or company_name like '证券代码：%'
          or report_year is null
          or report_type is null
        order by doc_id
        """
    ).fetchall()
    if anomalies:
        lines.extend(
            _markdown_table(
                ["doc_id", "company_name", "report_year", "report_type", "source_kind", "anomaly"],
                [list(row) for row in anomalies],
            )
        )
    else:
        lines.append("- no anomalies found")
    lines.append("")

    lines.append("## Test 2: Page-tag consistency")
    lines.append("")
    page_rows = con.execute(
        """
        select
          doc_id,
          page_count_md,
          page_count_blocks,
          abs(coalesce(page_count_md, 0) - coalesce(page_count_blocks, 0)) as diff
        from documents
        where has_page_tags = true
        order by diff desc, doc_id
        """
    ).fetchall()
    lines.extend(
        _markdown_table(
            ["doc_id", "page_count_md", "page_count_blocks", "diff"],
            [list(row) for row in page_rows],
        )
    )
    lines.append("")

    lines.append("## Test 3: Anchor level distribution by source kind")
    lines.append("")
    anchor_rows = con.execute(
        """
        select
          d.source_kind,
          b.anchor_level,
          count(*) as cnt
        from evidence_blocks b
        join documents d using (doc_id)
        group by 1, 2
        order by 1, 2
        """
    ).fetchall()
    lines.extend(_markdown_table(["source_kind", "anchor_level", "count"], [list(row) for row in anchor_rows]))
    lines.append("")

    lines.append("## Test 4: Legacy document chunking sanity")
    lines.append("")
    legacy_rows = con.execute(
        """
        select
          d.doc_id,
          count(b.evidence_id) as block_count,
          min(b.line_start) as min_line_start,
          max(b.line_end) as max_line_end,
          count(case when b.heading_path is not null then 1 end) as heading_blocks
        from documents d
        left join evidence_blocks b using (doc_id)
        where d.source_kind = 'legacy_md'
        group by d.doc_id
        order by d.doc_id
        """
    ).fetchall()
    lines.extend(
        _markdown_table(
            ["doc_id", "block_count", "min_line_start", "max_line_end", "heading_blocks"],
            [list(row) for row in legacy_rows],
        )
    )
    lines.append("")

    lines.append("## Test 5: Structured result package completeness")
    lines.append("")
    completeness_rows = con.execute(
        """
        select
          doc_id,
          has_content_list,
          has_table_index,
          has_middle_json,
          evidence_quality
        from documents
        where source_kind = 'structured_result'
        order by doc_id
        """
    ).fetchall()
    lines.extend(
        _markdown_table(
            ["doc_id", "has_content_list", "has_table_index", "has_middle_json", "evidence_quality"],
            [list(row) for row in completeness_rows],
        )
    )
    lines.append("")

    lines.append("## Test 6: Table evidence missing critical anchors")
    lines.append("")
    table_anomalies = con.execute(
        """
        select
          doc_id,
          table_index,
          anchor_level,
          page_no,
          line_start,
          coalesce(heading_path, '(null)') as heading_path
        from table_evidence
        where page_no is null or line_start is null or heading_path is null
        order by doc_id, table_index
        limit 50
        """
    ).fetchall()
    if table_anomalies:
        lines.extend(
            _markdown_table(
                ["doc_id", "table_index", "anchor_level", "page_no", "line_start", "heading_path"],
                [list(row) for row in table_anomalies],
            )
        )
    else:
        lines.append("- no table anchor anomalies found")
    lines.append("")

    lines.append("## Test 7: Sample weak evidence blocks")
    lines.append("")
    weak_blocks = con.execute(
        """
        select
          doc_id,
          evidence_id,
          anchor_level,
          anchor_type,
          line_start,
          line_end,
          coalesce(heading_path, '(null)') as heading_path,
          substr(text_excerpt, 1, 140) as excerpt
        from evidence_blocks
        where anchor_level in ('D', 'E')
        order by doc_id, line_start
        limit 20
        """
    ).fetchall()
    lines.extend(
        _markdown_table(
            ["doc_id", "evidence_id", "level", "type", "line_start", "line_end", "heading_path", "excerpt"],
            [list(row) for row in weak_blocks],
        )
    )
    lines.append("")

    output_path = output_dir / "test_report.md"
    output_path.write_text("\n".join(lines), encoding="utf-8")
    con.close()

