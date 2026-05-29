from __future__ import annotations

from pathlib import Path

import duckdb


def write_chunk_report(db_path: Path, output_dir: Path) -> None:
    con = duckdb.connect(str(db_path), read_only=True)
    lines: list[str] = []
    lines.append("# Chunk Report")
    lines.append("")
    totals = con.execute(
        """
        select
          (select count(*) from content_chunks),
          (select count(*) from table_chunks)
        """
    ).fetchone()
    lines.append(f"- content_chunks: {totals[0]}")
    lines.append(f"- table_chunks: {totals[1]}")
    lines.append("")

    lines.append("## Content chunk roles")
    lines.append("")
    lines.append("| semantic_role | count |")
    lines.append("|---|---:|")
    for role, cnt in con.execute(
        "select semantic_role, count(*) from content_chunks group by 1 order by 2 desc, 1"
    ).fetchall():
        lines.append(f"| {role} | {cnt} |")
    lines.append("")

    lines.append("## Searchable content chunks")
    lines.append("")
    lines.append("| is_searchable | count |")
    lines.append("|---|---:|")
    for flag, cnt in con.execute(
        "select is_searchable, count(*) from content_chunks group by 1 order by 1"
    ).fetchall():
        lines.append(f"| {flag} | {cnt} |")
    lines.append("")

    lines.append("## Table chunk roles")
    lines.append("")
    lines.append("| semantic_role | count |")
    lines.append("|---|---:|")
    for role, cnt in con.execute(
        "select semantic_role, count(*) from table_chunks group by 1 order by 2 desc, 1"
    ).fetchall():
        lines.append(f"| {role} | {cnt} |")
    lines.append("")

    lines.append("## Searchable table chunks")
    lines.append("")
    lines.append("| is_searchable | count |")
    lines.append("|---|---:|")
    for flag, cnt in con.execute(
        "select is_searchable, count(*) from table_chunks group by 1 order by 1"
    ).fetchall():
        lines.append(f"| {flag} | {cnt} |")
    lines.append("")

    lines.append("## Weak chunks requiring review")
    lines.append("")
    lines.append("| doc_id | chunk_id | role | anchor_level | page_no | heading | excerpt |")
    lines.append("|---|---|---|---|---:|---|---|")
    for row in con.execute(
        """
        select doc_id, chunk_id, semantic_role, anchor_level, page_no, coalesce(heading_path,'(null)'), substr(text_content,1,120)
        from content_chunks
        where needs_review = true
        order by doc_id, line_start
        limit 20
        """
    ).fetchall():
        excerpt = str(row[6]).replace("|", "\\|").replace("\n", " ")
        lines.append(f"| {row[0]} | {row[1]} | {row[2]} | {row[3]} | {row[4] or ''} | {row[5]} | {excerpt} |")
    lines.append("")

    lines.append("## Sample table chunks")
    lines.append("")
    lines.append("| doc_id | table_index | role | page_no | heading | matched_names | preview |")
    lines.append("|---|---:|---:|---|---|---|")
    for row in con.execute(
        """
        select doc_id, table_index, semantic_role, page_no, coalesce(heading_path,'(null)'), matched_financial_names_json, substr(table_text,1,120)
        from table_chunks
        order by doc_id, table_index
        limit 20
        """
    ).fetchall():
        preview = str(row[6]).replace("|", "\\|").replace("\n", " ")
        lines.append(f"| {row[0]} | {row[1]} | {row[2]} | {row[3] or ''} | {row[4]} | {row[5]} | {preview} |")
    lines.append("")
    (output_dir / "chunk_report.md").write_text("\n".join(lines), encoding="utf-8")
    con.close()
