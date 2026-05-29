from __future__ import annotations

from pathlib import Path

import sqlite3

from .research_retrieval import search_research_first


def write_search_report(sqlite_path: Path, output_dir: Path) -> None:
    con = sqlite3.connect(str(sqlite_path))
    lines: list[str] = []
    lines.append("# Search Report")
    lines.append("")

    totals = con.execute(
        """
        select
          (select count(*) from documents),
          (select count(*) from search_records where record_type = 'content_chunk'),
          (select count(*) from search_records where record_type = 'table_chunk'),
          (select count(*) from search_records where record_type = 'research_fact')
        """
    ).fetchone()
    lines.append(f"- documents: {totals[0]}")
    lines.append(f"- indexed content chunks: {totals[1]}")
    lines.append(f"- indexed table chunks: {totals[2]}")
    lines.append(f"- indexed research facts: {totals[3]}")
    lines.append("")

    lines.append("## Search corpus by role")
    lines.append("")
    lines.append("| semantic_role | count |")
    lines.append("|---|---:|")
    for row in con.execute(
        "select semantic_role, count(*) from search_records group by 1 order by 2 desc, 1"
    ).fetchall():
        lines.append(f"| {row[0]} | {row[1]} |")
    lines.append("")

    sample_queries = [
        "营业收入",
        "归母净利润",
        "经营现金流净额",
        "股东",
        "风险",
    ]
    lines.append("## Sample queries")
    lines.append("")
    for query in sample_queries:
        lines.append(f"### {query}")
        lines.append("")
        rows = con.execute(
            """
            select record_type, doc_id, page_no, heading_path, substr(body, 1, 120)
            from search_records
            where search_records match ?
            limit 8
            """,
            (query,),
        ).fetchall()
        lines.append("| record_type | doc_id | page_no | heading_path | body |")
        lines.append("|---|---|---:|---|---|")
        for row in rows:
            body = str(row[4]).replace("|", "\\|").replace("\n", " ")
            lines.append(f"| {row[0]} | {row[1]} | {row[2]} | {row[3]} | {body} |")
        lines.append("")

    lines.append("## Research-first sample queries")
    lines.append("")
    for query in ["营业收入", "归母净利润", "经营现金流净额"]:
        lines.append(f"### {query}")
        lines.append("")
        lines.append("| record_type | doc_id | page_no | heading_path | body |")
        lines.append("|---|---|---:|---|---|")
        for hit in search_research_first(sqlite_path, query, limit=8):
            body = hit.body.replace("|", "\\|").replace("\n", " ")
            lines.append(f"| {hit.record_type} | {hit.doc_id} | {hit.page_no} | {hit.heading_path} | {body[:120]} |")
        lines.append("")

    (output_dir / "search_report.md").write_text("\n".join(lines), encoding="utf-8")
    con.close()
