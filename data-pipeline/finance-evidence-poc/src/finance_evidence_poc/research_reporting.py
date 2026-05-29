from __future__ import annotations

from pathlib import Path

import duckdb


def write_research_view_report(db_path: Path, output_dir: Path) -> None:
    con = duckdb.connect(str(db_path), read_only=True)
    lines: list[str] = []
    lines.append("# Research View Report")
    lines.append("")
    totals = con.execute(
        """
        select
          (select count(*) from facts_for_research_v1),
          (select count(distinct doc_id) from facts_for_research_v1),
          (select count(distinct company_name_canonical) from facts_for_research_v1),
          (select count(distinct metric_name_canonical) from facts_for_research_v1)
        """
    ).fetchone()
    lines.append(f"- facts_for_research_v1: {totals[0]}")
    lines.append(f"- source documents: {totals[1]}")
    lines.append(f"- companies: {totals[2]}")
    lines.append(f"- canonical metrics: {totals[3]}")
    lines.append("")

    lines.append("## Canonical metrics in research view")
    lines.append("")
    lines.append("| metric_name_canonical | count |")
    lines.append("|---|---:|")
    for row in con.execute(
        """
        select metric_name_canonical, count(*)
        from facts_for_research_v1
        group by 1
        order by 2 desc, 1
        """
    ).fetchall():
        lines.append(f"| {row[0]} | {row[1]} |")
    lines.append("")

    lines.append("## Companies in research view")
    lines.append("")
    lines.append("| company_name_canonical | fact_count |")
    lines.append("|---|---:|")
    for row in con.execute(
        """
        select company_name_canonical, count(*)
        from facts_for_research_v1
        group by 1
        order by 2 desc, 1
        """
    ).fetchall():
        lines.append(f"| {row[0]} | {row[1]} |")
    lines.append("")

    lines.append("## Sample research facts")
    lines.append("")
    lines.append("| company | metric | period | value | unit | currency | page_no |")
    lines.append("|---|---|---|---|---|---|---:|")
    for row in con.execute(
        """
        select company_name_canonical, metric_name_canonical, coalesce(period_label_canonical, period_label), value_raw, coalesce(unit_canonical, unit, ''), coalesce(currency_canonical, currency, ''), page_no
        from facts_for_research_v1
        order by company_name_canonical, metric_name_canonical, coalesce(period_label_canonical, period_label)
        limit 60
        """
    ).fetchall():
        safe = [str(item).replace("|", "\\|").replace("\n", " ") for item in row]
        lines.append(f"| {safe[0]} | {safe[1]} | {safe[2]} | {safe[3]} | {safe[4]} | {safe[5]} | {safe[6]} |")
    lines.append("")

    (output_dir / "research_view_report.md").write_text("\n".join(lines), encoding="utf-8")
    con.close()
