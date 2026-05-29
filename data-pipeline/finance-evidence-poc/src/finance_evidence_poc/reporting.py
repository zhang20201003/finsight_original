from __future__ import annotations

from pathlib import Path

import duckdb


def write_validation_report(db_path: Path, output_dir: Path) -> None:
    con = duckdb.connect(str(db_path), read_only=True)
    lines: list[str] = []
    lines.append("# Evidence Validation Report")
    lines.append("")

    totals = con.execute(
        """
        select
          (select count(*) from documents) as documents,
          (select count(*) from evidence_blocks) as evidence_blocks,
          (select count(*) from table_evidence) as table_evidence
        """
    ).fetchone()
    lines.append("## Totals")
    lines.append("")
    lines.append(f"- documents: {totals[0]}")
    lines.append(f"- evidence_blocks: {totals[1]}")
    lines.append(f"- table_evidence: {totals[2]}")
    lines.append("")

    lines.append("## Documents")
    lines.append("")
    docs = con.execute(
        """
        select
          doc_id,
          coalesce(company_name, '(unknown)') as company_name,
          coalesce(cast(report_year as varchar), '(unknown)') as report_year,
          coalesce(report_type, '(unknown)') as report_type,
          source_kind,
          has_page_tags,
          has_content_list,
          has_table_index,
          markdown_lines
        from documents
        order by doc_id
        """
    ).fetchall()
    lines.append("| doc_id | company | year | type | source_kind | page_tags | content_list | table_index | lines |")
    lines.append("|---|---|---|---|---|---:|---:|---:|---:|")
    for row in docs:
        lines.append(
            f"| {row[0]} | {row[1]} | {row[2]} | {row[3]} | {row[4]} | {int(bool(row[5]))} | {int(bool(row[6]))} | {int(bool(row[7]))} | {row[8]} |"
        )
    lines.append("")

    lines.append("## Evidence Anchor Levels")
    lines.append("")
    lines.append("| anchor_level | evidence_blocks |")
    lines.append("|---|---:|")
    for level, cnt in con.execute(
        "select anchor_level, count(*) from evidence_blocks group by 1 order by 1"
    ).fetchall():
        lines.append(f"| {level} | {cnt} |")
    lines.append("")

    lines.append("## Table Anchor Levels")
    lines.append("")
    lines.append("| anchor_level | table_evidence |")
    lines.append("|---|---:|")
    for level, cnt in con.execute(
        "select anchor_level, count(*) from table_evidence group by 1 order by 1"
    ).fetchall():
        lines.append(f"| {level} | {cnt} |")
    lines.append("")

    lines.append("## Legacy Coverage")
    lines.append("")
    lines.append("| doc_id | evidence_blocks | sample_heading |")
    lines.append("|---|---:|---|")
    for row in con.execute(
        """
        select
          d.doc_id,
          count(b.evidence_id) as block_count,
          coalesce(max(b.heading_path), '(none)') as sample_heading
        from documents d
        left join evidence_blocks b on d.doc_id = b.doc_id
        where d.source_kind = 'legacy_md'
        group by d.doc_id
        order by d.doc_id
        """
    ).fetchall():
        lines.append(f"| {row[0]} | {row[1]} | {row[2]} |")
    lines.append("")

    lines.append("## Sample Table Evidence")
    lines.append("")
    sample_tables = con.execute(
        """
        select doc_id, table_index, page_no, line_start, coalesce(heading_path, '(none)'), substr(preview, 1, 120)
        from table_evidence
        order by doc_id, table_index
        limit 12
        """
    ).fetchall()
    lines.append("| doc_id | table_index | page_no | line_start | heading | preview |")
    lines.append("|---|---:|---:|---:|---|---|")
    for row in sample_tables:
        preview = str(row[5]).replace("|", "\\|").replace("\n", " ")
        lines.append(f"| {row[0]} | {row[1]} | {row[2] or ''} | {row[3] or ''} | {row[4]} | {preview} |")
    lines.append("")

    (output_dir / "validation_report.md").write_text("\n".join(lines), encoding="utf-8")
    con.close()

