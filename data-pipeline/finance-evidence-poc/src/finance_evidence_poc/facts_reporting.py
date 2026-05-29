from __future__ import annotations

from pathlib import Path

import duckdb


def write_facts_report(db_path: Path, output_dir: Path) -> None:
    con = duckdb.connect(str(db_path), read_only=True)
    lines: list[str] = []
    lines.append("# Facts Report")
    lines.append("")
    totals = con.execute(
        """
        select
          (select count(*) from financial_facts),
          (select count(*) from financial_facts_primary),
          (select count(distinct doc_id) from financial_facts),
          (select count(distinct table_chunk_id) from financial_facts)
        """
    ).fetchone()
    lines.append(f"- financial_facts_raw: {totals[0]}")
    lines.append(f"- financial_facts_primary: {totals[1]}")
    lines.append(f"- documents_with_facts: {totals[2]}")
    lines.append(f"- source_tables_with_facts: {totals[3]}")
    lines.append("")

    lines.append("## Facts by document")
    lines.append("")
    lines.append("| doc_id | company | company_canonical | raw_facts | primary_facts | tables |")
    lines.append("|---|---|---|---:|---:|---:|")
    for row in con.execute(
        """
        select
          f.doc_id,
          coalesce(max(f.company_name), '(unknown)') as company_name,
          coalesce(max(f.company_name_canonical), '(unknown)') as company_name_canonical,
          count(*) as raw_facts,
          count(case when f.page_no is not null and f.value_kind = 'absolute' and f.confidence >= 0.9 and f.needs_review = false then 1 end) as primary_facts,
          count(distinct f.table_chunk_id) as tables
        from financial_facts f
        group by 1
        order by raw_facts desc, f.doc_id
        """
    ).fetchall():
        lines.append(f"| {row[0]} | {row[1]} | {row[2]} | {row[3]} | {row[4]} | {row[5]} |")
    lines.append("")

    lines.append("## Facts by value kind")
    lines.append("")
    lines.append("| value_kind | count |")
    lines.append("|---|---:|")
    for row in con.execute(
        "select value_kind, count(*) from financial_facts group by 1 order by 2 desc, 1"
    ).fetchall():
        lines.append(f"| {row[0]} | {row[1]} |")
    lines.append("")

    lines.append("## Primary gate summary")
    lines.append("")
    lines.append("| check | count |")
    lines.append("|---|---:|")
    gate_rows = con.execute(
        """
        select 'raw_total', count(*) from financial_facts
        union all
        select 'with_page_no', count(*) from financial_facts where page_no is not null
        union all
        select 'absolute_only', count(*) from financial_facts where value_kind = 'absolute'
        union all
        select 'confidence_ge_0_9', count(*) from financial_facts where confidence >= 0.9
        union all
        select 'needs_review_false', count(*) from financial_facts where needs_review = false
        union all
        select 'primary_total', count(*) from financial_facts_primary
        """
    ).fetchall()
    for row in gate_rows:
        lines.append(f"| {row[0]} | {row[1]} |")
    lines.append("")

    lines.append("## Facts by canonical metric")
    lines.append("")
    lines.append("| metric_name_canonical | count |")
    lines.append("|---|---:|")
    for row in con.execute(
        """
        select coalesce(metric_name_canonical, '(uncanonicalized)') as metric_name_canonical, count(*)
        from financial_facts
        group by 1
        order by 2 desc, 1
        limit 30
        """
    ).fetchall():
        lines.append(f"| {row[0]} | {row[1]} |")
    lines.append("")

    lines.append("## Facts by canonical period")
    lines.append("")
    lines.append("| period_label_canonical | count |")
    lines.append("|---|---:|")
    for row in con.execute(
        """
        select coalesce(period_label_canonical, '(uncanonicalized)') as period_label_canonical, count(*)
        from financial_facts
        group by 1
        order by 2 desc, 1
        limit 40
        """
    ).fetchall():
        lines.append(f"| {row[0]} | {row[1]} |")
    lines.append("")

    lines.append("## Facts by canonical unit/currency")
    lines.append("")
    lines.append("| unit_canonical | currency_canonical | count |")
    lines.append("|---|---|---:|")
    for row in con.execute(
        """
        select
          coalesce(unit_canonical, '(uncanonicalized)') as unit_canonical,
          coalesce(currency_canonical, '(uncanonicalized)') as currency_canonical,
          count(*)
        from financial_facts
        group by 1, 2
        order by 3 desc, 1, 2
        limit 40
        """
    ).fetchall():
        lines.append(f"| {row[0]} | {row[1]} | {row[2]} |")
    lines.append("")

    lines.append("## Sample facts")
    lines.append("")
    lines.append("| doc_id | page_no | company_canonical | metric_name_raw | metric_name_canonical | period_label_canonical | value_raw | value_kind | unit_canonical | value_normalized |")
    lines.append("|---|---:|---|---|---|---|---|---|---|---:|")
    for row in con.execute(
        """
        select
          doc_id,
          page_no,
          coalesce(company_name_canonical,''),
          metric_name_raw,
          coalesce(metric_name_canonical,''),
          coalesce(period_label_canonical,''),
          value_raw,
          value_kind,
          coalesce(unit_canonical,''),
          coalesce(cast(value_normalized as varchar),'')
        from financial_facts
        order by doc_id, page_no, row_index, col_index
        limit 40
        """
    ).fetchall():
        safe = [str(item).replace("|", "\\|").replace("\n", " ") for item in row]
        lines.append(f"| {safe[0]} | {safe[1]} | {safe[2]} | {safe[3]} | {safe[4]} | {safe[5]} | {safe[6]} | {safe[7]} | {safe[8]} | {safe[9]} |")
    lines.append("")

    lines.append("## Sample primary facts")
    lines.append("")
    lines.append("| doc_id | page_no | metric_name_raw | metric_name_canonical | period_label_canonical | value_raw | unit_canonical | value_normalized |")
    lines.append("|---|---:|---|---|---|---|---|---:|")
    for row in con.execute(
        """
        select
          doc_id,
          page_no,
          metric_name_raw,
          coalesce(metric_name_canonical,''),
          coalesce(period_label_canonical,''),
          value_raw,
          coalesce(unit_canonical,''),
          coalesce(cast(value_normalized as varchar),'')
        from financial_facts_primary
        order by doc_id, page_no, row_index, col_index
        limit 40
        """
    ).fetchall():
        safe = [str(item).replace("|", "\\|").replace("\n", " ") for item in row]
        lines.append(f"| {safe[0]} | {safe[1]} | {safe[2]} | {safe[3]} | {safe[4]} | {safe[5]} | {safe[6]} | {safe[7]} |")
    lines.append("")

    (output_dir / "facts_report.md").write_text("\n".join(lines), encoding="utf-8")
    con.close()
